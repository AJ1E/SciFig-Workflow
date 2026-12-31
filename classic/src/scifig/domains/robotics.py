"""Robotics, SE(3) pose, point-cloud path planning, and embodied-AI filmstrip helpers.

Lightweight-core philosophy (SciFig Classic):
- All publication-grade 3D visualizations (SE(3) pose triads, trajectories with
  2D shadows, depth-colored point clouds + Poly3DCollection obstacles, and
  synchronized manipulation filmstrips) render natively via Matplotlib with
  **zero heavy external 3D dependencies** (no Open3D/PyVista/VTK/Blender
  installed into the base environment).
- Optional external backend adapters (PyVista, Open3D, Rerun, Blender) are
  probed cleanly on demand via :func:`list_optional_3d_backends` and documented
  below for users needing photorealistic ray-traced scenes or million-point
  interactive meshes:

  Optional External 3D Adapter Recipes (not required by core SciFig):
  - **PyVista** (``pyvista``): ``plotter = pv.Plotter(off_screen=True);
    plotter.add_points(xyz, scalars=xyz[:, 2], cmap="viridis");
    plotter.screenshot("scene.png", window_size=(2400, 1800))``
  - **Open3D** (``open3d``): ``pcd = o3d.geometry.PointCloud();
    pcd.points = o3d.utility.Vector3dVector(xyz); ...``
  - **Rerun** (``rerun-sdk``): ``rr.init("scifig_robotics");
    rr.log("world/robot", rr.Transform3D(translation=t, mat3x3=R))``
  - **Blender** (``bpy`` / CLI ``blender --background --python render.py``):
    export SE(3) trajectory CSV & meshes from SciFig, render headless PNG,
    then composite panel labels and telemetry curves in Matplotlib via SciFig.
"""

from __future__ import annotations

import importlib.util
import shutil
from typing import Any, Optional, Sequence

import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from ..colors import get_palette
from ..layout import apply_clean_grid

__all__ = [
    "rodrigues_to_rotmat",
    "euler_zyx_to_rotmat",
    "se3_matrix",
    "style_axes_3d",
    "plot_se3_frame",
    "plot_3d_trajectory_with_shadow",
    "plot_pointcloud_path",
    "plot_action_filmstrip_with_telemetry",
    "list_optional_3d_backends",
]


def rodrigues_to_rotmat(axis: Sequence[float], angle_rad: float) -> np.ndarray:
    """Convert an axis-angle rotation to a 3x3 SO(3) rotation matrix."""
    k = np.asarray(axis, dtype=float).ravel()
    norm = float(np.linalg.norm(k))
    if norm <= 1e-12:
        return np.eye(3, dtype=float)
    k = k / norm
    K = np.array(
        [[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]],
        dtype=float,
    )
    a = float(angle_rad)
    return np.eye(3, dtype=float) + np.sin(a) * K + (1.0 - np.cos(a)) * (K @ K)


def euler_zyx_to_rotmat(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """Convert intrinsic Z-Y-X (yaw, pitch, roll in radians) to 3x3 SO(3)."""
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    Rz = np.array([[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]])
    Ry = np.array([[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]])
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]])
    return Rz @ Ry @ Rx


def se3_matrix(rotmat: np.ndarray, translation: Sequence[float]) -> np.ndarray:
    """Assemble a 4x4 homogeneous SE(3) transformation matrix."""
    T = np.eye(4, dtype=float)
    T[:3, :3] = np.asarray(rotmat, dtype=float)
    T[:3, 3] = np.asarray(translation, dtype=float).ravel()
    return T


def style_axes_3d(
    ax3d: Any,
    elev: float = 24.0,
    azim: float = -56.0,
    box_aspect: tuple[float, float, float] = (1.1, 1.0, 0.78),
    pane_facecolor: tuple[float, float, float, float] = (0.976, 0.983, 0.991, 0.72),
    grid_color: str = "#DCE4EB",
) -> None:
    """Apply clean publication-grade Matplotlib 3D pane, grid, and tick styling."""
    ax3d.view_init(elev=float(elev), azim=float(azim))
    ax3d.set_box_aspect(box_aspect)
    ax3d.tick_params(axis="both", which="major", labelsize=6.0, pad=-2.0, length=2.0, width=0.45)
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        axis.pane.set_facecolor(pane_facecolor)
        axis.pane.set_edgecolor("#D5DCE3")
        axis._axinfo["grid"]["color"] = grid_color
        axis._axinfo["grid"]["linewidth"] = 0.45
        axis._axinfo["axisline"]["color"] = "#8A97A6"
        axis._axinfo["tick"]["inward_factor"] = 0.0
        axis._axinfo["tick"]["outward_factor"] = 0.20


