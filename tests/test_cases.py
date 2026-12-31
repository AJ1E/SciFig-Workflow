"""Check generated rows, visible encodings and statistical calculations."""

import json

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from scifig_workflow.cases import (
    CASES,
    _effects,
    _frontier,
    _navigation_filter,
    draw,
    make_data,
)


def _figure(key, rows, baseline=False):
    fig = Figure(figsize=(7.2, 4.4), layout="constrained")
    FigureCanvasAgg(fig)
    draw(key, rows, fig, baseline)
    return fig


@pytest.mark.parametrize("key", CASES)
def test_seeded_round_trip_and_render(key):
    rows = make_data(key)
    assert json.loads(json.dumps(rows, allow_nan=False)) == make_data(key, 42)
    # Simulate the numeric types delivered by the CSV reader.
    typed = [{k: v if isinstance(v, str) else float(v) for k, v in row.items()} for row in rows]
    fig = _figure(key, typed)
    fig.canvas.draw()
    assert fig.axes and typed == rows


@pytest.mark.parametrize("key", ["intervals", "paired", "band", "heatmaps"])
def test_controlled_redraw(key):
    rows = make_data(key, 61)
    default = _figure(key, rows, baseline=True)
    styled = _figure(key, rows)
    for a, b in zip(default.axes, styled.axes, strict=True):
        np.testing.assert_allclose(a.get_xlim(), b.get_xlim())
        np.testing.assert_allclose(a.get_ylim(), b.get_ylim())
        assert (a.get_xlabel(), a.get_ylabel()) == (b.get_xlabel(), b.get_ylabel())
        assert (a.get_xscale(), a.get_yscale()) == (b.get_xscale(), b.get_yscale())
        for line_a, line_b in zip(a.lines, b.lines):
            np.testing.assert_allclose(line_a.get_xydata(), line_b.get_xydata())
        for col_a, col_b in zip(a.collections, b.collections, strict=True):
            if key == "heatmaps" and col_a.get_array() is not None:
                np.testing.assert_allclose(col_a.get_array(), col_b.get_array())
                assert col_a.get_clim() == col_b.get_clim() == (-3., 3.)
            for p, q in zip(col_a.get_paths(), col_b.get_paths(), strict=True):
                np.testing.assert_allclose(p.vertices, q.vertices)


def test_interval_unpooled_variance_and_sign():
    rows = [dict(outcome="A", treated_n=100, treated_events=60, control_n=200, control_events=80)]
    estimate, half_width = _effects(rows)
    np.testing.assert_allclose(estimate, [20])
    np.testing.assert_allclose(half_width, [1.95996398454 * 6])


def test_paired_lines_preserve_identities():
    rows = make_data("paired")
    ax = _figure("paired", rows).axes[0]
    for line, row in zip(ax.lines, rows, strict=True):
        np.testing.assert_array_equal(line.get_ydata(), [row["before_ms"], row["after_ms"]])


def test_frontier_strict_dominance_and_ties():
    costs = np.array([1, 1, 1, 2, 3, 4, 2])
    scores = np.array([2, 2, 1, 2, 3, 2, 1])
    assert _frontier(costs, scores).tolist() == [True, True, False, False, True, False, False]


def test_sample_sd_at_each_epoch_with_unordered_rows():
    rows = [
        dict(trial="A", epoch=3, accuracy_pct=50), dict(trial="B", epoch=3, accuracy_pct=60),
        dict(trial="A", epoch=0, accuracy_pct=20), dict(trial="B", epoch=0, accuracy_pct=40),
    ]
    ax = _figure("band", rows).axes[0]
    np.testing.assert_array_equal(ax.lines[0].get_xydata(), [[0, 30], [3, 55]])
    vertices = ax.collections[0].get_paths()[0].vertices
    for x, mean, sd in [(0, 30, np.sqrt(200)), (3, 55, np.sqrt(50))]:
        np.testing.assert_allclose(np.unique(vertices[vertices[:, 0] == x, 1]), [mean-sd, mean+sd])


def test_missing_hours_are_not_connected():
    ax = _figure("outage", make_data("outage")[::-1]).axes[0]
    assert [line.get_xdata().tolist() for line in ax.lines] == [list(range(30)), list(range(39, 73))]


def test_ecdf_ties_are_single_right_continuous_steps():
    rows = [dict(service=s, request=f"R{i}", latency_ms=v)
            for s in ["A", "B"] for i, v in enumerate([8, 2, 2, 4])]
    for line in _figure("ecdf", rows).axes[0].lines:
        assert line.get_drawstyle() == "steps-post"
        np.testing.assert_array_equal(line.get_xydata()[1:-1], [[2, .5], [4, .75], [8, 1.]])


