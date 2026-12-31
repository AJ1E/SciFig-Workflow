"""Template 14 — 直方图与核密度分布图。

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
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "14_histogram_kde"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260314
N_PER_GROUP = 150
GROUPS = ("control", "treatment")
FIELDS = ["group", "score"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated sample CSV."""
    rng = np.random.default_rng(DATA_SEED)
    control = np.clip(rng.normal(70.0, 9.0, size=N_PER_GROUP), 35.0, 100.0)
    treatment = np.clip(rng.normal(76.5, 8.0, size=N_PER_GROUP), 35.0, 100.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for name, vals in (("control", control), ("treatment", treatment)):
            for v in vals:
                writer.writerow([name, round(float(v), 3)])


def load_data(path: Path) -> dict[str, np.ndarray]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FIELDS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV 缺少必需列 {missing}；期望列: {FIELDS}")
        rows = list(reader)
    data: dict[str, list[float]] = {}
    for row in rows:
        data.setdefault(str(row["group"]).strip(), []).append(float(row["score"]))
    out = {k: np.asarray(v, dtype=float) for k, v in data.items()}
    for k, arr in out.items():
        if arr.size == 0:
            raise ValueError(f"group={k!r} 没有可用数据行。")
    return out


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(data: dict[str, np.ndarray], style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")
    styles = {
        "control": {"color": palette[5], "label": "对照组"},
        "treatment": {"color": palette[0], "label": "实验组"},
    }

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=92.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    all_vals = np.concatenate(list(data.values()))
    lo = float(all_vals.min())
    hi = float(all_vals.max())
    pad = 0.06 * (hi - lo)
    bins = np.linspace(lo - pad, hi + pad, 22)

    for name, vals in data.items():
        st = styles.get(name, {"color": palette[3], "label": name})
        ax.hist(
            vals, bins=bins, density=True,
            color=st["color"], alpha=0.40, edgecolor="white", linewidth=0.4,
            label=f"{st['label']} (n={vals.size})", zorder=2,
        )
        kde = scipy_stats.gaussian_kde(vals)
        xs = np.linspace(lo - pad, hi + pad, 320)
        ax.plot(xs, kde(xs), color=st["color"], lw=1.5, zorder=4)
        mean_v = float(vals.mean())
        ax.axvline(mean_v, color=st["color"], lw=1.1, ls=(0, (4, 2.5)), zorder=3)
        ax.annotate(
            f"均值 {mean_v:.1f}",
            xy=(mean_v, ax.get_ylim()[1]),
            xytext=(3 if name == "treatment" else -3, -2),
            textcoords="offset points",
            ha="left" if name == "treatment" else "right", va="top",
            fontsize=7.0, color=st["color"],
        )

    ax.set_xlim(lo - pad, hi + pad)
    ax.set_ylim(0, None)
    ax.set_xlabel("测验得分 (分)")
    ax.set_ylabel("概率密度")
    ax.set_title("直方图与核密度估计（KDE）分布对比")
    apply_clean_grid(ax, "y")
    ax.legend(loc="upper left", fontsize=7.4)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("双组分布对比：直方图 + KDE 曲线 + 均值标记（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="直方图+KDE 模板：双组半透明直方图叠加核密度曲线与均值竖线",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（group,score 长格式）")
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
