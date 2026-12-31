#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 25 — 状态估计轨迹对比 (2D State Estimation Trajectory).

Equal-aspect 2D trajectory: ground truth, noisy observations and KF / EKF /
UKF / AKF estimates encoded with SciFig semantic styles, plus a zoomed inset
around the sharp turn where measurement noise spikes.  All data in
``sample_data.csv`` are SYNTHETIC SIMULATED DATA.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FixedLocator, MaxNLocator, NullLocator  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent
METHODS = ("KF", "EKF", "UKF", "AKF")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="二维状态估计轨迹对比（等比例坐标 + 局部放大）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--zoom-start", type=float, default=27.0, help="放大窗口起始时间 (s)")
    parser.add_argument("--zoom-end", type=float, default=34.5, help="放大窗口结束时间 (s)")
    return parser.parse_args(argv)


def _draw_curves(ax, t, tr, ob, est, label_override=None, lw_scale=1.0, markevery=55, ms=3.0, obs_size=5.0):
    obs_st = get_semantic_style("observation")
    truth_st = get_semantic_style("truth")
    ax.scatter(ob[:, 0], ob[:, 1], s=obs_size, color=obs_st["color"], alpha=obs_st.get("alpha", 0.55), linewidths=0, label=label_override.get("observation", "含噪观测"), zorder=1.2)
    for name in METHODS:
        st = get_semantic_style(name)
        arr = est[name]
        ax.plot(
            arr[:, 0],
            arr[:, 1],
            color=st["color"],
            linestyle=st["linestyle"],
            linewidth=st["lw"] * lw_scale,
            marker=st["marker"],
            markevery=markevery,
            markersize=ms,
            markerfacecolor="white",
            markeredgewidth=0.85,
            label=st["label"],
            zorder=3.0,
            alpha=0.96,
        )
    ax.plot(tr[:, 0], tr[:, 1], color=truth_st["color"], linestyle=truth_st["linestyle"], linewidth=truth_st["lw"] * lw_scale, label=label_override.get("truth", "真实轨迹"), zorder=4.5)


def _tick_chars(lo: float, hi: float, span: float) -> int:
    """Conservative upper bound on the character count of plain ``%g`` tick labels."""
    int_digits = len(str(int(max(abs(lo), abs(hi), 1.0))))
    if span >= 10.0:
        return int_digits
    decimals = int(np.ceil(-np.log10(max(span, 1e-12)))) + 1
    return int_digits + 1 + decimals


def _nice_ticks(lo: float, hi: float, max_ticks: int) -> list[float]:
    """Densest 1-2-2.5-5 nice ticks inside [lo, hi] using at most *max_ticks* labels.

    When even two labels cannot fit, a single mid-range tick is returned so that
    very narrow insets never produce overlapping tick text.
    """
    span = hi - lo
    if not np.isfinite(span) or span <= 0 or max_ticks < 1:
        return [float(lo)]
    base = 10.0 ** np.floor(np.log10(span))
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0, 200.0, 250.0, 500.0, 1000.0):
        step = mult * base
        first = float(np.ceil(lo / step - 1e-9) * step)
        if first > hi + 1e-9:
            continue
        n = int(np.floor((hi - first) / step + 1e-9)) + 1
        if 1 <= n <= max_ticks:
            if n == 1:
                return [float(round((lo + hi) / 2.0, 6))]
            return [float(round(first + i * step, 10)) for i in range(n)]
    return [float(round((lo + hi) / 2.0, 6))]


