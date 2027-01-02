"""End-to-end integration tests for OpenSciFig 4.0 unified pipeline and CLI."""
from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

from scifig_workflow import __version__, run_pipeline
from scifig_workflow.cli import main


def _csv(path: Path, body: str) -> Path:
    path.write_text(dedent(body).strip() + "\n", encoding="utf-8", newline="\n")
    return path


def test_version_is_4_0_0():
    assert __version__ == "4.0.0"


def test_pipeline_fast_standard_and_strict_modes(tmp_path: Path):
    src = _csv(
        tmp_path / "bench.csv",
        """
        horizon,solve_ms,method
        10,1.2,MethodA
        20,2.1,MethodA
        30,3.3,MethodA
        10,2.4,MethodB
        20,4.5,MethodB
        30,7.1,MethodB
        """,
    )
    # 1. fast mode (no heavy audits)
    fast = run_pipeline(src, x="horizon", y="solve_ms", group="method", mode="fast", dpi=90, out=tmp_path / "fast")
    assert fast["mode"] == "fast"
    assert fast["density"] is None
    assert fast["science_audit"] is None
    assert fast["visual_review_status"] == "not_requested"
    assert (tmp_path / "fast" / "figure.pdf").is_file()
    assert (tmp_path / "fast" / "figure.assessment.json").is_file()

    # 2. standard mode (offline deterministic audits + CVD + honest pending visual review)
    std = run_pipeline(
        src,
        x="horizon",
        y="solve_ms",
        group="method",
        mode="standard",
        width_mm=146.5,
        theme="ml_conference",
        question="How does solve time scale with prediction horizon?",
        caption="Solve time (ms) versus prediction horizon for MethodA and MethodB.",
        dpi=90,
        out=tmp_path / "std",
    )
    assert std["density"] is not None
    assert std["science_audit"] is not None
    assert std["cvd_previews"] is not None
    assert std["placement"] is not None
    assert std["visual_review_status"] == "pending_visual_review"
    assert std["submission_eligible"] is False
    assert (tmp_path / "std" / "figure.plan.json").is_file()

    # 3. strict mode with config override (generates candidates + blind review packet)
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"checks": {"cvd_previews": False}, "density_profile": "chinese_a4_146_5"}), encoding="utf-8")
    strict = run_pipeline(
        src,
        x="horizon",
        y="solve_ms",
        group="method",
        mode="strict",
        config=cfg,
        width_mm=146.5,
        dpi=90,
        out=tmp_path / "strict",
    )
    assert strict["cvd_previews"] is None
    assert strict["candidates"] is not None
    assert len(strict["candidates"]["candidates"]) >= 2
    assert strict["blind_review_packet"] is not None
    assert (tmp_path / "strict" / "blind_review" / "reviewer" / "reviewer_prompt.json").is_file()


