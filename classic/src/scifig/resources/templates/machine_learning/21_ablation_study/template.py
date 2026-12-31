#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 21 — 消融实验对比图 (Ablation Study Horizontal Comparison).

Horizontal bars + 95% CI error bars highlighting the full model baseline and
annotating the accuracy drop (Delta, in percentage points) of each ablated
variant.  All data in ``sample_data.csv`` are SYNTHETIC SIMULATED DATA for
template demonstration only.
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
    apply_clean_grid,
    export_figure,
    get_palette,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="消融实验对比图（横向柱 + 95% CI + Δ 标注）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    for col in ("is_full", "accuracy_mean", "ci_low", "ci_high"):
        data[col] = pd.to_numeric(data[col], errors="raise")
    data["is_full"] = data["is_full"].astype(int)

    full_rows = data[data["is_full"] == 1]
    if full_rows.empty:
        raise ValueError("sample_data.csv 需要至少一行 is_full=1 的完整模型基线。")
    full = full_rows.iloc[0]
    variants = data[data["is_full"] == 0].sort_values("accuracy_mean", ascending=False)
    ordered = pd.concat([full_rows.iloc[[0]], variants], ignore_index=True)

    colors = get_palette("scifig_v1", kind="categorical")
    c_full = colors[0]
    c_soft = "#B9C9D8"
    c_dot = "#2F6792"
    c_ink = "#2B3440"
    c_mute = "#576373"
    c_delta = get_semantic_style("adaptive_filter")["color"]

    fig, ax = setup_figure(1, 1, width_mm=140, height_mm=84, style=style, cjk=True, constrained_layout=True)

    n = len(ordered)
    y = np.arange(n)[::-1].astype(float)
    means = ordered["accuracy_mean"].to_numpy(float)
    lows = ordered["ci_low"].to_numpy(float)
    highs = ordered["ci_high"].to_numpy(float)
    is_full = ordered["is_full"].to_numpy(int) == 1
    full_mean = float(full["accuracy_mean"])

    x_min = float(np.floor(lows.min())) - 0.8
    x_max = float(highs.max()) + 2.8

    # Bars: full model highlighted, ablated variants in a muted tint.
    bar_colors = [c_full if f else c_soft for f in is_full]
    ax.barh(y, means - x_min, left=x_min, height=0.58, color=bar_colors, edgecolor="none", zorder=2)

    # 95% CI error bars + mean dots.
    ax.errorbar(
        means,
        y,
        xerr=[means - lows, highs - means],
        fmt="none",
        ecolor=c_ink,
        elinewidth=1.1,
        capsize=2.8,
        capthick=1.0,
        zorder=4,
    )
    dot_colors = [c_full if f else c_dot for f in is_full]
    dot_sizes = [58 if f else 34 for f in is_full]
    ax.scatter(means, y, s=dot_sizes, c=dot_colors, edgecolors="white", linewidths=0.9, zorder=5)

    # Baseline reference line through all rows.
    ax.axvline(full_mean, color=c_full, linestyle=(0, (4, 3)), linewidth=0.9, alpha=0.75, zorder=1.5)

    # Delta annotations on the right of each CI.
    for yi, mean, hi, f in zip(y, means, highs, is_full):
        if f:
            ax.text(hi + 0.28, yi, f"基线 {mean:.2f}%", ha="left", va="center", fontsize=7.4, color=c_full, fontweight="bold")
        else:
            delta = mean - full_mean
            delta_txt = f"{delta:+.2f}".replace("-", "−")
            ax.text(
                hi + 0.28,
                yi,
                f"Δ {delta_txt} pp",
                ha="left",
                va="center",
                fontsize=7.3,
                color=c_delta if delta <= -1.5 else c_mute,
                fontweight="bold" if delta <= -1.5 else "normal",
            )

    ax.set_yticks(y)
    ax.set_yticklabels(list(ordered["variant"]))
    for lab, f in zip(ax.get_yticklabels(), is_full):
        if f:
            lab.set_fontweight("bold")
            lab.set_color(c_full)
    ax.set_ylim(-0.7, n - 0.3)
    ax.set_xlim(x_min, x_max)
    step = 2.0
    ax.set_xticks(np.arange(np.ceil(x_min / step) * step, x_max + 0.01, step))
    ax.set_xlabel(
        f"测试准确率 (%)（横轴截断于 {int(x_min)}%）\n"
        f"误差棒：95% bootstrap CI，n = {int(full.get('n_seeds', 10))} 个随机种子",
        labelpad=6,
    )
    ax.grid(False, axis="y")
    apply_clean_grid(ax, axis="x", color="#DCE4EB", lw=0.55)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0, pad=6)

    ax.text(1.0, 1.025, "Δ 相对完整模型（百分点 pp）", transform=ax.transAxes, ha="right", va="bottom", fontsize=7.2, color=c_mute)
    add_panel_labels(ax, style="lowercase_bold", x=-0.205, y=1.015, fontsize=9.5)

    extra = {
        "template_id": "21_ablation_study",
        "synthetic_data": True,
        "data_note": "Synthetic simulated ablation results for template demonstration only.",
        "full_model_accuracy": round(full_mean, 3),
        "deltas_pp": {str(v): round(float(m - full_mean), 3) for v, m in zip(ordered["variant"], means) if m != full_mean},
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
    print(f"[21_ablation_study] rows={len(df)} -> {out_stem}")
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
