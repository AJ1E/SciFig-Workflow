"""Native Word OMML equations from LaTeX (SciFig v3.1, Phase 4B).

Design rules
------------
* Native, editable Office Math (``m:oMath`` / ``m:oMathPara``) only — math is
  **never** silently rasterised to a bitmap.
* Prefer Microsoft Office's official ``MML2OMML.XSL`` (auto-located), and fall
  back to a clean pure-``lxml`` MathML→OMML converter when it is absent.
* If a LaTeX construct cannot be converted losslessly, return ``None`` plus an
  explicit structured warning and let the caller preserve the original formula
  as plain text (never silently drop or replace it).
"""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any

from lxml import etree

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MATHML_NS = "http://www.w3.org/1998/Math/MathML"
XML_NS = "http://www.w3.org/XML/1998/namespace"

etree.register_namespace("m", M_NS)


# ---------------------------------------------------------------------------
# Small XML helpers
# ---------------------------------------------------------------------------
def mq(tag: str) -> str:
    return f"{{{M_NS}}}{tag}"


def wq(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


def _local(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return etree.QName(tag).localname


def _m(tag: str, nsmap: dict[str, str] | None = None) -> etree._Element:
    return etree.Element(mq(tag), nsmap=nsmap)


def _mval(el: etree._Element, value: str) -> None:
    el.set(mq("val"), value)


# ---------------------------------------------------------------------------
# Official MML2OMML.XSL auto-location
# ---------------------------------------------------------------------------
def _office_xsl_candidates() -> list[Path]:
    candidates: list[Path] = []
    env_path = os.environ.get("SCIFIG_MML2OMML_XSL")
    if env_path:
        candidates.append(Path(env_path))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    roots = [Path(pf), Path(pf86)]
    if local:
        roots.append(Path(local) / "Microsoft" / "Office")
    for root in roots:
        if not root.is_dir():
            continue
        for sub in (
            "root/Office16",
            "root/Office15",
            "Office16",
            "Office15",
            "root/Office14",
            "Office14",
        ):
            candidates.append(root / sub / "MML2OMML.XSL")
        # Limited shallow search (Office root folders only, never the whole disk)
        for pattern in ("root/Office*/MML2OMML.XSL", "Office*/MML2OMML.XSL"):
            try:
                candidates.extend(sorted(root.glob(pattern)))
            except OSError:
                pass
    # Final explicit canonical paths required by the specification
    candidates.extend(
        [
            Path(r"C:\Program Files\Microsoft Office\root\Office16\MML2OMML.XSL"),
            Path(r"C:\Program Files (x86)\Microsoft Office\root\Office16\MML2OMML.XSL"),
            Path(r"C:\Program Files\Microsoft Office\Office16\MML2OMML.XSL"),
            Path(r"C:\Program Files (x86)\Microsoft Office\Office16\MML2OMML.XSL"),
        ]
    )
    seen: set[str] = set()
    out: list[Path] = []
    for c in candidates:
        key = str(c).lower()
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def find_mml2omml_xsl() -> Path | None:
    """Auto-locate Microsoft Office's official ``MML2OMML.XSL`` stylesheet."""
    for cand in _office_xsl_candidates():
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


_XSLT_CACHE: dict[str, etree.XSLT] = {}


def _load_xslt(path: Path) -> etree.XSLT:
    key = str(path)
    if key not in _XSLT_CACHE:
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        tree = etree.parse(key, parser)
        _XSLT_CACHE[key] = etree.XSLT(tree)
    return _XSLT_CACHE[key]


# ---------------------------------------------------------------------------
# LaTeX normalisation & MathML validation
# ---------------------------------------------------------------------------
_ALIGNED_RE = re.compile(
    r"\\begin\{(aligned|align\*?|alignedat)(?:\}\{\d+\})?\}(.*?)\\end\{\1\}",
    re.S,
)


def _preprocess_latex(latex_str: str) -> str:
    """Normalise constructs that ``latex2mathml`` handles inconsistently.

    ``latex2mathml`` 3.81 emits literal ``&`` for the ``aligned`` environment
    but converts ``array`` / ``split`` to a proper ``mtable``; rewrite
    ``aligned``/``align`` to a two-or-more column ``array`` with alternating
    right/left alignment (the standard aligned-equation convention).
    """
    s = latex_str.strip()

    def _repl(m: re.Match[str]) -> str:
        body = m.group(2)
        rows = re.split(r"\\\\", body)
        max_amp = max((row.count("&") for row in rows), default=0)
        ncols = max(2, max_amp + 1)
        spec = "".join("r" if i % 2 == 0 else "l" for i in range(ncols))
        return f"\\begin{{array}}{{{spec}}}{body}\\end{{array}}"

    s = _ALIGNED_RE.sub(_repl, s)
    # Equation numbers/labels are handled by the Word layout table, not LaTeX.
    s = re.sub(r"\\tag\*?\{[^{}]*\}", "", s)
    s = re.sub(r"\\label\{[^{}]*\}", "", s)
    s = re.sub(r"\\(?:nonumber|notag)\b", "", s)
    return s.strip()


def _strip_math_delimiters(latex_str: str) -> str:
    s = latex_str.strip()
    if s.startswith("$$") and s.endswith("$$") and len(s) > 4:
        return s[2:-2].strip()
    if s.startswith("$") and s.endswith("$") and len(s) > 2:
        return s[1:-1].strip()
    if s.startswith(r"\[") and s.endswith(r"\]"):
        return s[2:-2].strip()
    if s.startswith(r"\(") and s.endswith(r"\)"):
        return s[2:-2].strip()
    return s


def _find_unsupported_mathml(mathml_root: etree._Element) -> list[str]:
    """Detect leftover raw LaTeX macros / MathML error nodes."""
    leftovers: list[str] = []
    for el in mathml_root.iter():
        ln = _local(el.tag)
        if ln == "merror":
            leftovers.append("<merror>")
        if el.text and "\\" in el.text:
            tok = re.findall(r"\\[A-Za-z@]+|\\[^A-Za-z\\s]", el.text)
            leftovers.extend(tok or [el.text.strip()])
    # A literal ampersand in MathML generally means an unconverted alignment.
    for el in mathml_root.iter():
        if _local(el.tag) in ("mi", "mn") and (el.text or "").strip() == "&":
            leftovers.append("& (unconverted alignment)")
    seen: list[str] = []
    for item in leftovers:
        if item not in seen:
            seen.append(item)
    return seen


def _validate_omml_element(el: etree._Element | None) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if el is None:
        return False, ["OMML element is None"]
    if el.tag != mq("oMath"):
        issues.append(f"root tag must be m:oMath, got {el.tag}")
    bad_tags: list[str] = []
    for node in el.iter():
        if not isinstance(node.tag, str):
            continue
        if not node.tag.startswith(f"{{{M_NS}}}"):
            bad_tags.append(str(node.tag))
    if bad_tags:
        issues.append(f"non-OMML namespace tags found: {sorted(set(bad_tags))[:5]}")
    texts = [(t.text or "").strip() for t in el.iter(mq("t"))]
    non_empty = [t for t in texts if t]
    runs = list(el.iter(mq("r")))
    if not non_empty:
        issues.append("OMML contains no non-empty m:t text")
    if not runs:
        issues.append("OMML contains no m:r runs")
    if len(non_empty) == 0 and runs:
        issues.append("OMML runs have empty text")
    return (len(issues) == 0), issues


# ---------------------------------------------------------------------------
# Pure-lxml MathML -> OMML fallback converter
# ---------------------------------------------------------------------------
_ACCENTS = {
    "^": "\u0302",
    "\u02c6": "\u0302",
    "\u0302": "\u0302",
    "ˆ": "\u0302",
    "_": "\u0305",
    "‾": "\u0305",
    "\u00af": "\u0305",
    "\u203e": "\u0305",
    "\u0305": "\u0305",
    "~": "\u0303",
    "\u02dc": "\u0303",
    "\u0303": "\u0303",
    "→": "\u20d7",
    "\u20d7": "\u20d7",
    ".": "\u0307",
    "˙": "\u0307",
    "¨": "\u0308",
    "\u0308": "\u0308",
}

_NARY_OPS = set("∑∏∫∮∬∭⋃⋂⨁⨂⨀")

_FENCE_CHARS = set("()[]{}|‖⟨⟩⌈⌉⌊⌋")


class _FallbackMathMLToOMML:
    """Clean pure-lxml MathML → OMML converter (no Office required)."""

    def convert(self, mathml_root: etree._Element) -> etree._Element:
        math_node = mathml_root
        if _local(math_node.tag) == "math":
            # Take the first meaningful child (skip annotations)
            first = next((c for c in math_node if isinstance(c.tag, str)), None)
            if first is None:
                raise ValueError("empty MathML <math>")
            nodes = [first]
        else:
            nodes = [math_node]
        root = _m("oMath", nsmap={"m": M_NS})
        for el in self._convert_sequence(nodes):
            root.append(el)
        if not any((t.text or "").strip() for t in root.iter(mq("t"))):
            raise ValueError("fallback converter produced empty OMML")
        return root

    # -- runs & basic styling ------------------------------------------------
    def _run(self, text: str, variant: str | None = None) -> etree._Element:
        r = _m("r")
        rpr_needed = variant not in (None, "", "italic")
        if rpr_needed:
            rpr = etree.SubElement(r, mq("rPr"))
            if variant == "text":
                etree.SubElement(rpr, mq("nor"))
            elif variant == "normal":
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "p")
            elif variant == "bold":
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "b")
            elif variant == "bold-italic":
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "bi")
            elif variant == "italic":
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "i")
            elif variant in (
                "double-struck",
                "script",
                "fraktur",
                "monospace",
                "sans-serif",
            ):
                scr = etree.SubElement(rpr, mq("scr"))
                _mval(scr, variant)
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "p")
            elif variant in ("bold-script",):
                scr = etree.SubElement(rpr, mq("scr"))
                _mval(scr, "script")
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "b")
            elif variant in ("bold-fraktur",):
                scr = etree.SubElement(rpr, mq("scr"))
                _mval(scr, "fraktur")
                sty = etree.SubElement(rpr, mq("sty"))
                _mval(sty, "b")
            else:
                # unknown variant: leave default math typography
                r.remove(rpr)
        t = etree.SubElement(r, mq("t"))
        t.text = text
        if text != text.strip() or "  " in text:
            t.set(f"{{{XML_NS}}}space", "preserve")
        return r

    def _fence_run(self, text: str) -> etree._Element:
        return self._run(text)

    # -- flattening ----------------------------------------------------------
    def _flatten(self, nodes: list[etree._Element]) -> list[etree._Element]:
        out: list[etree._Element] = []
        for n in nodes:
            if not isinstance(n.tag, str):
                continue
            ln = _local(n.tag)
            if ln in ("annotation", "annotation-xml", "mspace") and ln != "mspace":
                continue
            if ln == "semantics":
                first = next((c for c in n if isinstance(c.tag, str)), None)
                if first is not None:
                    out.extend(self._flatten([first]))
                continue
            if ln == "mrow" and not n.get("mathvariant"):
                out.extend(self._flatten(list(n)))
                continue
            if ln == "maction":
                first = next((c for c in n if isinstance(c.tag, str)), None)
                if first is not None:
                    out.extend(self._flatten([first]))
                continue
            out.append(n)
        return out

    @staticmethod
    def _fence_info(node: etree._Element) -> tuple[str | None, str | None]:
        if _local(node.tag) != "mo":
            return None, None
        text = (node.text or "").strip()
        if text not in _FENCE_CHARS:
            return None, None
        stretchy = (node.get("stretchy") or "").lower() in ("true", "1")
        fence = (node.get("fence") or "").lower() in ("true", "1")
        if not (stretchy or fence):
            return None, None
        return text, (node.get("form") or "").strip() or None

    # -- sequences with fences and n-ary operators ---------------------------
    def _convert_sequence(
        self, nodes: list[etree._Element], variant: str | None = None
    ) -> list[etree._Element]:
        flat = self._flatten(nodes)
        out: list[etree._Element] = []
        i = 0
        while i < len(flat):
            node = flat[i]
            ln = _local(node.tag)
            # \left ... \right delimiter pair (or matrix/cases delimiters + table)
            close_map = {
                "(": ")", "[": "]", "{": "}", "|": "|", "‖": "‖",
                "⟨": "⟩", "⌈": "⌉", "⌊": "⌋",
            }
            ch, form = self._fence_info(node)
            node_txt = (node.text or "").strip() if _local(node.tag) == "mo" else ""
            # latex2mathml emits bmatrix/pmatrix delimiters as plain <mo> around <mtable>
            if (
                not ch
                and node_txt in close_map
                and i + 1 < len(flat)
                and _local(flat[i + 1].tag) == "mtable"
            ):
                expected = close_map[node_txt]
                if (
                    i + 2 < len(flat)
                    and _local(flat[i + 2].tag) == "mo"
                    and (flat[i + 2].text or "").strip() == expected
                ):
                    ch, form = node_txt, "prefix"
            if ch and (form in (None, "", "prefix")):
                j = -1
                close_ch = close_map.get(ch, ch)
                depth = 1
                # Prefer an explicit \\right delimiter (stretchy / fence / postfix),
                # respecting nested \\left ... \\right pairs.
                for k in range(i + 1, len(flat)):
                    ch2, form2 = self._fence_info(flat[k])
                    if not ch2:
                        continue
                    if form2 in ("prefix", ""):
                        if ch2 in close_map and (ch == "|" or True):
                            # opening delimiter (except stray plain tokens)
                            if form2 == "prefix" or ch2 in close_map:
                                depth += 1
                                continue
                    if form2 in ("postfix", "") or form2 is None:
                        if ch2 == close_ch or (ch == "|" and ch2 in ("|", "‖")):
                            depth -= 1
                            if depth == 0:
                                j = k
                                close_ch = ch2
                                break
                # Fallback for plain unattributed brackets wrapping an mtable
                if j < 0 and _local(node.tag) == "mo" and node_txt in close_map:
                    if i + 2 < len(flat) and _local(flat[i + 1].tag) == "mtable":
                        if (
                            _local(flat[i + 2].tag) == "mo"
                            and (flat[i + 2].text or "").strip() == close_map[node_txt]
                        ):
                            j = i + 2
                if j > i:
                    inner = self._convert_sequence(flat[i + 1 : j], variant)
                    out.append(self._make_d(ch, close_ch, inner))
                    i = j + 1
                    continue
                if ch == "{" and i + 1 < len(flat) and _local(flat[i + 1].tag) == "mtable":
                    # cases: left brace only
                    inner = self._convert_sequence([flat[i + 1]], variant)
                    out.append(self._make_d("{", "", inner))
                    i += 2
                    continue
            # n-ary operator with limits
            if ln in ("msubsup", "munderover", "msub", "msup", "munder", "mover"):
                children = [c for c in node if isinstance(c.tag, str)]
                base = children[0] if children else None
                base_txt = ((base.text or "").strip() if base is not None else "")
                if base is not None and _local(base.tag) == "mo" and base_txt in _NARY_OPS:
                    sub_el: etree._Element | None = None
                    sup_el: etree._Element | None = None
                    if ln in ("msub", "munder"):
                        sub_el = children[1] if len(children) > 1 else None
                    elif ln in ("msup", "mover"):
                        sup_el = children[1] if len(children) > 1 else None
                    else:
                        sub_el = children[1] if len(children) > 1 else None
                        sup_el = children[2] if len(children) > 2 else None
                    # operand = all remaining siblings
                    operand_nodes = flat[i + 1 :]
                    nary = self._make_nary(
                        base_txt,
                        sub_el,
                        sup_el,
                        operand_nodes,
                        variant,
                        limits_under=(ln in ("munderover", "munder", "mover")),
                    )
                    out.append(nary)
                    break
            # mstyle with explicit mathvariant -> propagate variant
            if ln == "mstyle" and node.get("mathvariant"):
                out.extend(
                    self._convert_sequence(list(node), node.get("mathvariant") or variant)
                )
                i += 1
                continue
            built = self._convert_node(node, variant)
            if built is not None:
                out.extend(built if isinstance(built, list) else [built])
            i += 1
        return out

    def _fill(self, container: etree._Element, nodes: list[etree._Element], variant: str | None = None) -> None:
        for el in self._convert_sequence(nodes, variant):
            container.append(el)

    # -- structural builders ------------------------------------------------
    def _make_d(self, beg: str, end: str, inner: list[etree._Element]) -> etree._Element:
        d = _m("d")
        dpr = etree.SubElement(d, mq("dPr"))
        for tag, val in (("begChr", beg), ("sepChr", ""), ("endChr", end)):
            e = etree.SubElement(dpr, mq(tag))
            _mval(e, val)
        e = etree.SubElement(d, mq("e"))
        for el in inner:
            e.append(el)
        return d

    def _make_nary(
        self,
        op: str,
        sub_node: etree._Element | None,
        sup_node: etree._Element | None,
        operand_nodes: list[etree._Element],
        variant: str | None,
        limits_under: bool = True,
    ) -> etree._Element:
        nary = _m("nary")
        npr = etree.SubElement(nary, mq("naryPr"))
        chr_el = etree.SubElement(npr, mq("chr"))
        _mval(chr_el, op)
        lim = etree.SubElement(npr, mq("limLoc"))
        _mval(lim, "undOvr" if limits_under else "subSup")
        if sub_node is None:
            sh = etree.SubElement(npr, mq("subHide"))
            _mval(sh, "1")
        if sup_node is None:
            sh = etree.SubElement(npr, mq("supHide"))
            _mval(sh, "1")
        sub = etree.SubElement(nary, mq("sub"))
        if sub_node is not None:
            self._fill(sub, [sub_node], variant)
        sup = etree.SubElement(nary, mq("sup"))
        if sup_node is not None:
            self._fill(sup, [sup_node], variant)
        e = etree.SubElement(nary, mq("e"))
        if operand_nodes:
            self._fill(e, operand_nodes, variant)
        return nary

    def _convert_node(
        self, node: etree._Element, variant: str | None = None
    ) -> etree._Element | list[etree._Element] | None:
        ln = _local(node.tag)
        if ln in ("annotation", "annotation-xml", "none"):
            return None
        if ln == "mi":
            v = node.get("mathvariant") or variant
            text = node.text or ""
            return self._run(text, v)
        if ln in ("mn", "mo"):
            text = node.text or ""
            v = node.get("mathvariant") or variant
            return self._run(text, v)
        if ln == "mtext":
            v = node.get("mathvariant") or "text"
            return self._run(node.text or "", v)
        if ln == "ms":
            return self._run('"' + (node.text or "") + '"', node.get("mathvariant") or variant)
        if ln == "mspace":
            width = (node.get("width") or "").strip()
            text = " " if not width or width.endswith("em") and float(re.sub(r"[^0-9.]", "", width) or "0.2") >= 0.4 else "\u2009"
            return self._run(text, "normal")
        if ln == "mstyle":
            v = node.get("mathvariant") or variant
            return self._convert_sequence(list(node), v)
        if ln == "mrow":
            return self._convert_sequence(list(node), node.get("mathvariant") or variant)
        if ln == "semantics":
            first = next((c for c in node if isinstance(c.tag, str)), None)
            return self._convert_node(first, variant) if first is not None else None
        if ln == "mfrac":
            f = _m("f")
            fpr = etree.SubElement(f, mq("fPr"))
            typ = etree.SubElement(fpr, mq("type"))
            _mval(typ, "lin" if (node.get("bevelled") or "").lower() == "true" else "bar")
            kids = [c for c in node if isinstance(c.tag, str)]
            num = etree.SubElement(f, mq("num"))
            if kids:
                self._fill(num, [kids[0]], variant)
            den = etree.SubElement(f, mq("den"))
            if len(kids) > 1:
                self._fill(den, [kids[1]], variant)
            return f
        if ln == "msqrt":
            rad = _m("rad")
            rpr = etree.SubElement(rad, mq("radPr"))
            dh = etree.SubElement(rpr, mq("degHide"))
            _mval(dh, "1")
            etree.SubElement(rad, mq("deg"))
            e = etree.SubElement(rad, mq("e"))
            self._fill(e, list(node), variant)
            return rad
        if ln == "mroot":
            kids = [c for c in node if isinstance(c.tag, str)]
            rad = _m("rad")
            etree.SubElement(rad, mq("radPr"))
            deg = etree.SubElement(rad, mq("deg"))
            if len(kids) > 1:
                self._fill(deg, [kids[1]], variant)
            e = etree.SubElement(rad, mq("e"))
            if kids:
                self._fill(e, [kids[0]], variant)
            return rad
        if ln in ("msub", "msup", "msubsup"):
            tag = {"msub": "sSub", "msup": "sSup", "msubsup": "sSubSup"}[ln]
            el = _m(tag)
            kids = [c for c in node if isinstance(c.tag, str)]
            e = etree.SubElement(el, mq("e"))
            if kids:
                self._fill(e, [kids[0]], variant)
            if ln in ("msub", "msubsup"):
                sub = etree.SubElement(el, mq("sub"))
                if len(kids) > 1:
                    self._fill(sub, [kids[1]], variant)
            if ln in ("msup", "msubsup"):
                sup = etree.SubElement(el, mq("sup"))
                idx = 2 if ln == "msubsup" else 1
                if len(kids) > idx:
                    self._fill(sup, [kids[idx]], variant)
            return el
        if ln in ("mover", "munder", "munderover"):
            kids = [c for c in node if isinstance(c.tag, str)]
            if not kids:
                return None
            base = kids[0]
            base_txt = (base.text or "").strip() if _local(base.tag) == "mo" else ""
            # Large operator under/over handled in _convert_sequence.
            if ln == "mover":
                over = kids[1] if len(kids) > 1 else None
                over_txt = (over.text or "").strip() if over is not None else ""
                is_accent = (node.get("accent") or "").lower() == "true" or over_txt in _ACCENTS
                if is_accent:
                    chr_val = _ACCENTS.get(over_txt, over_txt or "\u0302")
                    acc = _m("acc")
                    apr = etree.SubElement(acc, mq("accPr"))
                    c = etree.SubElement(apr, mq("chr"))
                    _mval(c, chr_val)
                    e = etree.SubElement(acc, mq("e"))
                    self._fill(e, [base], variant)
                    return acc
                lim_upp = _m("limUpp")
                etree.SubElement(lim_upp, mq("limUppPr"))
                e = etree.SubElement(lim_upp, mq("e"))
                self._fill(e, [base], variant)
                lim = etree.SubElement(lim_upp, mq("lim"))
                if over is not None:
                    self._fill(lim, [over], variant)
                return lim_upp
            if ln == "munder":
                under = kids[1] if len(kids) > 1 else None
                lim_low = _m("limLow")
                etree.SubElement(lim_low, mq("limLowPr"))
                e = etree.SubElement(lim_low, mq("e"))
                self._fill(e, [base], variant)
                lim = etree.SubElement(lim_low, mq("lim"))
                if under is not None:
                    self._fill(lim, [under], variant)
                return lim_low
            # munderover non-nary: limLow wrapped by limUpp
            under = kids[1] if len(kids) > 1 else None
            over = kids[2] if len(kids) > 2 else None
            lim_low = _m("limLow")
            etree.SubElement(lim_low, mq("limLowPr"))
            e = etree.SubElement(lim_low, mq("e"))
            self._fill(e, [base], variant)
            lim = etree.SubElement(lim_low, mq("lim"))
            if under is not None:
                self._fill(lim, [under], variant)
            lim_upp = _m("limUpp")
            etree.SubElement(lim_upp, mq("limUppPr"))
            e2 = etree.SubElement(lim_upp, mq("e"))
            e2.append(lim_low)
            lim2 = etree.SubElement(lim_upp, mq("lim"))
            if over is not None:
                self._fill(lim2, [over], variant)
            return lim_upp
        if ln == "mtable":
            return self._convert_mtable(node, variant)
        if ln == "mfenced":
            open_ch = node.get("open") if node.get("open") is not None else "("
            close_ch = node.get("close") if node.get("close") is not None else ")"
            seps = node.get("separators") if node.get("separators") is not None else ","
            d = _m("d")
            dpr = etree.SubElement(d, mq("dPr"))
            for tag, val in (("begChr", open_ch), ("endChr", close_ch)):
                e = etree.SubElement(dpr, mq(tag))
                _mval(e, val)
            e = etree.SubElement(d, mq("e"))
            kids = [c for c in node if isinstance(c.tag, str)]
            for idx, child in enumerate(kids):
                if idx > 0:
                    sep = seps[min(idx - 1, len(seps) - 1)] if seps else ""
                    if sep:
                        e.append(self._fence_run(sep))
                self._fill(e, [child], variant)
            return d
        if ln == "menclose":
            box = _m("borderBox")
            etree.SubElement(box, mq("borderBoxPr"))
            e = etree.SubElement(box, mq("e"))
            self._fill(e, list(node), variant)
            return box
        if ln == "mphantom":
            ph = _m("phant")
            ppr = etree.SubElement(ph, mq("phantPr"))
            show = etree.SubElement(ppr, mq("show"))
            _mval(show, "0")
            e = etree.SubElement(ph, mq("e"))
            self._fill(e, list(node), variant)
            return ph
        if ln == "mmultiscripts":
            kids = [c for c in node if isinstance(c.tag, str)]
            if not kids:
                return None
            base = kids[0]
            rest = kids[1:]
            # pair sub/sup scripts after pre/post marker; best-effort linear fallback
            out: list[etree._Element] = []
            base_list = self._convert_node(base, variant)
            if base_list is not None:
                out.extend(base_list if isinstance(base_list, list) else [base_list])
            i = 0
            while i < len(rest):
                if _local(rest[i].tag) == "mprescripts":
                    i += 1
                    continue
                sub = rest[i] if i < len(rest) else None
                sup = rest[i + 1] if i + 1 < len(rest) and _local(rest[i + 1].tag) != "mprescripts" else None
                i += 2
                if out:
                    el = _m("sSubSup" if (sup is not None and _local(sub.tag) != "none") else "sSub")
                    e = etree.SubElement(el, mq("e"))
                    e.append(out.pop())
                    if sub is not None and _local(sub.tag) != "none":
                        se = etree.SubElement(el, mq("sub"))
                        self._fill(se, [sub], variant)
                    if sup is not None and _local(sup.tag) != "none":
                        ue = etree.SubElement(el, mq("sup"))
                        self._fill(ue, [sup], variant)
                    out.append(el)
            return out
        if ln in ("mpadded", "mtd"):
            return self._convert_sequence(list(node), variant)
        if ln == "mtr":
            return self._convert_sequence(list(node), variant)
        if ln == "merror":
            raise ValueError("MathML <merror> encountered")
        if ln in ("mglyph", "maligngroup", "malignmark"):
            return None
        if ln in ("mstyle",):
            return self._convert_sequence(list(node), variant)
        # Unknown element: preserve its text/children
        if list(node):
            return self._convert_sequence(list(node), variant)
        if node.text:
            return self._run(node.text, variant)
        return None

    def _convert_mtable(self, node: etree._Element, variant: str | None = None) -> etree._Element:
        rows = [c for c in node if isinstance(c.tag, str) and _local(c.tag) == "mtr"]
        ncols = 0
        for tr in rows:
            ncols = max(ncols, sum(1 for c in tr if isinstance(c.tag, str) and _local(c.tag) == "mtd"))
        ncols = max(ncols, 1)
        # Column justification from first mtd columnalign attributes if available
        col_align = ["center"] * ncols
        if rows:
            mtds = [c for c in rows[0] if isinstance(c.tag, str) and _local(c.tag) == "mtd"]
            for idx, mtd in enumerate(mtds):
                if idx < ncols:
                    ca = (mtd.get("columnalign") or "").strip()
                    if ca in ("left", "right", "center"):
                        col_align[idx] = ca
        m = _m("m")
        mpr = etree.SubElement(m, mq("mPr"))
        base_jc = etree.SubElement(mpr, mq("baseJc"))
        _mval(base_jc, "center")
        plc = etree.SubElement(mpr, mq("plcHide"))
        _mval(plc, "on")
        mcs = etree.SubElement(mpr, mq("mcs"))
        # group columns by alignment (single mc group is valid for uniform align)
        if len(set(col_align)) == 1:
            mc = etree.SubElement(mcs, mq("mc"))
            mcpr = etree.SubElement(mc, mq("mcPr"))
            cnt = etree.SubElement(mcpr, mq("count"))
            _mval(cnt, str(ncols))
            jc = etree.SubElement(mcpr, mq("mcJc"))
            _mval(jc, col_align[0])
        else:
            for al in col_align:
                mc = etree.SubElement(mcs, mq("mc"))
                mcpr = etree.SubElement(mc, mq("mcPr"))
                cnt = etree.SubElement(mcpr, mq("count"))
                _mval(cnt, "1")
                jc = etree.SubElement(mcpr, mq("mcJc"))
                _mval(jc, al)
        for tr in rows:
            mr = etree.SubElement(m, mq("mr"))
            mtds = [c for c in tr if isinstance(c.tag, str) and _local(c.tag) == "mtd"]
            for mtd in mtds:
                e = etree.SubElement(mr, mq("e"))
                self._fill(e, list(mtd), variant)
            # pad missing cells so the matrix stays rectangular
            for _ in range(ncols - len(mtds)):
                e = etree.SubElement(mr, mq("e"))
                e.append(self._run(""))
        return m


