"""Template 01 · 单变量折线图（传感器阶跃响应与阈值穿越）

模拟数据（固定随机种子，非真实实验结果）。数据由 ``sample_data.csv`` 提供，
随机种子为 42，仅用于演示期刊级单变量折线图的版式与标注方式。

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
    parser = argparse.ArgumentParser(description="单变量折线图模板（模拟数据演示）")
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv", help="输入 CSV 路径")
    parser.add_argument("--out", type=Path, default=Path("preview"), help="输出文件 stem（默认当前目录 preview）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名称")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率（默认 300）")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = args.data.expanduser().resolve()
    df = pd.read_csv(data_path).sort_values("time_s").reset_index(drop=True)

    x = df["time_s"].to_numpy(dtype=float)
    y = df["response_mV"].to_numpy(dtype=float)
    threshold = float(df["threshold_mV"].iloc[0])

    palette = get_palette("scifig_v1", kind="categorical")
    line_color = palette[0]
    accent = palette[1]

    fig, ax = setup_figure(
        width_mm=140,
        height_mm=88,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="y")

    ax.plot(
        x,
        y,
        color=line_color,
        lw=1.8,
        marker="o",
        markersize=3.0,
        markevery=5,
        markerfacecolor="white",
        markeredgewidth=0.9,
        label="实测响应",
        zorder=3,
    )
    ax.axhline(
        threshold,
        color=accent,
        ls="--",
        lw=1.2,
        label=f"目标阈值 {threshold:.0f} mV",
        zorder=2,
    )

    crossed = df.index[df["response_mV"] >= threshold]
    if len(crossed) > 0:
        idx = int(crossed[0])
        milestone_note = f"关键节点：t = {x[idx]:.1f} s\n首次越过 {threshold:.0f} mV 阈值"
    else:
        idx = int(np.argmax(y))
        milestone_note = f"峰值节点：t = {x[idx]:.1f} s\n响应 {y[idx]:.1f} mV（未越阈值）"

    ax.scatter(
        [x[idx]],
        [y[idx]],
        s=52,
        color=accent,
        edgecolor="white",
        linewidth=0.9,
        zorder=5,
    )
    ax.annotate(
        milestone_note,
        xy=(x[idx], y[idx]),
        xytext=(0.57, 0.22),
        textcoords="axes fraction",
        ha="left",
        va="bottom",
        fontsize=7.8,
        color="#192E42",
        bbox=dict(boxstyle="round,pad=0.38", facecolor="white", edgecolor="#C9D4DD", linewidth=0.6, alpha=0.96),
        arrowprops=dict(arrowstyle="-|>", color="#52606D", lw=0.9, shrinkA=2, shrinkB=5, mutation_scale=8),
        zorder=6,
    )

    ax.set_xlim(float(x.min()) - 0.15, float(x.max()) + 0.25)
    y_top = float(np.ceil(max(float(y.max()), threshold) * 1.10 / 20.0) * 20.0)
    ax.set_ylim(0.0, y_top)
    # Explicit ticks kept inside view limits so no stale off-view tick text is measured.
    ax.set_xticks(np.arange(0.0, float(x.max()) + 0.01, 2.0))
    ax.set_yticks(np.arange(0.0, y_top + 0.01, 20.0))
    ax.set_xlabel("时间 t (s)")
    ax.set_ylabel("响应幅值 (mV)")
    ax.set_title("传感器阶跃响应与阈值穿越", loc="left", fontweight="bold", pad=9)
    ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="none", framealpha=0.92)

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
            "template_id": "01_single_line",
            "simulated_data": True,
            "random_seed": 42,
            "threshold_mV": threshold,
            "milestone_time_s": float(x[idx]),
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
