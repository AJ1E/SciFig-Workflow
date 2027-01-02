"""Selector, deterministic exports, scientific counterexamples and rubric gates."""
from __future__ import annotations

import csv
import hashlib
import io
from copy import deepcopy

import matplotlib
import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pypdf import PdfReader

from scifig_workflow.science_audit import RUBRIC_WEIGHTS, audit_science, compute_rubric
from scifig_workflow.schematics import (
    SCHEMATIC_KINDS,
    render_chart,
    render_schematic,
    render_three_line_table,
)
from scifig_workflow.selector import CHART_CATALOG, PROHIBITED_PATTERNS, check_prohibited_design, select_chart


@pytest.fixture
def raw_csv(tmp_path):
    path = tmp_path / "measurements.csv"
    path.write_text("\ufeffx,y\n1,2\n2,4\n3,8\n", encoding="utf-8")
    return path


def _figure():
    fig = Figure()
    FigureCanvasAgg(fig)
    return fig, fig.subplots()


def _check(identifier, **kwargs):
    return next(c for c in audit_science(**kwargs)["checks"] if c["id"].startswith(identifier + "_"))


def _resolved_checks():
    return [dict(c, status="pass", verification="observed") for c in audit_science()["checks"]]


def _resolved_categories():
    return {key: dict(status="pass", verification="declared", message="Reviewed with supporting evidence.") for key in RUBRIC_WEIGHTS}


def test_catalog_complete():
    expected = {"line", "scatter", "grouped_bar", "cleveland_dot", "forest", "box", "violin", "ecdf",
                "histogram", "error_band", "point_interval", "heatmap", "confusion", "ablation", "tradeoff",
                "log_semilog", "sensitivity", "time_series", "multi_panel", "algorithm_flowchart",
                "network_diagram", "neural_arch", "control_block", "system_arch", "math_geometry", "three_line_table"}
    assert len(CHART_CATALOG) == 26
    assert {entry["id"] for entry in CHART_CATALOG} == expected
    for entry in CHART_CATALOG:
        assert entry["core_renderer_available"] is True
        for key in ("family", "title_en", "title_zh", "tasks", "required_data", "when_to_use", "anti_patterns", "readability_checks"):
            assert entry[key]


@pytest.mark.parametrize("kind", SCHEMATIC_KINDS)
def test_pure_structured_selection(kind):
    result = select_chart(purpose=kind)
    assert result["catalog_size"] == 26
    assert result["recommendations"][0]["id"] == kind
    assert result["ambiguities"]
    assert result == select_chart(purpose=kind)


@pytest.mark.parametrize("kwargs", [dict(exact_lookup=True), dict(n_metrics=9),
                                    dict(plan={"variables": {"units": {"speed": "ms", "accuracy": "%"}}}),
                                    dict(plan={"figure_purpose": {"task": "exact_lookup"}})])
def test_table_priority(raw_csv, kwargs):
    result = select_chart(raw_csv, purpose="compare", **kwargs)
    assert result["recommendations"][0]["id"] == "three_line_table"
    assert result["table_recommendation"]["mode"] == "figure + three_line_table"


def test_profile_without_data_mutation(raw_csv):
    before = raw_csv.read_bytes()
    result = select_chart(raw_csv, x="x", y="y", purpose="trend", width_mm=85)
    assert result["profile"]["rows"] == 3
    assert result["profile"]["columns"]["y"]["max"] == 8
    assert raw_csv.read_bytes() == before
    assert "task_match" in result["recommendations"][0]["score_components"]
    assert all(r["id"] not in SCHEMATIC_KINDS for r in result["recommendations"])


def test_summary_distributions_rejected(tmp_path):
    path = tmp_path / "summary.csv"
    path.write_text("method,mean,ci_low,ci_high\nA,3,2,4\nB,4,3,5\n", encoding="utf-8")
    result = select_chart(path, purpose="distribution")
    assert {"box", "violin", "ecdf", "histogram"} <= {v["id"] for v in result["rejected"]}


