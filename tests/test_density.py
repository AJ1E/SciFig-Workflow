"""Density inspection, anti-false-positive and safe-reflow regression tests."""

import json
import warnings

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
import pytest

from scifig_workflow import density
from scifig_workflow.density import (
    DENSITY_PROFILES,
    apply_safe_reflow,
    inspect_density,
    propose_refactors,
)

SEVERITIES = {"error", "warning", "suggestion"}
FINDING_KEYS = {"code", "severity", "metric", "value", "threshold", "message", "object"}

OVERCROWDING_CODES = {
    "panel_count_high", "series_overload", "color_overload", "text_density_high",
    "text_area_high", "tick_density_high", "low_data_area", "duplicate_text",
}


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

def crowded_figure():
    """12 abbreviated series, internal ids, repeated legends, bad label order."""
    fig = Figure(figsize=(200 / 25.4, 110 / 25.4), layout="constrained")
    axes = fig.subplots(1, 3)
    labels = [
        "MPC-SQP exp_01", "QR-ADAS run_v3", "SQP-OSQP cfg_a2", "ADAS-MPC trial_debug",
        "QR-SQP v3_final", "MPC-ADAS baseline_tmp", "OSQP-QR solver_old_1",
        "ADAS-SQP test_case_4", "MPC-QR exp3", "SQP-ADAS run_v2",
        "OSQP-MPC cfg_b7", "QR-OSQP exp_09",
    ]
    x = np.linspace(0, 1, 20)
    titles = ["(b) Throughput", "(a) Latency", "(c) Accuracy"]
    for index, ax in enumerate(axes):
        for order, label in enumerate(labels):
            ax.plot(x, np.sin(x * (order + 1)) + order * 0.1, linewidth=0.8, label=label)
        ax.set_title(titles[index], fontsize=8)
        ax.legend(fontsize=6, loc="upper right")
        ax.text(0.3, 0.2, "0.123456", transform=ax.transAxes, fontsize=7)
        ax.set_xticks([0, 0.5, 1], ["0.000000", "0.500000", "1.000000"])
        ax.tick_params(labelsize=7)
    return fig


def coherent_matrix(rows=3, cols=3, width_mm=180.0, height_mm=135.0, fontsize=8):
    """NSDI-style small multiples: one shared legend, four consistent methods."""
    fig = Figure(figsize=(width_mm / 25.4, height_mm / 25.4), layout="constrained")
    axes = np.atleast_2d(fig.subplots(rows, cols, sharex=True, sharey=True))
    colours = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e"]
    markers = ["o", "s", "^", "D"]
    labels = ["Method A", "Method B", "Method C", "Method D"]
    x = np.linspace(0, 10, 12)
    handles = []
    letters = "abcdefghijklmnop"
    index = 0
    for row in range(rows):
        for col in range(cols):
            ax = axes[row, col]
            for order in range(4):
                y = np.sin(x / (order + 1)) + row + 0.1 * col
                (line,) = ax.plot(x, y, color=colours[order], marker=markers[order],
                                  markersize=3, linewidth=1.0, label=labels[order])
                if row == 0 and col == 0:
                    handles.append(line)
            ax.set_title(f"({letters[index]}) Trace {index + 1}", fontsize=fontsize)
            ax.tick_params(labelsize=fontsize)
            index += 1
    axes[0, 0].set_ylabel("Response (a.u.)", fontsize=fontsize)
    axes[-1, 0].set_xlabel("Time (s)", fontsize=fontsize)
    fig.legend(handles, labels, loc="outside upper center", ncol=4, fontsize=fontsize)
    return fig


def duplicated_legend_figure():
    fig = Figure(figsize=(220 / 25.4, 100 / 25.4), layout="constrained")
    axes = fig.subplots(1, 2)
    x = np.linspace(0, 1, 15)
    for ax in axes:
        for order in range(4):
            ax.plot(x, np.sin(x * (order + 1)), color=f"C{order}", linewidth=1.0,
                    label=f"Method {order}")
        ax.set_title("Panel", fontsize=9)
        ax.legend(fontsize=8, loc="upper right")
        ax.tick_params(labelsize=9)
    return fig


