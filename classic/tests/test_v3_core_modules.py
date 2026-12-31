"""Comprehensive unit & integration tests for SciFig v3.0 core modules.

Covers positive AND intentional negative/failure cases across:
- scifig.tokens (11 themes, responsive width scaling, project overrides, validation)
- scifig.colors (pure-NumPy Machado 2009 CVD, BT.709 grayscale, zero colorspacious runtime usage)
- scifig.stats_audit (CV-only trap guard, n<4 guard, bar+SD < 0, sub-mm marker overlap, circular block bootstrap)
- scifig.recommend (all 11 scenarios + anti-patterns + DataFrame auto-profiling)
- scifig.spec (YAML/JSON roundtrip, overlapping panels, invalid primitives)
- scifig.components (15 primitives, FigureComposer asymmetric grid/legend/colorbar/table)
- scifig.preflight (clean pass vs overlapping text, clipped text, low-PPI PDF image, tampered CSV)
- scifig.blind_review (randomized pair sheets, swap mirrors, swap-inconsistency downgrade, honest aggregation)
"""
from __future__ import annotations

import copy
import inspect
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from PIL import Image

from scifig import PROJECT_ROOT
from scifig.blind_review import (
    DEFAULT_DISCLOSURE,
    create_blind_session,
    summarize_blind_results,
    unseal_judgment,
    validate_judgment,
)
from scifig.colors import (
    contrast_ratio,
    get_palette,
    machado_2009_matrix,
    simulate_cvd_image,
    simulate_cvd_rgb,
)
from scifig.components import (
    FigureComposer,
    Heatmap,
    Line,
    PRIMITIVE_REGISTRY,
)
from scifig.preflight import (
    PreflightDataError,
    capture_plotted_data,
    check_figure_geometry,
    format_preflight_report,
    preflight_pdf,
    preflight_svg,
    run_preflight,
    verify_plotted_against_csv,
)
from scifig.recommend import (
    FOCUS_SCENARIOS,
    RecommendationQuery,
    recommend_chart,
)
from scifig.spec import (
    VALID_PRIMITIVES,
    FigureSpecValidationError,
    load_figure_spec,
    save_figure_spec,
    validate_figure_spec,
)
from scifig.stats import bootstrap_ci
from scifig.stats_audit import (
    UNCERTAINTY_SEMANTICS,
    analyze_distribution,
    audit_statistical_plan,
    check_bar_sd_appropriateness,
    check_physical_marker_spacing,
    check_timeseries_autocorr,
    circular_block_bootstrap_ci,
)
from scifig.tokens import (
    apply_design_tokens,
    compile_tokens,
    load_design_tokens,
    scale_tokens_for_width,
    validate_tokens,
)


