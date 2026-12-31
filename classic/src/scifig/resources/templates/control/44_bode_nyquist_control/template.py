#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Template 44 — Bode 与 Nyquist 频域稳定性分析 (Bode & Nyquist Control Analysis).

Uses ``python-control`` (``control.tf``, ``control.frequency_response``,
``control.margin``) styled with SciFig design tokens:
- Panel a/b (left, shared log-frequency axis): Bode Magnitude (dB) and Phase
  (deg) comparing an uncompensated plant against a lead-compensated closed-loop
  design, with explicit Gain Margin (GM) and Phase Margin (PM) callouts;
- Panel c (right): Nyquist diagram with unit circle ``|G(jω)| = 1``, critical
  point ``(-1, 0)``, mirrored negative-frequency branch, and minimum distance
  to instability (sensitivity peak margin).

All data in ``sample_data.csv`` are SYNTHETIC SIMULATED DATA from analytical
linear time-invariant transfer functions.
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
from matplotlib.lines import Line2D  # noqa: E402

from scifig import (  # noqa: E402
    add_panel_labels,
    export_figure,
    get_palette,
    setup_figure,
)
from scifig.domains.control_viz import (  # noqa: E402
    compute_bode_nyquist,
    plot_bode,
    plot_nyquist,
)

HERE = Path(__file__).resolve().parent


def build_benchmark_systems() -> dict[str, control.TransferFunction]:
    """Return synthetic benchmark LTI open-loop transfer functions."""
    # Third-order plant G0(s) = 14 / ((s + 0.8)(s + 2.0)(s + 4.5))
    G0 = control.tf([14.0], np.polymul([1.0, 0.8], np.polymul([1.0, 2.0], [1.0, 4.5])))
    # Uncompensated high-gain loop (lower phase/gain margins)
    L_uncomp = 2.6 * G0
    # Lead-compensated loop boosting phase margin and robustness
    C_lead = control.tf([1.85 * 0.55, 1.85], [0.11, 1.0])
    L_comp = C_lead * G0
    return {"Uncompensated Loop": L_uncomp, "Lead-Compensated Loop": L_comp}


def generate_synthetic_data(out_csv: Path) -> pd.DataFrame:
    """Evaluate benchmark transfer functions and store frequency-response CSV."""
    systems = build_benchmark_systems()
    omega = np.logspace(-1.2, 2.0, 420)
    rows = []
    for name, sys in systems.items():
        d = compute_bode_nyquist(sys, omega=omega)
        for i in range(len(omega)):
            rows.append(
                {
                    "system": name,
                    "omega_rad_s": round(float(d["omega"][i]), 6),
                    "mag_db": round(float(d["mag_db"][i]), 5),
                    "phase_deg": round(float(d["phase_deg"][i]), 5),
                    "nyquist_re": round(float(d["real"][i]), 6),
                    "nyquist_im": round(float(d["imag"][i]), 6),
                }
            )
    df = pd.DataFrame(rows)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_csv, index=False, encoding="utf-8")
    return df


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bode 与 Nyquist 控制频域稳定性分析")
    parser.add_argument("--data", default=str(HERE / "sample_data.csv"), help="输入 CSV 路径")
    parser.add_argument("--out", default="preview", help="输出文件名主干（不含扩展名）")
    parser.add_argument("--style", default="chinese_academic", help="scifig 样式名")
    parser.add_argument("--formats", default="png,svg,pdf", help="逗号分隔的输出格式")
    parser.add_argument("--dpi", type=int, default=300, help="PNG 栅格分辨率")
    return parser.parse_args(argv)