# --------------------------------------------------------------------------- #
# Profiles
# --------------------------------------------------------------------------- #

def test_profiles_are_tagged_as_engineering_heuristics():
    expected = {"default", "single_column", "double_column", "systems_dense",
                "chinese_a4_146_5", "nature", "ieee", "ml_conference"}
    assert expected <= set(DENSITY_PROFILES)
    for name, profile in DENSITY_PROFILES.items():
        assert profile["calibration_status"] == "engineering_heuristic", name
        assert profile["weights"], name
        assert set(profile["tier_thresholds"]) == {"moderate", "overloaded", "severe"}


def test_unknown_profile_and_calibration_note():
    fig = Figure(figsize=(3, 2))
    fig.subplots().plot([0, 1], [0, 1])
    with pytest.raises(ValueError, match="Unknown density profile"):
        inspect_density(fig, profile="does-not-exist")
    report = inspect_density(fig)
    assert "engineering heuristic" in report["calibration_note"].lower()
    assert report["calibration_status"] == "engineering_heuristic"


# --------------------------------------------------------------------------- #
# Crowded figure: every overload signal must be caught
# --------------------------------------------------------------------------- #

def test_crowded_figure_detects_every_overload_signal():
    report = inspect_density(crowded_figure(), width_mm=88.9)

    assert report["max_series_per_panel"] == 12
    assert report["series_per_panel"] == [12, 12, 12]

    ids = set(report["internal_experiment_ids"])
    assert {"exp_01", "run_v3", "cfg_a2"} <= ids
    assert report["internal_experiment_id_count"] >= 12

    assert report["legend_count"] == 3
    assert report["legend_unique_item_count"] == 12
    assert report["repeated_legend_count"] == 2

    assert report["effective_font_pt_min"] < 5.0
    assert report["effective_font_pt_p10"] < 5.0

    assert report["excessive_decimal_count"] >= 3
    assert report["excessive_decimal_examples"]

    assert report["panel_labels_detected"] == ["b", "a", "c"]
    assert report["panel_label_order_ok"] is False

    assert report["undefined_abbreviation_count"] >= 4
    assert {"MPC", "QR", "ADAS", "SQP"} <= set(report["undefined_abbreviations"])

    assert report["tier"] in {"overloaded", "severe"}
    assert report["complexity_score"] >= 50

    codes = {finding["code"] for finding in report["findings"]}
    assert {"series_overload", "internal_experiment_id", "legend_duplication",
            "font_too_small", "excessive_decimals", "panel_label_order",
            "undefined_abbreviation"} <= codes


def test_crowded_findings_are_structured():
    report = inspect_density(crowded_figure(), width_mm=88.9)
    assert report["findings"]
    for finding in report["findings"]:
        assert FINDING_KEYS <= set(finding)
        assert finding["severity"] in SEVERITIES
        assert finding["code"] and finding["metric"] and finding["message"]
        assert finding["object"]
    json.dumps(report, allow_nan=False)


def test_components_explain_the_score():
    report = inspect_density(crowded_figure(), width_mm=88.9)
    components = report["components"]
    assert components["series_load"]["points"] > 0
    assert components["legend_duplication"]["points"] > 0
    assert components["internal_ids"]["points"] > 0
    assert components["font_legibility"]["points"] > 0
    assert components["panel_label_order"]["points"] > 0
    total_weight = sum(part["weight"] for part in components.values())
    total_points = sum(part["points"] for part in components.values())
    assert report["complexity_score"] == pytest.approx(100 * total_points / total_weight, abs=0.01)