@pytest.mark.parametrize("pattern", PROHIBITED_PATTERNS)
def test_prohibited_spec(pattern):
    report = check_prohibited_design({"style": {pattern: True}})
    assert report["allowed"] is False
    assert report["violations"][0]["reason"]
    assert select_chart(plan={"style": pattern})["recommendations"] == []
    assert check_prohibited_design({pattern: False})["allowed"]


def test_prohibited_artist_rainbow():
    fig, ax = _figure()
    ax.imshow([[1, 2], [3, 4]], cmap="jet")
    assert check_prohibited_design(fig)["violations"][0]["id"] == "rainbow_ordered_cmap"


@pytest.mark.parametrize("value", [0, -1, float("nan"), float("inf")])
def test_invalid_selector_width(value):
    with pytest.raises(ValueError, match="width_mm"):
        select_chart(width_mm=value)


def test_exact_table_exports_and_rules(tmp_path):
    headers = ["Method & setting", "Value (%)"]
    rows = [["A_1", "01.2300"], ["β | variant", "0.0000000001"]]
    original = deepcopy(rows)
    result = render_three_line_table(headers, rows, caption="Exact cells", footnotes=["N = 2"],
                                     alignments=["left", "right"], out_dir=tmp_path)
    assert rows == original and result["rows"] == original
    assert set(result["files"]) == {"figure.png", "figure.pdf", "figure.svg", "outlined.svg", "table.tex", "table.md", "data.csv"}
    assert list(csv.reader(io.StringIO(result["data_csv"]))) == [headers, *rows]
    assert "01.2300" in result["latex_booktabs"]
    assert r"Method \& setting" in result["latex_booktabs"]
    assert r"A\_1" in result["latex_booktabs"]
    assert r"\toprule[1.5pt]" in result["latex_booktabs"]
    assert r"\midrule[0.75pt]" in result["latex_booktabs"]
    assert r"\bottomrule[1.5pt]" in result["latex_booktabs"]
    assert "β \\| variant" in result["markdown"]
    assert [line.get_linewidth() for line in result["fig"].axes[0].lines] == [1.5, 0.75, 1.5]
    for name in ("figure.svg", "outlined.svg"):
        assert b"\r\n" not in (tmp_path / name).read_bytes()
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == result["sha256"][name]
    assert "<text" in (tmp_path / "figure.svg").read_text("utf-8")
    assert "<text" not in (tmp_path / "outlined.svg").read_text("utf-8")
    reader = PdfReader(tmp_path / "figure.pdf")
    fonts = reader.pages[0]["/Resources"]["/Font"].get_object()
    assert all(obj.get_object()["/Subtype"] != "/Type3" for obj in fonts.values())


def test_table_svg_repeatable(tmp_path):
    a = render_three_line_table(["Item", "Value"], [["A", "1.00"]], out_dir=tmp_path / "a")
    b = render_three_line_table(["Item", "Value"], [["A", "1.00"]], out_dir=tmp_path / "b")
    assert a["sha256"]["figure.svg"] == b["sha256"]["figure.svg"]
    assert a["sha256"]["outlined.svg"] == b["sha256"]["outlined.svg"]


@pytest.mark.parametrize("kwargs", [dict(headers=[], rows=[]), dict(headers=["A"], rows=[[1, 2]]),
                                    dict(headers=["A"], rows=[[1]], alignments=["diagonal"])])
def test_table_validation(kwargs):
    with pytest.raises(ValueError):
        render_three_line_table(**kwargs)


