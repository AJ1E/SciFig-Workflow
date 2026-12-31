"""Template 02 · 多算法折线图（颜色 + 线型 + 标记三重编码 + 末端直接标注）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟四种联邦学习算法随通信轮次的测试准确率变化。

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

from scifig import apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="多算法折线图模板（模拟数据演示）")
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv", help="输入 CSV 路径")
    parser.add_argument("--out", type=Path, default=Path("preview"), help="输出文件 stem")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名称")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = args.data.expanduser().resolve()
    df = pd.read_csv(data_path).sort_values("round").reset_index(drop=True)

    x = df["round"].to_numpy(dtype=float)
    algorithm_cols = [c for c in df.columns if c != "round"]
    if not algorithm_cols:
        raise ValueError("CSV 至少需要一个算法数值列（除 round 之外）。")

    palette = get_palette("scifig_v1", kind="categorical")
    linestyles = ["-", "--", "-.", ":"]
    markers = ["o", "s", "^", "D"]

    fig, ax = setup_figure(
        width_mm=144,
        height_mm=88,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")

    y_all: list[float] = []
    last_points: list[tuple[float, str, str]] = []
    for i, col in enumerate(algorithm_cols):
        y = df[col].to_numpy(dtype=float)
        y_all.extend(y.tolist())
        color = palette[i % len(palette)]
        ax.plot(
            x,
            y,
            color=color,
            linestyle=linestyles[i % len(linestyles)],
            marker=markers[i % len(markers)],
            markersize=4.0,
            markerfacecolor="white" if i % 2 == 0 else color,
            markeredgewidth=1.0,
            lw=1.55,
            label=col,
            zorder=3 + i,
        )
        last_points.append((float(y[-1]), col, color))

    # Right-end direct labels: extended x-range keeps all labels inside the axes,
    # avoiding both a separate legend and clipping at the figure edge.
    x_min, x_max = float(x.min()), float(x.max())
    x_span = x_max - x_min if x_max > x_min else 1.0
    label_x = x_max + 0.035 * x_span
    ax.set_xlim(x_min, x_max + 0.29 * x_span)
    for y_end, name, color in last_points:
        ax.text(
            label_x,
            y_end,
            name,
            color=color,
            fontsize=8.0,
            fontweight="bold",
            ha="left",
            va="center",
            zorder=6,
        )

    y_min, y_max = min(y_all), max(y_all)
    pad = max(1.0, (y_max - y_min) * 0.14)
    y_lo = float(np.floor((y_min - pad) / 5.0) * 5.0)
    y_hi = float(np.ceil((y_max + pad * 0.8) / 5.0) * 5.0)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xticks(np.arange(0.0, x_max + 0.01, 20.0))
    ax.set_yticks(np.arange(y_lo, y_hi + 0.01, 5.0))
    ax.set_xlabel("通信轮次 (round)")
    ax.set_ylabel("测试准确率 (%)")
    ax.set_title("多算法收敛性能对比", loc="left", fontweight="bold", pad=9)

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
            "template_id": "02_multi_algorithm_line",
            "simulated_data": True,
            "random_seed": 42,
            "encodings": ["color", "linestyle", "marker", "right_end_direct_label"],
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