# --------------------------------------------------------------------------- #
# Coherent high-density matrices: zero false positives
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("shape", [(3, 3), (3, 4)])
def test_coherent_matrix_has_no_false_positives(shape):
    rows, cols = shape
    report = inspect_density(coherent_matrix(rows, cols))

    assert report["panel_count"] == rows * cols
    assert report["legend_count"] == 1
    assert report["repeated_legend_count"] == 0
    assert report["max_series_per_panel"] == 4
    assert report["distinct_color_count"] == 4
    assert report["marker_type_count"] == 4
    assert report["overlap_count"] == 0
    assert report["internal_experiment_id_count"] == 0
    assert report["effective_font_pt_min"] >= 7.0
    assert report["panel_label_order_ok"] is True

    assert report["tier"] in {"clean", "moderate"}
    assert report["complexity_score"] < 25
    assert report["findings"] == []
    assert not ({finding["code"] for finding in report["findings"]} & OVERCROWDING_CODES)


def test_coherent_matrix_logs_exemptions():
    report = inspect_density(coherent_matrix(3, 4))
    codes = {item["code"] for item in report["exemptions_applied"]}
    assert "small_multiples_matrix" in codes
    assert "shared_legend" in codes
    assert "consistent_method_mapping" in codes
    assert "readable_effective_font" in codes
    assert "no_overlaps" in codes
    for item in report["exemptions_applied"]:
        assert item["reason"] and item["evidence"]


def test_coherent_matrix_with_plan_claim():
    plan = dict(independent_claims=["Method A dominates every trace"],
                experimental_conditions=["trace 1", "trace 2"],
                caption="Response of four methods across nine traces.")
    report = inspect_density(coherent_matrix(3, 3), plan=plan)
    assert report["independent_claim_count"] == 1
    assert report["independent_claim_verification"] == "plan_declared"
    assert report["experimental_condition_count"] == 2
    assert report["findings"] == []
    assert report["tier"] in {"clean", "moderate"}


def test_dense_but_incoherent_matrix_is_not_exempt():
    fig = coherent_matrix(3, 3)
    colours = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e"]
    for index, ax in enumerate(fig.axes):
        for order, line in enumerate(ax.lines):
            # rotate the method-to-colour mapping so siblings disagree
            line.set_color(colours[(order + index) % 4])
    report = inspect_density(fig)
    assert report["exemptions_applied"] == []
    assert report["panel_semantic_coherence"] < 0.85
    assert report["cross_panel_reading_difficulty"] > 0.0


# --------------------------------------------------------------------------- #
# Structural metrics
# --------------------------------------------------------------------------- #

def test_errorbar_band_and_bar_grouping():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(4, 3), layout="constrained")
    ax = fig.subplots()
    ax.errorbar(x, x, yerr=0.1, label="A", marker="o")
    ax.fill_between(x, x - 0.2, x + 0.2, alpha=0.2)
    ax.plot(x, x, label="B")
    report = inspect_density(fig)
    # one errorbar container + one line; the band folds into the line it decorates.
    assert report["series_per_panel"] == [2]

    bars = Figure(figsize=(4, 3), layout="constrained")
    bars.subplots().bar([0, 1, 2], [1, 2, 3], label="bars")
    assert inspect_density(bars)["series_per_panel"] == [1]


def test_twins_insets_and_colorbars():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.subplots()
    twin = ax.twinx()
    ax.plot(x, x, label="left")
    twin.plot(x, x * 2, color="red", label="right")
    inset = ax.inset_axes([0.6, 0.6, 0.3, 0.3])
    inset.plot(x, x)
    image = ax.imshow(np.arange(16).reshape(4, 4), extent=(0, 1, 0, 1), alpha=0.0)
    fig.colorbar(image, ax=ax)

    report = inspect_density(fig)
    assert report["panel_count"] == 1
    assert report["inset_count"] == 1
    assert report["colorbar_count"] == 1
    assert report["secondary_axis_count"] == 0


