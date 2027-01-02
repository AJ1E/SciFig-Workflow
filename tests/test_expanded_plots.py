"""Tests for all 13 expanded CSV plot kinds, ISO dates, facets, stats, and SHA-256 verify."""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import numpy as np
import pytest

from scifig_workflow import plot, verify
from scifig_workflow.cli import main
from scifig_workflow.plots import PLOT_KINDS


def _write_csv(path: Path, text: str) -> Path:
    path.write_text(textwrap.dedent(text).strip() + "\n", encoding="utf-8", newline="\n")
    return path


def _check_outputs(out: Path, src: Path, meta: dict):
    assert verify(out, input=src)["matches"]
    for svg_name in ("figure.svg", "outlined.svg"):
        assert b"\r\n" not in (out / svg_name).read_bytes()
    assert not [i for i in meta["issues"] if i["severity"] in ("error", "warning")], meta["issues"]


def test_iso_datetime_line_preserves_gaps(tmp_path):
    src = _write_csv(
        tmp_path / "dates.csv",
        """
        date,temp_C,station
        2026-01-01,10.2,North
        2026-01-02,11.0,North
        2026-01-03,,North
        2026-01-04,12.4,North
        2026-01-01,9.5,South
        2026-01-02,10.1,South
        2026-01-03,10.6,South
        2026-01-04,11.2,South
        """,
    )
    out = tmp_path / "out_dates"
    meta = plot(src, x="date", y="temp_C", group="station", kind="line", dpi=90, out=out)
    assert meta["missing_y"] == 1
    assert "ISO-8601" in meta["processing"]
    _check_outputs(out, src, meta)


def test_categorical_line_plot(tmp_path):
    src = _write_csv(
        tmp_path / "cat_line.csv",
        """
        stage,score,arm
        Pre,42.0,Control
        Mid,45.5,Control
        Post,46.0,Control
        Pre,41.5,Treated
        Mid,52.0,Treated
        Post,59.5,Treated
        """,
    )
    out = tmp_path / "out_cat"
    meta = plot(src, x="stage", y="score", group="arm", kind="line", dpi=90, out=out)
    assert "Categorical" in meta["processing"]
    _check_outputs(out, src, meta)


@pytest.mark.parametrize("stat", ["sd", "sem", "iqr", "minmax"])
def test_error_band_computed_stats(tmp_path, stat):
    rows = ["epoch,acc,method"]
    rng = np.random.default_rng(7)
    for m, base in [("M1", 60.0), ("M2", 68.0)]:
        for ep in (0, 10, 20, 30):
            for _ in range(5):
                rows.append(f"{ep},{base + ep * 0.4 + rng.normal(0, 1.5):.3f},{m}")
    src = _write_csv(tmp_path / f"eb_{stat}.csv", "\n".join(rows))
    out = tmp_path / f"out_eb_{stat}"
    meta = plot(src, x="epoch", y="acc", group="method", kind="error_band", stat=stat, dpi=90, out=out)
    assert stat in meta["processing"]
    assert "n = 5" in meta["statistic"]
    _check_outputs(out, src, meta)


def test_error_band_explicit_bounds(tmp_path):
    src = _write_csv(
        tmp_path / "eb_bounds.csv",
        """
        step,mean,lo,hi
        1,10,8,12
        2,14,11,17
        3,19,16,22
        """,
    )
    out = tmp_path / "out_eb_bounds"
    meta = plot(src, x="step", y="mean", low="lo", high="hi", kind="error_band", dpi=90, out=out)
    assert "supplied" in meta["statistic"].lower()
    _check_outputs(out, src, meta)


def test_grouped_bar_zero_baseline_and_stats(tmp_path):
    src = _write_csv(
        tmp_path / "bar.csv",
        """
        dataset,acc,model
        D1,81.0,Base
        D1,83.0,Base
        D1,88.0,Ours
        D1,90.0,Ours
        D2,74.0,Base
        D2,76.0,Base
        D2,82.0,Ours
        D2,84.0,Ours
        """,
    )
    with pytest.raises(ValueError, match="--stat"):
        plot(src, x="dataset", y="acc", group="model", kind="grouped_bar", dpi=90, out=tmp_path / "fail_bar")
    out = tmp_path / "out_bar"
    meta = plot(src, x="dataset", y="acc", group="model", kind="grouped_bar", stat="sem", dpi=90, out=out)
    assert "SEM" in meta["statistic"]
    _check_outputs(out, src, meta)


