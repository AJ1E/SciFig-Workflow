"""Word COM safety tests: option restoration, field classification, lock discipline.

No real Word process is ever started. ``pythoncom``/``win32com`` are replaced by
in-memory fakes, OOXML checks run against generated ``.docx`` packages, and the
lock tests use an isolated temporary lock file instead of the shared default.
"""
from __future__ import annotations

import inspect
import sys
import types
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document
from lxml import etree

from scifig.documents import word_com
from scifig.documents.ooxml_utils import add_field

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WD_FIELD_TOC = 13
WD_FIELD_HYPERLINK = 88


# --------------------------------------------------------------------------- #
# Pure field classification
# --------------------------------------------------------------------------- #

SAFE_FIELDS = [
    (3, " REF fig_vector \\h "),
    (10, " STYLEREF 1 \\* MERGEFORMAT "),
    (12, " SEQ Figure \\* ARABIC "),
    (13, ' TOC \\o "1-3" \\h \\z \\u '),
    (26, " NUMPAGES \\* MERGEFORMAT "),
    (31, ' DATE \\@ "yyyy/MM/dd" '),
    (33, " PAGE \\* MERGEFORMAT "),
    (37, " PAGEREF body_target \\h "),
    (59, " MERGEFIELD Title \\* MERGEFORMAT "),
]

EXTERNAL_TYPE_FIELDS = [
    (36, r' INCLUDE "payload.docx" '),
    (45, r' DDE Excel.Sheet.8 "C:\data\book.xlsx" '),
    (46, r' DDEAUTO c:\windows\system32\cmd.exe "/c calc" '),
    (55, r' IMPORT "payload.docx" '),
    (56, r' LINK Word.Document.8 "C:\Temp\payload.docx" \a \f 0 \p '),
    (58, " EMBED Package "),
    (67, r' INCLUDEPICTURE "https://evil.example/track.png" \d '),
    (68, r' INCLUDETEXT "\\server\share\payload.docx" '),
    (78, r' DATABASE \d "C:\data\db.mdb" '),
    (82, r' SUBSCRIBER "https://evil.example/feed" '),
    (87, r' OCX "payload.ocx" '),
    (91, r' HTMLCONTROL "payload.htx" '),
]

PRESERVED_FIELDS = [
    (-1, ""),
    (77, " PRIVATE \"payload\" "),
    (WD_FIELD_HYPERLINK, ' HYPERLINK "https://example.org/paper" \\o "link" '),
]

EXTERNAL_TARGET_FIELDS = [
    (3, " REF https://evil.example/payload "),
    (3, r" REF \\fileserver\share\payload "),
    (3, r" REF C:\Temp\payload.docx "),
    (33, " PAGE file:///etc/passwd "),
    (12, " SEQ mhtml:file://C:/payload.mht "),
    (12, " SEQ ftp://evil.example/payload "),
]

CITATION_FIELDS = [
    (81, ' ADDIN ZOTERO_ITEM CSL_CITATION {"url":"https://example.org/paper"} '),
    (81, " ADDIN EN.CITE <EndNote><Cite><Url>https://example.org/a</Url></Cite></EndNote> "),
    (96, " CITATION abc123 \\l 1033 "),
    (97, " BIBLIOGRAPHY \\l 1033 "),
]


@pytest.mark.parametrize("field_type,code", SAFE_FIELDS)
def test_internal_fields_stay_updatable(field_type, code):
    assert word_com.classify_field(field_type, code) == (True, "safe")


@pytest.mark.parametrize("field_type,code", EXTERNAL_TYPE_FIELDS)
def test_external_field_types_are_never_updated(field_type, code):
    safe, reason = word_com.classify_field(field_type, code)
    assert safe is False
    assert reason == "external-field-type"


@pytest.mark.parametrize("field_type,code", PRESERVED_FIELDS)
def test_hyperlinks_and_empty_fields_are_preserved(field_type, code):
    safe, reason = word_com.classify_field(field_type, code)
    assert safe is False
    assert reason == "preserved-field-type"


@pytest.mark.parametrize("field_type,code", EXTERNAL_TARGET_FIELDS)
def test_external_targets_in_otherwise_internal_fields_are_rejected(field_type, code):
    safe, reason = word_com.classify_field(field_type, code)
    assert safe is False
    assert reason == "external-target-in-field-code"


