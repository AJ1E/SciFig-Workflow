"""Serialized, isolated native Word automation with copy-first document handling.

``timeout_s`` bounds lock acquisition, not a synchronous Office RPC. No process
is ever terminated and no user-owned document or global template is saved.
User-profile backed ``Application.Options`` are changed only for the lifetime of
the private instance and are always restored, including on failure paths.
Field updates are classified one by one: fields that can reach outside the
document (LINK/DDE/INCLUDE*/EMBED/DATABASE/ActiveX) or that name an external
target are never updated, while TOC/REF/SEQ/CITATION/ADDIN keep working.
The module is importable on machines without Windows/pywin32.
"""
from __future__ import annotations

import gc
import os
import re
from pathlib import Path
import tempfile
import threading
import time
import warnings

from .ooxml_utils import copy_docx_safely

DEFAULT_LOCK_PATH = Path(tempfile.gettempdir()) / "scifig_word_com.lock"

# WdFieldType values whose update can pull content from outside the document:
# INCLUDE, DDE, DDEAUTO, IMPORT, LINK, EMBED, INCLUDEPICTURE, INCLUDETEXT,
# DATABASE, SUBSCRIBER, OCX and HTMLActiveX. They are never updated here.
EXTERNAL_FIELD_TYPES = frozenset({
    36, 45, 46, 55, 56, 58, 67, 68, 78, 82, 87, 91,
})

# Fields left exactly as authored. Ordinary hyperlinks are preserved rather
# than re-resolved, and empty/private fields have nothing to update.
PRESERVED_FIELD_TYPES = frozenset({-1, 77, 88})

# Citation-manager fields (Zotero/EndNote/Mendeley ADDIN, Word CITATION and
# BIBLIOGRAPHY) embed bibliographic metadata that may legitimately contain
# URLs; that text is inert, so those fields stay updatable.
CITATION_FIELD_TYPES = frozenset({81, 96, 97})

# URI schemes and absolute paths that make an otherwise internal field capable
# of fetching untrusted external content.
_EXTERNAL_TARGET_RE = re.compile(
    r"(?i)"
    r"(?:https?|ftps?|file|mhtml|smb|data|ms-word|ms-excel|ms-powerpoint)://"
    r"|(?:^|[\s\"'(<])[A-Za-z]:[\\/]"
    r"|\\\\[A-Za-z0-9_.$-]+\\"
)


def classify_field(field_type, code_text):
    """Return ``(safe_to_update, reason)`` for one Word field.

    ``field_type`` is a WdFieldType value and ``code_text`` the field
    instruction. Anything that cannot be inspected is treated as unsafe, so an
    unreadable field is skipped instead of updated blind.
    """
    try:
        ftype = int(field_type)
    except (TypeError, ValueError):
        return False, "unreadable-field-type"
    if ftype in EXTERNAL_FIELD_TYPES:
        return False, "external-field-type"
    if ftype in PRESERVED_FIELD_TYPES:
        return False, "preserved-field-type"
    if code_text is None:
        return False, "unreadable-field-code"
    if ftype not in CITATION_FIELD_TYPES and _EXTERNAL_TARGET_RE.search(str(code_text)):
        return False, "external-target-in-field-code"
    return True, "safe"


class WordCOMLock:
    """One-byte OS lock shared by processes and threads; released on a crash.

    The lock file is deliberately never unlinked: removing a locked file can
    allow two processes to lock different file objects under the same name.
    """

    def __init__(self, lock_path=DEFAULT_LOCK_PATH, timeout_s=120):
        self.lock_path = Path(lock_path)
        self.timeout_s = float(timeout_s)
        if self.timeout_s < 0:
            raise ValueError("timeout_s cannot be negative")
        self._file = None

    def __enter__(self):
        if self._file is not None:
            raise RuntimeError("WordCOMLock is not reentrant")
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.lock_path.open("a+b")
        try:
            if lock.seek(0, 2) == 0:
                lock.write(b"\0")
                lock.flush()
            deadline = time.monotonic() + self.timeout_s
            while True:
                try:
                    lock.seek(0)
                    if os.name == "nt":
                        import msvcrt
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    else:  # portable lock tests, COM itself remains Windows-only
                        import fcntl
                        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out waiting for Word COM lock: {self.lock_path}") from exc
                    time.sleep(min(0.1, max(0, deadline - time.monotonic())))
            self._file = lock
            return self
        except BaseException:
            lock.close()
            raise

    def __exit__(self, *_):
        if self._file is not None:
            lock, self._file = self._file, None
            try:
                lock.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            finally:
                lock.close()


