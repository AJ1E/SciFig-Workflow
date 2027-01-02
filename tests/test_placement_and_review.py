"""Tests for Core Upgrade 5 (placement & Word/LaTeX verification) and Core Upgrade 7 (candidates & blind review)."""
from __future__ import annotations

import json
from pathlib import Path
import zipfile

from PIL import Image, PngImagePlugin
import pytest

from scifig_workflow.blind_review import (
    DEFAULT_COMPREHENSION_TASKS,
    prepare_blind_review,
    summarize_blind_review,
)
from scifig_workflow.candidates import (
    generate_candidates,
    structural_fingerprint,
    validate_structural_diversity,
)
from scifig_workflow.placement import (
    PLACEMENT_PROFILES,
    audit_placement,
    compute_placement_scaling,
    read_docx_layout,
    resolve_latex_width,
)
from scifig_workflow.workflow import plot as render_plot


def _write_synthetic_docx(
    path: Path,
    *,
    page_w_twips: int = 11906,   # 210.0 mm
    page_h_twips: int = 16838,   # 297.0 mm
    left_twips: int = 1800,      # 31.75 mm
    right_twips: int = 1800,     # 31.75 mm
    top_twips: int = 1440,       # 25.4 mm
    bottom_twips: int = 1440,    # 25.4 mm
    gutter_twips: int = 0,
    cols: int = 1,
    col_space_twips: int = 720,
) -> Path:
    cols_xml = f'<w:cols w:num="{cols}" w:space="{col_space_twips}" w:equalWidth="1"/>'
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        "<w:p><w:r><w:t>Placement layout test.</w:t></w:r></w:p>"
        "<w:sectPr>"
        f'<w:pgSz w:w="{page_w_twips}" w:h="{page_h_twips}"/>'
        f'<w:pgMar w:top="{top_twips}" w:right="{right_twips}" w:bottom="{bottom_twips}" '
        f'w:left="{left_twips}" w:header="720" w:footer="720" w:gutter="{gutter_twips}"/>'
        f"{cols_xml}"
        "</w:sectPr>"
        "</w:body>"
        "</w:document>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
    return path


def _write_benchmark_csv(path: Path) -> Path:
    content = "\n".join([
        "step,method,score,low,high",
        "10,Baseline,0.62,0.58,0.66",
        "20,Baseline,0.70,0.66,0.74",
        "30,Baseline,0.74,0.71,0.77",
        "40,Baseline,0.76,0.73,0.79",
        "10,Proposed,0.68,0.65,0.71",
        "20,Proposed,0.79,0.76,0.82",
        "30,Proposed,0.86,0.83,0.89",
        "40,Proposed,0.90,0.88,0.92",
        "10,Ablation,0.65,0.61,0.69",
        "20,Ablation,0.74,0.70,0.78",
        "30,Ablation,0.80,0.77,0.83",
        "40,Ablation,0.83,0.80,0.86",
    ]) + "\n"
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def _write_categorical_csv(path: Path) -> Path:
    content = "\n".join([
        "dataset,method,accuracy,low,high",
        "CIFAR-10,MethodA,91.2,90.1,92.3",
        "CIFAR-10,MethodB,94.5,93.8,95.2",
        "ImageNet,MethodA,76.4,75.5,77.3",
        "ImageNet,MethodB,80.1,79.2,81.0",
        "Medical,MethodA,84.0,82.6,85.4",
        "Medical,MethodB,88.3,87.1,89.5",
    ]) + "\n"
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


# ---------------------------------------------------------------------------
# Module 1: placement.py
# ---------------------------------------------------------------------------


def test_placement_profiles_complete():
    expected = {
        "chinese_a4_146_5",
        "ieee_single",
        "ieee_double",
        "acm_single",
        "acm_double",
        "nature_single",
        "nature_1_5",
        "nature_double",
        "neurips_iclr",
        "icml_single",
        "icml_double",
        "cvpr_single",
        "cvpr_double",
        "siam_full",
    }
    assert expected.issubset(PLACEMENT_PROFILES.keys())
    assert PLACEMENT_PROFILES["chinese_a4_146_5"]["width_mm"] == pytest.approx(146.5)
    assert PLACEMENT_PROFILES["chinese_a4_146_5"]["half_width_mm"] == pytest.approx(70.0)
    assert PLACEMENT_PROFILES["nature_single"]["min_font_pt"] == pytest.approx(5.0)
    assert PLACEMENT_PROFILES["ieee_single"]["width_mm"] == pytest.approx(88.9)


