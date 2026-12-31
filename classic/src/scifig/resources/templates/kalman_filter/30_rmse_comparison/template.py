#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 30 — 多算法 RMSE 与噪声敏感性对比 (Monte Carlo RMSE & Noise Sensitivity).

Panel (a): box plots + deterministic jittered raw points of Monte-Carlo RMSE
over 30 runs for KF / EKF / UKF / PF / AKF.  Panel (b): RMSE as a function of
the measurement-noise scale r (log axis) with 95% CI bands and the nominal
noise level r = 1 marked.  All data in ``sample_data.csv`` are SYNTHETIC
SIMULATED DATA.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FixedFormatter, FixedLocator, NullLocator  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent
ALGS = ("KF", "EKF", "UKF", "PF", "AKF")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="多算法 RMSE 蒙特卡洛箱线图 + 噪声敏感性曲线")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    data["panel"] = data["panel"].astype(str).str.strip().str.lower()
    data["algorithm"] = data["algorithm"].astype(str).str.strip()
    data["rmse"] = pd.to_numeric(data["rmse"], errors="raise")
    box = data[data["panel"] == "boxplot"].copy()
    noise = data[data["panel"] == "noise"].copy()
    if box.empty or noise.empty:
        raise ValueError("CSV 需要同时包含 panel=boxplot 与 panel=noise 两类记录。")
    for col in ("r_scale", "ci_low", "ci_high"):
        noise[col] = pd.to_numeric(noise[col], errors="raise")

    present = [a for a in ALGS if a in set(box["algorithm"])]
    present += [a for a in dict.fromkeys(box["algorithm"]) if a not in present]
    styles = {a: get_semantic_style(a) for a in present}
    c_ink = "#2B3440"
    c_mute = "#576373"

    fig, axs = setup_figure(
        1,
        2,
        width_mm=146,
        height_mm=70,
        style=style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.0, 1.13]},
    )
    ax1, ax2 = list(np.atleast_1d(axs))

    # ---------------- Panel a: Monte-Carlo RMSE box + raw points --------------
    pos = np.arange(1, len(present) + 1, dtype=float)
    series = [box.loc[box["algorithm"] == a, "rmse"].to_numpy(float) for a in present]
    bp = ax1.boxplot(
        series,
        positions=pos,
        widths=0.56,
        patch_artist=True,
        showfliers=False,
        whis=1.5,
        boxprops=dict(linewidth=1.1),
        whiskerprops=dict(linewidth=0.9),
        capprops=dict(linewidth=0.9),
        medianprops=dict(linewidth=1.6),
    )
    rng = np.random.default_rng(2027)
    y_top = max(float(np.max(v)) for v in series)
    # Annotate each box with its median above the upper whisker / top point.
    for i, (a, vals) in enumerate(zip(present, series)):
        col = styles[a]["color"]
        mk = styles[a]["marker"]
        bp["boxes"][i].set_facecolor(to_rgba(col, 0.20))
        bp["boxes"][i].set_edgecolor(col)
        bp["medians"][i].set_color(col)
        for part in ("whiskers", "caps"):
            for ln in bp[part][2 * i : 2 * i + 2]:
                ln.set_color(col)
        jitter = rng.uniform(-0.155, 0.155, size=vals.size)
        ax1.scatter(
            pos[i] + jitter,
            vals,
            s=9.5,
            marker=mk,
            facecolor=col,
            edgecolor="white",
            linewidth=0.35,
            alpha=0.82,
            zorder=4.5,
        )
        q1, med, q3 = np.percentile(vals, [25, 50, 75])
        hi = float(np.max(vals))
        ax1.text(pos[i], hi + 0.045 * y_top, f"{med:.2f}", ha="center", va="bottom", fontsize=6.3, color=col, fontweight="bold")

    ax1.set_xticks(pos)
    ax1.set_xticklabels(present)
    ax1.set_xlim(0.42, len(present) + 0.58)
    # Generous head-room keeps the top note clear of the "1.13" median label.
    ax1.set_ylim(0.0, y_top * 1.30)
    ax1.set_ylabel("位置 RMSE (m)", labelpad=5)
    ax1.grid(False, axis="x")
    apply_clean_grid(ax1, axis="y", color="#DCE4EB", lw=0.55)
    ax1.tick_params(axis="x", length=0, pad=5)
    ax1.set_title("蒙特卡洛 RMSE 分布（N = %d 次/算法）" % min(v.size for v in series), fontsize=8.8, color=c_ink, pad=6)
    ax1.text(
        0.02,
        0.965,
        "箱体：四分位距；菱形：均值；点：单次运行",
        transform=ax1.transAxes,
        ha="left",
        va="top",
        fontsize=6.2,
        color=c_mute,
        zorder=7,
    )
    # Mean diamonds drawn after layout limits are fixed.
    for i, vals in enumerate(series):
        ax1.scatter(
            pos[i],
            float(np.mean(vals)),
            marker="D",
            s=27,
            facecolor="white",
            edgecolor=styles[present[i]]["color"],
            linewidth=1.0,
            zorder=6.2,
        )

    # ---------------- Panel b: noise sensitivity curves -----------------------
    for a in present:
        sub = noise[noise["algorithm"] == a].sort_values("r_scale")
        st = styles[a]
        x = sub["r_scale"].to_numpy(float)
        y = sub["rmse"].to_numpy(float)
        lo = sub["ci_low"].to_numpy(float)
        hi = sub["ci_high"].to_numpy(float)
        ax2.fill_between(x, lo, hi, color=st["color"], alpha=0.10, linewidth=0, zorder=2.0)
        ax2.plot(
            x,
            y,
            color=st["color"],
            linestyle=st["linestyle"],
            linewidth=st["lw"],
            marker=st["marker"],
            markersize=3.5,
            markerfacecolor="white",
            markeredgewidth=0.9,
            markeredgecolor=st["color"],
            zorder=3.5,
            label=a,
        )

    ax2.axvline(1.0, color="#7C8A99", linestyle=(0, (3.0, 2.4)), linewidth=0.85, zorder=1.6)
    # Nominal-noise label on the left of the dashed line, mid-height: the top
    # strip is reserved for the endpoint summary box and the legend.
    ax2.text(
        0.93,
        0.66,
        "标称噪声\nr = 1",
        transform=ax2.get_xaxis_transform(),
        ha="right",
        va="top",
        fontsize=6.4,
        color=c_mute,
        linespacing=1.15,
        zorder=6,
    )
    ax2.set_xscale("log")
    xmin = float(noise["r_scale"].min()) * 0.82
    xmax = float(noise["r_scale"].max()) * 1.22
    ax2.set_xlim(xmin, xmax)
    xticks = [t for t in (0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 16.0) if xmin <= t <= xmax]
    ax2.xaxis.set_major_locator(FixedLocator(xticks))
    ax2.xaxis.set_major_formatter(FixedFormatter(["%g" % t for t in xticks]))
    ax2.xaxis.set_minor_locator(NullLocator())
    ymax2 = float(noise["ci_high"].max())
    ax2.set_ylim(0.0, ymax2 * 1.13)
    ax2.set_xlabel("量测噪声倍数 r（对数刻度）", labelpad=5)
    ax2.set_ylabel("位置 RMSE (m)", labelpad=5)
    ax2.grid(False, axis="x")
    apply_clean_grid(ax2, axis="y", color="#DCE4EB", lw=0.55)
    ax2.set_title("量测噪声敏感性（阴影：95% CI）", fontsize=8.8, color=c_ink, pad=6)

    handles = [
        Line2D(
            [0],
            [0],
            color=styles[a]["color"],
            linestyle=styles[a]["linestyle"],
            linewidth=styles[a]["lw"],
            marker=styles[a]["marker"],
            markersize=3.9,
            markerfacecolor="white",
            markeredgewidth=0.9,
            label=a,
        )
        for a in present
    ]
    ax2.legend(
        handles=handles,
        loc="upper left",
        ncol=1,
        fontsize=6.7,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.4,
        handlelength=2.2,
        handletextpad=0.5,
        labelspacing=0.32,
        borderaxespad=0.45,
    )

    # Endpoint summary in the empty lower-right pocket.
    r_end = float(noise["r_scale"].max())
    end_txt = []
    for a in ("AKF", "KF"):
        if a in present:
            v = noise[(noise["algorithm"] == a) & np.isclose(noise["r_scale"], r_end)]["rmse"]
            if not v.empty:
                end_txt.append(f"{a} {float(v.iloc[0]):.2f} m")
    if end_txt:
        # Top-right pocket above the widest CI band, clear of every curve.
        ax2.text(
            0.975,
            0.965,
            f"r = {r_end:g} 时 RMSE：" + "，".join(end_txt),
            transform=ax2.transAxes,
            ha="right",
            va="top",
            fontsize=6.5,
            color=c_mute,
            bbox=dict(boxstyle="round,pad=0.26", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
            zorder=7,
        )

    add_panel_labels([ax1, ax2], style="lowercase_bold", x=[-0.135, -0.135], y=1.03, fontsize=9.5)

    extra = {
        "template_id": "30_rmse_comparison",
        "synthetic_data": True,
        "data_note": "Synthetic simulated Monte-Carlo RMSE and noise-sensitivity sweep for template demonstration only.",
        "n_algorithms": len(present),
        "n_mc_runs": int(min(v.size for v in series)),
        "boxplot_summary": {
            a: {
                "median": round(float(np.median(v)), 4),
                "mean": round(float(np.mean(v)), 4),
                "q1": round(float(np.percentile(v, 25)), 4),
                "q3": round(float(np.percentile(v, 75)), 4),
            }
            for a, v in zip(present, series)
        },
        "noise_r_scales": [float(v) for v in sorted(noise["r_scale"].unique())],
        "nominal_r1_rmse": {
            a: round(float(noise[(noise["algorithm"] == a) & np.isclose(noise["r_scale"], 1.0)]["rmse"].iloc[0]), 4)
            for a in present
            if not noise[(noise["algorithm"] == a) & np.isclose(noise["r_scale"], 1.0)].empty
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
    print(f"[30_rmse_comparison] rows={len(df)} -> {out_stem}")
    print("  median RMSE: " + ", ".join(f"{a}={rec['median']:.3f}" for a, rec in extra["boxplot_summary"].items()))
    print("  RMSE @ r=1: " + ", ".join(f"{a}={v:.3f}" for a, v in extra["nominal_r1_rmse"].items()))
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