@pytest.mark.parametrize("field_type,code", CITATION_FIELDS)
def test_citation_manager_fields_keep_working(field_type, code):
    assert word_com.classify_field(field_type, code) == (True, "safe")


@pytest.mark.parametrize("field_type", [None, "not-a-type", object()])
def test_unreadable_field_type_is_unsafe(field_type):
    safe, reason = word_com.classify_field(field_type, " REF x ")
    assert safe is False
    assert reason == "unreadable-field-type"


def test_unreadable_field_code_is_unsafe():
    safe, reason = word_com.classify_field(3, None)
    assert safe is False
    assert reason == "unreadable-field-code"


def test_numeric_string_field_type_is_accepted():
    assert word_com.classify_field("13", ' TOC \\o "1-3" ') == (True, "safe")


def test_blocked_type_wins_over_citation_exemption():
    # A blocked type is rejected even when its code merely looks like metadata.
    assert word_com.classify_field(56, " LINK https://example.org ") == (False, "external-field-type")


# --------------------------------------------------------------------------- #
# OOXML level checks (no Word process)
# --------------------------------------------------------------------------- #

KEYWORD_TO_TYPE = {
    "TOC": 13, "REF": 3, "PAGEREF": 37, "SEQ": 12, "NUMPAGES": 26, "PAGE": 33,
    "DATE": 31, "STYLEREF": 10, "MERGEFIELD": 59, "CITATION": 96, "BIBLIOGRAPHY": 97,
    "ADDIN": 81, "HYPERLINK": 88, "LINK": 56, "INCLUDEPICTURE": 67, "INCLUDETEXT": 68,
    "DDE": 45, "DDEAUTO": 46, "IMPORT": 55, "DATABASE": 78, "INCLUDE": 36,
}

OOXML_EXPECTED = {
    "TOC": (True, "safe"),
    "REF": (True, "safe"),
    "PAGEREF": (True, "safe"),
    "SEQ": (True, "safe"),
    "NUMPAGES": (True, "safe"),
    "PAGE": (True, "safe"),
    "DATE": (True, "safe"),
    "CITATION": (True, "safe"),
    "BIBLIOGRAPHY": (True, "safe"),
    "HYPERLINK": (False, "preserved-field-type"),
    "LINK": (False, "external-field-type"),
    "INCLUDEPICTURE": (False, "external-field-type"),
    "INCLUDETEXT": (False, "external-field-type"),
    "DDEAUTO": (False, "external-field-type"),
    "DATABASE": (False, "external-field-type"),
    "IMPORT": (False, "external-field-type"),
}

OOXML_INSTRUCTIONS = [
    'TOC \\o "1-3" \\h \\z \\u',
    "REF fig_vector \\h",
    "PAGEREF body_target \\h",
    "SEQ Figure \\* ARABIC",
    "NUMPAGES \\* MERGEFORMAT",
    "PAGE \\* MERGEFORMAT",
    'DATE \\@ "yyyy/MM/dd"',
    "CITATION abc123 \\l 1033",
    "BIBLIOGRAPHY \\l 1033",
    'HYPERLINK "https://example.org/paper" \\o "link"',
    'LINK Word.Document.8 "C:\\Temp\\payload.docx" \\a \\f 0 \\p',
    'INCLUDEPICTURE "https://evil.example/track.png" \\d',
    'INCLUDETEXT "\\\\server\\share\\payload.docx"',
    'DDEAUTO c:\\windows\\system32\\cmd.exe "/c calc"',
    'DATABASE \\d "C:\\data\\db.mdb"',
    'IMPORT "payload.docx"',
]


def _build_docx(path):
    doc = Document()
    doc.add_paragraph("Word COM safety fixture")
    for instruction in OOXML_INSTRUCTIONS:
        add_field(doc.add_paragraph(), instruction, "0")
    doc.save(path)
    return Path(path)


def _instruction_texts(path):
    with zipfile.ZipFile(path) as package:
        xml = etree.fromstring(package.read("word/document.xml"))
    return ["".join(el.itertext()) for el in xml.xpath("//w:instrText", namespaces={"w": W_NS})]