def test_read_docx_layout_a4_146_5_and_twocolumn(tmp_path: Path):
    # A4 210x297 mm with 31.75 mm left/right margins -> 146.5 mm textwidth
    docx_a4 = _write_synthetic_docx(tmp_path / "a4.docx")
    layout = read_docx_layout(docx_a4)
    assert layout["section_count"] == 1
    assert layout["page_width_mm"] == pytest.approx(210.0, abs=0.05)
    assert layout["page_height_mm"] == pytest.approx(297.0, abs=0.05)
    assert layout["margin_left_mm"] == pytest.approx(31.75, abs=0.02)
    assert layout["margin_right_mm"] == pytest.approx(31.75, abs=0.02)
    assert layout["text_width_mm"] == pytest.approx(146.5, abs=0.05)
    assert layout["column_width_mm"] == pytest.approx(146.5, abs=0.05)
    assert layout["columns"] == 1

    # 2-column with 12.7 mm (720 twips) column spacing
    docx_2col = _write_synthetic_docx(tmp_path / "twocol.docx", cols=2, col_space_twips=720)
    layout2 = read_docx_layout(docx_2col)
    assert layout2["columns"] == 2
    assert layout2["column_spacing_mm"] == pytest.approx(12.7, abs=0.02)
    assert layout2["column_width_mm"] == pytest.approx((146.5 - 12.7) / 2.0, abs=0.05)


def test_resolve_latex_width_expressions():
    r1 = resolve_latex_width(r"0.95\linewidth", textwidth_mm=146.5)
    assert r1["target_width_mm"] == pytest.approx(0.95 * 146.5, abs=1e-3)

    r2 = resolve_latex_width(r"\columnwidth", textwidth_mm=182.0, columnwidth_mm=88.9)
    assert r2["target_width_mm"] == pytest.approx(88.9, abs=1e-3)

    r3 = resolve_latex_width("3.5in")
    assert r3["target_width_mm"] == pytest.approx(88.9, abs=1e-3)

    r4 = resolve_latex_width("146.5mm")
    assert r4["target_width_mm"] == pytest.approx(146.5, abs=1e-3)

    # Exact TeX pt = 1 / 72.27 in
    r5 = resolve_latex_width("252pt")
    assert r5["target_width_mm"] == pytest.approx(252.0 * 25.4 / 72.27, abs=1e-3)

    r6 = resolve_latex_width(r"0.48\textwidth", textwidth_mm=146.5)
    assert r6["target_width_mm"] == pytest.approx(0.48 * 146.5, abs=1e-3)

    with pytest.raises(ValueError):
        resolve_latex_width("invalid_width")


def test_compute_placement_scaling_shrink_flags_error():
    # 182 mm -> 88.9 mm shrinks 9 pt -> ~4.396 pt (< 5.0 pt => ERROR!)
    res = compute_placement_scaling(
        source_width_mm=182.0,
        target_width_mm=88.9,
        source_min_font_pt=9.0,
        source_min_stroke_pt=0.4,
        profile="ieee_single",
    )
    assert res["scale_factor"] == pytest.approx(88.9 / 182.0, abs=1e-4)
    assert res["effective_font_pt"] == pytest.approx(9.0 * 88.9 / 182.0, abs=0.02)
    assert res["effective_font_pt"] < 5.0
    assert res["passed"] is False
    severities = {i["code"]: i["severity"] for i in res["issues"]}
    assert severities["effective_font_below_5pt"] == "error"
    assert severities["effective_stroke_too_thin"] == "warning"

    # Native 1:1 scaling at 146.5 mm with 8 pt text and 0.6 pt stroke passes cleanly
    ok = compute_placement_scaling(
        source_width_mm=146.5,
        target_width_mm=146.5,
        source_min_font_pt=8.0,
        source_min_stroke_pt=0.6,
        profile="chinese_a4_146_5",
    )
    assert ok["passed"] is True
    assert ok["issues"] == []


