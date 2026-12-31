"""Template 09 · 小提琴图（截断核密度 + Q1–Q3 白线 + 中位数白点）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟两种方案各 140 个观测：方案 A 为单峰分布，方案 B 为双峰分布。
小提琴宽度按各组最大密度归一化（density_norm="width"），核密度在数据最小/最大值处截断
（cut = 0），带宽 bw_adjust = 0.35；白色粗线表示 Q1–Q3，白点表示中位数。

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
import seaborn as sns

from scifig import apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="小提琴图模板（模拟数据演示）")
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
    required = {"group", "value"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")
    df = df.dropna(subset=["group", "value"]).copy()
    df["group"] = df["group"].astype(str)
    df["value"] = df["value"].astype(float)
    groups = list(dict.fromkeys(df["group"].tolist()))
    if len(groups) == 0:
        raise ValueError("CSV 中没有可用的分组。")
    if len(groups) > 5:
        groups = groups[:5]
        df = df[df["group"].isin(groups)].copy()

    palette = get_palette("scifig_v1", kind="categorical")
    color_cycle = [palette[0], palette[1], palette[2], palette[3], palette[4]]
    color_map = {g: color_cycle[i % len(color_cycle)] for i, g in enumerate(groups)}

    counts = {g: int((df["group"] == g).sum()) for g in groups}
    if min(counts.values()) < 3:
        raise ValueError("每个分组至少需要 3 个观测值才能估计核密度。")

    fig, ax = setup_figure(
        width_mm=134,
        height_mm=98,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")

    sns.violinplot(
        data=df,
        x="group",
        y="value",
        hue="group",
        order=groups,
        hue_order=groups,
        palette=color_map,
        dodge=False,
        width=0.72,
        inner=None,
        cut=0,
        density_norm="width",
        bw_adjust=0.35,
        gridsize=200,
        saturation=0.88,
        linewidth=0.9,
        legend=False,
        ax=ax,
    )
    # Soften fills so the white summary glyphs remain crisp.
    for coll in ax.collections:
        coll.set_alpha(0.70)

    group_meta: dict[str, dict[str, float]] = {}
    for i, group in enumerate(groups):
        vals = df.loc[df["group"] == group, "value"].to_numpy(dtype=float)
        q1, median, q3 = np.percentile(vals, [25.0, 50.0, 75.0])
        ax.plot(
            [float(i), float(i)],
            [float(q1), float(q3)],
            color="white",
            linewidth=3.2,
            solid_capstyle="round",
            zorder=5,
        )
        ax.scatter(
            [float(i)],
            [float(median)],
            s=32,
            color="white",
            edgecolors="#263746",
            linewidths=0.9,
            zorder=6,
        )
        group_meta[group] = {
            "n": int(vals.size),
            "mean": round(float(np.mean(vals)), 3),
            "sd": round(float(np.std(vals, ddof=1)), 3),
            "min": round(float(vals.min()), 3),
            "q1": round(float(q1), 3),
            "median": round(float(median), 3),
            "q3": round(float(q3), 3),
            "max": round(float(vals.max()), 3),
            "iqr": round(float(q3 - q1), 3),
        }

    y_min = float(df["value"].min())
    y_max = float(df["value"].max())
    y_lo = max(0.0, float(np.floor((y_min - 4.0) / 10.0) * 10.0))
    y_hi = float(np.ceil((y_max + 4.0) / 10.0) * 10.0)
    ax.set_ylim(y_lo, y_hi)
    ax.set_yticks(np.arange(y_lo, y_hi + 0.01, 10.0))
    ax.set_xlim(-0.55, len(groups) - 1 + 0.55)
    ax.set_xticks(np.arange(len(groups), dtype=float))
    ax.set_xticklabels([f"{g}\n(n={counts[g]})" for g in groups])
    ax.set_xlabel("方案分组")
    ax.set_ylabel("指标值 (分)")
    ax.set_title(
        "方案 A（单峰）与方案 B（双峰）分布对比\n宽度 ∝ 核密度（cut = 0）；白线 Q1–Q3；白点中位数",
        loc="left",
        fontweight="bold",
        pad=9,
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
            "template_id": "09_violin",
            "simulated_data": True,
            "random_seed": 42,
            "violin": {
                "kernel": "gaussian KDE (seaborn)",
                "cut": 0,
                "bw_adjust": 0.35,
                "density_norm": "width",
                "inner": "none",
                "summary_glyphs": "white Q1-Q3 line; white dot at median with dark edge",
            },
            "groups": group_meta,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
