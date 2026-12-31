"""Self-contained synthetic examples. Render only from supplied records."""

from __future__ import annotations

from collections import defaultdict
from math import sqrt
from statistics import NormalDist

import numpy as np
from matplotlib import colormaps
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.ticker import MaxNLocator, PercentFormatter


CASES = {
    "intervals": "Treatment effects by outcome",
    "paired": "Paired reaction times",
    "tradeoff": "Energy and prediction accuracy",
    "band": "Learning across repeated trials",
    "outage": "River temperature during a sensor outage",
    "ecdf": "Request latency distributions",
    "box": "Film thickness by process",
    "residuals": "Calibration residuals",
    "heatmaps": "Temperature anomalies by depth",
    "kalman": "Adaptive navigation during GNSS degradation",
    "flow": "Specimen processing workflow",
    "panels": "Light response in a growth experiment",
}

_INK = "#1b354e"
_BLUE = "#255f9d"
_TEAL = "#007771"
_ORANGE = "#bc4d20"
_GRAY = "#546c80"
_GRID = "#dce5ea"
_STAGES = ("Collected", "QC exclusions", "Assayed", "Assay failures", "Analyzed")


def _navigation_filter(measured, noise_sd):
    """Position and velocity, dt = 1 s. Initialize from the first fix, once."""
    transition = np.array([[1., 1.], [0., 1.]])
    process = 0.12**2 * np.outer([0.5, 1.0], [0.5, 1.0])
    state = np.array([measured[0], 0.])
    covariance = np.diag([noise_sd[0] ** 2, 3.0**2])
    result = [float(state[0])]
    for fix, sigma in zip(measured[1:], noise_sd[1:], strict=True):
        state = transition @ state
        covariance = transition @ covariance @ transition.T + process
        gain = covariance[:, 0] / (covariance[0, 0] + sigma**2)
        state += gain * (fix - state[0])
        # Joseph form keeps the covariance symmetric to numerical precision.
        residual = np.eye(2) - np.outer(gain, [1., 0.])
        covariance = residual @ covariance @ residual.T + sigma**2 * np.outer(gain, gain)
        result.append(float(state[0]))
    return result


