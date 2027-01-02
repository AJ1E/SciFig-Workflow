"""OpenSciFig 4.0 reproducible 12-class benchmark, 9 failure traps, high-density control, and Before/After suite.

All datasets are 100% deterministic synthetic public benchmarks (seed=42).
Usage:
    python tools/benchmark_v4.py --out out/benchmark_v4 --word --latex
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from scifig_workflow import (
    audit_accessibility,
    audit_figure,
    audit_science,
    init_plan,
    inspect_density,
    prepare_blind_review,
    render_schematic,
    render_three_line_table,
    route_content,
    run_pipeline,
    simulate_cvd_and_grayscale,
)
from scifig_workflow.visual_system import series_encoding


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def _build_12_class_benchmarks(out_dir: Path, dpi: int = 180) -> dict:
    rng = np.random.default_rng(42)
    bdir = out_dir / "bench_12_classes"
    bdir.mkdir(parents=True, exist_ok=True)
    results = {}

    # 1. Multi-algorithm convergence curves (with replicate seeds -> error_band)
    rows = []
    for method, base, rate in [("SR-ActiveSet", 1.0, 0.34), ("Primal-IPM", 1.0, 0.25), ("ADMM", 1.0, 0.14), ("Proj-Grad", 1.0, 0.08)]:
        for seed in range(6):
            for it in [0, 5, 10, 15, 20, 25, 30, 40, 50]:
                val = max(1e-6, base * np.exp(-rate * it) * (1.0 + 0.12 * rng.standard_normal()) + (2e-5 if method == "ADMM" else 1e-6))
                rows.append({"iteration": it, "residual": f"{val:.6g}", "method": method, "seed": seed})
    c1 = _write_csv(bdir / "01_convergence.csv", ["iteration", "residual", "method", "seed"], rows)
    r1 = run_pipeline(
        c1, x="iteration", y="residual", group="method", kind="error_band", stat="sd", log_y=True,
        xlabel="Iteration", ylabel="KKT Residual (log scale)", title="Convergence Across 6 Independent Seeds",
        theme="math_theory", width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "01_convergence",
        caption="Mean ± 1 SD KKT residual over 6 random initializations on synthetic ill-conditioned QPs.",
    )
    results["01_convergence"] = {"kind": r1["kind"], "density_tier": r1["density"]["tier"], "density_score": r1["density"]["complexity_score"], "veto": r1["veto"]}

    # 2. Multi-algorithm error distribution (box + raw points)
    rows = []
    for method, mu, sig in [("Method-A", 0.42, 0.08), ("Method-B", 0.68, 0.15), ("Method-C", 0.91, 0.22), ("Method-D", 1.15, 0.18)]:
        for i in range(24):
            val = max(0.05, rng.normal(mu, sig))
            rows.append({"method": method, "rmse": f"{val:.4f}", "instance": f"P{i + 1:02d}"})
    c2 = _write_csv(bdir / "02_error_dist.csv", ["method", "rmse", "instance"], rows)
    r2 = run_pipeline(
        c2, x="method", y="rmse", kind="box", xlabel="Solver", ylabel="Tracking RMSE (mm)",
        title="Tracking Error Distribution (n = 24 instances)", theme="nature_stat",
        width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "02_error_dist",
    )
    results["02_error_dist"] = {"kind": r2["kind"], "density_tier": r2["density"]["tier"], "density_score": r2["density"]["complexity_score"], "veto": r2["veto"]}

    # 3. Confidence intervals & success rate comparison (forest)
    rows = [
        {"benchmark": "Linear-LowCond (n=50)", "success_pct": "98.0", "ci_low": "92.0", "ci_high": "99.7"},
        {"benchmark": "Linear-IllCond (n=50)", "success_pct": "94.0", "ci_low": "85.5", "ci_high": "98.1"},
        {"benchmark": "Nonlin-ShortH (n=50)", "success_pct": "96.0", "ci_low": "88.0", "ci_high": "99.0"},
        {"benchmark": "Nonlin-LongH (n=50)", "success_pct": "88.0", "ci_low": "76.5", "ci_high": "94.6"},
        {"benchmark": "Disturbed-Step (n=50)", "success_pct": "90.0", "ci_low": "79.0", "ci_high": "95.8"},
    ]
    c3 = _write_csv(bdir / "03_ci_success.csv", ["benchmark", "success_pct", "ci_low", "ci_high"], rows)
    r3 = run_pipeline(
        c3, x="benchmark", y="success_pct", low="ci_low", high="ci_high", kind="forest", baseline="90",
        xlabel="Benchmark Regime", ylabel="Solve Success Rate (% with 95% Wilson CI)",
        theme="ieee_tech", width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "03_ci_success",
    )
    results["03_ci_success"] = {"kind": r3["kind"], "density_tier": r3["density"]["tier"], "density_score": r3["density"]["complexity_score"], "veto": r3["veto"]}

    # 4. Large-scale 10-algorithm comparison (Cleveland dot sorted)
    rows = [
        {"algorithm": f"Solver-{name}", "time_ms": f"{t:.2f}", "lo": f"{t * 0.9:.2f}", "hi": f"{t * 1.12:.2f}"}
        for name, t in [
            ("SR-Dual", 1.18), ("Cholesky-AS", 1.54), ("OSQP-v1", 2.05), ("Clarabel", 2.31),
            ("HPIPM", 1.42), ("qpOASES", 2.86), ("ECOS", 3.40), ("SCS-Direct", 5.12),
            ("ADMM-Std", 4.65), ("ProxQP", 1.79),
        ]
    ]
    c4 = _write_csv(bdir / "04_many_algos.csv", ["algorithm", "time_ms", "lo", "hi"], rows)
    r4 = run_pipeline(
        c4, x="algorithm", y="time_ms", low="lo", high="hi", kind="cleveland_dot", sort_by="asc",
        xlabel="Algorithm", ylabel="Median Solve Time (ms, IQR)", title="10-Solver Ranked Solve Time",
        theme="ml_conference", width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "04_many_algos",
    )
    results["04_many_algos"] = {"kind": r4["kind"], "density_tier": r4["density"]["tier"], "density_score": r4["density"]["complexity_score"], "veto": r4["veto"]}

    # 5. Multi-condition performance small multiples (2x3 facet)
    rows = []
    for cond, scale in [("Low-Noise / N=10", 1.0), ("Low-Noise / N=30", 1.8), ("Low-Noise / N=60", 3.1),
                        ("High-Noise / N=10", 1.3), ("High-Noise / N=30", 2.4), ("High-Noise / N=60", 4.2)]:
        for method, mult in [("Proposed", 1.0), ("Baseline-A", 1.55), ("Baseline-B", 2.10)]:
            for load in [20, 40, 60, 80, 100]:
                lat = scale * mult * (0.4 + 0.012 * load + 0.00018 * load * load)
                rows.append({"load": load, "latency_ms": f"{lat:.3f}", "method": method, "condition": cond})
    c5 = _write_csv(bdir / "05_multi_cond_facet.csv", ["load", "latency_ms", "method", "condition"], rows)
    r5 = run_pipeline(
        c5, x="load", y="latency_ms", group="method", facet="condition", kind="multi_panel",
        xlabel="Load (req/s)", ylabel="P95 Latency (ms)", title="Latency Scaling Across 6 Conditions",
        theme="systems_eval", width_mm=178.0, dpi=dpi, mode="standard", out=bdir / "05_multi_cond_facet",
    )
    results["05_multi_cond_facet"] = {"kind": r5["kind"], "density_tier": r5["density"]["tier"], "density_score": r5["density"]["complexity_score"], "veto": r5["veto"]}

    # 6. Parameter sensitivity 2D heatmap
    rows = []
    for reg in ["1e-6", "1e-5", "1e-4", "1e-3", "1e-2"]:
        for rho in ["0.1", "0.5", "1.0", "2.0", "5.0"]:
            score = 92.0 - 4.0 * abs(np.log10(float(reg)) + 4.0) - 2.2 * abs(np.log10(float(rho)))
            rows.append({"reg": reg, "rho": rho, "accuracy_pct": f"{score:.1f}"})
    c6 = _write_csv(bdir / "06_param_heatmap.csv", ["reg", "rho", "accuracy_pct"], rows)
    r6 = run_pipeline(
        c6, x="rho", y="reg", z="accuracy_pct", kind="sensitivity",
        xlabel="Penalty Parameter rho", ylabel="Regularization eps", zlabel="Accuracy (%)",
        title="2D Hyperparameter Sensitivity Surface", theme="ml_conference",
        width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "06_param_heatmap",
    )
    results["06_param_heatmap"] = {"kind": r6["kind"], "density_tier": r6["density"]["tier"], "density_score": r6["density"]["complexity_score"], "veto": r6["veto"]}

    # 7. Accuracy vs compute-time Pareto frontier
    rows = [
        {"model": "Tiny-A", "time_ms": "1.1", "acc_pct": "84.2"},
        {"model": "Fast-B", "time_ms": "2.3", "acc_pct": "89.6"},
        {"model": "Ours-S", "time_ms": "3.4", "acc_pct": "93.4"},
        {"model": "Ours-L", "time_ms": "6.1", "acc_pct": "95.8"},
        {"model": "Dense-X", "time_ms": "5.2", "acc_pct": "91.0"},
        {"model": "Legacy-Y", "time_ms": "7.5", "acc_pct": "92.2"},
        {"model": "Heavy-Z", "time_ms": "10.8", "acc_pct": "96.4"},
    ]
    c7 = _write_csv(bdir / "07_pareto_tradeoff.csv", ["model", "time_ms", "acc_pct"], rows)
    r7 = run_pipeline(
        c7, x="time_ms", y="acc_pct", group="model", kind="tradeoff",
        xlabel="Inference Latency (ms)", ylabel="Top-1 Accuracy (%)",
        title="Accuracy-Latency Pareto Frontier", theme="ml_conference",
        width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "07_pareto_tradeoff",
    )
    results["07_pareto_tradeoff"] = {"kind": r7["kind"], "density_tier": r7["density"]["tier"], "density_score": r7["density"]["complexity_score"], "veto": r7["veto"]}

    # 8. Ablation study
    rows = [
        {"variant": "Full Model", "score": "94.2", "lo": "93.7", "hi": "94.7"},
        {"variant": "w/o Preconditioning", "score": "91.4", "lo": "90.6", "hi": "92.2"},
        {"variant": "w/o QR Update", "score": "88.9", "lo": "87.8", "hi": "90.0"},
        {"variant": "w/o Warm Start", "score": "92.6", "lo": "92.0", "hi": "93.2"},
        {"variant": "w/o Adaptive Step", "score": "90.1", "lo": "89.3", "hi": "90.9"},
    ]
    c8 = _write_csv(bdir / "08_ablation.csv", ["variant", "score", "lo", "hi"], rows)
    r8 = run_pipeline(
        c8, x="variant", y="score", low="lo", high="hi", kind="ablation", baseline="Full Model", sort_by="asc",
        xlabel="Variant", ylabel="Delta Score vs Full Model (pp)", title="Component Ablation Study",
        theme="ml_conference", width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "08_ablation",
    )
    results["08_ablation"] = {"kind": r8["kind"], "density_tier": r8["density"]["tier"], "density_score": r8["density"]["complexity_score"], "veto": r8["veto"]}

    # 9. Neural network architecture schematic
    r9 = render_schematic(
        "neural_arch",
        {
            "title": "Alternating-Attention Encoder-Decoder Architecture",
            "nodes": [
                {"id": "in", "label": "Input Tokens\n(B, N, D)", "trainable": False},
                {"id": "frame", "label": "Frame Attn\n(Local)", "trainable": True},
                {"id": "global", "label": "Global Attn\n(Cross-View)", "trainable": True},
                {"id": "head", "label": "Prediction Head\n(MLP)", "trainable": True},
            ],
            "edges": [{"source": "in", "target": "frame"}, {"source": "frame", "target": "global"}, {"source": "global", "target": "head"}],
            "skip_connections": [{"source": "in", "target": "global", "label": "Residual"}],
            "repeat_groups": [{"nodes": ["frame", "global"], "label": "x L blocks"}],
        },
        width_mm=146.5, theme="ml_conference", out_dir=bdir / "09_neural_arch",
    )
    results["09_neural_arch"] = {"kind": "neural_arch", "files": sorted(r9.get("files", {}).keys()), "issues": len(audit_figure(r9["fig"]))}

    # 10. Control system block diagram
    r10 = render_schematic(
        "control_block",
        {
            "title": "Closed-Loop Predictive Control Architecture",
            "nodes": [
                {"id": "ref", "label": "$r(k)$", "kind": "signal"},
                {"id": "sum", "label": "+", "kind": "sum", "signs": ["+", "-"]},
                {"id": "ctrl", "label": "MPC Solver\n$\\min J(x, u)$", "kind": "block"},
                {"id": "plant", "label": "Plant Dynamics\n$x(k+1)=Ax+Bu$", "kind": "block"},
                {"id": "obs", "label": "State Estimator", "kind": "feedback"},
            ],
            "edges": [
                {"source": "ref", "target": "sum", "label": "Ref"},
                {"source": "sum", "target": "ctrl", "label": "$e(k)$"},
                {"source": "ctrl", "target": "plant", "label": "$u^*(k)$"},
                {"source": "plant", "target": "obs", "label": "$y(k)$"},
                {"source": "obs", "target": "sum", "label": "$\\hat{x}(k)$", "feedback": True},
            ],
        },
        width_mm=146.5, theme="ieee_tech", out_dir=bdir / "10_control_flow",
    )
    results["10_control_flow"] = {"kind": "control_block", "files": sorted(r10.get("files", {}).keys()), "issues": len(audit_figure(r10["fig"]))}

    # 11. Mathematical theory & numerical stability curve
    rows = []
    for n_h in [5, 10, 15, 20, 30, 40, 50, 60]:
        rows.append({"horizon": n_h, "cond_num": f"{1.2e2 * (1.28 ** n_h):.4e}", "formulation": "Dense-Hessian"})
        rows.append({"horizon": n_h, "cond_num": f"{4.5e1 * (n_h ** 1.35):.4e}", "formulation": "Sparse-Banded"})
        rows.append({"horizon": n_h, "cond_num": f"{1.8e1 * (n_h ** 0.72):.4e}", "formulation": "Square-Root QR"})
    c11 = _write_csv(bdir / "11_math_stability.csv", ["horizon", "cond_num", "formulation"], rows)
    r11 = run_pipeline(
        c11, x="horizon", y="cond_num", group="formulation", kind="line", log_y=True,
        xlabel="Prediction Horizon N", ylabel="Condition Number kappa(H)",
        title="Spectral Conditioning vs Horizon", theme="math_theory",
        width_mm=146.5, dpi=dpi, mode="standard", out=bdir / "11_math_stability",
    )
    results["11_math_stability"] = {"kind": r11["kind"], "density_tier": r11["density"]["tier"], "density_score": r11["density"]["complexity_score"], "veto": r11["veto"]}

    # 12. Publication three-line table + visual combination
    r12 = render_three_line_table(
        headers=["Solver", "Median Time (ms)", "P99 Time (ms)", "Success Rate (n=50)", "Max Residual"],
        rows=[
            ["SR-Dual (Ours)", "1.18", "1.94", "100.0% (50/50)", "2.1e-8"],
            ["HPIPM", "1.42", "2.65", "98.0% (49/50)", "4.8e-8"],
            ["OSQP", "2.05", "6.40", "92.0% (46/50)", "3.5e-6"],
            ["Primal-IPM", "2.31", "4.10", "96.0% (48/50)", "1.2e-7"],
        ],
        title="Table 1. Quantitative Solver Performance Summary (Synthetic Benchmark, n = 50)",
        footnotes=["All solvers evaluated on identical tolerance 1e-6 and end-to-end timing scope."],
        width_mm=146.5, out_dir=bdir / "12_table_combo",
    )
    results["12_table_combo"] = {"kind": "three_line_table", "files": sorted(r12.get("files", {}).keys()), "has_booktabs": "\\toprule" in r12["latex_booktabs"]}
    return results


def _build_failure_and_high_density_suite(out_dir: Path) -> dict:
    fdir = out_dir / "failure_and_positive_controls"
    fdir.mkdir(parents=True, exist_ok=True)
    report = {"failure_traps": {}, "positive_high_density": {}}

    # F01: 12 abbreviated series crammed into 1 axes
    fig1 = Figure(figsize=(5.5, 3.2), dpi=120, layout="constrained")
    FigureCanvasAgg(fig1)
    ax1 = fig1.subplots()
    xs = np.linspace(0, 10, 20)
    abbrevs = ["SRD", "IPM", "ADMM", "OSQP", "SQP", "QPO", "HPIP", "ECOS", "SCS", "PRXQ", "ALM", "LBFG"]
    for i, ab in enumerate(abbrevs):
        ax1.plot(xs, np.exp(-0.15 * xs) + 0.08 * i, label=ab)
    ax1.legend(ncol=4, fontsize=6.5)
    d1 = inspect_density(fig1, width_mm=146.5, profile="chinese_a4_146_5")
    report["failure_traps"]["F01_crowded_abbrevs"] = {
        "detected": d1["tier"] in ("overloaded", "severe") or len(d1["findings"]) > 0,
        "tier": d1["tier"], "score": d1["complexity_score"], "findings": [f["code"] for f in d1["findings"]],
    }

    # F02: Multiple unrelated claims/experiments jammed into 1 figure
    plan2 = init_plan(question="Compare solver speed, thermal profile, and memory fragmentation")
    plan2["main_claim"]["secondary_claims"] = [
        {"id": "c2", "text": "CPU thermal throttling curve", "relation": "independent"},
        {"id": "c3", "text": "Heap allocation fragmentation", "relation": "independent"},
    ]
    r2 = route_content(plan2)
    report["failure_traps"]["F02_unrelated_combo"] = {
        "detected": r2["layout_decision"] == "split_figures",
        "decision": r2["layout_decision"], "independent_claims": r2["independent_claim_count"],
    }

    # F03: Text bloat + repeated legends
    fig3 = Figure(figsize=(6.0, 3.0), dpi=120, layout="constrained")
    FigureCanvasAgg(fig3)
    a1, a2 = fig3.subplots(1, 2)
    for ax in (a1, a2):
        ax.plot([1, 2, 3], [1, 2, 3], label="Method Alpha")
        ax.plot([1, 2, 3], [3, 2, 1], label="Method Beta")
        ax.legend()
        ax.text(1.5, 2.2, "Detailed note: run with tolerance 1e-8 and warm start enabled across 50 seeds", fontsize=7)
    d3 = inspect_density(fig3, width_mm=146.5)
    report["failure_traps"]["F03_text_legend_bloat"] = {
        "detected": d3["repeated_legend_count"] >= 1 and len(d3["findings"]) > 0,
        "repeated_legends": d3["repeated_legend_count"], "findings": [f["code"] for f in d3["findings"]],
    }

    # F04: Unequal undisclosed denominators
    s4 = audit_science(stats_meta={"rates": [
        {"group": "SolverA", "successes": 9, "denominator": 10, "reported_pct": 90.0},
        {"group": "SolverB", "successes": 90, "denominator": 100, "reported_pct": 90.0},
    ]})
    c4 = next(c for c in s4["checks"] if c["id"] == "S03_denominator_consistency")
    report["failure_traps"]["F04_unequal_denom"] = {"detected": c4["status"] in ("warning", "fail"), "status": c4["status"], "message": c4["message"]}

    # F05: Kernel vs end-to-end timing mismatch
    s5 = audit_science(stats_meta={"timings": {
        "Ours": {"scope": "kernel", "hardware": "CPU-A"},
        "Baseline": {"scope": "end_to_end", "hardware": "CPU-A"},
    }})
    c5 = next(c for c in s5["checks"] if c["id"] == "S08_timing_comparability")
    report["failure_traps"]["F05_mixed_timing"] = {"detected": c5["status"] == "fail" and s5["veto"], "status": c5["status"], "veto": s5["veto"]}

    # F06: Silent failure omission
    fail_csv = _write_csv(fdir / "f06_failures.csv", ["method", "time_ms", "status"], [
        {"method": "Fast", "time_ms": "1.2", "status": "ok"},
        {"method": "Fast", "time_ms": "1.4", "status": "ok"},
        {"method": "Fast", "time_ms": "", "status": "failed"},
        {"method": "Fast", "time_ms": "", "status": "timeout"},
    ])
    s6 = audit_science(data_path=fail_csv, stats_meta={"attempted_n": 4, "plotted_n": 2})
    c6 = next(c for c in s6["checks"] if c["id"] == "S07_failure_omission")
    report["failure_traps"]["F06_omitted_failures"] = {"detected": c6["status"] == "fail" and s6["veto"], "status": c6["status"], "veto": s6["veto"]}

    # F07: Grayscale indistinguishable red-green curves
    a7 = audit_accessibility([
        {"label": "A", "color": "#009900", "linestyle": "-", "marker": ""},
        {"label": "B", "color": "#CC3300", "linestyle": "-", "marker": ""},
    ])
    report["failure_traps"]["F07_grayscale_fail"] = {"detected": not a7["passed"], "findings": [f["code"] for f in a7["findings"]]}

    # F08: Wide figure shrunk to single-column -> tiny text < 5 pt
    fig8 = Figure(figsize=(8.0, 4.0), dpi=120, layout="constrained")
    FigureCanvasAgg(fig8)
    ax8 = fig8.subplots()
    ax8.plot([1, 2, 3], [1, 4, 9])
    ax8.set_xlabel("X", fontsize=8)
    d8 = inspect_density(fig8, width_mm=88.9, profile="single_column")
    report["failure_traps"]["F08_shrink_unreadable"] = {
        "detected": d8["effective_font_pt_min"] < 5.0 and any(f["severity"] == "error" for f in d8["findings"]),
        "effective_font_pt_min": d8["effective_font_pt_min"],
    }

    # F09: Internal experiment IDs
    fig9 = Figure(figsize=(5.5, 3.0), dpi=120, layout="constrained")
    FigureCanvasAgg(fig9)
    ax9 = fig9.subplots()
    ax9.plot([1, 2, 3], [1, 2, 3], label="exp_01_run_v3")
    ax9.plot([1, 2, 3], [1, 1.8, 2.5], label="cfg_a2_solver_old_2")
    ax9.legend()
    d9 = inspect_density(fig9, width_mm=146.5)
    report["failure_traps"]["F09_internal_ids"] = {
        "detected": d9["internal_experiment_id_count"] >= 2,
        "ids": d9["internal_experiment_ids"],
    }

    # Positive Control P01: Coherent 3x4 NSDI-style high-density matrix -> ZERO false positives!
    fig_p = Figure(figsize=(7.1, 4.6), dpi=120, layout="constrained")
    FigureCanvasAgg(fig_p)
    axes = fig_p.subplots(3, 4, sharex=True, sharey=True)
    x_grid = np.array([10, 20, 30, 40, 50])
    styles = [series_encoding(i, style="systems_eval") for i in range(4)]
    names = ["Proposed", "Baseline-A", "Baseline-B", "Baseline-C"]
    handles = []
    for r_idx in range(3):
        for c_idx in range(4):
            ax = axes[r_idx, c_idx]
            for j, (nm, st) in enumerate(zip(names, styles)):
                ln, = ax.plot(
                    x_grid, 0.18 + 0.008 * x_grid * (1 + 0.25 * j) * (1 + 0.15 * c_idx) + 0.06 * r_idx,
                    color=st["color"], ls=st["linestyle"], marker=st["marker"], ms=3.5, lw=1.3, label=nm,
                )
                if r_idx == 0 and c_idx == 0:
                    handles.append(ln)
            idx_num = r_idx * 4 + c_idx
            ax.set_title(f"({chr(97 + idx_num)}) Task {r_idx + 1}, Size {c_idx + 1}", fontsize=8.0, loc="left")
            ax.tick_params(labelsize=7.5)
            if r_idx == 2:
                ax.set_xlabel("Rate (req/s)", fontsize=8.0)
            if c_idx == 0:
                ax.set_ylabel("Latency (s)", fontsize=8.0)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
    fig_p.legend(handles, names, loc="outside upper center", ncols=4, frameon=False, fontsize=8.0)
    fig_p.savefig(fdir / "P01_coherent_nsdi_3x4.png", dpi=180)
    dp = inspect_density(fig_p, width_mm=180.3, profile="systems_dense")
    report["positive_high_density"]["P01_coherent_nsdi_3x4"] = {
        "false_positive": len([f for f in dp["findings"] if f["severity"] in ("error", "warning")]) > 0,
        "tier": dp["tier"], "score": dp["complexity_score"],
        "exemptions": dp.get("exemptions_applied", []),
        "findings": dp["findings"],
    }
    return report


def _build_before_after_showcase(out_dir: Path, assets_dir: Path | None, dpi: int = 200,
                                 verify_word: bool = False, verify_latex: bool = False) -> dict:
    sdir = out_dir / "before_after_v4"
    sdir.mkdir(parents=True, exist_ok=True)
    if assets_dir is not None:
        assets_dir.mkdir(parents=True, exist_ok=True)
    showcase = {}

    # ---- Showcase 1: Seeded 50-Trial Synthetic Multi-Solver Benchmark (146.5 mm A4 width) ----
    # Generate explicit trial-level synthetic observations (seed=42, n=50 per solver x horizon)
    # and compute EXACT median, Q25, Q75, and convergence counts from the exported CSV.
    horizons = np.array([10, 20, 30, 40, 50, 60])
    n_trials = 50
    rng = np.random.default_rng(42)
    synth_spec = {
        # name: (base_median_ms_by_horizon, log_sigma, success_prob_by_horizon)
        "SR-Dual (Ours)": ([0.82, 1.45, 2.30, 3.35, 4.60, 6.10], 0.14, [1.00, 1.00, 1.00, 1.00, 1.00, 1.00]),
        "HPIPM":          ([0.95, 1.80, 3.10, 4.90, 7.20, 10.1], 0.18, [1.00, 1.00, 1.00, 1.00, 0.98, 0.96]),
        "OSQP":           ([1.35, 2.90, 5.40, 9.20, 14.5, 21.8], 0.24, [1.00, 1.00, 0.98, 0.94, 0.88, 0.80]),
        "Primal-IPM":     ([1.60, 3.40, 6.10, 10.4, 16.2, 24.5], 0.20, [1.00, 1.00, 1.00, 0.96, 0.92, 0.86]),
        "Cholesky-AS":    ([1.10, 2.35, 4.60, 8.90, np.nan, np.nan], 0.22, [1.00, 1.00, 0.96, 0.84, 0.42, 0.00]),
        "ADMM-Std":       ([2.10, 4.80, 8.90, 15.2, 24.0, 36.5], 0.26, [1.00, 0.98, 0.92, 0.82, 0.70, 0.58]),
        "ECOS":           ([2.60, 5.90, 11.4, 19.8, 31.2, 46.0], 0.23, [1.00, 1.00, 0.94, 0.86, 0.76, 0.64]),
        "ProxQP":         ([1.25, 2.55, 4.45, 7.10, 10.8, 15.4], 0.19, [1.00, 1.00, 1.00, 0.98, 0.94, 0.90]),
    }
    trial_rows: list[dict[str, object]] = []
    solvers_stats: dict[str, dict[str, np.ndarray]] = {}
    for nm, (base_meds, log_sig, probs) in synth_spec.items():
        meds, q25s, q75s, succs, n_ok_list = [], [], [], [], []
        for h, base_m, p_ok in zip(horizons, base_meds, probs):
            # Exact deterministic count of converged synthetic trials for reproducibility
            k_ok = int(round(p_ok * n_trials))
            converged_flags = np.array([True] * k_ok + [False] * (n_trials - k_ok))
            rng.shuffle(converged_flags)
            if np.isnan(base_m) or k_ok == 0:
                # Non-convergent regime (Cholesky-AS at N>=50 fails numerical factorization)
                trial_times = np.full(n_trials, np.nan)
                for tidx in range(n_trials):
                    trial_rows.append({
                        "solver": nm, "horizon": int(h), "trial_id": tidx + 1,
                        "converged": 1 if (converged_flags[tidx] and not np.isnan(base_m)) else 0,
                        "solve_time_ms": "",
                        "status": "dnc",
                    })
                meds.append(np.nan)
                q25s.append(np.nan)
                q75s.append(np.nan)
                succs.append(100.0 * k_ok / n_trials)
                n_ok_list.append(k_ok)
            else:
                drawn = base_m * np.exp(rng.normal(0.0, log_sig, size=n_trials))
                trial_times = np.where(converged_flags, drawn, np.nan)
                for tidx in range(n_trials):
                    ok = bool(converged_flags[tidx])
                    trial_rows.append({
                        "solver": nm, "horizon": int(h), "trial_id": tidx + 1,
                        "converged": 1 if ok else 0,
                        "solve_time_ms": f"{trial_times[tidx]:.4f}" if ok else "",
                        "status": "ok" if ok else "failed",
                    })
                valid_t = trial_times[np.isfinite(trial_times)]
                q25_v, med_v, q75_v = np.percentile(valid_t, [25.0, 50.0, 75.0])
                meds.append(float(med_v))
                q25s.append(float(q25_v))
                q75s.append(float(q75_v))
                succs.append(100.0 * k_ok / n_trials)
                n_ok_list.append(k_ok)
        solvers_stats[nm] = {
            "median": np.asarray(meds, dtype=float),
            "q25": np.asarray(q25s, dtype=float),
            "q75": np.asarray(q75s, dtype=float),
            "succ": np.asarray(succs, dtype=float),
            "n_ok": np.asarray(n_ok_list, dtype=int),
        }
    trials_csv = _write_csv(
        sdir / "pair1_synthetic_trials.csv",
        ["solver", "horizon", "trial_id", "converged", "solve_time_ms", "status"],
        trial_rows,
    )

    # BEFORE: Typical pre-v4 overcrowded "dashboard" figure (wide canvas shrunk to 146.5 mm, internal IDs, repeated legends, inline stats)
    fig_b = Figure(figsize=(8.6, 3.8), dpi=dpi, layout="constrained")
    FigureCanvasAgg(fig_b)
    ba1, ba2 = fig_b.subplots(1, 2)
    internal_names = ["exp_01_SRD_v3", "exp_02_HPIP", "exp_03_OSQP", "exp_04_PIPM",
                      "exp_05_ChAS_old", "exp_06_ADMM", "exp_07_ECOS", "exp_08_PRXQ"]
    for idx, ((nm, st_dict), iname) in enumerate(zip(solvers_stats.items(), internal_names)):
        ba1.plot(horizons, st_dict["median"], marker="o", lw=1.2, label=iname)
        ba2.plot(horizons, st_dict["succ"], marker="s", lw=1.2, label=iname)
    ba1.set_title("EXP-RUN-V3: Solve Time (ms) vs Horizon N (tol=1e-6, warmstart=True)", fontsize=8.5)
    ba1.set_xlabel("Horizon N", fontsize=8)
    ba1.set_ylabel("Time (ms)", fontsize=8)
    ba1.legend(ncol=2, fontsize=6.5, loc="upper left")
    ba1.text(32, 32, "Note: Cholesky-AS fails at N>=50\nmean=6.10234ms, std=0.45123ms\ncfg_a2_run_v3", fontsize=6.5, bbox=dict(facecolor="wheat", alpha=0.8))
    ba2.set_title("EXP-RUN-V3: Success Rate (%) across N=10..60 (n=50 trials)", fontsize=8.5)
    ba2.set_xlabel("Horizon N", fontsize=8)
    ba2.set_ylabel("Success Rate (%)", fontsize=8)
    ba2.legend(ncol=2, fontsize=6.5, loc="lower left")
    before1_png = sdir / "pair1_before.png"
    fig_b.savefig(before1_png, dpi=dpi)
    d_before1 = inspect_density(fig_b, width_mm=146.5, profile="chinese_a4_146_5")

    # AFTER: OpenSciFig 4.0 redesigned at EXACT target width 146.5 mm (5.768 in):
    # focal 4 representative methods + TRUE Q25-Q75 IQR computed from the 50 seeded synthetic trials!
    fig_a = Figure(figsize=(146.5 / 25.4, 76.0 / 25.4), dpi=dpi, layout="constrained")
    FigureCanvasAgg(fig_a)
    aa1, aa2 = fig_a.subplots(1, 2, sharex=True)
    focal_solvers = ["SR-Dual (Ours)", "HPIPM", "OSQP", "Cholesky-AS"]
    handles_a = []
    cholesky_color = series_encoding(3, style="zh_course_paper")["color"]
    for j, nm in enumerate(focal_solvers):
        st_dict = solvers_stats[nm]
        t_med = st_dict["median"]
        t_q25 = st_dict["q25"]
        t_q75 = st_dict["q75"]
        succ = st_dict["succ"]
        st = series_encoding(j, style="zh_course_paper", focal=(j == 0))
        valid = np.isfinite(t_med)
        aa1.fill_between(
            horizons[valid], t_q25[valid], t_q75[valid],
            color=st["color"], alpha=0.14, lw=0, zorder=1,
        )
        ln, = aa1.plot(horizons, t_med, color=st["color"], ls=st["linestyle"], marker=st["marker"],
                       lw=st["linewidth"], ms=4.5, label=nm, zorder=st["zorder"])
        aa2.plot(horizons, succ, color=st["color"], ls=st["linestyle"], marker=st["marker"],
                 lw=st["linewidth"], ms=4.5, zorder=st["zorder"])
        handles_a.append(ln)
    # Separated non-convergent (DNC) failure band below numeric axis range (color-matched to Cholesky-AS purple!)
    aa1.axhspan(0.26, 0.56, color="#F3F4F6", zorder=0)
    aa1.axhline(0.56, color="#94A3B8", ls="--", lw=0.8, zorder=1)
    aa1.scatter([50, 60], [0.39, 0.39], marker="x", s=46, color=cholesky_color, linewidths=1.6, zorder=6)
    aa1.annotate("DNC (Cholesky-AS)", xy=(48.0, 0.39), xytext=(14, 0.365), fontsize=7.0,
                 color=cholesky_color, fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color=cholesky_color, lw=0.85))
    aa1.set_yscale("log")
    aa1.set_ylim(0.26, 42)
    aa1.set_yticks([1.0, 10.0])
    aa1.set_xticks(horizons)
    aa1.set_title("(a) Median Solve Time & IQR (Log)", loc="left", fontsize=8.5, fontweight="bold")
    aa1.set_xlabel("Prediction Horizon $N$", fontsize=8.5)
    aa1.set_ylabel("Solve Time (ms)", fontsize=8.5)
    aa1.grid(axis="y", color="#E2E8F0", lw=0.55)
    aa1.spines["top"].set_visible(False)
    aa1.spines["right"].set_visible(False)

    aa2.set_ylim(-5, 107)
    aa2.set_xticks(horizons)
    aa2.set_title("(b) Synthetic Success Rate ($n = 50$)", loc="left", fontsize=8.5, fontweight="bold")
    aa2.set_xlabel("Prediction Horizon $N$", fontsize=8.5)
    aa2.set_ylabel("Success Rate (%)", fontsize=8.5)
    aa2.grid(axis="y", color="#E2E8F0", lw=0.55)
    aa2.spines["top"].set_visible(False)
    aa2.spines["right"].set_visible(False)

    fig_a.legend(handles_a, focal_solvers, loc="outside upper center", ncols=4, frameon=False, fontsize=8.0, columnspacing=1.0)
    after1_png = sdir / "pair1_after.png"
    after1_svg = sdir / "pair1_after_outlined.svg"
    after1_pdf = sdir / "pair1_after.pdf"
    import matplotlib as mpl
    with mpl.rc_context({"pdf.fonttype": 42, "svg.fonttype": "path"}):
        fig_a.savefig(after1_png, dpi=dpi)
        fig_a.savefig(after1_pdf, dpi=dpi, metadata={"CreationDate": None, "ModDate": None})
        fig_a.savefig(after1_svg, format="svg", dpi=dpi, metadata={"Date": None})
    d_after1 = inspect_density(fig_a, width_mm=146.5, profile="chinese_a4_146_5")
    cvd1 = simulate_cvd_and_grayscale(after1_png, sdir / "cvd_pair1")

    # Companion three-line table holding ALL 8 solvers' EXACT computed medians and convergence rates from the 50 synthetic trials!
    tbl_rows = []
    for nm, st_dict in solvers_stats.items():
        meds = st_dict["median"]
        succ = st_dict["succ"]
        t50 = "DNC" if np.isnan(meds[4]) else f"{meds[4]:.2f}"
        t60 = "DNC" if np.isnan(meds[5]) else f"{meds[5]:.2f}"
        tbl_rows.append([nm, f"{meds[0]:.2f}", f"{meds[2]:.2f}", t50, t60, f"{succ[-1]:.0f}%"])
    render_three_line_table(
        headers=["Solver", "N=10 (ms)", "N=30 (ms)", "N=50 (ms)", "N=60 (ms)", "Succ@60"],
        rows=tbl_rows,
        title="Table 1: Synthetic 8-Solver Benchmark Summary (Seed=42, n = 50 Simulated Trials)",
        footnotes=["Computed directly from 50 seeded synthetic trials per horizon (DNC = Did Not Converge). Bands in Fig. 1(a) show empirical Q25–Q75 IQR."],
        alignments=["l", "r", "r", "r", "r", "r"],
        width_mm=146.5, out_dir=sdir / "pair1_companion_table",
    )

    # Copy compact showcase images to public assets/v4/ if requested
    if assets_dir is not None:
        for src_p, dst_name in (
            (before1_png, "before_overloaded_146mm.png"),
            (after1_png, "after_focused_146mm.png"),
            (sdir / "pair1_companion_table" / "figure.png", "after_companion_table_146mm.png"),
            (Path(cvd1["grayscale"]), "after_grayscale_check.png"),
        ):
            (assets_dir / dst_name).write_bytes(src_p.read_bytes())

    # Real Word 2024 & TeX Live 2026 manuscript placement verification at 146.5 mm!
    word_res = None
    latex_res = None
    if verify_word:
        from scifig.documents.placement_verify import verify_figure_in_word

        word_res = verify_figure_in_word(
            after1_svg,
            out_dir=sdir / "manuscript_word_146mm",
            width_mm=146.5,
            caption="图 1  合成基准演示：预测时域 N = 10–60 下 4 类代表算法的中位耗时（阴影为 50 次合成试算的 Q25–Q75 四分位距）与成功率（seed = 42；全部 8 类见表 1）。",
            surrounding_text=(
                "本页为 OpenSciFig 4.0 中文 A4（146.5 mm 版心）排版实测示例，数据来源于固定随机种子（seed = 42）生成的 "
                "50 次合成试算记录。如图 1 所示，不收敛工况（DNC）单独标注于底部灰底分隔带，全部 8 类算法的精确中位耗时与收敛率分流至表 1。"
            ),
        )
        if assets_dir is not None and word_res.get("page_pngs"):
            (assets_dir / "word_a4_146mm_preview.png").write_bytes(Path(word_res["page_pngs"][0]).read_bytes())
    if verify_latex:
        from scifig.documents.placement_verify import verify_figure_in_latex

        latex_res = verify_figure_in_latex(
            after1_pdf,
            out_dir=sdir / "manuscript_latex_146mm",
            textwidth_mm=146.5,
            caption="Figure 1: Synthetic layout demonstration (seed = 42, n = 50 simulated trials per horizon): median time with empirical Q25–Q75 IQR and success rate across N = 10–60 (all 8 series in Table 1).",
            surrounding_text=(
                "This page demonstrates OpenSciFig 4.0 manuscript placement verification at 146.5 mm textwidth using deterministic "
                "synthetic trial data (seed = 42, n = 50 simulated trials per horizon). Figure 1 highlights four focal series while "
                "exact summary statistics for all eight synthetic series are reported in Table 1."
            ),
        )
        if assets_dir is not None and latex_res.get("page_pngs"):
            (assets_dir / "latex_a4_146mm_preview.png").write_bytes(Path(latex_res["page_pngs"][0]).read_bytes())

    # Prepare anonymized blind review packet for Pair 1 (Before vs After) for real Vision Model blind audit!
    blind_pair1 = prepare_blind_review(
        {"before_v03_dashboard": str(before1_png), "after_v40_focused": str(after1_png)},
        out_dir=sdir / "blind_pair1",
        figure_id="showcase_pair1_146mm",
        seed=42,
        include_swap=True,
    )

    showcase["pair1_146mm"] = {
        "synthetic_trials_csv": str(trials_csv),
        "trial_rows": len(trial_rows),
        "seed": 42,
        "before_density": {"tier": d_before1["tier"], "score": d_before1["complexity_score"], "findings": [f["code"] for f in d_before1["findings"]], "min_font_pt": d_before1["effective_font_pt_min"]},
        "after_density": {"tier": d_after1["tier"], "score": d_after1["complexity_score"], "findings": [f["code"] for f in d_after1["findings"]], "min_font_pt": d_after1["effective_font_pt_min"]},
        "word_verification": {k: word_res[k] for k in ("status", "passed", "vector_count", "effective_ppi", "page_pngs") if k in word_res} if word_res else None,
        "latex_verification": {k: latex_res[k] for k in ("status", "passed", "page_pngs") if k in latex_res} if latex_res else None,
        "blind_packet_dir": str(sdir / "blind_pair1"),
        "blind_sealed_key": blind_pair1.get("sealed_key_path") or str(sdir / "blind_pair1" / "coordinator" / "sealed_key.json"),
    }
    return showcase


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run OpenSciFig 4.0 12-class benchmark & Before/After verification.")
    parser.add_argument("--out", type=Path, default=Path("out/benchmark_v4"))
    parser.add_argument("--assets-dir", type=Path, default=None, help="Optional directory to copy showcase PNGs")
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--word", action="store_true", help="Run live Word COM 146.5 mm A4 verification")
    parser.add_argument("--latex", action="store_true", help="Run live TeX Live 146.5 mm A4 verification")
    opts = parser.parse_args(argv)

    t0 = perf_counter()
    b12 = _build_12_class_benchmarks(opts.out, dpi=opts.dpi)
    fp_suite = _build_failure_and_high_density_suite(opts.out)
    showcase = _build_before_after_showcase(opts.out, opts.assets_dir, dpi=opts.dpi, verify_word=opts.word, verify_latex=opts.latex)
    elapsed = round(perf_counter() - t0, 2)

    summary = {
        "elapsed_s": elapsed,
        "bench_12_classes": b12,
        "failure_and_positive_controls": fp_suite,
        "before_after_showcase": showcase,
    }
    summary_path = opts.out / "benchmark_v4_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
