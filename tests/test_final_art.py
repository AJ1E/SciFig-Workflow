"""Final-size bitmap and object location regressions."""

import json

from matplotlib.figure import Figure
from matplotlib.transforms import Bbox
from PIL import Image
import pytest

from scifig_workflow import audit_figure, inspect_file
from scifig_workflow.cli import main
from scifig_workflow.profiles import apply_profile


def codes(report):
    return {item["code"] for item in report["issues"]}


@pytest.mark.parametrize("mode", ["L", "RGB"])
def test_final_tiff_cli(tmp_path, capsys, mode):
    path = tmp_path / "figure.TIF"
    Image.new(mode, (1200, 900)).save(path, dpi=(300, 300), compression="tiff_lzw")
    assert main(["check", str(path), "--profile", "plos-one", "--strict"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["format"] == "tiff"
    assert report["width_mm"] == pytest.approx(101.6)
    assert report["effective_ppi"] == pytest.approx(300)
    assert report["tiff"]["compression"] == 5
    assert "profile_text_unknown" in codes(report)
    assert main(["check", str(path), "--width-mm", "130", "--profile", "plos-one"]) == 1
    assert "profile_ppi" in codes(json.loads(capsys.readouterr().out))


def test_tiff_multiple_and_alpha(tmp_path):
    path = tmp_path / "figure.tiff"
    img = Image.new("RGBA", (900, 800))
    img.save(path, save_all=True, append_images=[img.copy()])
    raw = inspect_file(path)
    assert raw["width_mm"] is None and raw["effective_ppi"] is None
    assert {"multiple_frames", "width_unknown", "ppi_unknown"} <= codes(raw)
    report = apply_profile(raw, "plos-one")
    assert {"profile_frames", "profile_alpha", "profile_compression"} <= codes(report)
    assert "profile_format" not in codes(report)
    nature = apply_profile(raw, "nature", "line")
    assert {"profile_ppi_inapplicable", "profile_vector"} <= codes(nature)
    assert "profile_ppi" not in codes(nature)


def test_tiff_physical_units_and_orientation(tmp_path):
    path = tmp_path / "figure.tiff"
    img = Image.new("L", (800, 400))
    img.save(path, tiffinfo={282: 200, 283: 80, 296: 3, 274: 6})
    report = inspect_file(path)
    assert report["images"][0]["pixels"] == (400, 800)
    assert report["width_mm"] == pytest.approx(50)
    assert report["height_mm"] == pytest.approx(40)
    assert report["effective_ppi"] == pytest.approx(203.2)


@pytest.mark.parametrize("orientation", range(1, 9))
def test_both_raster_axes_and_relative_pixel_aspect(tmp_path, orientation):
    path = tmp_path / "axis.tiff"
    img = Image.new("L", (1200, 600))
    tags = {282: 600, 283: 300, 296: 1, 274: orientation}
    img.save(path, tiffinfo=tags)
    assert inspect_file(path)["width_mm"] is None
    raw = inspect_file(path, 101.6)
    assert raw["target_height_mm"] == pytest.approx(101.6)
    assert raw["effective_ppi"] == pytest.approx(150)
    assert "profile_ppi" in codes(apply_profile(raw, "nature", "photo"))
    tags.update({282: 900, 283: 300, 296: 2})
    Image.new("RGB", (3600, 1200)).save(path, tiffinfo=tags, compression="tiff_lzw")
    raw = inspect_file(path)
    assert raw["width_mm"] == pytest.approx(101.6)
    assert raw["height_mm"] == pytest.approx(101.6)
    assert sorted(raw["images"][0]["axes_ppi"]) == pytest.approx([300, 900])
    assert "profile_ppi" in codes(apply_profile(raw, "plos-one"))


def test_eps_requires_external_check(tmp_path):
    with pytest.raises(ValueError, match="TIFF"):
        inspect_file(tmp_path / "figure.eps")


@pytest.mark.parametrize("level", ["figure", "axes[0]"])
def test_overlap_uses_same_legend_number_as_text(level):
    fig = Figure()
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.plot([0, 1], [0, 1], label="Trace")
    (fig if level == "figure" else ax).legend(loc="center")
    problems = audit_figure(fig)
    assert any(i["object"] == f"axes[0].lines[0] / {level}.legend[0]"
               for i in problems if i["code"] == "line_overlap")


def test_text_clipped_completely_off_page():
    fig = Figure()
    text = fig.text(.5, .5, "Station", clip_on=True)
    text.set_clip_box(Bbox.from_bounds(-250, -250, 100, 100))
    assert any(i["code"] == "text_clipped" and "Station" in i["object"]
               for i in audit_figure(fig))
