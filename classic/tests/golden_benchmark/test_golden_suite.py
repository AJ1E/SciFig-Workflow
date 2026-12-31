"""SciFig v3.0 4-Layer Golden Regression Benchmark Test Suite (22 Cases).

Enforces strict separation across 4 orthogonal regression layers:
- Layer 1 (Data Correctness): STRICT verification of exact numeric invariants
  and ``capture_plotted_data`` arrays against CSV/expected data.
- Layer 2 (Structural & Preflight): STRICT verification of physical width (mm),
  0 clipping/overlap ERRORs in ``check_figure_geometry``, SVG XML validity &
  dual-track editable vs outlined SVG, and PDF Type-42 TrueType (0 Type-3 fonts).
- Layer 3 (Pixel Tolerance): Cross-platform/font-jitter-resilient RMS pixel
  comparison (``rms <= 15.0``) against deterministic baselines in
  ``tests/golden_benchmark/baselines/*.png`` plus native ``pytest-mpl`` support.
- Layer 4 (Visual Quality Metadata): Structured quality summary JSON explicitly
  separating pixel identity from visual quality metrics.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from PIL import Image
from scipy.stats import chi2

from scifig.colors import simulate_cvd_image
from scifig.layout import in_to_mm
from scifig.preflight import (
    check_figure_geometry,
    preflight_pdf,
    preflight_svg,
    verify_plotted_against_csv,
)

from .cases import GOLDEN_CASES, build_golden_case, list_golden_case_ids

BASELINES_DIR = Path(__file__).resolve().parent / "baselines"
CASE_IDS = list_golden_case_ids()
RMS_TOLERANCE = 15.0
BASELINE_DPI = 150


def compute_image_rms(path_a: Path, path_b: Path) -> float:
    """Compute deterministic RGB Root-Mean-Square pixel difference (0..255 scale)."""
    with Image.open(path_a) as ia, Image.open(path_b) as ib:
        ra = np.asarray(ia.convert("RGB"), dtype=np.float64)
        rb = np.asarray(ib.convert("RGB"), dtype=np.float64)
    if ra.shape != rb.shape:
        # Resize candidate to baseline dimensions only to report finite diagnostic RMS
        with Image.open(path_a) as ia, Image.open(path_b) as ib:
            ra = np.asarray(ia.convert("RGB").resize(ib.size, Image.Resampling.BILINEAR), dtype=np.float64)
            rb = np.asarray(ib.convert("RGB"), dtype=np.float64)
    return float(np.sqrt(np.mean((ra - rb) ** 2)))


@pytest.fixture(scope="module")
def golden_bundle(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Build, audit, export, and release all 22 golden figures once per module."""
    work_dir = tmp_path_factory.mktemp("golden_run")
    bundle: dict[str, dict[str, Any]] = {}

    for cid in CASE_IDS:
        case_dir = work_dir / cid
        case_dir.mkdir(parents=True, exist_ok=True)

        res = build_golden_case(cid)
        fig = res.fig
        w_mm = float(in_to_mm(fig.get_figwidth()))
        h_mm = float(in_to_mm(fig.get_figheight()))

        # Layer 1: CSV verification when tabular data + mapping provided
        csv_check: dict[str, Any] | None = None
        csv_path: Path | None = None
        if res.csv_df is not None:
            csv_path = case_dir / f"{cid}.csv"
            res.csv_df.to_csv(csv_path, index=False)
            if res.csv_mapping is not None:
                csv_check = verify_plotted_against_csv(
                    res.captured,
                    csv_path,
                    mapping=res.csv_mapping,
                    raise_on_error=False,
                )

        # Layer 2: Live figure geometry preflight
        geo = check_figure_geometry(fig, venue=res.venue, min_font_pt=res.min_font_pt)

        # Layer 3: Deterministic 150 DPI PNG for RMS pixel tolerance check
        rendered_png = case_dir / f"{cid}.png"
        fig.savefig(str(rendered_png), dpi=BASELINE_DPI, facecolor="white")

        # Export vector SVG + PDF (and optional dual-track editable SVG)
        stem = case_dir / f"{cid}_export"
        if res.composer is not None:
            export_res = res.composer.export(
                stem,
                formats=("svg", "pdf"),
                dpi=600,
                dual_track=res.dual_track_svg,
                data_files=[csv_path] if csv_path is not None else None,
                extra_meta=res.extra_meta or None,
                close=False,
            )
        else:
            export_res = {}

        svg_path = Path(export_res["svg"]) if "svg" in export_res else None
        editable_svg_path = Path(export_res["editable_svg"]) if "editable_svg" in export_res else None
        pdf_path = Path(export_res["pdf"]) if "pdf" in export_res else None
        meta_path = Path(export_res["meta_path"]) if "meta_path" in export_res else None

        svg_preflight = preflight_svg(svg_path, use_inkscape=False) if (res.check_svg and svg_path) else None
        editable_svg_preflight = (
            preflight_svg(editable_svg_path, use_inkscape=False)
            if (res.dual_track_svg and editable_svg_path)
            else None
        )
        pdf_preflight = (
            preflight_pdf(pdf_path, expected_width_mm=res.expected_width_mm)
            if (res.check_pdf and pdf_path)
            else None
        )

        # Optional CVD / Grayscale verification via pure-NumPy Machado 2009
        cvd_outputs: dict[str, str] = {}
        if res.check_cvd:
            cvd_outputs = simulate_cvd_image(
                rendered_png,
                case_dir / "cvd",
                types=("deuteranomaly", "protanomaly", "tritanomaly", "grayscale"),
            )
        elif res.check_grayscale:
            cvd_outputs = simulate_cvd_image(
                rendered_png,
                case_dir / "gray",
                types=("grayscale",),
            )

        meta_json = json.loads(meta_path.read_text(encoding="utf-8")) if (meta_path and meta_path.is_file()) else {}

        baseline_png = BASELINES_DIR / f"{cid}.png"
        rms = compute_image_rms(rendered_png, baseline_png) if baseline_png.is_file() else float("inf")

        plt.close(fig)

        bundle[cid] = {
            "case_id": cid,
            "dimension": res.dimension,
            "venue": res.venue,
            "synthetic": res.synthetic,
            "expected_width_mm": res.expected_width_mm,
            "expected_height_mm": res.expected_height_mm,
            "measured_width_mm": round(w_mm, 2),
            "measured_height_mm": round(h_mm, 2),
            "captured_count": len(res.captured.records),
            "csv_check": csv_check,
            "invariants": res.invariants,
            "extra_meta": res.extra_meta,
            "meta_json": meta_json,
            "geo": geo,
            "svg_preflight": svg_preflight,
            "editable_svg_preflight": editable_svg_preflight,
            "pdf_preflight": pdf_preflight,
            "dual_track_svg": res.dual_track_svg,
            "check_cvd": res.check_cvd,
            "check_grayscale": res.check_grayscale,
            "cvd_outputs": cvd_outputs,
            "rendered_png": rendered_png,
            "baseline_png": baseline_png,
            "rms": round(rms, 4),
        }

    return bundle


