#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 24 — 多随机种子可靠评估图 (rliable-inspired IQM + Performance Profile).

Panel (a): interquartile mean (IQM) with 95% stratified bootstrap CI
(resampling tasks and seeds within each task) alongside the sample mean.
Panel (b): performance profile curves P(score >= tau) computed with
``scifig.performance_profile``.  All data in ``sample_data.csv`` are SYNTHETIC
SIMULATED DATA.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    performance_profile,
    setup_figure,
)

HERE = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="多随机种子可靠评估图（IQM + 分层 bootstrap CI + 性能轮廓）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--n-boot", type=int, default=4000, help="分层 bootstrap 重采样次数")
    parser.add_argument("--ci", type=float, default=0.95, help="置信水平")
    parser.add_argument("--seed", type=int, default=2021, help="bootstrap 随机种子")
    return parser.parse_args(argv)


def iqm_axis(scores: np.ndarray) -> np.ndarray:
    """Interquartile mean along the last axis (trim 25% at each tail)."""
    s = np.sort(np.asarray(scores, dtype=float), axis=-1)
    n = s.shape[-1]
    lo = int(np.floor(0.25 * n))
    hi = int(np.ceil(0.75 * n))
    return s[..., lo:hi].mean(axis=-1)


def stratified_bootstrap_ci(
    matrix: np.ndarray,
    n_boot: int = 4000,
    ci: float = 0.95,
    seed: int = 2021,
) -> dict[str, tuple[float, float, float]]:
    """Stratified bootstrap over tasks and seeds-within-task.

    ``matrix`` has shape ``(n_seeds, n_tasks)``.  Each replicate samples tasks
    with replacement and, independently for each sampled task, samples its
    seeds with replacement.  Returns point estimate + percentile CI for both
    IQM and the mean.
    """
    m = np.asarray(matrix, dtype=float)
    n_seeds, n_tasks = m.shape
    flat = m.reshape(-1)
    rng = np.random.default_rng(seed)

    boot_iqm = np.empty(n_boot, dtype=float)
    boot_mean = np.empty(n_boot, dtype=float)
    chunk = max(1, min(n_boot, int(2_000_000 // max(n_tasks * n_seeds, 1))))
    done = 0
    while done < n_boot:
        b = min(chunk, n_boot - done)
        t_idx = rng.integers(0, n_tasks, size=(b, n_tasks))
        s_idx = rng.integers(0, n_seeds, size=(b, n_tasks, n_seeds))
        t_exp = np.broadcast_to(t_idx[:, :, None], (b, n_tasks, n_seeds))
        samples = m[s_idx, t_exp].reshape(b, n_tasks * n_seeds)
        boot_iqm[done : done + b] = iqm_axis(samples)
        boot_mean[done : done + b] = samples.mean(axis=1)
        done += b

    alpha = (1.0 - ci) / 2.0
    q_lo, q_hi = 100.0 * alpha, 100.0 * (1.0 - alpha)

    def _ci(boot: np.ndarray, point: float) -> tuple[float, float, float]:
        lo, hi = np.percentile(boot, [q_lo, q_hi])
        return float(point), float(lo), float(hi)

    point_iqm = float(iqm_axis(flat))
    point_mean = float(flat.mean())
    return {"iqm": _ci(boot_iqm, point_iqm), "mean": _ci(boot_mean, point_mean)}


def build_figure(df: pd.DataFrame, style: str = "chinese_academic", n_boot: int = 4000, ci: float = 0.95, seed: int = 2021):
    data = df.copy()
    data["algorithm"] = data["algorithm"].astype(str).str.strip()
    data["task"] = data["task"].astype(str).str.strip()
    data["seed"] = pd.to_numeric(data["seed"], errors="raise").astype(int)
    data["score"] = pd.to_numeric(data["score"], errors="raise")

    algorithms = list(dict.fromkeys(data["algorithm"]))
    matrices: dict[str, np.ndarray] = {}
    for algo in algorithms:
        sub = data[data["algorithm"] == algo]
        pivot = sub.pivot_table(index="seed", columns="task", values="score", aggfunc="mean")
        if pivot.isna().any().any():
            raise ValueError(f"算法 {algo} 的 (seed, task) 评分矩阵不完整，请检查输入数据。")
        matrices[algo] = pivot.to_numpy(float)

    ci_results: dict[str, dict[str, tuple[float, float, float]]] = {}
    for i, algo in enumerate(algorithms):
        ci_results[algo] = stratified_bootstrap_ci(matrices[algo], n_boot=n_boot, ci=ci, seed=seed + 17 * i)
    ordered = sorted(algorithms, key=lambda a: ci_results[a]["iqm"][0], reverse=True)

    palette = get_palette("scifig_v1", kind="categorical")
    linestyles = ["-", "--", "-.", ":", (0, (5, 1.4, 1.0, 1.4, 1.0, 1.4)), (0, (3, 1.2))]
    markers = ["o", "s", "^", "D", "v", "P", "X"]
    styles = {
        a: {"color": palette[i % len(palette)], "linestyle": linestyles[i % len(linestyles)], "marker": markers[i % len(markers)]}
        for i, a in enumerate(ordered)
    }
    c_ink = "#2B3440"
    c_mute = "#576373"

    fig, axs = setup_figure(
        1,
        2,
        width_mm=148,
        height_mm=68,
        style=style,
        cjk=True,
        constrained_layout=True,
        gridspec_kw={"width_ratios": [1.06, 1.0]},
    )
    ax1, ax2 = axs

    # ---------------- Panel a: IQM / mean with 95% stratified CI ------------
    n = len(ordered)
    y = np.arange(n)[::-1].astype(float)
    iqm_all = np.array([ci_results[a]["iqm"] for a in ordered])
    mean_all = np.array([ci_results[a]["mean"] for a in ordered])
    data_lo = float(min(iqm_all[:, 1].min(), mean_all[:, 1].min()))
    data_hi = float(max(iqm_all[:, 2].max(), mean_all[:, 2].max()))
    span = max(data_hi - data_lo, 1.0)
    x_left = data_lo - 0.07 * span
    x_right = data_hi + 0.205 * span

    # Mean: open diamond + thin light CI line
    ax1.hlines(y, mean_all[:, 1], mean_all[:, 2], color="#9AA5B1", linewidth=1.1, alpha=0.9, zorder=2)
    ax1.plot(mean_all[:, 0], y, linestyle="none", marker="D", markersize=4.6, markerfacecolor="white", markeredgecolor=c_mute, markeredgewidth=0.9, zorder=4)
    # IQM: filled circle + coloured CI bar
    for yi, algo in zip(y, ordered):
        st = styles[algo]
        pt, lo, hi = ci_results[algo]["iqm"]
        ax1.errorbar(
            pt,
            yi,
            xerr=[[pt - lo], [hi - pt]],
            fmt="none",
            ecolor=st["color"],
            elinewidth=1.6,
            capsize=3.0,
            capthick=1.2,
            zorder=4,
        )
        ax1.plot(pt, yi, linestyle="none", marker="o", markersize=6.4, color=st["color"], markeredgecolor="white", markeredgewidth=0.9, zorder=5)
        ax1.text(hi + 0.032 * span, yi, f"{pt:.1f}", ha="left", va="center", fontsize=7.1, color=st["color"], fontweight="bold")

    ax1.set_yticks(y)
    ax1.set_yticklabels(ordered)
    ax1.set_ylim(-0.65, n - 0.35)
    ax1.set_xlim(x_left, x_right)
    ax1.set_xlabel("归一化得分（越高越好）", labelpad=5)
    ax1.grid(False, axis="y")
    apply_clean_grid(ax1, axis="x", color="#DCE4EB", lw=0.55)
    ax1.tick_params(axis="y", length=0, pad=5)
    ax1.set_title("IQM 与 95% 分层 bootstrap CI", fontsize=9.0, pad=7, color=c_ink)

    # Two compact entries in a single row above the data rows (upper-left corner),
    # clear of every confidence interval and numeric label.
    legend_a = [
        Line2D([0], [0], linestyle="none", marker="o", markersize=5.4, color=c_mute, markeredgecolor="white", label="IQM（95% 分层 CI）"),
        Line2D([0], [0], linestyle="none", marker="D", markersize=4.4, markerfacecolor="white", markeredgecolor=c_mute, label="均值"),
    ]
    ax1.legend(
        handles=legend_a,
        loc="upper left",
        ncol=2,
        fontsize=6.4,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.35,
        handlelength=1.5,
        handletextpad=0.4,
        columnspacing=1.0,
        borderaxespad=0.3,
    )

    # ---------------- Panel b: performance profiles --------------------------
    all_scores = data["score"].to_numpy(float)
    thr = np.linspace(float(all_scores.min()) - 1.0, float(all_scores.max()) + 1.0, 240)
    for algo in ordered:
        frac = performance_profile(matrices[algo], thr)
        st = styles[algo]
        ax2.plot(thr, frac, color=st["color"], linestyle=st["linestyle"], linewidth=1.45, drawstyle="steps-post", label=algo, zorder=3)
        # Down-sample markers along the step curve for CVD-friendly encoding.
        idx = np.linspace(6, len(thr) - 6, 6).astype(int)
        ax2.plot(thr[idx], frac[idx], linestyle="none", marker=st["marker"], markersize=3.4, markerfacecolor="white", markeredgecolor=st["color"], markeredgewidth=1.0, zorder=4)

    ax2.set_xlim(float(thr.min()), float(thr.max()))
    ax2.set_ylim(0.0, 1.05)
    ax2.set_yticks([0.0, 0.25, 0.50, 0.75, 1.0])
    ax2.set_xlabel("归一化得分阈值 τ", labelpad=5)
    ax2.set_ylabel("得分 ≥ τ 的运行比例", labelpad=5)
    apply_clean_grid(ax2, axis="y", color="#DCE4EB", lw=0.55)
    ax2.set_title("性能轮廓曲线", fontsize=9.0, pad=7, color=c_ink)
    handles_b = [
        Line2D([0], [0], color=styles[a]["color"], linestyle=styles[a]["linestyle"], linewidth=1.45, marker=styles[a]["marker"], markersize=3.8, markerfacecolor="white", markeredgewidth=1.0, label=a)
        for a in ordered
    ]
    ax2.legend(handles=handles_b, loc="lower left", fontsize=6.8, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.94, borderpad=0.42, handlelength=2.0, handletextpad=0.5, labelspacing=0.32, borderaxespad=0.4, title="算法（按 IQM 降序）", title_fontsize=6.7)

    add_panel_labels(axs, style="lowercase_bold", x=[-0.135, -0.145], y=1.035, fontsize=9.5)

    extra = {
        "template_id": "24_multi_seed_rliable",
        "synthetic_data": True,
        "data_note": "Synthetic simulated multi-task multi-seed scores for template demonstration only.",
        "n_algorithms": n,
        "n_tasks": int(matrices[ordered[0]].shape[1]),
        "n_seeds": int(matrices[ordered[0]].shape[0]),
        "bootstrap": {"n_resamples": int(n_boot), "ci": float(ci), "seed": int(seed), "stratified": True},
        "iqm": {a: {"estimate": round(ci_results[a]["iqm"][0], 4), "ci_low": round(ci_results[a]["iqm"][1], 4), "ci_high": round(ci_results[a]["iqm"][2], 4)} for a in ordered},
        "mean": {a: {"estimate": round(ci_results[a]["mean"][0], 4), "ci_low": round(ci_results[a]["mean"][1], 4), "ci_high": round(ci_results[a]["mean"][2], 4)} for a in ordered},
    }
    return fig, extra


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_path = Path(args.data).expanduser().resolve()
    out_stem = Path(args.out).expanduser()
    if not out_stem.is_absolute():
        out_stem = (Path.cwd() / out_stem).resolve()
    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
    if not data_path.is_file():
        raise FileNotFoundError(f"输入数据不存在: {data_path}")

    df = pd.read_csv(data_path, encoding="utf-8")
    fig, extra = build_figure(df, style=args.style, n_boot=args.n_boot, ci=args.ci, seed=args.seed)
    result = export_figure(
        fig,
        out_stem,
        formats=formats,
        dpi=args.dpi,
        data_files=[data_path],
        script_path=Path(__file__).resolve(),
        style_name=args.style,
        extra_meta=extra,
    )
    print(f"[24_multi_seed_rliable] rows={len(df)} -> {out_stem}")
    for a, rec in extra["iqm"].items():
        print(f"  {a}: IQM={rec['estimate']:.2f} 95%CI=[{rec['ci_low']:.2f}, {rec['ci_high']:.2f}]")
    for fmt, p in result["outputs"].items():
        print(f"  {fmt}: {p}")
    print(f"  meta: {result['meta_path']}")
    if result["warnings"]:
        print(f"  layout warnings: {len(result['warnings'])}")
        for w in result["warnings"]:
            print("   -", w.get("message"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
