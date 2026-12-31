"""Tests for scifig_workflow.recommend API and CLI."""
from __future__ import annotations

import json
import shlex
import textwrap
from pathlib import Path

from scifig_workflow import recommend
from scifig_workflow.cli import main
from scifig_workflow.plots import PLOT_KINDS


def _csv(path: Path, body: str) -> Path:
    path.write_text(textwrap.dedent(body).strip() + "\n", encoding="utf-8", newline="\n")
    return path


def test_recommend_datetime_and_missing(tmp_path):
    src = _csv(
        tmp_path / "ts.csv",
        """
        date,temp_C,site
        2026-01-01,10.1,North
        2026-01-02,10.8,North
        2026-01-03,,North
        2026-01-04,12.0,North
        2026-01-01,9.4,South
        2026-01-02,9.9,South
        """,
    )
    res = recommend(src)
    json.dumps(res, allow_nan=False)
    assert res["rows"] == 6
    assert res["columns"]["date"]["kind"] == "datetime"
    assert res["columns"]["temp_C"]["missing"] == 1
    assert res["structure"]["has_datetime"] is True
    assert res["structure"]["has_categorical"] is True
    assert res["recommendations"][0]["kind"] == "line"
    assert any("sampling unit" in a.lower() for a in res["ambiguities"])
    assert any("missing" in a.lower() for a in res["ambiguities"])


def test_recommend_summary_columns_and_bounds(tmp_path):
    src = _csv(
        tmp_path / "summary.csv",
        """
        epoch,mean_acc,ci_low,ci_high,method
        1,70.0,67.5,72.5,A
        2,78.0,75.0,81.0,A
        3,84.0,81.5,86.5,A
        """,
    )
    res = recommend(src, x="epoch", y="mean_acc", group="method")
    assert res["structure"]["has_summary_columns"] is True
    assert res["structure"]["bound_pair"] == ["ci_low", "ci_high"]
    assert res["recommendations"][0]["kind"] == "error_band"
    assert "--low ci_low --high ci_high" in res["recommendations"][0]["suggested_command"]
    assert any("summary" in a.lower() for a in res["ambiguities"])


def test_recommend_repeated_units_and_duplicates(tmp_path):
    src = _csv(
        tmp_path / "repeats.csv",
        """
        trial,epoch,accuracy
        T1,0,50
        T1,0,50
        T2,0,52
        T1,1,60
        T2,1,63
        T1,2,70
        T2,2,74
        """,
    )
    res = recommend(src, x="epoch", y="accuracy", unit="trial")
    assert res["structure"]["duplicate_rows"] == 1
    assert res["structure"]["repeated_unit_rows"] == 5
    kinds = [r["kind"] for r in res["recommendations"]]
    assert "error_band" in kinds
    assert any("duplicate" in a.lower() for a in res["ambiguities"])
    assert any("repeated" in a.lower() for a in res["ambiguities"])


def test_recommend_confusion_tradeoff_ablation_heatmap(tmp_path):
    cm = _csv(tmp_path / "cm.csv", "true_label,pred_label,count\nA,A,10\nA,B,2\nB,A,1\nB,B,12\n")
    assert recommend(cm)["recommendations"][0]["kind"] == "confusion"

    tr = _csv(tmp_path / "tr.csv", "energy_mJ,accuracy_pct,model\n1.2,78,A\n2.5,84,B\n4.0,87,C\n")
    assert recommend(tr)["recommendations"][0]["kind"] == "tradeoff"

    ab = _csv(tmp_path / "ab.csv", "variant,delta_acc\nFull,0.0\nNo-Aug,-2.1\nNo-Reg,-1.4\n")
    assert recommend(ab)["recommendations"][0]["kind"] == "ablation"

    hm = _csv(tmp_path / "hm.csv", "month,depth,anomaly\nJan,0,1.2\nJan,5,0.4\nFeb,0,1.5\nFeb,5,0.6\n")
    assert recommend(hm)["recommendations"][0]["kind"] == "heatmap"


def test_recommend_cli_and_valid_commands(tmp_path, capsys):
    src = _csv(
        tmp_path / "sample.csv",
        """
        process,thickness
        Spin,95
        Spin,97
        Spin,96
        Spin,94
        Spin,98
        Dip,102
        Dip,105
        Dip,104
        Dip,101
        Dip,106
        """,
    )
    assert main(["recommend", str(src), "--x", "process", "--y", "thickness"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["recommendations"]
    for rec in payload["recommendations"]:
        assert rec["kind"] in PLOT_KINDS
        assert 0.0 <= rec["score"] <= 1.0
        assert rec["reasons"] and rec["requires_confirmation"]
        tokens = shlex.split(rec["suggested_command"])
        assert tokens[:2] == ["scifig-workflow", "plot"]