def make_data(case_id, seed=42):
    """Generate CSV-ready rows with local randomness and no hidden draw state."""
    rng = np.random.default_rng(seed)
    if case_id == "intervals":
        outcomes = [
            ("Pain relief", .66, .53), ("Mobility", .74, .65),
            ("Sleep quality", .56, .51), ("Appetite", .69, .68),
            ("Fatigue relief", .43, .45), ("Concentration", .61, .69),
        ]
        return [
            dict(outcome=name, treated_events=int(rng.binomial(500, p)), treated_n=500,
                 control_events=int(rng.binomial(500, q)), control_n=500)
            for name, p, q in outcomes
        ]
    if case_id == "paired":
        changes = [-28, -19, 12, -52, -37, -15, -50, 19, -34, -36, -23, -49]
        rows = []
        for i, change in enumerate(changes):
            before = 285 + i * 12 + int(rng.integers(-3, 4))
            rows.append(dict(participant=f"P{i+1:02d}", before_ms=before,
                             after_ms=before + change + int(rng.integers(-3, 4))))
        return rows
    if case_id == "tradeoff":
        designs = [(1.5, 77.2), (2.8, 82), (4.2, 80.4), (5.8, 85.6),
                   (7.2, 83), (8.9, 87.1), (10.1, 85.2), (12, 88.1)]
        return [
            dict(model=name, energy_mJ=cost, accuracy_pct=round(score + rng.uniform(-.2, .2), 2))
            for name, (cost, score) in zip("ABCDEFGH", designs, strict=True)
        ]
    if case_id == "band":
        epoch = np.arange(51)
        rows = []
        for i in range(8):
            rate = rng.uniform(7, 17)
            trend = 52 + rng.uniform(35, 41) * (1 - np.exp(-epoch / rate))
            noise = rng.normal(size=epoch.size) * (1.8 - .025 * epoch)
            for t, value in enumerate(trend + noise):
                rows.append(dict(trial=f"T{i+1}", epoch=t, accuracy_pct=round(float(value), 3)))
        return rows
    if case_id == "outage":
        rows = []
        for hour in range(73):
            if not 30 <= hour <= 38:
                value = 15 + .025 * hour + 2 * np.sin(np.pi * (hour - 9) / 12)
                rows.append(dict(hour=hour, temperature_C=round(float(value + rng.normal(0, .17)), 2)))
        return rows
    if case_id == "ecdf":
        return [
            dict(service=name, request=f"R{i+1}", latency_ms=round(float(value), 1))
            for name, median, spread in [("Edge", 22, .39), ("Cloud", 39, .48)]
            for i, value in enumerate(rng.lognormal(np.log(median), spread, size=120))
        ]
    if case_id == "box":
        return [
            dict(process=name, specimen=f"S{i+1}", thickness_nm=round(float(value), 2))
            for name, center, sd in [("Spin", 96, 5), ("Spray", 110, 8), ("Dip", 103, 3)]
            for i, value in enumerate(rng.normal(center, sd, size=20))
        ]
    if case_id == "residuals":
        return [
            dict(standard_mg_L=float(x), response_mV=round(float(9 + 14*x - .44*x*x + rng.normal(0, 1.4)), 3))
            for x in np.linspace(0, 10, 40)
        ]
    if case_id == "heatmaps":
        rows = []
        for site, delay, amplitude in [("Inlet", 0, 2.6), ("Basin", 1, 1.8)]:
            for depth in range(0, 26, 5):
                for month in range(1, 13):
                    phase = np.pi * (month - delay - .12*depth - 4) / 6
                    anomaly = amplitude * np.sin(phase) * np.exp(-depth / 29) + rng.uniform(-.3, .3)
                    rows.append(dict(site=site, month=month, depth_m=depth,
                                     anomaly_C=round(float(anomaly), 2)))
        return rows
    if case_id == "kalman":
        time = np.arange(120)
        truth = 1.3*time + 6*np.sin(time / 16)
        sd = np.where((time >= 40) & (time < 80), 8., 1.2)
        measured = truth + rng.normal(0, sd)
        fixed = _navigation_filter(measured, np.full_like(sd, 1.2))
        adaptive = _navigation_filter(measured, sd)
        return [
            dict(time_s=t, truth_m=float(truth[t]), gnss_m=float(measured[t]),
                 reported_sd_m=float(sd[t]), fixed_m=fixed[t], adaptive_m=adaptive[t])
            for t in range(len(time))
        ]
    if case_id == "flow":
        excluded = int(rng.integers(14, 26))
        failed = int(rng.integers(5, 13))
        counts = [240, excluded, 240 - excluded, failed, 240 - excluded - failed]
        return [dict(stage=name, count=n) for name, n in zip(_STAGES, counts, strict=True)]
    if case_id == "panels":
        rows = []
        for light in range(100, 501, 100):
            for i in range(6):
                chlorophyll = 2.6 - .0024 * light + rng.normal(0, .12)
                biomass = 1 + 5 * (1 - np.exp(-light / 180)) + rng.normal(0, .26)
                rows.append(dict(light_umol_m2_s=light, plant=f"P{light}-{i+1}",
                                 chlorophyll_mg_g=round(chlorophyll, 3), biomass_g=round(float(biomass), 3)))
        return rows
    raise ValueError(f"Unknown case {case_id!r}. Choose one of {', '.join(CASES)}.")


def _require(test, message):
    if not test:
        raise ValueError(message)


def _unique(rows, *keys):
    values = {tuple(row[k] for k in keys) for row in rows}
    _require(len(values) == len(rows), f"Supply one row per unique {', '.join(keys)}.")


