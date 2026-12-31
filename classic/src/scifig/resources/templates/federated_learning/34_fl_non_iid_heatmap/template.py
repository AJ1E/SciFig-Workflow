# 模板34：Non-IID Dirichlet 分布热力图（合成模拟数据）
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scifig import add_panel_labels, export_figure, setup_figure


def parse_args():
    p = argparse.ArgumentParser(description="Non-IID 客户端×类别样本数热力图")
    p.add_argument("--data", default=str(Path(__file__).with_name("sample_data.csv")))
    p.add_argument("--out", default="preview")
    p.add_argument("--style", default="chinese_academic")
    p.add_argument("--formats", default="png,svg,pdf")
    p.add_argument("--dpi", type=int, default=300)
    return p.parse_args()


def main():
    args = parse_args()
    df = pd.read_csv(args.data)
    need = {"alpha", "client_id", "class_id", "sample_count"}
    if not need.issubset(df.columns):
        raise ValueError(f"数据须含列 {sorted(need)}，实际 {list(df.columns)}")
    try:
        import cmcrameri.cm as cmc
        cmap = cmc.batlow
    except Exception:
        cmap = "viridis"
    fig, axs = setup_figure(nrows=1, ncols=2, width_mm=180, height_mm=92,
                            style=args.style, cjk=True, constrained_layout=True, sharey=True)
    axs = np.atleast_1d(axs).ravel()
    alphas = sorted(df["alpha"].astype(float).unique())
    vmax = float(df["sample_count"].max())
    im = None
    for ax, alpha in zip(axs, alphas[:2]):
        d = df[np.isclose(df["alpha"].astype(float), alpha)]
        mat = d.pivot(index="client_id", columns="class_id", values="sample_count").sort_index(axis=0).sort_index(axis=1)
        im = ax.imshow(mat.to_numpy(dtype=float), aspect="auto", cmap=cmap, vmin=0, vmax=vmax)
        ax.set_xticks(range(mat.shape[1])); ax.set_xticklabels([f"C{int(c)}" for c in mat.columns], fontsize=8)
        ax.set_yticks(range(mat.shape[0])); ax.set_yticklabels([f"客户端 {int(c)}" for c in mat.index], fontsize=7.5)
        ax.set_xlabel("类别")
        ax.set_title(f"Dirichlet α = {alpha:g}", fontsize=11, fontweight="bold")
        thr = vmax * 0.55
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                v = mat.iloc[i, j]
                ax.text(j, i, f"{int(round(v))}", ha="center", va="center", fontsize=7,
                        color="white" if v > thr else "black")
        for s in ax.spines.values():
            s.set_visible(False)
    axs[0].set_ylabel("客户端")
    if im is not None:
        cb = fig.colorbar(im, ax=list(axs), shrink=0.92, pad=0.02)
        cb.set_label("样本数（两面板共用色标）")
        cb.ax.tick_params(labelsize=9)
    add_panel_labels(axs, style="lowercase_bold")
    fig.suptitle("Non-IID 数据分布：客户端 × 类别样本数（合成模拟数据）", fontsize=12, fontweight="bold")
    formats = tuple(f.strip() for f in args.formats.split(",") if f.strip())
    export_figure(fig, args.out, formats=formats, dpi=args.dpi, data_files=args.data,
                  script_path=__file__, style_name=args.style,
                  extra_meta={"template": "34_fl_non_iid_heatmap", "note": "synthetic simulated data, seed=42"})


if __name__ == "__main__":
    main()