def test_ooxml_field_codes_classify_as_expected(tmp_path):
    docx = _build_docx(tmp_path / "fields.docx")
    instructions = _instruction_texts(docx)
    assert len(instructions) == len(OOXML_INSTRUCTIONS)
    for instruction in instructions:
        keyword = instruction.strip().split()[0].upper()
        expected = OOXML_EXPECTED[keyword]
        assert word_com.classify_field(KEYWORD_TO_TYPE[keyword], instruction) == expected, instruction


def test_ooxml_hyperlink_and_citation_codes_survive_roundtrip(tmp_path):
    docx = _build_docx(tmp_path / "fields.docx")
    instructions = _instruction_texts(docx)
    assert any("HYPERLINK" in text for text in instructions)
    assert any("CITATION" in text for text in instructions)
    assert any("BIBLIOGRAPHY" in text for text in instructions)
    # Classification is read-only: nothing in the package is rewritten.
    assert sorted(instructions) == sorted(" " + item + " " for item in OOXML_INSTRUCTIONS)


def test_ooxml_external_field_codes_are_detected_without_word(tmp_path):
    docx = _build_docx(tmp_path / "fields.docx")
    reasons = {}
    for text in _instruction_texts(docx):
        keyword = text.strip().split()[0].upper()
        safe, reason = word_com.classify_field(KEYWORD_TO_TYPE[keyword], text)
        if not safe:
            reasons[keyword] = reason
    assert reasons == {
        "HYPERLINK": "preserved-field-type",
        "LINK": "external-field-type",
        "INCLUDEPICTURE": "external-field-type",
        "INCLUDETEXT": "external-field-type",
        "DDEAUTO": "external-field-type",
        "DATABASE": "external-field-type",
        "IMPORT": "external-field-type",
    }


# --------------------------------------------------------------------------- #
# Fake COM doubles
# --------------------------------------------------------------------------- #

class FakeOptions:
    """Records every option write so leaks into the user profile are visible."""

    def __init__(self, **values):
        object.__setattr__(self, "_values", dict(values))
        object.__setattr__(self, "writes", [])

    def __getattr__(self, name):
        values = object.__getattribute__(self, "_values")
        if name not in values:
            raise AttributeError(name)
        return values[name]

    def __setattr__(self, name, value):
        object.__getattribute__(self, "_values")[name] = value
        object.__getattribute__(self, "writes").append((name, value))

    def value(self, name):
        return object.__getattribute__(self, "_values")[name]

    def written(self):
        return [name for name, _ in object.__getattribute__(self, "writes")]


class ExplodingOptions:
    def __getattr__(self, name):
        raise RuntimeError(f"options unavailable: {name}")

    def __setattr__(self, name, value):
        raise RuntimeError(f"options unavailable: {name}")


class UnrestorableOptions(FakeOptions):
    def __setattr__(self, name, value):
        writes = object.__getattribute__(self, "writes")
        if writes:
            raise RuntimeError("cannot restore option")
        object.__getattribute__(self, "_values")[name] = value
        writes.append((name, value))


class FakeField:
    def __init__(self, field_type, code, update_result=True):
        self.Type = field_type
        self.Code = SimpleNamespace(Text=code)
        self.update_calls = 0
        self._update_result = update_result

    def Update(self):
        self.update_calls += 1
        return self._update_result


class UnreadableCodeField:
    Type = 3

    def __init__(self):
        self.update_calls = 0

    @property
    def Code(self):
        raise RuntimeError("field code unavailable")

    def Update(self):
        self.update_calls += 1
        return True


class UnreadableTypeField:
    Code = SimpleNamespace(Text=" REF x \\h ")

    def __init__(self):
        self.update_calls = 0

    @property
    def Type(self):
        raise RuntimeError("field type unavailable")

    def Update(self):
        self.update_calls += 1
        return True


class FailingField(FakeField):
    def __init__(self):
        super().__init__(3, " REF missing \\h ", update_result=False)