def test_box_raw_observations_include_extreme_values_once():
    rows = [dict(process=p, specimen=f"S{i}", thickness_nm=v)
            for p in ["A", "B"] for i, v in enumerate([1, 2, 3, 4, 100])]
    ax = _figure("box", rows).axes[0]
    assert len(ax.collections) == 2
    for group in ax.collections:
        np.testing.assert_array_equal(group.get_offsets()[:, 1], [1, 2, 3, 4, 100])
    assert max(max(line.get_ydata()) for line in ax.lines) == 4


def test_observed_minus_fitted_with_intercept():
    rows = [dict(standard_mg_L=i, response_mV=v) for i, v in enumerate([4, 3, 8])]
    xy = _figure("residuals", rows).axes[0].collections[0].get_offsets()
    np.testing.assert_allclose(xy, [[3, 1], [5, -2], [7, 1]])


def test_heatmaps_use_one_normalization_and_ordered_depths():
    a, b, bar = _figure("heatmaps", make_data("heatmaps")[::-1]).axes
    assert a.collections[0].norm is b.collections[0].norm
    assert a.yaxis_inverted() and b.yaxis_inverted()
    assert bar.get_ylabel() == "Temperature anomaly (°C)"
    assert not any(collection.get_rasterized() for collection in bar.collections)


def test_navigation_first_prediction_and_noise_weighting():
    # Initial position variance 1, velocity variance 9, process term 0.25 * 0.12².
    variance = 1 + 9 + .25 * .12**2
    for sd in [1, 8]:
        result = _navigation_filter([2., 5.], [1., sd])
        assert result == pytest.approx([2., 2. + 3. * variance / (variance + sd**2)])
    rows = make_data("kalman")
    assert all(r["fixed_m"] == r["adaptive_m"] for r in rows[:40])
    assert rows[40]["fixed_m"] != rows[40]["adaptive_m"]
    top, bottom = _figure("kalman", rows).axes
    truth = np.array([r["truth_m"] for r in rows])
    np.testing.assert_allclose(top.collections[0].get_offsets()[:, 1], [r["gnss_m"] for r in rows] - truth)
    for line, key in zip(bottom.lines[1:], ["fixed_m", "adaptive_m"], strict=True):
        np.testing.assert_allclose(line.get_ydata(), [r[key] for r in rows] - truth)


def test_workflow_has_editable_components():
    ax = _figure("flow", make_data("flow")).axes[0]
    assert sum(isinstance(p, FancyBboxPatch) for p in ax.patches) == 5
    assert sum(isinstance(p, FancyArrowPatch) for p in ax.patches) == 4
    assert len(ax.texts) == 10 and not ax.images


def test_panel_means_and_unclipped_points_with_only_two_levels():
    rows = make_data("panels")[:12]
    for ax, key in zip(_figure("panels", rows).axes, ["chlorophyll_mg_g", "biomass_g"], strict=True):
        expected = [np.mean([r[key] for r in rows if r["light_umol_m2_s"] == level]) for level in (100, 200)]
        np.testing.assert_allclose(ax.lines[0].get_ydata(), expected)
        x = np.concatenate([c.get_offsets()[:, 0] for c in ax.collections])
        assert ax.get_xlim()[0] < min(x) < max(x) < ax.get_xlim()[1]


@pytest.mark.parametrize(("key", "changes"), [
    ("intervals", {"treated_events": 0}), ("paired", {"before_ms": 0}),
    ("tradeoff", {"accuracy_pct": 101}), ("band", {"epoch": 90}),
    ("outage", {"hour": .5}), ("ecdf", {"latency_ms": -1}),
    ("box", {"thickness_nm": -1}), ("residuals", {"standard_mg_L": -1}),
    ("heatmaps", {"month": 13}), ("heatmaps", {"anomaly_C": -3.1}),
    ("kalman", {"reported_sd_m": 0}), ("kalman", {"time_s": 150}),
    ("flow", {"count": 241}), ("panels", {"biomass_g": 0}),
])
def test_invalid_case_values(key, changes):
    rows = make_data(key)
    rows[0].update(changes)
    with pytest.raises(ValueError):
        _figure(key, rows)


@pytest.mark.parametrize("key", [k for k in CASES if k != "residuals"])
def test_reject_duplicate_keys(key):
    rows = make_data(key)
    with pytest.raises(ValueError):
        _figure(key, rows + [rows[0]])


@pytest.mark.parametrize("a,b,expected", [(240, 209, "[0.046,"), (209, 240, ", -0.046]")])
def test_small_interval_endpoints_keep_their_sign(a, b, expected):
    row = dict(outcome="A", treated_n=500, treated_events=a, control_n=500, control_events=b)
    ax = _figure("intervals", [row]).axes[0]
    assert expected in ax.texts[0].get_text()