def _groups(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return groups


def _column(rows, name):
    return np.asarray([r[name] for r in rows], dtype=float)


def _style(ax, grid="y"):
    for edge in ("top", "right"):
        ax.spines[edge].set_visible(False)
    for edge in ("left", "bottom"):
        ax.spines[edge].set_color("#9bafbf")
    ax.tick_params(colors=_INK, length=3)
    ax.xaxis.label.set_color(_INK)
    ax.yaxis.label.set_color(_INK)
    ax.set_axisbelow(True)
    if grid:
        ax.grid(axis=grid, color=_GRID, linewidth=.7)


def _heading(ax, title, baseline=False):
    if baseline:
        ax.set_title(title, pad=10)
    else:
        ax.set_title(title, pad=10, loc="left", color=_INK, fontweight="bold")


def _limits(values, margin=.12):
    low, high = min(values), max(values)
    extra = margin * (high - low if high > low else max(1, abs(low)))
    return low - extra, high + extra


def _effects(rows):
    """Unpooled large-sample 95% intervals for independent risk differences."""
    _require(1 <= len(rows) <= 10, "Provide 1 to 10 outcomes.")
    _unique(rows, "outcome")
    estimates, widths = [], []
    for row in rows:
        rates = []
        variance = 0
        for arm in ("treated", "control"):
            events, n = row[arm + "_events"], row[arm + "_n"]
            _require(events % 1 == n % 1 == 0 and 5 <= events <= n - 5,
                     f"Use integer counts with at least 5 events and 5 non-events in {arm}.")
            p = events / n
            rates.append(p)
            variance += p * (1 - p) / n
        estimates.append(100 * (rates[0] - rates[1]))
        widths.append(100 * NormalDist().inv_cdf(.975) * sqrt(variance))
    return np.array(estimates), np.array(widths)


def _percentage(value, signed=False):
    """Keep a small nonzero effect or bound distinguishable from zero."""
    sign = "+" if signed and value != 0 else ""
    precision = ".2g" if 0 < abs(value) < .05 else ".1f"
    return format(value, sign + precision)


def _intervals(rows, fig, baseline):
    estimate, width = _effects(rows)
    y = np.arange(len(rows))
    ax = fig.subplots()
    if baseline:
        ax.axvline(0, color="0.4", linestyle="--")
        ax.errorbar(estimate, y, xerr=width, fmt="o", capsize=3)
    else:
        _style(ax, "x")
        ax.tick_params(axis="y", length=0, pad=8)
        ax.axvline(0, color=_GRAY, linestyle="--", lw=1.2)
        ax.errorbar(estimate, y, xerr=width, fmt="D", color=_TEAL, ecolor=_INK,
                    markeredgecolor="white", markersize=8, lw=1.8, capsize=4)
        for j, (point, delta) in enumerate(zip(estimate, width)):
            label = f"{_percentage(point, True)}  [{_percentage(point-delta)}, {_percentage(point+delta)}]"
            ax.text(1.03, j, label,
                    transform=ax.get_yaxis_transform(), color=_INK, va="center")
    ax.set_yticks(y, [r["outcome"] for r in rows])
    ax.set_ylim(len(rows) - .5, -.5)
    ax.set_xlim(_limits(np.r_[estimate - width, estimate + width, 0]))
    ax.set_xlabel("Treated minus control (percentage points)")
    _heading(ax, "Risk differences with 95% confidence intervals", baseline)


def _paired(rows, fig, baseline):
    _unique(rows, "participant")
    pairs = np.array([[r["before_ms"], r["after_ms"]] for r in rows])
    _require(len(rows) >= 2 and (pairs > 0).all(), "Supply at least 2 participants with positive times.")
    ax = fig.subplots()
    if not baseline:
        _style(ax)
    for pair in pairs:
        if baseline:
            ax.plot([0, 1], pair, "o-", color="C0")
        else:
            color, marker = (_ORANGE, "^") if pair[1] > pair[0] else (_TEAL, "o")
            if pair[1] == pair[0]:
                color, marker = _GRAY, "s"
            ax.plot([0, 1], pair, color=color, lw=1.4, marker=marker, ms=6,
                    markeredgecolor="white", markeredgewidth=.7)
    ax.set_xticks([0, 1], ["Before", "After"])
    ax.set_xlim(-.13, 1.13)
    ax.set_ylim(_limits(pairs.ravel()))
    ax.set_ylabel("Reaction time (ms)")
    _heading(ax, f"Reaction times for {len(rows)} participants", baseline)


def _frontier(costs, scores):
    """True for all non-dominated designs, including exact ties."""
    return np.array([
        not np.any((costs <= c) & (scores >= s) & ((costs < c) | (scores > s)))
        for c, s in zip(costs, scores, strict=True)
    ])


def _tradeoff(rows, fig, baseline):
    _unique(rows, "model")
    rows = sorted(rows, key=lambda r: r["energy_mJ"])
    x, y = _column(rows, "energy_mJ"), _column(rows, "accuracy_pct")
    _require(2 <= len(rows) <= 12 and (x > 0).all(), "Provide 2 to 12 models with positive energy.")
    frontier = _frontier(x, y)
    ax = fig.subplots()
    _style(ax, "both")
    ax.plot(x[frontier], y[frontier], "o--", color=_TEAL, ms=8, lw=1.4, label="Pareto frontier")
    if not frontier.all():
        ax.scatter(x[~frontier], y[~frontier], color=_ORANGE, marker="X", s=70, label="Dominated")
    for row, on_frontier in zip(rows, frontier):
        ax.annotate(row["model"], (row["energy_mJ"], row["accuracy_pct"]),
                    xytext=(-6, 7) if on_frontier else (0, -17),
                    ha="center", textcoords="offset points", color=_INK, weight="bold")
    ax.set(xlabel="Energy per prediction (mJ)", ylabel="Accuracy (%)",
           xlim=_limits(x), ylim=_limits(y, .16))
    ax.legend(frameon=False)
    _heading(ax, "Accuracy versus energy per prediction")


def _band(rows, fig, baseline):
    _unique(rows, "trial", "epoch")
    trials = list(_groups(rows, "trial").values())
    epochs = sorted(r["epoch"] for r in trials[0])
    _require(len(trials) >= 2 and len(epochs) >= 2 and all(t >= 0 and t % 1 == 0 for t in epochs),
             "Use at least 2 trials and 2 nonnegative integer epochs per trial.")
    values = []
    for trial in trials:
        trial = sorted(trial, key=lambda r: r["epoch"])
        _require([r["epoch"] for r in trial] == epochs, "Use the same epoch grid for every trial.")
        values.append(_column(trial, "accuracy_pct"))
    mean, sd = np.mean(values, axis=0), np.std(values, axis=0, ddof=1)
    ax = fig.subplots()
    if baseline:
        ax.plot(epochs, mean, label="Mean")
        ax.fill_between(epochs, mean - sd, mean + sd, alpha=.25, label="±1 SD")
    else:
        _style(ax)
        ax.plot(epochs, mean, color=_BLUE, lw=2.2, label="Mean")
        ax.fill_between(epochs, mean - sd, mean + sd, color="#bedbec", label="±1 SD")
        for i, line in enumerate(values):
            ax.plot(epochs, line, lw=.75, color=_GRAY, alpha=.44, zorder=1.5,
                    label="Individual trial" if i == 0 else None)
    ax.set(xlabel="Epoch", ylabel="Accuracy (%)", xlim=(epochs[0], epochs[-1]),
           ylim=_limits(np.r_[np.ravel(values), mean - sd, mean + sd]))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(frameon=baseline, loc="best")
    _heading(ax, f"Learning curves across {len(trials)} trials", baseline)


def _outage(rows, fig, baseline):
    _unique(rows, "hour")
    rows = sorted(rows, key=lambda r: r["hour"])
    t, y = _column(rows, "hour"), _column(rows, "temperature_C")
    _require(len(rows) >= 2 and (t >= 0).all() and (t % 1 == 0).all(),
             "Provide at least two nonnegative integer hours.")
    cuts = np.flatnonzero(np.diff(t) > 1) + 1
    ax = fig.subplots()
    _style(ax)
    for j, i in enumerate(cuts):
        left, right = t[i-1] + .5, t[i] - .5
        ax.axvspan(left, right, color="#f7eadf", lw=0, zorder=0,
                   label="No observation" if j == 0 else None)
    for indices in np.split(np.arange(len(t)), cuts):
        ax.plot(t[indices], y[indices], "o-", color=_BLUE, ms=3.6, lw=1.5)
    if cuts.size:
        ax.legend(frameon=False, loc="upper left")
    ax.set(xlabel="Elapsed time (h)", ylabel="River temperature (°C)",
           xlim=_limits(t, .015), ylim=_limits(y, .2))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=7, steps=[1, 1.2, 2, 3, 6, 10]))
    _heading(ax, "Hourly river temperature")