class FakeFields:
    """Field collection that fails loudly if a bulk update is ever attempted."""

    def __init__(self, fields):
        self._fields = list(fields)
        self.bulk_update_calls = 0

    @property
    def Count(self):
        return len(self._fields)

    def __call__(self, index):
        return self._fields[index - 1]

    def __iter__(self):
        return iter(self._fields)

    def Update(self, *_args, **_kwargs):
        self.bulk_update_calls += 1
        raise AssertionError("story.Fields.Update() must never be called")


class ShrinkingFields(FakeFields):
    """Collection reporting two entries while only one field stays reachable."""

    def __call__(self, index):
        if index >= 2:
            raise RuntimeError("field reference is stale")
        return super().__call__(index)

    def __iter__(self):
        return iter(self._fields[:1])


class UnindexableFields(FakeFields):
    """Collection without default-property index access, as some bindings give."""

    def __call__(self, index):
        raise TypeError("field collection is not indexable")


class UnreadableFieldsStory:
    NextStoryRange = None

    @property
    def Fields(self):
        raise RuntimeError("field collection unavailable")


class FakeStory:
    def __init__(self, fields, next_story=None):
        self.Fields = fields if isinstance(fields, FakeFields) else FakeFields(fields)
        self.NextStoryRange = next_story


class FakeParagraph:
    def __init__(self, text):
        self.Range = SimpleNamespace(Text=text)


class FakeToc:
    def __init__(self, entries):
        self.Range = SimpleNamespace(Paragraphs=[FakeParagraph(text) for text in entries])
        self.update_calls = 0
        self.page_number_calls = 0

    def Update(self):
        self.update_calls += 1

    def UpdatePageNumbers(self):
        self.page_number_calls += 1


class FakeTocCollection(list):
    @property
    def Count(self):
        return len(self)


class FakeDoc:
    def __init__(self, stories, tocs=None, page_count=7):
        self.StoryRanges = list(stories)
        self.TablesOfContents = FakeTocCollection(tocs or [])
        self.repaginate_calls = 0
        self._page_count = page_count

    def Repaginate(self):
        self.repaginate_calls += 1

    def ComputeStatistics(self, _which):
        return self._page_count

    def Close(self, SaveChanges=0):
        self.closed_with = SaveChanges


class FakeDocuments:
    def __init__(self):
        self.opened = []

    def Open(self, **kwargs):
        doc = FakeDoc([])
        doc.open_kwargs = kwargs
        self.opened.append(doc)
        return doc


class FakeApp:
    def __init__(self, options=None):
        self.Options = options if options is not None else FakeOptions(
            UpdateLinksAtOpen=True, SaveNormalPrompt=True)
        self.Documents = FakeDocuments()
        self.Visible = None
        self.DisplayAlerts = None
        self.AutomationSecurity = None
        self.quit_calls = []
        self.Version, self.Build, self.Name = "16.0", "18129", "Microsoft Word"
        self.Path = "C:\\Program Files\\Microsoft Office\\root\\Office16"

    def Quit(self, SaveChanges=0):
        self.quit_calls.append(SaveChanges)


