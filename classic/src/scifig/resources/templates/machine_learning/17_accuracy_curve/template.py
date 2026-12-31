"""Template 17 — 多模型 Accuracy 收敛曲线（含局部放大插图）。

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
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "17_accuracy_curve"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260317
N_EPOCHS = 50
N_SEEDS = 4
FIELDS = ["seed", "epoch", "model", "val_accuracy"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated sample CSV (long format)."""
    rng = np.random.default_rng(DATA_SEED)
    epochs = np.arange(1, N_EPOCHS + 1, dtype=float)
    # (ceiling, tau, noise) per model; distinct final accuracy → visible separation.
    spec = {
        "ResNet18": (88.0, 12.0, 0.7),
        "MobileNetV2": (85.5, 14.0, 0.8),
        "EfficientNet-B0": (91.5, 10.0, 0.6),
        "ViT-Tiny": (89.0, 16.0, 0.9),
    }
    floor = 48.0
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for model, (ceil, tau, noise) in spec.items():
            for seed in range(1, N_SEEDS + 1):
                tau_s = tau * rng.uniform(0.92, 1.08)
                ceil_s = ceil + rng.uniform(-0.4, 0.4)
                acc = floor + (ceil_s - floor) * (1.0 - np.exp(-epochs / tau_s))
                acc = acc + rng.normal(0.0, noise, size=N_EPOCHS)
                for i, e in enumerate(epochs):
                    writer.writerow([seed, int(e), model, round(float(acc[i]), 3)])


def load_data(path: Path) -> dict[str, np.ndarray]:
    """Return ``{model: (n_seeds, n_epochs) accuracy matrix}``."""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    lookup: dict[str, dict[tuple[int, int], float]] = {}
    for r in rows:
        lookup.setdefault(str(r["model"]).strip(), {})[
            (int(r["seed"]), int(r["epoch"]))
        ] = float(r["val_accuracy"])
    out: dict[str, np.ndarray] = {}
    for model, entries in lookup.items():
        seeds = sorted({s for s, _ in entries})
        epochs = sorted({e for _, e in entries})
        out[model] = np.array([[entries[(s, e)] for e in epochs] for s in seeds], dtype=float)
    if not out:
        raise ValueError("CSV 中没有有效数据行。")
    return out


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(data: dict[str, np.ndarray], style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=98.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    n_epochs = max(m.shape[1] for m in data.values())
    epochs = np.arange(1, n_epochs + 1)
    final_mean: dict[str, float] = {}
    for idx, (model, mat) in enumerate(sorted(data.items())):
        color = palette[idx % len(palette)]
        mean = mat.mean(axis=0)
        final_mean[model] = float(mean[-5:].mean())
        ax.plot(epochs, mean, color=color, lw=1.4, label=model, zorder=3)

    ax.set_xlim(1, n_epochs)
    ax.set_ylim(40, 95)
    ax.set_xlabel("Epoch")
    ax.set_ylabel("验证准确率 (%)")
    ax.set_title("多模型验证准确率收敛曲线")
    apply_clean_grid(ax, "both")
    ax.legend(loc="upper left", fontsize=7.2, ncols=2)

    # --- Zoomed inset: late-epoch convergence separation ---------------------
    axins = ax.inset_axes([0.60, 0.18, 0.37, 0.40])
    lo_e = n_epochs - 12
    for idx, (model, mat) in enumerate(sorted(data.items())):
        color = palette[idx % len(palette)]
        axins.plot(epochs, mat.mean(axis=0), color=color, lw=1.2)
    axins.set_xlim(lo_e, n_epochs)
    zoom_vals = np.concatenate([mat.mean(axis=0)[lo_e - 1:] for mat in data.values()])
    zoom_pad = 0.18 * (zoom_vals.max() - zoom_vals.min())
    zlo, zhi = zoom_vals.min() - zoom_pad, zoom_vals.max() + zoom_pad
    axins.set_ylim(zlo, zhi)
    zticks = np.linspace(zlo, zhi, 5)
    axins.set_yticks(zticks)
    axins.set_yticklabels([f"{t:.0f}" for t in zticks])
    axins.tick_params(labelsize=6.2)
    axins.set_xlabel("后期 Epoch", fontsize=6.6, labelpad=1.5)
    axins.set_ylabel("准确率 (%)", fontsize=6.6, labelpad=1.5)
    axins.set_title("局部放大：后期收敛差异", fontsize=7.0, pad=3.0)
    axins.grid(True, color="#DFE6EB", linewidth=0.4)
    axins.set_facecolor("white")
    for spine in axins.spines.values():
        spine.set_visible(True)
        spine.set_color("#8896A3")
        spine.set_linewidth(0.6)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("Accuracy 收敛曲线与局部放大插图（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="Accuracy 收敛模板：多模型曲线 + 后期收敛局部放大插图",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（seed,epoch,model,val_accuracy 长格式）")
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