def test_point_interval_explicit_and_computed(tmp_path):
    src = _write_csv(
        tmp_path / "pi.csv",
        """
        metric,est,lo,hi,arm
        Latency,12.4,10.2,14.6,Edge
        Memory,18.0,15.5,20.5,Edge
        Latency,22.0,19.0,25.0,Cloud
        Memory,14.2,12.0,16.4,Cloud
        """,
    )
    out = tmp_path / "out_pi"
    meta = plot(src, x="metric", y="est", group="arm", low="lo", high="hi",
                kind="point_interval", dpi=90, out=out)
    _check_outputs(out, src, meta)


@pytest.mark.parametrize("kind", ["box", "violin"])
def test_box_and_violin(tmp_path, kind):
    rng = np.random.default_rng(11)
    lines = ["method,score,regime"]
    for reg in ("Low", "High"):
        for m, mu in [("A", 50), ("B", 58), ("C", 64)]:
            for v in rng.normal(mu + (4 if reg == "High" else 0), 3.0, size=18):
                lines.append(f"{m},{v:.2f},{reg}")
    src = _write_csv(tmp_path / f"{kind}.csv", "\n".join(lines))
    out = tmp_path / f"out_{kind}"
    meta = plot(src, x="method", y="score", group="regime", kind=kind, dpi=90, out=out)
    _check_outputs(out, src, meta)


def test_heatmap_and_confusion(tmp_path):
    hm_src = _write_csv(
        tmp_path / "hm.csv",
        """
        col,row,val
        C1,R1,-1.5
        C2,R1,0.2
        C3,R1,1.8
        C1,R2,0.4
        C2,R2,-0.8
        C3,R2,2.1
        """,
    )
    hm_out = tmp_path / "out_hm"
    hm_meta = plot(hm_src, x="col", y="row", z="val", kind="heatmap", dpi=90, out=hm_out)
    _check_outputs(hm_out, hm_src, hm_meta)

    cm_src = _write_csv(
        tmp_path / "cm.csv",
        """
        pred,true,count
        Cat,Cat,42
        Dog,Cat,5
        Bird,Cat,3
        Cat,Dog,4
        Dog,Dog,38
        Bird,Dog,8
        Cat,Bird,2
        Dog,Bird,6
        Bird,Bird,44
        """,
    )
    cm_out = tmp_path / "out_cm"
    cm_meta = plot(cm_src, x="pred", y="true", z="count", kind="confusion", dpi=90, out=cm_out)
    _check_outputs(cm_out, cm_src, cm_meta)

    # Also test confusion without --z (cross-tabulation from raw pairs)
    raw_cm = _write_csv(
        tmp_path / "cm_raw.csv",
        "pred,true\nA,A\nA,A\nB,A\nB,B\nB,B\nA,B\n",
    )
    cm_raw_out = tmp_path / "out_cm_raw"
    cm_raw_meta = plot(raw_cm, x="pred", y="true", kind="confusion", dpi=90, out=cm_raw_out)
    assert "cross-tabulated" in cm_raw_meta["statistic"]
    _check_outputs(cm_raw_out, raw_cm, cm_raw_meta)


def test_sensitivity_1d_and_2d(tmp_path):
    s1 = _write_csv(
        tmp_path / "sens1d.csv",
        """
        lambda,f1
        0.01,0.78
        0.05,0.84
        0.10,0.88
        0.50,0.85
        1.00,0.79
        """,
    )
    o1 = tmp_path / "out_s1"
    m1 = plot(s1, x="lambda", y="f1", kind="sensitivity", baseline="0.10", dpi=90, out=o1)
    assert "optimum" in m1["statistic"]
    _check_outputs(o1, s1, m1)

    s2 = _write_csv(
        tmp_path / "sens2d.csv",
        """
        lr,wd,acc
        0.001,0.0,81.2
        0.01,0.0,84.5
        0.1,0.0,79.1
        0.001,0.01,82.8
        0.01,0.01,87.4
        0.1,0.01,80.3
        """,
    )
    o2 = tmp_path / "out_s2"
    m2 = plot(s2, x="lr", y="wd", z="acc", kind="sensitivity", dpi=90, out=o2)
    assert "2D sensitivity" in m2["statistic"]
    _check_outputs(o2, s2, m2)