def build_figure(df: pd.DataFrame, style: str = "chinese_academic"):
    systems = build_benchmark_systems()
    omega = np.sort(df["omega_rad_s"].unique().astype(float))

    palette = get_palette("scifig_v1", kind="categorical")
    c_map = {
        "Lead-Compensated Loop": palette[0],
        "Uncompensated Loop": palette[1],
    }
    ls_map = {
        "Lead-Compensated Loop": "-",
        "Uncompensated Loop": "--",
    }

    fig = setup_figure(1, 1, width_mm=176, height_mm=104, style=style, cjk=True, constrained_layout=True)[0]
    fig.clf()
    gs = fig.add_gridspec(2, 2, width_ratios=[1.22, 1.0], height_ratios=[1.0, 1.0])
    ax_mag = fig.add_subplot(gs[0, 0])
    ax_phase = fig.add_subplot(gs[1, 0], sharex=ax_mag)
    ax_nyq = fig.add_subplot(gs[:, 1])

    ordered_sys = {
        "Lead-Compensated Loop": systems["Lead-Compensated Loop"],
        "Uncompensated Loop": systems["Uncompensated Loop"],
    }
    bode_res = plot_bode(
        ax_mag,
        ax_phase,
        ordered_sys,
        omega=omega,
        annotate_system="Lead-Compensated Loop",
        colors=c_map,
        linestyles=ls_map,
        use_chinese=True,
    )
    ax_mag.set_title("开环 Bode 幅频与相频特性（含裕度标注）", fontsize=8.8, pad=5)
    ax_mag.set_ylim(-48.0, 26.0)
    ax_phase.set_ylim(-255.0, 15.0)
    ax_phase.set_yticks([-240, -180, -120, -60, 0])

    # Nyquist plot with clean zoom around (-1, 0) and unit circle
    nyq_omega = np.logspace(-2.0, 2.5, 800)
    nyq_res = plot_nyquist(
        ax_nyq,
        ordered_sys,
        omega=nyq_omega,
        show_unit_circle=True,
        show_mirror=True,
        colors=c_map,
        linestyles=ls_map,
        use_chinese=True,
    )
    ax_nyq.set_xlim(-2.2, 4.4)
    ax_nyq.set_ylim(-3.55, 3.35)
    ax_nyq.set_title("Nyquist 曲线与 (-1, 0) 临界点", fontsize=8.8, pad=5)

    # Compact stability margins summary box in bottom-right of Nyquist panel
    r_comp = bode_res["Lead-Compensated Loop"]
    r_un = bode_res["Uncompensated Loop"]
    d_comp = nyq_res["Lead-Compensated Loop"]["min_dist_to_crit"]
    d_un = nyq_res["Uncompensated Loop"]["min_dist_to_crit"]
    summary_txt = (
        f"超前校正: GM={r_comp['gm_db']:.1f} dB, PM={r_comp['pm_deg']:.1f}°, d_min={d_comp:.2f}\n"
        f"未校正环: GM={r_un['gm_db']:.1f} dB, PM={r_un['pm_deg']:.1f}°, d_min={d_un:.2f}"
    )
    ax_nyq.text(
        0.975,
        0.035,
        summary_txt,
        transform=ax_nyq.transAxes,
        ha="right",
        va="bottom",
        fontsize=6.2,
        color="#1F2937",
        bbox=dict(boxstyle="round,pad=0.28", facecolor="white", edgecolor="#D5DCE3", alpha=0.94),
        zorder=7,
    )

    handles = [
        Line2D([0], [0], color=c_map["Lead-Compensated Loop"], lw=1.5, ls="-", label="超前校正开环 C(s)G₀(s)"),
        Line2D([0], [0], color=c_map["Uncompensated Loop"], lw=1.3, ls="--", label="未校正开环 G_u(s)"),
        Line2D([0], [0], color="#94A3B8", lw=0.9, ls=":", label="单位圆 |G(jω)| = 1"),
        Line2D([0], [0], color="#B91C1C", lw=0, marker="x", markersize=6.0, markeredgewidth=1.4, label="临界点 (-1, 0)"),
    ]
    fig.legend(
        handles=handles,
        loc="outside upper center",
        ncol=4,
        fontsize=6.8,
        frameon=True,
        facecolor="white",
        edgecolor="#D5DCE3",
        framealpha=0.95,
        columnspacing=1.0,
    )

    add_panel_labels([ax_mag, ax_phase, ax_nyq], style="lowercase_bold", x=[-0.13, -0.13, -0.11], y=[1.04, 1.03, 1.02], fontsize=9.5)

    extra = {
        "template_id": "44_bode_nyquist_control",
        "synthetic_data": True,
        "data_note": "Synthetic third-order LTI plant vs lead-compensated loop evaluated via python-control 0.10.2.",
        "control_version": control.__version__,
        "margins": nyq_res,
        "bode_crossovers": {
            k: {
                "wcg_rad_s": round(v["wcg"], 4) if np.isfinite(v["wcg"]) else None,
                "wcp_rad_s": round(v["wcp"], 4) if np.isfinite(v["wcp"]) else None,
            }
            for k, v in bode_res.items()
        },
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
    print(f"[44_bode_nyquist_control] exported: {result['outputs']} | warnings={len(result['warnings'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
