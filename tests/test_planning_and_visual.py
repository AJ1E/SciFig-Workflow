"""Tests for Core Upgrade 1 (planning) and Core Upgrade 4 (visual_system)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image
import pytest

from scifig_workflow.planning import (
    FigurePlan,
    PaperStyleContract,
    REQUIRED_PLAN_FIELDS,
    check_paper_contract_drift,
    init_plan,
    route_content,
    validate_plan,
)
from scifig_workflow.visual_system import (
    ACADEMIC_STYLES,
    apca_contrast_lc,
    audit_accessibility,
    get_academic_style,
    oklab_distance,
    series_encoding,
    simulate_cvd_and_grayscale,
    wcag_contrast_ratio,
)


def test_init_plan_contains_all_twelve_required_fields():
    draft = init_plan(question="How does convergence scale with horizon N?", width_mm=146.5)
    assert all(k in draft for k in REQUIRED_PLAN_FIELDS)
    res = validate_plan(draft, readiness="draft")
    assert res["valid"] is True
    assert res["independent_claim_count"] == 1


def test_validate_plan_enforces_render_and_submission_readiness():
    draft = init_plan()
    render_res = validate_plan(draft, readiness="ready_for_render")
    assert render_res["valid"] is False
    codes = {f["code"] for f in render_res["findings"]}
    assert "missing_question" in codes
    assert "missing_variables" in codes

    draft["figure_purpose"]["question"] = "Does Method A converge faster than B?"
    draft["main_claim"]["text"] = "Method A reaches 1e-6 residual in fewer iterations."
    draft["variables"]["independent"] = ["iteration"]
    draft["variables"]["dependent"] = ["residual"]
    draft["variables"]["units"] = {"iteration": "count", "residual": "dimensionless"}
    draft["uncertainty"]["kind"] = "ci"
    # Missing method and level for CI must fail ready_for_render
    ci_res = validate_plan(draft, readiness="ready_for_render")
    assert ci_res["valid"] is False
    assert any(f["code"] == "incomplete_ci_definition" for f in ci_res["findings"])

    draft["uncertainty"]["method"] = "bootstrap_percentile"
    draft["uncertainty"]["level"] = 0.95
    draft["uncertainty"]["independent_unit"] = "problem_instance"
    draft["caption_plan"]["purpose_sentence"] = "Convergence residual versus iteration across 50 instances."
    draft["data_provenance"]["read_only_inputs"] = [{"path": "data.csv", "sha256": "0" * 64}]
    sub_res = validate_plan(draft, readiness="ready_for_submission")
    assert sub_res["valid"] is True


def test_route_content_splits_independent_claims_and_preserves_failures():
    plan = init_plan(question="Compare solver accuracy and failure rate")
    plan["main_claim"]["secondary_claims"] = [
        {"id": "claim_unrelated", "text": "Hardware thermal throttling over 24h", "relation": "independent"}
    ]
    plan["content_units"] = [
        {"id": "u1", "kind": "primary_curve", "text": "Solver error vs horizon", "essential_for_claim": True},
        {"id": "u2", "kind": "failure_cases", "text": "Timeout/OOM rate at N=100", "is_failure_or_counterevidence": True},
        {"id": "u3", "kind": "exact_numbers", "text": "Full 12-metric table", "requires_exact_lookup": True},
        {"id": "u4", "kind": "experimental_setup", "text": "CPU model and tolerance=1e-8"},
        {"id": "u5", "kind": "derivation", "text": "Proof of Theorem 2"},
        {"id": "u6", "kind": "exhaustive_ablation", "text": "24 extra seed sweeps"},
    ]
    routed = route_content(plan)
    assert routed["layout_decision"] == "split_figures"
    assert any(u["id"] == "u2" and u["must_retain"] for u in routed["routes"]["figure"])
    assert any(u["id"] == "u3" for u in routed["routes"]["three_line_table"])
    assert any(u["id"] == "u4" for u in routed["routes"]["caption"])
    assert any(u["id"] == "u5" for u in routed["routes"]["body_text"])
    assert any(u["id"] == "u6" for u in routed["routes"]["supplement"])


def test_figure_plan_json_roundtrip(tmp_path: Path):
    plan = FigurePlan.from_dict(init_plan(figure_id="fig_rt", question="Test roundtrip"))
    path = plan.to_json(tmp_path / "plan.json")
    loaded = FigurePlan.from_json(path)
    assert loaded.digest() == plan.digest()


def test_paper_style_contract_detects_cross_figure_drift():
    contract = PaperStyleContract(
        paper_id="demo_paper",
        methods={
            "Ours": {"color": "#005A9C", "linestyle": "-", "marker": "o"},
            "Baseline": {"color": "#4B5563", "linestyle": "--", "marker": "s"},
        },
        variables={"horizon": "N"},
        metric_units={"solve_time": "ms"},
    )
    ok = check_paper_contract_drift(contract, [
        {"figure_id": "fig1", "methods": {"Ours": {"color": "#005a9c", "linestyle": "-", "marker": "o"}}, "metric_units": {"solve_time": "ms"}},
        {"figure_id": "fig2", "methods": {"Baseline": {"color": "#4B5563", "linestyle": "--", "marker": "s"}}, "variables": {"horizon": "N"}},
    ])
    assert ok["consistent"] is True

    bad = check_paper_contract_drift(contract, [
        {"figure_id": "fig3", "methods": {"Ours": {"color": "#C85200", "linestyle": ":"}}, "metric_units": {"solve_time": "s"}},
    ])
    assert bad["consistent"] is False
    assert bad["drift_count"] == 3
    assert any(d["category"] == "metric_unit_drift" and d["severity"] == "error" for d in bad["drifts"])


def test_academic_styles_and_multichannel_accessibility(tmp_path: Path):
    assert len(ACADEMIC_STYLES) == 7
    for name in ACADEMIC_STYLES:
        st = get_academic_style(name)
        assert st["rc_params"] and st["palette"]
        # Verify every style's default 4-series multi-channel encoding passes accessibility audit!
        series = [series_encoding(i, style=name) for i in range(4)]
        rep = audit_accessibility(series)
        assert rep["passed"] is True, f"Style {name} failed accessibility: {rep['findings']}"

    # Bad red-green single-channel + faint yellow + jet colormap must all be flagged
    bad_series = [
        {"label": "A", "color": "#00A000", "linestyle": "-", "marker": ""},
        {"label": "B", "color": "#C04000", "linestyle": "-", "marker": ""},
        {"label": "C", "color": "#FFFF33", "linestyle": "-", "marker": ""},
    ]
    bad_rep = audit_accessibility(bad_series, colormap_name="jet")
    codes = {f["code"] for f in bad_rep["findings"]}
    assert "banned_rainbow_colormap" in codes
    assert "low_white_bg_contrast" in codes
    assert "cvd_ambiguity" in codes

    assert wcag_contrast_ratio("#000000", "#FFFFFF") > 20.0
    assert abs(apca_contrast_lc("#000000", "#FFFFFF")) > 100.0
    assert oklab_distance("#005A9C", "#C85200") > 0.2

    # CVD & grayscale simulation writes 4 valid PNGs
    img = tmp_path / "sample.png"
    Image.new("RGB", (32, 32), (0, 90, 156)).save(img)
    outs = simulate_cvd_and_grayscale(img, tmp_path / "cvd")
    assert set(outs) == {"grayscale", "deuteranomaly", "protanomaly", "tritanomaly"}
    for p in outs.values():
        assert Path(p).is_file()

    with pytest.raises(ValueError):
        get_academic_style("nonexistent_style")
