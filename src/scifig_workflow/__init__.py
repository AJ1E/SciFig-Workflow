"""Reproducible scientific visualization, narrative planning, density/science audits, and placement checks."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("scifig-workflow")
except PackageNotFoundError:  # pragma: no cover - uninstalled source tree
    __version__ = "4.0.0"

from .audit import audit_figure, inspect_file
from .blind_review import DEFAULT_COMPREHENSION_TASKS, prepare_blind_review, summarize_blind_review
from .candidates import generate_candidates, structural_fingerprint, validate_structural_diversity
from .density import DENSITY_PROFILES, apply_safe_reflow, inspect_density, propose_refactors
from .diagnose import diagnose
from .pipeline import EXECUTION_MODES, load_workflow_config, run_pipeline
from .placement import (
    PLACEMENT_PROFILES,
    audit_placement,
    compute_placement_scaling,
    read_docx_layout,
    resolve_latex_width,
)
from .planning import (
    FigurePlan,
    PaperStyleContract,
    REQUIRED_PLAN_FIELDS,
    check_paper_contract_drift,
    init_plan,
    route_content,
    validate_plan,
)
from .provenance import verify
from .recommend import recommend
from .schematics import render_chart, render_schematic, render_three_line_table
from .science_audit import audit_science, compute_rubric
from .selector import CHART_CATALOG, PROHIBITED_PATTERNS, check_prohibited_design, select_chart
from .visual_system import (
    ACADEMIC_STYLES,
    audit_accessibility,
    get_academic_style,
    series_encoding,
    simulate_cvd_and_grayscale,
)
from .workflow import gallery, plot

__all__ = [
    "__version__",
    # Core v0.x–v4.0 compatible API
    "diagnose",
    "recommend",
    "verify",
    "gallery",
    "plot",
    "audit_figure",
    "inspect_file",
    # OpenSciFig 4.0 Scientific Narrative & Paper Contract
    "FigurePlan",
    "PaperStyleContract",
    "REQUIRED_PLAN_FIELDS",
    "init_plan",
    "validate_plan",
    "route_content",
    "check_paper_contract_drift",
    # Information Density & Safe Reflow
    "DENSITY_PROFILES",
    "inspect_density",
    "propose_refactors",
    "apply_safe_reflow",
    # 26-Type Selector & Schematics / Three-Line Tables
    "CHART_CATALOG",
    "PROHIBITED_PATTERNS",
    "select_chart",
    "check_prohibited_design",
    "render_chart",
    "render_schematic",
    "render_three_line_table",
    # Visual Language & Accessibility
    "ACADEMIC_STYLES",
    "get_academic_style",
    "series_encoding",
    "audit_accessibility",
    "simulate_cvd_and_grayscale",
    # Scientific & Statistical Audit + 100-Pt Rubric
    "audit_science",
    "compute_rubric",
    # Placement & Scaling
    "PLACEMENT_PROFILES",
    "read_docx_layout",
    "resolve_latex_width",
    "compute_placement_scaling",
    "audit_placement",
    # Multi-Design Candidates & Blind Review
    "structural_fingerprint",
    "validate_structural_diversity",
    "generate_candidates",
    "DEFAULT_COMPREHENSION_TASKS",
    "prepare_blind_review",
    "summarize_blind_review",
    # Unified Pipeline & Execution Modes
    "EXECUTION_MODES",
    "load_workflow_config",
    "run_pipeline",
]