def test_v4_cli_subcommands_end_to_end(tmp_path: Path, capsys):
    # list
    assert main(["list"]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["version"] == "4.0.0"
    assert len(listing["catalog_types"]) == 26
    assert "ml_conference" in listing["themes"]

    # plan init -> validate -> route
    plan_file = tmp_path / "plan.json"
    assert main(["plan", "init", "--question", "Compare runtime", "--out", str(plan_file)]) == 0
    capsys.readouterr()
    assert main(["plan", "validate", str(plan_file), "--readiness", "draft"]) == 0
    val = json.loads(capsys.readouterr().out)
    assert val["valid"] is True
    assert main(["plan", "route", str(plan_file)]) == 0
    routed = json.loads(capsys.readouterr().out)
    assert routed["layout_decision"] in ("single_focused_figure", "small_multiples_facet", "split_figures", "figure_plus_table", "three_line_table")

    # select
    assert main(["select", "--purpose", "control_block"]) == 0
    sel = json.loads(capsys.readouterr().out)
    assert sel["catalog_size"] == 26

    # schematic three_line_table
    tbl_spec = tmp_path / "tbl.json"
    tbl_spec.write_text(json.dumps({
        "headers": ["Method", "Time (ms)", "Success (%)"],
        "rows": [["SQP-QR", "1.20", "100.0"], ["IPM", "2.80", "96.0"]],
        "title": "Solver Benchmark",
    }), encoding="utf-8")
    assert main(["schematic", "three_line_table", str(tbl_spec), "--out", str(tmp_path / "tbl_out")]) == 0
    capsys.readouterr()
    assert (tmp_path / "tbl_out" / "table.tex").is_file()
    assert (tmp_path / "tbl_out" / "figure.pdf").is_file()

    # run unified CLI
    src = _csv(
        tmp_path / "run.csv",
        """
        step,err,solver
        1,0.5,A
        2,0.2,A
        3,0.1,A
        1,0.6,B
        2,0.4,B
        3,0.3,B
        """,
    )
    assert main([
        "run", str(src), "--x", "step", "--y", "err", "--group", "solver",
        "--mode", "standard", "--dpi", "90", "--out", str(tmp_path / "run_out"),
    ]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["mode"] == "standard"
    assert summary["visual_review_status"] == "pending_visual_review"
    assert summary["veto"] is False


def test_round1_audit_p0_p1_regressions(tmp_path: Path):
    """Regression coverage for Round 1 Engineering & Scientific Correctness audit fixes."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from scifig_workflow.blind_review import summarize_blind_review
    from scifig_workflow.density import inspect_density
    from scifig_workflow.placement import compute_placement_scaling
    from scifig_workflow.science_audit import audit_science, compute_rubric

    # P0-1: S12 must NOT false-veto on unit '(s)' or 'Table S12', while catching real value mismatches
    fig = Figure(figsize=(5.5, 3.0), dpi=100, layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.plot([10, 20, 30], [1.0, 2.0, 3.0], label="SolverA")
    ax.set_xlabel("Horizon N")
    ax.set_ylabel("Latency (s)")
    ax.legend()
    s_ok = audit_science(
        fig=fig,
        caption="Latency (s) across horizons (see Table S12 for raw numbers).",
        body_text="SolverA achieves 3.0 s at N = 30.",
    )
    c12 = next(c for c in s_ok["checks"] if c["id"].startswith("S12_"))
    assert c12["status"] != "fail"
    assert "V06_figure_text_mismatch" not in s_ok["veto_reasons"]

    # P0-2: Rubric resolves inspect_density (15 pts) and reproducibility_meta (5 pts) directly
    density_rep = inspect_density(fig, width_mm=146.5, profile="chinese_a4_146_5")
    rubric = compute_rubric(
        s_ok,
        density_report=density_rep,
        reproducibility_meta={
            "input_sha256": "abc123",
            "script_sha256": "def456",
            "manifest_files": {"figure.pdf": "789"},
            "assets_authorized": True,
        },
    )
    cats = {c["id"]: c for c in rubric["categories"]}
    assert cats["information_density"]["status"] in ("pass", "warning")
    assert cats["reproducibility_and_engineering"]["status"] == "pass"

    # P1-1: All-tie blind review must return inconclusive_tie and passed=False
    key_path = tmp_path / "sealed_key.json"
    key_path.write_text(json.dumps({
        "option_to_candidate": {
            "Option A": {"candidate_id": "cand_1"},
            "Option B": {"candidate_id": "cand_2"},
        },
        "pairs": [
            {"pair_id": "pair_A_vs_B", "left_option": "Option A", "right_option": "Option B"},
        ],
    }), encoding="utf-8")
    br = summarize_blind_review(key_path, [
        {
            "reviewer_model": "test-reviewer", "pair_id": "pair_A_vs_B", "sheet_order": "orig",
            "preference": "tie", "image_inspected": True,
            "comprehension_answers": {"q1_research_question": "Compare latency across horizons"},
            "evidence": ["Both options are equally readable."],
            "deductions": [],
        },
        {
            "reviewer_model": "test-reviewer", "pair_id": "pair_A_vs_B", "sheet_order": "swap",
            "preference": "tie", "image_inspected": True,
            "comprehension_answers": {"q1_research_question": "Compare latency across horizons"},
            "evidence": ["Both options remain tied after left-right swap."],
            "deductions": [],
        },
    ])
    assert br["visual_review_status"] == "inconclusive_tie"
    assert br["passed"] is False
    assert br["winner"] is None

    # P2-2: NaN font sizes must be rejected by placement scaling
    import pytest
    with pytest.raises(ValueError):
        compute_placement_scaling(source_width_mm=146.5, target_width_mm=146.5, source_min_font_pt=float("nan"))


def test_round3_audit_regressions(tmp_path: Path):
    """Regression coverage for Round 3 Release Audit fixes (P1-05, P1-06, P1-07)."""
    src = _csv(
        tmp_path / "sensor.csv",
        """
        minute,temp,site
        0,20.0,North
        5,21.5,North
        0,18.0,South
        5,19.2,South
        """,
    )
    # P1-05: config theme override works when explicit theme is omitted
    cfg = tmp_path / "theme_cfg.json"
    cfg.write_text(json.dumps({"theme": "mono", "checks": {"cvd_previews": False}}), encoding="utf-8")
    res = run_pipeline(
        src, x="minute", y="temp", group="site", kind="grouped_bar",
        config=cfg, dpi=90, out=tmp_path / "bar_mono",
    )
    assert res["theme"] == "mono"
    # P1-07: Monochrome grouped_bar extracts real bar colors (#252525) rather than fabricating a false pass
    acc = res["accessibility"]
    assert acc is not None
    assert acc["series_count"] == 2
    assert acc["passed"] is False

    # P1-06: Recorded manifest command includes --group and replays cleanly via CLI
    cmd = res["manifest"]["command"]
    assert "--group" in cmd and "site" in cmd
    assert "--theme" in cmd and "mono" in cmd
    replay_args = [cmd[1], str(src), *cmd[3:]]
    out_idx = replay_args.index("--out")
    replay_args[out_idx + 1] = str(tmp_path / "bar_replay")
    assert main(replay_args) == 0
    assert (tmp_path / "bar_replay" / "figure.pdf").is_file()
