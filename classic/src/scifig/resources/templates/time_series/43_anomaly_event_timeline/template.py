#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 43 — 多通道时序异常检测时间轴 (Multi-Track Time-Series Anomaly Timeline).

Composite time-series anomaly detection diagnostic figure:
- Left shared-x multi-track stack:
  (a) Raw multi-channel sensor signals (Vibration RMS & Bearing Temp) with
      shaded ground-truth anomaly spans and a shaded historical calibration
      region ending at the strictly causal data-visibility boundary;
  (b) Streaming causal anomaly score with detection threshold, alert fill,
      and causal look-back rolling window width indicator W;
- Right companion diagnostics:
  (c) Normal vs. anomaly score density with threshold τ (TPR / FPR);
  (d) Event-aligned anomaly-score profile around onset ``t - t_event``.

All data in ``sample_data.csv`` are SYNTHETIC SIMULATED DATA.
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
from matplotlib.patches import Patch  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.timeseries import (  # noqa: E402
    detect_contiguous_spans,
    plot_event_aligned_profile,
    plot_multitrack_anomaly_timeline,
    plot_score_distribution_threshold,
)

HERE = Path(__file__).resolve().parent


def generate_synthetic_data(out_csv: Path, n_steps: int = 360, seed: int = 4303) -> pd.DataFrame:
    """Generate deterministic 2-channel industrial sensor anomaly series."""
    rng = np.random.default_rng(seed)
    t = np.arange(n_steps, dtype=float)  # 0 .. 359 s

    # Nominal diurnal/harmonic operating baseline + sensor noise
    vib = 1.2 + 0.18 * np.sin(2.0 * np.pi * t / 65.0) + rng.normal(0.0, 0.08, size=n_steps)
    temp = 54.0 + 1.4 * np.sin(2.0 * np.pi * t / 120.0) + 0.008 * t + rng.normal(0.0, 0.25, size=n_steps)

    gt_mask = np.zeros(n_steps, dtype=bool)
    # Three distinct fault episodes strictly in the online test period (t >= 110)
    events = [(152, 170, 1.35, 4.8), (225, 245, 1.65, 6.2), (296, 314, 1.45, 5.4)]
    for s0, s1, dv, dt_c in events:
        gt_mask[s0 : s1 + 1] = True
        span = np.linspace(0.0, np.pi, s1 - s0 + 1)
        envelope = np.sin(span) ** 0.75
        vib[s0 : s1 + 1] += dv * envelope + rng.normal(0.0, 0.12, size=envelope.size)
        temp[s0 : s1 + 1] += dt_c * np.linspace(0.25, 1.0, envelope.size)

    # Strictly causal rolling z-score fusion (look-back window W=20 s, calibrated on t < 110)
    cal_mask = t < 110.0
    v_mu, v_sd = float(np.mean(vib[cal_mask])), float(np.std(vib[cal_mask], ddof=1))
    c_mu, c_sd = float(np.mean(temp[cal_mask])), float(np.std(temp[cal_mask], ddof=1))
    raw_z = np.sqrt(((vib - v_mu) / v_sd) ** 2 + 0.65 * ((temp - c_mu) / c_sd) ** 2)

    # Causal EWMA / rolling smoothing using ONLY past observations (j <= k)
    W = 20
    score = np.zeros(n_steps, dtype=float)
    for k in range(n_steps):
        lo = max(0, k - W + 1)
        weights = np.exp(np.linspace(-2.2, 0.0, k - lo + 1))
        weights /= weights.sum()
        score[k] = float(np.dot(weights, raw_z[lo : k + 1]))

    df = pd.DataFrame(
        {
            "time_s": t,
            "vibration_g": np.round(vib, 4),
            "temperature_c": np.round(temp, 4),
            "anomaly_score": np.round(score, 4),
            "gt_anomaly": gt_mask.astype(int),
            "threshold": 3.4,
            "causal_split_s": 110.0,
            "rolling_window_s": float(W),
        }
    )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="多通道时序异常检测时间轴与因果窗口可视化")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.sort_values("time_s").reset_index(drop=True)
    t = data["time_s"].to_numpy(float)
    vib = data["vibration_g"].to_numpy(float)
    temp = data["temperature_c"].to_numpy(float)
    score = data["anomaly_score"].to_numpy(float)
    gt = data["gt_anomaly"].to_numpy(int) == 1
    threshold = float(data["threshold"].iloc[0])
    causal_split = float(data["causal_split_s"].iloc[0])
    win_w = float(data["rolling_window_s"].iloc[0])

    palette = get_palette("scifig_v1", kind="categorical")
    c_vib = palette[0]
    c_temp = palette[2]
    c_score = "#1F2937"
    c_gt = palette[1]
    c_alert = "#B91C1C"

    fig = setup_figure(1, 1, width_mm=176, height_mm=118, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(3, 2, width_ratios=[1.65, 1.0], height_ratios=[1.0, 1.0, 1.15])
    ax_v = fig.add_subplot(gs[0, 0])
    ax_t = fig.add_subplot(gs[1, 0], sharex=ax_v)
    ax_s = fig.add_subplot(gs[2, 0], sharex=ax_v)
    ax_kde = fig.add_subplot(gs[0:2, 1])
    ax_ev = fig.add_subplot(gs[2, 1])

    metrics = plot_multitrack_anomaly_timeline(
        axes=[ax_v, ax_t, ax_s],
        time=t,
        channels=[
            {"name": "振动 RMS", "unit": "g", "values": vib, "color": c_vib},
            {"name": "轴承温度", "unit": "°C", "values": temp, "color": c_temp},
        ],
        score=score,
        threshold=threshold,
        gt_mask=gt,
        causal_boundary_t=causal_split,
        rolling_window_span=(causal_split + 8.0, causal_split + 8.0 + win_w),
        gt_color=c_gt,
        score_color=c_score,
        alert_color=c_alert,
        use_chinese=True,
    )

    ax_v.set_ylim(float(vib.min()) - 0.12, float(vib.max()) + 0.62)
    ax_v.set_title("多通道原始信号与在线因果异常评分", fontsize=8.8, pad=5)
    ax_v.text(
        causal_split * 0.5,
        float(vib.max()) + 0.52,
        "离线标定区 (t < 110 s)",
        ha="center",
        va="top",
        fontsize=6.3,
        color="#475569",
    )
    ax_v.text(
        causal_split + 8.0,
        float(vib.max()) + 0.52,
        "严格因果在线推理区 →",
        ha="left",
        va="top",
        fontsize=6.3,
        color="#1F2937",
        fontweight="bold",
    )

    ax_s.set_ylabel("异常分数 s_t", labelpad=4)
    ax_s.set_xlabel("时间 t (s)")
    ax_s.set_ylim(0.0, float(score.max()) * 1.38)
    ax_s.text(
        0.015,
        0.94,
        f"在线 P={metrics['precision']:.2f} | R={metrics['recall']:.2f} | F1={metrics['f1']:.2f}",
        transform=ax_s.transAxes,
        ha="left",
        va="top",
        fontsize=6.2,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
        zorder=7,
    )

    # Right-top panel: score distribution (online region strictly t >= causal_split)
    online = t >= causal_split
    dist_metrics = plot_score_distribution_threshold(
        ax_kde,
        normal_scores=score[online & (~gt)],
        anomaly_scores=score[online & gt],
        threshold=threshold,
        use_chinese=True,
    )
    ax_kde.set_xlabel("在线异常分数 s_t")
    ax_kde.set_ylabel("核密度估计 KDE")
    ax_kde.set_title("分数分布与阈值分离度", fontsize=8.8, pad=5)
    ax_kde.legend(loc="upper right", fontsize=6.3, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92)
    ax_kde.text(
        0.58,
        0.60,
        f"TPR = {dist_metrics['tpr']*100:.1f}%\nFPR = {dist_metrics['fpr']*100:.1f}%",
        transform=ax_kde.transAxes,
        ha="center",
        va="top",
        fontsize=6.4,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
    )

    # Right-bottom panel: event-aligned profile around GT anomaly onset
    gt_spans = detect_contiguous_spans(t, gt)
    onset_times = [s[0] for s in gt_spans]
    ev_metrics = plot_event_aligned_profile(
        ax_ev,
        time=t,
        signal=score,
        event_times=onset_times,
        pre_window=15.0,
        post_window=25.0,
        color=c_vib,
        use_chinese=True,
    )
    ax_ev.axhline(threshold, color=c_alert, lw=0.9, ls="--", zorder=2.5)
    ax_ev.set_xlabel("相对故障起始时间 t − t_onset (s)")
    ax_ev.set_ylabel("异常分数 s_t")
    ax_ev.set_title("事件对齐响应剖面", fontsize=8.8, pad=5)
    ax_ev.legend(loc="upper left", fontsize=6.1, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92)

    handles = [
        Patch(facecolor=c_gt, alpha=0.22, edgecolor="none", label="真实异常区间 (GT)"),
        Patch(facecolor="#64748B", alpha=0.14, edgecolor="none", label="离线标定窗口（无未来泄漏）"),
        Line2D([0], [0], color="#475569", lw=1.0, ls="--", label="因果数据可见性边界"),
        Line2D([0], [0], color=c_alert, lw=1.0, ls="--", label=f"检测阈值 τ = {threshold:g}"),
        Patch(facecolor=c_alert, alpha=0.25, edgecolor="none", label="触发告警区域"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=5,
        fontsize=6.4,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        columnspacing=0.85,
        handlelength=1.6,
    )

    add_panel_labels([ax_v, ax_s, ax_kde, ax_ev], style="lowercase_bold", x=-0.12, y=1.04, fontsize=9.5)

    extra = {
        "template_id": "43_anomaly_event_timeline",
        "synthetic_data": True,
        "data_note": "Synthetic 2-channel industrial sensor anomaly time series with strictly causal rolling score for template demonstration only.",
        "timeline_metrics": metrics,
        "distribution_metrics": dist_metrics,
        "event_profile_metrics": ev_metrics,
        "causal_split_s": causal_split,
        "rolling_window_s": win_w,
    }
    return fig, extra


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_path = Path(args.data).expanduser().resolve()
    if not data_path.is_file():
        raise FileNotFoundError(data_path)

    out_stem = Path(args.out).expanduser()
    if not out_stem.is_absolute():
        out_stem = (Path.cwd() / out_stem).resolve()
    formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]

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
    print(f"[43_anomaly_event_timeline] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
