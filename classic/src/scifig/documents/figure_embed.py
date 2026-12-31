"""SciFig figure placement bridge for native Word and portable DOCX assembly.

Based on ``docs/v3/word_pdf_export_guide.md``: prefer outlined, opaque SVG
(legend framealpha=1.0 and opaque grids) or EMF. Word can downsample even a
600-DPI PNG to ~200 effective PPI, and rasterize alpha SVG at ~96 PPI. Only
the *exported PDF* establishes clarity; source image DPI is not evidence.
"""
from __future__ import annotations

from pathlib import Path
import re
import tempfile
import uuid
import warnings

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm
from lxml import etree

from .ooxml_utils import add_caption


def _check_svg(image):
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    root = etree.parse(str(image), parser).getroot()
    issues = []
    if root.xpath(".//*[local-name()='text']"):
        issues.append("live SVG text can be remapped; export svg.fonttype='path'")
    for el in root.iter():
        props = dict(el.attrib)
        for part in props.get("style", "").split(";"):
            if ":" in part:
                key, val = part.split(":", 1)
                props[key.strip()] = val.strip()
        for key in ("opacity", "fill-opacity", "stroke-opacity"):
            if key in props:
                value = props[key]
                try:
                    alpha = float(value.rstrip("%")) / (100 if value.endswith("%") else 1)
                    if 0 < alpha < 1:
                        issues.append("partial transparency can rasterize at ~96 PPI; use framealpha=1.0")
                except ValueError:
                    issues.append("SVG opacity could not be validated")
    if issues:
        warnings.warn("; ".join(dict.fromkeys(issues)), RuntimeWarning, stacklevel=3)


def insert_figure_docx(doc_or_path, image_path, width_mm=140.0, caption="",
        figure_label=None, bookmark_name=None, lock_aspect=True,
        keep_with_caption=True, use_com_for_vector=True):
    """Append an inline image and auto-numbered caption, preserving their order.

    A Document argument is updated in place and returned. A path argument
    produces and returns a distinct ``*_figures.docx`` copy; repeat calls can
    pass that returned path. Existing output files are refused. Vector input
    uses a temporary native Word round-trip, with no raster stand-in. Set
    use_com_for_vector=False only with a same-stem high-DPI PNG fallback.

    When a caption exists its image paragraph always keeps with the caption;
    keep_with_caption additionally controls keep-together on the caption.
    """
    image = Path(image_path).resolve()
    if not image.is_file():
        raise FileNotFoundError(image)
    if not 0 < float(width_mm) < 10000:
        raise ValueError("width_mm must be positive")
    path_input = isinstance(doc_or_path, (str, Path))
    source = Path(doc_or_path).resolve() if path_input else None
    output = source.with_name(source.stem + "_figures.docx") if path_input else None
    if output is not None and output.exists():
        raise FileExistsError(output)
    doc = Document(source) if path_input else doc_or_path
    vector = image.suffix.lower() in {".svg", ".emf"}
    if image.suffix.lower() == ".svg":
        _check_svg(image)
    if vector and not use_com_for_vector:
        fallback = image.with_suffix(".png")
        if not fallback.is_file():
            raise ValueError("Vector input requires native Word COM or a same-stem PNG fallback")
        warnings.warn("Using PNG fallback; Word PDF export may reduce effective PPI to ~200. "
                      "Verify the exported PDF.", RuntimeWarning, stacklevel=2)
        image, vector = fallback, False
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.keep_together = True
    # An academic Normal style often uses exact 20pt spacing; inheriting it
    # clips a tall inline figure to one text line in Word's exported PDF.
    p.paragraph_format.line_spacing = 1.0
    p.paragraph_format.first_line_indent = Mm(0)
    p._p.get_or_add_pPr().get_or_add_ind().set(qn("w:firstLineChars"), "0")
    marker = "SCIFIG_" + uuid.uuid4().hex
    if vector:
        p.add_run(marker)
    else:
        shape = p.add_run().add_picture(str(image), width=Mm(width_mm))
        if lock_aspect:
            # DrawingML declares the aspect lock explicitly for subsequent edits.
            nv = shape._inline.find(qn("wp:cNvGraphicFramePr"))
            if nv is None:
                nv = OxmlElement("wp:cNvGraphicFramePr")
                shape._inline.insert(2, nv)
            locks = nv.find(qn("a:graphicFrameLocks"))
            if locks is None:
                locks = OxmlElement("a:graphicFrameLocks")
                nv.append(locks)
            locks.set("noChangeAspect", "1")
    cap_text = str(caption or "").strip()
    if figure_label is None:
        has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in cap_text)
        figure_label = "图" if has_cjk else "Figure"
    # Avoid redundant prefixing like "Figure 1 Figure 1: ..."
    cap_clean = re.sub(r"^(?:Figure|Fig\.?|图)\s*\d+\s*[:：.\-]?\s*", "", cap_text, flags=re.IGNORECASE)
    cp = add_caption(doc, label=figure_label, seq_name="Figure", text=cap_clean,
                     bookmark_name=bookmark_name)
    cp.paragraph_format.keep_together = bool(keep_with_caption)
    cp.paragraph_format.first_line_indent = Mm(0)
    cp._p.get_or_add_pPr().get_or_add_ind().set(qn("w:firstLineChars"), "0")
    if vector:
        from .word_com import insert_vector_picture_com
        with tempfile.TemporaryDirectory(prefix="scifig_figure_") as tmp:
            draft, native = Path(tmp) / "draft.docx", Path(tmp) / "native.docx"
            doc.save(draft)
            insert_vector_picture_com(draft, native, marker, image, width_mm)
            loaded = Document(native)
            # Replace the package as well as body XML: SVG media relationships
            # must travel with the document, including Word's PNG preview part.
            doc._part = loaded._part
            doc._element = loaded._element
            doc._Document__body = None
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            doc.save(stream)
        return output
    return doc


def verify_embedded_figures_in_pdf(pdf_path, min_ppi_photo=300.0, min_ppi_lineart=600.0):
    """Return the full native preflight plus observed raster/vector metrics.

    Per-page drawing counts include rules/decoration. They are evidence of
    paths in the PDF, not proof that a particular figure retained its vectors.
    ``vector_only_pages`` means drawings > 0 and zero raster placements.
    """
    from scifig.preflight import preflight_pdf
    result = preflight_pdf(pdf_path, min_ppi_photo=min_ppi_photo,
                           min_ppi_lineart=min_ppi_lineart)
    pages = result.get("pages", [])
    result["effective_ppi"] = [image["effective_ppi"] for image in result.get("images", [])]
    result["vector_count"] = result.get("total_drawings", 0)
    result["vector_only_pages"] = [page["page"] for page in pages
        if page.get("drawing_count", 0) > 0 and page.get("image_count", 0) == 0]
    result["has_raster_images"] = bool(result.get("image_count", 0))
    return result
