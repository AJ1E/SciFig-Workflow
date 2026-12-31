#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 27 — 多维状态估计组合图 (Multi-Dimensional State Time Series).

Three vertically stacked panels sharing the time axis: position x (m),
velocity v (m/s) and heading theta (deg).  Ground truth, noisy observations and
KF / EKF / UKF / AKF estimates share one semantic colour + linestyle + marker
code across panels, with a single shared legend on top.  All data in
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
from matplotlib.lines import Line2D  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent
METHODS = ("KF", "EKF", "UKF", "AKF")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="多维状态估计组合图（位置 / 速度 / 航向角，共享时间轴）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def _rmse(est: np.ndarray, truth: np.ndarray) -> float:
    return float(np.sqrt(np.mean((est - truth) ** 2)))


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    data["time_s"] = pd.to_numeric(data["time_s"], errors="raise")
    data = data.sort_values("time_s").reset_index(drop=True)
    for col in data.columns:
        if col != "time_s":
            data[col] = pd.to_numeric(data[col], errors="raise")

    t = data["time_s"].to_numpy(float)
    n = t.size
    markevery = max(3, int(round(n / 10.0)))

    # (title, y-label, suffix, truth/obs column prefixes)
    panels = [
        ("位置 x", "位置 x (m)", "m"),
        ("速度 v", "速度 v (m/s)", "mps"),
        ("航向角 θ", "航向角 θ (°)", "deg"),
    ]
    c_ink = "#2B3440"
    c_mute = "#576373"
    truth_st = get_semantic_style("truth")
    obs_st = get_semantic_style("observation")

    fig, axs = setup_figure(
        3,
        1,
        width_mm=140,
        height_mm=148,
        style=style,
        cjk=True,
        constrained_layout=True,
        sharex=True,
    )
    axs = list(np.atleast_1d(axs))

    rmse: dict[str, dict[str, float]] = {}
    legend_handles: list[Line2D] = []

    for ax, (short, ylabel, suf) in zip(axs, panels):
        color_key = {"m": "x", "mps": "v", "deg": "theta"}[suf]
        truth = data[f"{color_key}_true_{suf}"].to_numpy(float)
        obs = data[f"{color_key}_obs_{suf}"].to_numpy(float)
        est = {m: data[f"{color_key}_{m.lower()}_{suf}"].to_numpy(float) for m in METHODS}

        # Noisy observations underneath.
        ax.scatter(t, obs, s=11, color=obs_st["color"], alpha=obs_st.get("alpha", 0.55), linewidths=0, zorder=1.2)

        # Filter estimates.
        for m in METHODS:
            st = get_semantic_style(m)
            ax.plot(
                t,
                est[m],
                color=st["color"],
                linestyle=st["linestyle"],
                linewidth=st["lw"] - 0.15,
                marker=st["marker"],
                markevery=markevery,
                markersize=3.2,
                markerfacecolor="white",
                markeredgewidth=0.85,
                zorder=3.0,
                alpha=0.96,
            )

        # Ground truth on top.
        ax.plot(t, truth, color=truth_st["color"], linestyle="-", linewidth=truth_st["lw"], zorder=4.6)

        ax.set_ylabel(ylabel, labelpad=5)
        ax.set_xlim(float(t.min()), float(t.max()))
        ax.grid(False, axis="x")
        apply_clean_grid(ax, axis="y", color="#DCE4EB", lw=0.55)
        ax.set_title(short, loc="left", fontsize=8.8, color=c_ink, pad=4)

        rmse[suf] = {m: round(_rmse(est[m], truth), 4) for m in METHODS}

    # Shaded turning / heading-change window on the theta panel.
    ax_theta = axs[2]
    ax_theta.axvspan(10.0, 27.0, color="#09699E", alpha=0.055, linewidth=0, zorder=0.4)
    ax_theta.text(
        10.4,
        float(ax_theta.get_ylim()[1]) - 0.05 * (float(ax_theta.get_ylim()[1]) - float(ax_theta.get_ylim()[0])),
        "转向段（航向先增后减）",
        ha="left",
        va="top",
        fontsize=6.6,
        color=c_mute,
    )

    # Annotation in the position panel: largest observation outlier.
    ax_x = axs[0]
    x_obs = data["x_obs_m"].to_numpy(float)
    x_true = data["x_true_m"].to_numpy(float)
    k_out = int(np.argmax(np.abs(x_obs - x_true)))
    ax_x.annotate(
        "含噪观测最大偏离 %.1f m" % abs(float(x_obs[k_out] - x_true[k_out])),
        xy=(float(t[k_out]), float(x_obs[k_out])),
        xytext=(float(t.min()) + 1.2, float(ax_x.get_ylim()[1]) - 0.10 * (float(ax_x.get_ylim()[1]) - float(ax_x.get_ylim()[0]))),
        ha="left",
        va="top",
        fontsize=6.6,
        color=c_mute,
        arrowprops=dict(arrowstyle="-|>", color=c_mute, lw=0.7, shrinkA=2, shrinkB=3, connectionstyle="arc3,rad=0.2"),
    )

    axs[-1].set_xlabel("时间 t (s)", labelpad=5)
    axs[-1].set_xticks(np.arange(0.0, 36.0, 5.0))

    # ---------------- Shared legend on top ------------------------------------
    obs_handle = Line2D(
        [0],
        [0],
        linestyle="none",
        marker="o",
        markersize=4.6,
        markerfacecolor=obs_st["color"],
        markeredgecolor="none",
        alpha=obs_st.get("alpha", 0.55) + 0.2,
        label="含噪观测",
    )
    truth_handle = Line2D([0], [0], color=truth_st["color"], linestyle="-", linewidth=1.6, label="真实值")
    handles = [truth_handle, obs_handle] + [
        Line2D(
            [0],
            [0],
            color=get_semantic_style(m)["color"],
            linestyle=get_semantic_style(m)["linestyle"],
            linewidth=get_semantic_style(m)["lw"],
            marker=get_semantic_style(m)["marker"],
            markersize=4.2,
            markerfacecolor="white",
            markeredgewidth=0.9,
            label=m,
        )
        for m in METHODS
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=6,
        fontsize=7.1,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        borderpad=0.4,
        columnspacing=1.15,
        handlelength=2.2,
        handletextpad=0.45,
    )

    add_panel_labels(axs, style="lowercase_bold", x=-0.108, y=1.012, fontsize=9.5)

    extra = {
        "template_id": "27_multidim_states",
        "synthetic_data": True,
        "data_note": "Synthetic simulated multi-dimensional state and filter estimates for template demonstration only.",
        "n_samples": int(n),
        "rmse": {suf: rmse[suf] for suf in ("m", "mps", "deg")},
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
    fig, extra = build_figure(df, style=args.style)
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
    print(f"[27_multidim_states] rows={len(df)} -> {out_stem}")
    for suf, rec in extra["rmse"].items():
        print(f"  RMSE[{suf}]: " + ", ".join(f"{k}={v:.3f}" for k, v in rec.items()))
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