def build_figure(df: pd.DataFrame, style: str = "chinese_academic", zoom_start: float = 27.0, zoom_end: float = 34.5):
    data = df.copy()
    data["time_s"] = pd.to_numeric(data["time_s"], errors="raise")
    data = data.sort_values("time_s").reset_index(drop=True)
    for col in data.columns:
        if col != "time_s":
            data[col] = pd.to_numeric(data[col], errors="raise")

    t = data["time_s"].to_numpy(float)
    truth = data[["x_true", "y_true"]].to_numpy(float)
    obs = data[["x_obs", "y_obs"]].to_numpy(float)
    est = {m: data[[f"x_{m.lower()}", f"y_{m.lower()}"]].to_numpy(float) for m in METHODS}

    c_ink = "#2B3440"
    c_mute = "#576373"
    # The y upper limit carries extra head-room so that the zoom inset at the
    # top-left sits entirely above the data and clear of the main axis labels.
    fig, ax = setup_figure(1, 1, width_mm=136, height_mm=124, style=style, cjk=True, constrained_layout=True)
    ax.set_aspect("equal", adjustable="box")

    xlim = (float(truth[:, 0].min()) - 12.0, float(truth[:, 0].max()) + 14.0)
    ylim = (float(truth[:, 1].min()) - 14.0, float(truth[:, 1].max()) + 50.0)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)

    _draw_curves(ax, t, truth, obs, est, label_override={"truth": "真实轨迹", "observation": "含噪观测"}, lw_scale=0.95, markevery=52, ms=3.1, obs_size=5.0)

    ax.set_xlabel("x (m)", labelpad=4)
    ax.set_ylabel("y (m)", labelpad=4)
    xticks = np.arange(0.0, 301.0, 50.0)
    ax.set_xticks(xticks)
    ax.xaxis.set_minor_locator(MaxNLocator(2))
    ax.tick_params(which="minor", length=0)
    ax.grid(False, axis="x")
    ax.grid(False, axis="y")
    ax.grid(True, which="major", color="#E3E9EF", linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)

    # ---------------- Zoomed inset around the noisy second turn ---------------
    zmask = (t >= zoom_start) & (t <= zoom_end)
    if zmask.sum() < 5:
        zmask = np.zeros_like(t, dtype=bool)
        zmask[int(0.6 * len(t)) : int(0.85 * len(t))] = True
    zt, ztr, zob = t[zmask], truth[zmask], obs[zmask]
    zest = {m: est[m][zmask] for m in METHODS}
    bx0 = float(ztr[:, 0].min()) - 8.0
    bx1 = float(ztr[:, 0].max()) + 7.0
    by0 = float(ztr[:, 1].min()) - 4.5
    by1 = float(ztr[:, 1].max()) + 5.0

    ax_w, ax_h = xlim[1] - xlim[0], ylim[1] - ylim[0]
    r_main = ax_w / ax_h
    r_ins = (bx1 - bx0) / (by1 - by0)
    wx = 0.40
    wy = float(np.clip(wx * r_main / r_ins, 0.10, 0.36))

    axins = ax.inset_axes([0.085, 0.965 - wy, wx, wy], zorder=7)
    axins.set_facecolor("#F7F9FC")
    _draw_curves(axins, zt, ztr, zob, zest, label_override={}, lw_scale=0.80, markevery=6, ms=2.7, obs_size=5.5)
    axins.set_xlim(bx0, bx1)
    axins.set_ylim(by0, by1)
    axins.set_aspect("equal", adjustable="box")
    for side in ("top", "right", "left"):
        axins.spines[side].set_visible(True)
        axins.spines[side].set_color("#B8C4CF")
        axins.spines[side].set_linewidth(0.55)
    axins.spines["bottom"].set_linewidth(0.55)
    axins.tick_params(axis="both", which="major", labelsize=5.9, length=2.0, width=0.5, pad=1.5)
    # In-view tick lists only: the default locator would also create (hidden)
    # tick labels just outside the zoom window.  Final tick density is chosen
    # after layout from the measured inset size (see below) so that custom,
    # narrow zoom windows never collide tick labels.
    axins.xaxis.set_major_locator(FixedLocator([bx0, bx1]))
    axins.yaxis.set_major_locator(FixedLocator([by0, by1]))
    axins.xaxis.set_minor_locator(NullLocator())
    axins.yaxis.set_minor_locator(NullLocator())
    axins.grid(True, color="#E3E9EF", linewidth=0.4, zorder=0)
    axins.set_axisbelow(True)
    axins.set_xlabel("x (m)", fontsize=6.3, labelpad=1)
    axins.set_ylabel("y (m)", fontsize=6.3, labelpad=1)
    inset_title = axins.text(
        0.025,
        0.965,
        "转向区局部放大",
        transform=axins.transAxes,
        ha="left",
        va="top",
        fontsize=6.3,
        color=c_ink,
        bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="none", alpha=0.82),
        zorder=9,
    )
    ax.indicate_inset_zoom(axins, edgecolor=c_mute, alpha=0.55, linewidth=0.7)

    # Annotation in the empty lower-right pocket between the path and legend.
    # The arrow is anchored to the sample's noise-burst window (t = 27-35 s),
    # so changing the zoom window does not detach the note from the burst.
    burst = (t >= 27.0) & (t <= 35.0)
    if burst.sum() < 3:
        burst = zmask
    ax.annotate(
        "第二转向 + 观测噪声突增\n(t = 27–35 s)",
        xy=(float(truth[burst, 0].max()) + 6.0, float(truth[burst, 1].min()) - 1.0),
        xytext=(196.0, 152.0),
        ha="left",
        va="center",
        fontsize=6.9,
        color=c_mute,
        arrowprops=dict(arrowstyle="-|>", color=c_mute, lw=0.75, shrinkA=3, shrinkB=3, connectionstyle="arc3,rad=-0.22"),
        zorder=8,
    )

    leg = ax.legend(
        loc="lower right",
        ncol=2,
        fontsize=6.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        borderpad=0.45,
        columnspacing=1.0,
        handlelength=2.1,
        handletextpad=0.45,
        labelspacing=0.35,
        borderaxespad=0.4,
    )
    leg.set_zorder(12)
    add_panel_labels(ax, style="lowercase_bold", x=-0.105, y=1.012, fontsize=9.5)

    # ---- Adaptive inset ticks / title based on the final laid-out inset size ----
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ins_bbox = axins.get_window_extent(renderer)
    ins_w_pt = ins_bbox.width / fig.dpi * 72.0
    ins_h_pt = ins_bbox.height / fig.dpi * 72.0
    fs_tick = 5.9
    x_chars = _tick_chars(bx0, bx1, bx1 - bx0)
    x_label_pt = 0.61 * fs_tick * x_chars
    y_label_pt = 1.22 * fs_tick
    gap_pt = 2.0
    max_xt = int(np.floor((ins_w_pt + gap_pt) / (x_label_pt + gap_pt)))
    max_yt = int(np.floor((ins_h_pt + gap_pt) / (y_label_pt + gap_pt)))
    zx_ticks = _nice_ticks(bx0, bx1, int(np.clip(max_xt, 1, 5)))
    zy_ticks = _nice_ticks(by0, by1, int(np.clip(max_yt, 1, 5)))
    axins.xaxis.set_major_locator(FixedLocator(zx_ticks))
    axins.yaxis.set_major_locator(FixedLocator(zy_ticks))
    # Shrink the inset title if the inset box is narrower than the title text.
    title_fs = float(np.clip(ins_w_pt / (len("转向区局部放大") * 1.08), 4.8, 6.3))
    inset_title.set_fontsize(round(title_fs, 2))

    extra = {
        "template_id": "25_state_trajectory",
        "synthetic_data": True,
        "data_note": "Synthetic simulated 2D target trajectory and filters for template demonstration only.",
        "n_samples": int(len(data)),
        "aspect": "equal (1:1)",
        "zoom_window_s": [float(zoom_start), float(zoom_end)],
        "zoom_xlim": [round(bx0, 2), round(bx1, 2)],
        "zoom_ylim": [round(by0, 2), round(by1, 2)],
        "rmse_m": {
            m: round(float(np.sqrt(np.mean(np.sum((est[m] - truth) ** 2, axis=1)))), 4) for m in METHODS
        },
    }
    return fig, extra


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_path = Path(args.data).expanduser().resolve()
    out_stem = Path(args.out).expanduser()
    if not out_stem.is_absolute():
        out_stem = (Path.cwd() / out_stem).resolve()
    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    if not data_path.is_file():
        raise FileNotFoundError(f"输入数据不存在: {data_path}")

    df = pd.read_csv(data_path, encoding="utf-8")
    fig, extra = build_figure(df, style=args.style, zoom_start=args.zoom_start, zoom_end=args.zoom_end)
    result = export_figure(
        fig,
        out_stem,
        formats=formats,
        dpi=args.dpi,
        data_files=[data_path],
        script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta=extra,
    )
    print(f"[25_state_trajectory] rows={len(df)} -> {out_stem}")
    print("  RMSE (m): " + ", ".join(f"{k}={v:.3f}" for k, v in extra["rmse_m"].items()))
    for fmt, p in result["outputs"].items():
        print(f"  {fmt}: {p}")
    print(f"  meta: {result['meta_path']}")
    if result["warnings"]:
        print(f"  layout warnings: {len(result['warnings'])}")
        for w in result["warnings"]:
            print("   -", w.get("message"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
