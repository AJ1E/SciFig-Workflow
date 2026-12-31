# 模板35：通信成本与性能权衡（合成模拟数据）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scifig import add_panel_labels, apply_clean_grid, export_figure, get_semantic_style, setup_figure

METHODS = ["FedAvg", "FedProx", "SCAFFOLD", "MOON"]
TARGET = 80.0


def parse_args():
    p = argparse.ArgumentParser(description="累计上行通信量 vs 测试精度")
    p.add_argument("--data", default=str(Path(__file__).with_name("sample_data.csv")))
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def cost_at_target(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    idx = np.argmax(y >= TARGET) if np.any(y >= TARGET) else None
    if idx is None or idx == 0:
        return None
    x0, x1, y0, y1 = x[idx-1], x[idx], y[idx-1], y[idx]
    return float(x0 + (TARGET - y0) * (x1 - x0) / max(y1 - y0, 1e-9))


def main():
    args = parse_args()
    df = pd.read_csv(args.data)
    need = {"method", "round", "cumulative_uplink_mb", "test_accuracy_pct"}
    if not need.issubset(df.columns):
        raise ValueError(f"数据须含列 {sorted(need)}，实际 {list(df.columns)}")
    fig, axs = setup_figure(nrows=1, ncols=1, width_mm=165, height_mm=105,
                            style=args.style, cjk=True, constrained_layout=True)
    ax = np.atleast_1d(axs).ravel()[0]
    costs = {}
    for method in METHODS:
        d = df[df["method"] == method].sort_values("round")
        if d.empty:
            continue
        st = get_semantic_style(method)
        ax.plot(d["cumulative_uplink_mb"], d["test_accuracy_pct"], color=st["color"],
                ls=st.get("linestyle", "-"), marker=st.get("marker", "o"), ms=3.2, markevery=8,
                lw=1.9, label=method)
        c = cost_at_target(d["cumulative_uplink_mb"].to_numpy(), d["test_accuracy_pct"].to_numpy())
        if c is not None:
            costs[method] = c
            ax.scatter([c], [TARGET], s=90, facecolor="white", edgecolor=st["color"], lw=1.8, zorder=5)
    ax.axhline(TARGET, color="#C1272D", ls="--", lw=1.3)
    ax.text(0.01, 0.855, "目标精度 80%", transform=ax.transAxes, color="#C1272D", fontsize=9, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.85))
    if "FedAvg" in costs and costs["FedAvg"] > 0:
        base = costs["FedAvg"]
        ytext = 0.12
        lines = []
        for m in METHODS:
            if m in costs:
                save = 100.0 * (1.0 - costs[m] / base)
                lines.append(f"{m} 达标 {costs[m]:.0f} MB" + (f"（省 {save:.0f}%）" if m != "FedAvg" else "（基线）"))
        ax.text(0.98, ytext, "\n".join(lines), transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5,
                bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#888888", alpha=0.92))
    ax.set_xlabel("累计上行通信量 (MB)")
    ax.set_ylabel("测试精度 (%)")
    ax.legend(loc="center right", bbox_to_anchor=(0.99, 0.62), fontsize=9, frameon=True, title="方法")
    apply_clean_grid(ax, axis="both")
    ax.tick_params(labelsize=9)
    add_panel_labels([ax], style="lowercase_bold")
    fig.suptitle("通信成本与性能权衡（合成模拟数据）", fontsize=12, fontweight="bold")
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    export_figure(fig, args.out, formats=formats, dpi=args.dpi, data_files=args.data,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "35_fl_comm_cost_perf", "note": "synthetic simulated data, seed=42", "target_accuracy_pct": TARGET})


if __name__ == "__main__":
    main()
