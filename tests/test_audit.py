"""Small independent examples for detection and false-positive regression tests."""

import json

import matplotlib as mpl
from matplotlib.figure import Figure
import numpy as np
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
import pytest

from scifig_workflow.audit import audit_figure, inspect_file


def codes(issues):
    json.dumps(issues, allow_nan=False)
    for item in issues:
        assert item["severity"] in {"error", "warning", "manual"}
        assert item["object"] and item["message"]
    return {item["code"] for item in issues}


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_empty_colorbar_03c(orientation):
    fig = Figure(layout="constrained")
    ax = fig.subplots()
    image = ax.imshow(np.arange(16).reshape(4, 4))
    assert codes(audit_figure(fig)) == {"missing_colorbar"}
    bar = fig.colorbar(image, ax=ax, orientation=orientation)
    assert audit_figure(fig) == []
    bar.solids.set_visible(False)  # ticks and outline remain visible
    issues = audit_figure(fig)
    assert codes(issues) == {"empty_colorbar"}
    assert issues[0]["object"] == "axes[1]"
    assert issues[0]["severity"] == "error"


@pytest.mark.parametrize("separate", [False, True])
def test_shared_colorbar_and_non_scalar_image(separate):
    fig = Figure(layout="constrained")
    left, right = fig.subplots(1, 2)
    norm = mpl.colors.Normalize(0, 5)
    left.imshow([[1, 2], [1, 4]], norm=mpl.colors.Normalize(0, 5) if separate else norm)
    image = right.pcolormesh([[2, 3], [1, 4]], norm=norm)
    fig.colorbar(image, ax=[left, right])
    assert audit_figure(fig) == []
    rgb = Figure()
    rgb.subplots().imshow(np.zeros((5, 4, 3)))
    assert "missing_colorbar" not in codes(audit_figure(rgb))


def test_inset_colorbar_over_nonuniform_image():
    fig = Figure()
    ax = fig.subplots()
    image = ax.imshow([[0, 1], [1, 2]])
    inset = ax.inset_axes([0.1, 0.2, 0.05, 0.6])
    bar = fig.colorbar(image, cax=inset)
    inset.patch.set_visible(False)
    assert "missing_colorbar" not in codes(audit_figure(fig))
    bar.solids.set_visible(False)
    issues = audit_figure(fig)
    assert any(i["code"] == "empty_colorbar" and "child_axes" in i["object"]
               for i in issues)


def test_overlapping_english_labels_04a():
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.subplots()
    ax.set_xlim(-0.8, 2.8)
    ax.set_xticks([0, 1, 2], ["Untreated baseline", "First intervention", "Second intervention"])
    issues = audit_figure(fig)
    assert "text_overlap" in codes(issues)
    assert any("tick" in i["object"] and "intervention" in i["object"] for i in issues)
    for label in ax.get_xticklabels():
        label.set_rotation(45)
    assert audit_figure(fig) == []


def test_subtitle_edges_04b_and_left_title():
    fig = Figure()
    subtitle = fig.text(0.5, 1.01, "Change relative to baseline", ha="center", va="top")
    assert codes(audit_figure(fig)) == {"text_clipped"}
    subtitle.set_y(1)
    assert codes(audit_figure(fig)) == {"text_near_edge"}
    subtitle.set_y(0.98)
    assert audit_figure(fig) == []
    ax = fig.subplots()
    ax.set_title("By site", loc="left", y=1.2)
    assert any(i["code"] == "text_clipped" and "left_title" in i["object"]
               for i in audit_figure(fig))


def test_legend_hidden_text_and_annotation_arrows():
    fig = Figure()
    ax = fig.subplots()
    ax.plot([0, 1], [1, 0], label="Control")
    legend = ax.legend(loc="center")
    label = ax.text(0.5, 0.5, "Measured", va="center", ha="center")
    assert any(i["code"] == "text_overlap" and "legend" in i["object"]
               for i in audit_figure(fig))
    label.set_visible(False)
    ax.annotate("Endpoint", xy=(0.8, 0.2), xytext=(0.12, 0.28), arrowprops={"arrowstyle": "->"})
    ax.annotate("Outside", xy=(100, 100), annotation_clip=True)
    # Hiding the text still leaves the framed legend across the diagonal.
    issues = audit_figure(fig)
    assert len(issues) == 1 and issues[0]["code"] == "line_overlap"
    assert "lines[0]" in issues[0]["object"] and "legend" in issues[0]["object"]
    legend.set_loc("upper right")
    assert audit_figure(fig) == []
    legend.set_visible(False)
    label.set_position((0.8, 0.8))
    label.set_visible(True)
    assert audit_figure(fig) == []


def test_log_domain_and_local_contrast():
    fig = Figure()
    ax = fig.subplots()
    ax.plot([1, 2, 3], [0, 1, 10])
    ax.set_yscale("log")
    ax.text(0.8, 0.2, "Ratio", transform=ax.transAxes, color="#eee")
    assert {"log_domain", "low_contrast"} <= codes(audit_figure(fig))
    ax.set_facecolor("#222")
    assert "low_contrast" not in codes(audit_figure(fig))