# ---------------------------------------------------------------------------
# Public conversion API
# ---------------------------------------------------------------------------
def _convert_mathml_with_xslt(mathml_root: etree._Element, xsl_path: Path) -> etree._Element:
    xslt = _load_xslt(xsl_path)
    result = xslt(mathml_root)
    root = result.getroot()
    if root is None:
        raise ValueError("XSLT produced no result tree")
    if root.tag == mq("oMath"):
        el = root
    elif root.tag == mq("oMathPara"):
        found = root.find(".//" + mq("oMath"))
        if found is None:
            raise ValueError("XSLT returned oMathPara without oMath")
        el = found
    else:
        found = root.find(".//" + mq("oMath"))
        if found is None:
            raise ValueError(f"XSLT root is not m:oMath: {root.tag}")
        el = found
    # Detach into an independent tree (keeps the m namespace declaration).
    return copy.deepcopy(el)


def latex_to_omml_element(latex_str: str) -> tuple[etree._Element | None, list[str]]:
    """Convert a LaTeX math string to a native editable ``<m:oMath>`` element.

    Returns ``(element, warnings)``. When conversion cannot be done losslessly,
    ``element`` is ``None`` and ``warnings`` contains an explicit structured
    warning (e.g. ``UNSUPPORTED_LATEX_MACRO: ...``) — callers must preserve the
    original formula as text rather than replace it with an image.
    """
    warnings: list[str] = []
    if not isinstance(latex_str, str) or not latex_str.strip():
        return None, ["EMPTY_LATEX: empty LaTeX string; nothing inserted"]

    cleaned = _preprocess_latex(_strip_math_delimiters(latex_str))
    if not cleaned:
        return None, ["EMPTY_LATEX: formula empty after removing delimiters/labels"]

    try:
        import latex2mathml.converter as l2m  # local import keeps module import fast
    except Exception as exc:  # pragma: no cover
        return None, [f"LATEX2MATHML_UNAVAILABLE: {type(exc).__name__}: {exc}"]

    mathml_warnings: list[str] = []
    try:
        mathml_str = l2m.convert(cleaned)
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        mathml_root = etree.fromstring(mathml_str.encode("utf-8"), parser)
    except Exception as exc:
        return None, [f"LATEX_CONVERSION_FAILED: {type(exc).__name__}: {exc}"]

    leftovers = _find_unsupported_mathml(mathml_root)
    if leftovers:
        return None, [
            "UNSUPPORTED_LATEX_MACRO: "
            + ", ".join(leftovers)
            + " — original formula preserved as plain text (no bitmap fallback)"
        ]

    xsl_path = find_mml2omml_xsl()
    element: etree._Element | None = None
    if xsl_path is not None:
        try:
            element = _convert_mathml_with_xslt(mathml_root, xsl_path)
            ok, issues = _validate_omml_element(element)
            if not ok:
                mathml_warnings.append(
                    "XSLT_OUTPUT_REJECTED: " + "; ".join(issues) + " — trying pure-lxml fallback"
                )
                element = None
        except Exception as exc:
            mathml_warnings.append(
                f"XSLT_CONVERSION_FAILED: {type(exc).__name__}: {exc} — trying pure-lxml fallback"
            )
            element = None

    if element is None:
        try:
            # Parse MathML afresh for the fallback (XSLT does not mutate input).
            element = _FallbackMathMLToOMML().convert(mathml_root)
            if xsl_path is not None:
                mathml_warnings.append(
                    "OMML_FALLBACK_USED: pure-lxml MathML->OMML converter used after XSLT failure"
                )
            else:
                mathml_warnings.append(
                    "OMML_FALLBACK_USED: MML2OMML.XSL not found; pure-lxml MathML->OMML converter used"
                )
        except Exception as exc:
            return None, mathml_warnings + [
                f"FALLBACK_CONVERSION_FAILED: {type(exc).__name__}: {exc} — original formula preserved as plain text"
            ]

    valid, issues = _validate_omml_element(element)
    if not valid:
        return None, mathml_warnings + [
            "OMML_VALIDATION_FAILED: " + "; ".join(issues) + " — original formula preserved as plain text"
        ]
    return element, mathml_warnings