class WordCOMSession:
    """STA-bound context owning exactly one DispatchEx Word application."""

    def __init__(self, visible=False, timeout_s=120):
        self.visible, self.timeout_s = visible, timeout_s
        self.app = None
        self._docs = []
        self._com_initialized = False
        self._lock = None
        self._thread = None
        self._option_restore = []
        self.cleanup_errors = []
        self.safety_notes = []

    def __enter__(self):
        if self.app is not None:
            raise RuntimeError("WordCOMSession is not reentrant")
        self._lock = WordCOMLock(timeout_s=self.timeout_s)
        self._lock.__enter__()
        self._thread = threading.get_ident()
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            self._com_initialized = True
            # DispatchEx never attaches to a user-owned Word window or document.
            self.app = win32com.client.DispatchEx("Word.Application")
            self.app.Visible = self.visible
            self.app.DisplayAlerts = 0
            self.app.AutomationSecurity = 3
            # Options live in the user profile, so the only option touched here
            # is set for this instance and restored before Quit. SaveNormalPrompt
            # is deliberately left alone: nothing in this module saves or edits
            # Normal.dotm, and Quit(SaveChanges=0) cannot prompt for it.
            self._temporary_option("UpdateLinksAtOpen", False)
            return self
        except BaseException:
            self._cleanup()
            raise

    def _temporary_option(self, name, value):
        """Set one Application option for this session, recording the original.

        Returns True when the option was changed. An option whose current value
        cannot be read is left untouched rather than changed without a way back.
        """
        try:
            options = self.app.Options
            original = getattr(options, name)
        except Exception as exc:
            self.safety_notes.append(f"Options.{name} left unchanged: {exc}")
            return False
        try:
            setattr(options, name, value)
        except Exception as exc:
            self.safety_notes.append(f"Options.{name} not set: {exc}")
            return False
        self._option_restore.append((options, name, original))
        return True

    def _restore_options(self):
        """Put every touched user-profile option back, even after a failure."""
        while self._option_restore:
            options, name, original = self._option_restore.pop()
            try:
                setattr(options, name, original)
            except Exception as exc:
                self.cleanup_errors.append(f"Restore Options.{name}: {exc}")

    def _check(self):
        if self.app is None:
            raise RuntimeError("Use WordCOMSession inside a with block")
        if threading.get_ident() != self._thread:
            raise RuntimeError("Word COM handles cannot cross apartment threads")

    def _open(self, path, read_only=False):
        self._check()
        doc = self.app.Documents.Open(FileName=str(Path(path).resolve()),
            ConfirmConversions=False, ReadOnly=read_only, AddToRecentFiles=False,
            Visible=self.visible)
        self._docs.append(doc)
        return doc

    def close_document(self, doc):
        """Close only a document opened by this session, always without saving."""
        self._check()
        index = next((i for i, owned in enumerate(self._docs) if owned is doc), None)
        if index is None:
            raise ValueError("Document is not owned by this session")
        doc.Close(SaveChanges=0)
        self._docs.pop(index)

    def _cleanup(self):
        try:
            for doc in reversed(self._docs):
                try:
                    doc.Close(SaveChanges=0)
                except Exception as exc:
                    self.cleanup_errors.append(f"Close: {exc}")
            self._docs.clear()
            doc = None
            # Options must be restored while the instance is still alive.
            self._restore_options()
            if self.app is not None:
                try:
                    self.app.Quit(SaveChanges=0)
                except Exception as exc:
                    self.cleanup_errors.append(f"Quit: {exc}")
        finally:
            self.app = None
            gc.collect()
            try:
                if self._com_initialized:
                    import pythoncom
                    pythoncom.CoUninitialize()
                    self._com_initialized = False
            finally:
                if self._lock is not None:
                    self._lock.__exit__(None, None, None)
                    self._lock = None

    def __exit__(self, exc_type, exc, tb):
        self._check()
        self._cleanup()
        if self.cleanup_errors:
            message = "Word COM cleanup failed: " + "; ".join(self.cleanup_errors)
            if exc_type is None:
                raise RuntimeError(message)
            warnings.warn(message, RuntimeWarning, stacklevel=2)

    def word_com_health(self):
        self._check()
        return {"available": True, "com_available": True, "version": str(self.app.Version),
                "build": str(self.app.Build), "name": str(self.app.Name),
                "executable_path": str(Path(self.app.Path) / "WINWORD.EXE")}

    def open_copy(self, src, dst, read_only=False):
        self._check()
        copy = copy_docx_safely(src, dst)
        return self._open(copy, read_only)

    @staticmethod
    def _toc_entries(doc):
        entries = []
        for toc in doc.TablesOfContents:
            for paragraph in toc.Range.Paragraphs:
                text = str(paragraph.Range.Text).strip("\r\n\x07 ")
                if text:
                    entries.append(text)
        return entries

    @staticmethod
    def _field_type(field):
        try:
            return int(field.Type)
        except Exception:
            return None

    @staticmethod
    def _field_code(field):
        try:
            return str(field.Code.Text)
        except Exception:
            return None

    @staticmethod
    def _story_field(collection, index, skipped, fallback):
        """Return field ``index`` (1-based), or None when it cannot be reached.

        Index access can fail on some bindings and an entry can disappear after
        an earlier update; a read-only snapshot is the fallback so fields are
        still classified one by one and never updated in bulk.
        """
        try:
            return collection(index)
        except Exception:
            pass
        if "snapshot" not in fallback:
            try:
                fallback["snapshot"] = list(collection)
            except Exception:
                fallback["snapshot"] = None
        snapshot = fallback["snapshot"]
        if snapshot is not None and index <= len(snapshot):
            return snapshot[index - 1]
        skipped["stale-field-reference"] = skipped.get("stale-field-reference", 0) + 1
        return None

    def _update_story_fields(self, story, update_toc, skipped):
        """Update only fields that provably stay inside the document.

        ``story.Fields.Update()`` is never used: a bulk update would also
        refresh LINK/DDE/INCLUDE*/EMBED fields and pull untrusted external
        content. Fields are re-read from the live collection by index, because
        updating one field can replace the objects behind later entries; an
        entry that disappeared is recorded instead of falling back to a bulk
        update, and an unreadable collection is skipped entirely.
        """
        try:
            collection = story.Fields
            count = int(collection.Count)
        except Exception:
            skipped["unreadable-story-fields"] = skipped.get("unreadable-story-fields", 0) + 1
            return 0
        updated = 0
        fallback = {}
        for index in range(1, count + 1):
            field = self._story_field(collection, index, skipped, fallback)
            if field is None:
                continue
            ftype = self._field_type(field)
            code = self._field_code(field)
            safe, reason = classify_field(ftype, code)
            if safe and not update_toc and ftype == 13:  # wdFieldTOC
                safe, reason = False, "toc-update-not-requested"
            if not safe:
                skipped[reason] = skipped.get(reason, 0) + 1
                continue
            try:
                result = field.Update()
            except Exception as exc:
                raise RuntimeError(f"Word could not update field {index} ({code}): {exc}") from exc
            if not result:
                raise RuntimeError(f"Word could not update field {index} ({code})")
            updated += 1
        return updated

    def _update(self, doc, update_toc=True):
        """Update every story, including section headers/footers and notes.

        Two passes resolve forward REF fields before TOC page-number refresh.
        Linked story chains are required to reach later section headers.
        """
        updated_ranges = 0
        updated_fields = 0
        skipped = {}
        for _ in range(2):
            for first in doc.StoryRanges:
                story = first
                while story is not None:
                    updated_fields += self._update_story_fields(story, update_toc, skipped)
                    updated_ranges += 1
                    story = story.NextStoryRange
            if update_toc:
                for toc in doc.TablesOfContents:
                    toc.Update()
            doc.Repaginate()
        if update_toc:
            for toc in doc.TablesOfContents:
                toc.UpdatePageNumbers()
            doc.Repaginate()
        entries = self._toc_entries(doc)
        return {"page_count": int(doc.ComputeStatistics(2)),
            "toc_count": int(doc.TablesOfContents.Count), "toc_entries": entries,
            "toc_entry_count": len(entries), "toc_updated": bool(update_toc and doc.TablesOfContents.Count),
            "story_ranges_updated": updated_ranges, "fields_updated": updated_fields,
            "fields_skipped_unsafe": int(sum(skipped.values())),
            "skipped_field_reasons": dict(sorted(skipped.items()))}

    def update_all_fields_and_toc(self, docx_path, save_path=None, update_toc=True):
        """Save an updated copy; omission of save_path produces *_updated.docx.

        An explicitly identical save_path authorizes updating the supplied file;
        Word still opens a scratch copy and replaces it only after clean close.
        """
        self._check()
        source = Path(docx_path).resolve()
        output = Path(save_path).resolve() if save_path else source.with_name(source.stem + "_updated.docx")
        if source == output:
            with tempfile.TemporaryDirectory(prefix="scifig_word_") as tmp:
                scratch = Path(tmp) / source.name
                doc = self.open_copy(source, scratch)
                try:
                    metrics = self._update(doc, update_toc)
                    doc.Save()
                finally:
                    self.close_document(doc)
                    doc = None
                copy_docx_safely(scratch, output, overwrite=True)
        else:
            doc = self.open_copy(source, output)
            try:
                metrics = self._update(doc, update_toc)
                doc.Save()
            finally:
                self.close_document(doc)
                doc = None
        return {**metrics, "docx_path": str(output), "save_path": str(output)}

    def export_pdf_native(self, docx_path, pdf_path, update_fields=True, pdfa=False,
                          bookmarks_from_headings=True):
        self._check()
        from scifig.preflight import preflight_pdf
        start = time.perf_counter()
        output = Path(pdf_path).resolve()
        if output.exists():
            raise FileExistsError(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="scifig_word_") as tmp:
            doc = self.open_copy(docx_path, Path(tmp) / "export.docx")
            try:
                if update_fields:
                    metrics = self._update(doc)
                else:
                    doc.Repaginate()
                    metrics = {"page_count": int(doc.ComputeStatistics(2))}
                doc.ExportAsFixedFormat(OutputFileName=str(output), ExportFormat=17,
                    OpenAfterExport=False, OptimizeFor=0, Range=0, Item=0,
                    IncludeDocProps=True, KeepIRM=True,
                    CreateBookmarks=1 if bookmarks_from_headings else 0,
                    DocStructureTags=True, BitmapMissingFonts=False,
                    UseISO19005_1=bool(pdfa))
            finally:
                self.close_document(doc)
                doc = None
        preflight = preflight_pdf(output)
        pdf_pages = preflight.get("page_count")
        if pdf_pages is not None and pdf_pages != metrics["page_count"]:
            raise RuntimeError(f"Word/PDF pagination mismatch: {metrics['page_count']} / {pdf_pages}")
        return {**metrics, "pdf_path": str(output), "pdf_size_bytes": output.stat().st_size,
            "elapsed_seconds": round(time.perf_counter() - start, 3), "preflight": preflight}

    def get_actual_layout_metrics(self, docx_path):
        self._check()
        with tempfile.TemporaryDirectory(prefix="scifig_word_") as tmp:
            doc = self.open_copy(docx_path, Path(tmp) / "layout.docx", read_only=True)
            try:
                doc.Repaginate()
                headings = []
                for paragraph in doc.Paragraphs:
                    level = int(paragraph.OutlineLevel)
                    if 1 <= level <= 9:
                        rng = paragraph.Range
                        point = doc.Range(rng.Start, rng.Start)
                        headings.append({"text": str(rng.Text).strip("\r\n\x07"),
                            "level": level, "page_number": int(point.Information(1)),
                            "physical_page": int(point.Information(3))})
                shapes = []
                for shape in doc.InlineShapes:
                    point = doc.Range(shape.Range.Start, shape.Range.Start)
                    shapes.append({"width_pt": float(shape.Width), "height_pt": float(shape.Height),
                        "width_mm": round(float(shape.Width) * 25.4 / 72, 3),
                        "height_mm": round(float(shape.Height) * 25.4 / 72, 3),
                        "page_number": int(point.Information(1)), "physical_page": int(point.Information(3)),
                        "lock_aspect_ratio": bool(shape.LockAspectRatio),
                        "keep_with_next": bool(shape.Range.ParagraphFormat.KeepWithNext)})
                sections = []
                for section in doc.Sections:
                    point = doc.Range(section.Range.Start, section.Range.Start)
                    sections.append({"start_page": int(point.Information(3)),
                        "page_number_style": int(section.Footers(1).PageNumbers.NumberStyle),
                        "restart_page_numbering": bool(section.Footers(1).PageNumbers.RestartNumberingAtSection)})
                entries = self._toc_entries(doc)
                return {"page_count": int(doc.ComputeStatistics(2)), "section_count": int(doc.Sections.Count),
                    "headings": headings, "sections": sections, "toc_entries": entries,
                    "toc_entry_count": len(entries), "toc_count": int(doc.TablesOfContents.Count),
                    "inline_shapes": shapes}
            finally:
                self.close_document(doc)
                doc = None

    def insert_vector_picture_com(self, docx_path, out_docx, anchor_text_or_end,
                                  image_path, width_mm, caption_text=None):
        """Replace an exact text marker, or insert a dedicated paragraph at end.

        The source is never saved. An explicit identical output path is allowed
        through a scratch copy. SVG, EMF and PNG are embedded, never linked.
        """
        self._check()
        image = Path(image_path).resolve()
        if not image.is_file():
            raise FileNotFoundError(image)
        if image.suffix.lower() not in {".svg", ".emf", ".png", ".jpg", ".jpeg"}:
            raise ValueError("Use an SVG/EMF vector or PNG/JPEG fallback")
        if not 0 < float(width_mm) < 10000:
            raise ValueError("width_mm must be positive")
        output = Path(out_docx).resolve()
        source = Path(docx_path).resolve()
        if output.exists() and output != source:
            raise FileExistsError(output)
        with tempfile.TemporaryDirectory(prefix="scifig_word_") as tmp:
            scratch = Path(tmp) / "figure.docx"
            doc = self.open_copy(source, scratch)
            try:
                if anchor_text_or_end in (None, "end"):
                    end = doc.Content.End - 1
                    doc.Range(end, end).InsertBefore("\r")
                    rng = doc.Range(doc.Content.End - 1, doc.Content.End - 1)
                else:
                    rng = doc.Content.Duplicate
                    if not rng.Find.Execute(FindText=str(anchor_text_or_end), Forward=True,
                            Wrap=0, MatchCase=True, MatchWildcards=False):
                        raise ValueError(f"Figure anchor not found: {anchor_text_or_end}")
                    rng.Text = ""
                    rng.Collapse(1)
                shape = doc.InlineShapes.AddPicture(FileName=str(image), LinkToFile=False,
                    SaveWithDocument=True, Range=rng)
                shape.LockAspectRatio = -1
                shape.Width = float(width_mm) * 72 / 25.4
                shape.Range.ParagraphFormat.KeepWithNext = -1
                shape.Range.ParagraphFormat.KeepTogether = -1
                shape.Range.ParagraphFormat.Alignment = 1
                shape.Range.ParagraphFormat.LineSpacingRule = 0  # wdLineSpaceSingle
                shape.Range.ParagraphFormat.FirstLineIndent = 0
                shape.Range.ParagraphFormat.CharacterUnitFirstLineIndent = 0
                if caption_text is not None:
                    end = shape.Range.End
                    doc.Range(end, end).InsertBefore("\r图 ")
                    field = doc.Fields.Add(Range=doc.Range(end + 3, end + 3),
                        Type=-1, Text="SEQ Figure \\* ARABIC", PreserveFormatting=True)
                    tail = field.Result.End + 1
                    doc.Range(tail, tail).InsertBefore("  " + str(caption_text))
                    paragraph = field.Result.Paragraphs(1)
                    paragraph.Style = doc.Styles(-35)  # wdStyleCaption
                    paragraph.Format.KeepWithNext = 0
                    paragraph.Format.KeepTogether = -1
                    field = paragraph = None
                doc.Save()
                shape = rng = None
            finally:
                self.close_document(doc)
                doc = None
            copy_docx_safely(scratch, output, overwrite=(source == output))
        return output