def _diagram_spec(kind):
    if kind == "math_geometry":
        return dict(vectors=[dict(end=[2, 1], label=r"$\mathbf{v}$")],
                    polygons=[dict(points=[[0, 0], [1, 0], [1, 1]], label="$P$")],
                    circles=[dict(center=[0, 0], radius=1)],
                    projections=[dict(start=[2, 1], end=[2, 0])],
                    annotations=[dict(xy=[0, 1.3], text=r"$\theta$")])
    if kind == "algorithm_flowchart":
        return dict(nodes=[dict(id="input", count=10), dict(id="decide", shape="decision", count=10),
                           dict(id="keep", count=7), dict(id="exclude", count=3)],
                    edges=[("input", "decide"), dict(source="decide", target="keep", label="yes"),
                           dict(source="decide", target="exclude", label="no")])
    if kind == "network_diagram":
        return dict(nodes=[dict(id="a"), dict(id="b"), dict(id="c")], layout="circular",
                    directed=False, edges=[dict(source="a", target="b", weight=0.4), ("b", "c")])
    if kind == "neural_arch":
        return dict(stages=[dict(id="encoder", tensor_dims=[32, 64], frozen=True),
                            dict(id="attention", tensor_dims=[32, 64]), dict(id="decoder", tensor_dims=[32, 3])],
                    edges=[("encoder", "attention"), ("attention", "decoder"),
                           dict(source="encoder", target="decoder", kind="residual")],
                    repeat=dict(nodes=["attention"], times=4, label="Repeat"))
    if kind == "control_block":
        return dict(nodes=[dict(id="sum", type="sum", signs=["+", "-"]), dict(id="C", label="$C(s)$"),
                           dict(id="G", label=r"$\frac{1}{s+1}$")],
                    edges=[dict(source="sum", target="C", signal="$e$"), ("C", "G"),
                           dict(source="G", target="sum", feedback=True, sign="-", label="$y$")])
    return dict(components=[dict(id="sensor"), dict(id="controller"), dict(id="actuator")],
                layers=[dict(id="hardware", nodes=["sensor"]), dict(id="compute", nodes=["controller", "actuator"])],
                edges=[dict(source="sensor", target="controller", kind="data"),
                       dict(source="controller", target="actuator", kind="control")])


@pytest.mark.parametrize("kind", SCHEMATIC_KINDS)
def test_all_schematics_render_and_export(kind, tmp_path):
    spec = _diagram_spec(kind)
    original = deepcopy(spec)
    result = render_schematic(kind, spec, out_dir=tmp_path / kind)
    assert spec == original
    assert result["topology"]["validated"]
    assert len(result["files"]) == 4
    assert result["fig"].get_size_inches()[0] * 25.4 == pytest.approx(146.5)
    if kind == "math_geometry":
        assert result["fig"].axes[0].get_aspect() == 1
    else:
        second = render_schematic(kind, spec)
        assert result["positions"] == second["positions"]


@pytest.mark.parametrize("spec,match", [
    (dict(nodes=[dict(id="a"), dict(id="a")]), "unique"),
    (dict(nodes=[dict(id="a")], edges=[("a", "missing")]), "Dangling"),
    (dict(nodes=[dict(id="a", count=10), dict(id="b", count=6), dict(id="c", count=3)], edges=[("a", "b"), ("a", "c")]), "reconcile"),
    (dict(nodes=[dict(id="a", count=10), dict(id="b", count=6), dict(id="c")], edges=[("a", "b"), ("a", "c")]), "branch counts"),
    (dict(nodes=[dict(id="a", count=-2)]), "nonnegative"),
])
def test_topology_validation(spec, match):
    with pytest.raises(ValueError, match=match):
        render_schematic("algorithm_flowchart", spec)


@pytest.mark.parametrize("kind", ["line", "scatter", "grouped_bar", "box", "violin", "ecdf", "histogram",
                                   "error_band", "point_interval", "forest", "cleveland_dot", "heatmap",
                                   "confusion", "ablation", "tradeoff", "log_semilog", "sensitivity", "time_series", "multi_panel"])
