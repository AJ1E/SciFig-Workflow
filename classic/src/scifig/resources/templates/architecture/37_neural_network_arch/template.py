# 模板37：神经网络与 Transformer 结构图（可编辑矢量；同步 diagram.drawio）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from scifig import export_figure, setup_figure


def parse_args():
    p = argparse.ArgumentParser(description="Transformer 结构图（可编辑矢量）")
    p.add_argument("--data", default=None)
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def box(ax, x, y, w, h, text, fc, fs=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec="#333333", lw=1.3))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.3)


def varr(ax, x, y0, y1):
    ax.add_patch(FancyArrowPatch((x, y0), (x, y1), arrowstyle="-|>", mutation_scale=15,
                                 color="#333333", lw=1.5, shrinkA=1, shrinkB=1))


def build_fig(style):
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=155, height_mm=190, style=style,
                            cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    ax.set_xlim(0, 11); ax.set_ylim(0, 15); ax.set_aspect("equal"); ax.axis("off")
    cx, w = 2.7, 4.6
    # 自底向上: y 小在下
    box(ax, cx, 0.7, w, 0.95, "输出：Linear + Softmax", "#FBE8D3")
    box(ax, cx, 2.15, w, 0.95, "Add & Norm（输出归一化）", "#D9EFE3")
    # N x frame
    ax.add_patch(FancyBboxPatch((2.15, 3.55), 5.7, 6.05, boxstyle="round,pad=0.02,rounding_size=0.18",
                                fc="none", ec="#B84F0B", lw=1.8, linestyle=(0, (5, 3))))
    ax.text(7.85, 9.85, "N ×", fontsize=13, fontweight="bold", color="#B84F0B", ha="center",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#B84F0B"), zorder=6)
    box(ax, cx, 3.85, w, 0.85, "Add & Norm", "#D9EFE3", fs=10)
    box(ax, cx, 5.05, w, 0.95, "前馈网络 FFN\nLinear → ReLU → Linear", "#DCEBF5", fs=9.5)
    box(ax, cx, 6.45, w, 0.85, "Add & Norm", "#D9EFE3", fs=10)
    box(ax, cx, 7.65, w, 0.95, "Multi-Head Self-Attention\n(Q, K, V)", "#DCEBF5", fs=9.5)
    box(ax, cx, 8.95, w, 0.8, "Masked / 输入掩码（如适用）", "#E6E9EE", fs=9)
    box(ax, cx, 10.1, w, 0.95, "Embedding + 位置编码", "#DCEBF5")
    box(ax, cx, 11.45, w, 0.95, "输入 Token 序列 X", "#FBE8D3")
    # 主干竖箭头（自顶向下数据流：由上框底边指向下框顶边）
    for y0, y1 in [(11.45, 11.05), (10.1, 9.75), (8.95, 8.6), (7.65, 7.3), (6.45, 6.0), (5.05, 4.7), (3.85, 3.1), (2.15, 1.65)]:
        varr(ax, 5.0, y0, y1)
    # 残差跳连（左侧弧线）：MHA 输入 -> 其后 Add&Norm 输出；FFN 输入 -> 其后 Add&Norm 输出
    for (x0, y0), (x1, y1) in [((2.7, 8.35), (2.7, 6.9)), ((2.7, 5.75), (2.7, 4.3))]:
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=14,
                                     color="#1B8A6B", lw=1.6, connectionstyle="arc3,rad=0.45",
                                     shrinkA=1, shrinkB=2))
    ax.text(0.55, 7.5, "残差跳连\n+ 恒等映射", ha="center", va="center", fontsize=8.5, color="#1B8A6B", fontweight="bold")
    ax.text(0.55, 4.9, "残差跳连", ha="center", va="center", fontsize=8.5, color="#1B8A6B", fontweight="bold")
    # 张量形状（右侧）
    shapes = [(11.92, "[B, L]"), (10.57, "[B, L, D]"), (9.35, "[B, L, D]"), (8.35, "[B, L, D]"),
              (6.87, "[B, L, D]"), (5.52, "[B, L, D]"), (4.27, "[B, L, D]"), (2.62, "[B, L, D]"), (1.17, "[B, L, V]")]
    for y, s in shapes:
        ax.text(8.15, y, s, ha="left", va="center", fontsize=9, family="monospace", zorder=6,
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#AAAAAA"))
    ax.text(5.5, 13.55, "Transformer 编码器层结构（自顶向下数据流）", ha="center", fontsize=13, fontweight="bold")
    ax.text(5.5, 12.95, "B=批大小，L=序列长度，D=模型维度，V=词表大小；N× 框内模块重复堆叠 N 层", ha="center", fontsize=8.5, color="#555555")
    return fig


def main():
    args = parse_args()
    fig = build_fig(args.style)
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    here = Path(__file__).with_name("diagram.drawio")
    export_figure(fig, args.out, formats=formats, dpi=args.dpi,
                  data_files=str(here) if here.exists() else None,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "37_neural_network_arch", "editable_sources": ["diagram.drawio"]})


if __name__ == "__main__":
    main()
