"""22 deterministic Golden Regression Test figure builders for SciFig v3.0.

All datasets generated in this module are **SYNTHETIC** (fixed NumPy RNG seeds)
and explicitly tagged with ``synthetic=True`` for reproducible CI regression.
Each builder wraps plotting calls in :class:`scifig.preflight.capture_plotted_data`
so Layer 1 (data correctness) can strictly verify plotted arrays against
expected numeric data / CSVs without conflating data truth with pixel identity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scifig import (
    bootstrap_ci,
    get_palette,
    summarize_seeds,
    use_style,
)
from scifig.components import (
    Annotation,
    Bar,
    Contour,
    Density,
    Diagram,
    Distribution,
    FigureComposer,
    Heatmap,
    Inset,
    Interval,
    Line,
    Reference,
    Scatter,
    Scene3D,
    Trajectory,
)
from scifig.domains.federated import (
    compute_jains_fairness,
    plot_fl_convergence_with_fairness,
    worst_k_percent_mean,
)
from scifig.domains.kalman import (
    chi2_consistency_bounds,
    plot_error_ellipse,
    plot_nees_nis,
)
from scifig.domains.timeseries import (
    detect_contiguous_spans,
    plot_multitrack_anomaly_timeline,
)
from scifig.preflight import capture_plotted_data
from scifig.stats_audit import (
    analyze_distribution,
    check_bar_sd_appropriateness,
    circular_block_bootstrap_ci,
)


SYNTHETIC_DATA_DISCLOSURE = "SYNTHETIC_DETERMINISTIC_BENCHMARK_DATA"


@dataclass
class GoldenCaseResult:
    """Structured output returned by every golden figure builder."""

    case_id: str
    dimension: str
    fig: Any
    venue: str
    expected_width_mm: float
    expected_height_mm: float
    captured: capture_plotted_data
    composer: Optional[FigureComposer] = None
    csv_df: Optional[pd.DataFrame] = None
    csv_mapping: Optional[dict[Any, dict[str, str]]] = None
    invariants: dict[str, Any] = field(default_factory=dict)
    extra_meta: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = True
    check_svg: bool = True
    check_pdf: bool = True
    dual_track_svg: bool = False
    check_cvd: bool = False
    check_grayscale: bool = False
    min_font_pt: Optional[float] = None


# ---------------------------------------------------------------------------
# g01: 中文字体 + Microsoft YaHei + 负号 + 单位
# ---------------------------------------------------------------------------
def g01_chinese_typography() -> GoldenCaseResult:
    rng = np.random.default_rng(101)
    x = np.linspace(-20.0, 40.0, 25)
    y_a = -12.5 + 0.45 * x + 2.2 * np.sin(x / 8.0) + rng.normal(0.0, 0.3, size=x.size)
    y_b = -15.0 + 0.35 * x + 1.5 * np.cos(x / 9.0) + rng.normal(0.0, 0.3, size=x.size)
    df = pd.DataFrame({"temp_c": x, "method_a": y_a, "method_b": y_b})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="chinese_academic",
            width_mm=140.0,
            height_mm=82.0,
            cjk=True,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": x, "y": y_a, "label": "自适应滤波 (本文)", "color": "#09699E", "lw": 1.6, "marker": "o", "markevery": 4},
                    {"x": x, "y": y_b, "label": "基准方法", "color": "#C85A17", "linestyle": "--", "lw": 1.4, "marker": "s", "markevery": 4},
                ]
            ),
        )
        comp.add_reference("main", kind="zero_h", color="#6B7280", lw=0.8)
        comp.configure_panel(
            "main",
            title="温度漂移补偿误差对比 (合成数据)",
            xlabel="环境温度 (°C)",
            ylabel="估计偏差 (mV)",
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g01_chinese_typography",
        dimension="Chinese typography + Microsoft YaHei + Unicode minus + units",
        fig=comp.fig,
        composer=comp,
        venue="chinese_academic",
        expected_width_mm=140.0,
        expected_height_mm=82.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "temp_c", "y": "method_a"},
            1: {"x": "temp_c", "y": "method_b"},
        },
        invariants={
            "has_negative_x": bool(np.min(x) < 0),
            "has_negative_y": bool(np.min(y_a) < 0),
            "n_points": int(x.size),
            "unicode_minus_enabled": bool(matplotlib.rcParams["axes.unicode_minus"]),
        },
    )


# ---------------------------------------------------------------------------
# g02: 英文论文 Nature 89mm single-column
# ---------------------------------------------------------------------------
def g02_english_nature_single() -> GoldenCaseResult:
    rng = np.random.default_rng(102)
    t = np.linspace(0.0, 10.0, 30)
    ctrl = 1.2 + 0.18 * t + rng.normal(0.0, 0.08, size=t.size)
    treat = 1.2 + 0.42 * t - 0.012 * t**2 + rng.normal(0.0, 0.08, size=t.size)
    df = pd.DataFrame({"time_h": t, "control": ctrl, "treatment": treat})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="nature_inspired",
            width_mm=89.0,
            height_mm=62.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": t, "y": treat, "yerr": np.full_like(t, 0.12), "label": "Treated", "color": "#0072B2", "lw": 1.3},
                    {"x": t, "y": ctrl, "yerr": np.full_like(t, 0.10), "label": "Control", "color": "#D55E00", "linestyle": "--", "lw": 1.2},
                ],
                band_alpha=0.16,
            ),
        )
        comp.configure_panel(
            "main",
            title="Response kinetics (synthetic)",
            xlabel="Time (h)",
            ylabel="Signal (a.u.)",
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g02_english_nature_single",
        dimension="English Nature 89mm single-column",
        fig=comp.fig,
        composer=comp,
        venue="nature_inspired",
        expected_width_mm=89.0,
        expected_height_mm=62.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "time_h", "y": "treatment"},
            1: {"x": "time_h", "y": "control"},
        },
        invariants={"final_gain": float(treat[-1] - ctrl[-1]), "width_mm": 89.0},
    )


# ---------------------------------------------------------------------------
# g03: 英文论文 IEEE 182mm + Times/STIX
# ---------------------------------------------------------------------------
def g03_english_ieee_double() -> GoldenCaseResult:
    snr = np.array([0.0, 3.0, 6.0, 9.0, 12.0, 15.0, 18.0])
    ber_base = 0.25 * np.exp(-0.22 * snr)
    ber_prop = 0.22 * np.exp(-0.34 * snr)
    thr_base = 12.0 * (1.0 - np.exp(-0.18 * (snr + 1.0)))
    thr_prop = 15.5 * (1.0 - np.exp(-0.22 * (snr + 1.0)))
    df = pd.DataFrame({
        "snr_db": snr,
        "ber_base": ber_base,
        "ber_prop": ber_prop,
        "thr_base": thr_base,
        "thr_prop": thr_prop,
    })

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="ieee_inspired",
            width_mm=182.0,
            height_mm=72.0,
            cjk=False,
            grid=(1, 2),
        )
        comp.add_panel("a")
        comp.add_layer(
            "a",
            Line(
                series=[
                    {"x": snr, "y": ber_prop, "label": "Proposed", "color": "#0072B2", "marker": "o", "lw": 1.3},
                    {"x": snr, "y": ber_base, "label": "Baseline", "color": "#D55E00", "linestyle": "--", "marker": "s", "lw": 1.2},
                ]
            ),
        )
        comp.configure_panel("a", title="Error rate vs. SNR", xlabel="SNR (dB)", ylabel="BER", yscale="log", grid="y")

        comp.add_panel("b")
        comp.add_layer(
            "b",
            Line(
                series=[
                    {"x": snr, "y": thr_prop, "label": "Proposed", "color": "#0072B2", "marker": "o", "lw": 1.3},
                    {"x": snr, "y": thr_base, "label": "Baseline", "color": "#D55E00", "linestyle": "--", "marker": "s", "lw": 1.2},
                ]
            ),
        )
        comp.configure_panel("b", title="Throughput vs. SNR", xlabel="SNR (dB)", ylabel="Throughput (Mbps)", grid="y")
        comp.add_panel_labels(style="lowercase_paren", x=-0.12, y=1.06)
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g03_english_ieee_double",
        dimension="English IEEE 182mm double-column + Times/STIX",
        fig=comp.fig,
        composer=comp,
        venue="ieee_inspired",
        expected_width_mm=182.0,
        expected_height_mm=72.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "snr_db", "y": "ber_prop"},
            1: {"x": "snr_db", "y": "ber_base"},
            2: {"x": "snr_db", "y": "thr_prop"},
            3: {"x": "snr_db", "y": "thr_base"},
        },
        invariants={"ber_strictly_positive": bool(np.all(ber_prop > 0)), "width_mm": 182.0},
    )


# ---------------------------------------------------------------------------
# g04: 新增 ACM Inspired 84.5mm + Alt-Text metadata
# ---------------------------------------------------------------------------
def g04_acm_inspired_style() -> GoldenCaseResult:
    cats = ["Base", "Cache", "SIMD", "Full"]
    vals = np.array([1.0, 1.48, 2.15, 2.92])
    errs = np.array([0.05, 0.08, 0.11, 0.13])
    df = pd.DataFrame({"variant": cats, "speedup": vals, "ci_half": errs})
    alt_text = (
        "Vertical bar chart comparing synthetic speedup across four system variants: "
        "Base (1.00x), Cache (1.48x), SIMD (2.15x), and Full (2.92x), with 95% CI error bars."
    )

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="acm_inspired",
            width_mm=84.5,
            height_mm=60.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Bar(
                categories=cats,
                values=vals,
                yerr=errs,
                color="#0072B2",
                enforce_zero_baseline=True,
                value_labels=True,
                value_fmt="{:.2f}x",
            ),
        )
        comp.configure_panel(
            "main",
            title="Pipeline speedup (synthetic)",
            xlabel="Configuration",
            ylabel="Speedup (×)",
            ylim=(0.0, 3.6),
            grid="y",
        )
        comp.finalize()

    return GoldenCaseResult(
        case_id="g04_acm_inspired_style",
        dimension="ACM Inspired 84.5mm + Alt-Text metadata",
        fig=comp.fig,
        composer=comp,
        venue="acm_inspired",
        expected_width_mm=84.5,
        expected_height_mm=60.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"y": "speedup"}},
        invariants={"max_speedup": float(np.max(vals)), "has_alt_text": True},
        extra_meta={"alt_text": alt_text, "requires_alt_text": True},
        min_font_pt=7.0,
    )


# ---------------------------------------------------------------------------
# g05: 数学公式 + 希腊字母 + 矩阵表达式无 LaTeX
# ---------------------------------------------------------------------------
def g05_math_formulas_greek() -> GoldenCaseResult:
    omega = np.linspace(0.0, 4.0 * np.pi, 120)
    alpha_val = 0.18
    y_env = np.exp(-alpha_val * omega)
    y_sig = y_env * np.cos(omega - np.pi / 6.0)
    df = pd.DataFrame({"omega": omega, "response": y_sig, "envelope": y_env})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="ieee_inspired",
            width_mm=130.0,
            height_mm=78.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": omega, "y": y_sig, "label": r"$\hat{x}_{k|k}(\omega)$", "color": "#0072B2", "lw": 1.5},
                    {"x": omega, "y": y_env, "label": r"$e^{-\alpha \omega}$", "color": "#D55E00", "linestyle": "--", "lw": 1.2},
                    {"x": omega, "y": -y_env, "label": r"$-e^{-\alpha \omega}$", "color": "#D55E00", "linestyle": "--", "lw": 1.2},
                ]
            ),
        )
        comp.add_annotation(
            "main",
            kind="stat_box",
            loc="lower right",
            fontsize=7.2,
            lines=[
                r"$\mathbf{P}_{k|k} = (\mathbf{I} - \mathbf{K}_k \mathbf{H}_k)\mathbf{P}_{k|k-1}$",
                r"$\alpha = 0.18,\; \phi = \pi/6,\; \Sigma_0 = \sigma^2 \mathbf{I}$",
            ],
        )
        comp.configure_panel(
            "main",
            title=r"Damped state response $\hat{x}(\omega)$ (no-LaTeX mathtext)",
            xlabel=r"Angular frequency $\omega$ (rad/s)",
            ylabel=r"Normalized amplitude $\beta(\omega)$",
            ylim=(-1.18, 1.18),
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=3)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g05_math_formulas_greek",
        dimension="Math formulas + Greek letters + matrix expressions (no LaTeX)",
        fig=comp.fig,
        composer=comp,
        venue="ieee_inspired",
        expected_width_mm=130.0,
        expected_height_mm=78.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "omega", "y": "response"}, 1: {"x": "omega", "y": "envelope"}},
        invariants={"usetex": bool(matplotlib.rcParams["text.usetex"]), "peak_val": float(np.max(y_sig))},
    )


# ---------------------------------------------------------------------------
# g06: 误差区间 + 95% Bootstrap CI + 双层块自助法 CI
# ---------------------------------------------------------------------------
def g06_error_intervals_forest() -> GoldenCaseResult:
    rng = np.random.default_rng(106)
    methods = ["Adaptive-KF", "Robust-EKF", "Vanilla-UKF", "Particle-PF", "Static-Base"]
    true_shifts = [0.62, 0.38, 0.18, 0.04, -0.25]
    ests, iid_lo, iid_hi, blk_lo, blk_hi = [], [], [], [], []

    for idx, shift in enumerate(true_shifts):
        # Synthetic AR(1) autocorrelated series (rho = 0.65)
        n = 60
        eps = rng.normal(0.0, 0.45, size=n)
        series = np.empty(n, dtype=float)
        series[0] = shift + eps[0]
        for k in range(1, n):
            series[k] = shift + 0.65 * (series[k - 1] - shift) + eps[k]
        e, lo, hi = bootstrap_ci(series, n_resamples=1200, ci=0.95, seed=200 + idx)
        blk = circular_block_bootstrap_ci(series, block_len=5, n_resamples=1200, ci=0.95, seed=300 + idx)
        ests.append(e)
        iid_lo.append(lo)
        iid_hi.append(hi)
        blk_lo.append(blk["lo"])
        blk_hi.append(blk["hi"])

    ests_a = np.array(ests)
    iid_lo_a, iid_hi_a = np.array(iid_lo), np.array(iid_hi)
    blk_lo_a, blk_hi_a = np.array(blk_lo), np.array(blk_hi)
    df = pd.DataFrame({
        "method": methods,
        "estimate": ests_a,
        "iid_lo": iid_lo_a,
        "iid_hi": iid_hi_a,
        "blk_lo": blk_lo_a,
        "blk_hi": blk_hi_a,
    })

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=155.0,
            height_mm=84.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Interval(
                mode="forest",
                labels=methods,
                estimates=ests_a,
                ci_low=iid_lo_a,
                ci_high=iid_hi_a,
                outer_ci_low=blk_lo_a,
                outer_ci_high=blk_hi_a,
                inner_label="iid Bootstrap 95% CI",
                outer_label="Block Bootstrap 95% CI (L=5)",
                ref_value=0.0,
                show_table=True,
                table_header="Mean [95% iid CI]",
                table_fontsize=7.0,
            ),
        )
        comp.configure_panel(
            "main",
            title="Dual-layer bootstrap vs. circular block bootstrap CI (synthetic)",
            xlabel="Paired improvement Δ (a.u.)",
            grid="x",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g06_error_intervals_forest",
        dimension="Error intervals + 95% bootstrap CI + dual-layer block bootstrap CI",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=155.0,
        expected_height_mm=84.0,
        captured=cap,
        csv_df=df,
        invariants={
            "n_methods": len(methods),
            "ci_ordered": bool(np.all(iid_lo_a <= ests_a) and np.all(ests_a <= iid_hi_a)),
            "block_wider_on_avg": bool(np.mean(blk_hi_a - blk_lo_a) >= np.mean(iid_hi_a - iid_lo_a) * 0.95),
        },
    )


# ---------------------------------------------------------------------------
# g07: 长方法名横向点图 + adjustText 防拥挤
# ---------------------------------------------------------------------------
def g07_crowded_labels_horizontal() -> GoldenCaseResult:
    methods = [
        "Baseline Standard Transformer",
        "Sparse Attention + Rotary Emb",
        "Quantized 4-bit LoRA Adapter",
        "Hierarchical State-Space Model",
        "Hybrid MoE + Distillation (Ours)",
    ]
    flops = np.array([12.4, 8.8, 5.2, 6.4, 4.9])
    acc = np.array([82.1, 84.3, 83.6, 85.2, 87.9])
    short_tags = ["Base-Tx", "Sparse-RoPE", "4bit-LoRA", "H-SSM", "Hybrid-MoE"]
    df = pd.DataFrame({"method": methods, "flops_g": flops, "acc_pct": acc})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="neurips_inspired",
            width_mm=162.0,
            height_mm=76.0,
            cjk=False,
            grid=(1, 2),
            width_ratios=[1.05, 1.0],
        )
        # Left: horizontal dot plot for long method names
        comp.add_panel("dot")
        y_pos = np.arange(len(methods), dtype=float)
        ax_l = comp.ax("dot")
        ax_l.hlines(y_pos, 80.0, acc, color="#CBD5E1", lw=1.4, zorder=1.5)
        ax_l.scatter(acc, y_pos, s=40, color="#0072B2", edgecolor="white", lw=0.6, zorder=3.0)
        ax_l.set_yticks(y_pos)
        ax_l.set_yticklabels(methods)
        comp.configure_panel("dot", title="Long-name ranking", xlabel="Accuracy (%)", xlim=(80.0, 90.0), grid="x")

        # Right: scatter + adjustText batch callouts
        comp.add_panel("pareto")
        comp.add_layer("pareto", Scatter(x=flops, y=acc, color="#D55E00", s=38, alpha=0.9))
        comp.configure_panel(
            "pareto",
            title="Accuracy vs. compute",
            xlabel="Compute (GFLOPs)",
            ylabel="Accuracy (%)",
            xlim=(3.0, 14.5),
            ylim=(80.5, 90.0),
            grid="y",
        )
        comp.add_annotation(
            "pareto",
            kind="adjust_batch",
            fontsize=7.2,
            items=[{"x": float(fx), "y": float(ay), "text": tag} for fx, ay, tag in zip(flops, acc, short_tags)],
        )
        comp.add_panel_labels(style="lowercase_bold", x=-0.10, y=1.06)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g07_crowded_labels_horizontal",
        dimension="Long method names horizontal dot + adjustText de-crowding",
        fig=comp.fig,
        composer=comp,
        venue="neurips_inspired",
        expected_width_mm=162.0,
        expected_height_mm=76.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "acc_pct"}, 1: {"x": "flops_g", "y": "acc_pct"}},
        invariants={"best_acc": float(np.max(acc)), "n_methods": len(methods)},
    )


# ---------------------------------------------------------------------------
# g08: FigureComposer 非对称多面板 L 型共享轴
# ---------------------------------------------------------------------------
def g08_multipanel_asymmetric() -> GoldenCaseResult:
    rng = np.random.default_rng(108)
    steps = np.arange(0, 50, 2, dtype=float)
    loss_a = 1.8 * np.exp(-steps / 14.0) + 0.12 + rng.normal(0.0, 0.02, size=steps.size)
    loss_b = 1.9 * np.exp(-steps / 22.0) + 0.22 + rng.normal(0.0, 0.02, size=steps.size)
    acc_a = 92.0 - 38.0 * np.exp(-steps / 13.0) + rng.normal(0.0, 0.4, size=steps.size)
    acc_b = 86.0 - 36.0 * np.exp(-steps / 20.0) + rng.normal(0.0, 0.4, size=steps.size)
    summary_cats = ["Task 1", "Task 2", "Task 3"]
    summary_a = np.array([91.4, 88.9, 93.2])
    summary_b = np.array([85.1, 82.6, 86.8])
    df = pd.DataFrame({
        "step": steps,
        "loss_a": loss_a,
        "loss_b": loss_b,
        "acc_a": acc_a,
        "acc_b": acc_b,
    })

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=165.0,
            height_mm=96.0,
            cjk=False,
            grid=(2, 2),
            width_ratios=[1.25, 1.0],
        )
        comp.add_panel("loss", row=0, col=0)
        comp.add_layer(
            "loss",
            Line(
                series=[
                    {"x": steps, "y": loss_a, "label": "Proposed", "color": "#09699E", "lw": 1.5},
                    {"x": steps, "y": loss_b, "label": "Baseline", "color": "#C85A17", "linestyle": "--", "lw": 1.3},
                ]
            ),
        )
        comp.configure_panel("loss", title="Training loss", ylabel="Loss", grid="y")
        comp.ax("loss").tick_params(labelbottom=False)

        comp.add_panel("acc", row=1, col=0, sharex="loss")
        comp.add_layer(
            "acc",
            Line(
                series=[
                    {"x": steps, "y": acc_a, "label": "Proposed", "color": "#09699E", "lw": 1.5},
                    {"x": steps, "y": acc_b, "label": "Baseline", "color": "#C85A17", "linestyle": "--", "lw": 1.3},
                ]
            ),
        )
        comp.configure_panel("acc", xlabel="Epoch", ylabel="Accuracy (%)", grid="y")

        # Right panel spans both rows (L-shaped / asymmetric merge)
        comp.add_panel("summary", row=0, col=1, rowspan=2)
        comp.add_layer(
            "summary",
            Bar(
                categories=summary_cats,
                series=[
                    {"label": "Proposed", "values": summary_a, "color": "#09699E"},
                    {"label": "Baseline", "values": summary_b, "color": "#C85A17"},
                ],
                enforce_zero_baseline=True,
            ),
        )
        comp.configure_panel("summary", title="Final benchmark", ylabel="Score (%)", ylim=(0.0, 108.0), grid="y")

        comp.add_panel_labels(style="lowercase_bold", x=-0.12, y=1.06)
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g08_multipanel_asymmetric",
        dimension="FigureComposer asymmetric L-shaped multi-panel + shared-x",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=165.0,
        expected_height_mm=96.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "step", "y": "loss_a"},
            1: {"x": "step", "y": "loss_b"},
            2: {"x": "step", "y": "acc_a"},
            3: {"x": "step", "y": "acc_b"},
        },
        invariants={"n_panels": 3, "right_rowspan": comp.panel_spans["summary"][2]},
    )


# ---------------------------------------------------------------------------
# g09: FigureComposer.from_spec 声明式 YAML 出图
# ---------------------------------------------------------------------------
def g09_declarative_figurespec() -> GoldenCaseResult:
    x_vals = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    y_prop = [0.62, 0.74, 0.81, 0.86, 0.90, 0.92]
    y_base = [0.58, 0.66, 0.71, 0.75, 0.78, 0.80]
    records = [
        {"epoch": xv, "proposed": yp, "baseline": yb}
        for xv, yp, yb in zip(x_vals, y_prop, y_base)
    ]
    df = pd.DataFrame(records)

    spec = {
        "schema_version": "3.0",
        "figure_id": "g09_declarative_spec_demo",
        "venue": "academic_default",
        "width_mm": 135.0,
        "height_mm": 78.0,
        "cjk": False,
        "data_sources": [
            {"id": "synth_curve", "format": "inline", "records": records},
        ],
        "statistical_semantics": {
            "error_type": "none",
            "unit": "F1 score",
            "sample_size": 6,
        },
        "layout": {
            "nrows": 1,
            "ncols": 1,
            "panel_label_style": "none",
        },
        "panels": [
            {
                "id": "p1",
                "title": "Declarative FigureSpec rendering (synthetic)",
                "xlabel": "Stage",
                "ylabel": "F1 score",
                "ylim": [0.5, 1.0],
                "grid": "y",
                "layers": [
                    {
                        "primitive": "Line",
                        "data_source": "synth_curve",
                        "params": {
                            "series": [
                                {"x": "epoch", "y": "proposed", "label": "Proposed", "color": "#09699E", "marker": "o"},
                                {"x": "epoch", "y": "baseline", "label": "Baseline", "color": "#C85A17", "linestyle": "--", "marker": "s"},
                            ]
                        },
                    }
                ],
                "reference_lines": [
                    {"kind": "hline", "y": 0.90, "color": "#1B8A6B", "linestyle": ":", "label": "Target 0.90"},
                ],
            }
        ],
        "legend": {"enabled": True, "loc": "outside upper center", "ncol": 3},
    }

    with capture_plotted_data() as cap:
        comp = FigureComposer.from_spec(spec, validate=True)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g09_declarative_figurespec",
        dimension="Declarative FigureComposer.from_spec YAML/dict rendering",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=135.0,
        expected_height_mm=78.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "epoch", "y": "proposed"},
            1: {"x": "epoch", "y": "baseline"},
        },
        invariants={"figure_id": "g09_declarative_spec_demo", "final_f1": float(y_prop[-1])},
        extra_meta={"spec": spec},
    )


# ---------------------------------------------------------------------------
# g10: 可编辑矢量算法架构图 Diagram 原语
# ---------------------------------------------------------------------------
def g10_algorithm_schematic_vector() -> GoldenCaseResult:
    elements = [
        {"type": "stage_container", "x": 0.2, "y": 0.4, "w": 3.0, "h": 3.1, "title": "Stage 1: Encoder"},
        {"type": "stage_container", "x": 3.8, "y": 0.4, "w": 3.4, "h": 3.1, "title": "Stage 2: State Update"},
        {"type": "tensor_stack", "x": 0.45, "y": 1.35, "w": 0.65, "h": 0.95, "depth": 3, "label": "Input X"},
        {"type": "rounded_block", "x": 1.55, "y": 1.35, "w": 1.4, "h": 1.05, "title": "Backbone", "subtitle": "Conv + Norm", "fontsize": 7.8},
        {"type": "matrix_slice", "x": 4.05, "y": 1.42, "size": 0.85, "rows": 4, "cols": 4, "label": "Cov P"},
        {"type": "operator_node", "cx": 5.45, "cy": 1.85, "radius": 0.22, "symbol": "+"},
        {"type": "rounded_block", "x": 5.95, "y": 1.35, "w": 1.05, "h": 1.05, "title": "Head", "subtitle": "Output", "facecolor": "#D9EFE8", "edgecolor": "#1B8A6B", "fontsize": 7.8},
        {"type": "connector", "start": (1.22, 1.85), "end": (1.53, 1.85), "route": "straight"},
        {"type": "connector", "start": (2.97, 1.85), "end": (4.03, 1.85), "route": "straight", "label": "z_t"},
        {"type": "connector", "start": (4.92, 1.85), "end": (5.21, 1.85), "route": "straight"},
        {"type": "connector", "start": (5.69, 1.85), "end": (5.93, 1.85), "route": "straight"},
    ]

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=155.0,
            height_mm=72.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("diag")
        comp.add_layer("diag", Diagram(elements=elements, xlim=(0.0, 7.4), ylim=(0.15, 3.75)))
        comp.finalize()

    return GoldenCaseResult(
        case_id="g10_algorithm_schematic_vector",
        dimension="Editable vector algorithm schematic via Diagram primitive",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=155.0,
        expected_height_mm=72.0,
        captured=cap,
        invariants={"n_elements": len(elements), "is_vector_schematic": True},
        dual_track_svg=True,
    )


# ---------------------------------------------------------------------------
# g11: 时间序列 + 异常区间底纹 + 因果截断墙
# ---------------------------------------------------------------------------
def g11_time_series_anomaly() -> GoldenCaseResult:
    rng = np.random.default_rng(111)
    t = np.arange(0, 120, dtype=float)
    gt_mask = ((t >= 68) & (t <= 79)) | ((t >= 96) & (t <= 104))
    ch1 = np.sin(t / 9.0) + rng.normal(0.0, 0.12, size=t.size) + np.where(gt_mask, 1.8, 0.0)
    score = 0.25 + 0.12 * np.abs(rng.normal(0.0, 1.0, size=t.size)) + np.where(gt_mask, 2.1, 0.0)
    threshold = 1.15
    causal_t = 45.0
    df = pd.DataFrame({"time": t, "sensor_1": ch1, "anomaly_score": score})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=150.0,
            height_mm=84.0,
            cjk=False,
            grid=(2, 1),
            height_ratios=[1.0, 1.1],
        )
        ax_top = comp.add_panel("sig", row=0, col=0).ax("sig")
        ax_bot = comp.add_panel("score", row=1, col=0, sharex="sig").ax("score")
        metrics = plot_multitrack_anomaly_timeline(
            axes=[ax_top, ax_bot],
            time=t,
            channels=[{"name": "Sensor A", "values": ch1, "unit": "m/s²", "color": "#09699E"}],
            score=score,
            threshold=threshold,
            gt_mask=gt_mask,
            causal_boundary_t=causal_t,
            rolling_window_span=(20.0, 35.0),
            use_chinese=False,
        )
        ax_top.set_title("Causal anomaly timeline with ground-truth spans (synthetic)")
        ax_bot.set_ylabel("Score")
        ax_bot.set_xlabel("Time step (s)")
        comp.finalize()

    return GoldenCaseResult(
        case_id="g11_time_series_anomaly",
        dimension="Time series + anomaly shaded spans + causal cutoff wall",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=150.0,
        expected_height_mm=84.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "time", "y": "sensor_1"}, 1: {"x": "time", "y": "anomaly_score"}},
        invariants={
            "n_gt_spans": len(detect_contiguous_spans(t, gt_mask)),
            "f1": float(metrics["f1"]),
            "causal_boundary": causal_t,
        },
    )


# ---------------------------------------------------------------------------
# g12: 高维相关性发散热力图 + 自适应黑白字
# ---------------------------------------------------------------------------
def g12_highdim_heatmap_diverging() -> GoldenCaseResult:
    rng = np.random.default_rng(112)
    labels = ["F1", "F2", "F3", "F4", "F5", "F6"]
    latent = rng.normal(0.0, 1.0, size=(200, 3))
    W = np.array([
        [0.9, 0.1, 0.0],
        [0.8, -0.3, 0.1],
        [-0.85, 0.2, 0.1],
        [0.1, 0.9, -0.2],
        [0.0, -0.8, 0.4],
        [0.2, 0.1, 0.92],
    ])
    X = latent @ W.T + rng.normal(0.0, 0.25, size=(200, 6))
    corr = np.corrcoef(X, rowvar=False)

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=125.0,
            height_mm=105.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("hm")
        comp.add_layer(
            "hm",
            Heatmap(
                matrix=corr,
                mode="correlation",
                lower_triangle=True,
                xlabels=labels,
                ylabels=labels,
                cmap="vik",
                annotate=True,
                annot_fontsize=7.2,
                colorbar=True,
                cbar_label="Pearson r",
            ),
        )
        comp.configure_panel("hm", title="Feature correlation matrix (synthetic)")
        comp.finalize()

    return GoldenCaseResult(
        case_id="g12_highdim_heatmap_diverging",
        dimension="High-dim diverging correlation heatmap + adaptive black/white text",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=125.0,
        expected_height_mm=105.0,
        captured=cap,
        invariants={
            "diag_ones": bool(np.allclose(np.diag(corr), 1.0)),
            "symmetric": bool(np.allclose(corr, corr.T)),
            "min_corr": float(np.min(corr)),
            "max_corr": float(np.max(corr)),
        },
    )


# ---------------------------------------------------------------------------
# g13: 高偏态非负分布云雨图替代误导柱图
# ---------------------------------------------------------------------------
def g13_high_skew_raincloud() -> GoldenCaseResult:
    rng = np.random.default_rng(113)
    # Heavily right-skewed non-negative synthetic latency (ms) where mean - SD < 0
    g_a = rng.lognormal(mean=1.2, sigma=1.15, size=55)
    g_b = rng.lognormal(mean=1.4, sigma=1.40, size=55)
    g_c = rng.lognormal(mean=0.9, sigma=0.95, size=55)
    df = pd.DataFrame({
        "group": ["Fast"] * 55 + ["Standard"] * 55 + ["Heavy"] * 55,
        "latency_ms": np.concatenate([g_c, g_a, g_b]),
    })
    bar_audit = check_bar_sd_appropriateness(df, value_col="latency_ms", group_col="group", non_negative=True)
    dist_b = analyze_distribution(g_b, non_negative_domain=True)

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=140.0,
            height_mm=82.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("rc")
        comp.add_layer(
            "rc",
            Distribution(
                kind="raincloud",
                data={"Fast": g_c, "Standard": g_a, "Heavy": g_b},
                orientation="h",
                seed=113,
            ),
        )
        comp.configure_panel(
            "rc",
            title="Right-skewed latency raincloud (replaces misleading bar+SD)",
            xlabel="Latency (ms)",
            ylabel="Service tier",
            grid="x",
        )
        comp.finalize()

    return GoldenCaseResult(
        case_id="g13_high_skew_raincloud",
        dimension="High-skew non-negative raincloud replacing misleading bar+SD",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=140.0,
        expected_height_mm=82.0,
        captured=cap,
        invariants={
            "bar_sd_flagged": bool(not bar_audit["appropriate"]),
            "dips_below_zero_detected": bool(dist_b["dips_below_zero"]),
            "skewness_heavy": str(dist_b["skewness_assessment"]),
            "strictly_non_negative": bool(np.min(df["latency_ms"]) >= 0.0),
        },
    )


# ---------------------------------------------------------------------------
# g14: 灰度打印风格 + 线型/点形冗余
# ---------------------------------------------------------------------------
def g14_grayscale_print_safe() -> GoldenCaseResult:
    x = np.linspace(0.0, 10.0, 21)
    y1 = 0.95 - 0.55 * np.exp(-0.35 * x)
    y2 = 0.86 - 0.50 * np.exp(-0.28 * x)
    y3 = 0.76 - 0.45 * np.exp(-0.22 * x)
    df = pd.DataFrame({"step": x, "m1": y1, "m2": y2, "m3": y3})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="grayscale_print",
            width_mm=88.9,
            height_mm=66.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": x, "y": y1, "label": "Method A", "color": "#111827", "linestyle": "-", "marker": "o", "markevery": 4, "lw": 1.4},
                    {"x": x, "y": y2, "label": "Method B", "color": "#4B5563", "linestyle": "--", "marker": "s", "markevery": 4, "lw": 1.25},
                    {"x": x, "y": y3, "label": "Method C", "color": "#7B8794", "linestyle": ":", "marker": "^", "markevery": 4, "lw": 1.25},
                ]
            ),
        )
        comp.configure_panel(
            "main",
            title="Monochrome print-safe curves",
            xlabel="Iteration",
            ylabel="Score",
            ylim=(0.25, 1.05),
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=3)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g14_grayscale_print_safe",
        dimension="Grayscale print style + redundant linestyle & marker encoding",
        fig=comp.fig,
        composer=comp,
        venue="grayscale_print",
        expected_width_mm=88.9,
        expected_height_mm=66.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "step", "y": "m1"}, 1: {"x": "step", "y": "m2"}, 2: {"x": "step", "y": "m3"}},
        invariants={"distinct_linestyles": 3, "distinct_markers": 3},
        check_grayscale=True,
    )


# ---------------------------------------------------------------------------
# g15: Okabe-Ito 色觉无障碍 + 纯 NumPy Machado CVD 验证
# ---------------------------------------------------------------------------
def g15_cvd_okabe_ito() -> GoldenCaseResult:
    okabe = get_palette("okabe_ito", kind="categorical")
    x = np.linspace(1.0, 20.0, 20)
    y0 = 0.50 + 0.021 * x
    y1 = 0.45 + 0.019 * x
    y2 = 0.40 + 0.017 * x
    y3 = 0.35 + 0.014 * x
    df = pd.DataFrame({"x": x, "c0": y0, "c1": y1, "c2": y2, "c3": y3})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="colorblind_friendly",
            width_mm=140.0,
            height_mm=82.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": x, "y": y0, "label": "Blue (Okabe)", "color": okabe[0], "linestyle": "-", "marker": "o", "markevery": 4},
                    {"x": x, "y": y1, "label": "Vermilion", "color": okabe[1], "linestyle": "--", "marker": "s", "markevery": 4},
                    {"x": x, "y": y2, "label": "Bluish Green", "color": okabe[2], "linestyle": "-.", "marker": "^", "markevery": 4},
                    {"x": x, "y": y3, "label": "Reddish Purple", "color": okabe[3], "linestyle": ":", "marker": "D", "markevery": 4},
                ]
            ),
        )
        comp.configure_panel(
            "main",
            title="Okabe-Ito CVD-safe encoding (Machado 2009 verified)",
            xlabel="Budget",
            ylabel="Performance",
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=4)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g15_cvd_okabe_ito",
        dimension="Okabe-Ito CVD-safe palette + pure-NumPy Machado 2009 verification",
        fig=comp.fig,
        composer=comp,
        venue="colorblind_friendly",
        expected_width_mm=140.0,
        expected_height_mm=82.0,
        captured=cap,
        csv_df=df,
        csv_mapping={
            0: {"x": "x", "y": "c0"},
            1: {"x": "x", "y": "c1"},
            2: {"x": "x", "y": "c2"},
            3: {"x": "x", "y": "c3"},
        },
        invariants={"palette_size": len(okabe)},
        check_cvd=True,
    )


# ---------------------------------------------------------------------------
# g16: Type 42 TrueType PDF 矢量导出 + 0 Type 3 验证
# ---------------------------------------------------------------------------
def g16_pdf_vector_type42() -> GoldenCaseResult:
    x = np.linspace(0.0, 2.0 * np.pi, 60)
    y = np.sin(x) * np.exp(-0.15 * x)
    df = pd.DataFrame({"x": x, "y": y})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="nature_inspired",
            width_mm=120.0,
            height_mm=72.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer("main", Line(x=x, y=y, color="#0072B2", lw=1.5, label="Vector waveform"))
        comp.configure_panel(
            "main",
            title="Type 42 TrueType vector PDF verification",
            xlabel="Phase (rad)",
            ylabel="Amplitude",
            grid="y",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=1)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g16_pdf_vector_type42",
        dimension="Type 42 TrueType PDF vector export + 0 Type-3 font verification",
        fig=comp.fig,
        composer=comp,
        venue="nature_inspired",
        expected_width_mm=120.0,
        expected_height_mm=72.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "x", "y": "y"}},
        invariants={"pdf_fonttype": int(matplotlib.rcParams["pdf.fonttype"])},
        check_pdf=True,
    )


# ---------------------------------------------------------------------------
# g17: 双轨可编辑 SVG fonttype=none 与轮廓化 SVG fonttype=path 验证
# ---------------------------------------------------------------------------
def g17_svg_editable_vs_outlined() -> GoldenCaseResult:
    cats = ["Alpha", "Beta", "Gamma", "Delta"]
    vals = np.array([42.0, 58.5, 71.2, 64.0])
    df = pd.DataFrame({"category": cats, "value": vals})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=130.0,
            height_mm=74.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Bar(
                categories=cats,
                values=vals,
                orientation="h",
                color="#09699E",
                enforce_zero_baseline=True,
                value_labels=True,
                value_fmt="{:.1f}",
            ),
        )
        comp.configure_panel(
            "main",
            title="Dual-track SVG (editable text vs. outlined paths)",
            xlabel="Metric (%)",
            xlim=(0.0, 86.0),
            grid="x",
        )
        comp.finalize()

    return GoldenCaseResult(
        case_id="g17_svg_editable_vs_outlined",
        dimension="Dual-track SVG editable (fonttype=none) vs outlined (fonttype=path)",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=130.0,
        expected_height_mm=74.0,
        captured=cap,
        csv_df=df,
        csv_mapping={1: {"x": "value"}},
        invariants={"sum_values": float(np.sum(vals))},
        dual_track_svg=True,
    )


# ---------------------------------------------------------------------------
# g18: 卡尔曼 2D 轨迹 1:1 比例 + 95% 误差椭圆
# ---------------------------------------------------------------------------
def g18_kalman_trajectory_ellipse() -> GoldenCaseResult:
    rng = np.random.default_rng(118)
    theta = np.linspace(0.0, np.pi * 1.15, 65)
    tx = 12.0 * np.cos(theta)
    ty = 12.0 * np.sin(theta)
    obs_x = tx + rng.normal(0.0, 0.75, size=theta.size)
    obs_y = ty + rng.normal(0.0, 0.75, size=theta.size)
    ekf_x = tx + rng.normal(0.0, 0.25, size=theta.size)
    ekf_y = ty + rng.normal(0.0, 0.25, size=theta.size)
    ukf_x = tx + rng.normal(0.0, 0.16, size=theta.size)
    ukf_y = ty + rng.normal(0.0, 0.16, size=theta.size)
    cov_sample = np.array([[0.85, 0.28], [0.28, 0.45]])

    df = pd.DataFrame({"tx": tx, "ty": ty, "ekf_x": ekf_x, "ekf_y": ekf_y, "ukf_x": ukf_x, "ukf_y": ukf_y})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="ieee_inspired",
            width_mm=130.0,
            height_mm=96.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("traj")
        comp.add_layer(
            "traj",
            Trajectory(
                truth_x=tx,
                truth_y=ty,
                obs_x=obs_x,
                obs_y=obs_y,
                estimates={
                    "EKF": {"x": ekf_x, "y": ekf_y, "semantic": "EKF"},
                    "UKF": {"x": ukf_x, "y": ukf_y, "semantic": "UKF"},
                },
                equal_aspect=True,
                show_direction=True,
                n_arrows=2,
            ),
        )
        ell_info = plot_error_ellipse(
            comp.ax("traj"),
            mean_xy=(float(ukf_x[32]), float(ukf_y[32])),
            cov_2x2=cov_sample,
            confidence=0.95,
            edgecolor="#1B8A6B",
            facecolor="#1B8A6B",
            label="95% χ² ellipse",
        )
        comp.configure_panel(
            "traj",
            title="2D Kalman trajectory (1:1 aspect) + 95% ellipse",
            xlabel="East position x (m)",
            ylabel="North position y (m)",
            grid="both",
        )
        comp.add_unified_legend(loc="outside upper center", ncol=3)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g18_kalman_trajectory_ellipse",
        dimension="Kalman 2D trajectory 1:1 equal aspect + exact 95% chi2 error ellipse",
        fig=comp.fig,
        composer=comp,
        venue="ieee_inspired",
        expected_width_mm=130.0,
        expected_height_mm=96.0,
        captured=cap,
        csv_df=df,
        invariants={
            "aspect_equal": comp.ax("traj").get_aspect() in (1.0, "equal"),
            "chi2_radius_95": float(ell_info["chi2_radius"]),
            "semi_major_gt_minor": bool(ell_info["semi_major"] > ell_info["semi_minor"]),
        },
    )


# ---------------------------------------------------------------------------
# g19: 卡尔曼 NEES/NIS 与精确卡方置信界
# ---------------------------------------------------------------------------
def g19_kalman_nees_bounds() -> GoldenCaseResult:
    rng = np.random.default_rng(119)
    dim = 4
    n_runs = 20
    t = np.arange(0, 60, dtype=float)
    # Consistent filter: averaged chi2(df = n_runs * dim) / n_runs
    nees_ukf = rng.chisquare(df=n_runs * dim, size=t.size) / float(n_runs)
    # Slightly optimistic EKF
    nees_ekf = 1.28 * (rng.chisquare(df=n_runs * dim, size=t.size) / float(n_runs))
    bounds = chi2_consistency_bounds(dim=dim, n_runs=n_runs, confidence=0.95)
    df = pd.DataFrame({"step": t, "nees_ukf": nees_ukf, "nees_ekf": nees_ekf})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="ieee_inspired",
            width_mm=145.0,
            height_mm=80.0,
            cjk=False,
            grid=(1, 1),
        )
        ax = comp.add_panel("nees").ax("nees")
        res = plot_nees_nis(
            ax,
            time=t,
            series_map={"UKF": nees_ukf, "EKF": nees_ekf},
            dim=dim,
            n_runs=n_runs,
            confidence=0.95,
            metric="NEES",
            show_annotation=True,
            use_chinese=False,
        )
        ax.set_title("Averaged NEES with exact χ² 95% consistency bounds (synthetic)")
        ax.set_xlabel("Time step k")
        ax.set_ylabel("Averaged NEES")
        ax.set_ylim(1.5, float(np.max(nees_ekf)) * 1.32)
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g19_kalman_nees_bounds",
        dimension="Kalman NEES/NIS with exact scipy.stats.chi2 confidence bounds",
        fig=comp.fig,
        composer=comp,
        venue="ieee_inspired",
        expected_width_mm=145.0,
        expected_height_mm=80.0,
        captured=cap,
        csv_df=df,
        invariants={
            "df": float(bounds["df"]),
            "lower": float(bounds["lower"]),
            "upper": float(bounds["upper"]),
            "ukf_in_bound_pct": float(res["in_bound_pct"]["UKF"]),
        },
    )


# ---------------------------------------------------------------------------
# g20: 联邦学习通信轮次多种子 95% CI 收敛
# ---------------------------------------------------------------------------
def g20_federated_convergence_ci() -> GoldenCaseResult:
    rng = np.random.default_rng(120)
    rounds = np.arange(0, 55, 5, dtype=float)
    n_seeds = 6
    rows: list[dict[str, Any]] = []
    method_specs = [
        ("SCAFFOLD", 84.0, 52.0, 15.0),
        ("MOON", 81.5, 51.0, 18.0),
        ("FedProx", 78.0, 50.0, 21.0),
        ("FedAvg", 73.5, 50.0, 25.0),
    ]
    for name, asym, drop, tau in method_specs:
        base_curve = asym - drop * np.exp(-rounds / tau)
        seed_mat = base_curve[None, :] + rng.normal(0.0, 1.4, size=(n_seeds, rounds.size))
        center, lo, hi = summarize_seeds(seed_mat, mode="ci95", n_resamples=400, seed=120)
        sd_arr = np.std(seed_mat, axis=0, ddof=1)
        for r_v, m_v, s_v, l_v, h_v in zip(rounds, center, sd_arr, lo, hi):
            rows.append({
                "method": name,
                "round": float(r_v),
                "n_seeds": n_seeds,
                "mean": float(m_v),
                "sd": float(s_v),
                "ci_low": float(l_v),
                "ci_high": float(h_v),
            })
    conv_df = pd.DataFrame(rows)
    client_accs = {
        "SCAFFOLD": np.clip(rng.normal(82.0, 4.2, size=30), 55.0, 96.0),
        "MOON": np.clip(rng.normal(79.5, 5.0, size=30), 52.0, 95.0),
        "FedProx": np.clip(rng.normal(76.0, 6.2, size=30), 48.0, 94.0),
        "FedAvg": np.clip(rng.normal(71.0, 8.5, size=30), 40.0, 92.0),
    }

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="neurips_inspired",
            width_mm=160.0,
            height_mm=78.0,
            cjk=False,
            grid=(1, 2),
            width_ratios=[1.2, 1.0],
        )
        ax_l = comp.add_panel("conv").ax("conv")
        ax_r = comp.add_panel("fair").ax("fair")
        fl_res = plot_fl_convergence_with_fairness(
            ax_conv=ax_l,
            ax_fair=ax_r,
            conv_summary=conv_df,
            client_accs=client_accs,
            participation_rate=0.20,
            band="ci",
            use_chinese=False,
        )
        ax_l.set_title("Multi-seed FL convergence (95% CI)")
        ax_l.set_xlabel("Communication round")
        ax_l.set_ylabel("Test accuracy (%)")
        ax_r.set_title("Client fairness (P10/Med/P90)")
        ax_r.set_ylabel("Client accuracy (%)")
        comp.add_panel_labels(style="lowercase_bold", x=-0.12, y=1.06)
        comp.add_unified_legend(loc="outside upper center", ncol=4, panels=["conv"])
        comp.finalize()

    return GoldenCaseResult(
        case_id="g20_federated_convergence_ci",
        dimension="Federated learning multi-seed 95% CI convergence + client fairness",
        fig=comp.fig,
        composer=comp,
        venue="neurips_inspired",
        expected_width_mm=160.0,
        expected_height_mm=78.0,
        captured=cap,
        csv_df=conv_df,
        invariants={
            "n_methods": len(method_specs),
            "scaffold_jain": float(compute_jains_fairness(client_accs["SCAFFOLD"])),
            "fedavg_worst10": float(worst_k_percent_mean(client_accs["FedAvg"], 0.10)),
            "scaffold_beats_fedavg": bool(
                fl_res["convergence"]["SCAFFOLD"]["final_mean"]
                > fl_res["convergence"]["FedAvg"]["final_mean"]
            ),
        },
    )


# ---------------------------------------------------------------------------
# g21: 主图 + 局部放大 Inset 原语
# ---------------------------------------------------------------------------
def g21_inset_zoom_curve() -> GoldenCaseResult:
    x = np.linspace(0.0, 100.0, 101)
    y_a = 0.08 + 0.85 * np.exp(-x / 18.0) + 0.012 * np.sin(x / 3.0)
    y_b = 0.105 + 0.85 * np.exp(-x / 19.0) + 0.010 * np.cos(x / 3.0)
    df = pd.DataFrame({"iter": x, "err_a": y_a, "err_b": y_b})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=140.0,
            height_mm=84.0,
            cjk=False,
            grid=(1, 1),
        )
        comp.add_panel("main")
        comp.add_layer(
            "main",
            Line(
                series=[
                    {"x": x, "y": y_a, "label": "Proposed", "color": "#09699E", "lw": 1.5},
                    {"x": x, "y": y_b, "label": "Baseline", "color": "#C85A17", "linestyle": "--", "lw": 1.35},
                ]
            ),
        )
        comp.configure_panel(
            "main",
            title="Convergence curve with steady-state zoom inset (synthetic)",
            xlabel="Iteration",
            ylabel="Residual error",
            xlim=(0.0, 100.0),
            ylim=(0.0, 1.05),
            grid="y",
        )
        comp.add_inset(
            "main",
            bounds=[0.46, 0.32, 0.46, 0.44],
            xlim=(68.0, 98.0),
            ylim=(0.06, 0.155),
            replay_parent=True,
            indicate_zoom=True,
            nbins=3,
            tick_fontsize=6.6,
        )
        comp.add_unified_legend(loc="outside upper center", ncol=2)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g21_inset_zoom_curve",
        dimension="Main curve + zoomed Inset primitive with dual connectors",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=140.0,
        expected_height_mm=84.0,
        captured=cap,
        csv_df=df,
        csv_mapping={0: {"x": "iter", "y": "err_a"}, 1: {"x": "iter", "y": "err_b"}},
        invariants={"inset_present": len(comp.ax("main").child_axes) >= 1},
    )


# ---------------------------------------------------------------------------
# g22: 固定相机 3D 轨迹 + 2D 平面投影
# ---------------------------------------------------------------------------
def g22_scene3d_with_projection() -> GoldenCaseResult:
    # Deterministic helical / Lorenz-inspired smooth 3D trajectory
    t = np.linspace(0.0, 6.0 * np.pi, 180)
    r = 1.0 + 0.35 * np.sin(t / 3.0)
    x = r * np.cos(t)
    y = r * np.sin(t)
    z = 0.25 * t
    df = pd.DataFrame({"x": x, "y": y, "z": z})

    with capture_plotted_data() as cap:
        comp = FigureComposer(
            venue="academic_default",
            width_mm=172.0,
            height_mm=84.0,
            cjk=False,
            grid=(1, 2),
            width_ratios=[1.15, 1.0],
            wspace=0.42,
            constrained_layout=False,
        )
        comp.fig.subplots_adjust(left=0.06, right=0.96, top=0.86, bottom=0.17)
        comp.add_panel("p3d", projection="3d")
        comp.add_panel("p2d")
        comp.add_layer(
            "p3d",
            Scene3D(
                mode="trajectory",
                x=x,
                y=y,
                z=z,
                elev=24.0,
                azim=-55.0,
                color="#09699E",
                lw=1.35,
                floor_projection=True,
                projection_ax=comp.ax("p2d"),
                projection_plane="xz",
                label="3D orbit",
            ),
        )
        ax3 = comp.ax("p3d")
        ax3.set_title("Fixed-camera 3D trajectory", pad=6)
        ax3.set_xlabel("X", labelpad=4)
        ax3.set_ylabel("Y", labelpad=4)
        ax3.set_zlabel("Z", labelpad=4)
        ax3.set_xticks([-1.0, 0.0, 1.0])
        ax3.set_yticks([-1.0, 0.0, 1.0])
        ax3.set_zticks([0.0, 2.0, 4.0])
        ax3.tick_params(labelsize=6.8, pad=1)

        comp.configure_panel(
            "p2d",
            title="Quantitative 2D X-Z projection",
            xlabel="X (m)",
            ylabel="Z (m)",
            grid="both",
        )
        ax3.text2D(-0.04, 1.04, "a", transform=ax3.transAxes, fontsize=9.5, fontweight="bold")
        comp.add_panel_labels(style="lowercase_bold", exclude=["p3d"], labels=["b"], x=-0.10, y=1.04)
        comp.finalize()

    return GoldenCaseResult(
        case_id="g22_scene3d_with_projection",
        dimension="Fixed-camera 3D trajectory + companion 2D projection",
        fig=comp.fig,
        composer=comp,
        venue="academic_default",
        expected_width_mm=172.0,
        expected_height_mm=84.0,
        captured=cap,
        csv_df=df,
        invariants={
            "n_points": int(t.size),
            "elev": 24.0,
            "azim": -55.0,
            "z_monotonic": bool(np.all(np.diff(z) > 0)),
        },
    )


GOLDEN_CASES: dict[str, Callable[[], GoldenCaseResult]] = {
    "g01_chinese_typography": g01_chinese_typography,
    "g02_english_nature_single": g02_english_nature_single,
    "g03_english_ieee_double": g03_english_ieee_double,
    "g04_acm_inspired_style": g04_acm_inspired_style,
    "g05_math_formulas_greek": g05_math_formulas_greek,
    "g06_error_intervals_forest": g06_error_intervals_forest,
    "g07_crowded_labels_horizontal": g07_crowded_labels_horizontal,
    "g08_multipanel_asymmetric": g08_multipanel_asymmetric,
    "g09_declarative_figurespec": g09_declarative_figurespec,
    "g10_algorithm_schematic_vector": g10_algorithm_schematic_vector,
    "g11_time_series_anomaly": g11_time_series_anomaly,
    "g12_highdim_heatmap_diverging": g12_highdim_heatmap_diverging,
    "g13_high_skew_raincloud": g13_high_skew_raincloud,
    "g14_grayscale_print_safe": g14_grayscale_print_safe,
    "g15_cvd_okabe_ito": g15_cvd_okabe_ito,
    "g16_pdf_vector_type42": g16_pdf_vector_type42,
    "g17_svg_editable_vs_outlined": g17_svg_editable_vs_outlined,
    "g18_kalman_trajectory_ellipse": g18_kalman_trajectory_ellipse,
    "g19_kalman_nees_bounds": g19_kalman_nees_bounds,
    "g20_federated_convergence_ci": g20_federated_convergence_ci,
    "g21_inset_zoom_curve": g21_inset_zoom_curve,
    "g22_scene3d_with_projection": g22_scene3d_with_projection,
}


def list_golden_case_ids() -> list[str]:
    return list(GOLDEN_CASES.keys())


def build_golden_case(case_id: str) -> GoldenCaseResult:
    if case_id not in GOLDEN_CASES:
        raise KeyError(f"Unknown golden case {case_id!r}. Available: {list(GOLDEN_CASES)}")
    return GOLDEN_CASES[case_id]()
