import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scifig_workflow import audit_figure, diagnose, gallery, plot, verify
from scifig_workflow.cases import CASES
from scifig_workflow.cli import main
from scifig_workflow.workflow import canvas


def test_diagnose_does_not_infer_a_design(tmp_path):
    p = tmp_path / "input.csv"
    p.write_bytes(b"epoch,mean,id,site\n1,3,A,North\n1,3,A,North\n2,,A,North\n")
    assert diagnose(p)["line_order"] is None
    d = diagnose(p, x="epoch", y="mean", unit="id", group="site")
    assert d["repeated_unit_rows"] == 2 and d["duplicate_rows"] == 1
    assert d["columns"]["mean"]["missing"] == 1 and d["line_order"].startswith("repeated")
    assert all(s in str(d["suggestions"]) for s in ["summaries", "independent", "gaps", "IDs"])
    with pytest.raises(ValueError, match="both"):
        diagnose(p, x="epoch")
    with pytest.raises(ValueError, match="distinct"):
        diagnose(p, x="id", y="mean", unit="id")
    p.write_bytes(b"row,reading,batch\n1,NaN,X \n2,3,X\n")
    d = diagnose(p, x="row", y="reading", group="batch")
    assert d["columns"]["reading"]["kind"] == "mixed"
    assert "row index" in str(d) and "padding" in str(d)
    assert main(["diagnose", str(p), "--x", "row", "--y", "reading"]) == 0


def test_verify_custom(tmp_path):
    src = tmp_path / "private-input.csv"
    src.write_bytes(b"x,y\n0,3\n1,4\n")
    out = tmp_path / "out"
    m = plot(src, x="x", y="y", out=out, dpi=90)
    assert src.name not in str(m)
    assert verify(out, input=src)["matches"]
    with pytest.raises(ValueError, match="--input"):
        verify(out)
    src.write_bytes(b"x,y\n0,4\n1,4\n")
    assert verify(out, input=src)["changed"] == ["input_sha256"]
    assert main(["verify", str(out), "--input", str(src)]) == 1
    (out / "figure.pdf").unlink()
    (out / "figure.png").write_bytes(b"truncated")
    assert set(verify(out, input=src)["changed"]) == {"input_sha256", "figure.pdf", "figure.png"}


def test_published_gallery_matches_manifests():
    root = Path(__file__).resolve().parents[1] / "gallery"
    for case in CASES:
        # CI may use different Python and dependency versions from the build.
        assert verify(root / case)["changed"] == [], case


def test_verify_example(tmp_path):
    gallery("paired", out=tmp_path, dpi=90)
    d = tmp_path / "paired"
    for name in ("figure.svg", "outlined.svg"):
        assert b"\r\n" not in (d / name).read_bytes()
    assert main(["verify", str(d)]) == 0
    p = d / "manifest.json"
    m = json.loads(p.read_bytes())
    m["sources"]["themes.json"] = "changed"
    m["versions"]["numpy"] = "changed"
    m["command"] = "del example"
    p.write_text(json.dumps(m), encoding="utf8")
    r = verify(d)
    assert r["changed"] == ["source_code"] and r["environment_drift"] == ["versions"]
    m["files"]["../extra"] = ""
    p.write_text(json.dumps(m), encoding="utf8")
    with pytest.raises(ValueError, match="file list"):
        verify(d)


@pytest.mark.parametrize("kind", ["line", "scatter"])
@pytest.mark.parametrize("bad", [True, False])
@pytest.mark.parametrize("feature", ["legend", "text", "limits"])
def test_marker_controls(kind, bad, feature):
    with canvas(100) as fig:
        ax = fig.subplots()
        xs = [1, 2 if feature == "limits" and bad else 1.4]
        if kind == "line":
            ax.plot(xs, [1, 1], "o-", label="Results")
        else:
            ax.scatter(xs, [1, 1], label="Results")
        ax.set(xlim=(0, 1.8), ylim=(0, 2))
        if feature == "legend":
            ax.legend(loc="center" if bad else "upper right")
        if feature == "text":
            ax.text(1, 1 if bad else 1.8, "Sample", ha="center", va="center")
        codes = {issue["code"] for issue in audit_figure(fig)}
        expected = "mark_outside" if feature == "limits" else "mark_overlap"
        assert (expected in codes) == bad