def test_allowlist_suppresses_internal_ids_and_abbreviations():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.subplots()
    ax.plot(x, x, label="exp_01 MPC run_v2")
    ax.legend()

    report = inspect_density(fig)
    assert set(report["internal_experiment_ids"]) == {"exp_01", "run_v2"}
    assert report["undefined_abbreviations"] == ["MPC"]

    relaxed = inspect_density(fig, allowlist_terms=["exp_01", "run_v2", "MPC"])
    assert relaxed["internal_experiment_id_count"] == 0
    assert relaxed["undefined_abbreviation_count"] == 0


def test_caption_defines_abbreviations():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.subplots()
    ax.plot(x, x, label="MPC controller")
    ax.legend()
    report = inspect_density(fig, plan=dict(caption="Model Predictive Control (MPC) results."))
    assert report["abbreviation_count"] == 1
    assert report["undefined_abbreviation_count"] == 0


def test_panel_label_order_variants():
    x = np.linspace(0, 1, 10)
    good = Figure(figsize=(6, 3), layout="constrained")
    for index, ax in enumerate(good.subplots(1, 3)):
        ax.plot(x, x)
        ax.set_title(["a. one", "b. two", "c. three"][index])
    report = inspect_density(good)
    assert report["panel_labels_detected"] == ["a", "b", "c"]
    assert report["panel_label_order_ok"] is True

    duplicated = Figure(figsize=(6, 3), layout="constrained")
    for index, ax in enumerate(duplicated.subplots(1, 3)):
        ax.plot(x, x)
        ax.set_title(["F. one", "F. two", "G. three"][index])
    report = inspect_density(duplicated)
    assert report["panel_labels_detected"] == ["F", "F", "G"]
    assert report["panel_label_order_ok"] is False
    assert report["panel_label_order_status"] == "duplicate_labels"
    assert any(f["code"] == "panel_label_order" for f in report["findings"])


def test_mixed_metrics_and_statistical_conflict():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(7, 3), layout="constrained")
    left, right = fig.subplots(1, 2)
    left.plot(x, x, label="mean")
    left.set_ylabel("Latency (ms)")
    left.set_title("A. Latency")
    left.text(0.1, 0.8, "mean \u00b1 SD", transform=left.transAxes)
    right.plot(x, x * 2, label="mean")
    right.set_ylabel("Throughput (Mb/s)")
    right.set_title("B. Throughput")
    right.text(0.1, 0.8, "mean \u00b1 SEM", transform=right.transAxes)

    report = inspect_density(fig)
    assert report["mixed_unrelated_metrics"] == 2
    assert set(report["mixed_metric_families"]) == {"time", "data_rate"}
    assert report["statistical_definition_conflict_count"] == 1
    assert set(report["statistical_definitions_detected"]) == {"SD", "SEM"}
    codes = {finding["code"] for finding in report["findings"]}
    assert "mixed_unrelated_metrics" in codes
    assert "statistical_definition_conflict" in codes

    declared = inspect_density(fig, plan=dict(synthesis=True))
    assert "mixed_unrelated_metrics" not in {f["code"] for f in declared["findings"]}


def test_single_column_grid_violation():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(88.9 / 25.4, 60 / 25.4), layout="constrained")
    for ax in fig.subplots(1, 3):
        ax.plot(x, x)
    report = inspect_density(fig, width_mm=88.9)
    assert report["grid_columns"] == 3
    assert report["single_column_grid_violation"] is True
    assert any(f["code"] == "single_column_grid_violation" for f in report["findings"])

    wide = inspect_density(fig, width_mm=180.0)
    assert wide["single_column_grid_violation"] is False


def test_effective_font_scales_with_placed_width():
    fig = Figure(figsize=(200 / 25.4, 100 / 25.4), layout="constrained")
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1])
    ax.tick_params(labelsize=10)
    ax.set_title("Title", fontsize=10)

    full = inspect_density(fig)
    assert full["effective_font_pt_min"] == pytest.approx(10.0)
    narrow = inspect_density(fig, width_mm=100.0)
    assert narrow["effective_font_pt_min"] == pytest.approx(5.0)
    assert narrow["width_scale"] == pytest.approx(0.5)
    assert any(f["code"] == "font_too_small" for f in narrow["findings"])