# ---------------------------------------------------------------------------
# Word insertion helpers
# ---------------------------------------------------------------------------
_SAFE_BOOKMARK_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")


def _sanitize_bookmark_name(name: str | None) -> tuple[str | None, str | None]:
    if not name:
        return None, None
    raw = str(name).strip()
    if _SAFE_BOOKMARK_RE.match(raw):
        return raw, None
    clean = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    if not clean or not re.match(r"[A-Za-z_]", clean[0]):
        clean = "bm_" + clean
    clean = clean[:40]
    return clean, f"BOOKMARK_RENAMED: '{raw}' is not a valid Word bookmark name; using '{clean}'"


def _next_bookmark_id(doc: Any) -> int:
    root = doc.element
    max_id = -1
    for bm in root.iter(wq("bookmarkStart")):
        try:
            max_id = max(max_id, int(bm.get(wq("id"), "-1")))
        except (TypeError, ValueError):
            pass
    attr = "_scifig_bookmark_next"
    prev = getattr(doc, attr, None)
    nxt = (prev if prev is not None else max_id + 1)
    nxt = max(nxt, max_id + 1)
    setattr(doc, attr, nxt + 1)
    return nxt


def _insert_bookmark(paragraph_el: etree._Element, doc: Any, name: str) -> None:
    bid = _next_bookmark_id(doc)
    start = etree.Element(wq("bookmarkStart"))
    start.set(wq("id"), str(bid))
    start.set(wq("name"), name)
    end = etree.Element(wq("bookmarkEnd"))
    end.set(wq("id"), str(bid))
    pPr = paragraph_el.find(wq("pPr"))
    idx = 0 if pPr is None else list(paragraph_el).index(pPr) + 1
    paragraph_el.insert(idx, start)
    paragraph_el.append(end)


