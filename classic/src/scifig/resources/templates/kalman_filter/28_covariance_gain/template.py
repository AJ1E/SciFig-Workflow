#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 28 — 协方差演化与卡尔曼增益 (Covariance sqrt(P) & Kalman Gain Evolution).

Two stacked, time-shared panels comparing a fixed-noise Kalman filter (KF)
against an adaptive Kalman filter (AKF): (a) posterior standard deviation
sqrt(P_kk) and (b) Kalman gain K_k.  A measurement-noise burst regime is
shaded on both panels and key dynamic events are annotated.  All data in
``sample_data.csv`` are SYNTHETIC SIMULATED DATA.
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
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="协方差演化与卡尔曼增益对比（KF vs AKF，双面板）")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def _boxed_note(
    ax,
    text: str,
    xy: tuple[float, float],
    xytext: tuple[float, float],
    *,
    color: str,
    edgecolor: str,
    tail: tuple[float, float] | None = None,
    rad: float = 0.0,
    ha: str = "left",
    va: str = "center",
    zorder: float = 8.0,
):
    """Rounded text box plus a separate leader arrow.

    The leader is an empty-text annotation, so layout diagnostics measure only
    the visible text box and the arrow can start cleanly at the box edge.
    """
    if tail is not None:
        ax.annotate(
            "",
            xy=xy,
            xytext=tail,
            arrowprops=dict(
                arrowstyle="-|>",
                color=color,
                lw=0.8,
                shrinkA=0,
                shrinkB=3,
                connectionstyle=f"arc3,rad={rad}",
            ),
            zorder=zorder - 1,
        )
    return ax.text(
        xytext[0],
        xytext[1],
        text,
        ha=ha,
        va=va,
        fontsize=6.7,
        color=color,
        linespacing=1.2,
        bbox=dict(boxstyle="round,pad=0.26", facecolor="white", edgecolor=edgecolor, alpha=0.93),
        zorder=zorder,
    )


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.copy()
    for col in ("time_s", "sqrtP_kf_m", "sqrtP_akf_m", "gain_kf", "gain_akf", "r_hat_akf_m2"):
        data[col] = pd.to_numeric(data[col], errors="raise")
    data["spike_flag"] = pd.to_numeric(data.get("spike_flag", 0), errors="coerce").fillna(0).astype(int)
    data = data.sort_values("time_s").reset_index(drop=True)

    t = data["time_s"].to_numpy(float)
    sp_kf = data["sqrtP_kf_m"].to_numpy(float)
    sp_akf = data["sqrtP_akf_m"].to_numpy(float)
    g_kf = data["gain_kf"].to_numpy(float)
    g_akf = data["gain_akf"].to_numpy(float)
    rhat = data["r_hat_akf_m2"].to_numpy(float)
    spike = data["spike_flag"].to_numpy(int) == 1
    burst = (t >= 18.0) & (t <= 24.0) if not np.any(spike) else spike

    kf_st = get_semantic_style("KF")
    akf_st = get_semantic_style("AKF")
    c_ink = "#2B3440"
    c_mute = "#576373"
    c_spike = "#B84F0B"

    fig, axs = setup_figure(
        2,
        1,
        width_mm=140,
        height_mm=98,
        style=style,
        cjk=True,
        constrained_layout=True,
        sharex=True,
    )
    ax1, ax2 = list(np.atleast_1d(axs))

    # ---------------- Shaded noise-burst regime on both panels ----------------
    if np.any(burst):
        edges = np.flatnonzero(np.diff(np.concatenate([[0], burst.astype(int), [0]])))
        for ax in (ax1, ax2):
            for i in range(0, len(edges), 2):
                ax.axvspan(
                    t[edges[i]],
                    t[edges[i + 1] - 1],
                    color=c_spike,
                    alpha=0.085,
                    linewidth=0,
                    zorder=0.4,
                )

    # ---------------- Panel a: posterior standard deviation sqrt(P) -----------
    ax1.plot(t, sp_kf, color=kf_st["color"], linestyle="-", linewidth=1.45, zorder=3.2)
    ax1.plot(t, sp_akf, color=akf_st["color"], linestyle="-", linewidth=1.55, zorder=3.6)

    ymax1 = float(max(sp_kf.max(), sp_akf.max()))
    ax1.set_ylim(0.0, ymax1 * 1.22)
    ax1.set_xlim(float(t.min()), float(t.max()))
    ax1.set_ylabel("后验标准差 √Pₖₖ (m)", labelpad=5)
    ax1.grid(False, axis="x")
    apply_clean_grid(ax1, axis="y", color="#DCE4EB", lw=0.55)
    ax1.set_title("协方差演化：AKF 随新息在线调整 Rₖ", loc="left", fontsize=8.8, color=c_ink, pad=4)

    # Annotate the AKF peak in the burst regime.
    if np.any(burst):
        idx_b = np.flatnonzero(burst)
        k_pk = idx_b[int(np.argmax(sp_akf[idx_b]))]
        ax1.plot(t[k_pk], sp_akf[k_pk], marker="o", markersize=4.2, markerfacecolor="white", markeredgecolor=akf_st["color"], markeredgewidth=1.1, zorder=6)
        # Note placed in the free upper-left pocket of panel (a); the leader
        # arrow runs above the settled AKF trace to the burst peak.
        _boxed_note(
            ax1,
            "协方差自适应抬升\n峰值 √P = %.2f m (t = %.1f s)" % (float(sp_akf[k_pk]), float(t[k_pk])),
            xy=(float(t[k_pk]), float(sp_akf[k_pk])),
            xytext=(float(t[k_pk]) - 19.0, 0.555),
            tail=(float(t[k_pk]) - 8.0, 0.555),
            rad=-0.12,
            color=akf_st["color"],
            edgecolor="#E8CBD6",
        )
    # Annotate the fixed-filter steady-state floor (lower-right pocket).
    _boxed_note(
        ax1,
        "KF 稳态 √P ≈ %.3f m" % float(sp_kf[-1]),
        xy=(float(t[-1]) - 2.0, float(sp_kf[-1])),
        xytext=(float(t[-1]) - 8.8, 0.095),
        tail=(float(t[-1]) - 8.8, 0.095),
        rad=0.15,
        ha="right",
        color=kf_st["color"],
        edgecolor="#C9DAE7",
    )
    if np.any(burst):
        ax1.text(
            0.5 * (t[np.flatnonzero(burst)[0]] + t[np.flatnonzero(burst)[-1]]),
            ymax1 * 1.205,
            "量测噪声突增期",
            ha="center",
            va="top",
            fontsize=6.6,
            color="#9C4310",
            zorder=7,
        )
    leg1 = ax1.legend(
        handles=[
            Line2D([0], [0], color=kf_st["color"], lw=1.5, label="KF（固定 R）"),
            Line2D([0], [0], color=akf_st["color"], lw=1.6, label="AKF（自适应 Rₖ）"),
        ],
        loc="upper right",
        fontsize=6.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.4,
        handlelength=2.0,
        handletextpad=0.5,
        borderaxespad=0.4,
    )
    leg1.set_zorder(10)

    # ---------------- Panel b: Kalman gain K_k --------------------------------
    ax2.plot(t, g_kf, color=kf_st["color"], linestyle="-", linewidth=1.45, zorder=3.2)
    ax2.plot(t, g_akf, color=akf_st["color"], linestyle="-", linewidth=1.55, zorder=3.6)

    ax2.set_ylim(-0.02, 1.12)
    ax2.set_ylabel("卡尔曼增益 Kₖ", labelpad=5)
    ax2.set_xlabel("时间 t (s)", labelpad=5)
    ax2.set_xticks(np.arange(0.0, 37.0, 4.0))
    ax2.grid(False, axis="x")
    apply_clean_grid(ax2, axis="y", color="#DCE4EB", lw=0.55)
    ax2.set_title("增益响应：AKF 在突增期自动压低量测权重", loc="left", fontsize=8.8, color=c_ink, pad=4)

    if np.any(burst):
        idx_b = np.flatnonzero(burst)
        k_min = idx_b[int(np.argmin(g_akf[idx_b]))]
        ax2.plot(t[k_min], g_akf[k_min], marker="o", markersize=4.2, markerfacecolor="white", markeredgecolor=akf_st["color"], markeredgewidth=1.1, zorder=6)
        # Free upper-left pocket of panel (b): the leader arrow drops onto the
        # AKF gain minimum, away from every other annotation box.
        _boxed_note(
            ax2,
            "AKF 增益骤降\nKₖ = %.3f (t = %.1f s)" % (float(g_akf[k_min]), float(t[k_min])),
            xy=(float(t[k_min]), float(g_akf[k_min])),
            xytext=(float(t[k_min]) - 14.9, 0.80),
            tail=(float(t[k_min]) - 3.8, 0.80),
            rad=-0.22,
            color=akf_st["color"],
            edgecolor="#E8CBD6",
        )
        ax2.text(
            0.5 * (t[idx_b[0]] + t[idx_b[-1]]),
            1.085,
            "突增期 Rₖ 估计升至 %.1f m²" % float(rhat.max()),
            ha="center",
            va="top",
            fontsize=6.5,
            color="#9C4310",
            zorder=7,
        )
    # KF fixed steady-state gain: right-hand pocket above the flat 0.126 line.
    _boxed_note(
        ax2,
        "KF 增益维持 %.3f" % float(g_kf[-1]),
        xy=(float(t[-1]) - 2.0, float(g_kf[-1])),
        xytext=(float(t[-1]) - 11.4, 0.30),
        tail=(float(t[-1]) - 2.9, 0.26),
        rad=-0.10,
        color=kf_st["color"],
        edgecolor="#C9DAE7",
    )
    leg2 = ax2.legend(
        handles=[
            Line2D([0], [0], color=kf_st["color"], lw=1.5, label="KF（固定 R）"),
            Line2D([0], [0], color=akf_st["color"], lw=1.6, label="AKF（自适应 Rₖ）"),
        ],
        loc="upper right",
        fontsize=6.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.94,
        borderpad=0.4,
        handlelength=2.0,
        handletextpad=0.5,
        borderaxespad=0.4,
    )
    leg2.set_zorder(10)

    add_panel_labels([ax1, ax2], style="lowercase_bold", x=-0.098, y=1.018, fontsize=9.5)

    extra = {
        "template_id": "28_covariance_gain",
        "synthetic_data": True,
        "data_note": "Synthetic simulated covariance and Kalman-gain evolution for template demonstration only.",
        "n_samples": int(len(data)),
        "spike_window_s": [float(t[burst][0]), float(t[burst][-1])] if np.any(burst) else None,
        "sqrtP_kf_final_m": round(float(sp_kf[-1]), 4),
        "sqrtP_akf_peak_m": round(float(sp_akf.max()), 4),
        "sqrtP_akf_peak_time_s": round(float(t[int(np.argmax(sp_akf))]), 2),
        "gain_kf_range": [round(float(g_kf.min()), 4), round(float(g_kf.max()), 4)],
        "gain_akf_min": round(float(g_akf.min()), 4),
        "R_hat_peak_m2": round(float(rhat.max()), 4),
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
    fig, extra = build_figure(df, style=args.style)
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
    print(f"[28_covariance_gain] rows={len(df)} -> {out_stem}")
    print(
        f"  sqrtP_KF_end={extra['sqrtP_kf_final_m']:.3f} m  sqrtP_AKF_peak={extra['sqrtP_akf_peak_m']:.3f} m  "
        f"gain_AKF_min={extra['gain_akf_min']:.3f}  R_hat_peak={extra['R_hat_peak_m2']:.2f} m^2"
    )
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
