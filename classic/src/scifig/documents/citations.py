"""Academic citations, BibTeX parsing & bidirectional DOCX citation audit.

Supports GB/T 7714-2015, IEEE, ACM and APA 7th reference formatting (numeric
and author-year modes), DOI syntax validation (plus optional non-blocking
online resolution that never fabricates DOIs), and a read-only Word citation
audit that extracts in-text citations, end-of-document references and Word
REF / CITATION / Zotero / EndNote fields (flagging manager fields as
``preserve_readonly=True`` so formatting never destroys them).
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# LaTeX / BibTeX text cleaning
# ---------------------------------------------------------------------------
_ACCENT_COMBINING = {
    '"': "\u0308",
    "'": "\u0301",
    "`": "\u0300",
    "^": "\u0302",
    "~": "\u0303",
    "=": "\u0304",
    ".": "\u0307",
    "c": "\u0327",
    "v": "\u030c",
    "u": "\u0306",
    "H": "\u030b",
    "k": "\u0328",
    "r": "\u030a",
}

_SPECIAL_LATEX = {
    r"\&": "&",
    r"\%": "%",
    r"\_": "_",
    r"\#": "#",
    r"\$": "$",
    r"\ss": "ß",
    r"\SS": "SS",
    r"\o": "ø",
    r"\O": "Ø",
    r"\ae": "æ",
    r"\AE": "Æ",
    r"\aa": "å",
    r"\AA": "Å",
    r"\l": "ł",
    r"\L": "Ł",
    r"\textendash": "–",
    r"\textemdash": "—",
}


def _decode_latex(text: Any) -> str:
    if text is None:
        return ""
    s = str(text)
    # {\"u}, \"{u}, \"u, {\c c} / \c{c}
    s = re.sub(
        r"\{\\([\"'`^~=\.cvruHk])\s*\{?([A-Za-z])\}?\}",
        lambda m: unicodedata.normalize("NFC", m.group(2) + _ACCENT_COMBINING.get(m.group(1), "")),
        s,
    )
    s = re.sub(
        r"\\([\"'`^~=\.cvruHk])\s*\{([A-Za-z])\}",
        lambda m: unicodedata.normalize("NFC", m.group(2) + _ACCENT_COMBINING.get(m.group(1), "")),
        s,
    )
    s = re.sub(
        r"\\([\"'`^~=\.])\s*([A-Za-z])",
        lambda m: unicodedata.normalize("NFC", m.group(2) + _ACCENT_COMBINING.get(m.group(1), "")),
        s,
    )
    for k in sorted(_SPECIAL_LATEX, key=len, reverse=True):
        s = s.replace(k, _SPECIAL_LATEX[k])
    s = s.replace("{", "").replace("}", "")
    s = s.replace("~", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _strip_outer_braces(s: str) -> str:
    t = s.strip()
    if len(t) >= 2 and t[0] == "{" and t[-1] == "}":
        depth = 0
        balanced = True
        for i, ch in enumerate(t):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and i != len(t) - 1:
                    balanced = False
                    break
        if balanced and depth == 0:
            return t[1:-1].strip()
    return t


def _clean_bib_value(raw: Any) -> str:
    s = _strip_outer_braces(str(raw))
    return _decode_latex(s)


def _split_top_level(text: str, sep: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if depth == 0 and text.startswith(sep, i):
            parts.append(text[start:i].strip())
            i += len(sep)
            start = i
            continue
        i += 1
    parts.append(text[start:].strip())
    return parts


def _split_bib_authors(author_text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    i = 0
    n = len(author_text)
    while i < n:
        ch = author_text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if depth == 0 and ch.isspace():
            m = re.match(r"\s+and\s+", author_text[i:], flags=re.I)
            if m:
                part = author_text[start:i].strip()
                if part:
                    parts.append(part)
                i += m.end()
                start = i
                continue
        i += 1
    tail = author_text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _split_name_tokens(name: str) -> list[str]:
    tokens: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(name):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch.isspace() and depth == 0:
            if name[start:i].strip():
                tokens.append(name[start:i].strip())
            start = i + 1
    if name[start:].strip():
        tokens.append(name[start:].strip())
    return tokens


def _has_cjk(s: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff\uf900-\ufaff]", s or ""))


def _strip_accents(s: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch)
    )


def _normalize_author_key(s: str) -> str:
    s = _strip_accents(str(s or "")).lower()
    s = re.sub(r"\bet\s+al\.?", " ", s)
    s = re.sub(r"[^\w\u3400-\u9fff]+", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------------------
# BibTeX parsing
# ---------------------------------------------------------------------------
def _parse_single_name(raw_name: str) -> dict[str, str]:
    name = raw_name.strip().strip(",").strip()
    if not name:
        return {"family": "", "given": "", "suffix": "", "raw": raw_name}
    comma_parts = _split_top_level(name, ",")
    if len(comma_parts) >= 2:
        family_raw = comma_parts[0].strip()
        if len(comma_parts) >= 3:
            suffix_raw = comma_parts[1].strip()
            given_raw = comma_parts[2].strip()
        else:
            suffix_raw = ""
            given_raw = comma_parts[1].strip()
        family = _decode_latex(family_raw)
        given = _decode_latex(given_raw)
        suffix = _decode_latex(suffix_raw)
    else:
        tokens = _split_name_tokens(name)
        suffix = ""
        if not tokens:
            family, given = "", ""
        elif len(tokens) == 1:
            family = _decode_latex(tokens[0])
            given = ""
        elif tokens[-1].startswith("{") and tokens[-1].endswith("}"):
            # Protected family name, e.g. Blaise {Ag{\"u}era y Arcas}
            family = _decode_latex(_strip_outer_braces(tokens[-1]))
            given = _decode_latex(" ".join(tokens[:-1]))
        elif (
            len(tokens) >= 3
            and tokens[-2][:1].islower()
            and tokens[-2].lower()
            in ("y", "van", "von", "de", "der", "den", "da", "di", "la", "le", "del", "della", "bin", "al", "ter", "ten")
        ):
            family = _decode_latex(" ".join(tokens[-3:]))
            given = _decode_latex(" ".join(tokens[:-3]))
        else:
            family = _decode_latex(tokens[-1])
            given = _decode_latex(" ".join(tokens[:-1]))
    return {"family": family.strip(), "given": given.strip(), "suffix": suffix.strip(), "raw": raw_name}


def _entry_authors(entry: dict[str, Any]) -> list[dict[str, str]]:
    raw = entry.get("_author_raw")
    if not raw:
        raw = _entry_get(entry, "author") or _entry_get(entry, "editor") or ""
    if isinstance(raw, (list, tuple)):
        raw = " and ".join(str(x) for x in raw)
    if not str(raw).strip():
        return []
    return [_parse_single_name(n) for n in _split_bib_authors(str(raw))]


def parse_bibtex(bib_path_or_str: str | Path) -> list[dict[str, Any]]:
    """Parse UTF-8 BibTeX (file path or raw string) into normalised entry dicts."""
    import bibtexparser

    if isinstance(bib_path_or_str, Path):
        text = bib_path_or_str.read_text(encoding="utf-8-sig")
    else:
        s = str(bib_path_or_str)
        text = None
        try:
            p = Path(s)
            if p.is_file():
                try:
                    text = p.read_text(encoding="utf-8-sig")
                except UnicodeDecodeError:
                    text = p.read_text(encoding="gb18030")
        except (OSError, ValueError):
            text = None
        if text is None:
            # Treat as raw BibTeX content when it looks like BibTeX
            if "@" in s and "{" in s:
                text = s
            else:
                raise FileNotFoundError(f"BibTeX file not found and string is not BibTeX content: {s[:120]}")

    library = bibtexparser.parse_string(text)
    entries: list[dict[str, Any]] = []
    for e in getattr(library, "entries", []):
        entry_type = str(getattr(e, "entry_type", "") or "").strip().lower()
        key = str(getattr(e, "key", "") or "").strip()
        item: dict[str, Any] = {
            "key": key,
            "ID": key,
            "entry_type": entry_type,
            "ENTRYTYPE": entry_type,
        }
        fields = getattr(e, "fields_dict", {}) or {}
        for fname, field in fields.items():
            lname = str(fname).strip().lower()
            try:
                raw_val = field.value
            except AttributeError:
                raw_val = str(field)
            if isinstance(raw_val, (list, tuple)):
                raw_val = ", ".join(str(x) for x in raw_val)
            raw_str = str(raw_val).strip()
            if lname == "author":
                item["_author_raw"] = _strip_outer_braces(raw_str)
            item[lname] = _clean_bib_value(raw_str)
        # Provide a normalized author field even if braces were needed for name parsing
        if "author" in item:
            item["author"] = _decode_latex(item.get("_author_raw") or item["author"])
        item["authors_parsed"] = _entry_authors(item)
        entries.append(item)
    return entries


# ---------------------------------------------------------------------------
# Name formatting
# ---------------------------------------------------------------------------
def _initials(given: str, dotted: bool = True) -> str:
    given = _decode_latex(given).strip()
    if not given:
        return ""
    if _has_cjk(given):
        return given
    # Split on whitespace first, preserving hyphen groups
    groups = [g for g in re.split(r"\s+", given) if g]
    out_groups: list[str] = []
    for g in groups:
        subparts = [p for p in re.split(r"[-‐‑–—]", g) if p]
        sub_initials: list[str] = []
        for p in subparts:
            p = p.strip(".\u00b7")
            if not p:
                continue
            # take first letter (including accented)
            ch = p[0].upper()
            if dotted:
                sub_initials.append(ch + ".")
            else:
                sub_initials.append(ch)
        if not sub_initials:
            continue
        if dotted:
            out_groups.append("-".join(sub_initials))
        else:
            out_groups.append("-".join(sub_initials))
    return " ".join(out_groups)


def _format_author_gbt(n: dict[str, str]) -> str:
    family, given = n["family"], n["given"]
    if _has_cjk(family) or _has_cjk(given):
        return family + given
    fam = family.upper()
    ini = _initials(given, dotted=False)
    return f"{fam} {ini}".strip()


def _format_author_initials_first(n: dict[str, str]) -> str:
    family, given = n["family"], n["given"]
    if _has_cjk(family) or _has_cjk(given):
        return family + given
    ini = _initials(given, dotted=True)
    return f"{ini} {family}".strip()


def _format_author_apa(n: dict[str, str]) -> str:
    family, given = n["family"], n["given"]
    if _has_cjk(family) or _has_cjk(given):
        return family + given
    ini = _initials(given, dotted=True)
    return f"{family}, {ini}".strip().rstrip(",")


def _join_authors(authors: list[str], connector: str = "and", oxford: bool = True) -> str:
    if not authors:
        return ""
    if len(authors) == 1:
        return authors[0]
    if len(authors) == 2:
        return f"{authors[0]} {connector} {authors[1]}"
    if oxford:
        return ", ".join(authors[:-1]) + f", {connector} " + authors[-1]
    return ", ".join(authors[:-1]) + f" {connector} " + authors[-1]


def _fmt_authors_gbt(entry: dict[str, Any]) -> str:
    names = _entry_authors(entry)
    if not names:
        return ""
    cjk_any = any(_has_cjk(n["family"] + n["given"]) for n in names)
    shown = names[:3] if len(names) > 3 else names
    out = ", ".join(_format_author_gbt(n) for n in shown)
    if len(names) > 3:
        # Keep a single sentence period: the core builder appends ". " after authors.
        out += ", 等" if cjk_any else ", et al"
    return out


def _fmt_authors_ieee(entry: dict[str, Any]) -> str:
    names = _entry_authors(entry)
    if not names:
        return ""
    if len(names) > 6:
        return _format_author_initials_first(names[0]) + " et al."
    return _join_authors([_format_author_initials_first(n) for n in names], connector="and", oxford=True)


def _fmt_authors_acm(entry: dict[str, Any]) -> str:
    names = _entry_authors(entry)
    if not names:
        return ""
    return _join_authors([_format_author_initials_first(n) for n in names], connector="and", oxford=True)


def _fmt_authors_apa(entry: dict[str, Any]) -> str:
    names = _entry_authors(entry)
    if not names:
        return ""
    formatted = [_format_author_apa(n) for n in names]
    if len(formatted) > 20:
        return ", ".join(formatted[:19]) + ", ... " + formatted[-1]
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) == 2:
        return f"{formatted[0]}, & {formatted[1]}"
    return ", ".join(formatted[:-1]) + ", & " + formatted[-1]


# ---------------------------------------------------------------------------
# DOI helpers
# ---------------------------------------------------------------------------
def _normalize_doi(doi: Any) -> str:
    s = "" if doi is None else str(doi).strip()
    s = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)", "", s, flags=re.I)
    return s.strip().rstrip(".。,，")


_DOI_RE = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")


def validate_doi_syntax(doi: Any) -> bool:
    """Validate DOI syntax only (does not claim the DOI is registered)."""
    if doi is None:
        return False
    s = _normalize_doi(doi)
    if not s or any(ch.isspace() for ch in s):
        return False
    return bool(_DOI_RE.match(s))


def verify_doi_online(doi: Any, timeout_s: float = 5.0) -> dict[str, Any]:
    """Optional non-blocking DOI existence check via doi.org handle API.

    Never raises and never fabricates a DOI; network failures return
    ``status='network_error'`` with ``verified=False``.
    """
    raw = "" if doi is None else str(doi).strip()
    norm = _normalize_doi(raw)
    result: dict[str, Any] = {
        "doi": norm,
        "raw": raw,
        "syntax_valid": validate_doi_syntax(norm),
        "online_checked": False,
        "verified": False,
        "status": "invalid_syntax",
        "http_status": None,
        "error": None,
    }
    if not result["syntax_valid"]:
        return result
    url = "https://doi.org/api/handles/" + urllib.parse.quote(norm, safe="/")
    try:
        req = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "SciFig/3.1 (DOI syntax/availability check)"},
        )
        with urllib.request.urlopen(req, timeout=float(timeout_s)) as resp:  # nosec - fixed doi.org host
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="replace")
            result["online_checked"] = True
            result["http_status"] = status
            data = json.loads(body) if body.strip().startswith("{") else {}
            exists = status == 200 and int(data.get("responseCode", 0)) == 1
            result["verified"] = bool(exists)
            result["status"] = "verified" if exists else "not_found"
            return result
    except urllib.error.HTTPError as exc:
        result["online_checked"] = True
        result["http_status"] = getattr(exc, "code", None)
        result["status"] = "not_found" if getattr(exc, "code", None) == 404 else "http_error"
        result["error"] = f"HTTPError: {exc}"
        return result
    except Exception as exc:  # noqa: BLE001 - non-blocking by design
        result["online_checked"] = True
        result["status"] = "network_error"
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result


# ---------------------------------------------------------------------------
# Reference formatting: GB/T 7714-2015, IEEE, ACM, APA 7
# ---------------------------------------------------------------------------
def _norm_style(style: str) -> str:
    s = re.sub(r"[\s/_-]+", "", str(style or "").strip().lower())
    if s in ("gbt7714", "gbt77142015", "gbt", "gb7714", "gb77142015", "gbt7714—2015"):
        return "gbt7714"
    if s in ("ieee",):
        return "ieee"
    if s in ("acm",):
        return "acm"
    if s in ("apa", "apa7", "apa7th", "apa7thedition"):
        return "apa"
    raise ValueError(f"Unsupported citation style: {style!r}. Use gbt7714, ieee, acm or apa.")


def _entry_get(entry: dict[str, Any], key: str, default: str = "") -> str:
    if key in entry and entry[key] is not None:
        return str(entry[key]).strip()
    low = key.lower()
    for k, v in entry.items():
        if str(k).lower() == low and v is not None:
            return str(v).strip()
    return default


def _entry_type(entry: dict[str, Any]) -> str:
    t = _entry_get(entry, "entry_type") or _entry_get(entry, "entrytype") or _entry_get(entry, "type")
    return t.lower().strip()


def _entry_year(entry: dict[str, Any]) -> str:
    y = _entry_get(entry, "year")
    if not y:
        date = _entry_get(entry, "date")
        m = re.search(r"(19|20)\d{2}", date)
        return m.group(0) if m else ""
    return y


def _entry_title(entry: dict[str, Any]) -> str:
    return _entry_get(entry, "title")


def _entry_doi(entry: dict[str, Any]) -> str:
    return _normalize_doi(_entry_get(entry, "doi"))


def _norm_pages(pages: str, style: str) -> str:
    if not pages:
        return ""
    p = pages.replace("–", "-").replace("—", "-").replace("−", "-")
    p = re.sub(r"\s*-+\s*", "-", p)
    if style == "gbt7714":
        return p
    return p.replace("-", "–")


def _end_period(s: str) -> str:
    s = s.rstrip()
    if not s:
        return s
    if s.endswith((".", "?", "!", "。", "！", "？")):
        return s
    return s + "."


def _gbt_core(entry: dict[str, Any]) -> str:
    et = _entry_type(entry)
    authors = _fmt_authors_gbt(entry)
    title = _entry_title(entry).rstrip(".")
    year = _entry_year(entry)
    doi = _entry_doi(entry)
    url = _entry_get(entry, "url")
    vol = _entry_get(entry, "volume")
    issue = _entry_get(entry, "number") or _entry_get(entry, "issue")
    pages = _norm_pages(_entry_get(entry, "pages"), "gbt7714")
    addr = _entry_get(entry, "address")
    pub = _entry_get(entry, "publisher")
    lead = f"{authors}. " if authors else ""

    if et in ("article", "journal"):
        s = f"{lead}{title}[J]. {_entry_get(entry, 'journal')}, {year}"
        if vol:
            s += f", {vol}"
        if issue:
            s += f"({issue})"
        if pages:
            s += f": {pages}"
        s = _end_period(s)
    elif et in ("inproceedings", "conference", "proceedings"):
        booktitle = _entry_get(entry, "booktitle") or _entry_get(entry, "journal")
        s = f"{lead}{title}[C]"
        if booktitle:
            s += f"//{booktitle}"
        s += ". "
        loc = f"{addr}: {pub}" if (addr and pub) else (addr or pub)
        if loc:
            s += f"{loc}, {year}"
        else:
            s += f"{year}"
        if pages:
            s += f": {pages}"
        s = _end_period(s)
    elif et in ("book",):
        s = f"{lead}{title}[M]."
        loc = f"{addr}: {pub}" if (addr and pub) else (addr or pub)
        if loc:
            s += f" {loc}, {year}."
        else:
            s += f" {year}."
    elif et in ("incollection", "inbook"):
        booktitle = _entry_get(entry, "booktitle") or _entry_get(entry, "journal")
        s = f"{lead}{title}[M]"
        if booktitle:
            s += f"//{booktitle}"
        s += ". "
        loc = f"{addr}: {pub}" if (addr and pub) else (addr or pub)
        s += (f"{loc}, {year}" if loc else f"{year}")
        if pages:
            s += f": {pages}"
        s = _end_period(s)
    elif et in ("phdthesis", "mastersthesis", "thesis"):
        school = _entry_get(entry, "school") or _entry_get(entry, "institution") or pub
        s = f"{lead}{title}[D]."
        loc = f"{addr}: {school}" if (addr and school) else (school or addr)
        s = _end_period(f"{s} {loc}, {year}" if loc else f"{s} {year}")
    elif et in ("techreport", "report"):
        inst = _entry_get(entry, "institution") or _entry_get(entry, "school") or pub
        s = f"{lead}{title}[R]."
        s = _end_period(f"{s} {inst}, {year}" if inst else f"{s} {year}")
    elif et in ("misc", "online", "electronic", "webpage", "unpublished"):
        marker = "[EB/OL]" if et in ("misc", "online", "electronic", "webpage") else "[Z]"
        s = f"{lead}{title}{marker}. ({year})."
        if url:
            s += f" {url}."
    else:
        s = f"{lead}{title}[Z]. {year}."
        if pub:
            s += f" {pub}."

    s = s.strip()
    if doi:
        if not s.endswith("."):
            s += "."
        s += f" DOI: {doi}."
    elif url and et not in ("misc", "online", "electronic", "webpage", "unpublished") and url not in s:
        if not s.endswith("."):
            s += "."
        s += f" {url}."
    return s


def _ieee_core(entry: dict[str, Any]) -> str:
    et = _entry_type(entry)
    authors = _fmt_authors_ieee(entry)
    title = _entry_title(entry).rstrip(".")
    year = _entry_year(entry)
    doi = _entry_doi(entry)
    url = _entry_get(entry, "url")
    vol = _entry_get(entry, "volume")
    issue = _entry_get(entry, "number") or _entry_get(entry, "issue")
    pages = _norm_pages(_entry_get(entry, "pages"), "ieee")
    pp = ("pp. " if ("–" in pages or "-" in pages) else "p. ") + pages if pages else ""
    lead = f"{authors}, " if authors else ""
    if et in ("article", "journal"):
        s = f'{lead}"{title}," {_entry_get(entry, "journal")}'
        if vol:
            s += f", vol. {vol}"
        if issue:
            s += f", no. {issue}"
        if pp:
            s += f", {pp}"
        if year:
            s += f", {year}"
        if doi:
            s += f", doi: {doi}"
        s = _end_period(s)
    elif et in ("inproceedings", "conference", "proceedings"):
        booktitle = _entry_get(entry, "booktitle") or _entry_get(entry, "journal")
        s = f'{lead}"{title},"'
        if booktitle:
            s += f" in {booktitle}"
        if pp:
            s += f", {pp}"
        if year:
            s += f", {year}"
        if doi:
            s += f", doi: {doi}"
        s = _end_period(s)
    elif et == "book":
        pub = _entry_get(entry, "publisher")
        addr = _entry_get(entry, "address")
        loc = f"{addr}: {pub}" if (addr and pub) else (pub or addr)
        edition = _entry_get(entry, "edition")
        s = f"{authors + ', ' if authors else ''}{title}"
        if edition:
            s += f", {edition} ed."
        if loc and year:
            s += f". {loc}, {year}."
        elif year:
            s += f". {year}."
        else:
            s = _end_period(s)
        if doi:
            s = s.rstrip(".") + f", doi: {doi}."
    elif et in ("phdthesis", "mastersthesis", "thesis", "techreport", "report"):
        kind = "Ph.D. dissertation" if et == "phdthesis" else ("M.S. thesis" if et == "mastersthesis" else ("Thesis" if et == "thesis" else "Tech. Rep."))
        school = _entry_get(entry, "school") or _entry_get(entry, "institution") or _entry_get(entry, "publisher")
        s = f'{lead}"{title}," {kind}'
        if school:
            s += f", {school}"
        if year:
            s += f", {year}"
        s = _end_period(s)
    else:
        s = f'{lead}"{title},"'
        if url:
            s += f" {url},"
        if year:
            s += f" {year}"
        if doi:
            s += f", doi: {doi}"
        s = _end_period(s)
        if url and url not in s:
            s += f" [Online]. Available: {url}"
    return s


def _acm_core(entry: dict[str, Any]) -> str:
    et = _entry_type(entry)
    authors = _fmt_authors_acm(entry)
    title = _entry_title(entry).rstrip(".")
    year = _entry_year(entry) or "n.d."
    doi = _entry_doi(entry)
    url = _entry_get(entry, "url")
    vol = _entry_get(entry, "volume")
    issue = _entry_get(entry, "number") or _entry_get(entry, "issue")
    pages = _norm_pages(_entry_get(entry, "pages"), "acm")
    lead = f"{authors}. " if authors else ""
    if et in ("article", "journal"):
        s = f"{lead}{year}. {title}. {_entry_get(entry, 'journal')}"
        if vol:
            s += f" {vol}"
        if issue:
            s += f", {issue}"
        if pages:
            s += f" ({year}), {pages}"
        elif year:
            s += f" ({year})"
        s = _end_period(s)
    elif et in ("inproceedings", "conference", "proceedings"):
        booktitle = _entry_get(entry, "booktitle") or _entry_get(entry, "journal")
        s = f"{lead}{year}. {title}."
        if booktitle:
            s += f" In {booktitle}"
        if pages:
            s += f", {pages}"
        if year:
            s += f" ({year})"
        s = _end_period(s)
    elif et == "book":
        pub = _entry_get(entry, "publisher")
        addr = _entry_get(entry, "address")
        s = f"{lead}{year}. {title}."
        loc = ", ".join(x for x in (pub, addr) if x)
        if loc:
            s += f" {loc}."
    else:
        s = f"{lead}{year}. {title}."
        if url:
            s += f" {url}."
    if doi:
        s = s.rstrip(".") + f". https://doi.org/{doi}"
    elif url and url not in s:
        if not s.endswith("."):
            s += "."
        s += f" {url}"
    return s


def _apa_core(entry: dict[str, Any]) -> str:
    et = _entry_type(entry)
    authors = _fmt_authors_apa(entry)
    title = _entry_title(entry).rstrip(".")
    year = _entry_year(entry) or "n.d."
    doi = _entry_doi(entry)
    url = _entry_get(entry, "url")
    vol = _entry_get(entry, "volume")
    issue = _entry_get(entry, "number") or _entry_get(entry, "issue")
    pages = _norm_pages(_entry_get(entry, "pages"), "apa")
    lead = f"{authors} " if authors else ""
    if et in ("article", "journal"):
        s = f"{lead}({year}). {title}. {_entry_get(entry, 'journal')}"
        if vol:
            s += f", {vol}"
        if issue:
            s += f"({issue})"
        if pages:
            s += f", {pages}"
        s = _end_period(s)
    elif et in ("inproceedings", "conference", "proceedings"):
        booktitle = _entry_get(entry, "booktitle") or _entry_get(entry, "journal")
        s = f"{lead}({year}). {title}."
        if booktitle:
            s += f" In {booktitle}"
        if pages:
            s += f" (pp. {pages})"
        pub = _entry_get(entry, "publisher")
        if pub:
            s += f". {pub}"
        s = _end_period(s)
    elif et == "book":
        edition = _entry_get(entry, "edition")
        s = f"{lead}({year}). {title}."
        if edition:
            s += f" ({edition} ed.)."
        pub = _entry_get(entry, "publisher")
        if pub:
            s += f" {pub}."
    elif et in ("phdthesis", "mastersthesis", "thesis"):
        kind = "Doctoral dissertation" if et == "phdthesis" else "Master's thesis"
        school = _entry_get(entry, "school") or _entry_get(entry, "institution")
        s = f"{lead}({year}). {title} [{kind}"
        if school:
            s += f", {school}"
        s += "]."
    elif et in ("techreport", "report"):
        inst = _entry_get(entry, "institution") or _entry_get(entry, "publisher")
        s = f"{lead}({year}). {title}"
        if inst:
            s += f" ({inst})"
        s += "."
    else:
        s = f"{lead}({year}). {title}."
        if url:
            s += f" {url}"
    s = s.strip()
    if doi:
        s += f" https://doi.org/{doi}"
    elif url and url not in s:
        s += f" {url}"
    return s


def format_reference(
    entry: dict[str, Any],
    style: str = "gbt7714",
    index: int = 1,
    mode: str | None = None,
) -> str:
    """Format one reference entry in GB/T 7714-2015, IEEE, ACM or APA 7th.

    Default modes: numeric ``[index] ...`` for gbt7714 / ieee / acm and
    author-year (no numeric prefix) for apa. Pass ``mode="author-year"`` or
    ``mode="numeric"`` to force either mode.
    """
    key = _norm_style(style)
    mode_norm = None
    if mode is not None:
        m = str(mode).strip().lower().replace("_", "-")
        mode_norm = "numeric" if m in ("numeric", "sequential", "number", "顺序编码") else "author-year"
    if mode_norm is None:
        mode_norm = "author-year" if key == "apa" else "numeric"

    if key == "gbt7714":
        core = _gbt_core(entry)
    elif key == "ieee":
        core = _ieee_core(entry)
    elif key == "acm":
        core = _acm_core(entry)
    else:
        core = _apa_core(entry)
    if mode_norm == "numeric":
        return f"[{int(index)}] {core}"
    return core


def format_reference_list(
    entries: list[dict[str, Any]], style: str = "gbt7714", mode: str | None = None
) -> list[str]:
    return [format_reference(e, style=style, index=i + 1, mode=mode) for i, e in enumerate(entries)]


# ---------------------------------------------------------------------------
# DOCX citation audit (read-only)
# ---------------------------------------------------------------------------
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _wq(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _para_text(p_el: Any) -> str:
    return "".join(t.text or "" for t in p_el.iter(_wq("t")))


def _classify_field(instr: str) -> dict[str, Any] | None:
    raw = "" if instr is None else str(instr).strip()
    if not raw:
        return None
    upper = raw.upper()
    rec: dict[str, Any] | None = None
    if "ZOTERO_ITEM" in upper:
        rec = {"field_type": "zotero_item", "manager": "Zotero", "is_manager_field": True}
    elif "ZOTERO_BIBL" in upper:
        rec = {"field_type": "zotero_bibliography", "manager": "Zotero", "is_manager_field": True}
    elif "ZOTERO_" in upper:
        rec = {"field_type": "zotero_other", "manager": "Zotero", "is_manager_field": True}
    elif "EN.CITE" in upper:
        rec = {"field_type": "endnote_citation", "manager": "EndNote", "is_manager_field": True}
    elif "EN.REFLIST" in upper or "EN.BIBLIO" in upper:
        rec = {"field_type": "endnote_bibliography", "manager": "EndNote", "is_manager_field": True}
    elif "ADDIN EN." in upper:
        rec = {"field_type": "endnote_other", "manager": "EndNote", "is_manager_field": True}
    elif re.match(r"^\s*REF\b", raw, flags=re.I):
        m = re.match(r"^\s*REF\s+[\"']?([^\s\"'\\]+)", raw, flags=re.I)
        rec = {
            "field_type": "word_ref",
            "manager": "Word",
            "is_manager_field": False,
            "target": m.group(1) if m else None,
        }
    elif re.match(r"^\s*CITATION\b", raw, flags=re.I):
        rest = raw[len(re.match(r"^\s*CITATION", raw, flags=re.I).group(0)) :]
        key_part = rest.split("\\")[0].strip()
        keys = [k.strip('"') for k in key_part.split() if k.strip('"')]
        rec = {
            "field_type": "word_citation",
            "manager": "Word",
            "is_manager_field": False,
            "keys": keys,
        }
    else:
        return None
    rec["instruction"] = raw
    rec["preserve_readonly"] = True
    # Best-effort Zotero CSL JSON metadata extraction
    if rec["field_type"] == "zotero_item" and "{" in raw:
        try:
            obj, _ = json.JSONDecoder().raw_decode(raw[raw.index("{") :])
            items = obj.get("citationItems") if isinstance(obj, dict) else None
            if isinstance(items, list):
                rec["zotero_citation_item_count"] = len(items)
                rec["zotero_citation_titles"] = [
                    str((it.get("itemData") or {}).get("title"))
                    for it in items
                    if isinstance(it, dict) and isinstance(it.get("itemData"), dict) and (it.get("itemData") or {}).get("title")
                ]
        except Exception:
            pass
    return rec


def _extract_paragraph_fields(p_el: Any, block_index: int) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    depth = 0
    recording = False
    instr_parts: list[str] = []

    def finalize(text: str) -> None:
        cls = _classify_field(text)
        if cls is None:
            return
        cls["block_index"] = block_index
        fields.append(cls)

    for el in p_el.iter():
        tag = el.tag
        if tag == _wq("fldChar"):
            ftype = (el.get(_wq("fldCharType")) or "").strip()
            if ftype == "begin":
                if depth == 0:
                    recording = True
                    instr_parts = []
                depth += 1
            elif ftype == "end":
                depth = max(0, depth - 1)
                if depth == 0 and recording:
                    finalize("".join(instr_parts))
                    recording = False
                    instr_parts = []
        elif tag == _wq("instrText"):
            txt = el.text or ""
            if recording:
                instr_parts.append(txt)
            elif txt.strip():
                finalize(txt)
        elif tag == _wq("fldSimple"):
            finalize(el.get(_wq("instr")) or "")
    return fields


def _collect_blocks(doc: Any) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []

    def add_para(p_el: Any, in_table: bool) -> None:
        idx = len(blocks)
        blocks.append(
            {
                "index": idx,
                "el": p_el,
                "text": _para_text(p_el),
                "in_table": in_table,
                "fields": _extract_paragraph_fields(p_el, idx),
            }
        )

    for child in doc.element.body.iterchildren():
        if not isinstance(child.tag, str):
            continue
        if child.tag == _wq("p"):
            add_para(child, False)
        elif child.tag == _wq("tbl"):
            for p in child.iter(_wq("p")):
                add_para(p, True)
    return blocks


def _is_ref_heading(text: str) -> bool:
    t = re.sub(r"\s+", " ", (text or "").strip())
    return bool(
        re.match(
            r"^(?:\d+(?:\.\d+)*[\.、]?\s*)?(?:参考文献|主要参考文献|references?|bibliography)\s*[:：]?\s*$",
            t,
            flags=re.I,
        )
    )


def _is_stop_heading(text: str) -> bool:
    t = re.sub(r"\s+", " ", (text or "").strip())
    return bool(
        re.match(
            r"^(?:\d+(?:\.\d+)*[\.、]?\s*)?(?:附录|致谢|作者简介|acknowledg(?:e)?ments?|appendix|about the author)\b",
            t,
            flags=re.I,
        )
    )


def _context(text: str, start: int, end: int, radius: int = 36) -> str:
    a = max(0, start - radius)
    b = min(len(text), end + radius)
    return text[a:b].replace("\n", " ")


_NUM_BRACKET_RE = re.compile(r"\[(\d+(?:\s*[-,–—]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-,–—]\s*\d+)?)*)\]")


def _extract_numeric_citations(scan_blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    occ: list[dict[str, Any]] = []
    for b in scan_blocks:
        text = b["text"]
        for m in _NUM_BRACKET_RE.finditer(text):
            inner = m.group(1)
            numbers: list[int] = []
            valid = True
            for part in inner.split(","):
                part = part.strip()
                rm = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", part)
                if rm:
                    a, c = int(rm.group(1)), int(rm.group(2))
                    if abs(c - a) > 200:
                        valid = False
                        break
                    step = 1 if c >= a else -1
                    numbers.extend(range(a, c + step, step))
                elif part.isdigit():
                    numbers.append(int(part))
                else:
                    valid = False
                    break
            if not valid or not numbers:
                continue
            occ.append(
                {
                    "raw": m.group(0),
                    "numbers": numbers,
                    "block_index": b["index"],
                    "in_table": b["in_table"],
                    "context": _context(text, m.start(), m.end()),
                }
            )
    return occ


_PAREN_YEAR_RE = re.compile(r"\(([^()]{1,500}?(?:19|20)\d{2}[a-z]?[^()]{0,120}?)\)")
_PAREN_PART_RE = re.compile(r"^\s*([^,，]+?)\s*[,，]\s*((?:19|20)\d{2})([a-z]?)(?:\s*,.*)?$")
_NARRATIVE_RE = re.compile(
    r"(?<![\w])([A-Z][A-Za-zÀ-ÿ'\-]+(?:\s+(?:et al\.|&\s+[A-Z][A-Za-zÀ-ÿ'\-]+|and\s+[A-Z][A-Za-zÀ-ÿ'\-]+))?|[\u3400-\u9fff]{2,4})\s*\(((?:19|20)\d{2})[a-z]?\)"
)
_AY_EXCLUDE_AUTHORS = {
    "table", "figure", "fig", "eq", "equation", "section", "chapter", "appendix",
    "algorithm", "theorem", "lemma", "definition", "proposition", "page", "vol",
    "year", "in", "since", "from", "until", "between",
}


def _clean_ay_author(author: str) -> str:
    a = author.strip()
    a = re.sub(r"^(?:e\.g\.,?|i\.e\.,?|see|cf\.|also|详见|参见)\s*", "", a, flags=re.I).strip()
    a = re.sub(r"\s+et\s+al\.?$", "", a, flags=re.I).strip()
    # first author only for multi-author parentheticals
    a = re.split(r"\s*(?:&|\band\b|等)\s*", a)[0].strip(" .,;")
    return a


def _extract_author_year_citations(scan_blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    occ: list[dict[str, Any]] = []
    for b in scan_blocks:
        text = b["text"]
        for m in _PAREN_YEAR_RE.finditer(text):
            content = m.group(1)
            parts = re.split(r"[;；]", content)
            for part in parts:
                part_clean = re.sub(
                    r"^\s*(?:e\.g\.,?|i\.e\.,?|see|cf\.|also)\s*", "", part.strip(), flags=re.I
                )
                pm = _PAREN_PART_RE.match(part_clean)
                if not pm:
                    continue
                author_raw = pm.group(1).strip()
                year = pm.group(2)
                author = _clean_ay_author(author_raw)
                if not author or not re.search(r"[A-Za-z\u3400-\u9fff]", author):
                    continue
                if author.lower() in _AY_EXCLUDE_AUTHORS:
                    continue
                key = _normalize_author_key(author)
                if not key:
                    continue
                occ.append(
                    {
                        "raw": m.group(0),
                        "part_raw": part.strip(),
                        "author": author,
                        "author_key": key,
                        "year": year,
                        "year_suffix": pm.group(3) or "",
                        "style": "parenthetical",
                        "block_index": b["index"],
                        "in_table": b["in_table"],
                        "context": _context(text, m.start(), m.end()),
                    }
                )
        # narrative citations: Author (2024) / Author et al. (2024)
        for m in _NARRATIVE_RE.finditer(text):
            author_raw = m.group(1)
            author = _clean_ay_author(author_raw)
            if not author or author.lower() in _AY_EXCLUDE_AUTHORS:
                continue
            key = _normalize_author_key(author)
            if not key:
                continue
            occ.append(
                {
                    "raw": m.group(0),
                    "part_raw": m.group(0),
                    "author": author,
                    "author_key": key,
                    "year": m.group(2),
                    "year_suffix": "",
                    "style": "narrative",
                    "block_index": b["index"],
                    "in_table": b["in_table"],
                    "context": _context(text, m.start(), m.end()),
                }
            )
    return occ


def _ref_author_year(text: str) -> tuple[str, str]:
    t = re.sub(r"^\s*\[\d+\]\s*", "", text or "").strip()
    year = ""
    family = ""
    m_aya = re.search(r"\((\d{4})[a-z]?\)", t)
    if m_aya:
        year = m_aya.group(1)
        author_zone = t[: m_aya.start()].strip(" .;:,")
        first_author = author_zone.split("&")[0].split(",")[0].strip()
        family = first_author
    else:
        y = re.search(r"\b((?:19|20)\d{2})\b", t)
        if y:
            year = y.group(1)
        # IEEE style "[1] R. E. Kalman, ..." vs GB/T "KALMAN R E. ..."
        m_idx = re.match(r"^\[(\d+)\]\s*(.+)$", t, re.S)
        rest = m_idx.group(2) if m_idx else t
        if re.match(r"^[A-Z]\.\s", rest):
            first_author = rest.split(",")[0].strip()
            toks = re.split(r"\s+and\s+", first_author)[0].split()
            family = toks[-1] if toks else ""
        else:
            m_dot = re.match(r"^(.*?)\.\s", rest, re.S)
            author_zone = m_dot.group(1) if m_dot else rest
            first_author = author_zone.split(",")[0].strip()
            if _has_cjk(first_author):
                family = first_author
            else:
                toks = first_author.split()
                if len(toks) >= 2 and all(len(re.sub(r"[^A-Za-z]", "", x)) <= 2 for x in toks[1:]):
                    family = toks[0]
                else:
                    family = toks[-1] if toks else ""
    return _normalize_author_key(family), year


def _extract_reference_entries(blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[int], int | None]:
    h_idx: int | None = None
    for i, b in enumerate(blocks):
        if _is_ref_heading(b["text"]):
            h_idx = i
            break
    entries: list[dict[str, Any]] = []
    ref_block_indices: set[int] = set()
    numbered_pattern = re.compile(r"^\s*\[(\d+)\]\s*(.*)$", re.S)

    if h_idx is not None:
        end = len(blocks)
        for i in range(h_idx + 1, len(blocks)):
            if _is_stop_heading(blocks[i]["text"]):
                end = i
                break
        region = [b for b in blocks[h_idx + 1 : end] if b["text"].strip()]
        has_numbered = any(numbered_pattern.match(b["text"].strip()) for b in region)
        if has_numbered:
            current: dict[str, Any] | None = None
            for b in region:
                t = b["text"].strip()
                m = numbered_pattern.match(t)
                if m:
                    current = {
                        "index": int(m.group(1)),
                        "ordinal": len(entries) + 1,
                        "text": m.group(2).strip(),
                        "block_indices": [b["index"]],
                        "in_table": b["in_table"],
                    }
                    entries.append(current)
                    ref_block_indices.add(b["index"])
                elif current is not None:
                    current["text"] = (current["text"] + " " + t).strip()
                    current["block_indices"].append(b["index"])
                    ref_block_indices.add(b["index"])
                else:
                    current = {
                        "index": None,
                        "ordinal": len(entries) + 1,
                        "text": re.sub(r"^\s*\[\d+\]\s*", "", t),
                        "block_indices": [b["index"]],
                        "in_table": b["in_table"],
                    }
                    entries.append(current)
                    ref_block_indices.add(b["index"])
        else:
            for b in region:
                t = b["text"].strip()
                entries.append(
                    {
                        "index": None,
                        "ordinal": len(entries) + 1,
                        "text": t,
                        "block_indices": [b["index"]],
                        "in_table": b["in_table"],
                    }
                )
                ref_block_indices.add(b["index"])
    else:
        non_empty = [b for b in blocks if b["text"].strip()]
        suffix: list[dict[str, Any]] = []
        for b in reversed(non_empty):
            if numbered_pattern.match(b["text"].strip()):
                suffix.append(b)
            else:
                break
        suffix.reverse()
        for b in suffix:
            m = numbered_pattern.match(b["text"].strip())
            if not m:
                continue
            entries.append(
                {
                    "index": int(m.group(1)),
                    "ordinal": len(entries) + 1,
                    "text": m.group(2).strip(),
                    "block_indices": [b["index"]],
                    "in_table": b["in_table"],
                }
            )
            ref_block_indices.add(b["index"])
    for e in entries:
        e["author_key"], e["year"] = _ref_author_year(e["text"])
    return entries, ref_block_indices, h_idx


_MALFORMED_DOI_PREFIX_RE = re.compile(
    r"(?i)(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)([^\s,;，；。]+)"
)
_BARE_DOI_LIKE_RE = re.compile(r"(?<![:/])\b(10\.\d{2,9}/[^\s,;，；。]+)")


def _scan_dois(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for m in _MALFORMED_DOI_PREFIX_RE.finditer(text):
        cand = m.group(1).rstrip(".,;:)]}\"'”’")
        key = (m.start(), cand)
        if key in seen:
            continue
        seen.add(key)
        found.append({"doi": cand, "start": m.start(), "end": m.end(), "from_prefix": True})
    for m in _BARE_DOI_LIKE_RE.finditer(text):
        cand = m.group(1).rstrip(".,;:)]}\"'”’")
        key = (m.start(), cand)
        if key in seen:
            continue
        # Skip bare matches already covered by a prefix match with same text
        if any(f["doi"] == cand and abs(f["start"] - m.start()) < 60 for f in found):
            continue
        seen.add(key)
        found.append({"doi": cand, "start": m.start(), "end": m.end(), "from_prefix": False})
    return found


def audit_docx_citations(docx_path: str | Path, bib_path: str | Path | None = None) -> dict[str, Any]:
    """Read-only bidirectional citation & field audit of a Word ``.docx``."""
    from docx import Document

    path = Path(docx_path)
    report: dict[str, Any] = {
        "docx": str(path),
        "bib_path": str(bib_path) if bib_path is not None else None,
        "ok": False,
        "summary": {},
        "in_text_citations": {"numeric": [], "author_year": []},
        "reference_entries": [],
        "missing_references": [],
        "uncited_references": [],
        "order_warnings": [],
        "reference_numbering_warnings": [],
        "malformed_dois": [],
        "missing_mandatory_fields": [],
        "fields": [],
        "fields_by_type": {},
        "manager_fields": [],
        "preserve_readonly_fields": [],
        "zotero_fields": [],
        "endnote_fields": [],
        "word_ref_fields": [],
        "word_citation_fields": [],
        "warnings": [],
        "bib_audit": None,
    }
    if not path.is_file():
        report["warnings"].append(f"FILE_NOT_FOUND: {path}")
        return report

    doc = Document(str(path))
    blocks = _collect_blocks(doc)
    refs, ref_block_indices, h_idx = _extract_reference_entries(blocks)

    # In-text scanning excludes reference-list region/blocks
    if h_idx is not None:
        scan_blocks = [b for b in blocks if b["index"] < h_idx]
    else:
        scan_blocks = [b for b in blocks if b["index"] not in ref_block_indices]

    # Fields across all blocks
    fields: list[dict[str, Any]] = []
    for b in blocks:
        fields.extend(b["fields"])
    fields_by_type: dict[str, list[dict[str, Any]]] = {}
    for f in fields:
        fields_by_type.setdefault(f["field_type"], []).append(f)
    manager_fields = [f for f in fields if f.get("is_manager_field")]
    preserve_fields = [f for f in fields if f.get("preserve_readonly")]
    if manager_fields:
        report["warnings"].append(
            "CITATION_MANAGER_FIELDS_PRESENT: "
            f"{len(manager_fields)} Zotero/EndNote field(s) marked preserve_readonly=True; "
            "formatting must never unlink, flatten or regenerate these fields."
        )

    numeric_occ = _extract_numeric_citations(scan_blocks)
    ay_occ = _extract_author_year_citations(scan_blocks)

    # Numeric bidirectional check
    listed_indices = sorted(e["index"] for e in refs if e["index"] is not None)
    cited_indices = sorted({n for c in numeric_occ for n in c["numbers"]})
    first_seen: list[int] = []
    for c in numeric_occ:
        for n in c["numbers"]:
            if n not in first_seen:
                first_seen.append(n)
    order_warnings: list[str] = []
    if first_seen:
        expected_order = list(range(1, len(first_seen) + 1))
        if first_seen != expected_order:
            order_warnings.append(
                f"Non-sequential first-appearance citation order: {first_seen}; expected {expected_order}"
            )
    ref_num_warnings: list[str] = []
    if listed_indices:
        if listed_indices != sorted(listed_indices):
            ref_num_warnings.append(f"Reference list is not in ascending numerical order: {listed_indices}")
        expected_refs = list(range(1, len(listed_indices) + 1))
        if listed_indices != expected_refs:
            ref_num_warnings.append(
                f"Reference list numbering is not contiguous from [1]: {listed_indices}; expected {expected_refs}"
            )
    # Duplicated reference indices
    if len(listed_indices) != len({e["index"] for e in refs if e["index"] is not None}):
        ref_num_warnings.append("Duplicate reference numbers detected in the reference list")

    # Author-year cited keys
    ay_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    ay_key_order: list[tuple[str, str]] = []
    for c in ay_occ:
        key = (c["author_key"], c["year"])
        if key not in ay_by_key:
            ay_by_key[key] = c
            ay_key_order.append(key)
    ref_keys: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for e in refs:
        if e.get("author_key") and e.get("year"):
            ref_keys.setdefault((e["author_key"], e["year"]), []).append(e)

    # Missing references: cited in text but missing from reference list
    missing: list[dict[str, Any]] = []
    for idx in sorted(set(cited_indices) - set(listed_indices)):
        occs = [c["raw"] for c in numeric_occ if idx in c["numbers"]]
        missing.append(
            {
                "type": "numeric",
                "index": idx,
                "reason": "cited_in_text_but_missing_from_reference_list",
                "citations": occs,
            }
        )
    for key in ay_key_order:
        if key not in ref_keys:
            c = ay_by_key[key]
            missing.append(
                {
                    "type": "author_year",
                    "author": c["author"],
                    "year": c["year"],
                    "author_key": key[0],
                    "reason": "cited_in_text_but_missing_from_reference_list",
                    "citation": c["raw"],
                }
            )

    # Uncited references: listed but never cited in text
    uncited: list[dict[str, Any]] = []
    has_numbered_refs = any(e["index"] is not None for e in refs)
    if numeric_occ or has_numbered_refs:
        for e in refs:
            cited = False
            if e["index"] is not None and e["index"] in cited_indices:
                cited = True
            if not cited and ay_occ:
                key = (e.get("author_key", ""), e.get("year", ""))
                if key in ay_by_key:
                    cited = True
            if not cited:
                uncited.append(
                    {
                        "type": "numeric" if e["index"] is not None else "author_year",
                        "index": e["index"],
                        "ordinal": e["ordinal"],
                        "author_key": e.get("author_key", ""),
                        "year": e.get("year", ""),
                        "reference": e["text"],
                        "reason": "listed_in_reference_list_but_never_cited_in_text",
                    }
                )
    else:
        for e in refs:
            key = (e.get("author_key", ""), e.get("year", ""))
            if key not in ay_by_key:
                uncited.append(
                    {
                        "type": "author_year",
                        "index": e["index"],
                        "ordinal": e["ordinal"],
                        "author_key": e.get("author_key", ""),
                        "year": e.get("year", ""),
                        "reference": e["text"],
                        "reason": "listed_in_reference_list_but_never_cited_in_text",
                    }
                )

    # Malformed DOI scan across body, references and table text
    malformed_dois: list[dict[str, Any]] = []
    seen_doi_issues: set[tuple[int, str]] = set()
    for b in blocks:
        text = b["text"]
        if not text:
            continue
        for cand in _scan_dois(text):
            doi_val = cand["doi"]
            if validate_doi_syntax(doi_val):
                continue
            key = (b["index"], doi_val)
            if key in seen_doi_issues:
                continue
            seen_doi_issues.add(key)
            malformed_dois.append(
                {
                    "source": "docx_text",
                    "block_index": b["index"],
                    "doi": doi_val,
                    "reason": "invalid DOI syntax",
                    "context": _context(text, cand["start"], cand["end"]),
                }
            )

    # Missing mandatory fields in reference entries (text heuristics)
    missing_fields: list[dict[str, Any]] = []
    gbt_like = any(re.search(r"\[(?:J|C|M|D|R|EB/OL|Z|N|S|P)\]", e["text"]) for e in refs)
    for e in refs:
        t = e["text"]
        core = re.sub(r"^\s*\[\d+\]\s*", "", t).strip()
        miss: list[str] = []
        if not re.search(r"(?:19|20)\d{2}", t):
            miss.append("year")
        alnum = re.findall(r"[\w\u3400-\u9fff]", core)
        if len(alnum) < 8:
            miss.append("title")
        if gbt_like and not re.search(r"\[(?:J|C|M|D|R|EB/OL|Z|N|S|P)\]", t):
            miss.append("document_type_marker")
        if re.match(
            r"^\s*(?:\[(?:J|C|M|D|R|EB/OL)\]|\((?:19|20)\d{2}\)|(?:19|20)\d{2}\b)",
            core,
        ):
            miss.append("author")
        if miss:
            missing_fields.append(
                {
                    "source": "reference_entry",
                    "index": e["index"],
                    "ordinal": e["ordinal"],
                    "missing": miss,
                    "reference": t[:240],
                }
            )

    # Optional BibTeX cross-audit
    bib_audit: dict[str, Any] | None = None
    if bib_path is not None:
        bib_entries = parse_bibtex(bib_path)
        bib_missing: list[dict[str, Any]] = []
        bib_invalid: list[dict[str, Any]] = []
        bib_not_in_refs: list[dict[str, Any]] = []
        ref_texts_lower = [e["text"].lower() for e in refs]
        ref_texts_norm = [re.sub(r"\s+", " ", _strip_accents(t).lower()) for t in ref_texts_lower]
        refs_all_text = " ".join(ref_texts_norm)
        for idx, be in enumerate(bib_entries, 1):
            key = str(be.get("key") or f"entry{idx}")
            et = str(be.get("entry_type") or "").lower()
            miss = [f for f in ("title", "author", "year") if not str(be.get(f) or "").strip()]
            venue_field = None
            if et in ("article", "journal"):
                venue_field = "journal"
            elif et in ("inproceedings", "conference", "proceedings"):
                venue_field = "booktitle"
            elif et == "book":
                venue_field = "publisher"
            if venue_field and not str(be.get(venue_field) or "").strip():
                miss.append(venue_field)
            if miss:
                rec = {
                    "source": "bib_entry",
                    "key": key,
                    "entry_type": et,
                    "missing": miss,
                    "title": be.get("title", ""),
                }
                bib_missing.append(rec)
                missing_fields.append(rec)
            doi = _entry_doi(be)
            if doi and not validate_doi_syntax(doi):
                rec = {
                    "source": "bib_entry",
                    "key": key,
                    "doi": doi,
                    "reason": "invalid DOI syntax",
                }
                bib_invalid.append(rec)
                malformed_dois.append(rec)
            # Match bib entry to reference list via DOI or normalized title
            title = _strip_accents(str(be.get("title") or "")).lower()
            title_norm = re.sub(r"\s+", " ", title).strip()
            matched = False
            if doi and doi.lower() in refs_all_text:
                matched = True
            title_chars = len(re.findall(r"[\w\u3400-\u9fff]", title_norm))
            if not matched and title_norm and title_chars >= 3 and title_norm in refs_all_text:
                matched = True
            if not matched and key.lower() in refs_all_text:
                matched = True
            if not matched:
                bib_not_in_refs.append(
                    {
                        "key": key,
                        "title": be.get("title", ""),
                        "doi": doi,
                        "reason": "bib_entry_not_found_in_docx_reference_list",
                    }
                )
        bib_audit = {
            "entries": len(bib_entries),
            "keys": [str(b.get("key")) for b in bib_entries],
            "missing_fields": bib_missing,
            "invalid_dois": bib_invalid,
            "entries_not_in_reference_list": bib_not_in_refs,
        }

    report["in_text_citations"]["numeric"] = numeric_occ
    report["in_text_citations"]["author_year"] = ay_occ
    report["reference_entries"] = [
        {
            "index": e["index"],
            "ordinal": e["ordinal"],
            "text": e["text"],
            "author_key": e.get("author_key", ""),
            "year": e.get("year", ""),
            "block_indices": e["block_indices"],
        }
        for e in refs
    ]
    report["missing_references"] = missing
    report["uncited_references"] = uncited
    report["order_warnings"] = order_warnings
    report["reference_numbering_warnings"] = ref_num_warnings
    report["malformed_dois"] = malformed_dois
    report["missing_mandatory_fields"] = missing_fields
    report["fields"] = fields
    report["fields_by_type"] = fields_by_type
    report["manager_fields"] = manager_fields
    report["preserve_readonly_fields"] = preserve_fields
    report["zotero_fields"] = [f for f in fields if f.get("manager") == "Zotero"]
    report["endnote_fields"] = [f for f in fields if f.get("manager") == "EndNote"]
    report["word_ref_fields"] = fields_by_type.get("word_ref", [])
    report["word_citation_fields"] = fields_by_type.get("word_citation", [])
    report["bib_audit"] = bib_audit

    all_issues = (
        len(missing)
        + len(uncited)
        + len(order_warnings)
        + len(ref_num_warnings)
        + len(malformed_dois)
        + len(missing_fields)
    )
    report["summary"] = {
        "blocks_scanned": len(blocks),
        "numeric_citation_occurrences": len(numeric_occ),
        "author_year_citation_occurrences": len(ay_occ),
        "reference_entries": len(refs),
        "cited_numeric_indices": cited_indices,
        "reference_indices": listed_indices,
        "first_appearance_order": first_seen,
        "missing_reference_count": len(missing),
        "uncited_reference_count": len(uncited),
        "order_warning_count": len(order_warnings),
        "reference_numbering_warning_count": len(ref_num_warnings),
        "malformed_doi_count": len(malformed_dois),
        "missing_mandatory_field_count": len(missing_fields),
        "field_count": len(fields),
        "manager_field_count": len(manager_fields),
        "zotero_field_count": len(fields_by_type.get("zotero_item", [])) + len(fields_by_type.get("zotero_bibliography", [])) + len(fields_by_type.get("zotero_other", [])),
        "endnote_field_count": len(fields_by_type.get("endnote_citation", [])) + len(fields_by_type.get("endnote_bibliography", [])) + len(fields_by_type.get("endnote_other", [])),
        "word_ref_field_count": len(fields_by_type.get("word_ref", [])),
        "word_citation_field_count": len(fields_by_type.get("word_citation", [])),
        "preserve_readonly_field_count": len(preserve_fields),
        "total_issues": all_issues,
    }
    report["ok"] = all_issues == 0
    return report
