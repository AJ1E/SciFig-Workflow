"""Control-theory visualization wrappers around ``python-control`` + SciFig tokens.

Wraps ``control.tf``, ``control.ss``, ``control.frequency_response``,
``control.margin``, and ``control.step_response`` cleanly so Bode plots,
Nyquist diagrams, state-space phase portraits, and controller step comparisons
automatically inherit SciFig Classic typography, SciFig palettes, and
clean axis styling.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Sequence

import control
import numpy as np

from ..colors import get_palette
from ..layout import add_zero_line, apply_clean_grid
from ..tokens import apply_design_tokens

__all__ = [
    "compute_bode_nyquist",
    "plot_bode",
    "plot_nyquist",
    "plot_phase_portrait",
    "plot_step_responses",
]


def compute_bode_nyquist(
    sys: Any,
    omega: Optional[np.ndarray] = None,
) -> dict[str, Any]:
    """Evaluate frequency response, Bode dB/deg curves, Nyquist locus, and margins."""
    w = (
        np.logspace(-2, 2, 500)
        if omega is None
        else np.asarray(omega, dtype=float)
    )
    resp = control.frequency_response(sys, omega=w)
    mag = np.asarray(resp.magnitude, dtype=float).ravel()
    phase_rad = np.unwrap(np.asarray(resp.phase, dtype=float).ravel())
    phase_deg = np.degrees(phase_rad)
    # Shift unwrapped phase so low-frequency branch stays near (-360, 180]
    while phase_deg[0] > 180.0:
        phase_deg -= 360.0
    while phase_deg[0] < -360.0:
        phase_deg += 360.0

    mag_db = 20.0 * np.log10(np.maximum(mag, 1e-15))
    cplx = np.asarray(resp.complex, dtype=complex).ravel()

    gm, pm, wcg, wcp = control.margin(sys)
    gm_f = float(gm) if np.isfinite(gm) and gm > 0 else float("inf")
    gm_db = float(20.0 * np.log10(gm_f)) if np.isfinite(gm_f) else float("inf")
    pm_f = float(pm) if np.isfinite(pm) else float("nan")
    wcg_f = float(wcg) if np.isfinite(wcg) else float("nan")
    wcp_f = float(wcp) if np.isfinite(wcp) else float("nan")

    return {
        "omega": w,
        "magnitude": mag,
        "mag_db": mag_db,
        "phase_deg": phase_deg,
        "real": cplx.real,
        "imag": cplx.imag,
        "gm": gm_f,
        "gm_db": gm_db,
        "pm_deg": pm_f,
        "wcg": wcg_f,
        "wcp": wcp_f,
    }


def plot_bode(
    ax_mag: Any,
    ax_phase: Any,
    systems: dict[str, Any],
    omega: Optional[np.ndarray] = None,
    annotate_system: Optional[str] = None,
    colors: Optional[dict[str, str]] = None,
    linestyles: Optional[dict[str, Any]] = None,
    venue: Optional[str] = None,
    use_chinese: bool = False,
) -> dict[str, dict[str, Any]]:
    """Plot shared-log-frequency Bode magnitude & phase with margin callouts."""
    if venue is not None:
        apply_design_tokens(venue=venue)

    palette = get_palette("scifig_v1", kind="categorical")
    default_ls = ["-", "--", "-.", ":"]
    results: dict[str, dict[str, Any]] = {}

    ax_mag.axhline(0.0, color="#6B7280", lw=0.8, ls=":", zorder=1.2)
    ax_phase.axhline(-180.0, color="#6B7280", lw=0.8, ls=":", zorder=1.2)

    names = list(systems.keys())
    focus_name = annotate_system if annotate_system in systems else (names[0] if names else None)

    for idx, (name, sys) in enumerate(systems.items()):
        data = compute_bode_nyquist(sys, omega=omega)
        results[name] = data
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ls = (linestyles or {}).get(name, default_ls[idx % len(default_ls)])
        lw = 1.45 if name == focus_name else 1.15

        ax_mag.semilogx(data["omega"], data["mag_db"], color=c, ls=ls, lw=lw, label=name, zorder=3.0)
        ax_phase.semilogx(data["omega"], data["phase_deg"], color=c, ls=ls, lw=lw, label=name, zorder=3.0)

        if name == focus_name:
            # Gain crossover (0 dB) -> Phase margin callout
            if np.isfinite(data["wcp"]) and np.isfinite(data["pm_deg"]):
                wcp = data["wcp"]
                ph_at_wcp = -180.0 + data["pm_deg"]
                ax_mag.axvline(wcp, color=c, lw=0.7, ls=":", alpha=0.65, zorder=1.5)
                ax_phase.axvline(wcp, color=c, lw=0.7, ls=":", alpha=0.65, zorder=1.5)
                ax_mag.scatter([wcp], [0.0], s=22, color=c, edgecolors="white", lw=0.6, zorder=4.5)
                ax_phase.scatter([wcp], [ph_at_wcp], s=22, color=c, edgecolors="white", lw=0.6, zorder=4.5)
                ax_phase.annotate(
                    "",
                    xy=(wcp, ph_at_wcp),
                    xytext=(wcp, -180.0),
                    arrowprops=dict(arrowstyle="<->", color=c, lw=1.0),
                    zorder=4.8,
                )
                pm_txt = f"PM = {data['pm_deg']:.1f}°"
                ax_phase.text(
                    wcp * 1.18,
                    0.5 * (-180.0 + ph_at_wcp),
                    pm_txt,
                    ha="left",
                    va="center",
                    fontsize=6.8,
                    color=c,
                    fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.20", facecolor="white", edgecolor="#D1D5DB", alpha=0.92),
                    zorder=5.2,
                )

            # Phase crossover (-180 deg) -> Gain margin callout
            if np.isfinite(data["wcg"]) and np.isfinite(data["gm_db"]):
                wcg = data["wcg"]
                mag_at_wcg = -data["gm_db"]
                ax_mag.axvline(wcg, color="#B91C1C", lw=0.7, ls=":", alpha=0.65, zorder=1.5)
                ax_phase.axvline(wcg, color="#B91C1C", lw=0.7, ls=":", alpha=0.65, zorder=1.5)
                ax_mag.scatter([wcg], [mag_at_wcg], s=22, color="#B91C1C", edgecolors="white", lw=0.6, zorder=4.5)
                ax_phase.scatter([wcg], [-180.0], s=22, color="#B91C1C", edgecolors="white", lw=0.6, zorder=4.5)
                ax_mag.annotate(
                    "",
                    xy=(wcg, 0.0),
                    xytext=(wcg, mag_at_wcg),
                    arrowprops=dict(arrowstyle="<->", color="#B91C1C", lw=1.0),
                    zorder=4.8,
                )
                gm_txt = f"GM = {data['gm_db']:.1f} dB"
                ax_mag.text(
                    wcg * 1.18,
                    0.5 * mag_at_wcg,
                    gm_txt,
                    ha="left",
                    va="center",
                    fontsize=6.8,
                    color="#B91C1C",
                    fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.20", facecolor="white", edgecolor="#F3C6C6", alpha=0.92),
                    zorder=5.2,
                )

    for ax in (ax_mag, ax_phase):
        apply_clean_grid(ax, axis="both", color="#E5E7EB", lw=0.45)

    ax_mag.tick_params(axis="x", labelbottom=False)
    ax_mag.set_ylabel("幅值 (dB)" if use_chinese else "Magnitude (dB)")
    ax_phase.set_ylabel("相位 (°)" if use_chinese else "Phase (deg)")
    ax_phase.set_xlabel("角频率 ω (rad/s)" if use_chinese else "Frequency ω (rad/s)")
    return results


def plot_nyquist(
    ax: Any,
    systems: dict[str, Any],
    omega: Optional[np.ndarray] = None,
    show_unit_circle: bool = True,
    show_mirror: bool = True,
    colors: Optional[dict[str, str]] = None,
    linestyles: Optional[dict[str, Any]] = None,
    use_chinese: bool = False,
) -> dict[str, dict[str, float]]:
    """Plot Nyquist diagram with unit circle, critical point (-1, 0), and margins."""
    palette = get_palette("scifig_v1", kind="categorical")
    default_ls = ["-", "--", "-.", ":"]

    add_zero_line(ax, orientation="h", color="#CBD5E1", lw=0.7)
    add_zero_line(ax, orientation="v", color="#CBD5E1", lw=0.7)

    if show_unit_circle:
        th = np.linspace(0.0, 2.0 * np.pi, 240)
        uc_lbl = "单位圆 |G(jω)| = 1" if use_chinese else "Unit circle |G(jω)| = 1"
        ax.plot(np.cos(th), np.sin(th), color="#94A3B8", lw=0.85, ls=":", zorder=1.2, label=uc_lbl)

    crit_lbl = "临界点 (-1, 0)" if use_chinese else "Critical point (-1, 0)"
    ax.scatter([-1.0], [0.0], marker="x", s=42, color="#B91C1C", linewidths=1.5, zorder=5.0, label=crit_lbl)

    summary: dict[str, dict[str, float]] = {}
    for idx, (name, sys) in enumerate(systems.items()):
        data = compute_bode_nyquist(sys, omega=omega)
        re, im = data["real"], data["imag"]
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ls = (linestyles or {}).get(name, default_ls[idx % len(default_ls)])
        ax.plot(re, im, color=c, ls=ls, lw=1.35, zorder=3.2, label=name)
        if show_mirror:
            ax.plot(re, -im, color=c, ls=ls, lw=0.85, alpha=0.40, zorder=2.4)

        # Sensitivity margin = min distance to (-1, 0)
        dists = np.hypot(re + 1.0, im)
        min_d = float(np.min(dists))
        summary[name] = {
            "gm_db": round(data["gm_db"], 3) if np.isfinite(data["gm_db"]) else float("inf"),
            "pm_deg": round(data["pm_deg"], 3) if np.isfinite(data["pm_deg"]) else float("nan"),
            "min_dist_to_crit": round(min_d, 4),
        }

    ax.set_aspect("equal", adjustable="box")
    apply_clean_grid(ax, axis="both", color="#E5E7EB", lw=0.45)
    ax.set_xlabel("实部 Re[G(jω)]" if use_chinese else "Real Re[G(jω)]")
    ax.set_ylabel("虚部 Im[G(jω)]" if use_chinese else "Imaginary Im[G(jω)]")
    return summary


def plot_phase_portrait(
    ax: Any,
    rhs: Callable[[np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]],
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    grid_n: int = 22,
    trajectories: Optional[list[dict[str, Any]]] = None,
    equilibria: Optional[list[dict[str, Any]]] = None,
    separatrix: Optional[tuple[np.ndarray, np.ndarray]] = None,
    separatrix_label: str = "Separatrix / Limit Cycle",
    stream_color: str = "#CBD5E1",
) -> None:
    """Plot a 2D state-space phase portrait with vector field, equilibria, and orbits."""
    xs = np.linspace(float(xlim[0]), float(xlim[1]), int(grid_n))
    ys = np.linspace(float(ylim[0]), float(ylim[1]), int(grid_n))
    X, Y = np.meshgrid(xs, ys)
    U, V = rhs(X, Y)
    speed = np.hypot(U, V)
    U_n = U / np.maximum(speed, 1e-9)
    V_n = V / np.maximum(speed, 1e-9)

    ax.streamplot(
        xs, ys, U, V,
        color=stream_color,
        linewidth=0.75,
        density=1.15,
        arrowsize=0.75,
        zorder=1.0,
    )
    ax.quiver(
        X[::2, ::2], Y[::2, ::2], U_n[::2, ::2], V_n[::2, ::2],
        color="#94A3B8", alpha=0.45, scale=28, width=0.003, zorder=1.2,
    )

    if separatrix is not None:
        sx, sy = separatrix
        ax.plot(sx, sy, color="#B91C1C", lw=1.2, ls="--", zorder=2.6, label=separatrix_label)

    palette = get_palette("scifig_v1", kind="categorical")
    for idx, tr in enumerate(trajectories or []):
        tx = np.asarray(tr["x"], dtype=float)
        ty = np.asarray(tr["y"], dtype=float)
        c = tr.get("color", palette[idx % len(palette)])
        ls = tr.get("ls", "-")
        ax.plot(tx, ty, color=c, ls=ls, lw=1.35, label=tr.get("label"), zorder=3.2)
        ax.scatter([tx[0]], [ty[0]], s=18, color=c, edgecolors="white", lw=0.5, zorder=4.0)

    for eq in equilibria or []:
        ex, ey = float(eq["x"]), float(eq["y"])
        kind = str(eq.get("kind", "stable")).lower()
        if kind == "stable":
            ax.scatter([ex], [ey], s=42, color="#1B8A6B", edgecolors="white", lw=0.8, zorder=5.0, label=eq.get("label"))
        elif kind == "saddle":
            ax.scatter([ex], [ey], s=46, marker="D", color="white", edgecolors="#B91C1C", lw=1.3, zorder=5.0, label=eq.get("label"))
        else:
            ax.scatter([ex], [ey], s=42, color="white", edgecolors="#C85A17", lw=1.3, zorder=5.0, label=eq.get("label"))

    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    apply_clean_grid(ax, axis="both", color="#E5E7EB", lw=0.45)


def plot_step_responses(
    ax: Any,
    curves: dict[str, tuple[Sequence[float], Sequence[float]]],
    reference: float = 1.0,
    settling_band_pct: float = 2.0,
    colors: Optional[dict[str, str]] = None,
    linestyles: Optional[dict[str, Any]] = None,
    use_chinese: bool = False,
) -> dict[str, dict[str, float]]:
    """Plot step-response comparisons with ±2% settling band and metrics."""
    palette = get_palette("scifig_v1", kind="categorical")
    default_ls = ["-", "--", "-.", ":"]
    ref = float(reference)
    band = abs(ref) * float(settling_band_pct) / 100.0

    band_lbl = (
        f"±{settling_band_pct:g}% 调节带" if use_chinese else f"±{settling_band_pct:g}% settling band"
    )
    ax.axhspan(ref - band, ref + band, color="#1B8A6B", alpha=0.10, lw=0, zorder=0.8, label=band_lbl)
    ax.axhline(ref, color="#4B5563", lw=0.85, ls=":", zorder=1.4)

    metrics: dict[str, dict[str, float]] = {}
    for idx, (name, (t_seq, y_seq)) in enumerate(curves.items()):
        t = np.asarray(t_seq, dtype=float)
        y = np.asarray(y_seq, dtype=float)
        c = (colors or {}).get(name, palette[idx % len(palette)])
        ls = (linestyles or {}).get(name, default_ls[idx % len(default_ls)])
        ax.plot(t, y, color=c, ls=ls, lw=1.35, label=name, zorder=3.0)

        peak = float(np.max(y))
        overshoot_pct = max(0.0, (peak - ref) / max(abs(ref), 1e-12) * 100.0)
        outside = np.flatnonzero(np.abs(y - ref) > band)
        ts = float(t[outside[-1] + 1]) if (outside.size > 0 and outside[-1] + 1 < t.size) else float(t[-1])
        metrics[name] = {
            "overshoot_pct": round(overshoot_pct, 2),
            "settling_time_s": round(ts, 3),
            "steady_state": round(float(y[-1]), 4),
        }

    apply_clean_grid(ax, axis="y", color="#E2E8F0", lw=0.45)
    ax.grid(False, axis="x")
    return metrics