# ===========================================================================
# 1. Design Tokens (scifig.tokens)
# ===========================================================================
class TestDesignTokens:
    def test_compile_all_11_themes_and_targets(self, tmp_path: Path):
        out = compile_tokens(out_dir=tmp_path)
        assert len(out["mplstyles"]) == 11
        expected_venues = {
            "academic_default",
            "nature_inspired",
            "ieee_inspired",
            "acm_inspired",
            "neurips_inspired",
            "chinese_academic",
            "chinese_thesis",
            "minimal_scientific",
            "colorblind_friendly",
            "grayscale_print",
            "academic_presentation",
        }
        assert expected_venues == set(out["mplstyles"].keys())
        for venue_name, style_path in out["mplstyles"].items():
            p = Path(style_path)
            assert p.is_file(), f"Missing compiled mplstyle for {venue_name}"
            txt = p.read_text(encoding="utf-8")
            assert "pdf.fonttype: 42" in txt
        assert Path(out["d2"]).is_file()
        assert Path(out["typst"]).is_file()
        assert Path(out["drawio"]).is_file()
        drawio_data = json.loads(Path(out["drawio"]).read_text(encoding="utf-8"))
        assert drawio_data["schema"] == "scifig-drawio-palette/3.0"

    def test_responsive_width_scaling_bounds(self):
        base = load_design_tokens(venue="nature_inspired")
        narrow = scale_tokens_for_width(base, target_width_mm=65.0)
        wide = scale_tokens_for_width(base, target_width_mm=220.0)
        assert narrow["scaling"]["font_scale"] < 1.0
        assert wide["scaling"]["font_scale"] > 1.0
        # Physical floor >= 5.0 pt always enforced
        for pt in narrow["primitives"]["typography"]["scale_pt"].values():
            assert pt >= 5.0
        assert wide["primitives"]["typography"]["scale_pt"]["body"] > narrow["primitives"]["typography"]["scale_pt"]["body"]
        with pytest.raises(ValueError):
            scale_tokens_for_width(base, target_width_mm=-10.0)

    def test_project_tokens_yaml_override(self, tmp_path: Path):
        cfg_dir = tmp_path / ".scifig"
        cfg_dir.mkdir()
        (cfg_dir / "tokens.yaml").write_text(
            "primitives:\n  color:\n    blue_600: '#004488'\n",
            encoding="utf-8",
        )
        toks = load_design_tokens(venue="academic_default", project_dir=tmp_path)
        assert toks["primitives"]["color"]["blue_600"] == "#004488"
        issues = validate_tokens(toks)
        assert [i for i in issues if i["level"] == "error"] == []

    def test_validate_tokens_detects_invalid_tokens(self):
        valid = load_design_tokens(venue="academic_default")
        assert [i for i in validate_tokens(valid) if i["level"] == "error"] == []

        # Intentionally broken tokens: tiny font, hairline axis, bad alpha, low contrast, unresolved ref
        broken = copy.deepcopy(valid)
        broken["primitives"]["typography"]["scale_pt"]["body"] = 3.2
        broken["primitives"]["stroke_pt"]["axis"] = 0.10
        broken["primitives"]["alpha"]["band"] = 1.8
        broken["primitives"]["color"]["blue_600"] = "#EEEEEE"
        broken["semantic"]["broken_ref"] = "{nonexistent.token.path}"
        issues = validate_tokens(broken)
        codes = {i["code"] for i in issues if i["level"] == "error"}
        assert "FONT_BELOW_PHYSICAL_MIN" in codes
        assert "AXIS_STROKE_TOO_THIN" in codes
        assert "ALPHA_OUT_OF_BOUNDS" in codes
        assert "ACCENT_LOW_CONTRAST" in codes
        assert "UNRESOLVED_REF" in codes

        # Missing top-level layer
        missing = {"primitives": {}}
        m_codes = {i["code"] for i in validate_tokens(missing) if i["level"] == "error"}
        assert "MISSING_LAYER" in m_codes

    def test_apply_design_tokens_acm(self):
        toks = apply_design_tokens(venue="acm_inspired", width_mm=84.5, cjk=False)
        assert toks["resolved_venue"]["requires_alt_text"] is True
        assert matplotlib.rcParams["axes.unicode_minus"] is True


