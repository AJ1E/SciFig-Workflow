"""Template 12 — 配对差值估计图（Gardner–Altman 样式）。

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
from scipy import stats as scipy_stats

from scifig import (
    add_panel_labels,
    add_zero_line,
    apply_clean_grid,
    export_figure,
    get_palette,
    paired_bootstrap_diff,
    setup_figure,
)

TEMPLATE_ID = "12_paired_diff"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260312
N_SUBJECTS = 24
FIELDS = ["subject", "before", "after"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    rng = np.random.default_rng(DATA_SEED)
    before = rng.normal(62.0, 8.5, size=N_SUBJECTS)
    after = before + rng.normal(4.8, 3.2, size=N_SUBJECTS)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for i, (b, a) in enumerate(zip(before, after)):
            writer.writerow([f"P{i + 1:02d}", round(float(b), 3), round(float(a), 3)])


def load_data(path: Path) -> tuple[np.ndarray, np.ndarray]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    before = np.array([float(r["before"]) for r in rows], dtype=float)
    after = np.array([float(r["after"]) for r in rows], dtype=float)
    if before.size != after.size or before.size < 2:
        raise ValueError("before/after 必须为等长的成对观测（至少 2 对）。")
    return before, after


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(before: np.ndarray, after: np.ndarray, style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")
    c_before, c_after = palette[5], palette[0]

    est, ci_lo, ci_hi = paired_bootstrap_diff(after, before, n_resamples=5000, seed=DATA_SEED)

    fig, (ax_main, ax_diff) = setup_figure(
        nrows=1,
        ncols=2,
        width_mm=140.0,
        height_mm=92.0,
        style=style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [2.0, 1.0]},
    )

    # --- Left panel: paired slope lines -------------------------------------
    x0, x1 = 0.0, 1.0
    for b, a in zip(before, after):
        ax_main.plot([x0, x1], [b, a], color="#9AA5B1", lw=0.75, alpha=0.65, zorder=2)
    rng_j = np.random.default_rng(DATA_SEED)
    jb = rng_j.uniform(-0.022, 0.022, before.size)
    ja = rng_j.uniform(-0.022, 0.022, after.size)
    ax_main.scatter(np.full(before.size, x0) + jb, before, s=14, color=c_before,
                    zorder=3, label="处理前", edgecolors="white", linewidths=0.3)
    ax_main.scatter(np.full(after.size, x1) + ja, after, s=14, color=c_after,
                    zorder=3, label="处理后", edgecolors="white", linewidths=0.3)

    means = (float(before.mean()), float(after.mean()))
    ax_main.plot([x0, x1], means, color="#2B3440", lw=2.0, zorder=4)
    ax_main.scatter([x0, x1], means, s=26, color="#2B3440", zorder=5, edgecolors="white", linewidths=0.5)

    ax_main.set_xlim(-0.38, 1.38)
    all_vals = np.concatenate([before, after])
    pad = 0.07 * (all_vals.max() - all_vals.min())
    ax_main.set_ylim(all_vals.min() - pad, all_vals.max() + pad)
    ax_main.set_xticks([x0, x1])
    ax_main.set_xticklabels(["处理前", "处理后"])
    ax_main.set_ylabel("评分 (分)")
    ax_main.set_title("配对观测")
    apply_clean_grid(ax_main, "y")
    ax_main.legend(loc="upper left", fontsize=7.2, handlelength=1.1)

    # --- Right panel: bootstrap difference distribution ----------------------
    boot_rng = np.random.default_rng(DATA_SEED)
    diffs = after - before
    n = diffs.size
    boot = np.empty(5000)
    for i in range(boot.size):
        boot[i] = diffs[boot_rng.integers(0, n, size=n)].mean()

    bins = np.linspace(boot.min(), boot.max(), 26)
    counts, edges, _ = ax_diff.hist(
        boot, bins=bins, density=True, color=palette[0], alpha=0.42,
        edgecolor="white", linewidth=0.4, zorder=2,
    )
    ks = np.linspace(bins[0], bins[-1], 320)
    kde = scipy_stats.gaussian_kde(boot)
    density = kde(ks)
    ax_diff.plot(ks, density, color=palette[0], lw=1.5, zorder=3)
    ax_diff.fill_between(ks, density, color=palette[0], alpha=0.18, zorder=2)

    for v in (ci_lo, ci_hi):
        ax_diff.axvline(v, color="#48596B", lw=0.9, ls=(0, (4, 2)), zorder=4)
    ax_diff.axvline(est, color="#2B3440", lw=1.5, zorder=5)

    # The y-range must accommodate BOTH the histogram density and the KDE peak,
    # otherwise the smooth curve is silently clipped.  With density=True the
    # returned counts are already density values (no bin-width rescaling).
    hist_density_max = float(counts.max())
    ymax = max(hist_density_max, float(density.max())) * 1.28
    ax_diff.set_ylim(0.0, ymax)
    x_pad = 0.12 * (bins[-1] - bins[0])
    ax_diff.set_xlim(min(-0.45, bins[0] - x_pad), bins[-1] + x_pad)
    add_zero_line(ax_diff, "v")
    ax_diff.set_yticklabels([])
    ax_diff.set_xlabel("均值差 (处理后 − 处理前)")
    ax_diff.set_title("Bootstrap 配对差值分布")
    ax_diff.text(
        0.035, 0.965,
        f"Δ = {est:.2f}\n95% CI [{ci_lo:.2f}, {ci_hi:.2f}]",
        transform=ax_diff.transAxes, ha="left", va="top", fontsize=7.6,
        bbox={"boxstyle": "round,pad=0.32", "fc": "white", "ec": "#DFE6EB", "lw": 0.6},
        zorder=6,
    )

    add_panel_labels([ax_main, ax_diff], style="lowercase_bold", x=-0.14)
    fig.suptitle("配对差值估计图（Gardner–Altman 样式，模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="配对差值估计图模板：配对连线 + Bootstrap 均值差分布与 95% CI",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（subject,before,after）")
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

    before, after = load_data(data_path)
    fig = build_figure(before, after, style=args.style)
    formats = [f.strip().lower() for f in str(args.formats).split(",") if f.strip()]
    result = export_figure(
        fig, out_stem, formats=formats, dpi=int(args.dpi),
        data_files=[data_path], script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta={
            "template_id": TEMPLATE_ID,
            "data_provenance": SIMULATED_NOTE,
            "data_seed": DATA_SEED,
            "bootstrap_resamples": 5000,
        },
    )
    for warning in result.get("warnings", []):
        print(f"[{TEMPLATE_ID}] LAYOUT WARNING: {warning['message']}", file=sys.stderr)
    print(f"[{TEMPLATE_ID}] outputs: " + ", ".join(sorted(result["outputs"].values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