def test_audit_placement_pre_manuscript_honesty(tmp_path: Path):
    csv_path = _write_benchmark_csv(tmp_path / "bench.csv")
    fig_dir = tmp_path / "fig_out"
    render_plot(
        csv_path,
        x="step",
        y="score",
        group="method",
        low="low",
        high="high",
        kind="error_band",
        width_mm=146.5,
        dpi=150,
        out=fig_dir,
    )
    docx_a4 = _write_synthetic_docx(tmp_path / "a4.docx")

    pdf_audit = audit_placement(fig_dir / "figure.pdf", docx_path=docx_a4)
    assert pdf_audit["verification_status"] == "pdf_inspected_pre_manuscript"
    assert pdf_audit["manuscript_verified"] is False
    assert pdf_audit["target_width_mm"] == pytest.approx(146.5, abs=0.1)
    assert pdf_audit["font_audit"]["all_embedded"] is True

    png_audit = audit_placement(fig_dir / "figure.png", latex_expr=r"0.95\linewidth", profile="chinese_a4_146_5")
    assert png_audit["verification_status"] != "manuscript_verified"
    assert png_audit["manuscript_verified"] is False
    assert any(w["code"] == "word_png_downsampling_risk" for w in png_audit["word_rasterization_warnings"])

    svg_audit = audit_placement(fig_dir / "outlined.svg", profile="chinese_a4_146_5")
    assert svg_audit["verification_status"] != "manuscript_verified"
    assert svg_audit["manuscript_verified"] is False


# ---------------------------------------------------------------------------
# Module 3: candidates.py
# ---------------------------------------------------------------------------


def test_structural_fingerprint_rejects_recolor_clones():
    spec_a = {
        "kind": "error_band",
        "x": "step",
        "y": "score",
        "group": "method",
        "facet": None,
        "orientation": "vertical",
        "legend_strategy": "shared_top",
        "has_table_companion": False,
        "panel_layout": "single",
        "theme": "paper",
        "colors": ["#155b91", "#b24914"],
        "font": "DejaVu Sans",
    }
    spec_recolored = {
        **spec_a,
        "theme": "mono",
        "colors": ["#000000", "#666666"],
        "font": "Arial",
    }
    assert structural_fingerprint(spec_a) == structural_fingerprint(spec_recolored)

    check = validate_structural_diversity([spec_a, spec_recolored], strict=False)
    assert check["all_distinct"] is False
    assert check["duplicate_pairs"] == [(0, 1)]

    with pytest.raises(ValueError, match="recoloring"):
        validate_structural_diversity([spec_a, spec_recolored], strict=True)


def test_generate_candidates_produces_structurally_distinct_rendered_designs(tmp_path: Path):
    csv_path = _write_benchmark_csv(tmp_path / "bench.csv")
    out_dir = tmp_path / "candidates"
    res = generate_candidates(
        csv_path,
        x="step",
        y="score",
        group="method",
        low="low",
        high="high",
        width_mm=146.5,
        count=3,
        out_dir=out_dir,
        dpi=150,
    )
    assert res["count"] == 3
    assert res["all_structurally_distinct"] is True
    assert len(set(res["unique_fingerprints"])) == 3

    for cand in res["candidates"]:
        assert cand["rendered"] is True
        assert Path(cand["preview_path"]).is_file()
        assert Path(cand["artifacts"]["figure_pdf"]).is_file()
        assert isinstance(cand["live_audit_issue_count"], int)

    # Candidate 3 is a hybrid summary plot + companion three-line table
    hybrid = [c for c in res["candidates"] if c["spec"]["has_table_companion"]]
    assert len(hybrid) == 1
    assert Path(hybrid[0]["artifacts"]["companion_table_png"]).is_file()
    assert Path(hybrid[0]["artifacts"]["composite_png"]).is_file()

    # Categorical dataset also produces >=2 distinct designs
    cat_csv = _write_categorical_csv(tmp_path / "cat.csv")
    cat_res = generate_candidates(
        cat_csv,
        x="dataset",
        y="accuracy",
        group="method",
        low="low",
        high="high",
        count=3,
        out_dir=tmp_path / "cat_candidates",
        dpi=150,
    )
    assert cat_res["count"] >= 2
    assert len(set(cat_res["unique_fingerprints"])) == cat_res["count"]


# ---------------------------------------------------------------------------
# Module 4: blind_review.py
# ---------------------------------------------------------------------------


def _make_tagged_png(path: Path, color: tuple[int, int, int], secret_note: str) -> Path:
    im = Image.new("RGB", (320, 200), color)
    meta = PngImagePlugin.PngInfo()
    meta.add_text("GeneratorSecret", secret_note)
    im.save(path, format="PNG", pnginfo=meta)
    return path