# ---------------------------------------------------------------------------
# Sanity check: all 22 golden cases and baselines exist
# ---------------------------------------------------------------------------
def test_all_22_golden_cases_and_baselines_registered():
    assert len(CASE_IDS) == 22
    for cid in CASE_IDS:
        assert (BASELINES_DIR / f"{cid}.png").is_file(), f"Missing baseline PNG for {cid}"


# ---------------------------------------------------------------------------
# LAYER 1: Data Correctness Regression (STRICT — zero tolerance for mismatch)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("case_id", CASE_IDS)
def test_layer1_data_correctness(case_id: str, golden_bundle: dict[str, dict[str, Any]]):
    rec = golden_bundle[case_id]
    assert rec["synthetic"] is True, f"{case_id} must explicitly tag synthetic benchmark data"

    # Strict CSV vs captured plotted array check whenever mapped
    if rec["csv_check"] is not None:
        assert rec["csv_check"]["passed"] is True, (
            f"Layer 1 data mismatch in {case_id}: {rec['csv_check']['findings']}"
        )
        assert rec["csv_check"]["counts"]["ERROR"] == 0

    inv = rec["invariants"]
    if case_id == "g01_chinese_typography":
        assert inv["has_negative_x"] is True
        assert inv["has_negative_y"] is True
        assert inv["unicode_minus_enabled"] is True
    elif case_id == "g02_english_nature_single":
        assert inv["final_gain"] > 0.0
    elif case_id == "g03_english_ieee_double":
        assert inv["ber_strictly_positive"] is True
    elif case_id == "g04_acm_inspired_style":
        assert inv["max_speedup"] == pytest.approx(2.92)
        assert inv["has_alt_text"] is True
    elif case_id == "g05_math_formulas_greek":
        assert inv["usetex"] is False
        assert inv["peak_val"] > 0.5
    elif case_id == "g06_error_intervals_forest":
        assert inv["n_methods"] == 5
        assert inv["ci_ordered"] is True
        assert inv["block_wider_on_avg"] is True
    elif case_id == "g07_crowded_labels_horizontal":
        assert inv["best_acc"] == pytest.approx(87.9)
    elif case_id == "g08_multipanel_asymmetric":
        assert inv["n_panels"] == 3
        assert inv["right_rowspan"] == 2
    elif case_id == "g09_declarative_figurespec":
        assert inv["figure_id"] == "g09_declarative_spec_demo"
        assert inv["final_f1"] == pytest.approx(0.92)
    elif case_id == "g10_algorithm_schematic_vector":
        assert inv["is_vector_schematic"] is True
        assert inv["n_elements"] >= 10
    elif case_id == "g11_time_series_anomaly":
        assert inv["n_gt_spans"] == 2
        assert inv["f1"] > 0.85
    elif case_id == "g12_highdim_heatmap_diverging":
        assert inv["diag_ones"] is True
        assert inv["symmetric"] is True
        assert -1.0 <= inv["min_corr"] <= inv["max_corr"] <= 1.0
    elif case_id == "g13_high_skew_raincloud":
        assert inv["bar_sd_flagged"] is True
        assert inv["dips_below_zero_detected"] is True
        assert inv["strictly_non_negative"] is True
    elif case_id == "g14_grayscale_print_safe":
        assert inv["distinct_linestyles"] == 3
        assert inv["distinct_markers"] == 3
    elif case_id == "g15_cvd_okabe_ito":
        assert inv["palette_size"] == 8
    elif case_id == "g16_pdf_vector_type42":
        assert inv["pdf_fonttype"] == 42
    elif case_id == "g17_svg_editable_vs_outlined":
        assert inv["sum_values"] == pytest.approx(235.7)
    elif case_id == "g18_kalman_trajectory_ellipse":
        assert inv["aspect_equal"] is True
        assert inv["chi2_radius_95"] == pytest.approx(math.sqrt(chi2.ppf(0.95, df=2)), rel=1e-6)
        assert inv["semi_major_gt_minor"] is True
    elif case_id == "g19_kalman_nees_bounds":
        assert inv["df"] == 80.0
        lo_exp, hi_exp = chi2.ppf([0.025, 0.975], df=80) / 20.0
        assert inv["lower"] == pytest.approx(lo_exp, rel=1e-6)
        assert inv["upper"] == pytest.approx(hi_exp, rel=1e-6)
        assert inv["ukf_in_bound_pct"] > 75.0
    elif case_id == "g20_federated_convergence_ci":
        assert inv["n_methods"] == 4
        assert 0.5 < inv["scaffold_jain"] <= 1.0
        assert inv["scaffold_beats_fedavg"] is True
    elif case_id == "g21_inset_zoom_curve":
        assert inv["inset_present"] is True
    elif case_id == "g22_scene3d_with_projection":
        assert inv["elev"] == 24.0 and inv["azim"] == -55.0
        assert inv["z_monotonic"] is True


