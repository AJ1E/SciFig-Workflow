"""Unit tests for enhanced audit v3 checks (mark_rim, rim_clip, axes_overlap, bar_nonzero_baseline, missing_colorbar, word_downsampling) and provenance cache."""
from __future__ import annotations

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

from scifig_workflow.audit import audit_figure, inspect_file
from scifig_workflow.provenance import source_hashes


def _codes(issues):
    return {i["code"] for i in issues if i["severity"] in ("error", "warning")}


def test_mark_rim_scatter_and_line2d():
    fig = Figure(figsize=(4, 3), dpi=120)
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.scatter([0.5], [0.5], s=24**2)
    box = dict(facecolor="white", edgecolor="0.7", pad=2)
    txt = ax.text(0.5, 0.565, "Reading", bbox=box, ha="center", va="center")
    assert "mark_rim" in _codes(audit_figure(fig))
    txt.set_position((0.5, 0.72))
    assert "mark_rim" not in _codes(audit_figure(fig))

    fig2 = Figure(figsize=(4, 3), dpi=120)
    FigureCanvasAgg(fig2)
    ax2 = fig2.subplots()
    ax2.set(xlim=(0, 1), ylim=(0, 1))
    ax2.plot([0.5], [0.5], marker="o", ms=24, ls="none")
    txt2 = ax2.text(0.5, 0.42, "Below", bbox=box, ha="center", va="center")
    assert "mark_rim" in _codes(audit_figure(fig2))
    txt2.set_position((0.5, 0.20))
    assert "mark_rim" not in _codes(audit_figure(fig2))


def test_rim_clip_scatter_and_clip_off_exempt():
    fig = Figure(figsize=(4, 3), dpi=120)
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.set(xlim=(0, 1), ylim=(0, 1))
    sc = ax.scatter([0.985], [0.5], s=24**2)
    assert "rim_clip" in _codes(audit_figure(fig))
    sc.set_clip_on(False)
    assert "rim_clip" not in _codes(audit_figure(fig))
    sc.set_clip_on(True)
    sc.set_offsets([[0.88, 0.5]])
    assert "rim_clip" not in _codes(audit_figure(fig))


def test_axes_overlap_vs_twinx_and_inset():
    fig = Figure(figsize=(5, 3), dpi=100)
    FigureCanvasAgg(fig)
    fig.add_axes([0.10, 0.15, 0.50, 0.70])
    fig.add_axes([0.45, 0.15, 0.30, 0.70])
    assert "axes_overlap" in _codes(audit_figure(fig))

    # Twin axes and child inset axes must NOT trigger axes_overlap
    fig2 = Figure(figsize=(5, 3), dpi=100, layout="constrained")
    FigureCanvasAgg(fig2)
    ax = fig2.subplots()
    ax.plot([0, 1], [1, 2])
    ax_r = ax.twinx()
    ax_r.plot([0, 1], [10, 20])
    ins = ax.inset_axes([0.55, 0.15, 0.35, 0.35])
    ins.plot([0, 1], [0, 1])
    assert "axes_overlap" not in _codes(audit_figure(fig2))


def test_bar_nonzero_baseline_and_gantt_exempt():
    fig = Figure(figsize=(4.5, 3), dpi=100, layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.bar(["A", "B", "C"], [82, 88, 94])
    ax.set_ylim(70, 100)
    assert "bar_nonzero_baseline" in _codes(audit_figure(fig))
    ax.set_ylim(0, 105)
    assert "bar_nonzero_baseline" not in _codes(audit_figure(fig))

    # Gantt/range bars with varying left offsets must NOT be flagged
    fig2 = Figure(figsize=(4.5, 3), dpi=100, layout="constrained")
    FigureCanvasAgg(fig2)
    ax2 = fig2.subplots()
    ax2.barh([0, 1, 2], [4, 5, 3], left=[10, 16, 22])
    ax2.set_xlim(8, 28)
    assert "bar_nonzero_baseline" not in _codes(audit_figure(fig2))


def test_missing_colorbar_warning_vs_manual():
    fig = Figure(layout="constrained")
    ax = fig.subplots()
    ax.imshow(np.arange(16).reshape(4, 4))
    issues = audit_figure(fig)
    mc = [i for i in issues if i["code"] == "missing_colorbar"]
    assert len(mc) == 1 and mc[0]["severity"] == "warning"

    # When another colorbar exists in the figure with different clim, stay "manual"
    fig2 = Figure(layout="constrained")
    a1, a2 = fig2.subplots(1, 2)
    im1 = a1.imshow(np.arange(16).reshape(4, 4), vmin=0, vmax=15)
    a2.imshow(np.arange(16).reshape(4, 4), vmin=0, vmax=30)
    fig2.colorbar(im1, ax=a1)
    mc2 = [i for i in audit_figure(fig2) if i["code"] == "missing_colorbar"]
    assert len(mc2) == 1 and mc2[0]["severity"] == "manual"


def _write_raster_pdf(path, px, draw_pt):
    writer = PdfWriter()
    page = writer.add_blank_page(width=288, height=216)
    image = DecodedStreamObject()
    image.update({
        NameObject("/Subtype"): NameObject("/Image"),
        NameObject("/Width"): NumberObject(px),
        NameObject("/Height"): NumberObject(px),
        NameObject("/ColorSpace"): NameObject("/DeviceGray"),
        NameObject("/BitsPerComponent"): NumberObject(8),
    })
    image.set_data(b"\x80" * (px * px))
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/img"): writer._add_object(image)})
    })
    stream = DecodedStreamObject()
    stream.set_data(f"q {draw_pt} 0 0 {draw_pt} 10 10 cm /img Do Q".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as f:
        writer.write(f)


def test_word_downsampling_pdf_signatures(tmp_path):
    p96 = tmp_path / "word96.pdf"
    _write_raster_pdf(p96, px=192, draw_pt=144)  # 96.0 ppi
    rep96 = inspect_file(p96)
    assert {"low_ppi", "word_svg_rasterized"} <= _codes(rep96["issues"])

    p200 = tmp_path / "word200.pdf"
    _write_raster_pdf(p200, px=400, draw_pt=144)  # 200.0 ppi
    rep200 = inspect_file(p200)
    assert {"low_ppi", "word_png_downsampled"} <= _codes(rep200["issues"])

    p300 = tmp_path / "clean300.pdf"
    _write_raster_pdf(p300, px=600, draw_pt=144)  # 300.0 ppi
    rep300 = inspect_file(p300)
    assert not (_codes(rep300["issues"]) & {"low_ppi", "word_svg_rasterized", "word_png_downsampled"})


def test_provenance_source_hashes_include_new_modules():
    hashes = source_hashes()
    assert {"workflow.py", "plots.py", "recommend.py", "audit.py", "provenance.py"} <= set(hashes)
    assert source_hashes() == hashes