def test_blind_review_isolation_metadata_strip_and_honest_aggregation(tmp_path: Path):
    assert len(DEFAULT_COMPREHENSION_TASKS) == 9
    img1 = _make_tagged_png(tmp_path / "alpha.png", (230, 240, 250), "SECRET_MODEL_CLAUDE")
    img2 = _make_tagged_png(tmp_path / "beta.png", (250, 235, 230), "SECRET_MODEL_GEMINI")

    candidates = [
        {
            "candidate_id": "cand_secret_overlay_v1",
            "image_path": str(img1),
            "design_name": "Overlay Secret Name",
            "generator": "internal_gen_alpha",
            "scores": {"audit": 99},
        },
        {
            "candidate_id": "cand_secret_small_multiples_v2",
            "image_path": str(img2),
            "design_name": "Small Multiples Secret Name",
            "generator": "internal_gen_beta",
            "scores": {"audit": 88},
        },
    ]

    prep = prepare_blind_review(
        candidates,
        out_dir=tmp_path / "blind",
        figure_id="fig_01",
        seed=7,
        include_swap=True,
    )

    sealed_key_path = Path(prep["sealed_key_path"])
    reviewer_prompt_path = Path(prep["reviewer_prompt_path"])
    assert sealed_key_path.parent.name == "coordinator"
    assert reviewer_prompt_path.parent.name == "reviewer"

    # Zero leakage into reviewer_prompt.json
    prompt_text = reviewer_prompt_path.read_text(encoding="utf-8")
    for secret in (
        "cand_secret_overlay_v1",
        "cand_secret_small_multiples_v2",
        "Overlay Secret Name",
        "internal_gen_alpha",
        "SECRET_MODEL_CLAUDE",
    ):
        assert secret not in prompt_text

    # PNG text metadata stripped in reviewer copies
    for opt_path in prep["option_files"].values():
        with Image.open(opt_path) as im:
            assert "GeneratorSecret" not in im.info

    # Original and swapped equal-scale side-by-side pairs exist
    assert any(p.endswith("_orig.png") for p in prep["pair_files"])
    assert any(p.endswith("_swap.png") for p in prep["pair_files"])

    # Empty responses -> honest pending status, NEVER passed!
    pending = summarize_blind_review(sealed_key_path, [])
    assert pending["visual_review_status"] == "pending_visual_review"
    assert pending["passed"] is False
    assert pending["winner"] is None

    # Reject image_inspected=False
    bad_resp = {
        "reviewer_model": "text-only-llm",
        "image_inspected": False,
        "comprehension_answers": {"research_question": "Guessed without seeing"},
        "preference": "Option A",
        "evidence": ["None"],
        "deductions": [],
    }
    with pytest.raises(ValueError, match="image_inspected"):
        summarize_blind_review(sealed_key_path, [bad_resp], strict=True)

    quarantined = summarize_blind_review(sealed_key_path, [bad_resp], strict=False)
    assert quarantined["visual_review_status"] == "pending_visual_review"
    assert quarantined["passed"] is False
    assert len(quarantined["rejected_responses"]) == 1

    # Consistent reviewer across orig and swap -> unsealed winner
    sealed = json.loads(sealed_key_path.read_text(encoding="utf-8"))
    expected_winner = sealed["option_to_candidate"]["Option A"]["candidate_id"]
    consistent_responses = [
        {
            "reviewer_id": "rev_1",
            "reviewer_model": "vision-model-alpha",
            "image_inspected": True,
            "pair_id": "pair_A_vs_B",
            "presentation": "orig",
            "comprehension_answers": {"research_question": "Compares convergence across methods"},
            "preference": "Option A",
            "evidence": ["Cleaner label separation at print size."],
            "deductions": [],
        },
        {
            "reviewer_id": "rev_1",
            "reviewer_model": "vision-model-alpha",
            "image_inspected": True,
            "pair_id": "pair_A_vs_B",
            "presentation": "swap",
            "comprehension_answers": {"research_question": "Compares convergence across methods"},
            "preference": "Option A",
            "evidence": ["Still clearer after left/right swap."],
            "deductions": [],
        },
    ]
    summary_ok = summarize_blind_review(sealed_key_path, consistent_responses)
    assert summary_ok["visual_review_status"] == "completed"
    assert summary_ok["passed"] is True
    assert summary_ok["winner"] == expected_winner
    assert summary_ok["swap_consistency"]["consistent_pairs"] == 1
    assert summary_ok["swap_consistency"]["position_bias_detected"] is False
    assert any(d["reviewer_model"] == "vision-model-alpha" for d in summary_ok["reviewer_disclosures"])

    # Inconsistent orig vs swap (position bias!) -> flagged and invalidated
    biased_responses = [
        {
            "reviewer_id": "rev_biased",
            "reviewer_model": "vision-model-beta",
            "image_inspected": True,
            "pair_id": "pair_A_vs_B",
            "presentation": "orig",
            "comprehension_answers": {"research_question": "Compares methods"},
            "preference": "Option A",
            "evidence": ["Picked left panel in orig."],
            "deductions": [],
        },
        {
            "reviewer_id": "rev_biased",
            "reviewer_model": "vision-model-beta",
            "image_inspected": True,
            "pair_id": "pair_A_vs_B",
            "presentation": "swap",
            "comprehension_answers": {"research_question": "Compares methods"},
            "preference": "Option B",
            "evidence": ["Picked left panel again after swap."],
            "deductions": [],
        },
    ]
    summary_biased = summarize_blind_review(sealed_key_path, biased_responses)
    assert summary_biased["swap_consistency"]["position_bias_detected"] is True
    assert summary_biased["swap_consistency"]["inconsistent_pairs"] == 1
    assert summary_biased["winner"] is None
    assert summary_biased["passed"] is False


