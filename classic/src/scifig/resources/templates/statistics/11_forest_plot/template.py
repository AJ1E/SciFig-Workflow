"""Template 11 — 森林图（双指标配对效应量与 95% 置信区间）。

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
from matplotlib.transforms import blended_transform_factory

from scifig import (
    add_panel_labels,
    add_zero_line,
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "11_forest_plot"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260311
N_STUDIES = 10
METRICS = ("delta_accuracy", "delta_f1")
METRIC_TITLES = {"delta_accuracy": "Δ准确率 (百分点)", "delta_f1": "ΔF1 (百分点)"}
FIELDS = ["study", "metric", "effect", "ci_low", "ci_high"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated sample CSV."""
    rng = np.random.default_rng(DATA_SEED)
    rows = []
    for metric, mu, sigma in (("delta_accuracy", 2.45, 1.30), ("delta_f1", 2.05, 1.15)):
        for i in range(N_STUDIES):
            effect = float(rng.normal(mu, sigma))
            half = float(rng.uniform(0.75, 1.70))
            rows.append(
                {
                    "study": f"S{i + 1:02d}",
                    "metric": metric,
                    "effect": round(effect, 3),
                    "ci_low": round(effect - half, 3),
                    "ci_high": round(effect + half, 3),
                }
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def load_data(path: Path) -> dict:
    """Read the long-format CSV into ``{metric: [(study, effect, lo, hi), ...]}``."""
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        raw = list(reader)
    data: dict[str, list[tuple[str, float, float, float]]] = {m: [] for m in METRICS}
    for row in raw:
        metric = str(row["metric"]).strip()
        if metric not in data:
            continue
        data[metric].append(
            (
                str(row["study"]).strip(),
                float(row["effect"]),
                float(row["ci_low"]),
                float(row["ci_high"]),
            )
        )
    return data


def pooled_effect(entries) -> tuple[float, float, float]:
    """Inverse-variance weighted pooled estimate with a 95% CI."""
    eff = np.array([e[1] for e in entries], dtype=float)
    half = np.array([(e[3] - e[2]) / 2.0 for e in entries], dtype=float)
    weights = 1.0 / np.maximum(half, 1e-9) ** 2
    est = float(np.sum(weights * eff) / np.sum(weights))
    se = float(np.sqrt(1.0 / np.sum(weights)))
    return est, est - 1.96 * se, est + 1.96 * se


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def _draw_metric_panel(ax, axt, entries, pooled, color, title, xlabel) -> None:
    n = len(entries)
    ys = np.arange(n + 1, dtype=float)  # last slot = pooled row

    # Symmetric x limits centred on the zero reference line.
    max_abs = max(
        [abs(lo) for _, _, lo, _ in entries]
        + [abs(hi) for _, _, _, hi in entries]
        + [abs(pooled[2]), abs(pooled[1])]
    )
    lim = np.ceil(max_abs / 0.5) * 0.5 + 0.4

    for y, (_name, eff, lo, hi) in zip(ys[:n], entries):
        significant = (lo > 0.0) or (hi < 0.0)
        ax.errorbar(
            eff,
            y,
            xerr=[[eff - lo], [hi - eff]],
            fmt="o",
            ms=4.2,
            color=color,
            ecolor=color,
            elinewidth=1.15,
            capsize=2.4,
            capthick=1.0,
            mfc=color if significant else "white",
            mec=color,
            mew=1.0,
            zorder=3,
        )

    est, plo, phi = pooled
    ax.errorbar(
        est,
        n,
        xerr=[[est - plo], [phi - est]],
        fmt="D",
        ms=6.4,
        color="#2B3440",
        ecolor="#2B3440",
        elinewidth=1.3,
        capsize=3.0,
        capthick=1.1,
        mfc="#2B3440",
        mec="white",
        mew=0.9,
        zorder=4,
    )

    ax.set_xlim(-lim, lim)
    ax.set_ylim(n + 0.75, -1.05)  # inverted: study 1 on top, pooled at bottom
    add_zero_line(ax, "v")
    apply_clean_grid(ax, "x")

    ax.set_yticks(ys)
    tick_labels = ax.set_yticklabels([e[0] for e in entries] + ["合并效应"])
    tick_labels[-1].set_fontweight("bold")
    ax.set_xlabel(xlabel)
    ax.set_title(title)

    # Right-hand text column with right-aligned exact numeric CI labels.
    trans = blended_transform_factory(axt.transAxes, axt.transData)
    for y, (_name, eff, lo, hi) in zip(ys[:n], entries):
        axt.text(
            1.0,
            y,
            f"{eff:+.1f} [{lo:.1f}, {hi:.1f}]",
            transform=trans,
            ha="right",
            va="center",
            fontsize=7.4,
            family="DejaVu Sans Mono",
            color="#1B2733",
        )
    axt.text(
        1.0,
        n,
        f"{est:+.1f} [{plo:.1f}, {phi:.1f}]",
        transform=trans,
        ha="right",
        va="center",
        fontsize=7.4,
        family="DejaVu Sans Mono",
        fontweight="bold",
        color="#1B2733",
    )
    axt.text(
        1.0,
        -0.62,
        "效应量 [95% CI]",
        transform=trans,
        ha="right",
        va="bottom",
        fontsize=7.6,
        color="#48596B",
    )
    axt.set_xlim(0.0, 1.0)
    axt.set_ylim(n + 0.75, -1.05)
    axt.axis("off")


def build_figure(data: dict, style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")
    colors = {"delta_accuracy": palette[0], "delta_f1": palette[1]}

    fig, axs = setup_figure(
        nrows=2,
        ncols=2,
        width_mm=140.0,
        height_mm=124.0,
        style=style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [2.35, 1.0]},
    )
    ax_acc, axt_acc = axs[0, 0], axs[0, 1]
    ax_f1, axt_f1 = axs[1, 0], axs[1, 1]

    xlabel = "效应量 Δ = 处理 − 对照 (百分点)"
    _draw_metric_panel(
        ax_acc, axt_acc, data["delta_accuracy"],
        pooled_effect(data["delta_accuracy"]), colors["delta_accuracy"],
        METRIC_TITLES["delta_accuracy"], xlabel,
    )
    _draw_metric_panel(
        ax_f1, axt_f1, data["delta_f1"],
        pooled_effect(data["delta_f1"]), colors["delta_f1"],
        METRIC_TITLES["delta_f1"], xlabel,
    )

    add_panel_labels([ax_acc, ax_f1], style="lowercase_bold", x=-0.13)
    fig.suptitle("森林图：配对效应量与 95% 置信区间（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="森林图模板：双指标配对效应量与 95% CI（scifig 出版级样式）",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（长格式 study,metric,effect,ci_low,ci_high）")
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
    for metric in METRICS:
        if not data[metric]:
            raise ValueError(f"CSV 中没有 metric={metric!r} 的数据行")

    fig = build_figure(data, style=args.style)
    formats = [f.strip().lower() for f in str(args.formats).split(",") if f.strip()]
    result = export_figure(
        fig,
        out_stem,
        formats=formats,
        dpi=int(args.dpi),
        data_files=[data_path],
        script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta={
            "template_id": TEMPLATE_ID,
            "data_provenance": SIMULATED_NOTE,
            "data_seed": DATA_SEED,
            "metrics": list(METRICS),
        },
    )
    for warning in result.get("warnings", []):
        print(f"[{TEMPLATE_ID}] LAYOUT WARNING: {warning['message']}", file=sys.stderr)
    print(f"[{TEMPLATE_ID}] outputs: " + ", ".join(sorted(result["outputs"].values())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
