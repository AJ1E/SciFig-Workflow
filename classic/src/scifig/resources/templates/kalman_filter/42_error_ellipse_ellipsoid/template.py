#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 42 — 2D 误差椭圆与 3D 误差椭球轨迹 (2D Error Ellipses & 3D Error Ellipsoids).

Two-panel spatial uncertainty visualization:
(a) Equal-aspect 2D trajectory (Ground truth vs EKF estimate) with exact 95%
    Gaussian covariance error ellipses (``chi2.ppf(0.95, df=2)``) at selected
    timestamps, showing uncertainty growth during a GNSS-denied segment and
    contraction after re-acquisition;
(b) Fixed-view 3D trajectory with exact 95% 3D covariance error ellipsoids
    (``chi2.ppf(0.95, df=3)``) and a companion 2D ground-plane shadow
    projection to eliminate 3D depth ambiguity.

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
from scipy.stats import chi2  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.kalman import (  # noqa: E402
    plot_3d_shadow_projection,
    plot_error_ellipse,
    plot_error_ellipsoid,
)
from scifig.domains.robotics import style_axes_3d  # noqa: E402

HERE = Path(__file__).resolve().parent


def generate_synthetic_data(out_csv: Path, n_steps: int = 121, seed: int = 4202) -> pd.DataFrame:
    """Generate a smooth 3D trajectory with correlated anisotropic covariances."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 24.0, n_steps)
    theta = np.linspace(0.0, 1.35 * np.pi, n_steps)

    x_true = 12.0 * np.sin(theta) + 0.45 * t
    y_true = 9.0 * (1.0 - np.cos(theta))
    z_true = 1.5 + 3.2 * np.sin(0.5 * theta) + 0.14 * t

    # GNSS-denied window between t=8s and t=15s inflates uncertainty
    outage = (t >= 8.0) & (t <= 15.0)
    rows = []
    err_drift = np.zeros(3)
    for k in range(n_steps):
        if outage[k]:
            frac = (t[k] - 8.0) / 7.0
            sx = 0.48 + 0.88 * frac
            sy = 0.34 + 0.52 * frac
            sz = 0.32 + 0.42 * frac
            err_drift = 0.90 * err_drift + rng.normal(0.0, [0.16, 0.12, 0.10])
        else:
            sx, sy, sz = 0.42, 0.28, 0.28
            err_drift = 0.55 * err_drift + rng.normal(0.0, [0.09, 0.07, 0.06])

        # Local tangent heading rotates covariance principal axes
        dx = 12.0 * np.cos(theta[k]) * (1.35 * np.pi / 24.0) + 0.45
        dy = 9.0 * np.sin(theta[k]) * (1.35 * np.pi / 24.0)
        yaw = float(np.arctan2(dy, dx))
        c, s = np.cos(yaw), np.sin(yaw)
        R = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        P = R @ np.diag([sx**2, sy**2, sz**2]) @ R.T
        # Slight x-z cross-correlation
        P[0, 2] = P[2, 0] = 0.25 * sx * sz * np.cos(yaw)

        rows.append(
            {
                "time_s": round(float(t[k]), 4),
                "x_true": round(float(x_true[k]), 4),
                "y_true": round(float(y_true[k]), 4),
                "z_true": round(float(z_true[k]), 4),
                "x_est": round(float(x_true[k] + err_drift[0]), 4),
                "y_est": round(float(y_true[k] + err_drift[1]), 4),
                "z_est": round(float(z_true[k] + err_drift[2]), 4),
                "p_xx": round(float(P[0, 0]), 5),
                "p_yy": round(float(P[1, 1]), 5),
                "p_zz": round(float(P[2, 2]), 5),
                "p_xy": round(float(P[0, 1]), 5),
                "p_xz": round(float(P[0, 2]), 5),
                "p_yz": round(float(P[1, 2]), 5),
                "gnss_outage": int(outage[k]),
                "keyframe": int(k in (12, 36, 62, 74, 102)),
            }
        )

    df = pd.DataFrame(rows)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="2D 误差椭圆与 3D 误差椭球轨迹可视化")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--view-elev", type=float, default=24.0, help="3D 俯仰角 (deg)")
    parser.add_argument("--view-azim", type=float, default=-54.0, help="3D 方位角 (deg)")
    return parser.parse_args(argv)


def build_figure(
    df: pd.DataFrame,
    style: str = "chinese_academic",
    view_elev: float = 24.0,
    view_azim: float = -54.0,
):
    data = df.sort_values("time_s").reset_index(drop=True)
    t = data["time_s"].to_numpy(float)
    truth = data[["x_true", "y_true", "z_true"]].to_numpy(float)
    est = data[["x_est", "y_est", "z_est"]].to_numpy(float)
    outage = data["gnss_outage"].to_numpy(int) == 1
    kf_idx = np.flatnonzero(data["keyframe"].to_numpy(int) == 1)

    palette = get_palette("scifig_v1", kind="categorical")
    c_truth = "#1F2937"
    c_est = palette[0]
    c_outage = palette[1]
    c_shadow = "#94A3B8"

    fig = setup_figure(1, 1, width_mm=174, height_mm=86, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.15])
    ax2d = fig.add_subplot(gs[0, 0])
    ax3d = fig.add_subplot(gs[0, 1], projection="3d")

    # ---------------- Panel a: 2D equal-aspect trajectory + 95% error ellipses
    ax2d.plot(truth[:, 0], truth[:, 1], color=c_truth, lw=1.35, ls="-", zorder=3.0)
    ax2d.plot(est[:, 0], est[:, 1], color=c_est, lw=1.25, ls="--", zorder=3.4)
    if np.any(outage):
        ax2d.plot(est[outage, 0], est[outage, 1], color=c_outage, lw=1.7, ls="-", zorder=3.8)

    offsets = [(0.2, 2.0), (2.0, -1.6), (2.3, 1.5), (0.8, 3.0), (-3.6, -2.0)]
    for i, k in enumerate(kf_idx):
        row = data.iloc[int(k)]
        cov2 = np.array([[row["p_xx"], row["p_xy"]], [row["p_xy"], row["p_yy"]]], dtype=float)
        col = c_outage if outage[k] else c_est
        plot_error_ellipse(
            ax2d,
            est[k, :2],
            cov2,
            confidence=0.95,
            edgecolor=col,
            facecolor=col,
            alpha=0.18 if outage[k] else 0.14,
            lw=1.05,
            zorder=2.6,
        )
        dx, dy = offsets[i % len(offsets)]
        ax2d.text(
            float(est[k, 0] + dx),
            float(est[k, 1] + dy),
            f"t={t[k]:.0f}s",
            fontsize=6.4,
            color=col,
            fontweight="bold" if outage[k] else "normal",
            ha="center",
            va="center",
            zorder=6.0,
        )

    ax2d.set_aspect("equal", adjustable="datalim")
    ax2d.set_xlabel("东向位置 x (m)")
    ax2d.set_ylabel("北向位置 y (m)")
    ax2d.set_title("2D 轨迹与 95% 误差椭圆 (χ² df=2)", fontsize=8.8, pad=6)
    apply_clean_grid(ax2d, axis="both", color="#E2E8F0", lw=0.45)
    r2 = float(np.sqrt(chi2.ppf(0.95, df=2)))
    ax2d.text(
        0.975,
        0.04,
        f"缩放半径 √χ²(0.95, 2) = {r2:.3f}\n橙色：GNSS 拒止期 (8–15 s)",
        transform=ax2d.transAxes,
        ha="right",
        va="bottom",
        fontsize=6.4,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
        zorder=7,
    )

    # ---------------- Panel b: 3D trajectory + 95% error ellipsoids + shadow
    z_floor = float(np.min(truth[:, 2]) - 1.6)
    plot_3d_shadow_projection(ax3d, truth, plane="z", plane_offset=z_floor, color=c_shadow, lw=0.9, linestyle="--", alpha=0.7)
    ax3d.plot(truth[:, 0], truth[:, 1], truth[:, 2], color=c_truth, lw=1.25, zorder=3.0)
    ax3d.plot(est[:, 0], est[:, 1], est[:, 2], color=c_est, lw=1.15, ls="--", zorder=3.3)
    if np.any(outage):
        ax3d.plot(est[outage, 0], est[outage, 1], est[outage, 2], color=c_outage, lw=1.55, zorder=3.7)

    for k in kf_idx:
        row = data.iloc[int(k)]
        cov3 = np.array(
            [
                [row["p_xx"], row["p_xy"], row["p_xz"]],
                [row["p_xy"], row["p_yy"], row["p_yz"]],
                [row["p_xz"], row["p_yz"], row["p_zz"]],
            ],
            dtype=float,
        )
        col = c_outage if outage[k] else c_est
        plot_error_ellipsoid(
            ax3d,
            est[k],
            cov3,
            confidence=0.95,
            color=col,
            alpha=0.18,
            wireframe_alpha=0.32,
            n_u=20,
            n_v=14,
            zorder=2.8,
        )
        # Drop-line from ellipsoid center to ground shadow for depth cue
        ax3d.plot(
            [est[k, 0], est[k, 0]],
            [est[k, 1], est[k, 1]],
            [z_floor, est[k, 2]],
            color=c_shadow,
            lw=0.6,
            ls=":",
            alpha=0.75,
        )

    style_axes_3d(ax3d, elev=view_elev, azim=view_azim, box_aspect=(1.15, 1.0, 0.72))
    ax3d.set_zlim(z_floor, float(np.max(est[:, 2]) + 1.8))
    ax3d.set_xticks([0, 6, 12, 18])
    ax3d.set_yticks([0, 6, 12, 18])
    ax3d.set_zticks([0, 3, 6, 9])
    ax3d.set_xlabel("x (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_ylabel("y (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_zlabel("z (m)", labelpad=-5, fontsize=7.6)
    ax3d.set_title("3D 轨迹与 95% 误差椭球 (χ² df=3)", fontsize=8.8, pad=0)

    handles = [
        Line2D([0], [0], color=c_truth, lw=1.4, label="真实轨迹"),
        Line2D([0], [0], color=c_est, lw=1.3, ls="--", label="EKF 估计（标称段）"),
        Line2D([0], [0], color=c_outage, lw=1.6, label="GNSS 拒止期（协方差膨胀）"),
        Patch(facecolor=c_est, edgecolor=c_est, alpha=0.25, label="95% 误差椭圆/椭球"),
        Line2D([0], [0], color=c_shadow, lw=0.95, ls="--", label="地面投影（消深度歧义）"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=5,
        fontsize=6.6,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        columnspacing=0.9,
        handlelength=1.8,
    )

    add_panel_labels([ax2d], style="lowercase_bold", x=-0.12, y=1.02, fontsize=9.5, labels=["a"])
    ax3d.text2D(0.01, 0.96, "b", transform=ax3d.transAxes, fontsize=9.5, fontweight="bold", ha="left", va="bottom")

    rmse_3d = float(np.sqrt(np.mean(np.sum((est - truth) ** 2, axis=1))))
    extra = {
        "template_id": "42_error_ellipse_ellipsoid",
        "synthetic_data": True,
        "data_note": "Synthetic 3D trajectory with GNSS-outage covariance inflation for template demonstration only.",
        "chi2_radius_2d_95": round(float(np.sqrt(chi2.ppf(0.95, df=2))), 4),
        "chi2_radius_3d_95": round(float(np.sqrt(chi2.ppf(0.95, df=3))), 4),
        "n_keyframes": int(kf_idx.size),
        "rmse_3d_m": round(rmse_3d, 4),
        "view_elev": float(view_elev),
        "view_azim": float(view_azim),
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
    fig, extra = build_figure(
        df, style=args.style, view_elev=args.view_elev, view_azim=args.view_azim
    )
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
    print(f"[42_error_ellipse_ellipsoid] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
