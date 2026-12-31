"""Template 03 · 带误差带的折线图（多随机种子均值 + 95% CI）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 2 种模型 × 10 个随机种子 × 20 个训练轮次的验证准确率。
阴影带含义：每个 epoch 跨随机种子的均值 ± 95% t 置信区间（双侧，df = n - 1）。

CLI:
    python template.py --data sample_data.csv --out preview \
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
from matplotlib.legend_handler import HandlerTuple
from matplotlib.patches import Patch
from scipy import stats as scipy_stats

from scifig import apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="带误差带的折线图模板（模拟数据演示）")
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
    required = {"epoch", "model", "seed", "val_accuracy"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")

    model_order = list(dict.fromkeys(df["model"].tolist()))
    if len(model_order) > 2:
        model_order = model_order[:2]
    palette = get_palette("scifig_v1", kind="categorical")
    colors = [palette[0], palette[1]]
    markers = ["o", "s"]

    fig, ax = setup_figure(
        width_mm=142,
        height_mm=90,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")

    legend_handles = []
    legend_labels = []
    band_extent: list[float] = []
    n_per_model: dict[str, int] = {}

    for i, model in enumerate(model_order):
        sub = df[df["model"] == model]
        n_seeds = int(sub["seed"].nunique())
        n_per_model[str(model)] = n_seeds
        grouped = sub.groupby("epoch")["val_accuracy"].agg(["mean", "std", "count"]).reset_index()
        grouped = grouped.sort_values("epoch")
        x = grouped["epoch"].to_numpy(dtype=float)
        mean = grouped["mean"].to_numpy(dtype=float)
        sd = grouped["std"].to_numpy(dtype=float)
        n = grouped["count"].to_numpy(dtype=float)
        t_crit = scipy_stats.t.ppf(0.975, df=np.maximum(n - 1, 1))
        ci = t_crit * sd / np.sqrt(np.maximum(n, 1))
        lo, hi = mean - ci, mean + ci
        band_extent.extend([float(lo.min()), float(hi.max())])

        color = colors[i % len(colors)]
        band = ax.fill_between(x, lo, hi, color=color, alpha=0.18, linewidth=0.0, zorder=2)
        (line,) = ax.plot(
            x,
            mean,
            color=color,
            lw=1.65,
            marker=markers[i % len(markers)],
            markersize=3.8,
            markerfacecolor="white",
            markeredgewidth=1.0,
            markevery=2,
            zorder=4 + i,
        )
        legend_handles.append((Patch(facecolor=color, alpha=0.25, edgecolor="none"), line))
        legend_labels.append(f"{model}：均值 ± 95% CI（n={n_seeds}）")

    ax.legend(
        legend_handles,
        legend_labels,
        handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
        loc="lower right",
        frameon=True,
        facecolor="white",
        edgecolor="none",
        framealpha=0.94,
        handlelength=2.6,
        borderpad=0.5,
    )

    y_min, y_max = min(band_extent), max(band_extent)
    pad = max(1.0, (y_max - y_min) * 0.10)
    y_lo = float(np.floor((y_min - pad) / 2.5) * 2.5)
    y_hi = float(np.ceil((y_max + pad) / 2.5) * 2.5)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xlim(float(df["epoch"].min()), float(df["epoch"].max()))
    ax.set_xticks(np.arange(2.0, float(df["epoch"].max()) + 0.01, 2.0))
    ax.set_yticks(np.arange(y_lo, y_hi + 0.01, 2.5))
    ax.set_xlabel("训练轮次 (epoch)")
    ax.set_ylabel("验证准确率 (%)")
    ax.set_title("多随机种子验证准确率（均值与 95% CI）", loc="left", fontweight="bold", pad=9)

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
            "template_id": "03_line_error_band",
            "simulated_data": True,
            "random_seed": 42,
            "uncertainty": "mean +/- 95% two-sided t confidence interval across seeds",
            "n_seeds_per_model": n_per_model,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
