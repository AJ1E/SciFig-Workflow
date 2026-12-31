"""Template 16 — Train/Validation Loss 曲线。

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
    apply_clean_grid,
    export_figure,
    get_semantic_style,
    setup_figure,
    summarize_seeds,
)

TEMPLATE_ID = "16_train_val_loss"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260316
N_EPOCHS = 60
N_SEEDS = 5
FIELDS = ["seed", "epoch", "train_loss", "val_loss"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated sample CSV (wide per epoch)."""
    rng = np.random.default_rng(DATA_SEED)
    epochs = np.arange(1, N_EPOCHS + 1, dtype=float)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for seed in range(1, N_SEEDS + 1):
            tau = rng.uniform(10.0, 14.0)
            jitter = rng.normal(0.0, 0.012, size=N_EPOCHS)
            floor_train = rng.uniform(0.18, 0.26)
            floor_val = rng.uniform(0.34, 0.44)
            train = 2.05 * np.exp(-epochs / tau) + floor_train + 0.02 * rng.normal(0.0, 1.0, N_EPOCHS)
            val = 2.05 * np.exp(-epochs / tau) + floor_val + 0.02 * rng.normal(0.0, 1.0, N_EPOCHS) + jitter
            val = val + 0.00030 * np.maximum(epochs - 38, 0.0) ** 2  # overfitting tail → early-stop minimum mid-run
            for i in range(N_EPOCHS):
                writer.writerow([
                    seed, int(epochs[i]),
                    round(float(train[i]), 4), round(float(val[i]), 4),
                ])


def load_data(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(train_curves, val_curves)`` arrays of shape (n_seeds, n_epochs)."""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    seeds = sorted({int(r["seed"]) for r in rows})
    epochs = sorted({int(r["epoch"]) for r in rows})
    lookup = {(int(r["seed"]), int(r["epoch"])): (float(r["train_loss"]), float(r["val_loss"]))
              for r in rows}
    train = np.array([[lookup[(s, e)][0] for e in epochs] for s in seeds], dtype=float)
    val = np.array([[lookup[(s, e)][1] for e in epochs] for s in seeds], dtype=float)
    if not seeds or not epochs:
        raise ValueError("CSV 中没有有效数据行。")
    return train, val


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(train: np.ndarray, val: np.ndarray, style: str = "chinese_academic"):
    st_train = get_semantic_style("train")   # solid, blue
    st_val = get_semantic_style("val")       # dashed, orange

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=92.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    epochs = np.arange(1, train.shape[1] + 1)

    # Per-metric colour from the train semantic colour; Val shares the hue but
    # uses the dashed semantic linestyle so the pairing reads without legend
    # ambiguity.  Bands show mean ± 1 SD across random seeds.
    mean_tr, lo_tr, hi_tr = summarize_seeds(train, mode="sd")
    mean_va, lo_va, hi_va = summarize_seeds(val, mode="sd")

    ax.fill_between(epochs, lo_tr, hi_tr, color=st_train["color"], alpha=0.16, lw=0, zorder=1.5)
    ax.fill_between(epochs, lo_va, hi_va, color=st_val["color"], alpha=0.14, lw=0, zorder=1.5)
    ax.plot(epochs, mean_tr, color=st_train["color"], linestyle="-", lw=1.5,
            label=f"Train (均值 ± 1 SD, {train.shape[0]} seeds)", zorder=4)
    ax.plot(epochs, mean_va, color=st_val["color"], linestyle="--", lw=1.5,
            label=f"Validation (均值 ± 1 SD, {val.shape[0]} seeds)", zorder=4)

    # Best early-stopping epoch (lowest edge-safe smoothed validation mean).
    kernel = np.ones(5) / 5.0
    smooth = np.convolve(mean_va, kernel, mode="valid")
    half = len(mean_va) - len(smooth)
    smooth = np.concatenate([np.full(half - half // 2, smooth[0]), smooth,
                             np.full(half // 2, smooth[-1])])
    best_epoch = int(np.argmin(smooth)) + 1
    best_val = float(mean_va[best_epoch - 1])
    ax.axvline(best_epoch, color="#48596B", lw=0.9, ls=(0, (3, 3)), zorder=2)
    ax.plot(best_epoch, mean_va[best_epoch - 1], marker="o", ms=6.0, mfc="white",
            mec=st_val["color"], mew=1.4, zorder=5)
    ax.annotate(
        f"最佳早停 epoch = {best_epoch}\nval loss = {mean_va[best_epoch - 1]:.3f}",
        xy=(best_epoch, best_val),
        xytext=(-8, 30), textcoords="offset points",
        ha="right", va="bottom", fontsize=7.4, color="#1B2733",
        arrowprops={"arrowstyle": "-", "color": "#48596B", "lw": 0.7,
                    "shrinkA": 0, "shrinkB": 3},
        bbox={"boxstyle": "round,pad=0.3", "fc": "white", "ec": "#DFE6EB", "lw": 0.6},
    )

    ax.set_xlim(1, train.shape[1])
    ax.set_ylim(0, None)
    ax.set_xlabel("Epoch")
    ax.set_ylabel("损失 (Loss)")
    ax.set_title("训练 / 验证损失曲线（多随机种子）")
    apply_clean_grid(ax, "y")
    leg = ax.legend(loc="upper right", fontsize=7.2, frameon=True)
    leg.get_frame().set_facecolor("white")
    leg.get_frame().set_edgecolor("#DFE6EB")
    leg.get_frame().set_linewidth(0.6)
    leg.get_frame().set_alpha(0.95)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("Train/Validation Loss 曲线与早停标注（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="Train/Val Loss 模板：同色实/虚线 + 种子标准差带 + 早停 epoch 标注",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（seed,epoch,train_loss,val_loss）")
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

    train, val = load_data(data_path)
    fig = build_figure(train, val, style=args.style)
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