@pytest.fixture
def fake_com(monkeypatch):
    """Install in-memory pythoncom/win32com doubles; no Word process is created."""
    pythoncom = types.ModuleType("pythoncom")
    calls = {"init": 0, "uninit": 0}
    pythoncom.CoInitialize = lambda: calls.__setitem__("init", calls["init"] + 1)
    pythoncom.CoUninitialize = lambda: calls.__setitem__("uninit", calls["uninit"] + 1)

    win32com = types.ModuleType("win32com")
    client = types.ModuleType("win32com.client")
    state = {"apps": [], "dispatch": [], "error": None, "options_factory": None}

    def dispatch_ex(name):
        state["dispatch"].append(name)
        if state["error"] is not None:
            raise state["error"]
        app = FakeApp(state["options_factory"]() if state["options_factory"] else None)
        state["apps"].append(app)
        return app

    def forbidden_dispatch(name):
        raise AssertionError("Dispatch must not attach to a user-owned Word instance")

    client.DispatchEx = dispatch_ex
    client.Dispatch = forbidden_dispatch
    win32com.client = client

    monkeypatch.setitem(sys.modules, "pythoncom", pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    return SimpleNamespace(calls=calls, state=state)


@pytest.fixture
def word_lock(monkeypatch, tmp_path):
    """Redirect the session lock to an isolated file so tests never block others."""
    real = word_com.WordCOMLock
    path = tmp_path / "scifig_word_com.lock"

    def factory(timeout_s=120, **_kwargs):
        return real(lock_path=path, timeout_s=timeout_s)

    monkeypatch.setattr(word_com, "WordCOMLock", factory)
    return SimpleNamespace(path=path, real=real)


# --------------------------------------------------------------------------- #
# Session lifecycle: isolated instance, options, cleanup, lock
# --------------------------------------------------------------------------- #

def test_session_uses_private_instance_and_hardened_defaults(fake_com, word_lock):
    with word_com.WordCOMSession() as session:
        app = session.app
        assert fake_com.state["dispatch"] == ["Word.Application"]
        assert app.AutomationSecurity == 3
        assert app.DisplayAlerts == 0
        assert app.Visible is False
        assert app.Options.value("UpdateLinksAtOpen") is False
    assert fake_com.calls == {"init": 1, "uninit": 1}


def test_session_restores_touched_option_and_never_writes_savenormalprompt(fake_com, word_lock):
    session = word_com.WordCOMSession()
    with session:
        options = session.app.Options
        assert options.value("UpdateLinksAtOpen") is False
    assert options.value("UpdateLinksAtOpen") is True
    assert options.value("SaveNormalPrompt") is True
    assert options.written() == ["UpdateLinksAtOpen", "UpdateLinksAtOpen"]
    assert session.app is None
    assert session._option_restore == []


def test_option_is_restored_when_the_body_raises(fake_com, word_lock):
    session = word_com.WordCOMSession()
    with pytest.raises(ValueError):
        with session:
            app = session.app
            options = app.Options
            raise ValueError("body failure")
    assert options.value("UpdateLinksAtOpen") is True
    assert app.quit_calls == [0]
    assert session.cleanup_errors == []


def test_option_is_restored_when_entering_the_session_fails(fake_com, word_lock):
    fake_com.state["error"] = RuntimeError("Word is not installed")
    session = word_com.WordCOMSession()
    with pytest.raises(RuntimeError):
        with session:
            pass
    assert fake_com.calls == {"init": 1, "uninit": 1}
    with word_lock.real(lock_path=word_lock.path, timeout_s=1):
        pass  # the lock was released by the failed enter


def test_unreadable_option_is_left_untouched(fake_com, word_lock):
    fake_com.state["options_factory"] = ExplodingOptions
    with word_com.WordCOMSession() as session:
        assert session.safety_notes
        assert "UpdateLinksAtOpen" in session.safety_notes[0]
    assert session.cleanup_errors == []


def test_failed_option_restore_is_reported(fake_com, word_lock):
    fake_com.state["options_factory"] = lambda: UnrestorableOptions(
        UpdateLinksAtOpen=True, SaveNormalPrompt=True)
    session = word_com.WordCOMSession()
    with pytest.raises(RuntimeError, match="Restore Options.UpdateLinksAtOpen"):
        with session:
            pass
    assert session._option_restore == []


def test_failed_option_restore_warns_when_the_body_already_failed(fake_com, word_lock):
    fake_com.state["options_factory"] = lambda: UnrestorableOptions(
        UpdateLinksAtOpen=True, SaveNormalPrompt=True)
    session = word_com.WordCOMSession()
    with pytest.warns(RuntimeWarning, match="Restore Options.UpdateLinksAtOpen"):
        with pytest.raises(ValueError):
            with session:
                raise ValueError("body failure")


def test_session_holds_the_lock_and_releases_it(fake_com, word_lock):
    with word_com.WordCOMSession(timeout_s=5):
        with pytest.raises(TimeoutError):
            with word_lock.real(lock_path=word_lock.path, timeout_s=0.2):
                pass
    with word_lock.real(lock_path=word_lock.path, timeout_s=1):
        pass
    assert word_lock.path.exists()  # the lock file is never unlinked


def test_lock_rejects_reentry_and_negative_timeout(tmp_path):
    lock = word_com.WordCOMLock(lock_path=tmp_path / "reentrant.lock", timeout_s=1)
    with lock:
        with pytest.raises(RuntimeError):
            lock.__enter__()
    with pytest.raises(ValueError):
        word_com.WordCOMLock(lock_path=tmp_path / "x.lock", timeout_s=-1)


def test_lock_is_exclusive_and_reusable(tmp_path):
    path = tmp_path / "exclusive.lock"
    with word_com.WordCOMLock(lock_path=path, timeout_s=1):
        with pytest.raises(TimeoutError):
            with word_com.WordCOMLock(lock_path=path, timeout_s=0.2):
                pass
    with word_com.WordCOMLock(lock_path=path, timeout_s=1):
        pass
    assert path.exists()


def test_close_document_refuses_foreign_documents(fake_com, word_lock):
    with word_com.WordCOMSession() as session:
        doc = session.open_copy(Path(__file__), word_lock.path.parent / "copy.docx")
        with pytest.raises(ValueError):
            session.close_document(FakeDoc([]))
        session.close_document(doc)
        assert doc.closed_with == 0


# --------------------------------------------------------------------------- #
# Field update behaviour on fake documents
# --------------------------------------------------------------------------- #

def _doc_with_fields():
    safe = [FakeField(field_type, code) for field_type, code in SAFE_FIELDS]
    external = [FakeField(field_type, code) for field_type, code in EXTERNAL_TYPE_FIELDS]
    preserved = [FakeField(field_type, code) for field_type, code in PRESERVED_FIELDS]
    targeted = [FakeField(field_type, code) for field_type, code in EXTERNAL_TARGET_FIELDS]
    citation = [FakeField(field_type, code) for field_type, code in CITATION_FIELDS]
    header = FakeStory([FakeField(33, " PAGE \\* MERGEFORMAT ")])
    body = FakeStory(safe + external + preserved + targeted + citation, next_story=header)
    toc = FakeToc(["1 绪论", "2 方法"])
    return FakeDoc([body], tocs=[toc]), safe + citation, external + preserved + targeted, toc, header


def test_update_never_bulk_updates_and_skips_external_fields(fake_com, word_lock):
    doc, updatable, blocked, toc, header = _doc_with_fields()
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert all(field.update_calls == 2 for field in updatable)
    assert all(field.update_calls == 0 for field in blocked)
    assert doc.StoryRanges[0].Fields.bulk_update_calls == 0
    assert header.Fields.bulk_update_calls == 0
    assert toc.update_calls == 2 and toc.page_number_calls == 1
    assert metrics["fields_updated"] == 2 * len(updatable) + 2
    assert metrics["fields_skipped_unsafe"] == 2 * len(blocked)
    assert metrics["skipped_field_reasons"]["external-field-type"] == 2 * len(EXTERNAL_TYPE_FIELDS)
    assert metrics["skipped_field_reasons"]["preserved-field-type"] == 2 * len(PRESERVED_FIELDS)
    assert metrics["skipped_field_reasons"]["external-target-in-field-code"] == 2 * len(EXTERNAL_TARGET_FIELDS)
    assert metrics["toc_updated"] is True
    assert metrics["toc_entries"] == ["1 绪论", "2 方法"]
    assert metrics["story_ranges_updated"] == 4
    assert metrics["page_count"] == 7


def test_hyperlinks_are_preserved_not_updated(fake_com, word_lock):
    hyperlink = FakeField(WD_FIELD_HYPERLINK, ' HYPERLINK "https://example.org" ')
    doc = FakeDoc([FakeStory([hyperlink])])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert hyperlink.update_calls == 0
    assert metrics["fields_updated"] == 0
    assert metrics["skipped_field_reasons"] == {"preserved-field-type": 2}


def test_toc_field_is_skipped_when_toc_updates_are_not_requested(fake_com, word_lock):
    toc_field = FakeField(WD_FIELD_TOC, ' TOC \\o "1-3" \\h \\z \\u ')
    ref_field = FakeField(3, " REF fig_vector \\h ")
    doc = FakeDoc([FakeStory([toc_field, ref_field])])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc, update_toc=False)
    assert toc_field.update_calls == 0
    assert ref_field.update_calls == 2
    assert metrics["skipped_field_reasons"] == {"toc-update-not-requested": 2}
    assert metrics["toc_updated"] is False