def test_catalog_numeric_renderer_routes(kind):
    rows = [dict(x=str(i), y=str(i * 2), low=str(i), high=str(i * 3), category=str(i), z=str(i), panel="P1") for i in range(1, 4)]
    spec = dict(rows=rows, x="x", y="y")
    if kind in {"error_band", "point_interval", "forest"}:
        spec.update(low="low", high="high")
    if kind in {"box", "violin"}:
        spec["rows"] = [dict(x="A", y=str(v)) for v in (1, 2, 3, 4)]
    if kind == "heatmap":
        spec.update(rows=[dict(x="A", y="B", z="1"), dict(x="B", y="B", z="2")], z="z")
    if kind == "confusion":
        spec.update(rows=[dict(x="A", y="A", z="2"), dict(x="B", y="A", z="1"),
                          dict(x="A", y="B", z="1"), dict(x="B", y="B", z="3")], z="z")
    if kind == "ablation":
        spec.update(x="category", baseline="1")
    if kind == "multi_panel":
        spec["facet"] = "panel"
    result = render_chart(kind, spec)
    result["fig"].canvas.draw()
    assert result["fig"].axes


def test_missing_evidence_is_pending():
    result = audit_science()
    assert len(result["checks"]) == 12
    for check in result["checks"]:
        assert set(check) == {"id", "name", "status", "verification", "message", "evidence"}
        assert check["status"] in {"unverified", "manual"}
        assert check["verification"] in {"unverified", "manual"}
    rubric = result["rubric"]
    assert rubric["earned_points"] == 0
    assert rubric["pending_points"] == 100
    assert rubric["final_score"] is None
    assert rubric["score_range"] == [0, 100]
    assert not rubric["submission_eligible"]


@pytest.mark.parametrize("artist", ["line", "scatter", "bar"])
def test_live_artist_fidelity(raw_csv, artist):
    fig, ax = _figure()
    if artist == "line":
        ax.plot([1, 2, 3], [2, 4, 8])
    elif artist == "scatter":
        ax.scatter([1, 2, 3], [2, 4, 8])
    else:
        ax.bar([1, 2, 3], [2, 4, 8])
    plan = {"y": "y"} if artist == "bar" else {"x": "x", "y": "y"}
    check = _check("S01", fig=fig, data_path=raw_csv, plan=plan)
    assert check["status"] == "pass"
    assert check["verification"] == "observed"


def test_altered_numbers_and_association_caught(raw_csv):
    assert _check("S01", data_path=raw_csv, plotted_values={"y": [2, 4, 8.2]})["status"] == "fail"
    assert _check("S01", data_path=raw_csv, plotted_values={"y": [2, 4]})["status"] == "fail"
    fig, ax = _figure()
    ax.scatter([3, 2, 1], [2, 4, 8])
    assert _check("S01", fig=fig, data_path=raw_csv)["status"] == "fail"


def test_fidelity_exact_tolerance_and_ambiguity(raw_csv):
    assert _check("S01", data_path=raw_csv, plotted_values={"y": [2, 4, 8 + 1e-10]})["status"] == "pass"
    assert _check("S01", data_path=raw_csv, plotted_values=[2, 4, 8])["status"] == "unverified"
    assert _check("S01", data_path=raw_csv, plotted_values={"unmapped": [2, 4, 8]})["status"] == "unverified"


def test_pseudoreplication_and_unique_ids(tmp_path):
    bad = _check("S02", stats_meta=dict(n_entities=10, n_repeats=5, reported_n=50))
    assert bad["status"] == "fail" and "Pseudoreplication" in bad["message"]
    path = tmp_path / "units.csv"
    path.write_text("subject,y\na,1\na,2\nb,3\nb,4\n", encoding="utf-8")
    good = _check("S02", data_path=path, stats_meta=dict(independent_unit="subject", n_independent=2, reported_n=2))
    assert good["status"] == "pass" and good["verification"] == "observed"


@pytest.mark.parametrize("meta,status", [
    (dict(rates=[dict(successes=9, denominator=10, reported_pct=90)]), "pass"),
    (dict(rates=[dict(successes=11, denominator=10)]), "fail"),
    (dict(rates=[dict(successes=9, denominator=10, reported_pct=99)]), "fail"),
    (dict(rates=[dict(successes=0, denominator=0)]), "fail"),
    (dict(rates=[dict(successes=9, denominator=10), dict(successes=90, denominator=100)]), "fail"),
    (dict(rates=[dict(successes=9, denominator=10), dict(successes=90, denominator=100)], denominators_disclosed=True), "pass"),
])
def test_denominator_arithmetic_and_disclosure(meta, status):
    assert _check("S03", stats_meta=meta)["status"] == status


