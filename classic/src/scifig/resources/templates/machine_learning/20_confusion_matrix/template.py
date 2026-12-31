"""Template 20 — 混淆矩阵（行归一化百分比 + 原始计数 + 感知均匀色带 + 自适应文字）。

sample_data.csv 为固定随机种子生成的模拟合成数据，仅用于演示模板样式与流程，
不代表任何真实论文或实验结果（详见 README.md「模拟数据声明」）。
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from scifig import (
    add_panel_labels,
    contrast_ratio,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "20_confusion_matrix"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260320
CLASSES = ("飞机", "汽车", "鸟类", "猫", "鹿")
CONFUSION = np.array([
    [460,  14,  15,   6,   5],
    [ 10, 452,   2,  12,  24],
    [ 22,   4, 398,  52,  24],
    [ 12,  28,  41, 366,  53],
    [  8,  18,  18,  46, 410],
])
FIELDS = ["y_true", "y_pred"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write per-sample predictions consistent with CONFUSION."""
    rng = np.random.default_rng(DATA_SEED)
    n = CONFUSION.shape[0]
    pairs: list[tuple[int, int]] = []
    for i in range(n):
        for j in range(n):
            pairs.extend([(i, j)] * int(CONFUSION[i, j]))
    rng.shuffle(pairs)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for i, j in pairs:
            writer.writerow([CLASSES[i], CLASSES[j]])


def load_data(path: Path) -> tuple[np.ndarray, list[str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    labels = sorted({str(r["y_true"]).strip() for r in rows} | {str(r["y_pred"]).strip() for r in rows})
    idx = {name: k for k, name in enumerate(labels)}
    cm = np.zeros((len(labels), len(labels)), dtype=int)
    for r in rows:
        cm[idx[str(r["y_true"]).strip()], idx[str(r["y_pred"]).strip()]] += 1
    if cm.sum() == 0:
        raise ValueError("CSV 中没有有效数据行。")
    return cm, labels


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(cm: np.ndarray, labels: list[str], style: str = "chinese_academic"):
    n = cm.shape[0]
    row_sums = cm.sum(axis=1, keepdims=True)
    norm = cm / np.maximum(row_sums, 1)

    cmap = get_palette("cividis", kind="sequential")
    if not hasattr(cmap, "__call__"):
        cmap = plt.get_cmap("viridis")

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=118.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    # pcolormesh keeps the cells square and draws borders only where cells exist.
    mesh = ax.pcolormesh(
        np.arange(n + 1), np.arange(n + 1), norm,
        cmap=cmap, vmin=0.0, vmax=1.0,
        edgecolors="white", linewidth=1.1,
    )
    cbar = fig.colorbar(mesh, ax=ax, shrink=0.80, pad=0.03)
    cbar.set_label("行归一化比例 (召回率)", fontsize=7.6)
    cbar.ax.tick_params(labelsize=7.0)
    cbar.outline.set_visible(False)

    for i in range(n):
        for j in range(n):
            rgba = cmap(norm[i, j])
            cell_hex = "#{:02X}{:02X}{:02X}".format(
                int(round(rgba[0] * 255)),
                int(round(rgba[1] * 255)),
                int(round(rgba[2] * 255)),
            )
            tcol = "#FFFFFF" if contrast_ratio(cell_hex, "#FFFFFF") >= 2.5 else "#1B2733"
            ax.text(
                j + 0.5, i + 0.5, f"{norm[i, j] * 100:.1f}%\n({cm[i, j]:d})",
                ha="center", va="center", fontsize=7.3, color=tcol, linespacing=1.25,
            )

    ax.set_xlim(0, n)
    ax.set_ylim(n, 0)          # row 0 at the top
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks(np.arange(n) + 0.5)
    ax.set_yticks(np.arange(n) + 0.5)
    ax.set_xticklabels(labels, rotation=38, ha="right")
    ax.set_yticklabels(labels)
    ax.set_xlabel("预测类别")
    ax.set_ylabel("真实类别")
    acc = float(np.trace(cm)) / float(cm.sum())
    ax.set_title(f"总体准确率 = {acc * 100:.1f}%（N = {int(cm.sum())}）")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)

    add_panel_labels(ax, style="lowercase_bold", x=-0.16)
    fig.suptitle("混淆矩阵：行归一化比例 + 原始计数（模拟数据）", fontsize=10.0)
    return fig

    add_panel_labels(ax, style="lowercase_bold", x=-0.16)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="混淆矩阵模板：行归一化百分比 + 原始计数 + 自适应反白文字",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（y_true,y_pred 逐样本长格式；或预汇总矩阵）")
    parser.add_argument("--out", type=Path, default=Path("preview"),
                        help="输出文件stem（不含扩展名），默认生成到当前目录 preview.*")
    parser.add_argument("--style", default="chinese_academic",
                        help="scifig 注册样式名（registry/styles.yaml）")
    parser.add_argument("--formats", default="png,svg,pdf",
                        help="逗号分隔的导出格式 png/svg/pdf/eps/tiff")
    parser.add_argument("--dpi", type=int, default=300, help="位图导出 DPI")
    args = parser.parse_args(argv)

    data_path = args.data.expanduser()
    if not data_path.is_file():
        raise FileNotFoundError(data_path)
    out_stem = args.out.expanduser()
    out_stem.parent.mkdir(parents=True, exist_ok=True)

    cm, labels = load_data(data_path)
    fig = build_figure(cm, labels, style=args.style)
    formats = [f.strip().lower() for f in str(args.formats).split(",") if f.strip()]
    result = export_figure(
        fig, out_stem, formats=formats, dpi=int(args.dpi),
        data_files=[data_path], script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta={
            "template_id": TEMPLATE_ID,
            "data_provenance": SIMULATED_NOTE,
            "data_seed": DATA_SEED,
        },
    )
    for warning in result.get("warnings", []):
        print(f"[{TEMPLATE_ID}] LAYOUT WARNING: {warning['message']}", file=sys.stderr)
    print(f"[{TEMPLATE_ID}] outputs: " + ", ".join(sorted(result["outputs"].values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