def test_ablation_and_tradeoff(tmp_path):
    ab_src = _write_csv(
        tmp_path / "ablation.csv",
        """
        variant,acc
        Full,91.2
        No-Aug,88.4
        No-Reg,89.1
        No-Pretrain,84.0
        """,
    )
    ab_out = tmp_path / "out_ab"
    ab_meta = plot(ab_src, x="variant", y="acc", kind="ablation", baseline="Full",
                   sort_by="desc", dpi=90, out=ab_out)
    assert "Delta relative to baseline 'Full'" in ab_meta["statistic"]
    _check_outputs(ab_out, ab_src, ab_meta)

    tr_src = _write_csv(
        tmp_path / "tradeoff.csv",
        """
        latency_ms,accuracy,model
        2.1,76.0,Tiny
        3.5,82.5,Small
        4.8,80.1,Noisy
        6.2,86.4,Base
        9.4,85.0,Heavy
        11.0,88.2,Large
        """,
    )
    tr_out = tmp_path / "out_tr"
    tr_meta = plot(tr_src, x="latency_ms", y="accuracy", group="model", kind="tradeoff", dpi=90, out=tr_out)
    assert "4/6 non-dominated" in tr_meta["statistic"]
    _check_outputs(tr_out, tr_src, tr_meta)

    tr_both = tmp_path / "out_tr_both"
    tr_meta2 = plot(tr_src, x="latency_ms", y="accuracy", kind="tradeoff",
                    higher_is_better="both", dpi=90, out=tr_both)
    assert "higher latency_ms, higher accuracy" in tr_meta2["statistic"]
    _check_outputs(tr_both, tr_src, tr_meta2)


def test_multi_panel_and_facet_labels(tmp_path):
    src = _write_csv(
        tmp_path / "facet.csv",
        """
        epoch,loss,method,dataset
        1,0.9,SGD,CIFAR
        2,0.6,SGD,CIFAR
        3,0.4,SGD,CIFAR
        1,0.8,Adam,CIFAR
        2,0.5,Adam,CIFAR
        3,0.3,Adam,CIFAR
        1,1.1,SGD,MNIST
        2,0.7,SGD,MNIST
        3,0.5,SGD,MNIST
        1,0.9,Adam,MNIST
        2,0.4,Adam,MNIST
        3,0.2,Adam,MNIST
        """,
    )
    out = tmp_path / "out_facet"
    rc = main([
        "plot", str(src), "--kind", "multi_panel", "--x", "epoch", "--y", "loss",
        "--group", "method", "--facet", "dataset", "--dpi", "90", "--out", str(out),
    ])
    assert rc == 0
    svg_text = (out / "figure.svg").read_text("utf-8")
    assert "a   CIFAR" in svg_text and "b   MNIST" in svg_text
    meta = json.loads((out / "manifest.json").read_text("utf-8"))
    _check_outputs(out, src, meta)
    assert len(PLOT_KINDS) == 18


def test_v4_plot_kinds_cleveland_forest_ecdf_histogram_timeseries(tmp_path):
    # 1. cleveland_dot
    cdot_src = _write_csv(
        tmp_path / "cdot.csv",
        """
        solver,runtime_ms,low,high
        SQP-QR,1.2,1.0,1.4
        IPM,2.8,2.4,3.1
        OSQP,1.9,1.7,2.2
        """,
    )
    meta = plot(cdot_src, x="solver", y="runtime_ms", low="low", high="high",
                kind="cleveland_dot", sort_by="asc", theme="ml_conference",
                width_mm=146.5, dpi=90, out=tmp_path / "out_cdot")
    _check_outputs(tmp_path / "out_cdot", cdot_src, meta)

    # 2. forest
    forest_meta = plot(cdot_src, x="solver", y="runtime_ms", low="low", high="high",
                       kind="forest", baseline="1.5", theme="ieee_tech",
                       width_mm=88.9, dpi=90, out=tmp_path / "out_forest")
    _check_outputs(tmp_path / "out_forest", cdot_src, forest_meta)

    # 3. ecdf & histogram
    dist_src = _write_csv(
        tmp_path / "dist.csv",
        """
        id,latency_ms,method
        1,10.2,Fast
        2,12.1,Fast
        3,11.5,Fast
        4,14.0,Fast
        5,18.2,Base
        6,22.4,Base
        7,25.0,Base
        8,19.8,Base
        """,
    )
    ecdf_meta = plot(dist_src, x="id", y="latency_ms", group="method", kind="ecdf",
                     theme="systems_eval", width_mm=146.5, dpi=90, out=tmp_path / "out_ecdf")
    _check_outputs(tmp_path / "out_ecdf", dist_src, ecdf_meta)
    hist_meta = plot(dist_src, x="id", y="latency_ms", group="method", kind="histogram",
                     theme="math_theory", width_mm=146.5, dpi=90, out=tmp_path / "out_hist")
    _check_outputs(tmp_path / "out_hist", dist_src, hist_meta)

    # 4. time_series with gap
    ts_src = _write_csv(
        tmp_path / "ts.csv",
        """
        step,error,filter
        1,0.8,KF
        2,,KF
        3,0.4,KF
        4,0.2,KF
        """,
    )
    ts_meta = plot(ts_src, x="step", y="error", group="filter", kind="time_series",
                   theme="zh_course_paper", width_mm=146.5, dpi=90, out=tmp_path / "out_ts")
    assert ts_meta["missing_y"] == 1
    _check_outputs(tmp_path / "out_ts", ts_src, ts_meta)