@pytest.mark.parametrize("meta,status", [
    (dict(estimator="mean"), "pass"), (dict(estimator="median"), "pass"),
    (dict(estimator="mean/median"), "fail"),
    (dict(estimator="mean", caption_estimator="median"), "fail"),
    (dict(estimator=dict(kind="quantile", level=0.9)), "pass"),
    (dict(estimator="quantile"), "unverified"),
])
def test_estimator_explicit(meta, status):
    assert _check("S04", stats_meta=meta)["status"] == status


@pytest.mark.parametrize("meta,status", [
    (dict(uncertainty="sd"), "pass"), (dict(uncertainty="sem"), "pass"),
    (dict(uncertainty="iqr"), "pass"), (dict(uncertainty="ci"), "unverified"),
    (dict(uncertainty=dict(kind="ci", method="bootstrap by independent entity", level=95)), "pass"),
    (dict(uncertainty="sd", low=[3], center=[2], high=[4]), "fail"),
    (dict(uncertainty="sd", low=[1], center=[2], high=[1]), "fail"),
    (dict(uncertainty="sd", low=[1], center=[2, 3], high=[4]), "fail"),
    (dict(uncertainty=dict(kind="none", reason="Exact deterministic counts")), "pass"),
])
def test_uncertainty_semantics_and_bounds(meta, status):
    assert _check("S05", stats_meta=meta)["status"] == status


def test_unlabeled_errorbars_fail():
    fig, ax = _figure()
    ax.errorbar([1, 2], [2, 3], yerr=[0.1, 0.2])
    assert _check("S05", fig=fig)["status"] == "fail"


def test_actual_pair_ids_checked(tmp_path):
    path = tmp_path / "pairs.csv"
    path.write_text("pair_id,condition,value\np1,A,1\np2,A,2\np1,B,2\np3,B,3\n", encoding="utf-8")
    assert _check("S06", data_path=path, stats_meta={"paired": True})["status"] == "fail"
    assert _check("S06", stats_meta=dict(paired=True))["status"] == "unverified"
    assert _check("S06", stats_meta=dict(pair_ids={"A": ["p1", "p2"], "B": ["p2", "p1"]}))["status"] == "pass"
    assert _check("S06", stats_meta=dict(pair_ids={"A": ["p1", "p1"], "B": ["p1", "p1"]}))["status"] == "warning"


@pytest.mark.parametrize("column,failed_value", [("status", "OOM"), ("converged", "false"), ("failed", "true"), ("timeout", "true")])
def test_omitted_failures_detected(tmp_path, column, failed_value):
    good = {"status": "ok", "converged": "true", "failed": "false", "timeout": "false"}[column]
    path = tmp_path / f"{column}.csv"
    path.write_text(f"{column},value\n{good},1\n{failed_value},2\n{good},3\n", encoding="utf-8")
    check = _check("S07", data_path=path, plotted_values={"value": [1, 3]})
    assert check["status"] == "fail"
    assert check["evidence"]["observed_failed_rows"] == 1


def test_disclosed_exclusions_reconcile():
    meta = dict(attempted_n=10, plotted_n=9, excluded_n=1, exclusions_disclosed=True, exclusion_reason="One OOM shown in caption")
    assert _check("S07", stats_meta=meta)["status"] == "pass"
    meta["excluded_n"] = 2
    assert _check("S07", stats_meta=meta)["status"] == "fail"


def test_failure_omission_detected_from_live_figure(tmp_path):
    path = tmp_path / "failures.csv"
    path.write_text("x,y,status\n1,1,ok\n2,2,OOM\n3,3,ok\n", encoding="utf-8")
    fig, ax = _figure()
    ax.plot([1, 3], [1, 3])
    check = _check("S07", fig=fig, data_path=path)
    assert check["status"] == "fail"
    assert check["evidence"]["plotted_count_observed"] is True


