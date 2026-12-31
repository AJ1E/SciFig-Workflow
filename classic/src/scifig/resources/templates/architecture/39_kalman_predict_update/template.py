# 模板39：卡尔曼滤波预测-更新闭环流程图（可编辑矢量；同步 diagram.drawio / diagram.dot）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from scifig import export_figure, setup_figure


def parse_args():
    p = argparse.ArgumentParser(description="卡尔曼滤波预测-更新闭环")
    p.add_argument("--data", default=None)
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def box(ax, x, y, w, h, text, fc, fs=10, ec="#333333", ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.14",
                                fc=fc, ec=ec, lw=1.4, linestyle=ls))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.35)


def arr(ax, p1, p2, color="#333333", ls="-"):
    st = (0, (4, 3)) if ls == "dashed" else "-"
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=15, color=color,
                                 lw=1.6, linestyle=st, shrinkA=1, shrinkB=1))


def build_fig(style):
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=185, height_mm=118, style=style,
                            cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    ax.set_xlim(0, 14); ax.set_ylim(0, 9); ax.set_aspect("equal"); ax.axis("off")
    # 主链：预测 -> 更新 -> 输出
    box(ax, 0.7, 5.6, 3.6, 2.1,
        "预测步（时间更新）\nx(k|k-1)=F·x(k-1|k-1)\nP(k|k-1)=FPFt+Q", "#DCEBF5", fs=10)
    box(ax, 5.2, 5.6, 3.9, 2.1,
        "更新步（量测更新）\n新息 vk=zk−H·x(k|k-1)\n增益 Kk → x(k|k), Pk", "#D9EFE3", fs=10)
    box(ax, 10.0, 5.6, 3.0, 2.1, "输出：状态估计\nx(k|k) + 协方差 Pk\n（供控制 / 监控使用）", "#FBE8D3", fs=10)
    arr(ax, (4.3, 6.65), (5.2, 6.65))
    arr(ax, (9.1, 6.65), (10.0, 6.65))
    ax.text(4.75, 7.05, "先验", ha="center", fontsize=9, fontweight="bold")
    # 量测输入（下方向上进入更新步）
    box(ax, 9.6, 1.55, 3.2, 1.35, "量测输入 zk\n（传感器观测）", "#E6E9EE", fs=10)
    arr(ax, (11.2, 2.9), (8.2, 5.6))
    ax.text(10.15, 4.55, "zk", fontsize=10, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))
    # 反馈回路（下行 + 左行 + 上行，含延迟 z^-1）
    ax.plot([7.15, 7.15], [5.6, 2.55], color="#333333", lw=1.6)
    ax.plot([7.15, 2.5], [2.55, 2.55], color="#333333", lw=1.6)
    ax.annotate("", xy=(2.5, 5.6), xytext=(2.5, 2.55),
                arrowprops=dict(arrowstyle="-|>", color="#333333", lw=1.6))
    box(ax, 4.95, 1.95, 1.65, 1.15, "延迟 z^-1\n下一时刻", "white", fs=9)
    ax.text(3.25, 4.15, "后验 →\n下轮预测", ha="center", va="center", fontsize=8.8, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))
    # AKF 自适应虚线支路（左下）：与延迟框保持充足间距，标签加白底防压线
    box(ax, 0.45, 0.35, 3.85, 1.45, "AKF 自适应（虚线·可选）\n由新息协方差估计 Rk、Qk", "white", fs=9.2, ec="#B84F0B", ls=(0, (4, 3)))
    ax.plot([1.45, 1.45], [1.80, 4.10], color="#B84F0B", lw=1.55, linestyle=(0, (4, 3)))
    arr(ax, (1.45, 4.10), (2.05, 5.6), color="#B84F0B", ls="dashed")
    ax.plot([3.35, 3.35], [1.80, 3.35], color="#B84F0B", lw=1.55, linestyle=(0, (4, 3)))
    arr(ax, (3.35, 3.35), (6.05, 5.6), color="#B84F0B", ls="dashed")
    ax.text(1.45, 3.70, "Qk", ha="center", va="center", fontsize=9.5, color="#B84F0B", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none"))
    ax.text(4.65, 4.45, "Rk", ha="center", va="center", fontsize=9.5, color="#B84F0B", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none"))
    ax.text(7.0, 8.55, "卡尔曼滤波：预测—更新闭环（每步由当前量测校正先验）", ha="center", fontsize=13, fontweight="bold")
    return fig


def main():
    args = parse_args()
    fig = build_fig(args.style)
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    here = Path(__file__).with_name("diagram.drawio")
    export_figure(fig, args.out, formats=formats, dpi=args.dpi,
                  data_files=str(here) if here.exists() else None,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "39_kalman_predict_update", "editable_sources": ["diagram.drawio", "diagram.dot"]})


if __name__ == "__main__":
    main()