def test_redundant_encoding_and_reading_difficulty():
    x = np.linspace(0, 1, 10)
    colour_only = Figure(figsize=(4, 3), layout="constrained")
    ax = colour_only.subplots()
    ax.plot(x, x, color="#1f77b4")
    ax.plot(x, x * 2, color="#d62728")
    assert inspect_density(colour_only)["redundant_encoding_ok"] is False

    redundant = Figure(figsize=(4, 3), layout="constrained")
    ax = redundant.subplots()
    ax.plot(x, x, color="#1f77b4", linestyle="-", marker="o")
    ax.plot(x, x * 2, color="#d62728", linestyle="--", marker="s")
    assert inspect_density(redundant)["redundant_encoding_ok"] is True

    report = inspect_density(crowded_figure())
    assert 0.0 <= report["cross_panel_reading_difficulty"] <= 1.0
    assert report["cross_panel_reading_difficulty"] > 0.0


def test_policy_override_and_plan_metrics():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(6, 3), layout="constrained")
    for ax in fig.subplots(1, 3):
        ax.plot(x, x)

    default = inspect_density(fig)
    assert not any(f["code"] == "panel_count_high" for f in default["findings"])

    strict = inspect_density(fig, profile="nature", policy={"max_panels": 1})
    assert strict["profile"] == "nature"
    assert strict["policy_overrides"] == ["max_panels"]
    assert any(f["code"] == "panel_count_high" for f in strict["findings"])

    plan = dict(independent_claims=["a", "b", "c", "d"],
                experimental_conditions=["c1", "c2"])
    planned = inspect_density(fig, plan=plan)
    assert planned["independent_claim_count"] == 4
    assert planned["independent_claim_verification"] == "plan_declared"
    assert planned["experimental_condition_count"] == 2
    assert any(f["code"] == "claim_overload" for f in planned["findings"])

    unplanned = inspect_density(fig)
    assert unplanned["independent_claim_count"] is None
    assert unplanned["independent_claim_verification"] == "unverified"


def test_single_panel_coherence_is_none():
    fig = Figure(figsize=(4, 3), layout="constrained")
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1], label="a")
    ax.legend()
    report = inspect_density(fig)
    assert report["panel_count"] == 1
    assert report["panel_semantic_coherence"] is None


def test_cjk_text_is_counted_per_character():
    fig = Figure(figsize=(4, 3), layout="constrained")
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1])
    ax.set_title("\u6570\u636e\u5bc6\u5ea6", fontsize=9)  # 4 CJK characters
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # missing CJK glyphs in the default font
        report = inspect_density(fig)
    assert report["text_word_count"] == 4
    assert report["text_char_count"] >= 4
    assert report["words_per_cm2"] > 0


def test_empty_figure_is_reported_safely():
    report = inspect_density(Figure(figsize=(3, 2)))
    assert report["panel_count"] == 0
    assert report["series_per_panel"] == []
    assert report["max_series_per_panel"] == 0
    assert report["effective_font_pt_min"] is None
    assert report["tier"] == "clean"
    json.dumps(report, allow_nan=False)