def word_com_health():
    try:
        with WordCOMSession() as session:
            return session.word_com_health()
    except Exception as exc:
        return {"available": False, "com_available": False, "error": f"{type(exc).__name__}: {exc}"}


def open_copy(src, dst, read_only=False):
    """Use ``WordCOMSession.open_copy`` when a live COM document is needed.

    This convenience function creates a filesystem copy and validates that
    Word can open it; it returns its path after closing the isolated instance.
    """
    with WordCOMSession() as session:
        doc = session.open_copy(src, dst, read_only)
        session.close_document(doc)
        doc = None
    return Path(dst).resolve()


def update_all_fields_and_toc(docx_path, save_path=None, update_toc=True):
    with WordCOMSession() as session:
        return session.update_all_fields_and_toc(docx_path, save_path, update_toc)


def export_pdf_native(docx_path, pdf_path, update_fields=True, pdfa=False, bookmarks_from_headings=True):
    with WordCOMSession() as session:
        return session.export_pdf_native(docx_path, pdf_path, update_fields, pdfa, bookmarks_from_headings)


def get_actual_layout_metrics(docx_path):
    with WordCOMSession() as session:
        return session.get_actual_layout_metrics(docx_path)


def insert_vector_picture_com(docx_path, out_docx, anchor_text_or_end, image_path, width_mm, caption_text=None):
    with WordCOMSession() as session:
        return session.insert_vector_picture_com(docx_path, out_docx, anchor_text_or_end,
                                                  image_path, width_mm, caption_text)