def test_unreadable_fields_are_skipped_instead_of_updated(fake_com, word_lock):
    unreadable_code = UnreadableCodeField()
    unreadable_type = UnreadableTypeField()
    doc = FakeDoc([FakeStory([unreadable_code, unreadable_type])])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert unreadable_code.update_calls == 0
    assert unreadable_type.update_calls == 0
    assert metrics["skipped_field_reasons"] == {
        "unreadable-field-code": 2, "unreadable-field-type": 2}


def test_unreadable_field_collection_is_skipped_without_bulk_fallback(fake_com, word_lock):
    story = UnreadableFieldsStory()
    doc = FakeDoc([story])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert metrics["fields_updated"] == 0
    assert metrics["skipped_field_reasons"] == {"unreadable-story-fields": 2}


def test_failed_field_update_still_raises(fake_com, word_lock):
    doc = FakeDoc([FakeStory([FailingField()])])
    with word_com.WordCOMSession() as session:
        with pytest.raises(RuntimeError, match="could not update field 1"):
            session._update(doc)


def test_stale_field_references_are_recorded_not_bulk_updated(fake_com, word_lock):
    fields = ShrinkingFields([FakeField(3, " REF a \\h "), FakeField(3, " REF b \\h ")])
    doc = FakeDoc([FakeStory(fields)])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert metrics["fields_updated"] == 2
    assert metrics["skipped_field_reasons"] == {"stale-field-reference": 2}
    assert fields.bulk_update_calls == 0