# ===========================================================================
# 2. Pure-NumPy CVD & Colors (scifig.colors)
# ===========================================================================
class TestPureNumpyColorsCVD:
    def test_machado_2009_matrix_accuracy_and_interpolation(self):
        for kind in ("protanomaly", "deuteranomaly", "tritanomaly"):
            m0 = machado_2009_matrix(kind, severity=0.0)
            assert np.allclose(m0, np.eye(3), atol=1e-12)
            m100 = machado_2009_matrix(kind, severity=100.0)
            assert m100.shape == (3, 3)
            # Row sums of Machado 2009 matrices preserve white (1,1,1) -> ~(1,1,1)
            assert np.allclose(m100.sum(axis=1), np.ones(3), atol=1e-4)

        # Spot-check exact published Machado 2009 coefficients at severity=100
        m_prot = machado_2009_matrix("protanopia")
        assert np.allclose(m_prot[0], [0.152286, 1.052583, -0.204868], atol=1e-6)
        m_deut = machado_2009_matrix("deuteranopia")
        assert np.allclose(m_deut[0], [0.367322, 0.860646, -0.227968], atol=1e-6)
        m_trit = machado_2009_matrix("tritanopia")
        assert np.allclose(m_trit[2], [0.004733, 0.691367, 0.303900], atol=1e-6)

        # Midpoint interpolation at severity=55 == average of 50 and 60
        m50 = machado_2009_matrix("deuteranomaly", 50.0)
        m60 = machado_2009_matrix("deuteranomaly", 60.0)
        m55 = machado_2009_matrix("deuteranomaly", 55.0)
        assert np.allclose(m55, 0.5 * (m50 + m60), atol=1e-12)

        with pytest.raises(ValueError):
            machado_2009_matrix("unknown_cvd", 50.0)
        with pytest.raises(ValueError):
            machado_2009_matrix("deuteranomaly", 150.0)

    def test_grayscale_bt709_luminance(self):
        # Pure primaries in sRGB: R=(1,0,0), G=(0,1,0), B=(0,0,1)
        primaries = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
        gray = simulate_cvd_rgb(primaries, "grayscale")
        assert gray.shape == (3, 3)
        # All three channels equal in grayscale output
        assert np.allclose(gray[:, 0], gray[:, 1])
        assert np.allclose(gray[:, 1], gray[:, 2])
        # Green is brightest, then Red, then Blue under BT.709 (0.7152 > 0.2126 > 0.0722)
        assert gray[1, 0] > gray[0, 0] > gray[2, 0]
        # Verify exact inverse-gamma sRGB encoding of BT.709 linear weights
        expected_r = 1.055 * (0.2126 ** (1.0 / 2.4)) - 0.055
        expected_g = 1.055 * (0.7152 ** (1.0 / 2.4)) - 0.055
        expected_b = 1.055 * (0.0722 ** (1.0 / 2.4)) - 0.055
        assert np.allclose(gray[:, 0], [expected_r, expected_g, expected_b], atol=1e-6)

    def test_cvd_image_simulation_outputs_all_channels(self, tmp_path: Path):
        img_path = tmp_path / "swatch.png"
        arr = np.zeros((16, 16, 3), dtype=np.uint8)
        arr[:, :8] = [0, 114, 178]   # Okabe-Ito blue
        arr[:, 8:] = [213, 94, 0]    # Okabe-Ito vermilion
        Image.fromarray(arr).save(img_path)

        out = simulate_cvd_image(img_path, tmp_path / "cvd_out")
        assert set(out.keys()) == {"deuteranomaly", "protanomaly", "tritanomaly", "grayscale"}
        for p in out.values():
            assert Path(p).is_file()