def test_inspect_density_does_not_mutate_the_figure():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.subplots()
    ax.plot(x, x, label="series")
    ax.legend(fontsize=8)
    ax.set_xlim(0, 2)
    ax.set_ylim(-1, 3)

    before = dict(
        dpi=fig.dpi,
        size=tuple(fig.get_size_inches()),
        engine=type(fig.get_layout_engine()).__name__,
        xlim=ax.get_xlim(),
        ylim=ax.get_ylim(),
        visible=ax.get_visible(),
        legend_visible=ax.get_legend().get_visible(),
        xdata=np.asarray(ax.lines[0].get_xdata()).tobytes(),
        ydata=np.asarray(ax.lines[0].get_ydata()).tobytes(),
        labels=[text.get_text() for text in ax.get_legend().get_texts()],
        fontsize=ax.get_legend().get_texts()[0].get_fontsize(),
    )
    inspect_density(fig, width_mm=88.9)
    after = dict(
        dpi=fig.dpi,
        size=tuple(fig.get_size_inches()),
        engine=type(fig.get_layout_engine()).__name__,
        xlim=ax.get_xlim(),
        ylim=ax.get_ylim(),
        visible=ax.get_visible(),
        legend_visible=ax.get_legend().get_visible(),
        xdata=np.asarray(ax.lines[0].get_xdata()).tobytes(),
        ydata=np.asarray(ax.lines[0].get_ydata()).tobytes(),
        labels=[text.get_text() for text in ax.get_legend().get_texts()],
        fontsize=ax.get_legend().get_texts()[0].get_fontsize(),
    )
    assert before == after


def test_pre_rendered_renderer_is_reused():
    from matplotlib.backends.backend_agg import RendererAgg

    fig = Figure(figsize=(4, 3), layout="constrained")
    fig.subplots().plot([0, 1], [0, 1])
    renderer = RendererAgg(*fig.bbox.size, fig.dpi)
    fig.draw(renderer)
    buffer = np.asarray(renderer.buffer_rgba())
    report = inspect_density(fig, renderer=renderer, rgba=buffer)
    assert report["panel_count"] == 1
    assert report["complexity_score"] == pytest.approx(0.0)


# --------------------------------------------------------------------------- #
# Proposals
# --------------------------------------------------------------------------- #

def test_proposals_separate_safe_and_unsafe_actions():
    proposals = propose_refactors(inspect_density(crowded_figure(), width_mm=88.9))
    assert proposals
    actions = {proposal["action"] for proposal in proposals}
    assert {"consolidate_shared_legend", "replace_internal_ids",
            "fix_panel_label_order", "reflow_layout_for_width"} <= actions

    for proposal in proposals:
        assert isinstance(proposal["safe_auto"], bool)
        assert proposal["steps"] and proposal["reason"] and proposal["trigger_metrics"]
        if proposal["safe_auto"]:
            assert proposal["action"] in {"consolidate_shared_legend",
                                         "reflow_layout_for_width"}
            assert proposal["requires_user_confirmation"] is False
            assert proposal["before_after_evidence_required"] is False
        else:
            assert proposal["requires_user_confirmation"] is True
            assert proposal["before_after_evidence_required"] is True
            assert proposal["evidence_required"]


def test_proposals_are_empty_for_a_clean_figure():
    assert propose_refactors(inspect_density(coherent_matrix(3, 3))) == []


def test_proposal_for_panel_split_and_supplement():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(180 / 25.4, 120 / 25.4), layout="constrained")
    axes = np.atleast_2d(fig.subplots(4, 4))
    for ax in axes.ravel():
        for order in range(9):
            ax.plot(x, np.sin(x * (order + 1)), color=f"C{order}", label=f"series {order}")
        ax.legend(fontsize=5)
    proposals = propose_refactors(inspect_density(fig, width_mm=88.9))
    actions = {proposal["action"] for proposal in proposals}
    assert {"facet_small_multiples", "split_main_auxiliary",
            "move_secondary_to_supplement", "use_direct_labels"} <= actions
    for proposal in proposals:
        if proposal["action"] in {"facet_small_multiples", "split_main_auxiliary",
                                  "switch_chart_type"}:
            assert proposal["safe_auto"] is False


# --------------------------------------------------------------------------- #
# Safe reflow
# --------------------------------------------------------------------------- #

