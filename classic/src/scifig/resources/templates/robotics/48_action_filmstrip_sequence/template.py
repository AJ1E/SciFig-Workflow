#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 48 — 具身操作动作帧序列与同步遥测曲线 (Embodied Action Filmstrip & Telemetry).

Publication-grade embodied-AI / robotic manipulation visualization:
- Top row (Panel a, 5 crisp vector keyframes t1..t5): Reach -> Grasp -> Lift ->
  Transport -> Place rendered via exact 2-link planar inverse kinematics,
  parallel-jaw gripper aperture, object pose, target bin, and motion ghost arc;
- Bottom synced telemetry (Panels b & c, shared time axis with vertical dotted
  keyframe guide lines t1..t5):
  (b) Shoulder & Elbow joint torques ``tau_1, tau_2`` (N·m) capturing grasp
      contact impulse and payload lift load;
  (c) End-effector height ``z_ee`` (m) and gripper aperture ``w_g`` (mm).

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
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.robotics import plot_action_filmstrip_with_telemetry  # noqa: E402

HERE = Path(__file__).resolve().parent

L1, L2 = 0.56, 0.48
BASE_XY = (0.05, 0.14)


def _solve_2link_ik(target_x: float, target_z: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Exact elbow-up inverse kinematics for 2-link planar manipulator."""
    dx = target_x - BASE_XY[0]
    dz = target_z - BASE_XY[1]
    r = float(np.clip(np.hypot(dx, dz), 0.12, L1 + L2 - 0.02))
    cos_q2 = float(np.clip((r**2 - L1**2 - L2**2) / (2.0 * L1 * L2), -1.0, 1.0))
    # Elbow-up branch: q2 < 0
    q2 = -float(np.arccos(cos_q2))
    q1 = float(np.arctan2(dz, dx) - np.arctan2(L2 * np.sin(q2), L1 + L2 * np.cos(q2)))
    elbow = (BASE_XY[0] + L1 * np.cos(q1), BASE_XY[1] + L1 * np.sin(q1))
    ee = (elbow[0] + L2 * np.cos(q1 + q2), elbow[1] + L2 * np.sin(q1 + q2))
    return elbow, ee


def generate_synthetic_data(out_csv: Path, n_steps: int = 201, seed: int = 4808) -> pd.DataFrame:
    """Generate smooth synthetic pick-and-place trajectory and joint torque telemetry."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 5.0, n_steps)

    # Smooth piecewise waypoint interpolation for EE (x_ee, z_ee) & gripper aperture (mm)
    wp_t = np.array([0.0, 0.6, 1.4, 2.3, 3.6, 4.4, 5.0])
    wp_x = np.array([0.36, 0.42, 0.42, 0.46, 0.80, 0.82, 0.80])
    wp_z = np.array([0.52, 0.34, 0.17, 0.50, 0.52, 0.22, 0.38])
    wp_g = np.array([62.0, 62.0, 26.0, 26.0, 26.0, 58.0, 60.0])

    x_ee = np.interp(t, wp_t, wp_x)
    z_ee = np.interp(t, wp_t, wp_z)
    grip_mm = np.interp(t, wp_t, wp_g)

    # Object follows EE while grasped (1.35 s <= t <= 4.35 s)
    grasped = (t >= 1.35) & (t <= 4.35)
    obj_x = np.where(t < 1.35, 0.42, np.where(grasped, x_ee, 0.82))
    obj_z = np.where(t < 1.35, 0.13, np.where(grasped, z_ee - 0.04, 0.13))

    # Realistic joint torque curves: gravity load + payload step + grasp/release transients
    payload = grasped.astype(float)
    grasp_pulse = 2.8 * np.exp(-0.5 * ((t - 1.42) / 0.10) ** 2)
    lift_pulse = 3.4 * np.exp(-0.5 * ((t - 2.15) / 0.25) ** 2)
    place_pulse = -1.6 * np.exp(-0.5 * ((t - 4.38) / 0.12) ** 2)

    tau1 = 5.4 + 3.2 * (x_ee - 0.35) + 4.1 * payload + lift_pulse + grasp_pulse + rng.normal(0.0, 0.14, n_steps)
    tau2 = 2.1 + 1.8 * (x_ee - 0.35) + 2.2 * payload + 0.65 * grasp_pulse + place_pulse + rng.normal(0.0, 0.10, n_steps)

    df = pd.DataFrame(
        {
            "time_s": np.round(t, 4),
            "ee_x_m": np.round(x_ee, 4),
            "ee_z_m": np.round(z_ee, 4),
            "obj_x_m": np.round(obj_x, 4),
            "obj_z_m": np.round(obj_z, 4),
            "gripper_mm": np.round(grip_mm, 3),
            "tau1_nm": np.round(tau1, 4),
            "tau2_nm": np.round(tau2, 4),
            "grasped": grasped.astype(int),
        }
    )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="具身操作动作帧序列与同步关节遥测可视化")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.sort_values("time_s").reset_index(drop=True)
    t = data["time_s"].to_numpy(float)
    ee_x = data["ee_x_m"].to_numpy(float)
    ee_z = data["ee_z_m"].to_numpy(float)
    obj_x = data["obj_x_m"].to_numpy(float)
    obj_z = data["obj_z_m"].to_numpy(float)
    grip = data["gripper_mm"].to_numpy(float)
    tau1 = data["tau1_nm"].to_numpy(float)
    tau2 = data["tau2_nm"].to_numpy(float)

    palette = get_palette("scifig_v1", kind="categorical")
    c_arm = "#1F2937"
    c_ee = palette[0]
    c_obj = palette[1]
    c_bin = palette[2]

    kf_specs = [
        (0.55, "t1: 趋近 (Reach)"),
        (1.40, "t2: 抓取 (Grasp)"),
        (2.30, "t3: 抬升 (Lift)"),
        (3.45, "t4: 搬运 (Move)"),
        (4.45, "t5: 放置 (Place)"),
    ]
    keyframes = []
    for kt, title in kf_specs:
        idx = int(np.argmin(np.abs(t - kt)))
        keyframes.append(
            {
                "time_s": float(t[idx]),
                "title": title,
                "idx": idx,
                "ee_x": float(ee_x[idx]),
                "ee_z": float(ee_z[idx]),
                "obj_x": float(obj_x[idx]),
                "obj_z": float(obj_z[idx]),
                "grip_mm": float(grip[idx]),
            }
        )

    def draw_keyframe(ax, kf, _k_idx):
        ax.set_facecolor("#F8FAFC")
        # Tabletop & pickup / goal pads
        ax.add_patch(Rectangle((0.0, 0.0), 1.02, 0.09, facecolor="#E2E8F0", edgecolor="#94A3B8", lw=0.6, zorder=1.0))
        ax.add_patch(Rectangle((0.73, 0.09), 0.18, 0.035, facecolor="#D1FAE5", edgecolor=c_bin, lw=0.8, zorder=1.4))
        # Ghost EE trajectory up to current step
        i_cur = kf["idx"]
        ax.plot(ee_x[: i_cur + 1], ee_z[: i_cur + 1], color=c_ee, lw=0.85, ls="--", alpha=0.55, zorder=1.8)

        # Robot base & 2-link arm via exact IK
        ax.add_patch(FancyBboxPatch((0.01, 0.09), 0.09, 0.07, boxstyle="round,pad=0.01", facecolor="#475569", edgecolor="#1E293B", lw=0.7, zorder=2.5))
        elbow, ee = _solve_2link_ik(kf["ee_x"], kf["ee_z"])
        ax.plot([BASE_XY[0], elbow[0]], [BASE_XY[1], elbow[1]], color=c_arm, lw=2.8, solid_capstyle="round", zorder=3.0)
        ax.plot([elbow[0], ee[0]], [elbow[1], ee[1]], color="#475569", lw=2.2, solid_capstyle="round", zorder=3.2)
        for jx, jy in (BASE_XY, elbow, ee):
            ax.add_patch(Circle((jx, jy), 0.022, facecolor="white", edgecolor=c_arm, lw=0.9, zorder=3.6))

        # Parallel-jaw gripper jaws scaled by aperture
        half_w = 0.018 + 0.00055 * kf["grip_mm"]
        ax.plot([ee[0] - half_w, ee[0] + half_w], [ee[1] - 0.015, ee[1] - 0.015], color=c_ee, lw=1.4, zorder=3.8)
        ax.plot([ee[0] - half_w, ee[0] - half_w], [ee[1] - 0.015, ee[1] - 0.065], color=c_ee, lw=1.4, zorder=3.8)
        ax.plot([ee[0] + half_w, ee[0] + half_w], [ee[1] - 0.015, ee[1] - 0.065], color=c_ee, lw=1.4, zorder=3.8)

        # Target block
        ax.add_patch(
            Rectangle((kf["obj_x"] - 0.036, kf["obj_z"] - 0.036), 0.072, 0.072, facecolor=c_obj, edgecolor="#7C2D12", lw=0.75, zorder=3.4)
        )

        ax.set_xlim(-0.02, 1.00)
        ax.set_ylim(0.0, 0.78)
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(kf["title"], fontsize=7.0, pad=3.5, color="#1F2937")
        ax.text(
            0.96, 0.94, f"{kf['time_s']:.2f} s", transform=ax.transAxes,
            ha="right", va="top", fontsize=6.0, color="#475569",
        )

    fig = setup_figure(1, 1, width_mm=176, height_mm=118, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(3, 5, height_ratios=[1.18, 0.95, 0.95])
    film_axes = [fig.add_subplot(gs[0, j]) for j in range(5)]
    ax_tau = fig.add_subplot(gs[1, :])
    ax_ee = fig.add_subplot(gs[2, :], sharex=ax_tau)

    plot_action_filmstrip_with_telemetry(
        film_axes=film_axes,
        telemetry_axes=[ax_tau, ax_ee],
        keyframes=keyframes,
        time=t,
        telemetry_series=[
            {
                "ylabel": "关节力矩 τ (N·m)",
                "curves": [
                    {"label": "肩关节 τ₁", "values": tau1, "color": palette[0], "ls": "-"},
                    {"label": "肘关节 τ₂", "values": tau2, "color": palette[1], "ls": "--"},
                ],
            },
            {
                "ylabel": "末端高度 z_ee (m)",
                "curves": [
                    {"label": "末端高度 z_ee (m)", "values": ee_z, "color": palette[0], "ls": "-"},
                ],
            },
        ],
        draw_frame_fn=draw_keyframe,
    )

    ax_tau.set_ylim(0.0, float(tau1.max()) * 1.24)
    ax_tau.legend(loc="upper right", fontsize=6.4, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92, ncol=2)

    # Secondary axis on bottom telemetry track for gripper aperture (mm)
    ax_grip = ax_ee.twinx()
    ax_grip.spines["top"].set_visible(False)
    ax_grip.spines["right"].set_visible(True)
    ax_grip.spines["right"].set_color(c_bin)
    ax_grip.plot(t, grip, color=c_bin, lw=1.25, ls="--", label="夹爪开度 w_g (mm)", zorder=3.0)
    ax_grip.set_ylabel("夹爪开度 (mm)", color=c_bin)
    ax_grip.tick_params(axis="y", colors=c_bin)
    ax_grip.set_ylim(10.0, 78.0)
    ax_grip.grid(False)

    ax_ee.set_ylim(0.08, 0.64)
    ax_ee.set_xlabel("操作时间 t (s)")
    h1, l1 = ax_ee.get_legend_handles_labels()
    h2, l2 = ax_grip.get_legend_handles_labels()
    ax_ee.legend(h1 + h2, l1 + l2, loc="upper right", fontsize=6.4, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92, ncol=2)

    add_panel_labels([film_axes[0], ax_tau, ax_ee], style="lowercase_bold", x=[-0.28, -0.06, -0.06], y=[1.06, 1.04, 1.04], fontsize=9.5)

    extra = {
        "template_id": "48_action_filmstrip_sequence",
        "synthetic_data": True,
        "data_note": "Synthetic 2-link robotic pick-and-place manipulation filmstrip and joint torque telemetry for template demonstration only.",
        "n_keyframes": len(keyframes),
        "keyframe_times_s": [kf["time_s"] for kf in keyframes],
        "peak_tau1_nm": round(float(tau1.max()), 3),
        "min_gripper_mm": round(float(grip.min()), 2),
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
    print(f"[48_action_filmstrip_sequence] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
