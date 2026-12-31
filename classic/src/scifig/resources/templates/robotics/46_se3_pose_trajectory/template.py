#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 46 — 3D SE(3) 机器人位姿轨迹与误差分析 (3D SE(3) Pose Trajectory & Errors).

Composite robotics localization / trajectory-tracking figure (zero heavy 3D
dependencies; native Matplotlib 3D):
- Panel a (left): 3D SE(3) trajectory with RGB (X/Y/Z) body
  coordinate triads at key poses + ground-plane 2D shadow projection;
- Panel b (top-right): Equal-aspect 2D top-down (x, y) projection comparing
  Ground Truth vs. VIO-Estimated trajectory;
- Panel c (bottom-right): Synchronized 3D position error (ATE, cm) and
  attitude orientation error (deg) over time with RMSE callout.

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

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.robotics import (  # noqa: E402
    euler_zyx_to_rotmat,
    plot_3d_trajectory_with_shadow,
    plot_se3_frame,
    style_axes_3d,
)

HERE = Path(__file__).resolve().parent


def generate_synthetic_data(out_csv: Path, n_steps: int = 161, seed: int = 4606) -> pd.DataFrame:
    """Generate a smooth 3D SE(3) UAV ascending lemniscate trajectory."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 20.0, n_steps)
    u = np.linspace(0.0, 1.85 * np.pi, n_steps)

    # Smooth 3D climbing figure-8 / spiral trajectory
    x_true = 3.2 * np.sin(u)
    y_true = 2.2 * np.sin(2.0 * u) * 0.55 + 0.16 * t
    z_true = 0.6 + 0.14 * t + 0.45 * np.sin(u)

    dx = np.gradient(x_true, t)
    dy = np.gradient(y_true, t)
    dz = np.gradient(z_true, t)
    yaw_true = np.arctan2(dy, dx)
    pitch_true = -np.arctan2(dz, np.hypot(dx, dy)) * 0.7
    roll_true = 0.28 * np.cos(u)

    # Realistic low-drift VIO estimate with correlated smooth drift
    drift = np.cumsum(rng.normal(0.0, [0.008, 0.008, 0.005], size=(n_steps, 3)), axis=0)
    drift *= np.linspace(0.2, 1.0, n_steps)[:, None]
    x_est = x_true + drift[:, 0] + rng.normal(0.0, 0.015, size=n_steps)
    y_est = y_true + drift[:, 1] + rng.normal(0.0, 0.015, size=n_steps)
    z_est = z_true + drift[:, 2] + rng.normal(0.0, 0.012, size=n_steps)

    roll_err = np.deg2rad(np.cumsum(rng.normal(0.0, 0.07, size=n_steps)) + rng.normal(0.0, 0.25, size=n_steps))
    pitch_err = np.deg2rad(np.cumsum(rng.normal(0.0, 0.06, size=n_steps)) + rng.normal(0.0, 0.22, size=n_steps))
    yaw_err = np.deg2rad(np.cumsum(rng.normal(0.0, 0.10, size=n_steps)) + rng.normal(0.0, 0.35, size=n_steps))

    pos_err_cm = np.linalg.norm(
        np.column_stack([x_est - x_true, y_est - y_true, z_est - z_true]), axis=1
    ) * 100.0
    ori_err_deg = np.rad2deg(np.sqrt(roll_err**2 + pitch_err**2 + yaw_err**2))

    kf_indices = set(np.linspace(0, n_steps - 1, 8, dtype=int).tolist())
    df = pd.DataFrame(
        {
            "time_s": np.round(t, 4),
            "x_true": np.round(x_true, 4),
            "y_true": np.round(y_true, 4),
            "z_true": np.round(z_true, 4),
            "x_est": np.round(x_est, 4),
            "y_est": np.round(y_est, 4),
            "z_est": np.round(z_est, 4),
            "roll_rad": np.round(roll_true, 5),
            "pitch_rad": np.round(pitch_true, 5),
            "yaw_rad": np.round(yaw_true, 5),
            "pos_err_cm": np.round(pos_err_cm, 4),
            "ori_err_deg": np.round(ori_err_deg, 4),
            "keyframe": [1 if i in kf_indices else 0 for i in range(n_steps)],
        }
    )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="3D SE(3) 机器人位姿轨迹与位置/姿态误差分析")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--view-elev", type=float, default=25.0, help="3D 俯仰角 (deg)")
    parser.add_argument("--view-azim", type=float, default=-52.0, help="3D 方位角 (deg)")
    return parser.parse_args(argv)


def build_figure(
    df: pd.DataFrame,
    style: str = "chinese_academic",
    view_elev: float = 25.0,
    view_azim: float = -52.0,
):
    data = df.sort_values("time_s").reset_index(drop=True)
    t = data["time_s"].to_numpy(float)
    truth = data[["x_true", "y_true", "z_true"]].to_numpy(float)
    est = data[["x_est", "y_est", "z_est"]].to_numpy(float)
    pos_err = data["pos_err_cm"].to_numpy(float)
    ori_err = data["ori_err_deg"].to_numpy(float)
    kf_idx = np.flatnonzero(data["keyframe"].to_numpy(int) == 1)

    palette = get_palette("scifig_v1", kind="categorical")
    c_truth = "#1F2937"
    c_est = palette[0]
    c_ori = palette[1]
    c_shadow = "#94A3B8"

    fig = setup_figure(1, 1, width_mm=176, height_mm=104, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(2, 2, width_ratios=[1.22, 1.0], height_ratios=[1.05, 0.95], wspace=0.22)
    ax3d = fig.add_subplot(gs[:, 0], projection="3d")
    ax_top = fig.add_subplot(gs[0, 1])
    ax_err = fig.add_subplot(gs[1, 1])

    # ---------------- Panel a: 3D SE(3) pose trajectory + RGB triads ----------
    z_floor = 0.0
    plot_3d_trajectory_with_shadow(
        ax3d,
        truth,
        color=c_truth,
        lw=1.35,
        linestyle="-",
        shadow_z=z_floor,
        shadow_color=c_shadow,
    )
    ax3d.plot(est[:, 0], est[:, 1], est[:, 2], color=c_est, lw=1.25, ls="--", zorder=3.5)

    for k in kf_idx:
        row = data.iloc[int(k)]
        R = euler_zyx_to_rotmat(float(row["roll_rad"]), float(row["pitch_rad"]), float(row["yaw_rad"]))
        plot_se3_frame(
            ax3d,
            truth[k],
            R,
            scale=0.68,
            lw=1.45,
            axis_colors=("#B84F0B", "#1B8A6B", "#09699E"),
            origin_marker=True,
            zorder=4.5,
        )

    style_axes_3d(ax3d, elev=view_elev, azim=view_azim, box_aspect=(1.12, 1.05, 0.78))
    ax3d.set_zlim(z_floor, float(np.max(truth[:, 2]) + 0.9))
    ax3d.set_xticks([-3, -1, 1, 3])
    ax3d.set_yticks([0, 1, 2, 3, 4])
    ax3d.set_zticks([0, 1, 2, 3, 4])
    ax3d.set_xlabel("x (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_ylabel("y (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_zlabel("z (m)", labelpad=-5, fontsize=7.6)
    ax3d.set_title("3D SE(3) 机体坐标系与位姿轨迹", fontsize=8.8, pad=0)

    # ---------------- Panel b: 2D Top-Down Projection -------------------------
    ax_top.plot(truth[:, 0], truth[:, 1], color=c_truth, lw=1.35, ls="-", label="真值轨迹", zorder=3.0)
    ax_top.plot(est[:, 0], est[:, 1], color=c_est, lw=1.25, ls="--", label="VIO 估计轨迹", zorder=3.4)
    ax_top.scatter([truth[0, 0]], [truth[0, 1]], s=26, color="#1B8A6B", edgecolors="white", lw=0.6, zorder=4.5, label="起点")
    ax_top.scatter([truth[-1, 0]], [truth[-1, 1]], s=34, marker="*", color="#B91C1C", edgecolors="white", lw=0.4, zorder=4.5, label="终点")
    ax_top.set_xlim(-3.7, 3.7)
    ax_top.set_ylim(-0.45, 4.15)
    ax_top.set_aspect("equal", adjustable="box")
    ax_top.set_xlabel("x (m)")
    ax_top.set_ylabel("y (m)")
    ax_top.set_title("俯视 2D (x, y) 平面投影", fontsize=8.8, pad=5)
    apply_clean_grid(ax_top, axis="both", color="#E2E8F0", lw=0.45)
    ax_top.legend(loc="upper right", fontsize=5.9, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92, ncol=2)

    # ---------------- Panel c: Position & Orientation Error -------------------
    ax_err.plot(t, pos_err, color=c_est, lw=1.25, label="位置误差 ATE (cm)", zorder=3.2)
    ax_err.set_xlabel("时间 t (s)")
    ax_err.set_ylabel("位置误差 (cm)", color=c_est)
    ax_err.tick_params(axis="y", colors=c_est)
    ax_err.set_xlim(float(t.min()), float(t.max()))
    ax_err.set_ylim(0.0, float(pos_err.max()) * 1.42)
    apply_clean_grid(ax_err, axis="y", color="#E2E8F0", lw=0.45)
    ax_err.grid(False, axis="x")

    ax_err_r = ax_err.twinx()
    ax_err_r.spines["top"].set_visible(False)
    ax_err_r.spines["right"].set_visible(True)
    ax_err_r.spines["right"].set_color(c_ori)
    ax_err_r.plot(t, ori_err, color=c_ori, lw=1.15, ls="--", label="姿态误差 (°)", zorder=3.0)
    ax_err_r.set_ylabel("姿态误差 (°)", color=c_ori)
    ax_err_r.tick_params(axis="y", colors=c_ori)
    ax_err_r.set_ylim(0.0, float(ori_err.max()) * 1.42)
    ax_err_r.grid(False)

    rmse_pos = float(np.sqrt(np.mean(pos_err**2)))
    rmse_ori = float(np.sqrt(np.mean(ori_err**2)))
    ax_err.set_title("位置与姿态跟踪误差", fontsize=8.8, pad=5)
    ax_err.text(
        0.025,
        0.94,
        f"ATE RMSE = {rmse_pos:.2f} cm | 姿态 RMSE = {rmse_ori:.2f}°",
        transform=ax_err.transAxes,
        ha="left",
        va="top",
        fontsize=6.2,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
        zorder=7,
    )

    handles = [
        Line2D([0], [0], color=c_truth, lw=1.4, label="真实 SE(3) 轨迹"),
        Line2D([0], [0], color=c_est, lw=1.3, ls="--", label="VIO 估计轨迹"),
        Line2D([0], [0], color="#B84F0B", lw=1.6, label="机体 X 轴"),
        Line2D([0], [0], color="#1B8A6B", lw=1.6, label="机体 Y 轴"),
        Line2D([0], [0], color="#09699E", lw=1.6, label="机体 Z 轴"),
        Line2D([0], [0], color=c_shadow, lw=0.9, ls="--", label="地面投影"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=6,
        fontsize=6.3,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        columnspacing=0.8,
        handlelength=1.5,
    )

    ax3d.text2D(0.01, 0.96, "a", transform=ax3d.transAxes, fontsize=9.5, fontweight="bold", ha="left", va="bottom")
    add_panel_labels([ax_top, ax_err], style="lowercase_bold", x=[-0.14, -0.14], y=[1.04, 1.04], fontsize=9.5, labels=["b", "c"])

    extra = {
        "template_id": "46_se3_pose_trajectory",
        "synthetic_data": True,
        "data_note": "Synthetic 3D SE(3) quadrotor trajectory with VIO drift for template demonstration only.",
        "n_pose_frames": int(kf_idx.size),
        "ate_rmse_cm": round(rmse_pos, 3),
        "ori_rmse_deg": round(rmse_ori, 3),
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
    print(f"[46_se3_pose_trajectory] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
