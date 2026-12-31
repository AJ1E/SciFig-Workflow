# 模板33：客户端异质性与参与率（合成模拟数据）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scifig import add_panel_labels, apply_clean_grid, export_figure, get_palette, get_semantic_style, setup_figure

METHODS = ["FedAvg", "FedProx", "SCAFFOLD", "MOON"]
RATES = [0.1, 0.2, 0.5, 1.0]


def parse_args():
    p = argparse.ArgumentParser(description="FL 客户端异质性与参与率")
    p.add_argument("--data", default=str(Path(__file__).with_name("sample_data.csv")))
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def main():
    args = parse_args()
    df = pd.read_csv(args.data)
    need = {"kind", "method", "client_id", "accuracy_pct", "round", "participation_rate", "curve_accuracy_pct"}
    if not need.issubset(df.columns):
        raise ValueError(f"数据须含列 {sorted(need)}，实际 {list(df.columns)}")
    fig, axs = setup_figure(nrows=1, ncols=2, width_mm=180, height_mm=82,
                            style=args.style, cjk=True, constrained_layout=True)
    axs = np.atleast_1d(axs).ravel()
    rng = np.random.default_rng(7)
    cdf = df[df["kind"] == "client"]
    xs = []
    for i, method in enumerate(METHODS):
        vals = cdf.loc[cdf["method"] == method, "accuracy_pct"].to_numpy(dtype=float)
        if vals.size == 0:
            continue
        st = get_semantic_style(method)
        bp = axs[0].boxplot([vals], positions=[i], widths=0.52, patch_artist=True, showfliers=False,
                            medianprops=dict(color="black", lw=1.4))
        for box in bp["boxes"]:
            box.set_facecolor(st["color"]); box.set_alpha(0.28); box.set_edgecolor(st["color"])
        thr = np.quantile(vals, 0.10)
        worst = vals[vals <= thr]
        rest = vals[vals > thr]
        axs[0].scatter(rng.normal(i, 0.07, rest.size), rest, s=10, color=st["color"], alpha=0.55, lw=0, zorder=3)
        axs[0].scatter(rng.normal(i, 0.07, worst.size), worst, s=22, facecolor="none",
                       edgecolor="#C1272D", lw=1.1, zorder=4, label="最差 10% 客户端" if i == 0 else None)
        xs.append(i)
    axs[0].set_xticks(xs); axs[0].set_xticklabels([m for m in METHODS if m in set(cdf["method"])], rotation=18, ha="right")
    axs[0].set_ylabel("客户端测试精度 (%)")
    axs[0].set_ylim(32, 103)
    axs[0].legend(loc="upper left", fontsize=8, frameon=True)
    apply_clean_grid(axs[0], axis="y")

    pdf_ = df[df["kind"] == "participation"]
    pal = get_palette("scifig_v1", kind="categorical")
    for j, rate in enumerate(RATES):
        d = pdf_[np.isclose(pdf_["participation_rate"].astype(float), rate)].sort_values("round")
        if d.empty:
            continue
        axs[1].plot(d["round"], d["curve_accuracy_pct"], color=pal[j % len(pal)],
                    marker="o", ms=3.2, markevery=8, lw=1.8, label=f"C = {rate:g}")
    axs[1].set_xlabel("通信轮次"); axs[1].set_ylabel("测试精度 (%)")
    axs[1].set_ylim(40, 92)
    axs[1].legend(loc="lower right", fontsize=9, frameon=True, title="参与率（FedAvg）")
    apply_clean_grid(axs[1], axis="y")
    for ax in axs:
        ax.tick_params(labelsize=9)
    add_panel_labels(axs, style="lowercase_bold")
    fig.suptitle("客户端异质性、公平性与参与率（合成模拟数据）", fontsize=12, fontweight="bold")
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    export_figure(fig, args.out, formats=formats, dpi=args.dpi, data_files=args.data,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "33_fl_client_heterogeneity", "note": "synthetic simulated data, seed=42"})


if __name__ == "__main__":
    main()
