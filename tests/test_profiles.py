"""Exercise venue rules against local exports. No network needed."""

from copy import deepcopy
import json

import pytest
from matplotlib.figure import Figure
from PIL import Image
from pypdf import PdfWriter

from scifig_workflow.audit import inspect_file
from scifig_workflow.profiles import ART_TYPES, PROFILES, apply_profile


def findings(report, code):
    return [item for item in report["issues"] if item["code"] == f"profile_{code}"]


def raster(tmp_path, pixels, **options):
    path = tmp_path / "test.png"
    Image.new("RGB", (pixels, 80)).save(path, **options)
    return path


def test_sources_and_base_findings_are_preserved(tmp_path):
    raw = inspect_file(raster(tmp_path, 80))
    before = deepcopy(raw)
    for name in PROFILES:
        report = apply_profile(raw, name)
        info = json.loads(json.dumps(report))["profile"]
        assert info["id"] == name and info["art"] == "auto"
        assert info["scope"] and info["checked_on"] and info["sources"]
        assert all(url.startswith("https://") for url in info["sources"].values())
        assert all(item in report["issues"] for item in before["issues"])
        assert findings(report, "review")[0]["severity"] == "manual"
    assert raw == before
    with pytest.raises(ValueError, match="profile"):
        apply_profile(raw, "unknown")
    with pytest.raises(ValueError, match="art"):
        apply_profile(raw, "ieee", "unknown")


@pytest.mark.parametrize("art,threshold", [("photo", 300), ("line", 600)])
def test_ieee_requires_strictly_more_at_placement(tmp_path, art, threshold):
    path = raster(tmp_path, threshold)
    at_limit = apply_profile(inspect_file(path, 25.4), "ieee", art)
    assert findings(at_limit, "ppi")[0]["severity"] == "error"
    assert not findings(apply_profile(inspect_file(path, 25), "ieee", art), "ppi")


def test_png_resolution_tag_rounding_needs_confirmation(tmp_path):
    path = raster(tmp_path, 500, dpi=(600, 600))
    report = apply_profile(inspect_file(path), "ieee", "line")
    assert findings(report, "ppi_boundary")[0]["severity"] == "manual"


@pytest.mark.parametrize("art,limit", [("photo", 300), ("combination", 500), ("line", 1000)])
def test_publisher_only_levels_are_advisory(tmp_path, art, limit):
    path = raster(tmp_path, limit)
    name = "signal-processing"
    assert not findings(apply_profile(inspect_file(path, 25.4), name, art), "ppi")
    report = apply_profile(inspect_file(path, 26), name, art)
    assert findings(report, "ppi")[0]["severity"] == "warning"
    assert "unverified" in report["profile"]["scope"]
    assert report["profile"]["unverified_source"].startswith("https://www.sciencedirect.com/")


def test_auto_never_assumes_a_bitmap_is_line_art(tmp_path):
    raw = inspect_file(raster(tmp_path, 400), 25.4)
    report = apply_profile(raw, "ieee")
    assert not findings(report, "ppi")
    assert findings(report, "art_unknown")[0]["severity"] == "manual"
    assert findings(apply_profile(raw, "nature", "line"), "vector")[0]["severity"] == "error"
    assert not findings(apply_profile(raw, "nature", "photo"), "vector")


def test_svg_placement_and_unknown_linked_image(tmp_path):
    path = tmp_path / "test.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="240mm" height="120mm">'
        '<text font-size="9pt">Label</text><image id="linked" href="photo.jpg"/></svg>',
        encoding="utf-8",
    )
    report = apply_profile(inspect_file(path, 120), "nature", "photo")
    assert not findings(report, "width")
    assert findings(report, "text")[0]["severity"] == "warning"
    assert findings(report, "ppi_unknown")[0]["object"] == "linked"


def test_vector_pdf_uses_each_page_and_has_no_raster_floor(tmp_path):
    path = tmp_path / "pages.pdf"
    writer = PdfWriter()
    writer.add_blank_page(252, 144)
    writer.add_blank_page(360, 720)
    writer.write(str(path))
    raw = inspect_file(path)
    report = apply_profile(raw, "ieee", "line")
    assert [item["object"] for item in findings(report, "width")] == ["page[2]"]
    assert not findings(report, "ppi") and not findings(report, "ppi_unknown")
    assert findings(apply_profile(raw, "nature"), "height")[0]["object"] == "page[2]"


def test_distinguish_mixed_image_placements_and_page_details():
    raw = dict(format="pdf", issues=[], pages=[
        dict(target_width_mm=89, target_height_mm=60, min_text_pt=6, min_stroke_pt=0.5),
        dict(target_width_mm=183, target_height_mm=90, min_text_pt=4, min_stroke_pt=0.2,
             min_text_object="page[2]/F1", min_stroke_object="page[2]/path"),
    ], images=[
        dict(object="photo@1", effective_ppi=300),
        dict(object="photo@2", effective_ppi=260),
        dict(object="unknown", effective_ppi=None),
    ])
    report = apply_profile(raw, "nature", "photo")
    for code, target in (("text", "page[2]/F1"), ("stroke", "page[2]/path"),
                         ("ppi", "photo@2"), ("ppi_unknown", "unknown")):
        assert [item["object"] for item in findings(report, code)] == [target]


def test_hybrid_pdf_scaling_changes_vector_and_image_findings(tmp_path):
    path = tmp_path / "hybrid.pdf"
    fig = Figure(figsize=(2, 2))
    ax = fig.add_axes([0, 0, 0.5, 0.5])
    ax.set_axis_off()
    ax.imshow(Image.new("RGB", (180, 180)), interpolation="none")
    ax.plot([0, 50], [0, 60], linewidth=0.4)
    fig.text(0.1, 0.8, "Test", fontsize=6)
    fig.savefig(path, format="pdf")
    full = apply_profile(inspect_file(path, 50.8), "nature", "photo")
    assert findings(full, "ppi")[0]["object"].startswith("page[1]/")
    assert not findings(full, "stroke") and not findings(full, "text")
    half = apply_profile(inspect_file(path, 25.4), "nature", "photo")
    assert not findings(half, "ppi")
    assert findings(half, "text")[0]["object"] == half["min_text_object"]
    assert findings(half, "stroke")[0]["object"] == half["min_stroke_object"]


@pytest.mark.parametrize("resolution", [299, 300, 600, 601])
def test_plos_final_format_and_inclusive_range(tmp_path, resolution):
    path = raster(tmp_path, resolution * 3)
    report = apply_profile(inspect_file(path, 76.2), "plos-one")
    assert findings(report, "format")[0]["severity"] == "error"
    assert bool(findings(report, "ppi")) == (resolution not in (300, 600))
    assert not findings(report, "width")
    assert findings(apply_profile(inspect_file(path, 60), "plos-one"), "width")


def test_chi_requires_manual_alt_text_but_sets_no_dpi(tmp_path):
    raw = inspect_file(raster(tmp_path, 15), 89)
    for art in ART_TYPES:
        report = apply_profile(raw, "chi-2026", art)
        assert not findings(report, "ppi")
        assert any("TAPS" in item["message"] and "PCS" in item["message"]
                   for item in findings(report, "review"))