@pytest.mark.parametrize("field,value", [("timing_scope", "end_to_end"), ("hardware", "A100"),
                                          ("precision", "fp16"), ("batch_size", 32)])
def test_timing_apples_to_oranges(field, value):
    a = dict(timing_scope="kernel", hardware="A6000", precision="fp32", batch_size=1)
    b = dict(a, **{field: value})
    assert _check("S08", stats_meta=dict(timings={"A": a, "B": b}))["status"] == "fail"
    assert _check("S08", stats_meta=dict(timings={"A": a, "B": a}))["status"] == "pass"


@pytest.mark.parametrize("start,end,delta,unit,status", [(80, 90, 10, "pp", "pass"),
                                                         (80, 90, 12.5, "%", "pass"),
                                                         (80, 90, 10, "%", "fail"),
                                                         (0, 90, 90, "%", "fail"),
                                                         (90, 80, -10, "pp", "pass")])
def test_percentage_points(start, end, delta, unit, status):
    assert _check("S09", stats_meta=dict(rate_differences=[dict(from_pct=start, to_pct=end, claimed_delta=delta, unit=unit)]))["status"] == status


def test_axis_baseline_log_and_normalization():
    fig, ax = _figure()
    ax.bar([1, 2], [99, 100])
    ax.set_ylim(98, 101)
    assert _check("S10", fig=fig)["status"] == "fail"
    fig, ax = _figure()
    ax.plot([1, 2], [-1, 2])
    ax.set_yscale("log")
    assert _check("S10", fig=fig)["status"] == "fail"
    assert _check("S10", plan={"normalization": "per-group maximum"})["status"] == "fail"
    assert _check("S10", fig=fig, plan={"normalization": "none"})["status"] == "fail"
    fig, ax = _figure()
    ax.plot([1, 2], [2, 3])
    assert _check("S10", fig=fig)["status"] == "unverified"
    assert _check("S10", fig=fig, plan={"normalization": "none"})["status"] == "pass"


@pytest.mark.parametrize("text", ["This causes improvement.", "It leads to better scores.", "It proves causation.", "该方法导致性能提升。", "这些结果证明因果关系。"])
def test_causal_words_require_domain_review(text):
    check = _check("S11", caption=text, stats_meta={"design": "observational"})
    assert check["status"] == "manual" and check["verification"] == "manual"


@pytest.mark.parametrize("figure,caption,meta", [
    ("A6000", "A100", {}), ("ImageNet", "CIFAR-10", {}), ("(a) (b)", "(a) (c)", {}),
    ("Accuracy 80%", "Accuracy 90%", {}),
    ("score = 0.91", "score = 0.93", {}),
    ("Score", "Score", {"numeric_callouts": [dict(label="score", figure=1, caption=2)]}),
])
def test_figure_caption_inconsistencies(figure, caption, meta):
    assert _check("S12", caption=caption, stats_meta=dict(meta, figure_text=figure))["status"] == "fail"


def test_figure_caption_body_agreement():
    text = "(a) ImageNet on A6000, accuracy 90%"
    check = _check("S12", caption=text, body_text=text, stats_meta=dict(figure_text=text))
    assert check["status"] == "pass"
    assert _check("S12", caption=text, stats_meta=dict(figure_text=text))["status"] == "unverified"


def test_rubric_weights_and_exact_accounting():
    assert list(RUBRIC_WEIGHTS.values()) == [20, 15, 15, 10, 10, 10, 5, 5, 5, 5]
    checks = _resolved_checks()
    checks[0]["status"] = "fail"
    checks[2]["status"] = "unverified"
    result = compute_rubric(checks=checks)
    assert result["earned_points"] + result["pending_points"] + result["deducted_points"] == 100
    assert result["final_score"] is None and result["deductions"]
    assert result["grade"] == "vetoed_redesign"
    assert all(d["fix"] and d["reasons"] for d in result["deductions"])