def plot_se3_frame(
    ax3d: Any,
    position: Sequence[float],
    rotmat: np.ndarray,
    scale: float = 0.35,
    lw: float = 1.45,
    alpha: float = 0.95,
    axis_colors: tuple[str, str, str] = ("#B84F0B", "#1B8A6B", "#09699E"),
    origin_marker: bool = True,
    zorder: float = 4.0,
) -> None:
    """Plot an RGB (orange/teal/blue) SE(3) coordinate triad.

    The columns of ``rotmat`` correspond to local X, Y, Z unit vectors in world
    coordinates.
    """
    p = np.asarray(position, dtype=float).ravel()
    R = np.asarray(rotmat, dtype=float)
    if p.size != 3 or R.shape != (3, 3):
        raise ValueError(f"Expected position len=3 and rotmat (3,3), got {p.shape}, {R.shape}.")

    s = float(scale)
    for i, col in enumerate(axis_colors):
        end = p + s * R[:, i]
        ax3d.plot(
            [p[0], end[0]],
            [p[1], end[1]],
            [p[2], end[2]],
            color=col,
            linewidth=lw,
            alpha=alpha,
            solid_capstyle="round",
            zorder=zorder,
        )
    if origin_marker:
        ax3d.scatter(
            [p[0]], [p[1]], [p[2]],
            s=10, color="#1F2937", edgecolors="white", linewidths=0.4,
            depthshade=False, zorder=zorder + 0.2,
        )


