"""Export, automated QA audit, CVD simulation, and updater tests for scifig v2.0.0."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from scifig import PROJECT_ROOT, setup_figure, export_figure
from scifig.audit import audit_data_csv, audit_figure, format_audit_report
from scifig.updater import check_updates, backup_configs


def test_export_and_audit_end_to_end(tmp_path: Path):
    data_csv = tmp_path / "exp.csv"
    with data_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["step", "val_a", "val_b"])
        for i in range(1, 21):
            w.writerow([i, round(0.5 + 0.02 * i, 4), round(0.4 + 0.015 * i, 4)])

    fig, ax = setup_figure(1, 1, width_mm=140.0, height_mm=80.0, style="chinese_academic", cjk=True, constrained_layout=True)
    x = np.arange(1, 21)
    ax.plot(x, 0.5 + 0.02 * x, label="方法 A")
    ax.plot(x, 0.4 + 0.015 * x, label="方法 B")
    ax.set_xlabel("迭代步数 (Step)")
    ax.set_ylabel("准确率 (Accuracy)")
    ax.legend()

    stem = tmp_path / "fig_test"
    res = export_figure(
        fig,
        stem,
        formats=("png", "svg", "pdf", "eps", "tiff"),
        dpi=300,
        data_files=[data_csv],
        script_path=Path(__file__),
        style_name="chinese_academic",
    )
    for ext in ("png", "svg", "pdf", "eps", "tiff"):
        assert (tmp_path / f"fig_test.{ext}").exists()
    meta_path = tmp_path / "fig_test.meta.json"
    assert meta_path.exists()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert "sha256" in meta or "provenance" in meta or "data_files" in meta

    csv_audit = audit_data_csv(data_csv, required_cols=["step", "val_a", "val_b"])
    assert not csv_audit.get("veto", False)

    fig_audit = audit_figure(stem, data_files=[data_csv], expected_width_mm=140.0, min_dpi=300, generate_cvd=True)
    assert not fig_audit.get("veto", False), f"Unexpected veto: {fig_audit.get('veto_reasons')}"
    assert len(fig_audit.get("needs_visual_review", [])) > 0
    md = format_audit_report(fig_audit)
    assert "100" in md or "评分" in md or "Score" in md


def test_audit_vetoes_tampered_data(tmp_path: Path):
    data_csv = tmp_path / "raw.csv"
    data_csv.write_text("x,y\n1,10\n2,20\n", encoding="utf-8")

    fig, ax = setup_figure(1, 1, width_mm=100.0, height_mm=65.0, style="academic_default", cjk=True, constrained_layout=True)
    ax.plot([1, 2], [10, 20])
    stem = tmp_path / "tamper_fig"
    export_figure(fig, stem, formats=("png", "svg", "pdf"), dpi=300, data_files=[data_csv], script_path=Path(__file__))

    # Tamper CSV after export
    data_csv.write_text("x,y\n1,10\n2,999\n", encoding="utf-8")
    res = audit_figure(stem, data_files=[data_csv], min_dpi=300)
    assert res.get("veto", False) is True


def test_updater_offline_and_backup(tmp_path: Path):
    rep = check_updates(online=False)
    assert isinstance(rep, dict)
    res = backup_configs(backup_dir=tmp_path / "bak")
    bpath = Path(res["backup_dir"]) if isinstance(res, dict) else Path(res)
    assert bpath.exists()
