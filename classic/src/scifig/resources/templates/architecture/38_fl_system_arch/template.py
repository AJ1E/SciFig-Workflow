# 模板38：联邦学习系统架构图（可编辑矢量；同步 diagram.drawio）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from scifig import export_figure, setup_figure


def parse_args():
    p = argparse.ArgumentParser(description="联邦学习系统架构图")
    p.add_argument("--data", default=None)
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def box(ax, x, y, w, h, text, fc, fs=10, ec="#333333"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.14",
                                fc=fc, ec=ec, lw=1.4))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.35)


def varr(ax, x, y0, y1, down=True):
    y_from, y_to = (y0, y1) if down else (y1, y0)
    ax.add_patch(FancyArrowPatch((x, y_from), (x, y_to), arrowstyle="-|>", mutation_scale=16,
                                 color="#333333", lw=1.7, shrinkA=1, shrinkB=1))


def build_fig(style):
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=180, height_mm=120, style=style,
                            cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    ax.set_xlim(0, 14); ax.set_ylim(0, 9.5); ax.set_aspect("equal"); ax.axis("off")
    # 数据不出域边界（虚线大框，底部）
    ax.add_patch(FancyBboxPatch((0.5, 0.7), 13.0, 4.3, boxstyle="round,pad=0.02,rounding_size=0.2",
                                fc="#F4F8FB", ec="#09699E", lw=1.6, linestyle=(0, (6, 3))))
    ax.text(7.0, 4.62, "客户端本地域：原始数据不出设备（Non-IID 本地数据集 Dk）", ha="center",
            fontsize=10, fontweight="bold", color="#09699E")
    box(ax, 4.0, 6.3, 6.0, 1.9,
        "全局服务器（参数服务器）\n④ 加权聚合：w(t+1)=Σ(nk/n)·wk\n安全聚合 / 差分隐私（可选）",
        "#D9EFE3", fs=10.5)
    clients = [(1.0, "客户端 1\n② 本地 SGD（多轮）\n本地数据 D1（Non-IID）"),
               (5.3, "客户端 2\n② 本地 SGD（多轮）\n本地数据 D2（Non-IID）"),
               (9.6, "客户端 k  ⋯\n② 本地 SGD（多轮）\n本地数据 Dk（Non-IID）")]
    for x, t in clients:
        box(ax, x, 1.3, 3.4, 2.5, t, "#DCEBF5", fs=10)
    # ① 下发（左列向下） ③ 上传（右列向上）
    varr(ax, 2.4, 6.3, 3.95, down=True)
    ax.text(1.55, 5.45, "① 广播\nw(t)", ha="center", va="center", fontsize=10, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#999999"))
    varr(ax, 11.3, 6.3, 3.95, down=False)
    ax.text(12.25, 5.45, "③ 压缩 / 上传\nΔwk", ha="center", va="center", fontsize=10, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#999999"))
    # 轮次标注
    ax.text(7.0, 5.6, "一轮：下发 → 本地训练 → 上传 → 聚合 → 下一轮 t+1",
            ha="center", fontsize=9, color="#444444")
    ax.text(7.0, 9.15, "联邦学习系统架构：全局服务器 ↔ 异构客户端四步闭环", ha="center", fontsize=13, fontweight="bold")
    return fig


def main():
    args = parse_args()
    fig = build_fig(args.style)
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    here = Path(__file__).with_name("diagram.drawio")
    export_figure(fig, args.out, formats=formats, dpi=args.dpi,
                  data_files=str(here) if here.exists() else None,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "38_fl_system_arch", "editable_sources": ["diagram.drawio"]})


if __name__ == "__main__":
    main()