# ---------------------------------------------------------------------------
# Module 2: classic/src/scifig/documents/placement_verify.py
# ---------------------------------------------------------------------------


def test_placement_verify_honest_unverified_when_tools_missing(tmp_path: Path, monkeypatch):
    placement_verify = pytest.importorskip("scifig.documents.placement_verify")

    dummy_png = _make_tagged_png(tmp_path / "fig.png", (245, 245, 245), "none")
    monkeypatch.setattr(
        placement_verify,
        "word_com_health",
        lambda: {"available": False, "com_available": False, "error": "Word COM disabled in test"},
    )
    res_w = placement_verify.verify_figure_in_word(dummy_png, out_dir=tmp_path / "w_unavail")
    assert res_w["status"] == "unverified"
    assert res_w["capability_missing"] == "microsoft_word_com"
    assert res_w["passed"] is False

    monkeypatch.setattr(placement_verify, "resolve_tex_tool", lambda engine: None)
    res_l = placement_verify.verify_figure_in_latex(dummy_png, out_dir=tmp_path / "l_unavail")
    assert res_l["status"] == "unverified"
    assert res_l["capability_missing"] == "tex_live"
    assert res_l["passed"] is False


def test_live_word_and_latex_placement_smoke(tmp_path: Path):
    placement_verify = pytest.importorskip("scifig.documents.placement_verify")
    from scifig.documents.latex_engine import resolve_tex_tool
    from scifig.documents.word_com import word_com_health

    verify_figure_in_latex = placement_verify.verify_figure_in_latex
    verify_figure_in_word = placement_verify.verify_figure_in_word

    csv_path = _write_benchmark_csv(tmp_path / "bench.csv")
    fig_dir = tmp_path / "rendered_fig"
    # Use plain line plot (opaque outlined.svg with zero alpha fills) for crisp Word vector test
    render_plot(
        csv_path,
        x="step",
        y="score",
        group="method",
        low="low",
        high="high",
        kind="line",
        width_mm=146.5,
        dpi=200,
        out=fig_dir,
    )

    com = word_com_health()
    if com.get("available"):
        word_res = verify_figure_in_word(
            fig_dir / "outlined.svg",
            out_dir=tmp_path / "word_verify",
            width_mm=146.5,
            caption="不同方法在迭代步数上的收敛精度对比（全幅 146.5 mm 验证）",
            render_dpi=150,
        )
        assert word_res["status"] == "verified"
        assert word_res["verification_status"] == "manuscript_verified"
        assert Path(word_res["docx_path"]).is_file()
        assert Path(word_res["pdf_path"]).is_file()
        assert len(word_res["page_pngs"]) >= 1
        assert all(Path(p).is_file() for p in word_res["page_pngs"])
        assert len(word_res["grayscale_pngs"]) >= 1
        assert word_res["vector_count"] > 0
        assert word_res["layout_audit"] is not None
        assert word_res["glyph_check"]["passed"] is True
        assert word_res["clipping_detected"] is False
        assert word_res["figure_caption_split"] is False

    if resolve_tex_tool("xelatex") is not None:
        latex_res = verify_figure_in_latex(
            fig_dir / "figure.pdf",
            out_dir=tmp_path / "latex_verify",
            width_expr=r"0.95\linewidth",
            textwidth_mm=146.5,
            caption="不同方法在迭代步数上的收敛精度对比（XeLaTeX 验证）",
            engine="xelatex",
            render_dpi=150,
        )
        assert latex_res["status"] == "verified"
        assert latex_res["verification_status"] == "manuscript_verified"
        assert Path(latex_res["tex_path"]).is_file()
        assert Path(latex_res["pdf_path"]).is_file()
        assert len(latex_res["page_pngs"]) >= 1
        assert all(Path(p).is_file() for p in latex_res["page_pngs"])
        assert latex_res["layout_audit"] is not None
        assert latex_res["passed"] is True
