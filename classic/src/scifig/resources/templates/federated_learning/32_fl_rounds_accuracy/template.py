# 模板32：联邦学习通信轮次与精度/Loss（合成模拟数据）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scifig import add_panel_labels, apply_clean_grid, export_figure, get_semantic_style, setup_figure

METHODS = ["FedAvg", "FedProx", "SCAFFOLD", "MOON"]


def parse_args():
    p = argparse.ArgumentParser(description="联邦学习通信轮次 vs 精度/Loss")
    p.add_argument("--data", default=str(Path(__file__).with_name("sample_data.csv")))
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def mean_ci(x):
    # x: (n_rounds, n_seeds)
    x = np.asarray(x, dtype=float)
    m = x.mean(axis=1)
    if x.shape[1] > 1:
        half = 1.96 * x.std(axis=1, ddof=1) / np.sqrt(x.shape[1])
    else:
        half = np.zeros_like(m)
    return m, m - half, m + half


def main():
    args = parse_args()
    df = pd.read_csv(args.data)
    need = {"round", "method", "seed", "test_accuracy_pct", "global_loss"}
    if not need.issubset(df.columns):
        raise ValueError(f"数据须含列 {sorted(need)}，实际 {list(df.columns)}")
    fig, axs = setup_figure(nrows=2, ncols=1, width_mm=170, height_mm=118,
                            style=args.style, cjk=True, constrained_layout=True, sharex=True)
    axs = np.atleast_1d(axs).ravel()
    for method in METHODS:
        d = df[df["method"] == method]
        if d.empty:
            continue
        st = get_semantic_style(method)
        piv_a = d.pivot_table(index="round", columns="seed", values="test_accuracy_pct").sort_index()
        piv_l = d.pivot_table(index="round", columns="seed", values="global_loss").sort_index()
        r = piv_a.index.to_numpy(dtype=float)
        ma, loa, hia = mean_ci(piv_a.to_numpy())
        ml, lol, hil = mean_ci(piv_l.to_numpy())
        axs[0].fill_between(r, loa, hia, color=st["color"], alpha=0.16, lw=0)
        axs[0].plot(r, ma, color=st["color"], ls=st.get("linestyle", "-"), lw=1.8,
                    marker=st.get("marker", "o"), ms=3.2, markevery=8, label=method)
        axs[1].fill_between(r, lol, hil, color=st["color"], alpha=0.16, lw=0)
        axs[1].plot(r, ml, color=st["color"], ls=st.get("linestyle", "-"), lw=1.8,
                    marker=st.get("marker", "o"), ms=3.2, markevery=8, label=method)
    axs[0].set_ylabel("测试精度 (%)")
    axs[0].set_ylim(15, 92)
    axs[1].set_ylabel("全局损失")
    axs[1].set_xlabel("通信轮次")
    for ax in axs:
        apply_clean_grid(ax, axis="y")
        ax.tick_params(labelsize=9)
    axs[0].legend(loc="lower right", frameon=True, fontsize=9, title="方法（均值 ± 95% CI，n seeds）")
    add_panel_labels(axs, style="lowercase_bold")
    fig.suptitle("联邦学习收敛：通信轮次与精度/损失（合成模拟数据）", fontsize=12, fontweight="bold")
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    export_figure(fig, args.out, formats=formats, dpi=args.dpi, data_files=args.data,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "32_fl_rounds_accuracy", "note": "synthetic simulated data, seed=42"})


if __name__ == "__main__":
    main()
