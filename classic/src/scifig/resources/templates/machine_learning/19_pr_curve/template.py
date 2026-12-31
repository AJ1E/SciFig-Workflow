"""Template 19 — PR 曲线对比（浅灰等 F1 等值线 + 图例 AP 值）。

sample_data.csv 为固定随机种子生成的模拟合成数据（逐样本分数），仅用于演示
模板样式与流程，不代表任何真实论文或实验结果（详见 README.md「模拟数据声明」）。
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
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "19_pr_curve"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260319
N_NEG = 2400   # imbalanced: far more negatives than positives
N_POS = 240
FIELDS = ["model", "y_true", "score"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write simulated per-sample anomaly scores (10:1 imbalance)."""
    rng = np.random.default_rng(DATA_SEED)
    y = np.concatenate([np.zeros(N_NEG), np.ones(N_POS)]).astype(int)
    spec = {
        "Isolation Forest": (2.60, 1.00),
        "AutoEncoder": (2.10, 0.95),
        "DeepSVDD": (1.55, 0.90),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for model, (sep, scale) in spec.items():
            s = np.where(
                y == 1,
                rng.normal(sep, scale, size=y.size),
                rng.normal(0.0, 1.0, size=y.size),
            )
            p = 1.0 / (1.0 + np.exp(-(s - s.mean()) / max(s.std(), 1e-9)))
            order = rng.permutation(y.size)
            for i in order:
                writer.writerow([model, int(y[i]), round(float(p[i]), 6)])


def load_data(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    data: dict[str, list[tuple[int, float]]] = {}
    for r in rows:
        data.setdefault(str(r["model"]).strip(), []).append(
            (int(r["y_true"]), float(r["score"]))
        )
    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for model, pairs in data.items():
        y = np.array([p[0] for p in pairs], dtype=int)
        s = np.array([p[1] for p in pairs], dtype=float)
        if len(np.unique(y)) < 2:
            raise ValueError(f"model={model!r} 的标签必须同时包含正负类。")
        out[model] = (y, s)
    if not out:
        raise ValueError("CSV 中没有有效数据行。")
    return out


# ---------------------------------------------------------------------------
# PR computation (pure NumPy, mirroring sklearn's step-wise precision)
# ---------------------------------------------------------------------------
def pr_curve(y: np.ndarray, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Precision/Recall at every distinct score threshold (descending)."""
    order = np.argsort(-s, kind="mergesort")
    y_sorted = y[order].astype(float)
    tp = np.cumsum(y_sorted)
    fps = np.arange(1, y_sorted.size + 1, dtype=float) - tp
    recall = tp / max(float(np.sum(y == 1)), 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = tp / np.maximum(tp + fps, 1e-12)
    precision = np.where(np.isfinite(precision), precision, 1.0)
    # Prepend the (0, 1) corner and drop duplicate recall points.
    recall = np.concatenate([[0.0], recall])
    precision = np.concatenate([[1.0], precision])
    keep = np.concatenate([[True], np.diff(recall) > 0])
    return precision[keep], recall[keep]


def average_precision(y: np.ndarray, s: np.ndarray) -> float:
    """AP = sum over thresholds of (R_k − R_{k−1}) · P_k (step-interpolated)."""
    order = np.argsort(-s, kind="mergesort")
    y_sorted = y[order].astype(float)
    tp = np.cumsum(y_sorted)
    fps = np.arange(1, y_sorted.size + 1, dtype=float) - tp
    recall = tp / max(float(np.sum(y == 1)), 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        precision = tp / np.maximum(tp + fps, 1e-12)
    precision = np.where(np.isfinite(precision), precision, 1.0)
    dr = np.diff(np.concatenate([[0.0], recall]))
    return float(np.sum(dr * precision))


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(data, style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=105.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    # Light gray iso-F1 contours: F1 = 2PR / (P + R) = const → R = F·P / (2P − F).
    pp = np.linspace(1e-4, 1.0, 400)
    for f1 in (0.2, 0.4, 0.6, 0.8):
        rr = f1 * pp / np.maximum(2.0 * pp - f1, 1e-9)
        valid = (rr >= 0.0) & (rr <= 1.0) & (pp > f1 / 2.0)
        if np.any(valid):
            # x = recall, y = precision
            ax.plot(rr[valid], pp[valid], color="#C9D2DA", lw=0.7, ls=(0, (4, 3)), zorder=1.5)
            # Tag near the contour's top-right end (P → 1, R → F1).
            r_end = rr[valid][-1]
            p_end = pp[valid][-1]
            ax.text(
                r_end, p_end, f"F1={f1:.1f}",
                fontsize=6.2, color="#7A8794", ha="center", va="bottom",
            )

    baseline = None
    for idx, (model, (y, s)) in enumerate(sorted(data.items())):
        precision, recall = pr_curve(y, s)
        ap = average_precision(y, s)
        pos_rate = float(np.mean(y == 1))
        baseline = pos_rate
        ax.plot(
            recall, precision, color=palette[idx % len(palette)], lw=1.5,
            label=f"{model} (AP = {ap:.3f})", zorder=3,
        )

    if baseline is not None:
        ax.axhline(baseline, color="#8896A3", lw=0.9, ls=(0, (5, 4)), zorder=2)
        ax.text(
            0.995, baseline, f" 正类占比基线 ({baseline:.3f})",
            ha="right", va="bottom", fontsize=6.8, color="#7A8794",
        )

    ax.set_xlim(-0.01, 1.01)
    ax.set_ylim(0.0, 1.05)
    ax.set_xlabel("召回率 Recall")
    ax.set_ylabel("精确率 Precision")
    ax.set_title("Precision–Recall 曲线对比（类别不平衡 10:1）")
    apply_clean_grid(ax, "both")
    leg = ax.legend(loc="lower left", fontsize=7.2, frameon=True)
    leg.get_frame().set_facecolor("white")
    leg.get_frame().set_edgecolor("#DFE6EB")
    leg.get_frame().set_linewidth(0.6)
    leg.get_frame().set_alpha(0.95)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("PR 曲线与等 F1 等值线（逐样本模拟分数）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="PR 曲线模板：浅灰 iso-F1 等值线 + 正类基线 + 图例 AP",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（model,y_true,score 逐样本长格式）")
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

    data = load_data(data_path)
    fig = build_figure(data, style=args.style)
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
