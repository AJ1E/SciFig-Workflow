# 模板40：数据处理与训练推理全流程图（可编辑矢量；同步 diagram.drawio）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from scifig import export_figure, setup_figure


def parse_args():
    p = argparse.ArgumentParser(description="数据处理与训练推理全流程")
    p.add_argument("--data", default=None)
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def box(ax, x, y, w, h, text, fc, fs=10, ec="#333333", ls="-"):
    style = (0, (5, 3)) if ls == "dashed" else "-"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.14",
                                fc=fc, ec=ec, lw=1.4, linestyle=style))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, linespacing=1.32)


def harr(ax, x0, x1, y, dashed=False, color="#333333"):
    st = (0, (4, 3)) if dashed else "-"
    ax.add_patch(FancyArrowPatch((x0, y), (x1, y), arrowstyle="-|>", mutation_scale=15, color=color,
                                 lw=1.6, linestyle=st, shrinkA=1, shrinkB=1))


def build_fig(style):
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=185, height_mm=125, style=style,
                            cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    ax.set_xlim(0, 15); ax.set_ylim(0, 10); ax.set_aspect("equal"); ax.axis("off")
    ax.text(7.5, 9.55, "数据处理与训练—推理全流程（实线=离线训练，虚线=在线推理）", ha="center", fontsize=13, fontweight="bold")
    # ---- 上行：离线训练（实线）----
    ax.text(0.35, 8.55, "离线训练（实线）", fontsize=10, fontweight="bold", color="#09699E")
    y1 = 6.9
    box(ax, 0.4, y1, 2.5, 1.25, "原始数据\n采集 / 入库", "#DCEBF5", fs=9.5)
    # 防泄漏切分框
    ax.add_patch(FancyBboxPatch((3.25, y1 - 0.12), 3.55, 1.5, boxstyle="round,pad=0.02,rounding_size=0.14",
                                fc="#FFF3E8", ec="#C1272D", lw=1.7, linestyle=(0, (6, 3))))
    ax.text(3.9, y1 + 0.42, "Train", ha="center", va="center", fontsize=8.5, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="#FBE8D3", ec="#C1272D"))
    ax.text(5.02, y1 + 0.42, "Val", ha="center", va="center", fontsize=8.5, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="#E6E9EE", ec="#999999"))
    ax.text(6.18, y1 + 0.42, "Test", ha="center", va="center", fontsize=8.5, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", fc="#E6E9EE", ec="#999999"))
    ax.text(5.02, y1 + 1.08, "按主体切分 · 禁止跨集拟合", ha="center", fontsize=8, color="#C1272D", fontweight="bold")
    box(ax, 7.15, y1, 2.5, 1.25, "模型训练\n仅用 Train 集拟合", "#D9EFE3", fs=9.5)
    box(ax, 10.0, y1, 2.5, 1.25, "验证 / 早停\n仅用 Val 集选择", "#D9EFE3", fs=9.5)
    box(ax, 12.85, y1, 1.85, 1.25, "最终评估\nTest 仅评一次", "#FBE8D3", fs=9.5)
    harr(ax, 2.9, 3.25, y1 + 0.62)
    harr(ax, 6.8, 7.15, y1 + 0.62)
    harr(ax, 9.65, 10.0, y1 + 0.62)
    harr(ax, 12.5, 12.85, y1 + 0.62)
    # 冻结权重（训练行下方中部）
    box(ax, 10.0, 4.85, 2.5, 1.25, "冻结权重\nFrozen Weights", "#FBE8D3", fs=10, ec="#B84F0B")
    ax.add_patch(FancyArrowPatch((11.25, 6.9), (11.25, 6.12), arrowstyle="-|>", mutation_scale=15,
                                 color="#B84F0B", lw=1.7, shrinkA=1, shrinkB=1))
    ax.text(14.9, 6.55, "选定最佳 checkpoint", fontsize=8.5, color="#B84F0B", ha="right")
    # ---- 下行：在线推理（虚线）----
    ax.text(0.35, 4.3, "在线推理（虚线）", fontsize=10, fontweight="bold", color="#B84F0B")
    y2 = 2.3
    box(ax, 0.4, y2, 2.5, 1.25, "在线请求\n实时数据", "white", fs=9.5, ec="#B84F0B", ls="dashed")
    box(ax, 3.25, y2, 2.5, 1.25, "预处理\n与训练一致", "white", fs=9.5, ec="#B84F0B", ls="dashed")
    box(ax, 6.1, y2, 2.5, 1.25, "冻结模型推理\n（不更新参数）", "white", fs=9.5, ec="#B84F0B", ls="dashed")
    box(ax, 8.95, y2, 2.5, 1.25, "输出与后处理\n预测 / 告警", "white", fs=9.5, ec="#B84F0B", ls="dashed")
    box(ax, 11.8, y2, 2.9, 1.25, "监控与漂移检测\n异常回流离线迭代", "white", fs=9.5, ec="#B84F0B", ls="dashed")
    x = 2.9
    for a, b in [(2.9, 3.25), (5.75, 6.1), (8.6, 8.95), (11.45, 11.8)]:
        harr(ax, a, b, y2 + 0.62, dashed=True, color="#B84F0B")
    # 冻结权重交接（垂直虚线）
    ax.add_patch(FancyArrowPatch((11.25, 4.85), (7.35, 3.55), arrowstyle="-|>", mutation_scale=15,
                                 color="#B84F0B", lw=1.6, linestyle=(0, (4, 3)),
                                 connectionstyle="arc3,rad=-0.18", shrinkA=1, shrinkB=1))
    ax.text(12.75, 5.45, "权重交接（冻结）", fontsize=9, color="#B84F0B", fontweight="bold", ha="left", va="center",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))
    # 防泄漏说明
    ax.text(7.5, 0.85, "防泄漏边界：归一化统计量、特征选择与调参仅由 Train（选择经 Val）决定；Test 与在线数据不得反向拟合",
            ha="center", fontsize=9, color="#C1272D", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.35", fc="#FFF3E8", ec="#C1272D"))
    return fig


def main():
    args = parse_args()
    fig = build_fig(args.style)
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    here = Path(__file__).with_name("diagram.drawio")
    export_figure(fig, args.out, formats=formats, dpi=args.dpi,
                  data_files=str(here) if here.exists() else None,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "40_data_train_infer_pipeline", "editable_sources": ["diagram.drawio"]})


if __name__ == "__main__":
    main()