def test_review_fixes_log_x_ablation_delta_tradeoff_default_and_gutter_labels(tmp_path):
    # 1. --log-x on sensitivity sweep
    lr_src = _write_csv(
        tmp_path / "lr.csv",
        """
        lr,loss,model
        0.0001,0.52,A
        0.001,0.34,A
        0.01,0.28,A
        0.1,0.45,A
        """,
    )
    lr_out = tmp_path / "out_lr"
    assert main([
        "plot", str(lr_src), "--kind", "sensitivity", "--x", "lr", "--y", "loss",
        "--group", "model", "--log-x", "--dpi", "90", "--out", str(lr_out),
    ]) == 0
    lr_meta = json.loads((lr_out / "manifest.json").read_text("utf-8"))
    assert lr_meta["options"]["log_x"] is True
    _check_outputs(lr_out, lr_src, lr_meta)

    # 2. ablation --baseline defaults x-axis label to Delta when --xlabel omitted
    ab_src = _write_csv(
        tmp_path / "ab_delta.csv",
        """
        variant,accuracy
        Full,92.4
        NoAttn,87.1
        NoNorm,89.8
        """,
    )
    ab_out = tmp_path / "out_ab_delta"
    plot(ab_src, x="variant", y="accuracy", kind="ablation", baseline="Full", dpi=90, out=ab_out)
    ab_svg = (ab_out / "figure.svg").read_text("utf-8")
    assert "vs. Full" in ab_svg

    # 3. bare --higher-is-better defaults to 'y' (lower x, higher y), NOT 'both'
    tr_src = _write_csv(
        tmp_path / "tr_flag.csv",
        """
        latency_ms,accuracy,model
        2.0,80.0,Fast
        5.0,88.0,Mid
        10.0,91.0,Slow
        """,
    )
    tr_out = tmp_path / "out_tr_flag"
    assert main([
        "plot", str(tr_src), "--kind", "tradeoff", "--x", "latency_ms", "--y", "accuracy",
        "--group", "model", "--higher-is-better", "--dpi", "90", "--out", str(tr_out),
    ]) == 0
    tr_meta = json.loads((tr_out / "manifest.json").read_text("utf-8"))
    assert "lower latency_ms, higher accuracy" in tr_meta["statistic"]
    assert "3/3 non-dominated" in tr_meta["statistic"]

    # 4. 2x2 multi_panel suppresses repeated inner gutter axis labels
    mp_src = _write_csv(
        tmp_path / "mp4.csv",
        """
        epoch,acc,dataset
        1,0.5,D1
        2,0.8,D1
        1,0.4,D2
        2,0.7,D2
        1,0.6,D3
        2,0.9,D3
        1,0.3,D4
        2,0.6,D4
        """,
    )
    mp_out = tmp_path / "out_mp4"
    plot(mp_src, x="epoch", y="acc", facet="dataset", kind="multi_panel", dpi=90, out=mp_out)
    mp_svg = (mp_out / "figure.svg").read_text("utf-8")
    # 2x2 grid: only bottom row (2 panels) should have 'epoch' and only left column (2 panels) 'acc'
    assert mp_svg.count(">epoch<") == 2
    assert mp_svg.count(">acc<") == 2
