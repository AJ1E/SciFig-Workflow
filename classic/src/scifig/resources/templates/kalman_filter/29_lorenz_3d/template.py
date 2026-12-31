#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 29 — Lorenz 三维相图与平面投影 (3D Lorenz Attractor + Projection + Time Slice).

A composite figure that avoids the depth ambiguity of a bare 3D plot:
(a) a fixed-view 3D phase portrait of the Lorenz attractor (truth vs EKF /
AKF estimates); (b) its (x, z) planar projection; and (c) a z(t) time slice
through the measurement-noise burst (12-16 s) including the noisy observations.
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
    apply_clean_grid,
    export_figure,
    get_semantic_style,
    setup_figure,
)

HERE = Path(__file__).resolve().parent


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lorenz 三维相图 + (x,z) 投影 + z(t) 时间切片")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    parser.add_argument("--view-elev", type=float, default=22.0, help="3D 相机仰角 (deg)")
    parser.add_argument("--view-azim", type=float, default=-58.0, help="3D 相机方位角 (deg)")
    return parser.parse_args(argv)


def build_figure(
    df: pd.DataFrame,
    style: str = "chinese_academic",
    view_elev: float = 22.0,
    view_azim: float = -58.0,
):
    data = df.copy()
    data["time_s"] = pd.to_numeric(data["time_s"], errors="raise")
    data = data.sort_values("time_s").reset_index(drop=True)
    for col in data.columns:
        if col != "time_s":
            data[col] = pd.to_numeric(data[col], errors="raise")

    t = data["time_s"].to_numpy(float)
    n = t.size
    truth = data[["x_true", "y_true", "z_true"]].to_numpy(float)
    obs = data[["x_obs", "y_obs", "z_obs"]].to_numpy(float)
    ekf = data[["x_ekf", "y_ekf", "z_ekf"]].to_numpy(float)
    AKF = data[["x_akf", "y_akf", "z_akf"]].to_numpy(float)

    truth_st = get_semantic_style("truth")
    obs_st = get_semantic_style("observation")
    ekf_st = get_semantic_style("EKF")
    akf_st = get_semantic_style("AKF")
    c_ink = truth_st["color"]
    c_mute = "#576373"
    c_spike = "#B84F0B"

    rmse_ekf = float(np.sqrt(np.mean((ekf - truth) ** 2)))
    rmse_akf = float(np.sqrt(np.mean((AKF - truth) ** 2)))

    fig = setup_figure(1, 1, width_mm=148, height_mm=106, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(2, 2, width_ratios=[1.16, 1.0], height_ratios=[1.0, 0.92])
    ax3d = fig.add_subplot(gs[:, 0], projection="3d")
    ax_xz = fig.add_subplot(gs[0, 1])
    ax_z = fig.add_subplot(gs[1, 1])

    # ---------------- Panel a: fixed-view 3D phase portrait --------------------
    idx = np.arange(0, n, 2)
    if idx[-1] != n - 1:
        idx = np.append(idx, n - 1)
    ax3d.plot(ekf[idx, 0], ekf[idx, 1], ekf[idx, 2], color=ekf_st["color"], linestyle="--", linewidth=0.8, alpha=0.82, zorder=2.0)
    ax3d.plot(AKF[idx, 0], AKF[idx, 1], AKF[idx, 2], color=akf_st["color"], linestyle="-", linewidth=0.95, alpha=0.95, zorder=3.0)
    ax3d.plot(truth[idx, 0], truth[idx, 1], truth[idx, 2], color=c_ink, linestyle="-", linewidth=1.15, alpha=0.92, zorder=4.0)
    ax3d.scatter([truth[0, 0]], [truth[0, 1]], [truth[0, 2]], s=14, color="white", edgecolors=c_ink, linewidths=0.9, depthshade=False, zorder=6.0)

    ax3d.view_init(elev=float(view_elev), azim=float(view_azim))
    ax3d.set_box_aspect((1.0, 1.0, 0.82))
    ax3d.set_xlabel("x", labelpad=-6, fontsize=8.0)
    ax3d.set_ylabel("y", labelpad=-6, fontsize=8.0)
    ax3d.set_zlabel("z", labelpad=-7, fontsize=8.0)
    ax3d.tick_params(axis="both", which="major", labelsize=5.7, pad=-2.5, length=2.0, width=0.45)
    # Explicit tick locations keep Matplotlib's automatic 3D locator from
    # emitting an out-of-range tick label far outside the figure.
    ax3d.set_xticks([-20, -10, 0, 10])
    ax3d.set_yticks([-20, -10, 0, 10, 20])
    ax3d.set_zticks([10, 20, 30, 40])
    for axis in (ax3d.xaxis, ax3d.yaxis, ax3d.zaxis):
        axis.pane.set_facecolor((0.975, 0.982, 0.990, 0.65))
        axis.pane.set_edgecolor("#D5DCE3")
        axis._axinfo["grid"]["color"] = "#DCE4EB"
        axis._axinfo["grid"]["linewidth"] = 0.45
        axis._axinfo["axisline"]["color"] = "#8A97A6"
        axis._axinfo["tick"]["inward_factor"] = 0.0
        axis._axinfo["tick"]["outward_factor"] = 0.22
    ax3d.set_title("Lorenz 吸引子三维相图（固定视角）", fontsize=8.8, color=c_ink, pad=0)

    # ---------------- Panel b: (x, z) planar projection ------------------------
    ax_xz.plot(ekf[:, 0], ekf[:, 2], color=ekf_st["color"], linestyle="--", linewidth=0.9, alpha=0.85, zorder=2.5)
    ax_xz.plot(AKF[:, 0], AKF[:, 2], color=akf_st["color"], linestyle="-", linewidth=1.0, alpha=0.95, zorder=3.0)
    ax_xz.plot(truth[:, 0], truth[:, 2], color=c_ink, linestyle="-", linewidth=1.15, alpha=0.92, zorder=4.0)
    ax_xz.set_xlabel("x", labelpad=2)
    ax_xz.set_ylabel("z", labelpad=3)
    ax_xz.set_title("(x, z) 平面投影", fontsize=8.8, color=c_ink, pad=5)
    ax_xz.grid(False, axis="x")
    apply_clean_grid(ax_xz, axis="y", color="#DCE4EB", lw=0.5)
    ax_xz.set_xlim(float(truth[:, 0].min()) - 2.5, float(truth[:, 0].max()) + 2.5)
    # Extra top head-room so the RMSE summary sits above the attractor loops.
    ax_xz.set_ylim(float(truth[:, 2].min()) - 2.0, float(truth[:, 2].max()) + 9.5)
    ax_xz.text(
        0.018,
        0.965,
        "全段 RMSE：EKF %.2f m，AKF %.2f m" % (rmse_ekf, rmse_akf),
        transform=ax_xz.transAxes,
        ha="left",
        va="top",
        fontsize=6.7,
        color=c_ink,
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
        zorder=7,
    )

    # ---------------- Panel c: z(t) time slice around the burst --------------
    t0, t1 = 8.5, 19.5
    m = (t >= t0) & (t <= t1)
    tm = t[m]
    zt, zo = truth[m, 2], obs[m, 2]
    ze, za = ekf[m, 2], AKF[m, 2]

    burst = (tm >= 12.0) & (tm <= 16.0)
    if np.any(burst):
        ax_z.axvspan(12.0, 16.0, color=c_spike, alpha=0.085, linewidth=0, zorder=0.4)
    ax_z.scatter(tm, zo, s=8, color=obs_st["color"], alpha=obs_st.get("alpha", 0.55) + 0.15, linewidths=0, zorder=1.4)
    ax_z.plot(tm, ze, color=ekf_st["color"], linestyle="--", linewidth=1.1, zorder=2.8)
    ax_z.plot(tm, za, color=akf_st["color"], linestyle="-", linewidth=1.25, zorder=3.4)
    ax_z.plot(tm, zt, color=c_ink, linestyle="-", linewidth=1.35, zorder=4.2)

    zlo = float(min(np.nanmin(zt), np.nanmin(ze), np.nanmin(za)))
    zhi = float(max(np.nanmax(zt), np.nanmax(ze), np.nanmax(za)))
    zpad = 0.24 * (zhi - zlo)
    ax_z.set_xlim(t0, t1)
    ax_z.set_ylim(zlo - 0.10 * (zhi - zlo), zhi + 0.30 * (zhi - zlo))
    ax_z.set_xticks(np.arange(9.0, 19.6, 1.0))
    ax_z.set_xlabel("时间 t (s)", labelpad=4)
    ax_z.set_ylabel("z", labelpad=3)
    ax_z.set_title("z(t) 时间切片", fontsize=8.8, color=c_ink, pad=5)
    ax_z.grid(False, axis="x")
    apply_clean_grid(ax_z, axis="y", color="#DCE4EB", lw=0.5)
    if np.any(burst):
        ax_z.text(
            14.0,
            zhi + 0.235 * (zhi - zlo),
            "噪声突增期 12–16 s",
            ha="center",
            va="center",
            fontsize=6.6,
            color="#9C4310",
            zorder=7,
        )
    # ---------------- Shared legend -------------------------------------------
    handles = [
        Line2D([0], [0], color=c_ink, lw=1.5, label="真实状态"),
        Line2D([0], [0], color=ekf_st["color"], lw=1.3, ls="--", label="EKF 估计"),
        Line2D([0], [0], color=akf_st["color"], lw=1.5, ls="-", label="AKF 估计"),
        Line2D([0], [0], linestyle="none", marker="o", markersize=4.2, markerfacecolor=obs_st["color"], markeredgecolor="none", alpha=0.8, label="含噪观测"),
        Patch(facecolor=c_spike, alpha=0.25, edgecolor="none", label="噪声突增期"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=5,
        fontsize=7.0,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        borderpad=0.4,
        columnspacing=1.2,
        handlelength=2.0,
        handletextpad=0.45,
    )

    # Axes3D.text is a 3D annotation API, so the panel label on the 3D axes is
    # placed with the 2D overlay helper text2D; the two 2D panels use scifig.
    ax3d.text2D(0.005, 0.985, "a", transform=ax3d.transAxes, fontsize=9.5, fontweight="bold", ha="left", va="bottom", clip_on=False)
    add_panel_labels([ax_xz, ax_z], style="lowercase_bold", x=[-0.155, -0.155], y=[1.035, 1.035], labels=["b", "c"], fontsize=9.5)

    extra = {
        "template_id": "29_lorenz_3d",
        "synthetic_data": True,
        "data_note": "Synthetic simulated Lorenz-63 trajectory with EKF/AKF estimates for template demonstration only.",
        "n_samples": int(n),
        "view": {"elev": float(view_elev), "azim": float(view_azim)},
        "rmse_all": {"EKF": round(rmse_ekf, 4), "AKF": round(rmse_akf, 4)},
        "time_slice_s": [t0, t1],
        "burst_window_s": [12.0, 16.0],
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
    fig, extra = build_figure(df, style=args.style, view_elev=args.view_elev, view_azim=args.view_azim)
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
    print(f"[29_lorenz_3d] rows={len(df)} -> {out_stem}")
    print(f"  RMSE all: EKF={extra['rmse_all']['EKF']:.3f}, AKF={extra['rmse_all']['AKF']:.3f}")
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
