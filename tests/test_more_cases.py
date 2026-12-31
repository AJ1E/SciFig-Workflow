"""Check the new examples against independent calculations on small tables."""

from math import cos, exp, pi, sin, sqrt
from statistics import correlation, fmean, stdev

import numpy as np
from numpy.testing import assert_allclose
import pytest

from scifig_workflow.cases import draw, make_data
from scifig_workflow.workflow import canvas, case_table, records_csv


def _axes(key, rows):
    with canvas(182.88) as fig:
        typed = case_table(records_csv(rows), make_data(key)[0])
        draw(key, typed, fig)
        fig.canvas.draw()
        return fig.axes


def test_track_preserves_distances_and_encodes_segment_midtimes():
    rows = [dict(time_min=t, east_m=x, north_m=y) for t, x, y in [(5, 5, 2), (0, 0, 0), (1, 1, -1)]]
    ax, bar = _axes("trajectory", rows)
    line = ax.collections[0]
    assert_allclose(line.get_segments(), [[[0, 0], [1, -1]], [[1, -1], [5, 2]]])
    assert_allclose(line.get_array(), [.5, 3])
    assert_allclose(bar.get_ylim(), [0, 5])
    pixels = ax.transData.transform([(0, 0), (1, 1)])
    dx, dy = pixels[1] - pixels[0]
    assert dx == pytest.approx(dy)


def test_correlations_match_by_day_and_scale_area():
    sample = {"A": [1, 4, 9, 0], "B": [4, 3, 1, 2], "C": [10, 8, 9, 15]}
    rows = [dict(day=str(day), variable=name, value=values[day])
            for name, values in sample.items() for day in (range(4) if name != "B" else reversed(range(4)))]
    ax, = _axes("correlation", rows)
    expected = [correlation(sample[a], sample[b]) for a in sample for b in sample if a >= b]
    assert_allclose([float(t.get_text()) for t in ax.texts[:-1]], expected, atol=.005)
    areas = [p.radius**2 for p in ax.patches]
    assert_allclose(np.array(areas) / areas[0], np.abs(expected))


def test_error_slopes_and_literal_ticks_on_log_axes():
    rows = [dict(method=method, step_s=h, abs_error=3*h**p)
            for method, p in [("A", 1.5), ("B", 2)] for h in [1., .01, .1]]
    ax, = _axes("convergence", rows)
    assert ax.get_xscale() == ax.get_yscale() == "log"
    for line, p in zip(ax.lines, [1.5, 2], strict=True):
        assert f"slope {p:.2f}" in line.get_label()
        assert_allclose(line.get_ydata(), 3 * np.array([.01, .1, 1])**p)
    for axis in (ax.xaxis, ax.yaxis):
        assert all("$" not in label.get_text() for label in axis.get_ticklabels(which="both"))


def test_density_uses_sample_sd_and_unit_area_per_group():
    samples = [[-1, 1, 1, 3, 4], [0, 2, 4, 6, 8, 10]]
    rows = [dict(tool=str(i), part=str(j), deviation_um=v)
            for i, sample in enumerate(samples) for j, v in enumerate(sample)]
    ax, = _axes("density", rows)
    for i, sample in enumerate(samples):
        curve, rug = ax.lines[2*i:2*i+2]
        x, y = curve.get_xydata().T
        h = stdev(sample) / len(sample)**.2
        expected = [fmean(exp(-.5*((u-v)/h)**2) for v in sample) / (h*sqrt(2*pi)) for u in x]
        assert_allclose(y, expected)
        assert np.dot(np.diff(x), (y[1:]+y[:-1])/2) == pytest.approx(1, abs=.0001)
        assert_allclose(rug.get_xdata(), sample)


def test_agreement_sign_and_sample_limits():
    rows = [dict(pair=str(i), gauge_a_kPa=a, gauge_b_kPa=b)
            for i, (a, b) in enumerate([(5, 4), (8, 10), (10, 15)])]
    ax, = _axes("agreement", rows)
    assert_allclose(ax.collections[0].get_offsets(), [[4.5, -1], [9, 2], [12.5, 5]])
    assert_allclose([line.get_ydata()[0] for line in ax.lines], [0, 2+1.96*3, 2, 2-1.96*3])


def test_survey_centers_neutral_and_normalizes_each_item():
    rows = [dict(item=str(n), strongly_disagree=n, disagree=n, neutral=4*n, agree=3*n, strongly_agree=n)
            for n in (1, 3)]
    ax, = _axes("survey", rows)
    for i in range(2):
        bars = [group[i] for group in ax.containers]
        assert_allclose([b.get_x() for b in bars], [-.4, -.3, -.2, .2, .5])
        assert_allclose([b.get_width() for b in bars], [.1, .1, .4, .3, .1])


