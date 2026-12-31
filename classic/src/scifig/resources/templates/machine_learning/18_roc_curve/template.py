"""Template 18 — ROC 曲线对比（1:1 正方形坐标 + 随机猜测对角线 + AUC 图例）。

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

TEMPLATE_ID = "18_roc_curve"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260318
N_PER_CLASS = 400
FIELDS = ["model", "y_true", "score"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write simulated per-sample scores for 3 models."""
    rng = np.random.default_rng(DATA_SEED)
    y = np.concatenate([np.zeros(N_PER_CLASS), np.ones(N_PER_CLASS)]).astype(int)
    # Class-conditional score distributions: separation d' controls AUC =
    # Phi(d' / sqrt(2)) — 1.3 → ~0.82, 2.0 → ~0.92, 2.7 → ~0.97.
    spec = {
        "Logistic Regression": 1.30,
        "Random Forest": 2.00,
        "Gradient Boosting": 2.70,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for model, dprime in spec.items():
            s = np.where(
                y == 1,
                rng.normal(dprime / 2.0, 1.0, size=y.size),
                rng.normal(-dprime / 2.0, 1.0, size=y.size),
            )
            # Scores mapped to (0, 1) via a logistic transform for realism.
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
# ROC computation (pure NumPy)
# ---------------------------------------------------------------------------
def roc_curve(y: np.ndarray, s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rank-based ROC curve: TPR/FPR at every distinct threshold."""
    order = np.argsort(-s, kind="mergesort")
    y_sorted = y[order]
    n_pos = float(np.sum(y == 1))
    n_neg = float(np.sum(y == 0))
    tp = np.cumsum(y_sorted == 1).astype(float)
    fp = np.cumsum(y_sorted == 0).astype(float)
    tpr = np.concatenate([[0.0], tp / n_pos])
    fpr = np.concatenate([[0.0], fp / n_neg])
    return fpr, tpr


def auc_score(fpr: np.ndarray, tpr: np.ndarray) -> float:
    """Trapezoidal AUC from an ROC curve (monotone in fpr)."""
    return float(np.trapezoid(tpr, fpr))


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(data, style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=112.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    for idx, (model, (y, s)) in enumerate(sorted(data.items())):
        fpr, tpr = roc_curve(y, s)
        auc = auc_score(fpr, tpr)
        ax.plot(
            fpr, tpr, color=palette[idx % len(palette)], lw=1.5,
            label=f"{model} (AUC = {auc:.3f})", zorder=3,
        )

    # Random-classifier diagonal reference.
    ax.plot([0.0, 1.0], [0.0, 1.0], color="#8896A3", lw=1.0, ls=(0, (5, 4)),
            label="随机猜测 (AUC = 0.500)", zorder=2)

    ax.set_xlim(-0.015, 1.0)
    ax.set_ylim(0.0, 1.03)
    ax.set_aspect("equal", adjustable="box")  # enforce 1:1 metric distance
    ax.set_xticks(np.arange(0.0, 1.01, 0.2))
    ax.set_yticks(np.arange(0.0, 1.01, 0.2))
    ax.set_xlabel("假阳性率 FPR")
    ax.set_ylabel("真阳性率 TPR")
    ax.set_title("ROC 曲线对比")
    apply_clean_grid(ax, "both")
    ax.legend(loc="lower right", fontsize=7.2)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("ROC 曲线与 AUC（逐样本模拟分数）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="ROC 曲线模板：1:1 正方形坐标 + 对角参考线 + 图例 AUC",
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
