"""Recompute the published examples from the gallery CSVs and inspect drawn artists.

These tests deliberately do not call the example generators or their statistical
helpers. The plotted quantities are checked separately from the file manifests.
"""

from bisect import bisect_right
import csv
from itertools import pairwise
from math import sqrt
from pathlib import Path
from statistics import fmean, linear_regression, quantiles, stdev

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np
from numpy.testing import assert_allclose
import pytest

from scifig_workflow.cases import draw


GALLERY = Path(__file__).resolve().parents[1] / "gallery"


def _value(cell):
    try:
        return float(cell)
    except ValueError:
        return cell


def _example(name, baseline=False):
    with (GALLERY / name / "data.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = [{k: _value(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    figure = Figure(figsize=(7.2, 4.4), layout="constrained")
    draw(name, [r.copy() for r in rows], figure, baseline=baseline)
    FigureCanvasAgg(figure).draw()
    return rows, figure.axes


@pytest.mark.parametrize("baseline", [False, True])
def test_interval_centers_endpoints_and_printed_values(baseline):
    rows, (ax,) = _example("intervals", baseline)
    points, _, (bars,) = ax.containers[0].lines
    assert [t.get_text() for t in ax.get_yticklabels()] == [r["outcome"] for r in rows]
    assert ax.yaxis_inverted()
    for i, (row, point, segment) in enumerate(zip(rows, points.get_xydata(),
                                                  bars.get_segments(), strict=True)):
        a, n = row["treated_events"], row["treated_n"]
        b, m = row["control_events"], row["control_n"]
        difference = 100 * (a * m - b * n) / (m * n)
        variance = a * (n - a) / n**3 + b * (m - b) / m**3
        half = 100 * 1.959963984540054 * sqrt(variance)
        low, high = difference - half, difference + half
        assert_allclose(point, [difference, i])
        assert_allclose(segment, [[low, i], [high, i]])
        if not baseline:
            assert ax.texts[i].get_text().split() == [
                f"{difference:+.1f}", f"[{low:.1f},", f"{high:.1f}]"
            ]


@pytest.mark.parametrize("baseline", [False, True])
def test_paired_trajectories_preserve_participants(baseline):
    rows, (ax,) = _example("paired", baseline)
    assert len({r["participant"] for r in rows}) == len(ax.lines) == 12
    assert [t.get_text() for t in ax.get_xticklabels()] == ["Before", "After"]
    pairs = sorted((r["before_ms"], r["after_ms"]) for r in rows)
    assert sum(after < before for before, after in pairs) == 10
    assert sorted(tuple(line.get_ydata()) for line in ax.lines) == pairs
    for line in ax.lines:
        assert_allclose(line.get_xdata(), [0, 1])


@pytest.mark.parametrize("baseline", [False, True])
def test_band_uses_trial_sample_sd_at_each_epoch(baseline):
    rows, (ax,) = _example("band", baseline)
    table = {(r["trial"], r["epoch"]): r["accuracy_pct"] for r in rows}
    trials = sorted({r["trial"] for r in rows})
    epochs = sorted({r["epoch"] for r in rows})
    assert len(table) == len(rows) == len(trials) * len(epochs)
    assert len(trials) == 8
    center, *individual = ax.lines
    assert center.get_label() == "Mean"
    assert_allclose(center.get_xdata(), epochs)
    fill, = ax.collections
    assert fill.get_label() == "±1 SD"
    polygon, = fill.get_paths()
    x, y = polygon.vertices.T
    assert set(x) == set(epochs)
    for epoch, plotted in zip(epochs, center.get_ydata(), strict=True):
        sample = [table[t, epoch] for t in trials]
        mean, sd = fmean(sample), stdev(sample)
        assert plotted == pytest.approx(mean)
        assert_allclose(np.unique(y[x == epoch]), [mean - sd, mean + sd])
    if not baseline:
        for line in individual:
            assert_allclose(line.get_xdata(), epochs)
        assert sorted(tuple(line.get_ydata()) for line in individual) == sorted(
            tuple(table[t, e] for e in epochs) for t in trials
        )


def test_ecdf_jump_heights_and_tied_latencies():
    rows, (ax,) = _example("ecdf")
    assert len(ax.lines) == 2
    for name, rounded in [("Edge", 98), ("Cloud", 56)]:
        sample = sorted(r["latency_ms"] for r in rows if r["service"] == name)
        assert len(set(sample)) < len(sample) == 120
        curve, = [line for line in ax.lines if line.get_label() == f"{name} (n = 120)"]
        assert curve.get_drawstyle() == "steps-post"
        x, y = curve.get_xydata().T
        assert x[0] == y[0] == 0 and x[-1] > max(sample) and y[-1] == 1
        assert_allclose(x[1:-1], sorted(set(sample)))
        assert_allclose(y, [bisect_right(sample, t) / len(sample) for t in x])
        assert round(100 * y[bisect_right(x, 40) - 1]) == rounded


def _scalar_filter(observations, deviations):
    """Scalar position/velocity recurrence with a direct posterior covariance update."""
    position, velocity = observations[0], 0.0
    pp, pv, vv = deviations[0] ** 2, 0.0, 9.0
    result = [position]
    for z, sd in zip(observations[1:], deviations[1:], strict=True):
        # One second of motion with a random acceleration of SD 0.12 m/s².
        position += velocity
        pp, pv, vv = pp + 2 * pv + vv + 0.12**2 / 4, pv + vv + 0.12**2 / 2, vv + 0.12**2
        residual = z - position
        innovation_var = pp + sd**2
        position += pp * residual / innovation_var
        velocity += pv * residual / innovation_var
        pp, pv, vv = (pp * sd**2 / innovation_var, pv * sd**2 / innovation_var,
                      vv - pv**2 / innovation_var)
        result.append(position)
    return np.array(result)


def test_kalman_observations_sd_band_and_signed_errors():
    rows, (top, bottom) = _example("kalman")
    seconds = np.arange(120)
    assert_allclose([r["time_s"] for r in rows], seconds)
    truth = np.array([r["truth_m"] for r in rows])
    observations = [r["gnss_m"] for r in rows]
    reported = np.array([r["reported_sd_m"] for r in rows])
    assert_allclose(reported, np.where((40 <= seconds) & (seconds < 80), 8, 1.2))
    dots, region = top.collections
    assert_allclose(dots.get_offsets(), np.column_stack([seconds, observations - truth]))
    vertices = region.get_paths()[0].vertices
    for t, sd in zip(seconds, reported, strict=True):
        # Intersect the two horizontal step boundaries at each sample time.
        bounds = [y for (x, y), (u, v) in pairwise(vertices)
                  if y == v and x != u and min(x, u) <= t <= max(x, u)]
        assert_allclose(sorted(bounds), [-sd, sd])

    errors = {}
    for label, deviations in [("Fixed", np.full(len(rows), 1.2)), ("Adaptive", reported)]:
        estimate = _scalar_filter(observations, deviations)
        assert_allclose([r[label.lower() + "_m"] for r in rows], estimate, rtol=0, atol=1e-11)
        line, = [line for line in bottom.lines if line.get_label() == label]
        errors[label] = estimate - truth
        assert_allclose(line.get_xdata(), seconds)
        assert_allclose(line.get_ydata(), errors[label], rtol=0, atol=1e-11)
    degraded = reported == 8
    assert np.mean(errors["Adaptive"][degraded] ** 2) < np.mean(errors["Fixed"][degraded] ** 2)


def test_pareto_frontier_and_model_labels():
    rows, (ax,) = _example("tradeoff")
    points = {r["model"]: (r["energy_mJ"], r["accuracy_pct"]) for r in rows}
    assert {a.get_text(): a.xy for a in ax.texts} == points
    best = -np.inf
    frontier, dominated = [], []
    for name, (_, score) in sorted(points.items(), key=lambda item: item[1]):
        (frontier if score > best else dominated).append(name)
        best = max(best, score)
    assert frontier == list("ABDFH")
    assert_allclose(ax.lines[0].get_xydata(), [points[k] for k in frontier])
    assert_allclose(ax.collections[0].get_offsets(), [points[k] for k in dominated])


def test_outage_has_no_interpolation():
    rows, (ax,) = _example("outage")
    assert len(ax.lines) == 2
    for line in ax.lines:
        assert_allclose(np.diff(line.get_xdata()), 1)
    assert_allclose(np.vstack([line.get_xydata() for line in ax.lines]),
                    [[r["hour"], r["temperature_C"]] for r in rows])
    span, = ax.patches
    x = span.get_path().transformed(span.get_patch_transform()).vertices[:, 0]
    assert_allclose([min(x), max(x)], [29.5, 38.5])


def test_box_quartiles_medians_whiskers_and_points():
    rows, (ax,) = _example("box")
    for i, (tick, box, dots) in enumerate(zip(ax.get_xticklabels(), ax.patches,
                                               ax.collections, strict=True)):
        name = tick.get_text().splitlines()[0]
        y = sorted(r["thickness_nm"] for r in rows if r["process"] == name)
        assert len(y) == 20
        assert_allclose(sorted(dots.get_offsets()[:, 1]), y)
        q1, median, q3 = quantiles(y, n=4, method="inclusive")
        assert_allclose(np.unique(box.get_path().vertices[:, 1]), [q1, q3])
        limit = 1.5 * (q3 - q1)
        inside = [v for v in y if q1 - limit <= v <= q3 + limit]
        horizontal = [line.get_ydata()[0] for line in ax.lines
                      if round(fmean(line.get_xdata())) == i and np.ptp(line.get_xdata()) > 0]
        assert_allclose(sorted(horizontal), [min(inside), median, max(inside)])


def test_residual_sign_and_horizontal_axis():
    rows, (ax,) = _example("residuals")
    x = np.array([r["standard_mg_L"] for r in rows])
    y = np.array([r["response_mV"] for r in rows])
    slope, intercept = linear_regression(x, y)
    fitted = intercept + slope * x
    assert_allclose(ax.collections[0].get_offsets(), np.column_stack([fitted, y - fitted]), atol=1e-11)


@pytest.mark.parametrize("baseline", [False, True])
def test_heatmap_cell_mapping_and_shared_scale(baseline):
    rows, (top, bottom, bar) = _example("heatmaps", baseline)
    assert_allclose(bar.get_yticks(), np.arange(-3, 4))
    lookup = {(r["site"], r["depth_m"], r["month"]): r["anomaly_C"] for r in rows}
    for ax in (top, bottom):
        site = ax.get_title(loc="center" if baseline else "left")
        depths = [float(t.get_text()) for t in ax.get_yticklabels()]
        assert ax.yaxis_inverted() and depths == sorted(set(depths))
        values = [[lookup[site, d, m] for m in range(1, 13)] for d in depths]
        mesh, = ax.collections
        assert mesh.get_clim() == (-3, 3)
        assert_allclose(mesh.get_array().reshape(len(depths), 12), values)
        assert_allclose(mesh.get_facecolors(), bar.collections[-1].to_rgba(np.ravel(values)))
    assert max(lookup, key=lookup.get) == ("Inlet", 0, 7)


def test_flow_counts_correspond_to_stages():
    rows, (ax,) = _example("flow")
    counts = {r["stage"]: r["count"] for r in rows}
    assert counts["Collected"] - counts["QC exclusions"] == counts["Assayed"]
    assert counts["Assayed"] - counts["Assay failures"] == counts["Analyzed"]
    assert len(ax.texts) == 2 * len(counts)
    for stage, number in zip(ax.texts[::2], ax.texts[1::2], strict=True):
        assert number.get_text() == f"n = {counts[stage.get_text()]:.0f}"
        assert stage.get_position()[0] == number.get_position()[0]


def test_panel_means_and_individual_values():
    rows, axes = _example("panels")
    levels = sorted({r["light_umol_m2_s"] for r in rows})
    for ax, field in zip(axes, ["chlorophyll_mg_g", "biomass_g"], strict=True):
        center, = ax.lines
        assert_allclose(center.get_xdata(), levels)
        for level, mean, scatter in zip(levels, center.get_ydata(), ax.collections, strict=True):
            sample = [r[field] for r in rows if r["light_umol_m2_s"] == level]
            assert len(sample) == 6
            assert mean == pytest.approx(fmean(sample))
            x, y = scatter.get_offsets().T
            assert_allclose(sorted(y), sorted(sample))
            assert all(min(levels, key=lambda lv: abs(lv - v)) == level for v in x)
