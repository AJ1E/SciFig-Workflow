"""SciFig v3.1 — Content-integrity diff between two ``.docx`` files.

:func:`diff_documents` compares an original document with a modified one and
separates

* **expected formatting/layout updates** — TOC refresh, page-number/field
  refresh, style normalisation, removal of redundant empty paragraphs; from
* **unexpected content mutations** — deleted/added sentences, altered numbers,
  altered equations, altered table cells, lost figures, lost comments,
  footnotes, endnotes, bookmarks, fields or cross-references.

The top-level ``content_preserved`` flag is ``True`` only when no unexpected
mutation was detected.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import hashlib
import re
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from lxml import etree

from . import template_extractor as _te

__all__ = ["diff_documents", "extract_document_fingerprint"]

_W = _te.W
_M = _te.M
_R = _te.R
_WP = _te.WP

_NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)*%?")
_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[A-Za-z]+|\d+(?:[.,]\d+)*%?|\S")
_VOLATILE_FIELD_RE = re.compile(r"\b(TOC|PAGE|NUMPAGES|PAGEREF|SEQ|TIME|DATE|PRINTDATE|SAVEDATE)\b", re.I)
_CROSSREF_RE = re.compile(r"\b(REF|PAGEREF|NOTEREF|SEQ)\b", re.I)
_TOC_STYLE_RE = re.compile(r"^(toc|目录|table of figures)", re.I)

MAX_SAMPLES = 25


def _q(tag: str) -> str:
    return _te._q(tag)


def _norm(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_math(el: etree._Element) -> str:
    """Return a canonical, rsid-free serialisation of an OMML element."""
    clone = etree.fromstring(etree.tostring(el))
    for node in clone.iter():
        for attr in list(node.attrib):
            local = etree.QName(attr).localname if attr.startswith("{") else attr
            if local.lower().startswith("rsid"):
                del node.attrib[attr]
    try:
        return etree.tostring(clone, method="c14n").decode("utf-8")
    except Exception:  # pragma: no cover - c14n unavailable
        return etree.tostring(clone).decode("utf-8")


def _math_text(el: etree._Element) -> str:
    return "".join(node.text or "" for node in el.iter(f"{{{_M}}}t"))


class _Doc:
    """Read-only fingerprint extractor for a single ``.docx``."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        with zipfile.ZipFile(self.path) as archive:
            self.parts = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        self.document = etree.fromstring(self.parts["word/document.xml"])
        self.body = self.document.find(_q("w:body"))
        self.styles = (
            etree.fromstring(self.parts["word/styles.xml"]) if "word/styles.xml" in self.parts else None
        )
        self.style_names = self._style_names()
        self.paragraphs = self._paragraphs()
        self.tables = self._tables()
        self.equations = self._equations()
        self.media = self._media()
        self.drawings = self._drawings()
        self.comments = self._comments()
        self.revisions = self._revisions()
        self.fields = self._fields()
        self.bookmarks = self._bookmarks()
        self.footnotes = self._notes("word/footnotes.xml")
        self.endnotes = self._notes("word/endnotes.xml")
        self.hyperlinks = self._hyperlinks()
        self.references = self._references()
        self.formatting_fingerprint = self._formatting_fingerprint()

    # -- extraction ------------------------------------------------------- #

    def _style_names(self) -> dict[str, str]:
        out: dict[str, str] = {}
        if self.styles is None:
            return out
        for style in self.styles.findall(_q("w:style")):
            sid = style.get(_q("w:styleId"))
            name = style.find(_q("w:name"))
            if sid:
                out[sid] = name.get(_q("w:val")) if name is not None else sid
        return out

    def _paragraphs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        index = 0
        for p_el in self.body.iter(_q("w:p")):
            text = _te._text_of(p_el)
            ppr = p_el.find(_q("w:pPr"))
            style_id = None
            if ppr is not None:
                pstyle = ppr.find(_q("w:pStyle"))
                if pstyle is not None:
                    style_id = pstyle.get(_q("w:val"))
            style_name = self.style_names.get(style_id or "", style_id or "")
            instr = " ".join(
                (n.text or "").strip() for n in p_el.iter(_q("w:instrText")) if (n.text or "").strip()
            )
            in_table = any(anc.tag == _q("w:tc") for anc in p_el.iterancestors())
            volatile = bool(_TOC_STYLE_RE.match(style_name or "")) or bool(
                _VOLATILE_FIELD_RE.search(instr or "")
            )
            has_page_field = bool(re.search(r"\b(PAGE|NUMPAGES)\b", instr or "", re.I))
            normalized = _norm(text)
            out.append(
                {
                    "index": index,
                    "text": text,
                    "normalized": normalized,
                    "style_id": style_id,
                    "style_name": style_name,
                    "in_table": in_table,
                    "instr": instr,
                    "volatile": volatile or has_page_field,
                    "empty": not normalized,
                    "has_drawing": p_el.find(f".//{_q('w:drawing')}") is not None
                    or p_el.find(f".//{_q('w:pict')}") is not None,
                    "has_math": p_el.find(f".//{{{_M}}}oMath") is not None,
                }
            )
            index += 1
        return out

    def _tables(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t_index, tbl in enumerate(self.body.iter(_q("w:tbl"))):
            rows: list[list[str]] = []
            for row in tbl.findall(_q("w:tr")):
                rows.append([_norm(_te._text_of(cell)) for cell in row.findall(_q("w:tc"))])
            out.append({"index": t_index, "rows": rows, "row_count": len(rows),
                        "col_count": max((len(r) for r in rows), default=0)})
        return out

    def _equations(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        index = 0
        for tag in ("oMathPara", "oMath"):
            for el in self.body.iter(f"{{{_M}}}{tag}"):
                # Skip oMath nested inside an oMathPara already captured.
                if tag == "oMath" and any(anc.tag == f"{{{_M}}}oMathPara" for anc in el.iterancestors()):
                    continue
                out.append(
                    {
                        "index": index,
                        "tag": tag,
                        "canonical": _canonical_math(el),
                        "text": _math_text(el),
                        "hash": hashlib.sha256(_canonical_math(el).encode("utf-8")).hexdigest(),
                    }
                )
                index += 1
        return out

    def _media(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for name, blob in self.parts.items():
            if "/media/" in name:
                out[name] = {"sha256": _sha256(blob), "bytes": len(blob)}
        return out

    def _drawings(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for drawing in self.body.iter(_q("w:drawing")):
            extent = drawing.find(f".//{{{_WP}}}extent")
            out.append(
                {
                    "cx": int(extent.get("cx")) if extent is not None and extent.get("cx") else None,
                    "cy": int(extent.get("cy")) if extent is not None and extent.get("cy") else None,
                }
            )
        for pict in self.body.iter(_q("w:pict")):
            out.append({"cx": None, "cy": None, "legacy_pict": True})
        return out

    def _comments(self) -> list[dict[str, Any]]:
        if "word/comments.xml" not in self.parts:
            return []
        root = etree.fromstring(self.parts["word/comments.xml"])
        out = []
        for comment in root.findall(_q("w:comment")):
            out.append(
                {
                    "id": comment.get(_q("w:id")),
                    "author": comment.get(_q("w:author")),
                    "text": _norm(_te._text_of(comment)),
                }
            )
        return out

    def _revisions(self) -> dict[str, Any]:
        inserted = [ _norm(_te._text_of(el)) for el in self.body.iter(_q("w:ins")) ]
        deleted = [ _norm(_te._text_of(el)) for el in self.body.iter(_q("w:del")) ]
        return {
            "ins_count": len(inserted),
            "del_count": len(deleted),
            "ins_text": inserted,
            "del_text": deleted,
        }

    def _fields(self) -> dict[str, Any]:
        simple = [el.get(_q("w:instr")) or "" for el in self.body.iter(_q("w:fldSimple"))]
        complex_instr = [
            (node.text or "").strip() for node in self.body.iter(_q("w:instrText")) if (node.text or "").strip()
        ]
        all_instr = [s.strip() for s in simple + complex_instr if s and s.strip()]
        crossrefs = [s for s in all_instr if _CROSSREF_RE.search(s)]
        return {
            "all": all_instr,
            "crossrefs": crossrefs,
            "fldChar_count": len(list(self.body.iter(_q("w:fldChar")))),
            "fldSimple_count": len(simple),
        }

    def _bookmarks(self) -> list[str]:
        return [
            el.get(_q("w:name")) or ""
            for el in self.body.iter(_q("w:bookmarkStart"))
            if el.get(_q("w:name"))
        ]

    def _notes(self, part: str) -> list[dict[str, Any]]:
        if part not in self.parts:
            return []
        root = etree.fromstring(self.parts[part])
        tag = "footnote" if "footnote" in part else "endnote"
        out = []
        for note in root.findall(_q(f"w:{tag}")):
            note_id = note.get(_q("w:id"))
            if note_id in {"-1", "0"}:
                continue  # separator / continuation separator
            out.append({"id": note_id, "text": _norm(_te._text_of(note))})
        return out

    def _hyperlinks(self) -> list[dict[str, Any]]:
        out = []
        for link in self.body.iter(_q("w:hyperlink")):
            out.append(
                {
                    "anchor": link.get(_q("w:anchor")),
                    "rid": link.get(f"{{{_R}}}id"),
                    "text": _norm(_te._text_of(link)),
                }
            )
        return out

    def _references(self) -> list[str]:
        paragraphs = self.paragraphs
        start = None
        for idx, para in enumerate(paragraphs):
            if _te._RE_REFERENCES.match(para["normalized"]):
                start = idx
                break
        if start is None:
            return []
        out: list[str] = []
        for para in paragraphs[start + 1:]:
            text = para["normalized"]
            if not text:
                continue
            if _te._RE_ACK.match(text) or _te._RE_APPENDIX.match(text):
                break
            if para["style_name"] and re.match(r"^(heading|标题)\s*\d", para["style_name"], re.I):
                break
            out.append(text)
        return out

    def _formatting_fingerprint(self) -> dict[str, Any]:
        """A coarse formatting signature used to classify *expected* changes."""
        style_counter = Counter(p["style_name"] or "<none>" for p in self.paragraphs)
        return {
            "style_usage": dict(style_counter),
            "paragraph_count": len(self.paragraphs),
            "empty_paragraph_count": sum(1 for p in self.paragraphs if p["empty"]),
            "style_definition_count": len(self.style_names),
        }

    # -- derived views ---------------------------------------------------- #

    def stable_paragraphs(self) -> list[dict[str, Any]]:
        return [p for p in self.paragraphs if not p["volatile"]]

    def stable_text(self) -> str:
        return "\n".join(p["normalized"] for p in self.stable_paragraphs() if p["normalized"])

    def numeric_tokens(self, stable_only: bool = True) -> Counter[str]:
        source = self.stable_text() if stable_only else "\n".join(
            p["normalized"] for p in self.paragraphs if p["normalized"]
        )
        return Counter(_NUMBER_RE.findall(source))

    def tokens(self, stable_only: bool = True) -> list[str]:
        source = self.stable_text() if stable_only else "\n".join(
            p["normalized"] for p in self.paragraphs if p["normalized"]
        )
        return _TOKEN_RE.findall(source)


def extract_document_fingerprint(path: str | Path) -> dict[str, Any]:
    """Return a JSON-serialisable fingerprint of a ``.docx`` (useful for audits)."""
    doc = _Doc(path)
    return {
        "path": str(doc.path),
        "paragraph_count": len(doc.paragraphs),
        "stable_paragraph_count": len(doc.stable_paragraphs()),
        "table_count": len(doc.tables),
        "equation_count": len(doc.equations),
        "media": doc.media,
        "drawing_count": len(doc.drawings),
        "comment_count": len(doc.comments),
        "bookmark_count": len(doc.bookmarks),
        "footnote_count": len(doc.footnotes),
        "endnote_count": len(doc.endnotes),
        "hyperlink_count": len(doc.hyperlinks),
        "reference_count": len(doc.references),
        "formatting": doc.formatting_fingerprint,
    }


def _counter_diff(orig: Counter[str], mod: Counter[str]) -> dict[str, Any]:
    added = mod - orig
    removed = orig - mod
    return {
        "added": dict(list(added.items())[:MAX_SAMPLES]),
        "removed": dict(list(removed.items())[:MAX_SAMPLES]),
        "added_count": sum(added.values()),
        "removed_count": sum(removed.values()),
        "identical": not added and not removed,
    }


def _sequence_diff(orig: Sequence[str], mod: Sequence[str]) -> dict[str, Any]:
    matcher = difflib.SequenceMatcher(a=list(orig), b=list(mod), autojunk=False)
    added: list[str] = []
    removed: list[str] = []
    changed: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "insert":
            added.extend(mod[j1:j2])
        elif tag == "delete":
            removed.extend(orig[i1:i2])
        else:
            changed.append(
                {
                    "original": list(orig[i1:i2])[:5],
                    "modified": list(mod[j1:j2])[:5],
                }
            )
    return {
        "added": added[:MAX_SAMPLES],
        "removed": removed[:MAX_SAMPLES],
        "changed": changed[:MAX_SAMPLES],
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "ratio": round(matcher.ratio(), 6),
    }


def diff_documents(orig_docx: str | Path, mod_docx: str | Path) -> dict[str, Any]:
    """Compare two documents and classify every difference.

    Returns ``content_preserved`` plus detailed per-category diffs.
    """
    orig = _Doc(orig_docx)
    mod = _Doc(mod_docx)

    unexpected: list[dict[str, Any]] = []
    expected: list[dict[str, Any]] = []

    # --- body text -------------------------------------------------------- #
    orig_stable = [p["normalized"] for p in orig.stable_paragraphs() if p["normalized"]]
    mod_stable = [p["normalized"] for p in mod.stable_paragraphs() if p["normalized"]]
    text_diff = _sequence_diff(orig_stable, mod_stable)
    if text_diff["removed_count"] or text_diff["changed_count"]:
        unexpected.append(
            {
                "category": "body_text",
                "severity": "critical",
                "detail": {
                    "removed": text_diff["removed"],
                    "changed": text_diff["changed"],
                },
            }
        )
    if text_diff["added_count"]:
        unexpected.append(
            {
                "category": "body_text_added",
                "severity": "warning",
                "detail": {"added": text_diff["added"]},
            }
        )

    # --- tokens ----------------------------------------------------------- #
    orig_tokens = orig.tokens()
    mod_tokens = mod.tokens()
    token_diff = _counter_diff(Counter(orig_tokens), Counter(mod_tokens))
    if not token_diff["identical"]:
        unexpected.append(
            {
                "category": "tokens",
                "severity": "critical" if token_diff["removed_count"] else "warning",
                "detail": token_diff,
            }
        )

    # --- numeric tokens --------------------------------------------------- #
    numeric_diff = _counter_diff(orig.numeric_tokens(), mod.numeric_tokens())
    if not numeric_diff["identical"]:
        unexpected.append(
            {
                "category": "numbers",
                "severity": "critical",
                "detail": numeric_diff,
            }
        )

    # --- tables ----------------------------------------------------------- #
    table_diff: dict[str, Any] = {
        "original_count": len(orig.tables),
        "modified_count": len(mod.tables),
        "cells_changed": [],
        "cells_changed_count": 0,
    }
    cell_changes: list[dict[str, Any]] = []
    for t_index, (o_table, m_table) in enumerate(zip(orig.tables, mod.tables)):
        if o_table["row_count"] != m_table["row_count"] or o_table["col_count"] != m_table["col_count"]:
            cell_changes.append(
                {
                    "table": t_index,
                    "shape": [o_table["row_count"], o_table["col_count"]],
                    "modified_shape": [m_table["row_count"], m_table["col_count"]],
                }
            )
            continue
        for r_index, (o_row, m_row) in enumerate(zip(o_table["rows"], m_table["rows"])):
            for c_index, (o_cell, m_cell) in enumerate(zip(o_row, m_row)):
                if o_cell != m_cell:
                    cell_changes.append(
                        {"table": t_index, "row": r_index, "col": c_index, "original": o_cell, "modified": m_cell}
                    )
    if len(orig.tables) != len(mod.tables):
        cell_changes.append({"table": "count", "original": len(orig.tables), "modified": len(mod.tables)})
    table_diff["cells_changed"] = cell_changes[:MAX_SAMPLES]
    table_diff["cells_changed_count"] = len(cell_changes)
    if cell_changes:
        unexpected.append({"category": "tables", "severity": "critical", "detail": table_diff})

    # --- equations -------------------------------------------------------- #
    equation_diff = {
        "original_count": len(orig.equations),
        "modified_count": len(mod.equations),
        "changed": [],
        "changed_count": 0,
    }
    eq_changes: list[dict[str, Any]] = []
    for index, (o_eq, m_eq) in enumerate(zip(orig.equations, mod.equations)):
        if o_eq["hash"] != m_eq["hash"]:
            eq_changes.append(
                {
                    "index": index,
                    "original_text": o_eq["text"][:120],
                    "modified_text": m_eq["text"][:120],
                }
            )
    if len(orig.equations) != len(mod.equations):
        eq_changes.append({"count": [len(orig.equations), len(mod.equations)]})
    equation_diff["changed"] = eq_changes[:MAX_SAMPLES]
    equation_diff["changed_count"] = len(eq_changes)
    if eq_changes:
        unexpected.append({"category": "equations", "severity": "critical", "detail": equation_diff})

    # --- references ------------------------------------------------------- #
    reference_diff = _sequence_diff(orig.references, mod.references)
    if reference_diff["removed_count"] or reference_diff["changed_count"] or reference_diff["added_count"]:
        unexpected.append({"category": "references", "severity": "critical", "detail": reference_diff})

    # --- figures ---------------------------------------------------------- #
    orig_media = {name: data["sha256"] for name, data in orig.media.items()}
    mod_media = {name: data["sha256"] for name, data in mod.media.items()}
    removed_media = sorted(set(orig_media) - set(mod_media))
    added_media = sorted(set(mod_media) - set(orig_media))
    changed_media = sorted(
        name for name in set(orig_media) & set(mod_media) if orig_media[name] != mod_media[name]
    )
    figure_diff = {
        "original_media_count": len(orig_media),
        "modified_media_count": len(mod_media),
        "original_drawing_count": len(orig.drawings),
        "modified_drawing_count": len(mod.drawings),
        "removed_media": removed_media[:MAX_SAMPLES],
        "added_media": added_media[:MAX_SAMPLES],
        "changed_media": changed_media[:MAX_SAMPLES],
    }
    if removed_media or changed_media or len(orig.drawings) != len(mod.drawings):
        unexpected.append({"category": "figures", "severity": "critical", "detail": figure_diff})
    if added_media:
        unexpected.append({"category": "figures_added", "severity": "warning", "detail": figure_diff})

    # --- annotations ------------------------------------------------------ #
    annotation_diff: dict[str, Any] = {}
    if len(orig.comments) != len(mod.comments):
        annotation_diff["comments"] = {"original": len(orig.comments), "modified": len(mod.comments)}
        unexpected.append({"category": "comments", "severity": "critical", "detail": annotation_diff["comments"]})
    else:
        changed_comments = [
            {"id": o["id"], "original": o["text"], "modified": m["text"]}
            for o, m in zip(orig.comments, mod.comments)
            if o["text"] != m["text"]
        ]
        if changed_comments:
            annotation_diff["comments_changed"] = changed_comments[:MAX_SAMPLES]
            unexpected.append({"category": "comments", "severity": "critical", "detail": changed_comments[:MAX_SAMPLES]})

    for name, o_items, m_items in (
        ("footnotes", orig.footnotes, mod.footnotes),
        ("endnotes", orig.endnotes, mod.endnotes),
    ):
        if len(o_items) != len(m_items):
            annotation_diff[name] = {"original": len(o_items), "modified": len(m_items)}
            unexpected.append({"category": name, "severity": "critical", "detail": annotation_diff[name]})
        else:
            changed = [
                {"id": o["id"], "original": o["text"], "modified": m["text"]}
                for o, m in zip(o_items, m_items)
                if o["text"] != m["text"]
            ]
            if changed:
                annotation_diff[f"{name}_changed"] = changed[:MAX_SAMPLES]
                unexpected.append({"category": name, "severity": "critical", "detail": changed[:MAX_SAMPLES]})

    orig_bookmarks = set(orig.bookmarks)
    mod_bookmarks = set(mod.bookmarks)
    lost_bookmarks = sorted(orig_bookmarks - mod_bookmarks)
    if lost_bookmarks:
        annotation_diff["lost_bookmarks"] = lost_bookmarks[:MAX_SAMPLES]
        unexpected.append({"category": "bookmarks", "severity": "critical", "detail": lost_bookmarks[:MAX_SAMPLES]})

    orig_fields = Counter(orig.fields["all"])
    mod_fields = Counter(mod.fields["all"])
    lost_fields = orig_fields - mod_fields
    if lost_fields:
        annotation_diff["lost_fields"] = dict(list(lost_fields.items())[:MAX_SAMPLES])
        unexpected.append({"category": "fields", "severity": "critical", "detail": annotation_diff["lost_fields"]})

    orig_xrefs = Counter(orig.fields["crossrefs"])
    mod_xrefs = Counter(mod.fields["crossrefs"])
    lost_xrefs = orig_xrefs - mod_xrefs
    if lost_xrefs:
        annotation_diff["lost_cross_references"] = dict(list(lost_xrefs.items())[:MAX_SAMPLES])
        unexpected.append(
            {"category": "cross_references", "severity": "critical", "detail": annotation_diff["lost_cross_references"]}
        )

    if len(orig.hyperlinks) != len(mod.hyperlinks):
        annotation_diff["hyperlinks"] = {"original": len(orig.hyperlinks), "modified": len(mod.hyperlinks)}
        unexpected.append({"category": "hyperlinks", "severity": "critical", "detail": annotation_diff["hyperlinks"]})

    if orig.revisions["ins_count"] != mod.revisions["ins_count"] or orig.revisions["del_count"] != mod.revisions["del_count"]:
        annotation_diff["tracked_revisions"] = {
            "original": orig.revisions,
            "modified": mod.revisions,
        }
        unexpected.append(
            {"category": "tracked_revisions", "severity": "critical", "detail": annotation_diff["tracked_revisions"]}
        )

    # --- expected changes -------------------------------------------------- #
    orig_volatile = [p["normalized"] for p in orig.paragraphs if p["volatile"] and p["normalized"]]
    mod_volatile = [p["normalized"] for p in mod.paragraphs if p["volatile"] and p["normalized"]]
    if orig_volatile != mod_volatile:
        expected.append(
            {
                "category": "toc_or_field_refresh",
                "detail": _sequence_diff(orig_volatile, mod_volatile),
            }
        )
    if orig.formatting_fingerprint != mod.formatting_fingerprint:
        expected.append(
            {
                "category": "formatting_normalisation",
                "detail": {
                    "original": orig.formatting_fingerprint,
                    "modified": mod.formatting_fingerprint,
                },
            }
        )
    if orig.formatting_fingerprint["empty_paragraph_count"] != mod.formatting_fingerprint["empty_paragraph_count"]:
        expected.append(
            {
                "category": "empty_paragraph_cleanup",
                "detail": {
                    "original": orig.formatting_fingerprint["empty_paragraph_count"],
                    "modified": mod.formatting_fingerprint["empty_paragraph_count"],
                },
            }
        )

    content_preserved = not unexpected

    return {
        "original_docx": str(orig.path),
        "modified_docx": str(mod.path),
        "generated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "content_preserved": content_preserved,
        "unexpected_changes": unexpected,
        "expected_changes": expected,
        "text_diff": text_diff,
        "token_diff": token_diff,
        "numeric_diff": numeric_diff,
        "table_diff": table_diff,
        "equation_diff": equation_diff,
        "reference_diff": reference_diff,
        "figure_diff": figure_diff,
        "annotation_diff": annotation_diff,
        "metrics": {
            "original": extract_document_fingerprint(orig.path),
            "modified": extract_document_fingerprint(mod.path),
        },
    }
