#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 22 — 超参数敏感性分析 (Hyperparameter Sensitivity: 1D + 2D).

Two panels: (a) log-scale 1D validation-accuracy curve with 95% CI band and the
optimal learning rate highlighted; (b) 2D grid heatmap over weight decay x
dropout with per-cell values and the best cell framed.  All data in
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
from matplotlib.colors import Normalize  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.ticker import MaxNLocator, NullLocator  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent
SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="超参数敏感性分析（1D 对数曲线 + 2D 网格热力图）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def _pow10_label(value: float) -> str:
    exp = int(np.round(np.log10(value)))
    return "$10^{%d}$" % exp


def _luminance(color) -> float:
    r, g, b = [float(c) for c in color[:3]]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    work = df.copy()
    work["panel"] = work["panel"].astype(str).str.strip().str.lower()
    curve = work[work["panel"] == "curve"].copy()
    grid = work[work["panel"] == "grid"].copy()
    if curve.empty or grid.empty:
        raise ValueError("CSV 需要同时包含 panel=curve 与 panel=grid 两类记录。")

    curve["x"] = pd.to_numeric(curve["param_x"])
    for col in ("value", "ci_low", "ci_high"):
        curve[col] = pd.to_numeric(curve[col])
    curve = curve.sort_values("x")
    grid["wx"] = pd.to_numeric(grid["param_x"])
    grid["wy"] = pd.to_numeric(grid["param_y"])
    grid["value"] = pd.to_numeric(grid["value"])

    colors = get_palette("scifig_v1", kind="categorical")
    c_main = colors[0]
    c_opt = get_semantic_style("adaptive_filter")["color"]
    c_ink = "#2B3440"
    c_mute = "#576373"

    fig, axs = setup_figure(
        1,
        2,
        width_mm=146,
        height_mm=66,
        style=style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.08, 1.0]},
    )
    ax1, ax2 = axs

    # ---------------- Panel a: 1D log-scale sensitivity curve ----------------
    x = curve["x"].to_numpy(float)
    y = curve["value"].to_numpy(float)
    lo = curve["ci_low"].to_numpy(float)
    hi = curve["ci_high"].to_numpy(float)
    ibest = int(np.argmax(y))
    x_best, y_best = float(x[ibest]), float(y[ibest])

    ax1.fill_between(x, lo, hi, color=c_main, alpha=0.16, linewidth=0, label="95% CI")
    ax1.plot(x, y, color=c_main, linewidth=1.5, marker="o", markersize=4.0, markerfacecolor="white", markeredgewidth=1.0, label="验证准确率", zorder=4)
    ax1.axvline(x_best, color=c_opt, linestyle=(0, (3.5, 2.5)), linewidth=1.0, alpha=0.85, zorder=2)
    ax1.scatter([x_best], [y_best], marker="*", s=115, color=c_opt, edgecolors="white", linewidths=0.8, zorder=6)

    ax1.set_xscale("log")
    ax1.set_xlim(x.min() * 0.55, x.max() * 1.9)
    ymin = max(0.0, float(np.floor(lo.min() / 5.0) * 5.0) - 2.0)
    ymax = min(100.0, float(np.ceil(hi.max() / 2.0) * 2.0) + 2.2)
    ax1.set_ylim(ymin, ymax)
    tick_vals = [v for v in (1e-5, 1e-4, 1e-3, 1e-2, 1e-1) if x.min() * 0.55 <= v <= x.max() * 1.9]
    ax1.set_xticks(tick_vals)
    ax1.set_xticklabels([_pow10_label(v) for v in tick_vals])
    ax1.xaxis.set_minor_locator(NullLocator())
    ax1.set_xlabel("学习率 η（对数刻度）", labelpad=5)
    ax1.set_ylabel("验证准确率 (%)", labelpad=5)
    ax1.grid(False, axis="x")
    apply_clean_grid(ax1, axis="y", color="#DCE4EB", lw=0.55)

    offset_x = x_best * 0.055
    offset_y = ymax - (ymax - ymin) * 0.085
    exp_best = int(np.floor(np.log10(x_best)))
    mant_best = x_best / 10**exp_best
    sup_best = str(exp_best).translate(SUPERSCRIPT)
    ax1.annotate(
        "最优学习率\nη* = %.1f × 10%s，%.1f%%" % (mant_best, sup_best, y_best),
        xy=(x_best, y_best),
        xytext=(offset_x, offset_y),
        ha="left",
        va="top",
        fontsize=7.2,
        color=c_opt,
        arrowprops=dict(arrowstyle="-|>", color=c_opt, lw=0.9, shrinkA=2, shrinkB=4, connectionstyle="arc3,rad=-0.18"),
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#E6D3DC", alpha=0.92),
        zorder=7,
    )
    ax1.legend(loc="lower right", fontsize=7.0, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92, borderpad=0.45, handlelength=1.6)
    ax1.set_title("一维敏感性：学习率", fontsize=9.0, pad=7, color=c_ink)

    # ---------------- Panel b: 2D grid heatmap --------------------------------
    wx = np.sort(grid["wx"].unique())
    wy = np.sort(grid["wy"].unique())
    nx, ny = wx.size, wy.size
    Z = np.full((ny, nx), np.nan, dtype=float)
    xi = {v: i for i, v in enumerate(wx)}
    yi = {v: j for j, v in enumerate(wy)}
    for _, row in grid.iterrows():
        Z[yi[row["wy"]], xi[row["wx"]]] = float(row["value"])
    if np.isnan(Z).any():
        raise ValueError("二维网格不完整：请检查每个 (param_x, param_y) 组合是否都有 value。")

    cmap = get_palette("batlow", kind="sequential")
    if isinstance(cmap, str):
        cmap = plt.get_cmap(cmap)
    vmin, vmax = float(np.nanmin(Z)), float(np.nanmax(Z))
    norm = Normalize(vmin=vmin, vmax=vmax)
    im = ax2.imshow(
        Z,
        origin="lower",
        aspect="auto",
        cmap=cmap,
        norm=norm,
        interpolation="nearest",
        extent=(-0.5, nx - 0.5, -0.5, ny - 0.5),
    )

    # Cell separators + per-cell value labels with luminance-aware text colour.
    for gx in np.arange(-0.5, nx, 1.0):
        ax2.axvline(gx, color="white", linewidth=0.65, alpha=0.9, zorder=3)
    for gy in np.arange(-0.5, ny, 1.0):
        ax2.axhline(gy, color="white", linewidth=0.65, alpha=0.9, zorder=3)
    for j in range(ny):
        for i in range(nx):
            val = Z[j, i]
            lum = _luminance(cmap(norm(val)))
            ax2.text(i, j, f"{val:.1f}", ha="center", va="center", fontsize=6.6, color="#12243A" if lum > 0.46 else "white", zorder=5)

    jb, ib = np.unravel_index(int(np.nanargmax(Z)), Z.shape)
    ax2.add_patch(Rectangle((ib - 0.5, jb - 0.5), 1.0, 1.0, fill=False, edgecolor=c_opt, linewidth=2.0, zorder=8, clip_on=False))
    best_val = float(Z[jb, ib])

    xtick_pos = [i for i, v in enumerate(wx) if any(np.isclose(v, t, rtol=0.08) for t in (1e-5, 1e-4, 1e-3, 1e-2, 1e-1))]
    if len(xtick_pos) < 3:
        xtick_pos = list(range(0, nx, max(1, nx // 4)))
    ax2.set_xticks(xtick_pos)
    ax2.set_xticklabels([_pow10_label(wx[i]) for i in xtick_pos])
    ax2.set_yticks(np.arange(ny))
    ax2.set_yticklabels([f"{v:.1f}" for v in wy])
    ax2.set_xlim(-0.5, nx - 0.5)
    ax2.set_ylim(-0.5, ny - 0.5)
    ax2.set_xlabel("权重衰减 λ（对数间隔）", labelpad=5)
    ax2.set_ylabel("Dropout 比例", labelpad=5)
    ax2.tick_params(length=0)
    ax2.grid(False)
    ax2.set_title("二维网格：红框为最优点（%.1f%%）" % best_val, fontsize=9.0, pad=7, color=c_ink)

    cbar = fig.colorbar(im, ax=ax2, pad=0.025, fraction=0.05, aspect=24)
    cbar.set_label("验证准确率 (%)", labelpad=5, fontsize=7.8)
    cbar.ax.tick_params(labelsize=7.0, length=2, width=0.5)
    cbar.locator = MaxNLocator(nbins=4)
    cbar.update_ticks()
    cbar.outline.set_linewidth(0.45)
    cbar.outline.set_edgecolor("#8896A3")

    add_panel_labels(axs, style="lowercase_bold", x=[-0.155, -0.135], y=1.035, fontsize=9.5)

    extra = {
        "template_id": "22_hyperparam_sensitivity",
        "synthetic_data": True,
        "data_note": "Synthetic simulated hyperparameter sweep for template demonstration only.",
        "best_1d": {"learning_rate": x_best, "val_accuracy": round(y_best, 3)},
        "best_2d": {"weight_decay": float(wx[ib]), "dropout": float(wy[jb]), "val_accuracy": round(best_val, 3)},
        "grid_shape": [int(ny), int(nx)],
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
    print(f"[22_hyperparam_sensitivity] rows={len(df)} -> {out_stem}")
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
