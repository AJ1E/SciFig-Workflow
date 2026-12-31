"""Template 13 — 经验累积分布函数（ECDF）图。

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
    ecdf_xy,
    export_figure,
    get_palette,
    setup_figure,
)

TEMPLATE_ID = "13_ecdf"
SIMULATED_NOTE = "simulated synthetic data (fixed seed; NOT real paper results)"
DATA_SEED = 20260313
N_PER_METHOD = 120
METHODS = ("baseline", "proposed")
FIELDS = ["method", "latency_ms"]


# ---------------------------------------------------------------------------
# Sample data (deterministic simulation)
# ---------------------------------------------------------------------------
def generate_sample_data(path: Path) -> None:
    """Deterministically write the bundled simulated sample CSV."""
    rng = np.random.default_rng(DATA_SEED)
    base = np.clip(rng.lognormal(mean=3.35, sigma=0.42, size=N_PER_METHOD), 8.0, 95.0)
    prop = np.clip(rng.lognormal(mean=3.05, sigma=0.34, size=N_PER_METHOD), 8.0, 95.0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(FIELDS)
        for name, vals in (("baseline", base), ("proposed", prop)):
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
        data.setdefault(str(row["method"]).strip(), []).append(float(row["latency_ms"]))
    out = {k: np.asarray(v, dtype=float) for k, v in data.items()}
    for k, arr in out.items():
        if arr.size == 0:
            raise ValueError(f"method={k!r} 没有可用数据行。")
    return out


# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
def build_figure(data: dict[str, np.ndarray], style: str = "chinese_academic"):
    palette = get_palette("scifig_v1", kind="categorical")
    styles = {
        "baseline": {"color": palette[5], "ls": "--", "label": "Baseline"},
        "proposed": {"color": palette[0], "ls": "-", "label": "Proposed"},
    }

    fig, ax = setup_figure(
        width_mm=140.0,
        height_mm=92.0,
        style=style,
        cjk=True,
        constrained_layout=True,
    )

    all_vals = np.concatenate(list(data.values()))
    for name, vals in data.items():
        st = styles.get(name, {"color": palette[3], "ls": "-.", "label": name})
        x, y = ecdf_xy(vals)
        ax.plot(
            x, y,
            color=st["color"], linestyle=st["ls"], lw=1.5,
            label=f"{st['label']} (n={vals.size})",
            drawstyle="steps-post", zorder=3,
        )
        # Median marker on each curve.
        med = float(np.median(vals))
        ax.plot(med, 0.5, marker="o", ms=5.0, color=st["color"],
                mfc=st["color"], mec="white", mew=0.7, zorder=4)

    # Quantile threshold reference lines (P50 / P95 on the y axis), labelled
    # just above the x-axis with a white bbox so the tag never sits on a curve.
    p50_all = float(np.percentile(all_vals, 50))
    p95_all = float(np.percentile(all_vals, 95))
    for q, yv, xv in ((50, 0.50, p50_all), (95, 0.95, p95_all)):
        ax.axhline(yv, color="#B0BAC4", lw=0.8, ls=(0, (2, 3)), zorder=1.5)
        ax.axvline(xv, color="#B0BAC4", lw=0.8, ls=(0, (2, 3)), zorder=1.5)
        ax.text(
            xv, 0.075, f"P{q} = {xv:.1f} ms",
            ha="center", va="center", fontsize=7.0, color="#48596B",
            bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": "#DFE6EB",
                  "lw": 0.5, "alpha": 0.95},
            zorder=5,
        )

    ax.set_xlim(all_vals.min() * 0.85, all_vals.max() * 1.06)
    ax.set_ylim(-0.02, 1.04)
    ax.set_yticks([0.0, 0.25, 0.50, 0.75, 1.00])
    ax.set_xlabel("推理延迟 (ms)")
    ax.set_ylabel("累积概率 P(X ≤ x)")
    ax.set_title("经验累积分布函数（ECDF，阶梯曲线）")
    apply_clean_grid(ax, "both")
    ax.legend(loc="center right", fontsize=7.4)

    add_panel_labels(ax, style="lowercase_bold", x=-0.13)
    fig.suptitle("ECDF 分布对比与分位阈值参考线（模拟数据）", fontsize=10.0)
    return fig


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        prog=TEMPLATE_ID,
        description="ECDF 模板：多方法阶梯累积曲线 + P50/P95 阈值参考线",
    )
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv",
                        help="输入 CSV（method,latency_ms 长格式）")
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
