"""Template 07 · 多面板组合图（时间趋势 + 终点分布 + 终点均值与 95% bootstrap CI）

模拟数据（固定随机种子，非真实实验结果）。示例数据由 ``sample_data.csv`` 提供，
随机种子为 42，模拟 2 组 × 24 名受试者 × 7 个时间点的重复测量生物标志物浓度。
面板 a：各时间点跨受试者均值 ± 95% t 置信区间；面板 b：24 h 终点重叠密度直方图；
面板 c：24 h 终点均值 ± 95% percentile bootstrap 置信区间（5000 次重抽样，seed=42）。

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
from matplotlib.legend_handler import HandlerTuple
from matplotlib.patches import Patch
from scipy import stats as scipy_stats

from scifig import (
    add_panel_labels,
    apply_clean_grid,
    bootstrap_ci,
    export_figure,
    get_palette,
    setup_figure,
)


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="多面板组合图模板（模拟数据演示）")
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
    required = {"subject_id", "group", "time_h", "biomarker_uM"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV 缺少字段: {sorted(missing)}")
    df = df.dropna(subset=["subject_id", "group", "time_h", "biomarker_uM"]).copy()
    df["group"] = df["group"].astype(str)
    df["time_h"] = df["time_h"].astype(float)
    df["biomarker_uM"] = df["biomarker_uM"].astype(float)

    groups = list(dict.fromkeys(df["group"].tolist()))
    if len(groups) == 0:
        raise ValueError("CSV 中没有可用的分组。")
    if len(groups) > 2:
        groups = groups[:2]
        df = df[df["group"].isin(groups)].copy()

    palette = get_palette("scifig_v1", kind="categorical")
    colors = [palette[0], palette[1]]
    markers = ["o", "s"]
    t_end = float(df["time_h"].max())

    fig, axs = setup_figure(
        nrows=2,
        ncols=2,
        width_mm=150,
        height_mm=128,
        style=args.style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"height_ratios": [1.12, 1.0], "width_ratios": [1.05, 1.0]},
    )
    # Top panel spans both columns: remove both placeholder top axes and create
    # a spanning subplot on the same GridSpec so constrained_layout tracks it.
    # (Both placeholders must be removed; otherwise the untouched top-left axes
    # would still render its default 0.0-1.0 tick labels underneath ax_top.)
    gs = axs[0, 0].get_gridspec()
    axs[0, 0].remove()
    axs[0, 1].remove()
    ax_top = fig.add_subplot(gs[0, :])
    ax_b = axs[1, 0]
    ax_c = axs[1, 1]

    apply_clean_grid(ax_top, axis="y")
    apply_clean_grid(ax_b, axis="y")
    apply_clean_grid(ax_c, axis="y")

    # ------------------------------------------------------------------
    # Panel a: mean +/- 95% t CI across subjects at each time point
    # ------------------------------------------------------------------
    legend_handles = []
    legend_labels = []
    panel_a_meta: dict[str, dict[str, object]] = {}
    a_y_values: list[float] = []
    for i, group in enumerate(groups):
        sub = df[df["group"] == group]
        n_subjects = int(sub["subject_id"].nunique())
        stats_by_time = sub.groupby("time_h")["biomarker_uM"].agg(["mean", "std", "count"]).sort_index()
        x = stats_by_time.index.to_numpy(dtype=float)
        mean = stats_by_time["mean"].to_numpy(dtype=float)
        sd = stats_by_time["std"].to_numpy(dtype=float)
        n_obs = stats_by_time["count"].to_numpy(dtype=float)
        t_crit = scipy_stats.t.ppf(0.975, df=np.maximum(n_obs - 1.0, 1.0))
        ci = t_crit * sd / np.sqrt(np.maximum(n_obs, 1.0))
        lo, hi = mean - ci, mean + ci
        a_y_values.extend([float(lo.min()), float(hi.max())])

        color = colors[i % len(colors)]
        band = ax_top.fill_between(x, lo, hi, color=color, alpha=0.18, linewidth=0.0, zorder=2)
        (line,) = ax_top.plot(
            x,
            mean,
            color=color,
            lw=1.65,
            marker=markers[i % len(markers)],
            markersize=3.8,
            markerfacecolor="white",
            markeredgewidth=1.0,
            zorder=4 + i,
        )
        legend_handles.append((Patch(facecolor=color, alpha=0.25, edgecolor="none"), line))
        legend_labels.append(f"{group}（n={n_subjects}）")
        panel_a_meta[group] = {
            "n_subjects": n_subjects,
            "mean_by_time": [round(float(v), 3) for v in mean],
            "ci95_halfwidth_by_time": [round(float(v), 3) for v in ci],
        }

    ax_top.legend(
        legend_handles,
        legend_labels,
        handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
        title="阴影带：均值 ± 95% CI",
        title_fontsize=7.2,
        loc="upper left",
        ncol=max(1, len(groups)),
        frameon=True,
        facecolor="white",
        edgecolor="none",
        framealpha=0.94,
        fontsize=7.6,
        handlelength=2.4,
        columnspacing=1.2,
        handletextpad=0.55,
        borderpad=0.5,
        labelspacing=0.45,
    )

    a_lo = float(np.floor((min(a_y_values) - 1.2) / 5.0) * 5.0)
    a_hi = float(np.ceil((max(a_y_values) + 3.0) / 5.0) * 5.0)
    a_lo = max(0.0, a_lo)
    ax_top.set_xlim(0.0, t_end)
    ax_top.set_ylim(a_lo, a_hi)
    ax_top.set_xticks(np.arange(0.0, t_end + 0.01, 4.0))
    ax_top.set_yticks(np.arange(a_lo, a_hi + 0.01, 5.0))
    ax_top.set_xlabel("时间 t (h)")
    ax_top.set_ylabel("生物标志物浓度 (μM)")
    ax_top.set_title("重复测量生物标志物动态变化（均值 ± 95% CI）", loc="left", fontweight="bold", pad=10)

    # ------------------------------------------------------------------
    # Panel b: 24 h endpoint overlapping density histograms
    # ------------------------------------------------------------------
    end_df = df[df["time_h"] == t_end]
    if end_df.empty:
        raise ValueError("数据中没有终点时间点观测。")
    vmin = float(end_df["biomarker_uM"].min())
    vmax = float(end_df["biomarker_uM"].max())
    bin_width = 2.0
    bin_start = float(np.floor((vmin - 0.8) / bin_width) * bin_width)
    bin_stop = float(np.ceil((vmax + 0.8) / bin_width) * bin_width)
    bins = np.arange(bin_start, bin_stop + 0.5 * bin_width, bin_width)

    hist_max = 0.0
    for i, group in enumerate(groups):
        vals = end_df.loc[end_df["group"] == group, "biomarker_uM"].to_numpy(dtype=float)
        if vals.size == 0:
            continue
        counts, edges = np.histogram(vals, bins=bins, density=True)
        if counts.size:
            hist_max = max(hist_max, float(np.max(counts)))
        ax_b.hist(
            vals,
            bins=bins,
            density=True,
            histtype="stepfilled",
            color=colors[i % len(colors)],
            alpha=0.42,
            edgecolor="white",
            linewidth=0.65,
            label=f"{group}（n={vals.size}）",
            zorder=3 + i,
        )

    b_lo = float(np.floor((bin_start - 1.0) / 2.0) * 2.0)
    b_hi = float(np.ceil((bin_stop + 0.8) / 2.0) * 2.0)
    b_ytop = max(0.4, float(np.ceil(hist_max * 1.42 / 0.1) * 0.1))
    ax_b.set_xlim(b_lo, b_hi)
    ax_b.set_ylim(0.0, b_ytop)
    ax_b.set_xticks(np.arange(b_lo + 2.0, b_hi - 0.01, 4.0))
    ax_b.set_yticks(np.arange(0.0, b_ytop + 0.001, 0.1))
    ax_b.set_xlabel("24 h 生物标志物浓度 (μM)")
    ax_b.set_ylabel("概率密度 (1/μM)")
    ax_b.set_title("24 h 终点分布（重叠密度直方图）", loc="left", fontweight="bold", pad=10)
    ax_b.legend(
        loc="upper left",
        frameon=True,
        facecolor="white",
        edgecolor="none",
        framealpha=0.93,
        fontsize=7.2,
        handlelength=1.4,
        handletextpad=0.5,
        borderpad=0.4,
        labelspacing=0.4,
    )

    # ------------------------------------------------------------------
    # Panel c: 24 h endpoint mean +/- 95% bootstrap percentile CI
    # ------------------------------------------------------------------
    pos = np.arange(len(groups), dtype=float)
    means_c, err_lo, err_hi = [], [], []
    panel_c_meta: dict[str, dict[str, float]] = {}
    for i, group in enumerate(groups):
        vals = end_df.loc[end_df["group"] == group, "biomarker_uM"].to_numpy(dtype=float)
        if vals.size == 0:
            raise ValueError(f"分组 {group!r} 在终点时间点没有观测。")
        est, lo, hi = bootstrap_ci(vals, n_resamples=5000, ci=0.95, seed=42)
        means_c.append(float(est))
        err_lo.append(float(est - lo))
        err_hi.append(float(hi - est))
        panel_c_meta[group] = {
            "n": int(vals.size),
            "mean": round(float(est), 3),
            "ci95_low": round(float(lo), 3),
            "ci95_high": round(float(hi), 3),
        }

    means_arr = np.asarray(means_c, dtype=float)
    ax_c.errorbar(
        pos,
        means_arr,
        yerr=np.vstack([err_lo, err_hi]),
        fmt="none",
        ecolor="#263746",
        elinewidth=1.3,
        capsize=4.2,
        capthick=1.2,
        zorder=4,
    )
    ax_c.scatter(
        pos,
        means_arr,
        s=64,
        c=[colors[i % len(colors)] for i in range(len(groups))],
        edgecolors="white",
        linewidths=0.9,
        zorder=6,
    )
    for xi, m, hi in zip(pos, means_arr, np.asarray(err_hi)):
        ax_c.text(
            xi,
            m + hi + 0.85,
            f"{m:.1f}",
            ha="center",
            va="bottom",
            fontsize=7.8,
            fontweight="bold",
            color="#192E42",
            zorder=7,
        )

    c_lo = 8.0
    c_hi = float(np.ceil((max(means_arr + np.asarray(err_hi)) + 4.0) / 5.0) * 5.0)
    c_lo = max(0.0, float(np.floor((min(means_arr - np.asarray(err_lo)) - 4.0) / 5.0) * 5.0))
    ax_c.set_xlim(-0.62, len(groups) - 1 + 0.62)
    ax_c.set_ylim(c_lo, c_hi)
    ax_c.set_xticks(pos)
    ax_c.set_xticklabels([f"{g}\n(n={panel_c_meta[g]['n']})" for g in groups])
    ax_c.set_yticks(np.arange(c_lo, c_hi + 0.01, 5.0))
    ax_c.set_xlabel("分组")
    ax_c.set_ylabel("")
    ax_c.set_title("24 h 终点均值与 95% CI", loc="left", fontweight="bold", pad=10)

    add_panel_labels(
        [ax_top, ax_b, ax_c],
        style="lowercase_bold",
        x=[-0.055, -0.105, -0.095],
        y=[1.035, 1.045, 1.045],
        fontsize=10.0,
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
            "template_id": "07_multi_panel",
            "simulated_data": True,
            "random_seed": 42,
            "endpoint_time_h": t_end,
            "panel_a_uncertainty": "mean +/- 95% two-sided t CI across subjects at each time point",
            "panel_b_bins": [round(float(b), 2) for b in bins],
            "panel_c_uncertainty": "mean +/- 95% percentile bootstrap CI (5000 resamples, seed=42)",
            "panel_a": panel_a_meta,
            "panel_c_endpoint": panel_c_meta,
        },
    )
    print(f"Saved {out_stem} ({', '.join(formats)}) | clipping_warnings={len(result['warnings'])}")


if __name__ == "__main__":
    main()