def test_unindexable_collection_falls_back_to_per_field_snapshot(fake_com, word_lock):
    safe = FakeField(3, " REF a \\h ")
    blocked = FakeField(56, r' LINK Word.Document.8 "C:\Temp\payload.docx" ')
    fields = UnindexableFields([safe, blocked])
    doc = FakeDoc([FakeStory(fields)])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert safe.update_calls == 2
    assert blocked.update_calls == 0
    assert metrics["fields_updated"] == 2
    assert metrics["skipped_field_reasons"] == {"external-field-type": 2}
    assert fields.bulk_update_calls == 0


def test_update_walks_linked_story_chains(fake_com, word_lock):
    tail = FakeStory([FakeField(33, " PAGE ")])
    head = FakeStory([FakeField(3, " REF x \\h ")], next_story=tail)
    doc = FakeDoc([head])
    with word_com.WordCOMSession() as session:
        metrics = session._update(doc)
    assert metrics["story_ranges_updated"] == 4
    assert metrics["fields_updated"] == 4


# --------------------------------------------------------------------------- #
# Public interface guard
# --------------------------------------------------------------------------- #

EXPECTED_SIGNATURES = {
    "WordCOMSession.__init__": "(self, visible=False, timeout_s=120)",
    "WordCOMSession.open_copy": "(self, src, dst, read_only=False)",
    "WordCOMSession.close_document": "(self, doc)",
    "WordCOMSession.update_all_fields_and_toc": "(self, docx_path, save_path=None, update_toc=True)",
    "WordCOMSession.export_pdf_native":
        "(self, docx_path, pdf_path, update_fields=True, pdfa=False, bookmarks_from_headings=True)",
    "WordCOMSession.get_actual_layout_metrics": "(self, docx_path)",
    "WordCOMSession.insert_vector_picture_com":
        "(self, docx_path, out_docx, anchor_text_or_end, image_path, width_mm, caption_text=None)",
    "open_copy": "(src, dst, read_only=False)",
    "update_all_fields_and_toc": "(docx_path, save_path=None, update_toc=True)",
    "export_pdf_native": "(docx_path, pdf_path, update_fields=True, pdfa=False, bookmarks_from_headings=True)",
    "get_actual_layout_metrics": "(docx_path)",
    "insert_vector_picture_com":
        "(docx_path, out_docx, anchor_text_or_end, image_path, width_mm, caption_text=None)",
    "word_com_health": "()",
}


@pytest.mark.parametrize("name,signature", sorted(EXPECTED_SIGNATURES.items()))
def test_public_interfaces_are_unchanged(name, signature):
    owner = word_com.WordCOMSession if "." in name else word_com
    attribute = name.split(".")[-1]
    assert str(inspect.signature(getattr(owner, attribute))) == signature
