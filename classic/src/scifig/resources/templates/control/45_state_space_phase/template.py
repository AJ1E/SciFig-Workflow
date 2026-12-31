#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 45 — 控制状态空间相图与阶跃响应对比 (State-Space Phase Portrait & Step Comparison).

Two-panel control dynamics & controller performance figure:
(a) Nonlinear damped pendulum state-space phase portrait ``(theta, omega)``
    with normalized quiver + streamlines, stable focus ``(0, 0)``, saddle
    equilibria ``(±pi, 0)``, approximate separatrix boundary, and contrasting
    convergent vs. escape trajectories;
(b) Closed-loop unit step-response comparison across three controllers
    (PID, LQR, Lead-Lag) computed via ``python-control`` with ±2% settling band
    and quantitative overshoot / settling-time summary.

All data in ``sample_data.csv`` are SYNTHETIC SIMULATED DATA.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import control
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.integrate import solve_ivp  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.control_viz import (  # noqa: E402
    plot_phase_portrait,
    plot_step_responses,
)

HERE = Path(__file__).resolve().parent

DAMPING = 0.32


def pendulum_rhs(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Damped nonlinear pendulum vector field: dx/dt = y, dy/dt = -sin(x) - c*y."""
    return y, -np.sin(x) - DAMPING * y


def _integrate_orbit(x0: float, y0: float, t_span: tuple[float, float], n_pts: int = 240) -> tuple[np.ndarray, np.ndarray]:
    t_eval = np.linspace(t_span[0], t_span[1], n_pts)
    sol = solve_ivp(
        lambda _t, s: [s[1], -np.sin(s[0]) - DAMPING * s[1]],
        t_span,
        [x0, y0],
        t_eval=t_eval,
        rtol=1e-7,
        atol=1e-9,
    )
    return sol.y[0], sol.y[1]


def generate_synthetic_data(out_csv: Path) -> pd.DataFrame:
    """Generate step-response curves for PID, LQR, and Lead-Lag via python-control."""
    t = np.linspace(0.0, 6.0, 301)

    # Plant: G(s) = 1 / (s^2 + 0.8s + 1)
    G = control.tf([1.0], [1.0, 0.8, 1.0])
    # 1. PID controller
    C_pid = control.tf([2.4, 5.2, 4.0], [1.0, 0.0])
    T_pid = control.feedback(C_pid * G, 1.0)
    # 2. LQR state-feedback equivalent closed-loop (well-damped, minimal overshoot)
    A = np.array([[0.0, 1.0], [-1.0, -0.8]])
    B = np.array([[0.0], [1.0]])
    C_out = np.array([[1.0, 0.0]])
    D_out = np.array([[0.0]])
    K_lqr, _, _ = control.lqr(A, B, np.diag([16.0, 2.5]), np.array([[0.6]]))
    A_cl = A - B @ K_lqr
    dc_gain = float(-(C_out @ np.linalg.inv(A_cl) @ B).squeeze())
    T_lqr = control.ss(A_cl, B / dc_gain, C_out, D_out)
    # 3. Conservative Lead-Lag controller
    C_ll = control.tf([3.2, 2.8], [0.28, 1.0])
    T_ll = control.feedback(C_ll * G, 1.0)
    # Normalize DC gain of T_ll for step tracking comparison
    T_ll = T_ll / float(control.dcgain(T_ll))

    _, y_pid = control.step_response(T_pid, T=t)
    _, y_lqr = control.step_response(T_lqr, T=t)
    _, y_ll = control.step_response(T_ll, T=t)

    df = pd.DataFrame(
        {
            "time_s": np.round(t, 4),
            "step_pid": np.round(np.asarray(y_pid, dtype=float).ravel(), 5),
            "step_lqr": np.round(np.asarray(y_lqr, dtype=float).ravel(), 5),
            "step_lead_lag": np.round(np.asarray(y_ll, dtype=float).ravel(), 5),
        }
    )
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="控制状态空间相图与多控制器阶跃响应对比")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    data = df.sort_values("time_s").reset_index(drop=True)
    t = data["time_s"].to_numpy(float)

    palette = get_palette("scifig_v1", kind="categorical")
    c_lqr, c_pid, c_ll = palette[0], palette[1], palette[2]

    fig, (ax_ph, ax_st) = setup_figure(
        1, 2, width_mm=176, height_mm=86, style=style, cjk=True, constrained_layout=True
    )

    # ---------------- Panel a: State-space phase portrait ---------------------
    # Backward-integrated stable manifold of saddle (pi, 0) forms separatrix
    sep_x, sep_y = _integrate_orbit(np.pi - 0.04, 0.04, (0.0, -5.8), n_pts=260)
    mask_sep = (sep_x >= -4.1) & (sep_x <= 4.1) & (sep_y >= -2.9) & (sep_y <= 2.9)

    orb_in_x, orb_in_y = _integrate_orbit(-2.35, 1.35, (0.0, 14.0), n_pts=320)
    orb_in2_x, orb_in2_y = _integrate_orbit(2.15, -1.25, (0.0, 14.0), n_pts=320)
    orb_out_x, orb_out_y = _integrate_orbit(-3.8, 2.35, (0.0, 6.2), n_pts=220)
    m_out = orb_out_x <= 4.1

    plot_phase_portrait(
        ax_ph,
        rhs=pendulum_rhs,
        xlim=(-4.1, 4.1),
        ylim=(-2.8, 2.8),
        grid_n=24,
        separatrix=(sep_x[mask_sep], sep_y[mask_sep]),
        separatrix_label="分界线 (Separatrix)",
        trajectories=[
            {"x": orb_in_x, "y": orb_in_y, "color": c_lqr, "ls": "-", "label": "吸引域内收敛轨线"},
            {"x": orb_in2_x, "y": orb_in2_y, "color": c_ll, "ls": "-", "label": None},
            {"x": orb_out_x[m_out], "y": orb_out_y[m_out], "color": c_pid, "ls": "-.", "label": "越界逃逸轨线"},
        ],
        equilibria=[
            {"x": 0.0, "y": 0.0, "kind": "stable", "label": "稳定平衡点 (0, 0)"},
            {"x": np.pi, "y": 0.0, "kind": "saddle", "label": "鞍点 (±π, 0)"},
            {"x": -np.pi, "y": 0.0, "kind": "saddle", "label": None},
        ],
    )
    ax_ph.set_xticks([-np.pi, -np.pi / 2, 0.0, np.pi / 2, np.pi])
    ax_ph.set_xticklabels(["-π", "-π/2", "0", "π/2", "π"])
    ax_ph.set_xlabel("角位移 θ (rad)")
    ax_ph.set_ylabel("角速度 ω = θ̇ (rad/s)")
    ax_ph.set_title("阻尼单摆状态空间相图与分界线", fontsize=8.8, pad=5)
    ax_ph.legend(
        loc="lower left",
        fontsize=5.9,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.92,
        ncol=1,
    )

    # ---------------- Panel b: Multi-controller step response -----------------
    curves = {
        "LQR 状态反馈": (t, data["step_lqr"].to_numpy(float)),
        "PID 控制器": (t, data["step_pid"].to_numpy(float)),
        "Lead-Lag 校正": (t, data["step_lead_lag"].to_numpy(float)),
    }
    step_metrics = plot_step_responses(
        ax_st,
        curves=curves,
        reference=1.0,
        settling_band_pct=2.0,
        colors={"LQR 状态反馈": c_lqr, "PID 控制器": c_pid, "Lead-Lag 校正": c_ll},
        linestyles={"LQR 状态反馈": "-", "PID 控制器": "--", "Lead-Lag 校正": "-."},
        use_chinese=True,
    )
    ax_st.set_xlim(0.0, float(t.max()))
    ax_st.set_ylim(-0.04, 1.52)
    ax_st.set_xlabel("时间 t (s)")
    ax_st.set_ylabel("归一化阶跃输出 y(t)")
    ax_st.set_title("多控制器闭环阶跃响应对比", fontsize=8.8, pad=5)
    ax_st.legend(loc="upper right", fontsize=6.2, frameon=True, facecolor="white", edgecolor="#D5DCE3", framealpha=0.92)

    lines = [
        f"{k}: 超调 {v['overshoot_pct']:.1f}%, t_s={v['settling_time_s']:.2f} s"
        for k, v in step_metrics.items()
    ]
    ax_st.text(
        0.975,
        0.06,
        "\n".join(lines),
        transform=ax_st.transAxes,
        ha="right",
        va="bottom",
        fontsize=6.1,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#D5DCE3", alpha=0.92),
        zorder=7,
    )

    add_panel_labels([ax_ph, ax_st], style="lowercase_bold", x=-0.12, y=1.04, fontsize=9.5)

    extra = {
        "template_id": "45_state_space_phase",
        "synthetic_data": True,
        "data_note": "Synthetic damped nonlinear pendulum phase portrait and LQR/PID/Lead-Lag step responses via python-control.",
        "damping_coeff": DAMPING,
        "step_metrics": step_metrics,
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
    print(f"[45_state_space_phase] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