def _ecdf(rows, fig, baseline):
    _unique(rows, "service", "request")
    services = _groups(rows, "service")
    _require(len(services) == 2 and all(len(g) >= 2 for g in services.values()),
             "Use two services with at least two requests each.")
    latency = _column(rows, "latency_ms")
    _require((latency >= 0).all(), "Latency must be nonnegative.")
    right = max(1., 1.04 * max(latency))
    ax = fig.subplots()
    _style(ax)
    for (name, group), color, ls in zip(services.items(), [_TEAL, _ORANGE], ["-", "--"]):
        x, counts = np.unique(_column(group, "latency_ms"), return_counts=True)
        y = np.cumsum(counts) / len(group)
        ax.step(np.r_[0, x, right], np.r_[0, y, 1], where="post", color=color,
                lw=1.9, ls=ls, label=f"{name} (n = {len(group)})")
    ax.set(xlabel="Request latency (ms)", ylabel="Fraction of requests at or below latency",
           xlim=(0, right), ylim=(-.02, 1.03))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(frameon=False, loc="lower right")
    _heading(ax, "Empirical latency distributions")


def _offsets(y):
    """Spread observations deterministically without altering response values."""
    order = np.argsort(y, kind="stable")
    offsets = np.zeros(len(y))
    offsets[order] = (np.arange(len(y)) * .61803398875 + .5) % 1 - .5
    return offsets