@pytest.mark.parametrize("width", [65, 88.9])
def test_multicolumn_and_log_axis(tmp_path, width):
    src = tmp_path / "log.csv"
    names = ["Control", "Treatment A", "Treatment B"]
    src.write_text("t,y,g\n" + "".join(f"{i},{3+i+j/10},{name}\n"
                   for j, name in enumerate(names) for i in (0, 1)), encoding="utf8")
    m = plot(src, x="t", y="y", group="g", log_y=True, title="Growth", width_mm=width,
             out=tmp_path, dpi=90)
    assert not m["issues"]
    root = ET.parse(tmp_path / "figure.svg")
    labels = [t.text for t in root.findall(".//{*}text")]
    assert all(n in labels for n in names)
    assert not any("mathdefault" in str(t) for t in labels)
    assert sum(1 for t in labels if t and t.startswith(("3", "4"))) >= 2
    assert main(["check", str(tmp_path / "figure.pdf"), "--width-mm", "24", "--strict"]) == 1


def test_alpha_arrays_and_figure_legend():
    import numpy as np
    with canvas(100) as fig:
        ax = fig.subplots()
        ax.pcolormesh(np.ones((2, 2)), alpha=np.ones((2, 2)))
        scatter = ax.scatter([1, 3], [1, 1], alpha=np.array([.3, 0]), label="Site")
        ax.set(xlim=(0, 2), ylim=(0, 2))
        fig.legend(loc="center")
        codes = {x["code"] for x in audit_figure(fig)}
        assert "mark_overlap" in codes and "mark_outside" not in codes
        scatter.set_alpha(np.array([0, .7]))
        assert "mark_outside" in {x["code"] for x in audit_figure(fig)}


def test_svg_use_and_missing_png_checksum(tmp_path):
    from scifig_workflow import inspect_file
    from PIL import Image
    f = tmp_path / "placed.svg"
    f.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96">'
                 '<g style="font-size:12px"><defs><text id="t">A</text></defs>'
                 '<use href="#t" font-size="4px"/></g></svg>', encoding="utf8")
    assert inspect_file(f)["min_text_pt"] == pytest.approx(3.)
    f = tmp_path / "image.png"
    Image.new("RGB", (10, 10)).save(f)
    data = f.read_bytes()
    for cut in (4, 8, 14):
        f.write_bytes(data[:-cut])
        with pytest.raises(ValueError, match="Re-export"):
            inspect_file(f)
    bad = bytearray(data)
    bad[data.index(b"IDAT") + 4] ^= 1
    f.write_bytes(bad)
    with pytest.raises(ValueError, match="Re-export"):
        inspect_file(f)


def test_log_intermediate_span_and_close_values(tmp_path):
    src = tmp_path / "log.csv"
    src.write_bytes(b"x,y\n0,2\n1,10\n2,40\n")
    plot(src, x="x", y="y", log_y=True, out=tmp_path, dpi=90)
    root = ET.parse(tmp_path / "figure.svg")
    labels = [t.text for t in root.findall(".//{*}text")]
    assert {"2", "5", "10", "20"} <= set(labels)
    src.write_bytes(b"x,y\n0,1.00000000001\n1,1.00000000002\n2,1.00000000003\n")
    with pytest.raises(ValueError, match="linear"):
        plot(src, x="x", y="y", log_y=True, out=tmp_path)


def test_paired_direction_key():
    from scifig_workflow.cases import draw, make_data
    rows = make_data("paired")
    rows[0]["after_ms"] = rows[0]["before_ms"]
    with canvas(182.88) as fig:
        draw("paired", rows, fig)
        assert [t.get_text() for t in fig.legends[0].texts] == ["Faster", "Slower", "Unchanged"]
        assert not audit_figure(fig)


@pytest.mark.parametrize("marker", [False, True])
def test_line_crossing_label(marker):
    with canvas(100) as fig:
        ax = fig.subplots()
        ax.plot([0, 1, 2], [1, 1, 1], marker="o" if marker else None, markevery=1)
        ax.text(1, 1, "Peak", bbox={"facecolor": "white"}, ha="center", va="center")
        code = "mark_overlap" if marker else "line_overlap"
        assert code in {issue["code"] for issue in audit_figure(fig)}


def test_no_transit_assumption():
    from scifig_workflow.cases import draw, make_data
    rows = make_data("survey")
    rows[0]["item"] = "Library"
    with canvas(182.88) as fig:
        draw("survey", rows, fig)
        assert "transit" not in fig.axes[0].get_title().lower()
