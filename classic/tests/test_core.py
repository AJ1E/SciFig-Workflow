"""Core unit tests for scifig v2.0.0: paths, fonts, colors, styles, layout, stats."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest

import scifig
from scifig import (
    PROJECT_ROOT,
    use_style,
    style_context,
    list_styles,
    get_palette,
    list_palettes,
    get_semantic_style,
    contrast_ratio,
    setup_figure,
    add_panel_labels,
    mm_to_in,
    in_to_mm,
    get_journal_spec,
    bootstrap_ci,
    paired_bootstrap_diff,
    holm_bonferroni,
    ecdf_xy,
    performance_profile,
    probability_of_improvement,
    summarize_seeds,
)
from scifig.fonts import list_installed_scientific_fonts, check_font_glyphs


def test_version_and_root():
    assert scifig.__version__ == "4.0.0"
    assert (PROJECT_ROOT / "config" / "ai_policies.yaml").is_file()
    assert (PROJECT_ROOT / "profiles" / "en_ieee_paper.yaml").is_file()
    assert (PROJECT_ROOT / "assets" / "svg_primitives" / "index.yaml").is_file()
    assert (PROJECT_ROOT / "assets" / "cetz_lib" / "scifig_diagrams.typ").is_file()


def test_all_11_styles_load_and_restore():
    styles = list_styles()
    assert len(styles) >= 11
    expected = {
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
    assert expected.issubset(set(styles.keys()))

    orig_dpi = matplotlib.rcParams["savefig.dpi"]
    for name in expected:
        with style_context(name, cjk=True):
            assert matplotlib.rcParams["pdf.fonttype"] == 42
            assert matplotlib.rcParams["axes.unicode_minus"] is True
    assert matplotlib.rcParams["savefig.dpi"] == orig_dpi


def test_scienceplots_integration_with_cjk():
    cfg = use_style("ieee_inspired", cjk=True, scienceplots_base=["science", "no-latex"])
    assert isinstance(cfg, dict)
    assert matplotlib.rcParams["pdf.fonttype"] == 42


def test_palettes_and_semantics():
    pals = list_palettes()
    assert "okabe_ito" in pals["categorical"]
    assert "scifig_v1" in pals["categorical"]
    assert len(get_palette("okabe_ito", "categorical")) == 8
    assert get_palette("batlow", "sequential") is not None
    assert get_palette("vik", "diverging") is not None
    assert get_palette("romao", "cyclic") is not None

    for key in ("truth", "observation", "KF", "EKF", "UKF", "PF", "AKF", "FedAvg", "FedProx", "SCAFFOLD", "MOON"):
        st = get_semantic_style(key)
        assert "color" in st and st["color"].startswith("#")
    assert contrast_ratio("#09699E", "#FFFFFF") > 4.5


def test_fonts_and_glyphs():
    installed = list_installed_scientific_fonts()
    assert isinstance(installed, dict) and len(installed) > 0
    glyph_info = check_font_glyphs()
    assert isinstance(glyph_info, dict)


def test_layout_and_journal_specs():
    assert pytest.approx(in_to_mm(mm_to_in(140.0)), rel=1e-6) == 140.0
    nat = get_journal_spec("nature")
    assert nat["widths_mm"]["single"] == 89.0
    assert nat["widths_mm"]["double"] == 183.0
    ieee = get_journal_spec("ieee")
    assert ieee["widths_mm"]["single"] == 88.9
    assert ieee["widths_mm"]["double"] == 182.0

    fig, axs = setup_figure(1, 2, width_mm=140.0, height_mm=65.0, style="chinese_academic", cjk=True)
    w_mm = in_to_mm(fig.get_figwidth())
    assert abs(w_mm - 140.0) < 0.5
    labels = add_panel_labels(axs, style="lowercase_bold")
    assert len(labels) == 2
    plt.close(fig)


def test_statistics_estimators():
    rng = np.random.default_rng(123)
    a = rng.normal(1.0, 0.2, size=40)
    b = rng.normal(0.5, 0.2, size=40)

    est, lo, hi = bootstrap_ci(a, n_resamples=1000, seed=42)
    assert lo < est < hi

    md, dlo, dhi = paired_bootstrap_diff(a, b, n_resamples=1000, seed=42)
    assert dlo < md < dhi and dlo > 0

    adj = holm_bonferroni([0.005, 0.02, 0.04, 0.20])
    assert len(adj) == 4 and adj[0] <= adj[1] <= adj[2] <= adj[3] <= 1.0

    xs, ys = ecdf_xy(a)
    assert len(xs) == len(a) and ys[-1] == pytest.approx(1.0)

    scores = np.array([[0.8, 0.9, 0.7], [0.6, 0.7, 0.5]])
    prof = performance_profile(scores, [0.5, 0.75, 0.95])
    assert prof[0] >= prof[1] >= prof[2]

    poi = probability_of_improvement(a, b)
    if isinstance(poi, dict):
        val = poi.get("probability", poi.get("p_improvement", poi.get("estimate")))
    elif isinstance(poi, tuple):
        val = poi[0]
    else:
        val = poi
    assert val > 0.7

    curves = rng.normal(0.8, 0.05, size=(5, 20))
    c, l, h = summarize_seeds(curves, mode="ci95", n_resamples=300, seed=42)
    assert c.shape == (20,) and np.all(l <= c) and np.all(c <= h)