# ===========================================================================
# 3. Statistical Honesty Auditor (scifig.stats_audit)
# ===========================================================================
class TestStatsAudit:
    def test_cv_only_trap_guards_and_small_n_guard(self):
        # Negative values -> cv_applicable MUST be False
        res_neg = analyze_distribution([-5.0, -2.0, 0.0, 2.0, 5.0, 1.0, -1.0])
        assert res_neg["has_negatives"] is True
        assert res_neg["cv_applicable"] is False
        assert res_neg["cv"] is None

        # All-zero and near-zero mean on non-negative data -> cv_applicable False
        res_all_zero = analyze_distribution([0.0, 0.0, 0.0, 0.0, 0.0])
        assert res_all_zero["has_zeros"] is True
        assert res_all_zero["cv_applicable"] is False
        res_near_zero = analyze_distribution([0.0] * 25 + [1.0])
        assert res_near_zero["has_zeros"] is True
        assert res_near_zero["cv_applicable"] is False

        # Interval scale (non_negative_domain=False) -> cv_applicable False even if values > 0
        res_interval = analyze_distribution([20.0, 21.0, 22.0, 23.0, 24.0], non_negative_domain=False)
        assert res_interval["cv_applicable"] is False

        # n < 4 -> insufficient_data_need_raw_samples (never fabricate skewness)
        res_small = analyze_distribution([1.0, 2.0, 10.0])
        assert res_small["skewness_assessment"] == "insufficient_data_need_raw_samples"
        assert res_small["skewness"] is None

    def test_bar_sd_dips_below_zero_caught_and_stats_preserved(self):
        rng = np.random.default_rng(7)
        skewed = rng.lognormal(mean=0.5, sigma=1.35, size=60)
        df = pd.DataFrame({"method": ["SkewedMethod"] * 60, "val": skewed})
        report = check_bar_sd_appropriateness(df, value_col="val", group_col="method", non_negative=True)
        assert report["appropriate"] is False
        assert "bar_sd_dips_below_zero" in report["flags"]
        assert report["preserve_original_stats"] is True
        # Original mean & SD are retained in report
        gdist = report["groups"]["SkewedMethod"]["distribution"]
        assert gdist["mean"] == pytest.approx(float(np.mean(skewed)))
        assert gdist["sd"] == pytest.approx(float(np.std(skewed, ddof=1)))

    def test_sub_mm_marker_overlap_ml_fig8b_scenario(self):
        # ML Fig 8b scenario: dense 50 x-steps squeezed into a 70 mm panel with 4.5 pt markers
        # Spacing = 70 / 49 = 1.43 mm vs 4.5 pt diameter = 1.59 mm -> guaranteed overlap!
        dense_x = np.arange(50, dtype=float)
        res_dense = check_physical_marker_spacing(dense_x, axis_span=(0.0, 49.0), panel_width_mm=70.0, marker_pt=4.5)
        assert res_dense["guaranteed_overlap"] is True
        assert res_dense["min_spacing_mm"] < res_dense["marker_diameter_mm"]
        assert res_dense["recommended_markevery"] >= 2
        assert res_dense["warning"] is not None

        # Very dense sub-mm spacing (100 points in 70 mm -> 0.71 mm spacing)
        sub_mm = check_physical_marker_spacing(np.arange(100, dtype=float), axis_span=(0.0, 99.0), panel_width_mm=70.0, marker_pt=4.5)
        assert sub_mm["min_spacing_mm"] < 1.0
        assert sub_mm["guaranteed_overlap"] is True

        # Well-spaced points pass cleanly
        sparse_x = np.arange(6, dtype=float)
        res_sparse = check_physical_marker_spacing(sparse_x, axis_span=(0.0, 5.0), panel_width_mm=100.0, marker_pt=4.5)
        assert res_sparse["guaranteed_overlap"] is False
        assert res_sparse["warning"] is None

    def test_circular_block_bootstrap_and_autocorr(self):
        rng = np.random.default_rng(42)
        n = 120
        eps = rng.normal(0.0, 1.0, size=n)
        ar1 = np.empty(n)
        ar1[0] = eps[0]
        for i in range(1, n):
            ar1[i] = 0.80 * ar1[i - 1] + eps[i]

        ac = check_timeseries_autocorr(ar1)
        assert ac["r1"] > 0.25
        assert ac["recommend_block_bootstrap"] is True
        assert ac["suggested_block_len"] >= 2

        _, iid_lo, iid_hi = bootstrap_ci(ar1, n_resamples=2000, ci=0.95, seed=42)
        blk = circular_block_bootstrap_ci(ar1, block_len=ac["suggested_block_len"], n_resamples=2000, ci=0.95, seed=42)
        assert blk["lo"] < blk["estimate"] < blk["hi"]
        # Under strong positive autocorrelation, block bootstrap CI is wider than iid bootstrap CI
        assert (blk["hi"] - blk["lo"]) > (iid_hi - iid_lo)

        # Deterministic reproducibility
        blk2 = circular_block_bootstrap_ci(ar1, block_len=ac["suggested_block_len"], n_resamples=2000, ci=0.95, seed=42)
        assert blk["lo"] == blk2["lo"] and blk["hi"] == blk2["hi"]

        with pytest.raises(ValueError):
            circular_block_bootstrap_ci(ar1, block_len=0)

    def test_audit_statistical_plan_positive_and_negative(self):
        rng = np.random.default_rng(99)
        clean_df = pd.DataFrame({"group": ["A"] * 40 + ["B"] * 40, "val": rng.normal(10.0, 1.0, size=80)})
        ok = audit_statistical_plan(
            clean_df,
            chart_type="raincloud",
            value_col="val",
            group_col="group",
            error_type="ci95_bootstrap",
            unit="ms",
            non_negative=True,
        )
        assert ok["status"] == "pass"

        # Negative case: log scale on data with zeros/negatives + bad error_type
        bad_df = pd.DataFrame({"group": ["A", "A", "B"], "val": [-1.0, 0.0, 2.0]})
        bad = audit_statistical_plan(
            bad_df,
            chart_type="log_bar",
            value_col="val",
            group_col="group",
            error_type="bogus_error",
            paired=True,
        )
        assert bad["status"] == "fail"
        assert len(bad["errors"]) >= 3  # invalid error_type + log with negatives + unequal paired counts
        assert len(UNCERTAINTY_SEMANTICS) == 10