@pytest.mark.parametrize("score,grade", [(100, "exemplary"), (95, "exemplary"), (94.999, "excellent"),
                                       (90, "excellent"), (89.999, "good_refine"), (85, "good_refine"),
                                       (84.999, "acceptable_revise"), (80, "acceptable_revise"), (79.999, "redesign")])
def test_exact_grade_bands(score, grade):
    categories = _resolved_categories()
    loss = 100 - score
    for key in ("information_density", "visual_hierarchy"):
        deduction = min(loss, RUBRIC_WEIGHTS[key])
        categories[key]["earned_points"] = RUBRIC_WEIGHTS[key] - deduction
        loss -= deduction
    result = compute_rubric(checks=_resolved_checks(), category_assessments=categories,
                            visual_review=dict(reviewed=True, passed=True))
    assert result["final_score"] == pytest.approx(score)
    assert result["grade"] == grade
    assert result["pending_points"] == 0


@pytest.mark.parametrize("identifier,kwargs", [
    ("V01_data_error", dict(veto_gates={"V01_data_error": True})),
    ("V02_statistical_misleading", dict(veto_gates={"V02_statistical_misleading": True})),
    ("V03_wrong_conclusion", dict(visual_review={"wrong_conclusion": True})),
    ("V04_omitted_failures", dict(veto_gates={"V04_omitted_failures": True})),
    ("V05_unreadable_essential_text", dict(placement_report={"essential_text_readable": False})),
    ("V06_figure_text_inconsistency", dict(visual_review={"figure_text_consistent": False})),
    ("V07_unauthorized_assets", dict(reproducibility_meta={"assets_authorized": False})),
])
def test_all_seven_veto_gates_override_aesthetics(identifier, kwargs):
    kwargs["visual_review"] = dict(reviewed=True, passed=True, **kwargs.get("visual_review", {}))
    result = compute_rubric(checks=_resolved_checks(), category_assessments=_resolved_categories(), **kwargs)
    assert result["final_score"] == 100
    assert result["veto"] and result["grade"] == "vetoed_redesign"
    assert identifier in {v["id"] for v in result["veto_reasons"]}
    assert result["submission_eligible"] is False


def test_category_override_cannot_hide_scientific_failures():
    checks = _resolved_checks()
    checks[0]["status"] = "fail"
    result = compute_rubric(checks=checks, category_assessments=_resolved_categories())
    assert result["veto"] and result["deducted_points"] > 0


def test_no_false_final_score_from_unverified_pass():
    checks = _resolved_checks()
    checks[0]["verification"] = "unverified"
    result = compute_rubric(checks=checks, category_assessments=_resolved_categories())
    assert result["pending_points"] > 0 and result["final_score"] is None
    assert not result["submission_eligible"]


def test_visual_signoff_required_for_submission():
    kwargs = dict(checks=_resolved_checks(), category_assessments=_resolved_categories())
    missing = compute_rubric(**kwargs)
    assert not missing["submission_eligible"] and missing["final_score"] is None
    assert missing["pending_points"] == 15
    assert compute_rubric(**kwargs, visual_review={"reviewed": True, "passed": True})["submission_eligible"]


def test_standalone_placement_is_not_final_verification():
    report = compute_rubric(placement_report={"passed": True, "manuscript_verified": False})
    placement = next(c for c in report["categories"] if c["id"] == "placement_legibility")
    assert placement["status"] == "unverified" and placement["pending_points"] == 10
    report = compute_rubric(placement_report={"issues": [{"code": "effective_font_below_5pt", "severity": "error"}]})
    assert report["veto"]
    assert report["veto_reasons"][0]["id"] == "V05_unreadable_essential_text"


def test_context_and_rc_state_unchanged():
    before = matplotlib.rcParams.copy()
    render_three_line_table(["a"], [["1"]])
    render_schematic("math_geometry", {"circles": [{"radius": 1}]})
    assert matplotlib.rcParams == before
    assert np.isfinite(render_three_line_table(["a"], [["1"]])["font_size_pt"])