def _box(rows, fig, baseline):
    _unique(rows, "process", "specimen")
    groups = _groups(rows, "process")
    _require(2 <= len(groups) <= 6 and all(len(g) >= 5 for g in groups.values()),
             "Provide 2 to 6 processes with at least 5 specimens each.")
    _require((_column(rows, "thickness_nm") > 0).all(), "Thickness must be positive.")
    ax = fig.subplots()
    _style(ax)
    for i, group in enumerate(groups.values()):
        y = _column(group, "thickness_nm")
        ax.boxplot(y, positions=[i - .12], widths=.26, whis=1.5, showfliers=False,
                   patch_artist=True, boxprops=dict(facecolor="#cbe9e6", edgecolor=_TEAL),
                   medianprops=dict(color=_INK, linewidth=2),
                   whiskerprops=dict(color=_TEAL), capprops=dict(color=_TEAL))
        ax.scatter(i + .16 + .22 * _offsets(y), y, color=_BLUE, s=24,
                   linewidth=.5, edgecolors="white")
    ax.set_xticks(range(len(groups)), [f"{name}\n(n = {len(g)})" for name, g in groups.items()])
    ax.set_xlim(-.5, len(groups) - .5)
    ax.set_ylabel("Film thickness (nm)")
    ax.margins(y=.1)
    _heading(ax, "Film thickness by deposition process")


def _residuals(rows, fig, baseline):
    x, y = _column(rows, "standard_mg_L"), _column(rows, "response_mV")
    _require(len(x) >= 3 and (x >= 0).all() and np.ptp(x) > 0,
             "Use at least 3 observations with varying nonnegative standard concentrations.")
    design = np.column_stack((np.ones_like(x), x))
    beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    _require(rank == 2, "Use sufficiently distinct standard concentrations for a linear fit.")
    fitted = design @ beta
    residual = y - fitted
    ax = fig.subplots()
    _style(ax)
    ax.axhline(0, color=_GRAY, lw=1.2, linestyle="--")
    ax.scatter(fitted, residual, s=40, color=_TEAL, edgecolors="white", lw=.6, zorder=3)
    bound = 1.15 * max(abs(residual)) or 1.0
    ax.set(xlabel="Fitted response (mV)", ylabel="Observed minus fitted (mV)", ylim=(-bound, bound))
    _heading(ax, "Residuals from linear calibration")