# ---------------------------------------------------------------------------
# LAYER 2: Structural & Preflight Regression (STRICT)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("case_id", CASE_IDS)
def test_layer2_structural_and_preflight(case_id: str, golden_bundle: dict[str, dict[str, Any]]):
    rec = golden_bundle[case_id]

    # Physical canvas dimensions (mm)
    assert abs(rec["measured_width_mm"] - rec["expected_width_mm"]) <= 1.0, (
        f"{case_id} width mismatch: {rec['measured_width_mm']} vs {rec['expected_width_mm']} mm"
    )
    assert abs(rec["measured_height_mm"] - rec["expected_height_mm"]) <= 1.0, (
        f"{case_id} height mismatch: {rec['measured_height_mm']} vs {rec['expected_height_mm']} mm"
    )

    # Geometry preflight: ZERO ERRORs (no clipping, no text overlap, no legend occlusion)
    geo = rec["geo"]
    geo_errs = [f for f in geo["findings"] if f["severity"] == "ERROR"]
    assert geo["passed"] is True and len(geo_errs) == 0, f"Geometry errors in {case_id}: {geo_errs}"

    # SVG XML validity & 0 ERRORs
    svg_res = rec["svg_preflight"]
    assert svg_res is not None
    assert svg_res["passed"] is True, f"SVG preflight failed for {case_id}: {svg_res['findings']}"
    assert svg_res["counts"]["ERROR"] == 0

    # Dual-track SVG verification (g10, g17): editable <text> vs outlined <path>/<use>
    if rec["dual_track_svg"]:
        ed = rec["editable_svg_preflight"]
        assert ed is not None and ed["passed"] is True
        assert ed["text_mode"] == "editable_text"
        assert ed["dom_counts"]["text"] > 0
        assert svg_res["text_mode"] == "outlined_paths"
        assert svg_res["dom_counts"]["text"] == 0

    # PDF preflight: 0 Type-3 fonts, embedded TrueType, exact page width
    pdf_res = rec["pdf_preflight"]
    assert pdf_res is not None
    assert pdf_res["passed"] is True, f"PDF preflight failed for {case_id}: {pdf_res['findings']}"
    assert pdf_res["counts"]["ERROR"] == 0
    type3 = [f for f in pdf_res["fonts"] if f.get("is_type3")]
    assert type3 == [], f"Forbidden Type 3 fonts in {case_id}: {type3}"
    if case_id == "g16_pdf_vector_type42":
        assert pdf_res["total_drawings"] > 0
        assert len(pdf_res["fonts"]) > 0
        assert all(f.get("embedded") for f in pdf_res["fonts"])

    # ACM Alt-Text provenance check
    if case_id == "g04_acm_inspired_style":
        extra = rec["meta_json"].get("extra", {})
        assert extra.get("requires_alt_text") is True
        assert isinstance(extra.get("alt_text"), str) and len(extra["alt_text"]) > 20

    # CVD / Grayscale pure-NumPy preview checks
    if rec["check_cvd"]:
        assert set(rec["cvd_outputs"].keys()) == {"deuteranomaly", "protanomaly", "tritanomaly", "grayscale"}
        for p in rec["cvd_outputs"].values():
            assert Path(p).is_file()
    if rec["check_grayscale"]:
        assert "grayscale" in rec["cvd_outputs"]
        assert Path(rec["cvd_outputs"]["grayscale"]).is_file()


