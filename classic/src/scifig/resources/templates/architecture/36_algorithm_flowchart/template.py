# 模板36：算法流程图（可编辑矢量；同步 diagram.drawio / diagram.dot）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, Polygon
from scifig import export_figure, setup_figure

C1, C2, C3, C4 = "#09699E", "#1B8A6B", "#B84F0B", "#576373"


def parse_args():
    p = argparse.ArgumentParser(description="算法流程图（可编辑矢量）")
    p.add_argument("--data", default=None, help="可选，diagram.drawio 路径（本脚本为参数化重绘，不解析该文件）")
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def box(ax, x, y, w, h, text, fc, fs=10, diamond=False, ec="#333333"):
    if diamond:
        pts = [(x, y + h / 2), (x + w / 2, y + h), (x + w, y + h / 2), (x + w / 2, y)]
        ax.add_patch(Polygon(pts, closed=True, fc=fc, ec=ec, lw=1.3))
    else:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=fc, ec=ec, lw=1.3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.35)


def arrow(ax, p1, p2, label=None, lo="left", rad=0.0, color="#333333", ls="-"):
    ax.annotate("", xy=p2, xytext=p1,
                arrowprops=dict(arrowstyle="-|>", color=color, ls=ls, lw=1.5,
                                connectionstyle=f"arc3,rad={rad}", shrinkA=1, shrinkB=1))
    if label:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        dx = 0.28 if lo == "left" else -0.28
        ax.text(mx + dx, my, label, ha="center" if lo == "left" else "center", va="center",
                fontsize=9, color=color, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.9))


def build_fig(style):
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=150, height_mm=185, style=style,
                            cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    ax.set_xlim(0, 10); ax.set_ylim(0, 14); ax.set_aspect("equal"); ax.axis("off")
    cx, w = 2.9, 4.2
    box(ax, cx, 12.6, w, 0.95, "开始：输入数据 / 参数", "#DCEBF5", diamond=False)
    box(ax, cx, 11.1, w, 0.95, "数据预处理与合法性检查", "#DCEBF5")
    box(ax, cx, 9.6, w, 0.95, "初始化：θ₀、超参数、随机种子", "#DCEBF5")
    box(ax, cx, 7.7, w, 1.25, "迭代计算：更新参数 / 状态\n（记录损失与中间指标）", "#D9EFE3")
    box(ax, 3.05, 5.7, 3.9, 1.45, "满足收敛准则？\n或达最大迭代次数？", "#FBE8D3", diamond=True, fs=9.5)
    box(ax, cx, 4.15, w, 0.95, "后处理：评估、裁剪、保存结果", "#DCEBF5")
    box(ax, cx, 2.7, w, 0.95, "输出结果与运行日志", "#E6E9EE")
    arrow(ax, (5, 12.6), (5, 12.05))
    arrow(ax, (5, 11.1), (5, 10.55))
    arrow(ax, (5, 9.6), (5, 8.95))
    arrow(ax, (5, 7.7), (5, 7.15))
    # 否：左侧回路至迭代计算
    ax.plot([3.05, 1.4, 1.4, 2.9], [6.42, 6.42, 8.32, 8.32], color=C3, lw=1.5)
    ax.annotate("", xy=(2.9, 8.32), xytext=(1.4, 8.32),
                arrowprops=dict(arrowstyle="-|>", color=C3, lw=1.5))
    ax.text(1.25, 7.35, "否", ha="right", va="center", fontsize=10, color=C3, fontweight="bold")
    # 是：向下
    arrow(ax, (5, 5.7), (5, 5.1), label="是", lo="right")
    arrow(ax, (5, 4.15), (5, 3.65))
    ax.text(5, 1.55, "图例：处理框  ·  判断框（菱形）  ·  回路箭头表示迭代反馈\n修改文本/箭头请同步编辑 diagram.drawio（Draw.io 打开）",
            ha="center", va="center", fontsize=8.5, color="#555555")
    ax.set_title("算法流程图：迭代与收敛判断", fontsize=13, fontweight="bold", pad=10)
    return fig


def main():
    args = parse_args()
    fig = build_fig(args.style)
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    here = Path(__file__).with_name("diagram.drawio")
    export_figure(fig, args.out, formats=formats, dpi=args.dpi,
                  data_files=str(here) if here.exists() else None,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "36_algorithm_flowchart", "editable_sources": ["diagram.drawio", "diagram.dot"]})


if __name__ == "__main__":
    main()
