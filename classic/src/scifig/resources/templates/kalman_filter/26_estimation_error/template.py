#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 26 — 状态估计误差与 ±3σ 包络 (Estimation Error with +/-3 sigma Envelope).

Posterior position error e_k together with the model covariance envelope
±3*sqrt(P_kk); the non-stationary measurement-noise spike regime is shaded and
error excursions beyond the ±3σ bounds are highlighted.  All data in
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

from scifig import (  # noqa: E402
    add_panel_labels,
    add_zero_line,
    apply_clean_grid,
    export_figure,
    get_palette,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="状态估计误差与 ±3σ 模型协方差包络")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    for col in ("time_s", "error_m", "sigma_m", "spike_flag"):
        data[col] = pd.to_numeric(data[col], errors="raise")
    data = data.sort_values("time_s").reset_index(drop=True)

    t = data["time_s"].to_numpy(float)
    err = data["error_m"].to_numpy(float)
    sigma = data["sigma_m"].to_numpy(float)
    spike = data["spike_flag"].to_numpy(int) == 1
    env = 3.0 * sigma
    exceed = np.abs(err) > env
    coverage = float(np.mean(~exceed) * 100.0)
    rmse = float(np.sqrt(np.mean(err**2)))
    max_ratio = float(np.max(np.abs(err) / sigma))

    colors = get_palette("scifig_v1", kind="categorical")
    c_env = colors[0]
    c_err = get_semantic_style("AKF")["color"]
    c_spike = colors[1]
    c_ink = "#2B3440"
    c_mute = "#576373"

    fig, ax = setup_figure(1, 1, width_mm=140, height_mm=76, style=style, cjk=True, constrained_layout=True)

    # Shaded non-stationary measurement-noise regime(s).
    if np.any(spike):
        edges = np.flatnonzero(np.diff(np.concatenate([[0], spike.astype(int), [0]])))
        for i in range(0, len(edges), 2):
            ax.axvspan(t[edges[i]], t[edges[i + 1] - 1], color=c_spike, alpha=0.08, linewidth=0, zorder=0.5)
        ax.plot([], [], color=c_spike, alpha=0.28, linewidth=6, solid_capstyle="butt", label="噪声突增区间")

    # Model covariance envelope ±3√P.
    ax.fill_between(t, -env, env, color=c_env, alpha=0.16, linewidth=0, zorder=1.0, label="±3√P 包络")
    ax.plot(t, env, color=c_env, linewidth=0.85, linestyle=(0, (4.0, 2.6)), alpha=0.95, zorder=2.0)
    ax.plot(t, -env, color=c_env, linewidth=0.85, linestyle=(0, (4.0, 2.6)), alpha=0.95, zorder=2.0)

    add_zero_line(ax, orientation="h", color="#7C8A99", lw=0.7)

    # Error curve and out-of-bound markers.
    ax.plot(t, err, color=c_err, linewidth=1.25, zorder=4.0, label="估计误差 eₖ")
    ax.scatter(t[exceed], err[exceed], s=30, facecolors="none", edgecolors=c_err, linewidths=1.1, zorder=5.0, label="越界点 |eₖ| > 3σₖ")

    # Layout limits with breathing room for annotations.
    ymax = float(max(np.abs(err).max(), env.max()))
    ylim = (-ymax - 0.55, ymax + 0.55)
    ax.set_ylim(*ylim)
    ax.set_xlim(float(t.min()), float(t.max()))
    ax.set_xlabel("时间 t (s)", labelpad=5)
    ax.set_ylabel("位置估计误差 eₖ = x̂ₖ − xₖ (m)", labelpad=5)
    ax.grid(False, axis="x")
    apply_clean_grid(ax, axis="y", color="#DCE4EB", lw=0.55)

    # Statistics box (top-left) computed directly from the plotted data.
    stats_txt = f"±3σ 覆盖率：{coverage:.1f}%\n最大 |eₖ|/σₖ：{max_ratio:.2f}\nRMSE：{rmse:.3f} m"
    ax.text(
        0.012,
        0.975,
        stats_txt,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=7.1,
        color=c_ink,
        linespacing=1.35,
        bbox=dict(boxstyle="round,pad=0.38", facecolor="white", edgecolor="#D5DCE3", alpha=0.94),
        zorder=7,
    )

    # Spike regime label near the top of the shaded band.
    if np.any(spike):
        idx = np.flatnonzero(spike)
        x_mid = 0.5 * (t[idx[0]] + t[idx[-1]])
        ax.text(
            x_mid,
            ylim[1] - 0.06 * (ylim[1] - ylim[0]),
            "非平稳噪声突增期\nσ: 1.0 → 2.5 m",
            ha="center",
            va="top",
            fontsize=6.9,
            color="#9C4310",
            linespacing=1.15,
            zorder=7,
        )

    # Annotate the largest excursion if it lies outside the envelope.
    if np.any(exceed):
        k = int(np.argmax(np.where(exceed, np.abs(err) / sigma, -np.inf)))
        text_x = min(t[k] + 2.0, t.max() - 10.0)
        text_y = float(ylim[0] + 0.14 * (ylim[1] - ylim[0]))
        ax.annotate(
            "噪声突增期短暂越界\n（模型协方差未覆盖）",
            xy=(t[k], err[k]),
            xytext=(text_x, text_y),
            ha="left",
            va="center",
            fontsize=6.8,
            color=c_err,
            arrowprops=dict(arrowstyle="-|>", color=c_err, lw=0.8, shrinkA=2, shrinkB=3.5, connectionstyle="arc3,rad=0.22"),
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#E8CBD6", alpha=0.9),
            zorder=8,
        )

    leg = ax.legend(
        loc="lower left",
        ncol=2,
        fontsize=6.8,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.42,
        columnspacing=0.9,
        handlelength=1.8,
        handletextpad=0.45,
        labelspacing=0.35,
        borderaxespad=0.35,
    )
    leg.set_zorder(10)

    add_panel_labels(ax, style="lowercase_bold", x=-0.10, y=1.015, fontsize=9.5)

    extra = {
        "template_id": "26_estimation_error",
        "synthetic_data": True,
        "data_note": "Synthetic simulated Kalman-filter error series with a measurement-noise spike for template demonstration only.",
        "n_samples": int(len(data)),
        "coverage_3sigma_pct": round(coverage, 3),
        "exceed_count": int(exceed.sum()),
        "max_abs_error_over_sigma": round(max_ratio, 3),
        "rmse_m": round(rmse, 4),
        "spike_window_s": [float(t[spike][0]), float(t[spike][-1])] if np.any(spike) else None,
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
    print(f"[26_estimation_error] rows={len(df)} -> {out_stem}")
    print(f"  coverage(±3σ)={extra['coverage_3sigma_pct']:.2f}%  exceed={extra['exceed_count']}  RMSE={extra['rmse_m']:.3f} m")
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