# ---------------------------------------------------------------------------
# LAYER 3: Pixel Tolerance Regression (RMS <= 15.0 + pytest-mpl compatibility)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("case_id", CASE_IDS)
def test_layer3_pixel_tolerance_rms(case_id: str, golden_bundle: dict[str, dict[str, Any]]):
    rec = golden_bundle[case_id]
    assert rec["baseline_png"].is_file(), f"Baseline missing for {case_id}"
    assert rec["rms"] <= RMS_TOLERANCE, (
        f"Layer 3 pixel regression in {case_id}: RMS={rec['rms']:.2f} > tolerance {RMS_TOLERANCE}"
    )


@pytest.mark.parametrize(
    "case_id",
    [
        pytest.param(
            cid,
            id=cid,
            marks=pytest.mark.mpl_image_compare(
                baseline_dir="baselines",
                filename=f"{cid}.png",
                tolerance=RMS_TOLERANCE,
                savefig_kwargs={"dpi": BASELINE_DPI, "facecolor": "white"},
            ),
        )
        for cid in CASE_IDS
    ],
)
def test_layer3_pytest_mpl_compare(case_id: str):
    """Native pytest-mpl hook (activates full image diff when run with --mpl)."""
    res = build_golden_case(case_id)
    return res.fig


# ---------------------------------------------------------------------------
# LAYER 4: Visual Quality Metadata Check (never conflates pixel identity with quality)
# ---------------------------------------------------------------------------
def test_layer4_visual_quality_metadata(golden_bundle: dict[str, dict[str, Any]], tmp_path: Path):
    records = []
    for cid in CASE_IDS:
        rec = golden_bundle[cid]
        geo = rec["geo"]
        records.append(
            {
                "case_id": cid,
                "dimension": rec["dimension"],
                "venue": rec["venue"],
                "synthetic_data": rec["synthetic"],
                "width_mm": rec["measured_width_mm"],
                "height_mm": rec["measured_height_mm"],
                "text_count": geo.get("text_count", 0),
                "axes_count": geo.get("axes_count", 0),
                "geometry_counts": geo.get("counts", {}),
                "pixel_rms_vs_baseline": rec["rms"],
                "svg_text_mode": rec["svg_preflight"]["text_mode"] if rec["svg_preflight"] else None,
                "pdf_font_count": len(rec["pdf_preflight"]["fonts"]) if rec["pdf_preflight"] else 0,
            }
        )

    summary = {
        "schema": "scifig.golden_quality_summary/3.0",
        "total_cases": len(records),
        "pixel_identity_is_not_quality": True,
        "notes": (
            "Layer 3 RMS measures regression stability against synthetic baselines; "
            "visual quality improvements intentionally shift pixels and are audited via "
            "Layers 1-2 + blind visual review, never by pixel identity alone."
        ),
        "cases": records,
    }
    out_json = tmp_path / "golden_quality_summary.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    parsed = json.loads(out_json.read_text(encoding="utf-8"))
    assert parsed["total_cases"] == 22
    assert parsed["pixel_identity_is_not_quality"] is True
    assert all(c["geometry_counts"]["ERROR"] == 0 for c in parsed["cases"])
    assert all(c["pixel_rms_vs_baseline"] <= RMS_TOLERANCE for c in parsed["cases"])