# ===========================================================================
# 4. Chart Recommendation Engine (scifig.recommend)
# ===========================================================================
class TestRecommendationEngine:
    @pytest.mark.parametrize("scenario", FOCUS_SCENARIOS)
    def test_all_11_scenarios_and_anti_patterns(self, scenario: str):
        res = recommend_chart(
            RecommendationQuery(
                scenario=scenario,
                sample_size=25,
                num_methods=3,
                target_width_mm=140.0,
            )
        )
        assert res["scenario"] == scenario
        assert len(res["recommended"]) >= 2
        assert len(res["not_recommended"]) >= 2
        assert res["rationale"]
        assert len(res["statistical_constraints"]) >= 1
        assert "primary_channel" in res["recommended_visual_encoding"]

    def test_anti_patterns_and_insufficient_data_guard(self):
        # Architecture strictly forbids AI bitmap diagrams
        arch = recommend_chart({"research_question": "Transformer architecture flowchart", "domain": "architecture"})
        assert arch["scenario"] == "algorithm_architecture"
        assert any(nr["chart_type"] == "ai_generated_bitmap_diagram" for nr in arch["not_recommended"])

        # Missing sample_size emits insufficient_data_need_raw_samples
        nodata = recommend_chart({"research_question": "Compare 3 methods", "num_methods": 3})
        assert "insufficient_data_need_raw_samples" in nodata["statistical_constraints"]
        assert any("bar_sd" in nr["chart_type"] for nr in nodata["not_recommended"])

        # High skew warns against forced log axis from CV alone
        skew = recommend_chart({"research_question": "Heavy-tail skewed latency distribution", "sample_size": 50, "has_zeros_or_negatives": True})
        assert skew["scenario"] == "high_skew_data"
        assert any(nr["chart_type"] == "forced_log_axis_from_cv_alone" for nr in skew["not_recommended"])

    def test_dataframe_auto_profiling(self):
        rng = np.random.default_rng(12)
        df = pd.DataFrame({
            "round": np.tile(np.arange(1, 21), 2),
            "method": ["FedAvg"] * 20 + ["FedProx"] * 20,
            "accuracy": np.concatenate([np.linspace(50, 75, 20), np.linspace(52, 82, 20)]) + rng.normal(0, 0.5, 40),
        })
        res = recommend_chart({"df": df, "domain": "federated_learning"})
        assert res["scenario"] == "dense_time_series"
        assert res["data_profile"] is not None
        assert res["data_profile"]["n_rows"] == 40