def _heatmaps(rows, fig, baseline):
    _unique(rows, "site", "depth_m", "month")
    sites = _groups(rows, "site")
    depths = sorted(set(r["depth_m"] for r in rows))
    _require(len(sites) == 2 and 2 <= len(depths) <= 10 and min(depths) >= 0,
             "Use two sites with 2 to 10 shared nonnegative depths.")
    _require((abs(_column(rows, "anomaly_C")) <= 3).all(), "Supply anomalies within ±3 °C.")
    months = range(1, 13)
    keys = {(d, m) for d in depths for m in months}
    arrays = []
    for site in sites.values():
        values = {(r["depth_m"], r["month"]): r["anomaly_C"] for r in site}
        _require(values.keys() == keys, "Supply months 1 to 12 at every depth for both sites.")
        arrays.append([[values[d, m] for m in months] for d in depths])

    norm = Normalize(-3, 3)
    cmap = colormaps["RdBu_r"].resampled(257) if baseline else LinearSegmentedColormap.from_list(
        "anomaly", ["#164681", "#66add8", "#f8f8f5", "#ed9962", "#9d301c"], N=257
    )
    axes = fig.subplots(2, 1, sharex=True)
    for ax, name, array in zip(axes, sites, arrays, strict=True):
        kwargs = {} if baseline else dict(edgecolors="white", linewidth=.55)
        mesh = ax.pcolormesh(array, norm=norm, cmap=cmap, **kwargs)
        ax.set_yticks(np.arange(len(depths)) + .5, [f"{v:g}" for v in depths])
        ax.invert_yaxis()
        ax.set_ylabel("Depth (m)")
        if not baseline:
            for edge in ax.spines.values():
                edge.set_visible(False)
            ax.tick_params(length=0, colors=_INK)
        _heading(ax, name, baseline)
    axes[-1].set_xticks(np.arange(12) + .5, "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())
    bar = fig.colorbar(mesh, ax=axes, pad=.04, ticks=range(-3, 4))
    bar.set_label("Temperature anomaly (°C)")
    bar.solids.set_rasterized(False)
    if not baseline:
        bar.outline.set_visible(False)


def _kalman(rows, fig, baseline):
    rows = sorted(rows, key=lambda r: r["time_s"])
    t, truth = _column(rows, "time_s"), _column(rows, "truth_m")
    sd = _column(rows, "reported_sd_m")
    _require(len(t) >= 2 and np.array_equal(t, np.arange(len(t))) and (sd > 0).all(),
             "Provide at least two consecutive seconds from 0 and positive reported SDs.")
    top, bottom = fig.subplots(2, 1, sharex=True)
    for ax in [top, bottom]:
        _style(ax)
        ax.set_xlim(-.5, t[-1] + .5)
    top.scatter(t, _column(rows, "gnss_m") - truth, color=_GRAY, s=13, label="GNSS")
    top.fill_between(t, -sd, sd, color="#d2e4f0", label="Reported ±1 SD", step="mid", zorder=0)
    top.axhline(0, color=_GRAY, lw=.8, zorder=.5)
    top.set_ylabel("GNSS error (m)")
    top.legend(frameon=False, ncols=2, loc="upper left")
    bottom.axhline(0, color=_GRAY, lw=.8)
    bottom.plot(t, _column(rows, "fixed_m") - truth, color=_ORANGE, lw=1.4, ls="--", label="Fixed")
    bottom.plot(t, _column(rows, "adaptive_m") - truth, color=_TEAL, lw=1.9, label="Adaptive")
    bottom.set(xlabel="Time (s)", ylabel="Filter error (m)")
    bottom.legend(frameon=False, ncols=2, loc="upper left")
    for ax in (top, bottom):
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + .25 * (hi - lo))
    bottom.xaxis.set_major_locator(MaxNLocator(integer=True))
    _heading(top, "Position errors relative to ground truth")


