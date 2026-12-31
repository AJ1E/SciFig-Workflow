"""Template 15 — 相关性热力图（下三角掩膜 + 发散色带 + 自适应数值标注）。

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
from matplotlib.colors import Normalize

from scifig import (
    add_panel_labels,
    contrast_ratio,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "15_correlation_heatmap"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260315
VARIABLES = ("精度", "推理延迟", "模型大小", "吞吐量", "能耗", "参数量")
N_SAMPLES = 200
FIELDS = [f"v{i + 1}_{name}" for i, name in enumerate(VARIABLES)]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated multivariate sample CSV.

    Latent factors induce a realistic correlation structure: a "capability"
    factor raises accuracy and size, an "efficiency" factor lowers latency,
    energy and parameters, plus small independent noise per variable.
    """
    rng = np.random.default_rng(DATA_SEED)
    n = N_SAMPLES
    capability = rng.normal(0.0, 1.0, size=n)
    efficiency = rng.normal(0.0, 1.0, size=n)

    acc = 82.0 + 4.5 * capability + rng.normal(0.0, 1.8, size=n)
    latency = 55.0 - 9.0 * efficiency + 2.0 * capability + rng.normal(0.0, 4.0, size=n)
    size = 90.0 + 14.0 * capability - 5.0 * efficiency + rng.normal(0.0, 6.0, size=n)
    throughput = 480.0 + 55.0 * efficiency - 20.0 * capability + rng.normal(0.0, 25.0, size=n)
    energy = 12.0 - 1.6 * efficiency + 0.5 * capability + rng.normal(0.0, 0.8, size=n)
    params = 24.0 + 5.0 * capability - 1.5 * efficiency + rng.normal(0.0, 2.0, size=n)

    columns = (acc, latency, size, throughput, energy, params)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for row in zip(*columns):
            writer.writerow([round(float(v), 4) for v in row])


def load_data(path: Path) -> np.ndarray:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    values = np.array([[float(r[c]) for c in FIELDS] for r in rows], dtype=float)
    if values.shape[0] < 3:
        raise ValueError("样本行数过少，无法计算有意义的 Pearson 相关。")
    return values


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(values: np.ndarray, style: str = "chinese_academic"):
    corr = np.corrcoef(values, rowvar=False)
    n = corr.shape[0]
    mask = np.triu(np.ones_like(corr, dtype=bool), k=1)  # hide strict upper triangle
    plot_mat = np.where(mask, np.nan, corr)

    base_cmap = get_palette("vik", kind="diverging")
    if not hasattr(base_cmap, "__call__"):
        base_cmap = plt.get_cmap("RdBu_r")
    cmap = base_cmap
    norm = Normalize(vmin=-1.0, vmax=1.0)

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=112.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    # pcolormesh draws cell borders only where cells exist, so the masked
    # upper triangle stays clean (an axis-wide grid would bleed into it).
    plot_mat = np.ma.masked_where(mask, corr)
    mesh = ax.pcolormesh(
        np.arange(n + 1), np.arange(n + 1), plot_mat,
        cmap=cmap, norm=norm,
        edgecolors="white", linewidth=1.1,
    )
    cbar = fig.colorbar(mesh, ax=ax, shrink=0.82, pad=0.02)
    cbar.set_label("Pearson 相关系数 r", fontsize=7.6)
    cbar.ax.tick_params(labelsize=7.0)
    cbar.outline.set_visible(False)

    # Cell annotations with contrast-adaptive text color.
    for i in range(n):
        for j in range(n):
            if mask[i, j]:
                continue
            rgba = cmap(norm(corr[i, j]))
            cell_hex = "#{:02X}{:02X}{:02X}".format(
                int(round(rgba[0] * 255)),
                int(round(rgba[1] * 255)),
                int(round(rgba[2] * 255)),
            )
            tcol = "#FFFFFF" if contrast_ratio(cell_hex, "#FFFFFF") >= 2.5 else "#1B2733"
            ax.text(
                j + 0.5, i + 0.5, f"{corr[i, j]:+.2f}",
                ha="center", va="center", fontsize=7.4, color=tcol,
            )

    ax.set_xlim(0, n)
    ax.set_ylim(n, 0)          # row 0 at the top
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks(np.arange(n) + 0.5)
    ax.set_yticks(np.arange(n) + 0.5)
    ax.set_xticklabels(VARIABLES, rotation=38, ha="right")
    ax.set_yticklabels(VARIABLES)
    ax.set_title("变量相关性矩阵（下三角）")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)

    add_panel_labels(ax, style="lowercase_bold", x=-0.16)
    fig.suptitle("相关性热力图：以零为中心的发散色带（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="相关性热力图模板：下三角掩膜 + cmc.vik 发散色带 + 对比自适应标注",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（每列一个数值变量）")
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

    values = load_data(data_path)
    fig = build_figure(values, style=args.style)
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