def plot_3d_trajectory_with_shadow(
    ax3d: Any,
    xyz: np.ndarray,
    color: str = "#09699E",
    lw: float = 1.45,
    linestyle: str = "-",
    shadow_z: Optional[float] = None,
    shadow_color: str = "#94A3B8",
    label: Optional[str] = None,
    shadow_label: Optional[str] = None,
) -> None:
    """Plot a 3D robot trajectory together with its ground-plane 2D shadow."""
    pts = np.asarray(xyz, dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 3:
        raise ValueError(f"Expected xyz shape (N, 3), got {pts.shape}.")
    ax3d.plot(
        pts[:, 0], pts[:, 1], pts[:, 2],
        color=color, lw=lw, ls=linestyle, label=label, zorder=3.2,
    )
    z0 = float(shadow_z) if shadow_z is not None else float(np.min(pts[:, 2]))
    ax3d.plot(
        pts[:, 0], pts[:, 1], np.full(len(pts), z0),
        color=shadow_color, lw=0.85, ls="--", alpha=0.65, label=shadow_label, zorder=1.2,
    )


def _box_faces(x0: float, y0: float, z0: float, dx: float, dy: float, dz: float) -> list[list[tuple[float, float, float]]]:
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    return [
        [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
        [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
        [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
        [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
        [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
        [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
    ]


def plot_pointcloud_path(
    ax3d: Any,
    points_xyz: np.ndarray,
    planned_xyz: Optional[np.ndarray] = None,
    executed_xyz: Optional[np.ndarray] = None,
    obstacle_boxes: Optional[list[tuple[float, float, float, float, float, float]]] = None,
    cmap: str = "viridis",
    point_size: float = 5.0,
    point_alpha: float = 0.65,
    use_chinese: bool = False,
) -> Any:
    """Plot a height-colored 3D point cloud with optional obstacle boxes & paths."""
    pts = np.asarray(points_xyz, dtype=float)
    # Sort back-to-front by z so higher structures sit crisply on top
    order = np.argsort(pts[:, 2])
    pts_s = pts[order]

    sc = ax3d.scatter(
        pts_s[:, 0], pts_s[:, 1], pts_s[:, 2],
        c=pts_s[:, 2],
        cmap=cmap,
        s=point_size,
        alpha=point_alpha,
        edgecolors="none",
        depthshade=False,
        zorder=1.5,
    )

    for box in obstacle_boxes or []:
        faces = _box_faces(*box)
        poly = Poly3DCollection(
            faces,
            facecolors=(0.75, 0.80, 0.86, 0.28),
            edgecolors="#64748B",
            linewidths=0.45,
            zorder=2.0,
        )
        ax3d.add_collection3d(poly)

    if planned_xyz is not None:
        p = np.asarray(planned_xyz, dtype=float)
        lbl = "规划路径 (RRT*)" if use_chinese else "Planned path (RRT*)"
        ax3d.plot(p[:, 0], p[:, 1], p[:, 2], color="#09699E", lw=1.4, ls="--", zorder=3.5, label=lbl)

    if executed_xyz is not None:
        e = np.asarray(executed_xyz, dtype=float)
        lbl = "实际执行轨迹" if use_chinese else "Executed trajectory"
        ax3d.plot(e[:, 0], e[:, 1], e[:, 2], color="#C85A17", lw=1.6, ls="-", zorder=4.0, label=lbl)
        ax3d.scatter([e[0, 0]], [e[0, 1]], [e[0, 2]], s=28, color="#1B8A6B", edgecolors="white", lw=0.6, depthshade=False, zorder=5.0)
        ax3d.scatter([e[-1, 0]], [e[-1, 1]], [e[-1, 2]], s=34, marker="*", color="#B91C1C", edgecolors="white", lw=0.4, depthshade=False, zorder=5.0)

    return sc


def plot_action_filmstrip_with_telemetry(
    film_axes: Sequence[Any],
    telemetry_axes: Sequence[Any],
    keyframes: list[dict[str, Any]],
    time: Sequence[float],
    telemetry_series: list[dict[str, Any]],
    draw_frame_fn: Any,
) -> None:
    """Render a multi-timestep manipulation filmstrip synced to telemetry curves.

    Parameters
    ----------
    film_axes:
        Row of axes for keyframes (one axis per keyframe).
    telemetry_axes:
        Stacked axes below the filmstrip for joint torque / gripper / EE state.
    keyframes:
        List of keyframe dicts containing at least ``"time_s"`` and ``"title"``.
    time:
        1D time vector for telemetry curves.
    telemetry_series:
        List (same length as ``telemetry_axes``) of dicts:
        ``{"ylabel": str, "curves": [{"label": str, "values": array, "color": str, "ls": str}]}``.
    draw_frame_fn:
        Callable ``draw_frame_fn(ax, kf_dict, idx)`` that renders the vector
        robot/scene snapshot for keyframe ``idx``.
    """
    if len(film_axes) != len(keyframes):
        raise ValueError("film_axes and keyframes must have the same length.")
    if len(telemetry_axes) != len(telemetry_series):
        raise ValueError("telemetry_axes and telemetry_series must have the same length.")

    palette = get_palette("scifig_v1", kind="categorical")
    t = np.asarray(time, dtype=float)
    kf_times = [float(kf["time_s"]) for kf in keyframes]

    for idx, (ax_f, kf) in enumerate(zip(film_axes, keyframes)):
        draw_frame_fn(ax_f, kf, idx)
        ax_f.set_xticks([])
        ax_f.set_yticks([])
        for sp in ax_f.spines.values():
            sp.set_edgecolor("#CBD5E1")
            sp.set_linewidth(0.75)

    for ax_idx, (ax_t, spec) in enumerate(zip(telemetry_axes, telemetry_series)):
        for c_idx, curve in enumerate(spec["curves"]):
            vals = np.asarray(curve["values"], dtype=float)
            c = curve.get("color", palette[c_idx % len(palette)])
            ls = curve.get("ls", "-")
            ax_t.plot(t, vals, color=c, ls=ls, lw=1.25, label=curve.get("label"), zorder=3.0)

        for kf_idx, kt in enumerate(kf_times):
            ax_t.axvline(kt, color="#64748B", lw=0.75, ls=":", alpha=0.8, zorder=1.5)
            if ax_idx == 0:
                ax_t.text(
                    kt,
                    1.03,
                    f"t{kf_idx + 1}",
                    transform=ax_t.get_xaxis_transform(),
                    ha="center",
                    va="bottom",
                    fontsize=6.5,
                    color="#475569",
                    fontweight="bold",
                )

        ax_t.set_ylabel(spec["ylabel"], labelpad=4)
        ax_t.set_xlim(float(t.min()), float(t.max()))
        apply_clean_grid(ax_t, axis="y", color="#E2E8F0", lw=0.45)
        ax_t.grid(False, axis="x")
        if ax_idx < len(telemetry_axes) - 1:
            ax_t.tick_params(axis="x", labelbottom=False)


def list_optional_3d_backends() -> dict[str, dict[str, Any]]:
    """Inspect whether optional external 3D rendering backends are available."""
    py_pkgs = {
        "pyvista": "Off-screen VTK mesh/point-cloud rendering",
        "open3d": "Dense point-cloud / RGB-D geometry processing",
        "rerun": "Interactive multimodal robotics logging",
        "bpy": "Embedded Blender Python API",
    }
    report: dict[str, dict[str, Any]] = {}
    for pkg, desc in py_pkgs.items():
        found = importlib.util.find_spec(pkg) is not None
        report[pkg] = {"available": found, "role": desc}
    blender_cli = shutil.which("blender")
    report["blender_cli"] = {
        "available": blender_cli is not None,
        "path": blender_cli,
        "role": "Headless photorealistic rendering via `blender --background`",
    }
    return report