def _flow(rows, fig, baseline):
    _unique(rows, "stage")
    counts = {row["stage"]: row["count"] for row in rows}
    _require(set(counts) == set(_STAGES), f"Use the five stages {', '.join(_STAGES)}.")
    _require(all(n >= 0 and n % 1 == 0 for n in counts.values()), "Use nonnegative integer counts.")
    start, excluded, tested, failed, final = [counts[name] for name in _STAGES]
    _require(start == tested + excluded and tested == final + failed,
             "Check totals. Collected = Assayed + QC exclusions. Assayed = Analyzed + Assay failures.")
    ax = fig.subplots()
    ax.set_axis_off()
    ax.set(xlim=(0, 10), ylim=(0, 6))
    for x1, y1, x2, y2 in [(2.6, 4.42, 2.6, 3.58), (2.6, 2.42, 2.6, 1.58),
                           (4.5, 5, 6, 5), (4.5, 3, 6, 3)]:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), color=_GRAY, arrowstyle="-|>",
                                     mutation_scale=13, linewidth=1.4, shrinkA=1, shrinkB=2))
    for i, name in enumerate(_STAGES):
        x = 6.0 if i % 2 else .7
        y = 5 - 2 * (i // 2)
        edge, fill, text = (_ORANGE, "#fcf1e9", _INK) if i % 2 else (_TEAL, "#e6f4f2", _INK)
        if i == 4:
            edge, fill, text = _TEAL, _TEAL, "white"
        width = 3.4 if i % 2 else 3.8
        ax.add_patch(FancyBboxPatch((x, y - .58), width, 1.16, boxstyle="round,pad=0,rounding_size=.09",
                                    facecolor=fill, edgecolor=edge, lw=1.2))
        ax.text(x + width / 2, y + .17, name, ha="center", va="center",
                color=text, fontweight="bold", fontsize=11)
        ax.text(x + width / 2, y - .21, f"n = {counts[name]:,.0f}", ha="center", va="center", color=text)
    _heading(ax, "Specimen processing workflow")


def _panels(rows, fig, baseline):
    _unique(rows, "light_umol_m2_s", "plant")
    groups = _groups(rows, "light_umol_m2_s")
    levels = np.array(sorted(groups))
    _require(len(levels) >= 2 and min(levels) >= 0 and all(len(g) >= 2 for g in groups.values()),
             "Provide at least two nonnegative light levels and two plants per level.")
    _require(all(r["biomass_g"] > 0 and r["chlorophyll_mg_g"] > 0 for r in rows),
             "Use positive biomass and chlorophyll measurements.")
    axes = fig.subplots(1, 2)
    spacing = np.min(np.diff(levels))
    margin = max(.13, .32 * spacing / np.ptp(levels))
    for ax, key, title, ylabel, color in [
        (axes[0], "chlorophyll_mg_g", "a   Chlorophyll", "Chlorophyll (mg/g)", _TEAL),
        (axes[1], "biomass_g", "b   Biomass", "Biomass (g)", _ORANGE),
    ]:
        _style(ax)
        means = []
        for level in levels:
            y = _column(groups[level], key)
            means.append(np.mean(y))
            # Alternate offsets in response order, leaving the center for the mean.
            side = np.where(np.argsort(np.argsort(y)) % 2, -1., 1.)
            x = level + spacing * (.16 * side + .14 * _offsets(y))
            ax.scatter(x, y, color="white", edgecolor=color, s=28, lw=1.1,
                       zorder=2.5, label="Plant" if level == levels[0] else None)
        ax.plot(levels, means, "D-", color=color, markeredgecolor="white", ms=7, lw=1.6,
                label="Mean")
        ax.set_ylabel(ylabel)
        ax.set_xlim(_limits(levels, margin))
        if len(levels) <= 6:
            ax.set_xticks(levels)
        ax.margins(y=.12)
        ax.legend(frameon=False, handlelength=1.5, handletextpad=.5)
        _heading(ax, title)
    fig.supxlabel("Light intensity (µmol m⁻² s⁻¹)", fontsize=10, color=_INK)


_DRAW = {
    "intervals": _intervals, "paired": _paired, "tradeoff": _tradeoff,
    "band": _band, "outage": _outage, "ecdf": _ecdf, "box": _box,
    "residuals": _residuals, "heatmaps": _heatmaps, "kalman": _kalman,
    "flow": _flow, "panels": _panels,
}


def draw(case_id, rows, fig, baseline=False):
    """Draw validated, typed rows into an empty Matplotlib Figure."""
    _require(case_id in _DRAW, f"Unknown case {case_id!r}. Choose one of {', '.join(CASES)}.")
    _require(rows, "Provide at least one data row.")
    if baseline:
        _require(case_id in {"intervals", "paired", "band", "heatmaps"},
                 "Baselines are available for intervals, paired, band and heatmaps.")
    if case_id in {"tradeoff", "band"}:
        accuracy = _column(rows, "accuracy_pct")
        _require(((0 <= accuracy) & (accuracy <= 100)).all(), "Use accuracy percentages from 0 to 100.")
    _DRAW[case_id](rows, fig, baseline)
