"""Template 05 · 分组柱状图（均值 ± 1 SD + 零基线 + 纹理冗余编码）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 4 个任务 × 2 种方法 × 12 次重复的得分。柱高为重复实验均值，
误差棒为样本标准差（±1 SD，ddof = 1），不是标准误或置信区间。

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
from matplotlib.patches import Patch

from scifig import add_zero_line, apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="分组柱状图模板（模拟数据演示）")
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
    required = {"category", "method", "replicate", "score"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")

    df = df.dropna(subset=["category", "method", "replicate", "score"]).copy()
    category_order = list(dict.fromkeys(df["category"].astype(str).tolist()))
    method_order = list(dict.fromkeys(df["method"].astype(str).tolist()))
    if not category_order or not method_order:
        raise ValueError("CSV 中没有可用的 category 或 method。")
    if len(method_order) > 2:
        method_order = method_order[:2]
        df = df[df["method"].astype(str).isin(method_order)].copy()

    palette = get_palette("scifig_v1", kind="categorical")
    colors = [palette[0], palette[1]]
    hatches = ["", "///"]

    fig, ax = setup_figure(
        width_mm=144,
        height_mm=94,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")
    add_zero_line(ax, orientation="h")

    n_methods = len(method_order)
    bar_width = 0.34 if n_methods == 2 else 0.46
    x = np.arange(len(category_order), dtype=float)
    offsets = [-0.5 * bar_width, 0.5 * bar_width] if n_methods == 2 else [0.0]

    legend_handles = []
    n_per_cell: dict[str, dict[str, int]] = {}
    y_max_data = 0.0
    for i, method in enumerate(method_order):
        means, sds, counts = [], [], []
        method_counts: dict[str, int] = {}
        for cat in category_order:
            sub = df[(df["category"].astype(str) == cat) & (df["method"].astype(str) == method)]
            vals = sub["score"].to_numpy(dtype=float)
            n_cell = int(vals.size)
            mean = float(np.mean(vals)) if n_cell else float("nan")
            sd = float(np.std(vals, ddof=1)) if n_cell > 1 else 0.0
            means.append(mean)
            sds.append(sd)
            counts.append(n_cell)
            method_counts[cat] = n_cell
        n_per_cell[method] = method_counts
        means_arr = np.asarray(means, dtype=float)
        sds_arr = np.asarray(sds, dtype=float)
        pos = x + offsets[i] if n_methods == 2 else x
        bars = ax.bar(
            pos,
            means_arr,
            width=bar_width,
            color=colors[i % len(colors)],
            edgecolor="#263746" if hatches[i % len(hatches)] else "none",
            linewidth=0.55 if hatches[i % len(hatches)] else 0.0,
            hatch=hatches[i % len(hatches)] or None,
            yerr=sds_arr,
            error_kw=dict(ecolor="#263746", elinewidth=1.0, capsize=2.6, capthick=1.0),
            zorder=3,
            label=method,
        )
        legend_handles.append(
            Patch(
                facecolor=colors[i % len(colors)],
                edgecolor="#263746" if hatches[i % len(hatches)] else "none",
                linewidth=0.55 if hatches[i % len(hatches)] else 0.0,
                hatch=hatches[i % len(hatches)] or None,
                label=method,
            )
        )
        for rect, mean, sd in zip(bars, means_arr, sds_arr):
            if not np.isfinite(mean):
                continue
            top = mean + sd
            y_max_data = max(y_max_data, top)
            ax.text(
                rect.get_x() + rect.get_width() / 2.0,
                top + 1.8,
                f"{mean:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.3,
                color="#192E42",
                zorder=5,
            )

    y_hi = 100.0 if y_max_data <= 92.0 else float(np.ceil((y_max_data + 8.0) / 20.0) * 20.0)
    y_hi = max(y_hi, float(np.ceil((y_max_data + 8.0) / 10.0) * 10.0))
    ax.set_ylim(0.0, y_hi)
    ax.set_yticks(np.arange(0.0, y_hi + 0.01, 20.0))
    ax.set_xlim(float(x.min()) - 0.55, float(x.max()) + 0.55)
    ax.set_xticks(x)
    ax.set_xticklabels(category_order)
    ax.set_xlabel("评测任务")
    ax.set_ylabel("任务得分 (分)")
    ax.set_title(
        "多任务性能对比：均值 ± 1 SD\n每个方法 n = 12 次独立重复",
        loc="left",
        fontweight="bold",
        pad=9,
    )

    ax.legend(
        handles=legend_handles,
        loc="upper right",
        ncol=max(1, n_methods),
        frameon=True,
        facecolor="white",
        edgecolor="none",
        framealpha=0.94,
        fontsize=7.8,
        handlelength=1.9,
        columnspacing=1.2,
        handletextpad=0.55,
        borderpad=0.45,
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
            "template_id": "05_grouped_bar",
            "simulated_data": True,
            "random_seed": 42,
            "uncertainty": "mean +/- 1 sample standard deviation (ddof=1) across replicates",
            "n_per_method_category": n_per_cell,
            "zero_baseline": True,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