# ===========================================================================
# 5. Declarative FigureSpec (scifig.spec)
# ===========================================================================
class TestFigureSpec:
    def _valid_spec(self) -> dict:
        return {
            "schema_version": "3.0",
            "figure_id": "unit_test_spec",
            "venue": "academic_default",
            "width_mm": 120.0,
            "height_mm": 70.0,
            "data_sources": [
                {"id": "ds1", "format": "inline", "records": [{"x": 1, "y": 2}, {"x": 2, "y": 4}]},
            ],
            "layout": {"nrows": 1, "ncols": 2},
            "panels": [
                {
                    "id": "p_left",
                    "row": 0,
                    "col": 0,
                    "layers": [{"primitive": "Line", "data_source": "ds1", "params": {"x": "x", "y": "y"}}],
                },
                {
                    "id": "p_right",
                    "row": 0,
                    "col": 1,
                    "layers": [{"primitive": "Scatter", "data_source": "ds1", "params": {"x": "x", "y": "y"}}],
                },
            ],
        }

    def test_valid_yaml_and_json_roundtrip(self, tmp_path: Path):
        spec = self._valid_spec()
        val = validate_figure_spec(spec)
        assert val["valid"] is True and val["errors"] == []

        ypath = save_figure_spec(spec, tmp_path / "fig.yaml")
        jpath = save_figure_spec(spec, tmp_path / "fig.json")
        assert load_figure_spec(ypath)["figure_id"] == "unit_test_spec"
        assert load_figure_spec(jpath)["figure_id"] == "unit_test_spec"

        comp = FigureComposer.from_spec(ypath, validate=True)
        assert len(comp.panels) == 2
        plt.close(comp.fig)

    def test_overlapping_panels_and_invalid_primitive_fail(self):
        # Overlapping panels at (0, 0)
        overlap_spec = self._valid_spec()
        overlap_spec["panels"][1]["col"] = 0
        res_ov = validate_figure_spec(overlap_spec)
        assert res_ov["valid"] is False
        assert any("overlaps" in e.lower() for e in res_ov["errors"])

        # Unknown primitive
        bad_prim = self._valid_spec()
        bad_prim["panels"][0]["layers"][0]["primitive"] = "Pie3D"
        with pytest.raises(FigureSpecValidationError):
            validate_figure_spec(bad_prim, raise_on_error=True)

        # Out-of-bounds span
        oob = self._valid_spec()
        oob["panels"][1]["colspan"] = 2
        assert validate_figure_spec(oob)["valid"] is False

        # Unknown data_source reference
        bad_ds = self._valid_spec()
        bad_ds["panels"][0]["layers"][0]["data_source"] = "missing_ds"
        assert validate_figure_spec(bad_ds)["valid"] is False

        assert len(VALID_PRIMITIVES) == 15
        assert len(PRIMITIVE_REGISTRY) == 15


# ===========================================================================
# 6. Components & FigureComposer (scifig.components)
# ===========================================================================
class TestComponentsComposer:
    def test_composer_shared_colorbar_and_summary_table(self, tmp_path: Path):
        rng = np.random.default_rng(5)
        mat = rng.uniform(-1, 1, size=(4, 4))
        comp = FigureComposer(venue="academic_default", width_mm=155.0, height_mm=72.0, cjk=False, grid=(1, 2))
        comp.add_panel("hm")
        comp.add_layer("hm", Heatmap(matrix=mat, cmap="vik", center=0.0, annotate=True))
        comp.add_panel("tbl")
        comp.add_summary_table(
            rows=[["Method A", "0.92"], ["Method B", "0.85"]],
            col_labels=["Method", "F1"],
            panel_id="tbl",
            title="Summary",
        )
        comp.add_shared_colorbar(panels=["hm"], label="Value")
        res = comp.export(tmp_path / "comp_demo", formats=("png", "svg"), dpi=150, dual_track=True, close=True)
        assert Path(res["png"]).is_file()
        assert Path(res["svg"]).is_file()
        assert Path(res["editable_svg"]).is_file()


