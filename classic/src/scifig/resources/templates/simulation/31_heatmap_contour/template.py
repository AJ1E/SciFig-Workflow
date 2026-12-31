#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 31 — 数值仿真场热力图与等高线 (2D Field Heatmap with Labeled Contours).

Perceptually uniform sequential colour map (cmc.batlow via scifig) over a
regular 2D grid, overlaid with dark labelled iso-contour lines (white halo
for legibility), the global minimum marked and annotated, equal aspect ratio
and a colour bar.  All data in ``sample_data.csv`` are SYNTHETIC SIMULATED
DATA from a closed-form potential field.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.colors import Normalize  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_palette,
    setup_figure,
)

HERE = Path(__file__).resolve().parent

# Data-coordinate anchors used as ``manual`` positions for contour labels.
# Each anchor is snapped to its nearest contour; see README for the rationale.
LABEL_ANCHORS: tuple[tuple[float, float], ...] = (
    # outer contours (level 0 / 2)
    (-1.15, 1.66),
    (-1.15, -1.73),
    (0.50, 1.08),
    (-1.21, -0.64),
    # left peak (higher maximum): levels 4, 6, 8, 10, 12, 14, 16
    (-2.28, 0.48),
    (-1.55, 0.95),
    (-0.66, 0.16),
    (-1.84, 0.48),
    (-1.10, 0.03),
    (-0.86, 0.45),
    (-1.35, 0.58),
    # right peak: levels 4, 6, 8, 10, 12
    (2.44, -0.72),
    (2.17, -0.50),
    (1.35, 0.00),
    (1.50, -0.88),
    (0.93, -0.50),
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="二维仿真场热力图 + 等值线标注（感知均匀色带）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--cmap", default="batlow", help="顺序色带名（batlow / viridis / davos 等）")
    parser.add_argument("--contour-step", type=float, default=2.0, help="等值线间距（与字段同单位）")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic", cmap_name: str = "batlow", contour_step: float = 2.0):
    data = df.copy()
    for col in ("x_km", "y_km", "potential_m2s2"):
        data[col] = pd.to_numeric(data[col], errors="raise")
    pivot = data.pivot_table(index="y_km", columns="x_km", values="potential_m2s2", aggfunc="mean")
    if pivot.isna().any().any():
        raise ValueError("二维网格不完整：请检查每个 (x_km, y_km) 组合是否都有 potential_m2s2。")
    pivot = pivot.sort_index(axis=0).sort_index(axis=1)

    x = pivot.columns.to_numpy(float)
    y = pivot.index.to_numpy(float)
    X, Y = np.meshgrid(x, y)
    Z = pivot.to_numpy(float)
    U_min, U_max = float(np.nanmin(Z)), float(np.nanmax(Z))
    jm, im = np.unravel_index(int(np.nanargmin(Z)), Z.shape)
    xmin_pos, ymin_pos, umin_val = float(X[jm, im]), float(Y[jm, im]), float(Z[jm, im])

    cmap = get_palette(cmap_name, kind="sequential")
    if isinstance(cmap, str):
        cmap = plt.get_cmap(cmap)
    c_ink = "#2B3440"
    c_mute = "#576373"
    c_star = "#FFD166"

    fig, ax = setup_figure(1, 1, width_mm=140, height_mm=94, style=style, cjk=True, constrained_layout=True)

    mesh = ax.pcolormesh(
        X,
        Y,
        Z,
        cmap=cmap,
        norm=Normalize(vmin=U_min, vmax=U_max),
        shading="auto",
        rasterized=True,
        zorder=1.0,
    )

    # ---------------- Labelled iso-contours -----------------------------------
    step = float(contour_step)
    if step <= 0:
        raise ValueError("contour_step 必须为正数。")
    levels = np.arange(np.ceil(U_min / step) * step, U_max + 1e-9, step)
    levels = levels[np.isfinite(levels)]
    linestyles = [(0, (3.2, 2.2)) if lev < 0 else "-" for lev in levels]
    cs = ax.contour(
        X,
        Y,
        Z,
        levels=levels,
        colors="#111820",
        linewidths=[0.78 if lev < 0 else 0.62 for lev in levels],
        linestyles=linestyles,
        alpha=0.82,
        zorder=2.5,
    )
    # Hand-picked label anchors (data coordinates): ``clabel`` snaps each anchor
    # to the nearest contour line and places exactly one label there, which
    # keeps the number of labels small and avoids collisions between contours.
    label_anchors = LABEL_ANCHORS
    labels = ax.clabel(
        cs,
        levels=cs.levels,
        manual=list(label_anchors),
        inline=True,
        inline_spacing=3.0,
        fmt="%g",
        fontsize=6.4,
        colors="#0E151D",
        zorder=4.0,
    )
    halo = [patheffects.withStroke(linewidth=2.1, foreground="white", alpha=0.86)]
    for txt in labels:
        txt.set_path_effects(halo)
        txt.set_fontweight("bold")

    # ---------------- Global minimum marker + annotation ----------------------
    ax.scatter(
        [xmin_pos],
        [ymin_pos],
        marker="*",
        s=175,
        facecolor=c_star,
        edgecolor=c_ink,
        linewidth=0.8,
        zorder=7.5,
    )
    tx = xmin_pos + 1.45
    ty = ymin_pos - 1.05
    # Separate leader arrow (empty-text annotation) and text box: the layout
    # diagnostics then measure only the visible text box, and the box is drawn
    # on top of the arrow tail so the leader emerges cleanly from its border.
    ax.annotate(
        "",
        xy=(xmin_pos, ymin_pos),
        xytext=(tx - 0.02, ty + 0.30),
        arrowprops=dict(arrowstyle="-|>", color=c_ink, lw=0.9, shrinkA=0, shrinkB=5, connectionstyle="arc3,rad=0.22"),
        zorder=8.0,
    )
    ax.text(
        tx,
        ty,
        "全局极小值\nUₘᵢₙ = %.2f m² s⁻²\n(%.2f, %.2f) km" % (umin_val, xmin_pos, ymin_pos),
        ha="left",
        va="center",
        fontsize=6.9,
        color=c_ink,
        linespacing=1.28,
        bbox=dict(boxstyle="round,pad=0.32", facecolor="white", edgecolor="#C9D2DB", alpha=0.93),
        zorder=8.2,
    )

    # ---------------- Axes, ticks, colour bar ---------------------------------
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(float(x.min()), float(x.max()))
    ax.set_ylim(float(y.min()), float(y.max()))
    ax.set_xticks(np.arange(np.ceil(x.min()), np.floor(x.max()) + 0.1, 1.0))
    ax.set_yticks(np.arange(np.ceil(y.min()), np.floor(y.max()) + 0.1, 1.0))
    ax.set_xlabel("坐标 x (km)", labelpad=5)
    ax.set_ylabel("坐标 y (km)", labelpad=5)
    ax.set_title("二维仿真势能场：热力图 + 等值线（间隔 %.1f m² s⁻²）" % step, fontsize=8.9, color=c_ink, pad=7)
    ax.grid(False)

    cbar = fig.colorbar(mesh, ax=ax, fraction=0.048, pad=0.022, aspect=22)
    cbar.set_label("势能 U (m² s⁻²)", labelpad=5, fontsize=7.9)
    cbar.ax.tick_params(labelsize=6.8, length=2.2, width=0.5)
    cbar.locator = MaxNLocator(nbins=7)
    cbar.update_ticks()
    cbar.outline.set_linewidth(0.45)
    cbar.outline.set_edgecolor("#8896A3")

    add_panel_labels(ax, style="lowercase_bold", x=-0.125, y=1.02, fontsize=9.5)

    extra = {
        "template_id": "31_heatmap_contour",
        "synthetic_data": True,
        "data_note": "Synthetic simulated 2D potential field evaluated on a regular grid for template demonstration only.",
        "n_cells": int(Z.size),
        "grid_shape": [int(Z.shape[0]), int(Z.shape[1])],
        "cmap": cmap_name,
        "contour_step": step,
        "contour_levels": [float(v) for v in levels],
        "field_min": {"x_km": xmin_pos, "y_km": ymin_pos, "value": round(umin_val, 4)},
        "field_max": round(U_max, 4),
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
    fig, extra = build_figure(df, style=args.style, cmap_name=args.cmap, contour_step=args.contour_step)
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
    print(f"[31_heatmap_contour] rows={len(df)} grid={extra['grid_shape']} -> {out_stem}")
    print("  min: (%.2f, %.2f) U=%.3f | max=%.3f | levels=%s" % (extra["field_min"]["x_km"], extra["field_min"]["y_km"], extra["field_min"]["value"], extra["field_max"], extra["contour_levels"]))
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
