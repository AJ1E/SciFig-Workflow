#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 47 — 3D 点云障碍物与路径规划对比 (Point-Cloud Obstacle Map & Path Planning).

Lightweight native Matplotlib 3D robotics motion-planning figure (zero external
Open3D/PyVista/VTK dependencies):
- Panel a (left, 3D): Synthetic 2.5D/3D LiDAR point cloud of a pillar obstacle
  arena (height-colored with perceptually uniform ``viridis`` + translucent
  ``Poly3DCollection`` obstacle prisms) overlaid with RRT* planned path and
  smooth MPC executed trajectory;
- Panel b (top-right, 2D): Equal-aspect top-down occupancy / point-cloud map
  with obstacle footprints, RRT* piecewise-linear path, and executed path;
- Panel c (bottom-right): Minimum obstacle clearance profile ``d_min(s)`` along
  arc length ``s`` with safety threshold ``r_safe = 0.45 m`` callout.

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
from matplotlib.patches import Rectangle  # noqa: E402
from scipy.interpolate import make_interp_spline  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    apply_clean_grid,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.robotics import (  # noqa: E402
    plot_pointcloud_path,
    style_axes_3d,
)

HERE = Path(__file__).resolve().parent

# Deterministic obstacle boxes: (x0, y0, z0, dx, dy, dz)
OBSTACLE_BOXES: list[tuple[float, float, float, float, float, float]] = [
    (2.1, 1.3, 0.0, 1.3, 1.5, 2.2),
    (5.0, 3.3, 0.0, 1.4, 1.6, 2.6),
    (6.2, 0.5, 0.0, 1.5, 1.3, 1.9),
    (3.3, 4.6, 0.0, 1.2, 1.2, 2.0),
]


def _min_clearance_to_boxes(xy: np.ndarray, boxes: list[tuple[float, float, float, float, float, float]]) -> np.ndarray:
    """Compute exact 2D Euclidean distance from each (x, y) point to obstacle footprints."""
    d_min = np.full(len(xy), np.inf, dtype=float)
    for x0, y0, _z0, dx, dy, _dz in boxes:
        cx = np.clip(xy[:, 0], x0, x0 + dx)
        cy = np.clip(xy[:, 1], y0, y0 + dy)
        dist = np.hypot(xy[:, 0] - cx, xy[:, 1] - cy)
        d_min = np.minimum(d_min, dist)
    return d_min


def generate_synthetic_data(out_csv: Path, seed: int = 4707) -> pd.DataFrame:
    """Generate synthetic LiDAR point cloud, RRT* planned path, and MPC executed path."""
    rng = np.random.default_rng(seed)
    rows: list[dict[str, float | str]] = []

    # 1. Ground plane LiDAR returns
    n_ground = 340
    gx = rng.uniform(0.0, 10.0, n_ground)
    gy = rng.uniform(0.0, 6.5, n_ground)
    gz = rng.normal(0.05, 0.03, n_ground).clip(0.0, 0.2)
    for i in range(n_ground):
        rows.append({"kind": "pointcloud", "s_m": np.nan, "x_m": round(float(gx[i]), 4), "y_m": round(float(gy[i]), 4), "z_m": round(float(gz[i]), 4), "clearance_m": np.nan})

    # 2. Pillar surface LiDAR returns
    for x0, y0, z0, dx, dy, dz in OBSTACLE_BOXES:
        n_face = 70
        # Sample on 4 side faces + top face
        for _ in range(n_face):
            face = int(rng.integers(0, 5))
            if face == 0:
                px, py, pz = x0, rng.uniform(y0, y0 + dy), rng.uniform(z0, z0 + dz)
            elif face == 1:
                px, py, pz = x0 + dx, rng.uniform(y0, y0 + dy), rng.uniform(z0, z0 + dz)
            elif face == 2:
                px, py, pz = rng.uniform(x0, x0 + dx), y0, rng.uniform(z0, z0 + dz)
            elif face == 3:
                px, py, pz = rng.uniform(x0, x0 + dx), y0 + dy, rng.uniform(z0, z0 + dz)
            else:
                px, py, pz = rng.uniform(x0, x0 + dx), rng.uniform(y0, y0 + dy), z0 + dz
            rows.append(
                {
                    "kind": "pointcloud",
                    "s_m": np.nan,
                    "x_m": round(float(px + rng.normal(0, 0.03)), 4),
                    "y_m": round(float(py + rng.normal(0, 0.03)), 4),
                    "z_m": round(float(max(0.0, pz + rng.normal(0, 0.03))), 4),
                    "clearance_m": np.nan,
                }
            )

    # 3. Piecewise-linear RRT* planned waypoints around pillars
    wp = np.array(
        [
            [0.6, 0.8, 0.55],
            [1.4, 2.4, 0.85],
            [2.0, 3.8, 1.05],
            [4.1, 3.4, 1.25],
            [4.6, 2.1, 1.15],
            [6.8, 2.5, 1.35],
            [8.2, 4.4, 1.25],
            [9.3, 5.6, 0.95],
        ],
        dtype=float,
    )
    # Dense linear interpolation along RRT* segments
    seg_lens = np.linalg.norm(np.diff(wp, axis=0), axis=1)
    s_wp = np.concatenate([[0.0], np.cumsum(seg_lens)])
    s_dense = np.linspace(0.0, float(s_wp[-1]), 110)
    plan_xyz = np.column_stack([np.interp(s_dense, s_wp, wp[:, i]) for i in range(3)])
    plan_clr = _min_clearance_to_boxes(plan_xyz[:, :2], OBSTACLE_BOXES)
    for i in range(len(s_dense)):
        rows.append(
            {
                "kind": "planned",
                "s_m": round(float(s_dense[i]), 4),
                "x_m": round(float(plan_xyz[i, 0]), 4),
                "y_m": round(float(plan_xyz[i, 1]), 4),
                "z_m": round(float(plan_xyz[i, 2]), 4),
                "clearance_m": round(float(plan_clr[i]), 4),
            }
        )

    # 4. Smooth cubic B-spline executed MPC trajectory (wider safety buffer + slight tracking noise)
    exec_ctrl = wp.copy()
    exec_ctrl[1, :2] += [-0.25, 0.15]
    exec_ctrl[2, :2] += [0.15, 0.08]
    exec_ctrl[3, :2] += [0.05, -0.20]
    exec_ctrl[4, :2] += [0.12, -0.15]
    exec_ctrl[5, :2] += [0.22, 0.18]
    spl = make_interp_spline(s_wp, exec_ctrl, k=3)
    exec_xyz = spl(s_dense)
    exec_xyz[:, :2] += rng.normal(0.0, 0.015, size=(len(s_dense), 2))
    exec_clr = _min_clearance_to_boxes(exec_xyz[:, :2], OBSTACLE_BOXES)
    for i in range(len(s_dense)):
        rows.append(
            {
                "kind": "executed",
                "s_m": round(float(s_dense[i]), 4),
                "x_m": round(float(exec_xyz[i, 0]), 4),
                "y_m": round(float(exec_xyz[i, 1]), 4),
                "z_m": round(float(exec_xyz[i, 2]), 4),
                "clearance_m": round(float(exec_clr[i]), 4),
            }
        )

    df = pd.DataFrame(rows)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="3D 点云障碍物地图与路径规划对比")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--view-elev", type=float, default=28.0, help="3D 俯仰角 (deg)")
    parser.add_argument("--view-azim", type=float, default=-58.0, help="3D 方位角 (deg)")
    return parser.parse_args(argv)