# ===========================================================================
# 7. Preflight Engine: Positive & Intentional Negative Tests (scifig.preflight)
# ===========================================================================
class TestPreflightPositiveAndNegative:
    def test_good_figure_passes_all_preflight_checks(self, tmp_path: Path):
        csv_path = tmp_path / "good.csv"
        df = pd.DataFrame({"x": [1.0, 2.0, 3.0, 4.0], "y": [10.0, 20.0, 30.0, 40.0]})
        df.to_csv(csv_path, index=False)

        with capture_plotted_data() as cap:
            comp = FigureComposer(venue="academic_default", width_mm=120.0, height_mm=72.0, cjk=False)
            comp.add_panel("p")
            comp.add_layer("p", Line(x=df["x"].to_numpy(), y=df["y"].to_numpy(), label="Series"))
            comp.configure_panel("p", title="Clean figure", xlabel="X", ylabel="Y")
            comp.add_unified_legend(loc="outside upper center", ncol=1)
            comp.finalize()

        stem = tmp_path / "good_fig"
        comp.export(stem, formats=("png", "svg", "pdf"), dpi=300, close=False)
        report = run_preflight(
            stem,
            data_files=[csv_path],
            venue="academic_default",
            fig=comp.fig,
            captured_data=cap,
            data_mapping={0: {"x": "x", "y": "y"}},
            expected_width_mm=120.0,
            use_inkscape=False,
        )
        plt.close(comp.fig)
        assert report["passed"] is True, report["markdown"]
        assert report["counts"]["ERROR"] == 0
        assert "PASS" in report["markdown"] or "REVIEW" in report["markdown"] or "WARN" in report["markdown"]
        assert format_preflight_report(report).startswith("# SciFig Preflight Report")

    def test_broken_overlapping_text_triggers_error(self):
        fig, ax = plt.subplots(figsize=(4.0, 3.0))
        ax.plot([0, 1], [0, 1])
        # Deliberately place two text strings at identical coordinates
        ax.text(0.5, 0.5, "Overlapping Label Alpha", fontsize=12)
        ax.text(0.5, 0.5, "Overlapping Label Beta", fontsize=12)
        geo = check_figure_geometry(fig)
        plt.close(fig)
        assert geo["passed"] is False
        error_ids = {f["id"] for f in geo["findings"] if f["severity"] == "ERROR"}
        assert "geo.text_overlap" in error_ids

    def test_broken_clipped_label_triggers_error(self):
        fig, ax = plt.subplots(figsize=(4.0, 3.0))
        ax.plot([0, 1], [0, 1])
        # Deliberately place unclipped text far outside canvas right edge
        ax.text(1.35, 0.5, "Clipped Beyond Canvas Right Edge", transform=ax.transAxes, fontsize=11, clip_on=False)
        geo = check_figure_geometry(fig)
        plt.close(fig)
        assert geo["passed"] is False
        error_ids = {f["id"] for f in geo["findings"] if f["severity"] == "ERROR"}
        assert "geo.text_clipped" in error_ids

    def test_broken_low_ppi_pdf_image_triggers_error(self, tmp_path: Path):
        # Create a tiny 40x40 raster and embed it at ~100x80 mm (~10 PPI << 300 PPI floor!)
        import pymupdf as fitz

        img_path = tmp_path / "lowres.png"
        Image.fromarray(np.full((40, 40, 3), 120, dtype=np.uint8)).save(img_path)
        pdf_path = tmp_path / "lowres.pdf"
        doc = fitz.open()
        page = doc.new_page(width=283.46, height=226.77)  # 100 x 80 mm
        page.insert_image(fitz.Rect(10, 10, 273, 216), filename=str(img_path))
        doc.save(str(pdf_path))
        doc.close()

        res = preflight_pdf(pdf_path, min_ppi_photo=300.0)
        assert res["passed"] is False
        error_ids = {f["id"] for f in res["findings"] if f["severity"] == "ERROR"}
        assert "pdf.low_effective_ppi" in error_ids

    def test_broken_tampered_csv_triggers_error(self, tmp_path: Path):
        csv_path = tmp_path / "exp.csv"
        pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [10.0, 20.0, 30.0]}).to_csv(csv_path, index=False)

        with capture_plotted_data() as cap:
            fig, ax = plt.subplots()
            ax.plot([1.0, 2.0, 3.0], [10.0, 20.0, 30.0], label="y")
            plt.close(fig)

        # Verify passes before tampering
        ok = verify_plotted_against_csv(cap, csv_path, mapping={0: {"x": "x", "y": "y"}})
        assert ok["passed"] is True

        # Tamper with CSV after plotting
        pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [10.0, 20.0, 999.0]}).to_csv(csv_path, index=False)
        bad = verify_plotted_against_csv(cap, csv_path, mapping={0: {"x": "x", "y": "y"}})
        assert bad["passed"] is False
        assert any(f["id"] == "data.value_mismatch" and f["severity"] == "ERROR" for f in bad["findings"])
        with pytest.raises(PreflightDataError):
            verify_plotted_against_csv(cap, csv_path, mapping={0: {"x": "x", "y": "y"}}, raise_on_error=True)

    def test_broken_svg_xml_and_broken_href_trigger_error(self, tmp_path: Path):
        bad_xml = tmp_path / "broken.svg"
        bad_xml.write_text("<svg><unclosed>", encoding="utf-8")
        r1 = preflight_svg(bad_xml, use_inkscape=False)
        assert r1["passed"] is False
        assert any(f["id"] == "svg.invalid_xml" for f in r1["findings"])

        bad_ref = tmp_path / "broken_ref.svg"
        bad_ref.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">'
            '<image id="img1" x="0" y="0" width="50" height="50" href="does_not_exist.png"/></svg>',
            encoding="utf-8",
        )
        r2 = preflight_svg(bad_ref, use_inkscape=False)
        assert r2["passed"] is False
        assert any(f["id"] == "svg.broken_ref" for f in r2["findings"])