def insert_inline_equation(paragraph: Any, latex_str: str) -> dict[str, Any]:
    """Insert an inline editable ``<m:oMath>`` into a python-docx paragraph.

    On conversion failure the original LaTeX string is preserved as a plain
    text run (never a bitmap) and the returned dict carries explicit warnings.
    """
    warnings: list[str] = []
    element, conv_warnings = latex_to_omml_element(latex_str)
    warnings.extend(conv_warnings)
    if element is not None:
        paragraph._p.append(copy.deepcopy(element))
        return {
            "inserted": True,
            "mode": "omml",
            "element": element,
            "warnings": warnings,
        }
    # Preserve original formula cleanly as plain text.
    if not warnings:
        warnings.append(
            "UNSUPPORTED_LATEX_MACRO: conversion failed for unknown reason; original formula preserved as plain text"
        )
    display_text = latex_str.strip()
    run = paragraph.add_run(display_text)
    run.italic = False
    return {
        "inserted": True,
        "mode": "text_fallback",
        "element": None,
        "warnings": warnings,
        "preserved_text": display_text,
    }


def _set_table_border_none(tblPr: etree._Element) -> None:
    old = tblPr.find(wq("tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = etree.Element(wq("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = etree.SubElement(borders, wq(edge))
        e.set(wq("val"), "nil")
        e.set(wq("sz"), "0")
        e.set(wq("space"), "0")
        e.set(wq("color"), "auto")
    # Insert respecting CT_TblPr order: tblBorders after tblInd, before shd/tblLayout/tblCellMar/tblLook
    order = [
        "tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
        "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
        "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription",
    ]
    successors = {wq(t) for t in order[order.index("tblBorders") + 1 :]}
    for i, child in enumerate(list(tblPr)):
        if child.tag in successors:
            tblPr.insert(i, borders)
            break
    else:
        tblPr.append(borders)


def _set_tblPr_child(tblPr: etree._Element, child: etree._Element) -> None:
    order = [
        "tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize",
        "tblStyleColBandSize", "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders",
        "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription",
    ]
    tag = child.tag
    for old in tblPr.findall(tag):
        tblPr.remove(old)
    local = _local(tag)
    idx = order.index(local) if local in order else len(order)
    successors = {wq(t) for t in order[idx + 1 :]}
    for i, existing in enumerate(list(tblPr)):
        if existing.tag in successors:
            tblPr.insert(i, child)
            return
    tblPr.append(child)


def _make_borderless_layout_table(doc: Any, widths_mm: list[float], ncols: int = 3) -> Any:
    table = doc.add_table(rows=0, cols=ncols)
    tbl = table._tbl
    tblPr = tbl.tblPr
    twips_total = max(1, int(sum(widths_mm) * 1440.0 / 25.4))
    # Remove table style (avoid Table Grid borders from inherited styles)
    for tag in ("tblStyle", "tblBorders", "tblLayout", "tblCellMar", "jc"):
        for old in tblPr.findall(wq(tag)):
            tblPr.remove(old)
    tblW = etree.SubElement(tblPr, wq("tblW"))
    tblW.set(wq("w"), str(twips_total))
    tblW.set(wq("type"), "dxa")
    _set_tblPr_child(tblPr, tblW)
    jc = etree.Element(wq("jc"))
    jc.set(wq("val"), "center")
    _set_tblPr_child(tblPr, jc)
    borders = etree.Element(wq("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = etree.SubElement(borders, wq(edge))
        e.set(wq("val"), "nil")
        e.set(wq("sz"), "0")
        e.set(wq("space"), "0")
        e.set(wq("color"), "auto")
    _set_tblPr_child(tblPr, borders)
    layout = etree.Element(wq("tblLayout"))
    layout.set(wq("type"), "fixed")
    _set_tblPr_child(tblPr, layout)
    cellmar = etree.Element(wq("tblCellMar"))
    for edge in ("top", "left", "bottom", "right"):
        e = etree.SubElement(cellmar, wq(edge))
        e.set(wq("w"), "0")
        e.set(wq("type"), "dxa")
    _set_tblPr_child(tblPr, cellmar)
    # grid columns
    grid = tbl.tblGrid
    cols = grid.findall(wq("gridCol"))
    for i, col in enumerate(cols):
        w = max(1, int(widths_mm[i] * 1440.0 / 25.4))
        col.set(wq("w"), str(w))
    return table


def _make_tc(width_twips: int) -> etree._Element:
    tc = etree.Element(wq("tc"))
    tcPr = etree.SubElement(tc, wq("tcPr"))
    tcW = etree.SubElement(tcPr, wq("tcW"))
    tcW.set(wq("w"), str(width_twips))
    tcW.set(wq("type"), "dxa")
    vAlign = etree.SubElement(tcPr, wq("vAlign"))
    vAlign.set(wq("val"), "center")
    etree.SubElement(tc, wq("p"))
    return tc


def _append_simple_run(paragraph_el: etree._Element, text: str, font_en: str = "Times New Roman", bold: bool = False) -> None:
    r = etree.SubElement(paragraph_el, wq("r"))
    if bold:
        rPr = etree.SubElement(r, wq("rPr"))
        etree.SubElement(rPr, wq("b"))
    t = etree.SubElement(r, wq("t"))
    t.text = text
    if text != text.strip():
        t.set(f"{{{XML_NS}}}space", "preserve")


def _append_seq_field(
    paragraph_el: etree._Element,
    cached_number: str,
    instruction: str = " SEQ Equation \\* ARABIC ",
) -> None:
    # begin
    r1 = etree.SubElement(paragraph_el, wq("r"))
    fc1 = etree.SubElement(r1, wq("fldChar"))
    fc1.set(wq("fldCharType"), "begin")
    # instruction
    r2 = etree.SubElement(paragraph_el, wq("r"))
    instr = etree.SubElement(r2, wq("instrText"))
    instr.set(f"{{{XML_NS}}}space", "preserve")
    instr.text = instruction
    # separate
    r3 = etree.SubElement(paragraph_el, wq("r"))
    fc2 = etree.SubElement(r3, wq("fldChar"))
    fc2.set(wq("fldCharType"), "separate")
    # cached result
    r4 = etree.SubElement(paragraph_el, wq("r"))
    t = etree.SubElement(r4, wq("t"))
    t.text = cached_number
    # end
    r5 = etree.SubElement(paragraph_el, wq("r"))
    fc3 = etree.SubElement(r5, wq("fldChar"))
    fc3.set(wq("fldCharType"), "end")


def insert_display_equation(
    doc: Any,
    latex_str: str,
    number: int | str | None = None,
    auto_seq: bool = True,
    bookmark_name: str | None = None,
    page_width_mm: float = 146.6,
) -> dict[str, Any]:
    """Insert a numbered display equation in the standard 3-column layout table.

    ``12% spacer | 76% centered native OMML | 12% right-aligned number``.
    With ``auto_seq=True`` and ``number=None`` the number is a live Word
    ``SEQ Equation`` field cached at the next sequence value. An optional
    bookmark wraps the numbered right cell for ``REF`` cross-references.
    """
    warnings: list[str] = []
    element, conv_warnings = latex_to_omml_element(latex_str)
    warnings.extend(conv_warnings)
    mode = "omml" if element is not None else "text_fallback"
    if element is None and not warnings:
        warnings.append(
            "UNSUPPORTED_LATEX_MACRO: conversion failed; original formula preserved as plain text"
        )

    bm_name, bm_warn = _sanitize_bookmark_name(bookmark_name)
    if bm_warn:
        warnings.append(bm_warn)
    if bm_name and number is None and not auto_seq:
        warnings.append(
            "BOOKMARK_SKIPPED: bookmark_name ignored because the display equation has no number"
        )
        bm_name = None

    # Determine equation number
    cached_number: str | None = None
    display_number: str | None = None
    use_field = False
    if number is not None:
        raw = str(number).strip()
        if raw.startswith("(") and raw.endswith(")"):
            raw = raw[1:-1].strip()
        if raw:
            display_number = raw
            cached_number = raw
            if re.match(r"^\d+$", raw):
                # Keep subsequent auto numbers after an explicit integer number.
                prev_seq = getattr(doc, "_scifig_eq_seq", 0) or 0
                setattr(doc, "_scifig_eq_seq", max(int(prev_seq), int(raw)))
    elif auto_seq:
        attr = "_scifig_eq_seq"
        prev = getattr(doc, attr, None)
        if prev is None:
            # Count existing display equations with numbers; start after them.
            existing = sum(1 for _ in doc.element.body.iter(mq("oMathPara")))
            prev = existing
        cached_number = str(int(prev) + 1)
        setattr(doc, attr, int(prev) + 1)
        display_number = cached_number
        use_field = True

    # Layout table widths (12% / 76% / 12%), scaled to <= page_width_mm
    usable = max(20.0, float(page_width_mm))
    widths_mm = [usable * 0.12, usable * 0.76, usable * 0.12]
    widths_tw = [int(w * 1440.0 / 25.4) for w in widths_mm]
    # guard total twips
    max_tw = int(usable * 1440.0 / 25.4)
    if sum(widths_tw) > max_tw:
        widths_tw[-1] = max(1, widths_tw[-1] - (sum(widths_tw) - max_tw))
    widths_mm = [w * 25.4 / 1440.0 for w in widths_tw]

    table = _make_borderless_layout_table(doc, widths_mm, ncols=3)
    tbl = table._tbl
    tr = etree.SubElement(tbl, wq("tr"))
    trPr = etree.SubElement(tr, wq("trPr"))
    etree.SubElement(trPr, wq("cantSplit"))

    # Cell 1: 12% spacer (empty paragraph, small zero border)
    tc1 = _make_tc(widths_tw[0])
    tr.append(tc1)

    # Cell 2: 76% centered equation
    tc2 = _make_tc(widths_tw[1])
    p2 = tc2.find(wq("p"))
    pPr2 = etree.SubElement(p2, wq("pPr"))
    pPr2 = p2.find(wq("pPr"))
    # pPr must be first child
    p2.remove(pPr2)
    p2.insert(0, pPr2)
    spacing = etree.SubElement(pPr2, wq("spacing"))
    spacing.set(wq("before"), "80")
    spacing.set(wq("after"), "80")
    spacing.set(wq("line"), "240")
    spacing.set(wq("lineRule"), "auto")
    jc2 = etree.SubElement(pPr2, wq("jc"))
    jc2.set(wq("val"), "center")
    if element is not None:
        omp = etree.SubElement(p2, mq("oMathPara"), nsmap={"m": M_NS})
        ompr = etree.SubElement(omp, mq("oMathParaPr"))
        jc = etree.SubElement(ompr, mq("jc"))
        _mval(jc, "center")
        om = etree.SubElement(omp, mq("oMath"))
        # Move children (not the root attrs) into the oMath inside oMathPara
        for child in list(element):
            om.append(copy.deepcopy(child))
    else:
        _append_simple_run(p2, latex_str.strip(), bold=False)
    tr.append(tc2)

    # Cell 3: 12% right-aligned number
    tc3 = _make_tc(widths_tw[2])
    p3 = tc3.find(wq("p"))
    pPr3 = etree.SubElement(p3, wq("pPr"))
    p3.remove(pPr3)
    p3.insert(0, pPr3)
    spacing3 = etree.SubElement(pPr3, wq("spacing"))
    spacing3.set(wq("before"), "80")
    spacing3.set(wq("after"), "80")
    spacing3.set(wq("line"), "240")
    spacing3.set(wq("lineRule"), "auto")
    jc3 = etree.SubElement(pPr3, wq("jc"))
    jc3.set(wq("val"), "right")
    if display_number is not None:
        if bm_name:
            bstart = etree.SubElement(p3, wq("bookmarkStart"))
            bid = _next_bookmark_id(doc)
            bstart.set(wq("id"), str(bid))
            bstart.set(wq("name"), bm_name)
        _append_simple_run(p3, "(")
        if use_field:
            _append_seq_field(p3, display_number)
        else:
            _append_simple_run(p3, display_number)
        _append_simple_run(p3, ")")
        if bm_name:
            bend = etree.SubElement(p3, wq("bookmarkEnd"))
            bend.set(wq("id"), str(bid))
    tr.append(tc3)

    return {
        "table": table,
        "mode": mode,
        "warnings": warnings,
        "formula": latex_str,
        "display_number": display_number,
        "equation_number": display_number,
        "cached_number": cached_number,
        "uses_seq_field": use_field,
        "bookmark_name": bm_name,
        "widths_mm": widths_mm,
    }


# ---------------------------------------------------------------------------
# Equation audit
# ---------------------------------------------------------------------------
_RAW_DOLLAR_RE = re.compile(r"\$\$[^$\n]{1,400}\$\$|(?<!\\)\$(?!\s)[^$\n]{1,240}(?<!\s)\$")
_RAW_LATEX_DELIM_RE = re.compile(r"\\\([^\n]{1,200}\\\)|\\\[[^\n]{1,200}\\\]")


def _word_para_text(p_el: etree._Element) -> str:
    return "".join(t.text or "" for t in p_el.iter(wq("t")))


def validate_docx_equations(docx_path: str | Path) -> dict[str, Any]:
    """Audit every OMML equation, raw LaTeX residue, numbering/alignment and cross-refs."""
    path = Path(docx_path)
    report: dict[str, Any] = {
        "path": str(path),
        "ok": False,
        "errors": [],
        "warnings": [],
        "counts": {
            "oMath": 0,
            "oMathPara": 0,
            "inline_oMath": 0,
            "display_oMathPara": 0,
            "numbered_display": 0,
            "bookmarks": 0,
            "ref_fields": 0,
            "seq_fields": 0,
        },
        "omml_issues": [],
        "raw_latex_formulas": [],
        "equation_numbers": [],
        "alignment_issues": [],
        "numbering_issues": [],
        "broken_refs": [],
        "xsl_found": False,
    }
    xsl = find_mml2omml_xsl()
    report["xsl_found"] = bool(xsl)
    report["mml2omml_xsl"] = str(xsl) if xsl else None

    if not path.is_file():
        report["errors"].append(f"FILE_NOT_FOUND: {path}")
        return report

    try:
        import zipfile

        with zipfile.ZipFile(path, "r") as zf:
            xml_bytes = zf.read("word/document.xml")
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        root = etree.fromstring(xml_bytes, parser)
    except Exception as exc:
        report["errors"].append(f"DOCX_XML_PARSE_FAILED: {type(exc).__name__}: {exc}")
        return report

    errors: list[str] = report["errors"]
    warnings: list[str] = report["warnings"]

    # All bookmarks and fields
    bookmarks: dict[str, dict[str, Any]] = {}
    for bm in root.iter(wq("bookmarkStart")):
        name = bm.get(wq("name"))
        if name:
            bookmarks[name] = {"id": bm.get(wq("id")), "name": name}
    report["counts"]["bookmarks"] = len(bookmarks)

    ref_fields: list[dict[str, Any]] = []
    for p in root.iter(wq("p")):
        instr = "".join(t.text or "" for t in p.iter(wq("instrText")))
        for m in re.finditer(r"\bREF\s+([\"']?)([^\s\\\"']+)\1", instr, flags=re.I):
            ref_fields.append({"target": m.group(2), "instruction": instr.strip(), "paragraph_text": _word_para_text(p)[:120]})
        if re.search(r"\bSEQ\s+Equation\b", instr, flags=re.I):
            report["counts"]["seq_fields"] += 1
    report["counts"]["ref_fields"] = len(ref_fields)
    for rf in ref_fields:
        target = rf["target"]
        if target not in bookmarks:
            report["broken_refs"].append(
                {
                    "target": target,
                    "reason": "REF field points to a bookmark that does not exist",
                    "instruction": rf["instruction"],
                }
            )
    if report["broken_refs"]:
        errors.append(f"BROKEN_EQUATION_CROSS_REFS: {len(report['broken_refs'])} REF field(s) target missing bookmarks")
    # Raw LaTeX \eqref / \ref commands left in body text
    raw_eqrefs: list[dict[str, Any]] = []
    for idx, p in enumerate(root.iter(wq("p"))):
        txt = _word_para_text(p)
        for m in re.finditer(r"\\(?:eq)?ref\{([^{}]+)\}", txt):
            raw_eqrefs.append({"paragraph_index": idx, "target": m.group(1), "context": txt[:120]})
    if raw_eqrefs:
        report["raw_latex_eqrefs"] = raw_eqrefs
        errors.append(f"RAW_LATEX_EQREF: {len(raw_eqrefs)} unconverted \\eqref/\\ref string(s) in body text")

    # oMath audit
    all_omath = list(root.iter(mq("oMath")))
    all_omathpara = list(root.iter(mq("oMathPara")))
    report["counts"]["oMath"] = len(all_omath)
    report["counts"]["oMathPara"] = len(all_omathpara)
    inline_count = 0
    display_count = 0
    for om in all_omath:
        texts = [(t.text or "").strip() for t in om.iter(mq("t"))]
        non_empty = [t for t in texts if t]
        runs = list(om.iter(mq("r")))
        bad_ns = sorted({str(n.tag) for n in om.iter() if isinstance(n.tag, str) and not n.tag.startswith(f"{{{M_NS}}}")})
        parent = om.getparent()
        in_display = parent is not None and parent.tag == mq("oMathPara")
        if in_display:
            display_count += 1
        else:
            inline_count += 1
        if bad_ns:
            report["omml_issues"].append({"kind": "bad_namespace", "tags": bad_ns[:5], "text": "".join(non_empty)[:80]})
        if not non_empty or not runs:
            report["omml_issues"].append({"kind": "empty_omml", "runs": len(runs), "text": "".join(non_empty)[:80]})
    report["counts"]["inline_oMath"] = inline_count
    report["counts"]["display_oMathPara"] = display_count
    if report["omml_issues"]:
        errors.append(f"OMML_VALIDATION_ISSUES: {len(report['omml_issues'])} invalid/empty OMML element(s)")

    # Raw $...$ / $$...$$ / \(...\) residue in body w:t outside OMML (m:t are math ns, not w:t)
    for idx, p in enumerate(root.iter(wq("p"))):
        txt = _word_para_text(p)
        if not txt:
            continue
        for m in _RAW_DOLLAR_RE.finditer(txt):
            report["raw_latex_formulas"].append(
                {"kind": "dollar_delimited", "paragraph_index": idx, "match": m.group(0)[:160], "context": txt[:160]}
            )
        for m in _RAW_LATEX_DELIM_RE.finditer(txt):
            report["raw_latex_formulas"].append(
                {"kind": "backslash_delimited", "paragraph_index": idx, "match": m.group(0)[:160], "context": txt[:160]}
            )
    if report["raw_latex_formulas"]:
        errors.append(
            f"RAW_UNCONVERTED_LATEX: {len(report['raw_latex_formulas'])} raw $...$/$$...$$/\\(...\\) string(s) left in body text"
        )

    # Display equation layout / numbering / alignment audit
    display_records: list[dict[str, Any]] = []
    for omp in all_omathpara:
        om = omp.find(mq("oMath"))
        eq_text = "".join(t.text or "" for t in om.iter(mq("t"))) if om is not None else ""
        # find enclosing table + cells
        anc = omp.getparent()
        tc = None
        tbl = None
        while anc is not None:
            if tc is None and anc.tag == wq("tc"):
                tc = anc
            if anc.tag == wq("tbl"):
                tbl = anc
                break
            anc = anc.getparent()
        row_el = None
        if tc is not None:
            tr_cand = tc.getparent()
            if tr_cand is not None and tr_cand.tag == wq("tr"):
                row_el = tr_cand
        in_3col_layout = False
        center_cell = None
        right_cell = None
        cells: list[etree._Element] = []
        if tbl is not None and row_el is not None:
            cells = [c for c in row_el if isinstance(c.tag, str) and c.tag == wq("tc")]
            if len(cells) == 3:
                in_3col_layout = True
                center_cell = cells[1]
                right_cell = cells[2]
        record: dict[str, Any] = {
            "equation_text": eq_text[:120],
            "in_3col_layout": in_3col_layout,
            "bookmark": None,
            "number_text": None,
            "number_value": None,
            "number_ok": None,
        }
        if in_3col_layout and right_cell is not None and center_cell is not None:
            right_p = right_cell.find(wq("p"))
            center_p = center_cell.find(wq("p"))
            rtxt = _word_para_text(right_p) if right_p is not None else ""
            record["number_text"] = rtxt.strip()
            bm_names = [b.get(wq("name")) for b in right_cell.iter(wq("bookmarkStart")) if b.get(wq("name"))]
            record["bookmark"] = bm_names[0] if bm_names else None
            # center alignment check: paragraph jc or oMathParaPr jc
            center_jc = None
            if center_p is not None:
                j = center_p.find(f"{wq('pPr')}/{wq('jc')}")
                if j is not None:
                    center_jc = j.get(wq("val"))
            ompr = omp.find(mq("oMathParaPr"))
            math_jc = None
            if ompr is not None:
                mjc = ompr.find(mq("jc"))
                if mjc is not None:
                    math_jc = mjc.get(mq("val"))
            if center_jc != "center" and math_jc != "center":
                report["alignment_issues"].append(
                    {"kind": "center_not_centered", "equation": eq_text[:80], "paragraph_jc": center_jc, "math_jc": math_jc}
                )
            right_p_jc = None
            if right_p is not None:
                j2 = right_p.find(f"{wq('pPr')}/{wq('jc')}")
                if j2 is not None:
                    right_p_jc = j2.get(wq("val"))
            if rtxt.strip() and right_p_jc != "right":
                report["alignment_issues"].append(
                    {"kind": "number_not_right_aligned", "equation": eq_text[:80], "paragraph_jc": right_p_jc}
                )
            if not rtxt.strip():
                report["numbering_issues"].append(
                    {"kind": "missing_equation_number", "equation": eq_text[:80], "reason": "3-column equation layout has empty number cell"}
                )
            else:
                mnum = re.match(r"^\(([^()]+)\)$", rtxt.strip())
                if not mnum:
                    report["numbering_issues"].append(
                        {"kind": "malformed_equation_number", "equation": eq_text[:80], "number_text": rtxt.strip()}
                    )
                    record["number_ok"] = False
                else:
                    num = mnum.group(1).strip()
                    record["number_value"] = num
                    record["number_ok"] = True
                    try:
                        record["number_int"] = int(num)
                    except ValueError:
                        pass
        else:
            # standalone display equation is allowed to be unnumbered
            record["number_ok"] = None
            record["unnumbered"] = True
        display_records.append(record)

    report["equation_numbers"] = display_records
    numbered = [r for r in display_records if r.get("number_ok") is True]
    report["counts"]["numbered_display"] = len(numbered)
    # Sequence check among numbered displays (advisory: explicit section-based
    # numbering such as (5) in a snippet must remain valid, so this is a warning)
    report["numbering_warnings"] = []
    ints = [r.get("number_int") for r in numbered]
    if all(v is not None for v in ints) and ints:
        expected = list(range(1, len(ints) + 1))
        if ints != expected:
            numbering_warn = {
                "kind": "non_sequential_equation_numbers",
                "observed": ints,
                "expected": expected,
            }
            report["numbering_warnings"].append(numbering_warn)
            warnings.append(
                f"EQUATION_NUMBER_SEQUENCE_WARNING: observed {ints}, expected {expected} "
                "(may be intentional explicit numbering)"
            )
    if report["alignment_issues"]:
        errors.append(f"EQUATION_ALIGNMENT_ISSUES: {len(report['alignment_issues'])} misaligned equation element(s)")
    if report["numbering_issues"]:
        errors.append(f"EQUATION_NUMBERING_ISSUES: {len(report['numbering_issues'])} numbering problem(s)")

    if report["counts"]["oMathPara"] == 0 and report["counts"]["oMath"] == 0:
        warnings.append("NO_OMML_EQUATIONS: document contains no native OMML equations")

    report["ok"] = len(errors) == 0
    return report