def build_figure(
    df: pd.DataFrame,
    style: str = "chinese_academic",
    view_elev: float = 28.0,
    view_azim: float = -58.0,
):
    pts = df[df["kind"] == "pointcloud"][["x_m", "y_m", "z_m"]].to_numpy(float)
    plan_df = df[df["kind"] == "planned"].sort_values("s_m")
    exec_df = df[df["kind"] == "executed"].sort_values("s_m")

    plan_xyz = plan_df[["x_m", "y_m", "z_m"]].to_numpy(float)
    exec_xyz = exec_df[["x_m", "y_m", "z_m"]].to_numpy(float)
    s_plan = plan_df["s_m"].to_numpy(float)
    s_exec = exec_df["s_m"].to_numpy(float)
    clr_plan = plan_df["clearance_m"].to_numpy(float)
    clr_exec = exec_df["clearance_m"].to_numpy(float)

    palette = get_palette("scifig_v1", kind="categorical")
    c_plan = palette[0]
    c_exec = palette[1]
    r_safe = 0.45

    fig = setup_figure(1, 1, width_mm=176, height_mm=104, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(2, 2, width_ratios=[1.25, 1.0], height_ratios=[1.08, 0.92])
    ax3d = fig.add_subplot(gs[:, 0], projection="3d")
    ax_map = fig.add_subplot(gs[0, 1])
    ax_clr = fig.add_subplot(gs[1, 1])

    # ---------------- Panel a: 3D LiDAR point cloud + obstacle boxes + paths --
    sc = plot_pointcloud_path(
        ax3d,
        points_xyz=pts,
        planned_xyz=plan_xyz,
        executed_xyz=exec_xyz,
        obstacle_boxes=OBSTACLE_BOXES,
        cmap="viridis",
        point_size=5.5,
        point_alpha=0.68,
        use_chinese=True,
    )
    style_axes_3d(ax3d, elev=view_elev, azim=view_azim, box_aspect=(1.32, 0.88, 0.58))
    ax3d.set_xlim(0.0, 10.0)
    ax3d.set_ylim(0.0, 6.5)
    ax3d.set_zlim(0.0, 3.0)
    ax3d.set_xticks([0, 2, 4, 6, 8, 10])
    ax3d.set_yticks([0, 2, 4, 6])
    ax3d.set_zticks([0, 1, 2, 3])
    ax3d.set_xlabel("x (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_ylabel("y (m)", labelpad=-4, fontsize=7.6)
    ax3d.set_zlabel("z (m)", labelpad=-5, fontsize=7.6)
    ax3d.set_title("3D 点云障碍场与 RRT* / MPC 路径", fontsize=8.8, pad=0)
    cbar = fig.colorbar(sc, ax=ax3d, shrink=0.52, aspect=18, pad=0.03, location="bottom")
    cbar.set_label("点云高程 z (m)", fontsize=6.8)
    cbar.ax.tick_params(labelsize=6.0)

    # ---------------- Panel b: 2D Top-Down Obstacle & Path Map ----------------
    ax_map.scatter(pts[:, 0], pts[:, 1], c=pts[:, 2], cmap="viridis", s=3.0, alpha=0.35, edgecolors="none", zorder=1.0)
    for x0, y0, _z0, dx, dy, _dz in OBSTACLE_BOXES:
        ax_map.add_patch(
            Rectangle((x0, y0), dx, dy, facecolor="#CBD5E1", edgecolor="#475569", lw=0.85, alpha=0.65, zorder=2.0)
        )
    ax_map.plot(plan_xyz[:, 0], plan_xyz[:, 1], color=c_plan, lw=1.35, ls="--", zorder=3.2)
    ax_map.plot(exec_xyz[:, 0], exec_xyz[:, 1], color=c_exec, lw=1.55, ls="-", zorder=3.8)
    ax_map.scatter([exec_xyz[0, 0]], [exec_xyz[0, 1]], s=28, color="#1B8A6B", edgecolors="white", lw=0.6, zorder=4.5)
    ax_map.scatter([exec_xyz[-1, 0]], [exec_xyz[-1, 1]], s=36, marker="*", color="#B91C1C", edgecolors="white", lw=0.4, zorder=4.5)
    ax_map.set_xlim(0.0, 10.0)
    ax_map.set_ylim(0.0, 6.5)
    ax_map.set_aspect("equal", adjustable="box")
    ax_map.set_xlabel("x (m)")
    ax_map.set_ylabel("y (m)")
    ax_map.set_title("俯视障碍物投影与路径对比", fontsize=8.8, pad=5)
    apply_clean_grid(ax_map, axis="both", color="#E2E8F0", lw=0.45)

    # ---------------- Panel c: Obstacle Clearance Profile ---------------------
    ax_clr.axhspan(0.0, r_safe, color="#B91C1C", alpha=0.09, lw=0, zorder=0.8)
    ax_clr.axhline(r_safe, color="#B91C1C", lw=0.95, ls=":", zorder=1.6, label=f"安全半径 r_safe = {r_safe:.2f} m")
    ax_clr.plot(s_plan, clr_plan, color=c_plan, lw=1.25, ls="--", zorder=3.0, label="RRT* 规划间隙")
    ax_clr.plot(s_exec, clr_exec, color=c_exec, lw=1.4, ls="-", zorder=3.4, label="MPC 执行间隙")
    ax_clr.set_xlim(0.0, float(max(s_plan.max(), s_exec.max())))
    ax_clr.set_ylim(0.0, float(max(clr_plan.max(), clr_exec.max())) * 1.42)
    ax_clr.set_xlabel("路径弧长 s (m)")
    ax_clr.set_ylabel("最小障碍物间隙 d_min (m)")
    ax_clr.set_title("沿程障碍物安全间隙剖面", fontsize=8.8, pad=5)
    apply_clean_grid(ax_clr, axis="y", color="#E2E8F0", lw=0.45)
    ax_clr.grid(False, axis="x")
    ax_clr.legend(loc="upper left", fontsize=6.0, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92)

    handles = [
        Line2D([0], [0], color=c_plan, lw=1.4, ls="--", label="RRT* 规划路径"),
        Line2D([0], [0], color=c_exec, lw=1.55, ls="-", label="MPC 实际执行轨迹"),
        Line2D([0], [0], color="#1B8A6B", lw=0, marker="o", markersize=5.0, label="起点 (Start)"),
        Line2D([0], [0], color="#B91C1C", lw=0, marker="*", markersize=7.0, label="目标点 (Goal)"),
        Rectangle((0, 0), 1, 1, facecolor="#CBD5E1", edgecolor="#475569", alpha=0.65, label="障碍物边界"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=5,
        fontsize=6.5,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        columnspacing=0.9,
        handlelength=1.6,
    )

    ax3d.text2D(0.01, 0.96, "a", transform=ax3d.transAxes, fontsize=9.5, fontweight="bold", ha="left", va="bottom")
    add_panel_labels([ax_map, ax_clr], style="lowercase_bold", x=[-0.14, -0.14], y=[1.04, 1.04], fontsize=9.5, labels=["b", "c"])

    extra = {
        "template_id": "47_pointcloud_path_planning",
        "synthetic_data": True,
        "data_note": "Synthetic 3D LiDAR point cloud, 4 obstacle prisms, RRT* path, and smooth executed path for template demonstration only.",
        "n_points": int(len(pts)),
        "min_clearance_planned_m": round(float(clr_plan.min()), 4),
        "min_clearance_executed_m": round(float(clr_exec.min()), 4),
        "safety_radius_m": r_safe,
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
    print(f"[47_pointcloud_path_planning] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
