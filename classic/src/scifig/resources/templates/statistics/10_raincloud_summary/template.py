"""Template 10 · 雨云图 + 右侧均值 [95% bootstrap CI] 汇总列

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 4 种方法各 64 个得分观测。每行由三部分组成：
上方半小提琴核密度（高斯 KDE，在数据最小/最大值处截断 cut=0）、
中间深色均值点与 95% percentile bootstrap 置信区间横线（5000 次重抽样，seed=42）、
下方确定性抖动的原始样本点；右侧对齐列出「均值 [95% CI]」。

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
from scipy.stats import gaussian_kde

from scifig import (
    apply_clean_grid,
    bootstrap_ci,
    export_figure,
    get_palette,
    setup_figure,
)


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="雨云图 + 汇总列模板（模拟数据演示）")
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
    required = {"group", "score"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")
    df = df.dropna(subset=["group", "score"]).copy()
    df["group"] = df["group"].astype(str)
    df["score"] = df["score"].astype(float)

    groups = list(dict.fromkeys(df["group"].tolist()))
    if not groups:
        raise ValueError("CSV 中没有可用的分组。")
    if len(groups) > 6:
        groups = groups[:6]
        df = df[df["group"].isin(groups)].copy()
    n_groups = len(groups)
    counts = {g: int((df["group"] == g).sum()) for g in groups}
    if min(counts.values()) < 5:
        raise ValueError("每个分组至少需要 5 个观测值才能稳定估计核密度与 bootstrap CI。")

    palette = get_palette("scifig_v1", kind="categorical")
    color_cycle = [palette[0], palette[5], palette[4], palette[1], palette[2], palette[3]]
    colors = [color_cycle[i % len(color_cycle)] for i in range(n_groups)]

    fig, ax = setup_figure(
        width_mm=152,
        height_mm=108,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="x")

    # First group on top: y decreases with group index.
    y_centers = [float(n_groups - 1 - i) for i in range(n_groups)]
    rng = np.random.default_rng(42)
    group_meta: dict[str, dict[str, object]] = {}
    x_min_all = float(df["score"].min())
    x_max_all = float(df["score"].max())
    summary_x = max(102.0, float(np.ceil((x_max_all + 2.0) / 2.0) * 2.0))

    for group, color, yc in zip(groups, colors, y_centers):
        vals = df.loc[df["group"] == group, "score"].to_numpy(dtype=float)
        if np.std(vals, ddof=1) <= 0:
            raise ValueError(f"分组 {group!r} 的得分方差为 0，无法估计核密度。")

        # Half violin ("cloud") above the row center, truncated to observed data range.
        grid = np.linspace(float(vals.min()), float(vals.max()), 240)
        density = gaussian_kde(vals, bw_method="scott")(grid)
        density = density / float(density.max())
        cloud_base = yc + 0.13
        cloud_height = 0.30 * density
        ax.fill_between(
            grid,
            cloud_base,
            cloud_base + cloud_height,
            color=color,
            alpha=0.58,
            linewidth=0.0,
            zorder=3,
        )
        ax.plot(grid, cloud_base + cloud_height, color=color, lw=0.95, zorder=4)

        # Raw observations ("rain") with deterministic vertical jitter below the cloud.
        jitter = rng.uniform(-0.09, 0.09, size=vals.size)
        ax.scatter(
            vals,
            yc - 0.23 + jitter,
            s=10,
            color=color,
            alpha=0.56,
            edgecolors="white",
            linewidths=0.22,
            zorder=5,
        )

        # Mean dot + 95% percentile bootstrap CI horizontal error bar.
        est, lo, hi = bootstrap_ci(vals, n_resamples=5000, ci=0.95, seed=42)
        y_mid = yc + 0.02
        ax.errorbar(
            [est],
            [y_mid],
            xerr=np.array([[est - lo], [hi - est]], dtype=float),
            fmt="none",
            ecolor="#192E42",
            elinewidth=1.2,
            capsize=2.8,
            capthick=1.0,
            zorder=6,
        )
        ax.scatter(
            [est],
            [y_mid],
            s=36,
            color="#192E42",
            edgecolors="white",
            linewidths=0.8,
            zorder=7,
        )

        # Right-hand aligned summary column.
        ax.text(
            summary_x,
            yc,
            f"{est:.1f} [{lo:.1f}, {hi:.1f}]",
            ha="left",
            va="center",
            fontsize=7.4,
            color="#192E42",
            fontweight="bold" if group == groups[-1] else "normal",
            zorder=8,
        )
        group_meta[group] = {
            "n": int(vals.size),
            "mean": round(float(est), 3),
            "ci95_low": round(float(lo), 3),
            "ci95_high": round(float(hi), 3),
            "median": round(float(np.median(vals)), 3),
            "sd": round(float(np.std(vals, ddof=1)), 3),
            "kde_bw_method": "scott",
            "kde_truncated_to": [round(float(vals.min()), 3), round(float(vals.max()), 3)],
        }

    # Column header sits above the summary column inside the top margin.
    ax.text(
        summary_x,
        n_groups - 1 + 0.58,
        "均值 [95% CI]",
        ha="left",
        va="center",
        fontsize=7.5,
        fontweight="bold",
        color="#192E42",
        zorder=8,
    )

    x_lo = float(np.floor((x_min_all - 5.0) / 5.0) * 5.0)
    x_lo = max(0.0, x_lo)
    x_hi = summary_x + 26.0
    y_lo = -0.60
    y_hi = n_groups - 1 + 0.72
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xticks(np.arange(float(np.ceil(x_lo / 10.0) * 10.0), 100.01, 10.0))
    ax.set_yticks(y_centers)
    ax.set_yticklabels(groups, fontsize=8.0)
    tick_labels = ax.get_yticklabels()
    if tick_labels:
        tick_labels[-1].set_fontweight("bold")
        tick_labels[-1].set_color("#B84F0B")
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("综合得分 (分)")
    ax.set_ylabel("")
    ax.set_title(
        "各方法得分分布与均值 95% bootstrap CI（n = 64/组）",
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
            "template_id": "10_raincloud_summary",
            "simulated_data": True,
            "random_seed": 42,
            "raincloud": {
                "kde": "scipy.stats.gaussian_kde, bw_method='scott', grid from min to max (cut=0)",
                "cloud_height_max": 0.30,
                "raw_point_jitter": "uniform(-0.09, 0.09) in y data units, numpy default_rng(42)",
                "summary_marker": "mean dot + 95% percentile bootstrap CI (5000 resamples, seed=42)",
            },
            "groups": group_meta,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