def test_reflow_consolidates_legends_and_preserves_data():
    fig = duplicated_legend_figure()
    before_arrays = [(np.asarray(line.get_xdata()).tobytes(),
                      np.asarray(line.get_ydata()).tobytes())
                     for ax in fig.axes for line in ax.lines]
    assert len(before_arrays) == 8

    result = apply_safe_reflow(fig, target_width_mm=110.0)

    actions = [item["action"] for item in result["actions_applied"]]
    assert "consolidate_shared_legend" in actions
    assert "resize_canvas" in actions
    assert all(item["safe_auto"] for item in result["actions_applied"])

    assert result["data_invariant_preserved"] is True
    after_arrays = [(np.asarray(line.get_xdata()).tobytes(),
                     np.asarray(line.get_ydata()).tobytes())
                    for ax in fig.axes for line in ax.lines]
    assert before_arrays == after_arrays

    assert result["before_metrics"]["repeated_legend_count"] == 1
    assert result["after_metrics"]["repeated_legend_count"] == 0
    assert result["after_metrics"]["legend_count"] == 1
    assert len(fig.legends) == 1


def test_reflow_lowers_complexity_score_and_keeps_text_readable():
    fig = duplicated_legend_figure()
    result = apply_safe_reflow(fig, target_width_mm=110.0)
    assert result["complexity_score_after"] < result["complexity_score_before"]
    assert result["after_metrics"]["effective_font_pt_min"] >= 7.0
    assert result["after_metrics"]["overlap_count"] <= result["before_metrics"]["overlap_count"]
    assert tuple(fig.get_size_inches()) == pytest.approx((110 / 25.4, 100 / 25.4), abs=0.01)


def test_reflow_moves_overlapping_legend_outside():
    x = np.linspace(0, 1, 10)
    fig = Figure(figsize=(120 / 25.4, 80 / 25.4), layout="constrained")
    ax = fig.subplots()
    for order in range(3):
        ax.plot(x, np.sin(x * (order + 1)), label=f"unique series {order}")
    ax.legend(loc="center")
    before = inspect_density(fig)
    assert before["legend_data_overlap_fraction"] == 1.0

    result = apply_safe_reflow(fig)
    actions = [item["action"] for item in result["actions_applied"]]
    assert "move_legend_outside" in actions
    assert result["after_metrics"]["legend_data_overlap_fraction"] == 0.0
    assert result["data_invariant_preserved"] is True


def test_reflow_without_target_width_keeps_the_canvas():
    fig = duplicated_legend_figure()
    size = tuple(fig.get_size_inches())
    result = apply_safe_reflow(fig)
    assert [item["action"] for item in result["actions_applied"]] == [
        "consolidate_shared_legend"]
    assert tuple(fig.get_size_inches()) == pytest.approx(size)
    assert result["data_invariant_preserved"] is True


def test_reflow_aborts_when_data_changes(monkeypatch):
    fig = duplicated_legend_figure()

    def mutate(target):
        target.axes[0].lines[0].set_ydata(np.asarray([9.0] * 15))
        return []

    monkeypatch.setattr(density, "_consolidate_legends", mutate)
    with pytest.raises(RuntimeError, match="changed plotted data"):
        apply_safe_reflow(fig)


def test_reflow_on_non_constrained_figure_grows_canvas_for_the_legend():
    x = np.linspace(0, 1, 12)
    fig = Figure(figsize=(220 / 25.4, 100 / 25.4))
    for ax in fig.subplots(1, 2):
        for order in range(3):
            ax.plot(x, np.sin(x * (order + 1)), label=f"S{order}")
        ax.legend(fontsize=8)

    result = apply_safe_reflow(fig, target_width_mm=110.0)
    assert result["after_metrics"]["legend_count"] == 1
    assert result["after_metrics"]["repeated_legend_count"] == 0
    assert fig.get_figwidth() * 25.4 == pytest.approx(110.0, abs=0.5)
    assert fig.get_figheight() * 25.4 >= 100.0
    assert result["data_invariant_preserved"] is True
    assert result["complexity_score_after"] < result["complexity_score_before"]