# ===========================================================================
# 8. Blind Review & Position-Bias Swap Harness (scifig.blind_review)
# ===========================================================================
class TestBlindReview:
    def _make_dummy_png(self, path: Path, rgb: tuple[int, int, int]) -> Path:
        arr = np.full((60, 80, 3), rgb, dtype=np.uint8)
        Image.fromarray(arr).save(path)
        return path

    def test_blind_session_swap_consistency_and_honest_downgrade(self, tmp_path: Path):
        v0 = self._make_dummy_png(tmp_path / "v0.png", (230, 230, 230))
        v3 = self._make_dummy_png(tmp_path / "v3.png", (210, 230, 245))

        session = create_blind_session(
            figure_id="fig_test",
            candidates={"V0": v0, "V3": v3},
            out_dir=tmp_path / "blind",
            seed=42,
            include_swap=True,
        )
        assert session["review_protocol"] == "same_family_isolated_context"
        assert session["disclosure"] == DEFAULT_DISCLOSURE
        assert Path(session["sealed_path"]).is_file()
        assert len(session["pairs"]) == 1

        pair = session["pairs"][0]
        assert Path(pair["orig_sheet"]).is_file()
        assert Path(pair["swap_sheet"]).is_file()
        # Swap mirror MUST invert left and right
        assert pair["swap_mapping"]["left"] == pair["orig_mapping"]["right"]
        assert pair["swap_mapping"]["right"] == pair["orig_mapping"]["left"]

        # Case A: Position-consistent judgment favoring V3
        orig_side_for_v3 = "left" if pair["orig_mapping"]["left"] == "V3" else "right"
        swap_side_for_v3 = "left" if pair["swap_mapping"]["left"] == "V3" else "right"
        j_orig_ok = {
            "figure_id": "fig_test",
            "pair_id": pair["pair_id"],
            "winner": orig_side_for_v3,
            "evidence": "Cleaner hierarchy and zero overlap.",
            "issues": [],
            "recommended_changes": [],
            "candidate_scores": {"left": {"readability": 8}, "right": {"readability": 7}},
        }
        j_swap_ok = {
            "figure_id": "fig_test",
            "pair_id": pair["pair_id"],
            "winner": swap_side_for_v3,
            "evidence": "Consistent after left-right swap.",
            "issues": [],
            "recommended_changes": [],
        }
        assert validate_judgment(j_orig_ok) == []
        unsealed_ok = unseal_judgment(session, j_orig_ok, j_swap_ok)
        assert unsealed_ok["position_consistent"] is True
        assert unsealed_ok["final_winner"] == "V3"

        # Case B: Position-bias failure (reviewer picks 'left' on BOTH orig and swap!)
        j_orig_bias = dict(j_orig_ok, winner="left")
        j_swap_bias = dict(j_swap_ok, winner="left")
        unsealed_bias = unseal_judgment(session, j_orig_bias, j_swap_bias)
        assert unsealed_bias["position_consistent"] is False
        assert unsealed_bias["final_winner"] == "tie"

        # Validation catches bad judgment schema
        bad_j = {"figure_id": "fig_test", "winner": "invalid_choice", "candidate_scores": {"left": {"readability": 15}}}
        errs = validate_judgment(bad_j)
        assert len(errs) >= 3

        # Honest aggregation & disclosure
        summary = summarize_blind_results([unsealed_ok, unsealed_bias])
        assert summary["total_comparisons"] == 2
        assert summary["v3_clearly_better"] == 1
        assert summary["tie"] == 1
        assert summary["position_inconsistent"] == 1
        assert summary["v3_win_rate_pct"] == 50.0
        assert "NOT a cross-model-family" in summary["disclosure"]