def test_blank_and_flat_scales():
    fig = Figure()
    image = fig.subplots().imshow(np.ones((3, 3)))
    assert "flat_scale" in codes(audit_figure(fig))
    image.set_data(np.full((3, 3), np.nan))
    assert "empty_scale" in codes(audit_figure(fig))


def test_png_metadata_and_width_override(tmp_path):
    path = tmp_path / "figure.PNG"
    image = Image.new("RGB", (600, 300))
    image.save(path)
    report = inspect_file(path)
    assert report["effective_ppi"] is None
    assert {"width_unknown", "ppi_unknown", "no_live_text"} <= codes(report["issues"])
    image.save(path, dpi=(300, 300))
    report = inspect_file(path)
    assert report["width_mm"] == pytest.approx(50.8, abs=0.01)
    assert "low_ppi" not in codes(report["issues"])
    report = inspect_file(path, width_mm=101.6)
    assert report["effective_ppi"] == pytest.approx(150)
    assert "low_ppi" in codes(report["issues"])


@pytest.mark.parametrize("kind", ["pdf", "svg"])
def test_print_scale_and_live_text(tmp_path, kind):
    fig = Figure(figsize=(4, 2))
    ax = fig.subplots()
    ax.set_axis_off()
    ax.imshow([[0, 1], [1, 0]], interpolation="nearest")
    fig.text(0.1, 0.2, "Sample", fontsize=10)
    path = tmp_path / ("figure." + kind)
    with mpl.rc_context({"pdf.fonttype": 42, "svg.fonttype": "none"}):
        fig.savefig(path, dpi=160)
    report = inspect_file(path, width_mm=50.8)
    json.dumps(report, allow_nan=False)
    assert report["width_mm"] == pytest.approx(101.6)
    assert report["height_mm"] == pytest.approx(50.8)
    assert report["editable_text"]
    assert report["min_text_pt"] == pytest.approx(5)
    assert report["effective_ppi"] == pytest.approx(320, abs=1)
    assert "small_text" in codes(report["issues"])
    if kind == "pdf":
        assert report["fonts"] and all(font["embedded"] for font in report["fonts"])
    full = inspect_file(path)
    assert full["min_text_pt"] == pytest.approx(10)
    assert {"low_ppi", "visual_review"} <= codes(full["issues"])


@pytest.mark.parametrize("fonttype", [3, 42])
def test_font_streams_and_type3(tmp_path, fonttype):
    path = tmp_path / "font.pdf"
    fig = Figure()
    fig.text(0.2, 0.3, "Measured")
    with mpl.rc_context({"pdf.fonttype": fonttype, "pdf.use14corefonts": False}):
        fig.savefig(path)
    report = inspect_file(path)
    assert report["fonts"][0]["embedded"]
    assert ("type3_font" in codes(report["issues"])) == (fonttype == 3)
    assert report["effective_ppi"] is None
    assert "ppi_unknown" not in codes(report["issues"])
    with mpl.rc_context({"pdf.use14corefonts": True}):
        fig.savefig(path)
    report = inspect_file(path)
    assert not report["fonts"][0]["embedded"]
    assert "font_unembedded" in codes(report["issues"])


def test_pdf_image_drawn_twice_in_rotated_page(tmp_path):
    writer = PdfWriter()
    page = writer.add_blank_page(width=144, height=72)
    page.rotate(90)
    image = DecodedStreamObject()
    image.update({NameObject("/Subtype"): NameObject("/Image"),
                  NameObject("/Width"): NumberObject(120),
                  NameObject("/Height"): NumberObject(120),
                  NameObject("/ColorSpace"): NameObject("/DeviceGray"),
                  NameObject("/BitsPerComponent"): NumberObject(8)})
    image.set_data(bytes(120 * 120))
    form = DecodedStreamObject()
    form[NameObject("/Subtype")] = NameObject("/Form")
    form[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/patch"): writer._add_object(image)})
    })
    form.set_data(b"18 0 0 18 0 0 cm /patch Do")
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): DictionaryObject({NameObject("/square"): writer._add_object(form)})
    })
    stream = DecodedStreamObject()
    stream.set_data(b"q 2 0 0 2 20 20 cm /square Do Q /square Do")
    page[NameObject("/Contents")] = writer._add_object(stream)
    path = tmp_path / "forms.pdf"
    writer.write(path)
    report = inspect_file(path)
    assert report["width_mm"] == pytest.approx(25.4)
    assert [i["effective_ppi"] for i in report["images"]] == pytest.approx([240, 480])
    assert report["effective_ppi"] == pytest.approx(240)


def test_svg_outline_and_unknown_resolution(tmp_path):
    path = tmp_path / "example.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 50 30">'
        '<defs><text>Unused</text></defs><path d="M0,0 L1,1"/>'
        '<image href="external.png" width="20" height="10"/></svg>',
        encoding="utf-8",
    )
    report = inspect_file(path)
    assert not report["editable_text"]
    assert report["width_mm"] is None
    assert {"no_live_text", "ppi_unknown", "width_unknown"} <= codes(report["issues"])


@pytest.mark.parametrize("width", [0, -1, np.nan, np.inf])
def test_invalid_width(width):
    with pytest.raises(ValueError, match="width_mm"):
        inspect_file("example.png", width)
