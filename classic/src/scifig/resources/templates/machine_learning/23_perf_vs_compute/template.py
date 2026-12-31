#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 23 — 性能与计算成本对比 (Performance vs Compute Cost Pareto Frontier).

Bubble scatter of Top-1 accuracy vs inference latency (log scale); bubble area
encodes parameter count; a dashed staircase marks the Pareto frontier
(min latency + max accuracy); model names are placed with adjustText.
All data in ``sample_data.csv`` are SYNTHETIC SIMULATED DATA.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from adjustText import adjust_text  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FixedFormatter, FixedLocator, NullLocator  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)

HERE = Path(__file__).resolve().parent

# Tuned, reproducible parameters for adjustText (NumPy's legacy global RNG is
# seeded right before the call because adjustText has no seed argument).
LABEL_SEED = 23
ADJUST_KW = dict(
    expand=(1.16, 1.60),
    force_text=(0.30, 0.60),
    force_static=(0.25, 0.50),
    force_pull=(0.0015, 0.0015),
    force_explode=(0.45, 1.30),
    ensure_inside_axes=True,
    expand_axes=False,
    max_move=(52, 34),
    time_lim=8.0,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="性能-计算成本气泡图 + Pareto 前沿")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def pareto_front(latency: np.ndarray, accuracy: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return Pareto-optimal indices (min latency, max accuracy) sorted by latency."""
    order = np.argsort(latency, kind="mergesort")
    keep: list[int] = []
    best = -np.inf
    for idx in order:
        if accuracy[idx] > best + 1e-12:
            keep.append(int(idx))
            best = float(accuracy[idx])
    keep_arr = np.asarray(keep, dtype=int)
    return keep_arr, latency[keep_arr], accuracy[keep_arr]


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    for col in ("latency_ms", "params_m", "top1_acc"):
        data[col] = pd.to_numeric(data[col], errors="raise")
    if "flops_g" in data.columns:
        data["flops_g"] = pd.to_numeric(data["flops_g"], errors="coerce")

    palette = get_palette("scifig_v1", kind="categorical")
    families = list(dict.fromkeys(data["family"].astype(str)))
    default_colors = [palette[0], palette[1], palette[2], palette[3], palette[4], palette[5], palette[6]]
    default_markers = ["o", "s", "^", "D", "P", "X", "v"]
    fam_style = {
        fam: {"color": default_colors[i % len(default_colors)], "marker": default_markers[i % len(default_markers)]}
        for i, fam in enumerate(families)
    }
    c_ink = "#2B3440"
    c_mute = "#576373"

    fig, ax = setup_figure(1, 1, width_mm=146, height_mm=92, style=style, cjk=True, constrained_layout=True)

    lat = data["latency_ms"].to_numpy(float)
    acc = data["top1_acc"].to_numpy(float)
    params = data["params_m"].to_numpy(float)
    fam = data["family"].astype(str).to_numpy()
    names = data["model"].astype(str).to_numpy()
    sizes = 16.0 + 2.9 * params

    xlim = (float(lat.min()) * 0.74, float(lat.max()) * 1.65)
    # Extra head-room at the top gives the model-name labels room to spread out.
    ylim = (float(np.floor((acc.min() - 1.2) / 2.0) * 2.0), float(np.ceil((acc.max() + 1.2) / 2.0) * 2.0) + 3.8)

    # Pareto frontier (staircase envelope: best accuracy achievable up to latency x).
    pidx, px, py = pareto_front(lat, acc)
    ext_x = np.concatenate([px, [xlim[1] * 0.96]])
    ext_y = np.concatenate([py, [py[-1]]])
    ax.step(ext_x, ext_y, where="post", color=c_ink, linewidth=1.25, linestyle=(0, (4.5, 2.4)), alpha=0.85, zorder=1.8, label="Pareto 前沿")

    # Non-frontier bubbles first, then frontier bubbles on top.
    is_pareto = np.zeros(len(data), dtype=bool)
    is_pareto[pidx] = True
    for flag, zorder in ((False, 3.0), (True, 3.6)):
        for fam_name in families:
            mask = (fam == fam_name) & (is_pareto == flag)
            if not np.any(mask):
                continue
            st = fam_style[fam_name]
            ax.scatter(
                lat[mask],
                acc[mask],
                s=sizes[mask],
                marker=st["marker"],
                facecolor=st["color"],
                edgecolor="white",
                linewidth=0.75,
                alpha=0.88,
                zorder=zorder,
            )

    # Thin rings around Pareto-optimal models to make the frontier easy to read.
    ax.scatter(lat[pidx], acc[pidx], s=sizes[pidx] + 26.0, facecolors="none", edgecolors=c_ink, linewidths=0.75, zorder=3.9)

    ax.set_xscale("log")
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    xticks = [t for t in (0.5, 0.6, 1, 2, 5, 10, 20, 30) if xlim[0] <= t <= xlim[1]]
    ax.xaxis.set_major_locator(FixedLocator(xticks))
    ax.xaxis.set_major_formatter(FixedFormatter([("%g" % t) for t in xticks]))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.set_xlabel("单样本推理延迟 (ms，对数刻度；虚线为 Pareto 前沿：延迟越低、精度越高越优)", labelpad=5)
    ax.set_ylabel("Top-1 准确率 (%)", labelpad=5)
    ax.grid(False, axis="x")
    apply_clean_grid(ax, axis="y", color="#DCE4EB", lw=0.55)

    # ---- Model annotations placed by adjustText -----------------------------
    halo = [patheffects.withStroke(linewidth=2.2, foreground="white", alpha=0.88)]
    texts = []
    for x0, y0, nm, pf in zip(lat, acc, names, is_pareto):
        t = ax.text(
            x0 * 1.02,
            y0 + (ylim[1] - ylim[0]) * 0.022,
            nm,
            fontsize=6.5,
            color=c_ink,
            fontweight="bold" if pf else "normal",
            ha="left",
            va="bottom",
            zorder=6,
            path_effects=halo,
        )
        texts.append(t)
    try:
        np.random.seed(LABEL_SEED)
        # Passing x/y (bubble centres) makes the labels repel from every bubble
        # as well as from each other.
        adjust_text(
            texts,
            x=lat,
            y=acc,
            ax=ax,
            arrowprops=dict(arrowstyle="-", color="#8A97A6", lw=0.5, shrinkA=1.5, shrinkB=2.5),
            **ADJUST_KW,
        )
    except Exception as exc:  # noqa: BLE001 - fall back to fixed offsets if adjustText fails
        print(f"[23_perf_vs_compute] adjustText fallback: {type(exc).__name__}: {exc}")
        for t, x0, y0 in zip(texts, lat, acc):
            t.set_position((x0, y0 + (ylim[1] - ylim[0]) * 0.03))

    # ---- Family legend (upper left) ----------------------------------------
    fam_handles = [
        Line2D([0], [0], linestyle="none", marker=fam_style[f]["marker"], markersize=6.2, markerfacecolor=fam_style[f]["color"], markeredgecolor="white", markeredgewidth=0.6, label=f)
        for f in families
    ]
    leg_fam = ax.legend(
        handles=fam_handles,
        loc="upper left",
        ncol=2 if len(families) > 2 else 1,
        fontsize=6.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.45,
        columnspacing=0.95,
        handletextpad=0.35,
        labelspacing=0.35,
        title="模型家族",
        title_fontsize=6.9,
        borderaxespad=0.35,
    )
    leg_fam._legend_box.align = "left"
    ax.add_artist(leg_fam)

    # ---- Bubble-size legend (lower right) ----------------------------------
    size_vals = [10, 40, 90]
    size_handles = [
        ax.scatter([], [], s=16.0 + 2.9 * v, facecolor="#C5CED8", edgecolor="#576373", linewidth=0.5, alpha=0.9, label=f"{v}")
        for v in size_vals
    ]
    leg_size = ax.legend(
        handles=size_handles,
        loc="lower right",
        title="参数量 (M)",
        fontsize=6.8,
        title_fontsize=6.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.6,
        labelspacing=1.05,
        handletextpad=1.0,
        borderaxespad=0.4,
    )
    leg_size._legend_box.align = "left"

    add_panel_labels(ax, style="lowercase_bold", x=-0.085, y=1.015, fontsize=9.5)

    extra = {
        "template_id": "23_perf_vs_compute",
        "synthetic_data": True,
        "data_note": "Synthetic simulated benchmark figures for template demonstration only.",
        "n_models": int(len(data)),
        "pareto_models": [str(names[i]) for i in pidx],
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
    print(f"[23_perf_vs_compute] rows={len(df)} -> {out_stem}")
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