def test_lorenz_gini_matches_pairwise_differences_with_zero_and_ties():
    samples = [[3, 0, 1, 1], [8, 8, 8]]
    rows = [dict(district=str(i), household=str(j), income=v)
            for i, sample in enumerate(samples) for j, v in enumerate(sample)]
    ax, = _axes("lorenz", rows)
    for line, values in zip(ax.lines[1:], samples, strict=True):
        n = len(values)
        expected = sum(abs(a-b) for a in values for b in values) / (2*n*sum(values))
        assert f"Gini {expected:.3f}" in line.get_label()
        assert_allclose(line.get_ydata(), [sum(sorted(values)[:i])/sum(values) for i in range(n+1)])


@pytest.mark.parametrize("n,highest", [(9, 2), (10, 2)])
def test_spectrum_dc_removal_and_last_bin_normalization(n, highest):
    # Odd records need doubling at their last bin. Even records have a Nyquist bin.
    rows = [dict(time_s=i/n, acceleration_m_s2=7 + sin(2*pi*i/n) + highest*cos(2*pi*(n//2)*i/n))
            for i in reversed(range(n))]
    top, bottom = _axes("spectrum", rows)
    assert_allclose(top.lines[0].get_ydata(), [r["acceleration_m_s2"] for r in reversed(rows)])
    segments = np.array(bottom.collections[0].get_segments())
    assert_allclose(segments[:, 1, 0], np.arange(n//2+1))
    assert_allclose(segments[:, 1, 1], [0, 1] + [0]*(n//2-2) + [highest], atol=1e-12)


def test_schedule_allows_touching_intervals_on_one_station():
    rows = [dict(task=name, station=station, start_min=a, end_min=b)
            for name, station, a, b in [("C", "X", 3, 4), ("B", "Y", 2, 6), ("A", "X", 1, 3)]]
    ax, = _axes("schedule", rows)
    bars = sorted(ax.patches, key=lambda p: p.get_y())
    assert_allclose([(p.get_x(), p.get_width()) for p in bars], [(1, 2), (2, 4), (3, 1)])
    rows[0]["start_min"] = 2.9
    with pytest.raises(ValueError, match="overlap"):
        _axes("schedule", rows)


@pytest.mark.parametrize("key,change", [
    ("trajectory", {"time_min": -1}), ("correlation", {"day": "missing"}),
    ("convergence", {"abs_error": 0}), ("convergence", {"step_s": .3}),
    ("density", {"tool": "Third"}), ("agreement", {"pair": "P2"}),
    ("survey", {"neutral": .2}), ("survey", {"disagree": -1}),
    ("lorenz", {"income": -1}), ("spectrum", {"time_s": .001}),
    ("schedule", {"end_min": 0}),
])
def test_invalid_tables(key, change):
    rows = make_data(key)
    rows[0].update(change)
    with pytest.raises(ValueError):
        _axes(key, rows)


@pytest.mark.parametrize("case,field", [("ecdf", "service"), ("density", "tool"),
                                        ("convergence", "method"), ("lorenz", "district"),
                                        ("schedule", "station")])
def test_literal_group_names(case, field):
    rows = make_data(case)
    old = rows[0][field]
    for row in rows:
        if row[field] == old:
            row[field] = "_a"
    ax = _axes(case, rows)[0]
    assert any(t.get_text().startswith("_a") for t in ax.get_legend().get_texts())


def test_roundoff_controls():
    with pytest.raises(ValueError, match="vary"):
        _axes("density", [dict(part=str(i), tool=t, deviation_um=.1)
                          for t in "AB" for i in range(6)])
    with pytest.raises(ValueError, match="vary"):
        _axes("agreement", [dict(pair=str(i), gauge_a_kPa=i, gauge_b_kPa=i+.1) for i in range(3)])
    rows = [dict(pair=str(i), gauge_a_kPa=i, gauge_b_kPa=i+1+i/10000) for i in range(3)]
    ax = _axes("agreement", rows)[0]
    assert len({t.get_text().split()[-1] for t in ax.texts}) == 3
    assert ax.get_ylim()[0] > 0
    pairs = [dict(standard_mg_L=x, response_mV=3+2*x) for x in range(4)]
    assert not np.any(_axes("residuals", pairs)[0].collections[0].get_offsets()[:, 1])
    rows = [dict(day=str(i), variable=k, value=v) for k, vs in
            zip("ABC", [[1e16, 1e16, 1e16+2], [0, 0, 2], [0, 2, 0]]) for i, v in enumerate(vs)]
    ax = _axes("correlation", rows)[0]
    assert_allclose([float(t.get_text()) for t in ax.texts[:-1]], [1, 1, 1, -.5, -.5, 1])


def test_log_range_below_label_resolution():
    with pytest.raises(ValueError, match="linear"):
        _axes("convergence", [dict(method=k, step_s=i, abs_error=1+i*1e-12)
                              for k in "AB" for i in (1, 2, 3)])
