"""Template 08 · 箱线图 + 确定性抖动原始样本点

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 4 个剂量组各 26 个样本的细胞存活率。箱体为 Q1–Q3，
中位线为样本中位数，须延伸至 1.5 × IQR 内的最远观测；同时叠加确定性抖动的原始点，
避免箱线图掩盖小样本分布细节与离群值。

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
from matplotlib.colors import to_rgba

from scifig import apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="箱线图 + 原始散点模板（模拟数据演示）")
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
    required = {"group", "sample_id", "viability_pct"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")
    df = df.dropna(subset=["group", "sample_id", "viability_pct"]).copy()
    df["group"] = df["group"].astype(str)
    df["viability_pct"] = df["viability_pct"].astype(float)

    groups = list(dict.fromkeys(df["group"].tolist()))
    if not groups:
        raise ValueError("CSV 中没有可用的分组。")
    if len(groups) > 6:
        groups = groups[:6]
        df = df[df["group"].isin(groups)].copy()

    palette = get_palette("scifig_v1", kind="categorical")
    # Ordered cool-to-warm colors (blue -> sky -> orange -> vermilion) for dose groups.
    color_order = [palette[0], palette[5], palette[4], palette[1], palette[2], palette[3]]
    colors = [color_order[i % len(color_order)] for i in range(len(groups))]

    data = [df.loc[df["group"] == g, "viability_pct"].to_numpy(dtype=float) for g in groups]
    pos = np.arange(1, len(groups) + 1, dtype=float)
    counts = [int(arr.size) for arr in data]
    if min(counts) < 2:
        raise ValueError("每个分组至少需要 2 个观测值才能绘制箱线图。")

    fig, ax = setup_figure(
        width_mm=144,
        height_mm=96,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")

    bp = ax.boxplot(
        data,
        positions=pos,
        widths=0.46,
        patch_artist=True,
        showfliers=False,
        whis=1.5,
        manage_ticks=False,
        boxprops=dict(linewidth=1.2),
        medianprops=dict(color="#192E42", linewidth=1.7),
        whiskerprops=dict(color="#52606D", linewidth=1.0),
        capprops=dict(color="#52606D", linewidth=1.0),
        zorder=3,
    )
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(to_rgba(color, 0.26))
        patch.set_edgecolor(color)
        patch.set_linewidth(1.25)

    rng = np.random.default_rng(42)
    group_meta: dict[str, dict[str, float]] = {}
    for i, (group, arr, color, xpos) in enumerate(zip(groups, data, colors, pos)):
        jitter = rng.uniform(-0.15, 0.15, size=arr.size)
        ax.scatter(
            xpos + jitter,
            arr,
            s=13,
            color=color,
            alpha=0.68,
            edgecolors="white",
            linewidths=0.3,
            zorder=4,
        )
        q1, median, q3 = np.percentile(arr, [25.0, 50.0, 75.0])
        iqr = float(q3 - q1)
        low_fence = float(q1 - 1.5 * iqr)
        high_fence = float(q3 + 1.5 * iqr)
        group_meta[group] = {
            "n": int(arr.size),
            "mean": round(float(np.mean(arr)), 3),
            "sd": round(float(np.std(arr, ddof=1)), 3),
            "min": round(float(np.min(arr)), 3),
            "q1": round(float(q1), 3),
            "median": round(float(median), 3),
            "q3": round(float(q3), 3),
            "max": round(float(np.max(arr)), 3),
            "iqr": round(iqr, 3),
            "whisker_low_fence": round(low_fence, 3),
            "whisker_high_fence": round(high_fence, 3),
            "n_beyond_1_5_iqr": int(np.sum((arr < low_fence) | (arr > high_fence))),
        }

    y_all = np.concatenate(data)
    y_lo = float(np.floor((float(y_all.min()) - 6.0) / 10.0) * 10.0)
    y_hi = 104.0
    ax.set_xlim(pos.min() - 0.6, pos.max() + 0.6)
    ax.set_ylim(y_lo, y_hi)
    ax.set_yticks(np.arange(y_lo, 100.01, 10.0))
    ax.set_xticks(pos)
    ax.set_xticklabels([f"{g}\n(n={n})" for g, n in zip(groups, counts)])
    ax.set_xlabel("剂量分组")
    ax.set_ylabel("细胞存活率 (%)")
    ax.set_title("细胞存活率分布：箱线图与原始样本点", loc="left", fontweight="bold", pad=9)

    ax.text(
        0.975,
        0.965,
        "箱体：Q1–Q3\n须：1.5 × IQR\n点：原始样本（jitter）\n每组 n = 26",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=7.0,
        linespacing=1.4,
        color="#34495E",
        bbox=dict(
            boxstyle="round,pad=0.36",
            facecolor="white",
            edgecolor="#C9D4DD",
            linewidth=0.55,
            alpha=0.93,
        ),
        zorder=8,
    )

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
            "template_id": "08_boxplot",
            "simulated_data": True,
            "random_seed": 42,
            "box_definition": "Q1-Q3 box, median line, whiskers at most extreme points within 1.5 x IQR",
            "raw_point_jitter": "uniform(-0.15, 0.15), numpy default_rng(42)",
            "groups": group_meta,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
