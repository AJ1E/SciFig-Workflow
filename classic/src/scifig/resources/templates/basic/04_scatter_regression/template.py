"""Template 04 · 分组散点图 + 合并 OLS 线性回归与均值 95% CI

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟两组剂量–响应散点。实线为合并全部样本的普通最小二乘（OLS）
回归线，阴影带为回归均值（条件均值）的双侧 95% 置信区间，不是个体预测区间。

CLI:
    python template.py --data sample_data.csv --out preview \\
        --style chinese_academic --formats png,svg,pdf --dpi 300
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from scipy import stats as scipy_stats

from scifig import apply_clean_grid, export_figure, get_palette, setup_figure


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="分组散点 + 线性回归模板（模拟数据演示）")
    parser.add_argument("--data", type=Path, default=here / "sample_data.csv", help="输入 CSV 路径")
    parser.add_argument("--out", type=Path, default=Path("preview"), help="输出文件 stem")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名称")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data_path = args.data.expanduser().resolve()
    df = pd.read_csv(data_path)
    required = {"group", "input_level", "response"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")

    df = df.dropna(subset=["group", "input_level", "response"]).copy()
    groups = list(dict.fromkeys(df["group"].astype(str).tolist()))
    if len(groups) == 0:
        raise ValueError("CSV 中没有可用的分组。")
    if len(groups) > 2:
        groups = groups[:2]
        df = df[df["group"].astype(str).isin(groups)].copy()

    palette = get_palette("scifig_v1", kind="categorical")
    group_colors = [palette[0], palette[1]]
    markers = ["o", "s"]

    x_all = df["input_level"].to_numpy(dtype=float)
    y_all = df["response"].to_numpy(dtype=float)
    n = int(x_all.size)
    if n < 3:
        raise ValueError("至少需要 3 个观测值才能进行 OLS 回归与置信带估计。")

    # Pooled ordinary least squares (all groups together).
    x_bar = float(np.mean(x_all))
    y_bar = float(np.mean(y_all))
    sxx = float(np.sum((x_all - x_bar) ** 2))
    if sxx <= 0:
        raise ValueError("input_level 方差为 0，无法拟合回归线。")
    slope = float(np.sum((x_all - x_bar) * (y_all - y_bar)) / sxx)
    intercept = float(y_bar - slope * x_bar)
    y_hat = intercept + slope * x_all
    residuals = y_all - y_hat
    sse = float(np.sum(residuals**2))
    sst = float(np.sum((y_all - y_bar) ** 2))
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")
    r_value, p_value = scipy_stats.pearsonr(x_all, y_all)
    dof = n - 2
    s_resid = float(np.sqrt(sse / dof))
    t_crit = float(scipy_stats.t.ppf(0.975, df=dof))

    x_line = np.linspace(float(x_all.min()), float(x_all.max()), 240)
    y_line = intercept + slope * x_line
    se_mean = s_resid * np.sqrt(1.0 / n + (x_line - x_bar) ** 2 / sxx)
    ci_half = t_crit * se_mean
    ci_lo, ci_hi = y_line - ci_half, y_line + ci_half

    fig, ax = setup_figure(
        width_mm=140,
        height_mm=94,
        style=args.style,
        cjk=True,
        constrained_layout=True,
    )
    apply_clean_grid(ax, axis="both")

    scatter_handles = []
    for i, group in enumerate(groups):
        sub = df[df["group"].astype(str) == group]
        color = group_colors[i % len(group_colors)]
        marker = markers[i % len(markers)]
        ax.scatter(
            sub["input_level"].to_numpy(dtype=float),
            sub["response"].to_numpy(dtype=float),
            s=24,
            color=color,
            marker=marker,
            alpha=0.78,
            edgecolors="white",
            linewidths=0.45,
            zorder=3 + i,
            label=f"{group}（n={len(sub)}）",
        )
        scatter_handles.append(
            Line2D(
                [0],
                [0],
                linestyle="none",
                marker=marker,
                markersize=5.2,
                markerfacecolor=color,
                markeredgecolor="white",
                markeredgewidth=0.5,
                label=f"{group}（n={len(sub)}）",
            )
        )

    band_artist = ax.fill_between(
        x_line,
        ci_lo,
        ci_hi,
        color="#7C8B99",
        alpha=0.22,
        linewidth=0.0,
        zorder=2,
    )
    (fit_line,) = ax.plot(
        x_line,
        y_line,
        color="#263746",
        lw=1.75,
        zorder=6,
        label="合并 OLS 拟合",
    )

    stats_text = (
        f"合并 OLS：y = {intercept:.2f} + {slope:.2f}x\n"
        f"R² = {r2:.2f} · Pearson r = {r_value:.2f} · P = {p_value:.1e} · n = {n}\n"
        f"阴影带：回归均值 95% CI（t 分布，df = {dof}）"
    )
    ax.text(
        0.025,
        0.97,
        stats_text,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=7.5,
        linespacing=1.45,
        color="#192E42",
        bbox=dict(
            boxstyle="round,pad=0.38",
            facecolor="white",
            edgecolor="#C9D4DD",
            linewidth=0.6,
            alpha=0.95,
        ),
        zorder=8,
    )

    x_lo = float(np.floor(x_all.min() * 2.0) / 2.0) - 0.25
    x_hi = float(np.ceil(x_all.max() * 2.0) / 2.0) + 0.25
    y_top = float(np.ceil(max(float(y_all.max()), float(ci_hi.max())) * 1.08))
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(0.0, y_top)
    ax.set_xticks(np.arange(float(np.ceil(x_lo)), float(np.floor(x_hi)) + 0.01, 1.0))
    ax.set_yticks(np.arange(0.0, y_top + 0.01, 2.0))
    ax.set_xlabel("输入水平 (a.u.)")
    ax.set_ylabel("响应值 (a.u.)")
    ax.set_title("分组散点与合并线性回归（模拟剂量–响应）", loc="left", fontweight="bold", pad=9)

    handles = scatter_handles + [
        fit_line,
        Patch(facecolor="#7C8B99", alpha=0.28, edgecolor="none", label="均值 95% CI"),
    ]
    labels = [h.get_label() for h in handles]
    ax.legend(
        handles,
        labels,
        loc="lower right",
        ncol=2,
        frameon=True,
        facecolor="white",
        edgecolor="none",
        framealpha=0.93,
        fontsize=7.4,
        handlelength=1.8,
        columnspacing=1.0,
        handletextpad=0.55,
        borderpad=0.5,
        labelspacing=0.45,
    )

    out_stem = args.out.expanduser().resolve()
    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    result = export_figure(
        fig,
        out_stem,
        formats=formats,
        dpi=args.dpi,
        data_files=data_path,
        script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta={
            "template_id": "04_scatter_regression",
            "simulated_data": True,
            "random_seed": 42,
            "regression": {
                "model": "pooled OLS",
                "intercept": intercept,
                "slope": slope,
                "r_squared": float(r2),
                "pearson_r": float(r_value),
                "pearson_p": float(p_value),
                "n": n,
                "ci_level": 0.95,
                "ci_target": "conditional mean response",
            },
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
