"""Template 06 · 横向点图 / 棒棒糖图（排序 + 最优方案高亮）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 8 种推理优化方法的基准得分（非真实实验测量）。

CLI:
    python template.py --data sample_data.csv --out preview \\
        --style chinese_academic --formats png,svg,pdf --dpi 300
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scifig import add_zero_line, apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="横向点图 / 棒棒糖图模板（模拟数据演示）")
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv", help="输入 CSV 路径")
    parser.add_argument("--out", type=Path, default=Path("preview"), help="输出文件 stem")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名称")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = args.data.expanduser().resolve()
    df = pd.read_csv(data_path)
    required = {"method", "score"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")

    df = df.dropna(subset=["method", "score"]).copy()
    if df.empty:
        raise ValueError("CSV 中没有可用的 method/score 数据。")
    df["method"] = df["method"].astype(str)
    df["score"] = df["score"].astype(float)
    # Ascending order puts the highest score at the top of the horizontal plot.
    df = df.sort_values("score", ascending=True, kind="mergesort").reset_index(drop=True)

    n = len(df)
    y = np.arange(n, dtype=float)
    scores = df["score"].to_numpy(dtype=float)
    methods = df["method"].tolist()

    palette = get_palette("scifig_v1", kind="categorical")
    base_color = palette[0]
    highlight_color = palette[1]
    colors = [highlight_color if i == n - 1 else base_color for i in range(n)]

    height_mm = max(84.0, 44.0 + 7.4 * n)
    fig, ax = setup_figure(
        width_mm=148,
        height_mm=min(height_mm, 124.0),
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="x")
    add_zero_line(ax, orientation="v")

    ax.hlines(
        y,
        0.0,
        scores,
        color=colors,
        linewidth=1.7,
        alpha=0.72,
        zorder=2,
    )
    ax.scatter(
        scores,
        y,
        s=52,
        color=colors,
        edgecolors="white",
        linewidths=0.85,
        zorder=4,
    )

    x_hi = 112.0
    label_offset = 1.8
    for yi, score in zip(y, scores):
        ax.text(
            score + label_offset,
            yi,
            f"{score:.1f}",
            ha="left",
            va="center",
            fontsize=7.8,
            color="#192E42",
            fontweight="bold" if yi == y[-1] else "normal",
            zorder=5,
        )

    ax.set_xlim(0.0, x_hi)
    ax.set_xticks(np.arange(0.0, 101.0, 20.0))
    ax.set_ylim(-0.65, n - 1 + 0.65)
    ax.set_yticks(y)
    ax.set_yticklabels(methods, fontsize=8.0)
    tick_labels = ax.get_yticklabels()
    if tick_labels:
        tick_labels[-1].set_fontweight("bold")
        tick_labels[-1].set_color("#B84F0B")
    ax.tick_params(axis="y", length=0)

    ax.set_xlabel("综合得分 (分)")
    ax.set_ylabel("")
    ax.set_title("推理优化方法得分对比（橙色为本文方案）", loc="left", fontweight="bold", pad=9)

    out_stem = args.out.expanduser().resolve()
    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    result = export_figure(
        fig,
        out_stem,
        formats=formats,
        dpi=args.dpi,
        data_files=data_path,
        script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta={
            "template_id": "06_horizontal_dot",
            "simulated_data": True,
            "random_seed": 42,
            "sort_order": "score ascending (highest on top)",
            "highlight_method": methods[-1],
            "highlight_score": float(scores[-1]),
            "n_methods": n,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
