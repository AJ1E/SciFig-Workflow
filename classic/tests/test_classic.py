"""Exercise the installed distribution. No source checkout needed at runtime."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from xml.etree import ElementTree

import matplotlib.pyplot as plt
import pytest
from PIL import Image

import scifig
from scifig.cli import _templates
from scifig.tokens import compile_tokens, load_design_tokens, validate_tokens


def run(directory, *args):
    env = dict(os.environ, MPLBACKEND="Agg", PYTHONUTF8="1")
    entry = Path(sys.executable).parent / ("scifig-classic.exe" if os.name == "nt" else "scifig-classic")
    proc = subprocess.run([str(entry), *args], cwd=directory, env=env, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=180)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout


def test_doctor(tmp_path):
    status = json.loads(run(tmp_path, "doctor", "--json"))
    assert status["ok"] and status["templates"] == 48 and status["styles"] == 11
    assert not status["missing"]
    assert len(list(scifig.TEMPLATES_DIR.rglob("sample_data.csv"))) == 43
    assert len(list(scifig.TEMPLATES_DIR.rglob("diagram.drawio"))) == 5
    assert len(list(scifig.TEMPLATES_DIR.rglob("diagram.dot"))) == 2


@pytest.mark.parametrize("name", sorted(scifig.list_styles()))
def test_style(tmp_path, name):
    before = plt.rcParams["font.size"]
    with scifig.style_context(name):
        fig, ax = plt.subplots()
        ax.plot([0, 1], [1, 0])
        ax.set_xlabel("Time")
        fig.savefig(tmp_path / "style.png", dpi=100)
        plt.close(fig)
    assert plt.rcParams["font.size"] == before
    with Image.open(tmp_path / "style.png") as preview:
        preview.verify()


def test_tokens(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert not [i for i in validate_tokens(load_design_tokens()) if i["severity"] == "error"]
    result = compile_tokens()
    assert len(result["mplstyles"]) == 11
    from scifig.colors import machado_2009_matrix
    assert machado_2009_matrix("deuteranomaly", 45).shape == (3, 3)
    palette = scifig.get_palette("scifig_v1")
    drawio = json.loads(Path(result["drawio"]).read_text(encoding="utf8"))
    assert drawio["palettes"]["scifig_v1"] == palette
    for style in scifig.list_styles().values():
        assert scifig.get_palette(style["palette"])
    for filename in [*result["mplstyles"].values(), result["d2"], result["typst"], result["drawio"]]:
        assert Path(filename).is_file() and Path(filename).is_relative_to(tmp_path)


def test_gallery_and_starter(tmp_path):
    run(tmp_path, "gallery")
    gallery = (tmp_path / "gallery/index.html").read_text(encoding="utf8")
    assert "scifig-classic plot 01_single_line" in gallery
    assert "scifig-classic plot 48_action_filmstrip_sequence" in gallery
    run(tmp_path, "init", "--project", "demo")
    script = tmp_path / "demo/figures/example_plot.py"
    subprocess.run([sys.executable, str(script)], cwd=tmp_path, check=True,
                   env=dict(os.environ, MPLBACKEND="Agg"), timeout=120)
    assert script.with_suffix(".svg").is_file()
    script.write_text("# my changes", encoding="utf8")
    run(tmp_path, "init", "--project", "demo")
    assert script.read_text(encoding="utf8") == "# my changes"


def test_user_csv(tmp_path):
    sample = scifig.PROJECT_ROOT / _templates()[0]["data"]
    shutil.copyfile(sample, tmp_path / "input.csv")
    run(tmp_path, "plot", "01", "--data", "input.csv", "--out", "demo.v2", "--formats", "svg")
    meta = json.loads((tmp_path / "demo.v2.meta.json").read_text(encoding="utf8"))
    assert meta["outputs"]["svg"] == "demo.v2.svg"
    assert meta["extra"]["data_provenance"] == "user-supplied (unverified)"
    assert "synthetic_data" not in meta["extra"]
    assert str(tmp_path) not in json.dumps(meta)
    assert meta["data_sha256"] == {"input.csv": scifig.sha256_file(sample)}


@pytest.mark.render
@pytest.mark.parametrize("item", _templates(), ids=lambda t: t["id"])
def test_render(tmp_path, item):
    run(tmp_path, "plot", item["id"], "--out", "sample", "--formats", "png,svg,pdf", "--dpi", "100")
    meta = json.loads((tmp_path / "sample.meta.json").read_text(encoding="utf8"))
    assert meta["dpi"] == 100
    for fmt in ["png", "svg", "pdf"]:
        path = tmp_path / f"sample.{fmt}"
        assert path.stat().st_size > 100
        assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["output_sha256"][fmt]
    if item["category"] != "architecture":
        assert meta["extra"]["synthetic_data"]
    with Image.open(tmp_path / "sample.png") as preview:
        preview.verify()
    assert ElementTree.parse(tmp_path / "sample.svg").getroot().tag.endswith("svg")
    assert (tmp_path / "sample.pdf").read_bytes().startswith(b"%PDF")
