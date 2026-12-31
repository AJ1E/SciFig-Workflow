from contextlib import nullcontext
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import matplotlib as mpl
import pytest
from PIL import Image

from scifig_workflow import gallery, plot
from scifig_workflow.workflow import RESOURCES, THEMES


def run(cwd, *args):
    return subprocess.run([sys.executable, "-I", "-m", "scifig_workflow", *args],
                          cwd=cwd, capture_output=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8":"1", "MPLBACKEND":"Agg"})


def test_from_unrelated_directory(tmp_path):
    target = tmp_path / "实验 one"
    target.mkdir()
    csv = "original.csv"
    assert run(target, "sample", csv).returncode == 0
    assert run(target, "sample", csv).returncode == 2
    result = run(target, "plot", csv, "--group", "site", "--x", "minute",
                 "--y", "temperature_C", "--out", "my plots", "--dpi", "90")
    assert result.returncode == 0, result.stderr
    meta = json.loads((target/"my plots/manifest.json").read_bytes())
    assert meta["missing_y"] == 1 and meta["rows"] == 10
    assert str(target) not in str(meta)
    assert meta["input_sha256"] == hashlib.sha256(RESOURCES.joinpath("sample.csv").read_bytes()).hexdigest()
    checked = run(target, "check", "my plots/figure.pdf", "--width-mm", "89")
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout)["editable_text"]


@pytest.mark.parametrize("body,kwargs,error", [
    ("", {}, "header"), ("x,y\n", {}, "Empty"), ("x,x\n0,1", {}, "unique"),
    ("x,t\n1,2", {}, "Missing"), ("x,y\n1,2\n1,3", {}, "duplicate"),
    ("x,y\n1,nan", {}, "finite"), ("x,y\n1,1,1", {}, "fields"),
    ("x,y\n1,text", {}, "finite"), ("x,y\n1,", {}, "observed"),
    ("x,y\n1,-2", {"log_y":True}, "positive"),
    ("x,y,l,h\n1,1,2,3", {"low":"l", "high":"h"}, "low"),
    ("x,y\n1,5", {"font":"SciFig Missing Test Font"}, "Font missing"),
    ("x,y\n1,5", {"width_mm":-1}, "width"),
])
def test_invalid(tmp_path, body, kwargs, error):
    p = tmp_path/"input.csv"
    p.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        plot(p, x="x", y="y", out=tmp_path, **kwargs)
    assert not (tmp_path/"figure.png").exists()


def test_rebuild_and_rc(tmp_path):
    p=tmp_path/"measure.csv"
    before=mpl.rcParams.copy()
    assert set(THEMES) >= {"paper", "talk", "mono"}
    results=[]
    for value in (4,5):
        raw=f"time,flux,lo,hi\n2,3,1,4\n3,{value},2,6\n".encode()
        p.write_bytes(raw)
        with (pytest.warns(RuntimeWarning, match="Replacing") if results else nullcontext()):
            results.append(plot(p, x="time", y="flux", low="lo", high="hi", width_mm=127,
                            dpi=100, out=tmp_path, theme="mono"))
        assert p.read_bytes()==raw
    assert results[0]["input_sha256"]!=results[1]["input_sha256"]
    assert results[0]["files"]["figure.png"]!=results[1]["files"]["figure.png"]
    assert all(mpl.rcParams[k]==v for k,v in before.items() if k!="backend")
    with Image.open(tmp_path/"figure.png") as image:
        assert image.width == 500


def test_case_rebuild(tmp_path):
    meta = gallery("paired", out=tmp_path, dpi=90)["paired"]
    actual = gallery("paired", input=tmp_path/"paired/data.csv", out=tmp_path/"fresh", dpi=90)["paired"]
    assert actual["input_sha256"] == meta["input_sha256"]
    assert not actual["synthetic"] and actual["seed"] is None
    assert not (tmp_path/"fresh/paired/data.csv").exists()
    for f in ("figure.png", "baseline.png"):
        assert meta["files"][f] == actual["files"][f]


def test_leading_underscore_legend(tmp_path):
    source = tmp_path / "measure.csv"
    source.write_text("time,flux,site\n1,3,_control\n2,4,_control\n", encoding="utf-8")
    plot(source, x="time", y="flux", group="site", out=tmp_path)
    assert ">_control</text>" in (tmp_path / "figure.svg").read_text("utf-8")


@pytest.mark.parametrize("extension,raw", [("svg", b"<svg"), ("pdf", b"%PDF-1.4"), ("png", b"PNG")])
def test_incomplete_export(extension, raw, tmp_path):
    from scifig_workflow import inspect_file
    p = tmp_path / f"bad.{extension}"
    p.write_bytes(raw)
    with pytest.raises(ValueError, match="Re-export"):
        inspect_file(p)


def test_ambiguous_groups(tmp_path):
    p = tmp_path / "my.csv"
    p.write_text("x,y,g\n0,2,North\n1,3,North ", encoding="utf8")
    with pytest.raises(ValueError, match="whitespace"):
        plot(p, x="x", y="y", group="g", out=tmp_path)
    p.write_text("participant,before_ms,after_ms\nA,100,101\nA ,110,111", encoding="utf8")
    with pytest.raises(ValueError, match="whitespace"):
        gallery("paired", input=p, out=tmp_path)
