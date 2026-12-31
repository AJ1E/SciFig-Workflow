"""Local benchmark paper case library, failure anti-pattern KB & search engine.

SciFig Classic (:mod:`scifig.reference`) provides a zero-cloud,
zero-vector-DB retrieval and preference-logging layer backed by structured YAML
files under ``.scifig/knowledge/`` and an in-memory (or optionally
disk-cached ``.scifig/knowledge/.cache.db``) SQLite FTS5 BM25 index:

* :func:`load_paper_cases` — loads cross-disciplinary benchmark paper cases,
  filtering strictly to ``verification_status == "verified"`` by default.
* :func:`search_references` — ranks relevant benchmark figure precedents and
  attaches actionable design lessons plus applicable SciFig templates and
  composable v3 primitives.
* :func:`search_failure_cases` — retrieves verified plotting/statistical/export
  anti-patterns and fix recipes before rendering.
* :func:`record_user_preference` — persists historical design choices to
  ``.scifig/knowledge/user_preferences.yaml``, enforcing strict separation between
  ``source="user_selected"`` and ``source="agent_recommended"``.
"""

from __future__ import annotations

import argparse
import copy
import datetime as _dt
import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from .paths import PROJECT_ROOT, _YAML_CACHE, load_yaml_file

__all__ = [
    "KNOWLEDGE_DIR",
    "PAPER_CASES_PATH",
    "FAILURE_CASES_PATH",
    "USER_PREFERENCES_PATH",
    "DEFAULT_CACHE_DB_PATH",
    "ALLOWED_PREFERENCE_SOURCES",
    "REQUIRED_PAPER_FIELDS",
    "load_paper_cases",
    "load_failure_cases",
    "load_user_preferences",
    "search_references",
    "search_failure_cases",
    "record_user_preference",
    "get_knowledge_summary",
]

KNOWLEDGE_DIR: Path = Path(".scifig") / "knowledge"
PAPER_CASES_PATH: Path = KNOWLEDGE_DIR / "paper_cases.yaml"
FAILURE_CASES_PATH: Path = KNOWLEDGE_DIR / "failure_cases.yaml"
USER_PREFERENCES_PATH: Path = KNOWLEDGE_DIR / "user_preferences.yaml"
DEFAULT_CACHE_DB_PATH: Path = KNOWLEDGE_DIR / ".cache.db"

ALLOWED_PREFERENCE_SOURCES: tuple[str, str] = ("user_selected", "agent_recommended")

REQUIRED_PAPER_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "authors",
    "year",
    "venue",
    "doi",
    "url",
    "figure_ref",
    "research_question",
    "chart_types",
    "domains",
    "tags",
    "design_highlights",
    "reusable_techniques",
    "has_public_code",
    "code_url",
    "license_or_terms",
    "verification_status",
    "visually_inspected",
    "verified_date",
)

_SEVERITY_WEIGHT: dict[str, float] = {
    "veto": 4.0,
    "critical": 3.0,
    "major": 2.0,
    "moderate": 1.0,
    "minor": 0.5,
}

# Bilingual & acronym synonym map for query and filter normalization.
_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "fl": ("federated", "federated_learning", "non_iid", "fedavg", "fedprox", "moon"),
    "federated": ("federated_learning", "non_iid", "communication"),
    "联邦": ("federated", "federated_learning", "non_iid"),
    "联邦学习": ("federated", "federated_learning", "non_iid", "communication"),
    "kf": ("kalman", "kalman_filter", "state_estimation", "covariance", "ekf"),
    "ekf": ("kalman", "kalman_filter", "state_estimation"),
    "ukf": ("kalman", "kalman_filter", "state_estimation"),
    "adaptive_filter": ("kalman", "kalman_filter", "state_estimation", "covariance"),
    "kalman": ("kalman_filter", "state_estimation", "covariance", "trajectory"),
    "卡尔曼": ("kalman", "kalman_filter", "state_estimation", "covariance"),
    "卡尔曼滤波": ("kalman", "kalman_filter", "state_estimation", "covariance"),
    "滤波": ("kalman", "kalman_filter", "state_estimation"),
    "arch": ("architecture", "neural_architecture", "neural_network_architectures", "schematic"),
    "architecture": ("neural_architecture", "neural_network_architectures", "system_architecture", "schematic"),
    "neural": ("neural_architecture", "neural_network_architectures", "deep_learning", "transformer"),
    "神经网络": ("neural", "neural_architecture", "neural_network_architectures", "transformer"),
    "结构图": ("architecture", "schematic", "VectorDiagram"),
    "schematics": ("schematic", "scientific_schematics", "architecture", "flowchart", "block_diagram"),
    "schematic": ("scientific_schematics", "architecture", "flowchart", "block_diagram"),
    "示意图": ("schematic", "scientific_schematics", "architecture", "flowchart"),
    "流程图": ("flowchart", "schematic", "scientific_schematics", "pipeline"),
    "comparison": ("multi_algorithm_comparison", "benchmark", "ranking", "grouped_comparison"),
    "benchmark": ("multi_algorithm_comparison", "ranking", "rliable"),
    "多算法": ("multi_algorithm_comparison", "benchmark", "comparison"),
    "multipanel": ("multi_panel", "multi_panel_layouts", "small_multiples", "gridspec"),
    "panel": ("multi_panel", "multi_panel_layouts", "small_multiples"),
    "多面板": ("multi_panel", "multi_panel_layouts", "small_multiples", "gridspec"),
    "timeseries": ("time_series", "temporal", "anomaly_detection", "forecasting", "multi_track_timeseries"),
    "ts": ("time_series", "anomaly_detection", "forecasting"),
    "时间序列": ("time_series", "anomaly_detection", "forecasting"),
    "时序": ("time_series", "multi_track_timeseries", "shared_time_axis"),
    "异常检测": ("anomaly_detection", "time_series", "vus"),
    "anomaly": ("anomaly_detection", "time_series", "vus"),
    "uncertainty": ("uncertainty_visualization", "confidence_interval", "bootstrap", "error_bars", "covariance", "raincloud"),
    "ci": ("confidence_interval", "bootstrap", "uncertainty_visualization", "forest_plot"),
    "不确定性": ("uncertainty", "uncertainty_visualization", "confidence_interval", "bootstrap"),
    "误差棒": ("error_bar", "error_bars", "sd", "uncertainty_visualization", "bar"),
    "柱状图": ("bar", "grouped_bar", "beyond_bars", "error_bar"),
    "robotics": ("autonomous_driving", "3d_visualization", "slam", "embodied_ai", "trajectory_3d", "scene_3d"),
    "robot": ("robotics", "embodied_ai", "slam", "trajectory"),
    "机器人": ("robotics", "embodied_ai", "slam", "3d_visualization"),
    "自动驾驶": ("autonomous_driving", "robotics", "bev"),
    "3d": ("3d_visualization", "scene_3d", "trajectory_3d", "ellipsoid", "point_cloud"),
    "control": ("control_and_physics", "dynamical_systems", "phase_portrait", "kalman_filter"),
    "physics": ("control_and_physics", "dynamical_systems", "ligo", "field_2d"),
    "控制": ("control", "control_and_physics", "dynamical_systems"),
    "word": ("220ppi", "downsampling", "pdf_a", "export_and_typesetting", "preflight"),
    "字体": ("typography", "noto", "variable_font", "weight_100", "font_size"),
    "配色": ("colormap", "rainbow", "jet", "cvd", "colorblind", "cmcrameri"),
}

_DOMAIN_ALIASES: dict[str, set[str]] = {
    "multi_algorithm_comparison": {"multi_algorithm_comparison", "machine_learning"},
    "multi_algorithm": {"multi_algorithm_comparison"},
    "algorithm_comparison": {"multi_algorithm_comparison"},
    "comparison": {"multi_algorithm_comparison"},
    "neural_arch": {"neural_network_architectures", "deep_learning"},
    "neural_architecture": {"neural_network_architectures", "deep_learning"},
    "neural_network_architectures": {"neural_network_architectures", "deep_learning"},
    "deep_learning": {"deep_learning", "neural_network_architectures"},
    "fl": {"federated_learning"},
    "federated": {"federated_learning"},
    "federated_learning": {"federated_learning"},
    "kalman": {"kalman_filter"},
    "kf": {"kalman_filter"},
    "kalman_filter": {"kalman_filter"},
    "kalman_filtering": {"kalman_filter"},
    "state_estimation": {"kalman_filter"},
    "multi_panel": {"multi_panel_layouts"},
    "multi_panel_layout": {"multi_panel_layouts"},
    "multi_panel_layouts": {"multi_panel_layouts"},
    "time_series": {"time_series", "anomaly_detection"},
    "ts": {"time_series", "anomaly_detection"},
    "anomaly_detection": {"anomaly_detection", "time_series"},
    "time_series_and_anomaly_detection": {"time_series", "anomaly_detection"},
    "uncertainty": {"uncertainty_visualization", "statistics"},
    "uncertainty_visualization": {"uncertainty_visualization", "statistics"},
    "statistics": {"statistics", "uncertainty_visualization"},
    "schematics": {"scientific_schematics"},
    "schematic": {"scientific_schematics"},
    "scientific_schematics": {"scientific_schematics"},
    "architecture": {"scientific_schematics", "neural_network_architectures"},
    "robotics": {"robotics", "autonomous_driving", "3d_visualization"},
    "autonomous_driving": {"autonomous_driving", "robotics"},
    "3d": {"3d_visualization", "robotics"},
    "3d_visualization": {"3d_visualization", "robotics"},
    "control": {"control_and_physics"},
    "physics": {"control_and_physics"},
    "control_and_physics": {"control_and_physics"},
}

_CHART_TYPE_ALIASES: dict[str, set[str]] = {
    "bar": {"bar", "grouped_bar", "error_bar"},
    "grouped_bar": {"bar", "grouped_bar"},
    "line": {"line", "line_error_band", "convergence_curve", "multi_algorithm_line", "time_series"},
    "dot": {"dot_plot", "ranking", "grouped_comparison", "scatter_summary"},
    "dot_plot": {"dot_plot", "ranking", "scatter_summary"},
    "forest": {"forest_plot", "confidence_interval", "paired_difference"},
    "forest_plot": {"forest_plot", "confidence_interval"},
    "raincloud": {"raincloud", "distribution", "violin", "scatter_summary"},
    "distribution": {"distribution", "raincloud", "violin", "boxplot", "quantile_dotplot"},
    "heatmap": {"heatmap", "field_2d", "attention_heatmap", "matrix_sparsity"},
    "schematic": {"schematic", "neural_architecture", "system_architecture", "flowchart", "block_diagram", "geometric_schematic"},
    "architecture": {"neural_architecture", "system_architecture", "schematic"},
    "multi_panel": {"multi_panel", "small_multiples", "multi_track_timeseries"},
    "small_multiples": {"small_multiples", "multi_panel"},
    "time_series": {"time_series", "multi_track_timeseries", "time_series_anomaly"},
    "trajectory": {"trajectory_2d", "trajectory_3d", "phase_portrait_3d"},
    "3d": {"scene_3d", "trajectory_3d", "phase_portrait_3d"},
    "uncertainty": {"uncertainty", "uncertainty_band", "confidence_interval", "line_error_band", "quantile_dotplot", "covariance_ellipse", "consistency_nees"},
}

_DOMAIN_COMPONENT_FALLBACKS: dict[str, tuple[list[str], list[str]]] = {
    "federated_learning": (
        ["32_fl_rounds_accuracy", "33_fl_client_heterogeneity", "34_fl_non_iid_heatmap", "35_fl_comm_cost_perf"],
        ["LineBand", "Distribution", "MatrixMap", "FigureComposer"],
    ),
    "kalman_filter": (
        ["25_state_trajectory", "26_estimation_error", "28_covariance_gain", "30_rmse_comparison", "39_kalman_predict_update"],
        ["Trajectory2D", "ConsistencyDiag", "LineBand", "VectorDiagram"],
    ),
    "neural_network_architectures": (
        ["37_neural_network_arch", "40_data_train_infer_pipeline"],
        ["VectorDiagram", "FigureComposer"],
    ),
    "scientific_schematics": (
        ["36_algorithm_flowchart", "37_neural_network_arch", "40_data_train_infer_pipeline"],
        ["VectorDiagram"],
    ),
    "uncertainty_visualization": (
        ["10_raincloud_summary", "11_forest_plot", "12_paired_diff", "24_multi_seed_rliable"],
        ["IntervalForest", "Distribution", "LineBand"],
    ),
    "multi_algorithm_comparison": (
        ["06_horizontal_dot", "11_forest_plot", "24_multi_seed_rliable", "02_multi_algorithm_line"],
        ["RankDot", "IntervalForest", "LineBand", "FigureComposer"],
    ),
    "time_series": (
        ["01_single_line", "13_ecdf", "27_multidim_states"],
        ["MultiTrackTS", "LineBand", "FigureComposer"],
    ),
    "robotics": (
        ["25_state_trajectory", "29_lorenz_3d", "07_multi_panel"],
        ["Scene3D", "Trajectory2D", "ImageCompare", "FigureComposer"],
    ),
    "control_and_physics": (
        ["29_lorenz_3d", "31_heatmap_contour", "27_multidim_states"],
        ["ControlFreq", "FieldContour", "MultiTrackTS", "Scene3D"],
    ),
    "multi_panel_layouts": (
        ["07_multi_panel"],
        ["FigureComposer"],
    ),
}

# Process-local in-memory FTS5 connection cache keyed by (table_kind, abs_path, mtime_ns, size).
_MEMORY_FTS_CACHE: dict[tuple[str, str, int, int], sqlite3.Connection] = {}

_USER_PREFERENCES_HEADER = """\
# SciFig Classic — Historical Design Preferences & Revision Ledger
# STRICT INTEGRITY RULE:
# - `user_selected` MUST ONLY record explicit choices made or approved by the human user.
# - Automated blind-review winners, heuristic rankings, or agent suggestions MUST be recorded
#   under `agent_recommended` (`source: "agent_recommended"`), NEVER copied into `user_selected`.

"""


# ---------------------------------------------------------------------------
# Normalization & Tokenization Helpers
# ---------------------------------------------------------------------------
def _canon_slug(text: str) -> str:
    """Normalize arbitrary identifiers/phrases into lowercase snake_case."""
    cleaned = re.sub(r"[\s\-/]+", "_", str(text).strip().lower())
    cleaned = re.sub(r"[^0-9a-z_\u4e00-\u9fff]+", "", cleaned)
    return cleaned.strip("_")


def _normalize_tags_arg(tags: str | Sequence[str] | None) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        parts = [t.strip() for t in re.split(r"[,;]+", tags) if t.strip()]
        return [_canon_slug(p) for p in parts if _canon_slug(p)]
    if isinstance(tags, Iterable):
        out: list[str] = []
        for item in tags:
            slug = _canon_slug(str(item))
            if slug:
                out.append(slug)
        return out
    return []


def _tokenize_query(query: str) -> tuple[list[str], list[str]]:
    """Return ``(raw_tokens, expanded_tokens)`` suitable for safe FTS5 matching."""
    if not query or not str(query).strip():
        return [], []
    q_lower = str(query).strip().lower()
    # Extract alphanumeric ASCII words plus contiguous CJK segments.
    raw: list[str] = []
    for match in re.finditer(r"[0-9a-z]+(?:[_\-][0-9a-z]+)*|[\u4e00-\u9fff]+", q_lower):
        tok = match.group(0)
        for sub in re.split(r"[_\-]+", tok):
            if sub and sub not in raw:
                raw.append(sub)
        joined = tok.replace("-", "_")
        if joined and joined not in raw:
            raw.append(joined)

    # Multi-word joined slug check (e.g., "multi-panel" -> "multipanel", "time series" -> "timeseries")
    compact = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", q_lower)
    slug = _canon_slug(q_lower)

    expanded: list[str] = list(raw)
    for probe in (*raw, compact, slug):
        if probe in _SYNONYM_MAP:
            for syn in _SYNONYM_MAP[probe]:
                syn_clean = _canon_slug(syn)
                if syn_clean and syn_clean not in expanded:
                    expanded.append(syn_clean)
                for part in syn_clean.split("_"):
                    if part and len(part) >= 2 and part not in expanded:
                        expanded.append(part)

    return raw, expanded


def _fts_safe_text(values: Any) -> str:
    """Flatten strings/lists into space-separated text with underscore and split forms."""
    if values is None:
        return ""
    if isinstance(values, str):
        items = [values]
    elif isinstance(values, Iterable):
        items = [str(v) for v in values if v is not None]
    else:
        items = [str(values)]
    pieces: list[str] = []
    for item in items:
        pieces.append(item)
        if "_" in item or "-" in item:
            pieces.append(re.sub(r"[_\-]+", " ", item))
    return " ".join(pieces)


def _build_fts_match_expr(tokens: Sequence[str]) -> str:
    """Build a safe SQLite FTS5 prefix OR query from sanitized tokens."""
    clauses: list[str] = []
    for tok in tokens:
        safe = re.sub(r"[^0-9a-z\u4e00-\u9fff_]+", "", tok.lower())
        if not safe:
            continue
        # Prefix match on ASCII tokens >= 2 chars so "arch" matches "architecture"
        if re.fullmatch(r"[0-9a-z_]+", safe) and len(safe) >= 2:
            clauses.append(f'"{safe}"*')
        else:
            clauses.append(f'"{safe}"')
    return " OR ".join(dict.fromkeys(clauses))


# ---------------------------------------------------------------------------
# Data Loading & Validation
# ---------------------------------------------------------------------------
def _validate_paper_record(record: Mapping[str, Any]) -> dict[str, Any]:
    missing = [f for f in REQUIRED_PAPER_FIELDS if f not in record]
    if missing:
        rec_id = record.get("id", "<unknown>")
        raise ValueError(f"Paper record {rec_id!r} missing required fields: {missing}")
    status = record["verification_status"]
    if status not in ("verified", "needs_verification"):
        raise ValueError(
            f"Paper record {record['id']!r} has invalid verification_status={status!r}; "
            "expected 'verified' or 'needs_verification'."
        )
    if not isinstance(record["has_public_code"], bool):
        raise ValueError(f"Paper record {record['id']!r} field 'has_public_code' must be bool.")
    if not isinstance(record["visually_inspected"], bool):
        raise ValueError(f"Paper record {record['id']!r} field 'visually_inspected' must be bool.")
    return copy.deepcopy(dict(record))


def load_paper_cases(
    verified_only: bool = True,
    *,
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Load benchmark paper cases from ``knowledge/paper_cases.yaml``.

    Parameters
    ----------
    verified_only:
        When ``True`` (the default), excludes all entries marked
        ``verification_status: "needs_verification"``.
    path:
        Optional custom YAML file path; defaults to :data:`PAPER_CASES_PATH`.
    """
    yaml_path = Path(path) if path is not None else PAPER_CASES_PATH
    payload = load_yaml_file(yaml_path, default={})
    raw_cases: list[Any]
    if isinstance(payload, Mapping):
        raw_cases = list(payload.get("paper_cases") or [])
    elif isinstance(payload, list):
        raw_cases = list(payload)
    else:
        raw_cases = []

    validated: list[dict[str, Any]] = []
    for item in raw_cases:
        if not isinstance(item, Mapping):
            continue
        rec = _validate_paper_record(item)
        if verified_only and rec["verification_status"] != "verified":
            continue
        validated.append(rec)
    return validated


def load_failure_cases(*, path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load anti-pattern & failure cases from ``knowledge/failure_cases.yaml``."""
    yaml_path = Path(path) if path is not None else FAILURE_CASES_PATH
    payload = load_yaml_file(yaml_path, default={})
    if isinstance(payload, Mapping):
        raw_cases = list(payload.get("failure_cases") or [])
    elif isinstance(payload, list):
        raw_cases = list(payload)
    else:
        raw_cases = []
    return [copy.deepcopy(dict(item)) for item in raw_cases if isinstance(item, Mapping)]


def load_user_preferences(
    source: str | None = None,
    *,
    path: str | Path | None = None,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Load ``.scifig/knowledge/user_preferences.yaml``.

    When ``source`` is ``None``, returns the full preferences document dict.
    When ``source`` is ``"user_selected"`` or ``"agent_recommended"``, returns
    only that bucket's list of preference records.
    """
    if source is not None and source not in ALLOWED_PREFERENCE_SOURCES:
        raise ValueError(
            f"Invalid source={source!r}; expected one of {ALLOWED_PREFERENCE_SOURCES}."
        )
    yaml_path = Path(path) if path is not None else USER_PREFERENCES_PATH
    data = load_yaml_file(
        yaml_path,
        default={
            "schema_version": "3.0.0",
            "updated_at": _dt.date.today().isoformat(),
            "user_selected": [],
            "agent_recommended": [],
        },
    )
    if not isinstance(data, dict):
        data = {"user_selected": [], "agent_recommended": []}
    data.setdefault("user_selected", [])
    data.setdefault("agent_recommended", [])
    if source is not None:
        return list(data.get(source) or [])
    return data


# ---------------------------------------------------------------------------
# SQLite FTS5 Index Construction (In-Memory Default, Optional .cache.db)
# ---------------------------------------------------------------------------
def _file_signature(path: Path) -> tuple[str, int, int]:
    resolved = str(path.resolve())
    try:
        st = path.stat()
        return resolved, st.st_mtime_ns, st.st_size
    except OSError:
        return resolved, 0, 0


def _populate_papers_fts(conn: sqlite3.Connection, cases: Sequence[Mapping[str, Any]]) -> None:
    conn.execute("DROP TABLE IF EXISTS papers_fts")
    conn.execute(
        """
        CREATE VIRTUAL TABLE papers_fts USING fts5(
            case_id UNINDEXED,
            title,
            domains,
            chart_types,
            tags,
            research_question,
            design_lessons,
            venue_authors,
            tokenize = 'unicode61'
        )
        """
    )
    rows = [
        (
            str(c["id"]),
            _fts_safe_text([c.get("id"), c.get("title")]),
            _fts_safe_text(c.get("domains")),
            _fts_safe_text(c.get("chart_types")),
            _fts_safe_text(c.get("tags")),
            _fts_safe_text(c.get("research_question")),
            _fts_safe_text(
                list(c.get("design_highlights") or [])
                + list(c.get("reusable_techniques") or [])
                + list(c.get("applicable_scifig_components") or [])
                + list(c.get("applicable_scifig_templates") or [])
            ),
            _fts_safe_text([c.get("venue"), c.get("authors")]),
        )
        for c in cases
    ]
    conn.executemany("INSERT INTO papers_fts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()


def _populate_failures_fts(conn: sqlite3.Connection, cases: Sequence[Mapping[str, Any]]) -> None:
    conn.execute("DROP TABLE IF EXISTS failures_fts")
    conn.execute(
        """
        CREATE VIRTUAL TABLE failures_fts USING fts5(
            case_id UNINDEXED,
            title,
            chart_types,
            domains,
            tags,
            symptom_cause,
            fix_recipe,
            tokenize = 'unicode61'
        )
        """
    )
    rows = [
        (
            str(c["id"]),
            _fts_safe_text([c.get("id"), c.get("title"), c.get("title_en")]),
            _fts_safe_text(c.get("applicable_chart_types")),
            _fts_safe_text([c.get("category"), c.get("domains")]),
            _fts_safe_text(c.get("tags")),
            _fts_safe_text([c.get("symptom"), c.get("root_cause"), c.get("verified_evidence"), c.get("source_origin")]),
            _fts_safe_text([c.get("detection_rule"), c.get("fix_recipe")]),
        )
        for c in cases
    ]
    conn.executemany("INSERT INTO failures_fts VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()


def _get_fts_connection(
    kind: str,
    yaml_path: Path,
    cases: Sequence[Mapping[str, Any]],
    cache_db_path: str | Path | None = None,
) -> sqlite3.Connection:
    """Return an FTS5 SQLite connection built in `:memory:` or cached on disk."""
    resolved, mtime_ns, size = _file_signature(yaml_path)
    if cache_db_path is None:
        cache_key = (kind, resolved, mtime_ns, size)
        cached = _MEMORY_FTS_CACHE.get(cache_key)
        if cached is not None:
            return cached
        conn = sqlite3.connect(":memory:")
        if kind == "papers":
            _populate_papers_fts(conn, cases)
        else:
            _populate_failures_fts(conn, cases)
        _MEMORY_FTS_CACHE[cache_key] = conn
        return conn

    db_path = Path(cache_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS _meta (kind TEXT PRIMARY KEY, digest TEXT NOT NULL)"
    )
    digest = hashlib.sha256(
        json.dumps([resolved, mtime_ns, size, len(cases)]).encode("utf-8")
    ).hexdigest()
    row = conn.execute("SELECT digest FROM _meta WHERE kind = ?", (kind,)).fetchone()
    table_name = "papers_fts" if kind == "papers" else "failures_fts"
    tbl_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
    ).fetchone()
    if row is None or row[0] != digest or tbl_exists is None:
        if kind == "papers":
            _populate_papers_fts(conn, cases)
        else:
            _populate_failures_fts(conn, cases)
        conn.execute(
            "INSERT OR REPLACE INTO _meta (kind, digest) VALUES (?, ?)",
            (kind, digest),
        )
        conn.commit()
    return conn


# ---------------------------------------------------------------------------
# SciFig Template / Component Enrichment
# ---------------------------------------------------------------------------
def _resolve_applicable_scifig(case: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    templates = list(dict.fromkeys(str(t) for t in (case.get("applicable_scifig_templates") or [])))
    components = list(dict.fromkeys(str(c) for c in (case.get("applicable_scifig_components") or [])))
    if not templates or not components:
        for dom in case.get("domains") or []:
            dom_slug = _canon_slug(str(dom))
            if dom_slug in _DOMAIN_COMPONENT_FALLBACKS:
                fb_t, fb_c = _DOMAIN_COMPONENT_FALLBACKS[dom_slug]
                for t in fb_t:
                    if t not in templates:
                        templates.append(t)
                for c in fb_c:
                    if c not in components:
                        components.append(c)
    return templates, components


def _expand_domain_targets(domain: str) -> set[str]:
    slug = _canon_slug(domain)
    if slug in _DOMAIN_ALIASES:
        return set(_DOMAIN_ALIASES[slug])
    targets = {slug}
    for part in slug.split("_"):
        if part in _DOMAIN_ALIASES:
            targets.update(_DOMAIN_ALIASES[part])
    return targets


def _expand_chart_targets(chart_type: str) -> set[str]:
    slug = _canon_slug(chart_type)
    if slug in _CHART_TYPE_ALIASES:
        return set(_CHART_TYPE_ALIASES[slug])
    return {slug}


# ---------------------------------------------------------------------------
# Public Search APIs
# ---------------------------------------------------------------------------
def search_references(
    query: str = "",
    domain: str | None = None,
    chart_type: str | None = None,
    tags: str | Sequence[str] | None = None,
    limit: int = 8,
    include_unverified: bool = False,
    *,
    path: str | Path | None = None,
    cache_db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Search benchmark reference papers and return ranked design precedents.

    Parameters
    ----------
    query:
        Free-text search query (supports English, acronyms such as ``"FL"`` or
        ``"KF"``, and Chinese terms such as ``"卡尔曼滤波"`` or ``"多面板"``).
    domain:
        Optional domain filter (e.g. ``"federated_learning"``, ``"FL"``,
        ``"kalman_filter"``, ``"robotics"``, ``"uncertainty_visualization"``).
    chart_type:
        Optional chart type filter (e.g. ``"raincloud"``, ``"schematic"``,
        ``"multi_panel"``, ``"forest_plot"``).
    tags:
        Optional tag string (comma-separated) or sequence of tags.
    limit:
        Maximum number of ranked matches to return (default ``8``).
    include_unverified:
        When ``False`` (default), strictly excludes records whose
        ``verification_status`` is ``"needs_verification"``.
    """
    if limit is not None and limit <= 0:
        return []

    yaml_path = Path(path) if path is not None else PAPER_CASES_PATH
    all_cases = load_paper_cases(verified_only=False, path=yaml_path)
    candidates = [
        c
        for c in all_cases
        if include_unverified or c.get("verification_status") == "verified"
    ]
    if not candidates:
        return []

    raw_tokens, expanded_tokens = _tokenize_query(query)
    fts_scores: dict[str, float] = {}
    if expanded_tokens:
        match_expr = _build_fts_match_expr(expanded_tokens)
        if match_expr:
            conn = _get_fts_connection("papers", yaml_path, all_cases, cache_db_path)
            try:
                rows = conn.execute(
                    """
                    SELECT case_id,
                           bm25(papers_fts, 0.0, 5.0, 4.5, 4.0, 4.5, 2.5, 2.0, 1.5) AS rank_score
                    FROM papers_fts
                    WHERE papers_fts MATCH ?
                    """,
                    (match_expr,),
                ).fetchall()
                for cid, bm25_val in rows:
                    # SQLite FTS5 bm25() returns negative numbers (more negative = better match).
                    fts_scores[str(cid)] = max(0.05, -float(bm25_val))
            finally:
                if cache_db_path is not None:
                    conn.close()

    domain_targets = _expand_domain_targets(domain) if domain else set()
    domain_slug = _canon_slug(domain) if domain else ""
    chart_targets = _expand_chart_targets(chart_type) if chart_type else set()
    tag_targets = set(_normalize_tags_arg(tags))

    ranked: list[dict[str, Any]] = []
    for case in candidates:
        cid = str(case["id"])
        case_domains = {_canon_slug(d) for d in (case.get("domains") or [])}
        case_charts = {_canon_slug(ct) for ct in (case.get("chart_types") or [])}
        case_tags = {_canon_slug(t) for t in (case.get("tags") or [])}
        haystack = " ".join(
            [
                cid,
                str(case.get("title", "")),
                str(case.get("venue", "")),
                " ".join(str(a) for a in (case.get("authors") or [])),
                str(case.get("research_question", "")),
                " ".join(case_domains),
                " ".join(case_charts),
                " ".join(case_tags),
                " ".join(str(h) for h in (case.get("design_highlights") or [])),
                " ".join(str(r) for r in (case.get("reusable_techniques") or [])),
            ]
        ).lower()

        # Structured filter checks
        if domain_targets:
            dom_hit = bool(case_domains & domain_targets) or (
                domain_slug in ("multi_panel", "multi_panel_layout", "multi_panel_layouts")
                and bool(case_charts & {"multi_panel", "small_multiples"})
            )
            if not dom_hit and domain_slug not in case_tags:
                continue

        if chart_targets:
            chart_hit = bool(case_charts & chart_targets) or bool(case_tags & chart_targets)
            if not chart_hit:
                continue

        if tag_targets:
            all_case_facets = case_tags | case_domains | case_charts
            if not any(
                any( target in facet or facet in target for facet in all_case_facets )
                for target in tag_targets
            ):
                continue

        score = fts_scores.get(cid, 0.0)
        matched_terms: list[str] = []

        # Exact & prefix token boosts across structured facets and full text
        for tok in raw_tokens:
            if tok in case_domains or tok in case_tags or tok in case_charts:
                score += 4.5
                matched_terms.append(tok)
            elif tok in haystack:
                score += 2.5
                matched_terms.append(tok)

        for tok in expanded_tokens:
            if tok in raw_tokens:
                continue
            if tok in case_domains or tok in case_tags or tok in case_charts:
                score += 2.2
                if tok not in matched_terms:
                    matched_terms.append(tok)
            elif tok in haystack:
                score += 0.9
                if tok not in matched_terms:
                    matched_terms.append(tok)

        if domain_targets and (case_domains & domain_targets):
            score += 4.0
        if chart_targets and (case_charts & chart_targets):
            score += 3.5
        if tag_targets:
            overlap = len((case_tags | case_domains | case_charts) & tag_targets)
            score += 3.0 * max(1, overlap)

        # If a free-text query was supplied, require positive textual/FTS relevance.
        if raw_tokens and score <= 0.0:
            continue

        # Small deterministic tie-breaker favoring verified entries and public code.
        if not raw_tokens and score == 0.0:
            score = 1.0
        if case.get("verification_status") == "verified":
            score += 0.25
        if case.get("has_public_code"):
            score += 0.15

        templates, components = _resolve_applicable_scifig(case)
        highlights = [str(x) for x in (case.get("design_highlights") or [])]
        techniques = [str(x) for x in (case.get("reusable_techniques") or [])]
        lessons = list(dict.fromkeys([*techniques, *highlights]))

        enriched = copy.deepcopy(case)
        enriched["score"] = round(score, 4)
        enriched["matched_terms"] = matched_terms
        enriched["design_lessons"] = lessons
        enriched["applicable_scifig_templates"] = templates
        enriched["applicable_scifig_components"] = components
        enriched["applicable_scifig"] = {
            "templates": templates,
            "components": components,
        }
        ranked.append(enriched)

    ranked.sort(
        key=lambda item: (
            -float(item["score"]),
            0 if item.get("verification_status") == "verified" else 1,
            -int(item.get("year") or 0),
            str(item.get("id", "")),
        )
    )
    return ranked[:limit] if limit is not None else ranked


def search_failure_cases(
    query: str = "",
    chart_type: str | None = None,
    tags: str | Sequence[str] | None = None,
    *,
    domain: str | None = None,
    limit: int | None = None,
    path: str | Path | None = None,
    cache_db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Search verified visualization failure cases and pitfalls to avoid before plotting.

    Parameters
    ----------
    query:
        Free-text description of data/chart/export concern (e.g. ``"skewed SD"``,
        ``"marker overlap"``, ``"Word 220ppi"``, ``"Noto Windows"``, ``"rainbow"``).
    chart_type:
        Optional chart type being planned (e.g. ``"bar"``, ``"line"``,
        ``"schematic"``, ``"heatmap"``).
    tags:
        Optional tag string or sequence of tags.
    domain:
        Optional domain filter.
    limit:
        Optional maximum number of pitfalls to return (returns all matching
        pitfalls when ``None``).
    """
    if limit is not None and limit <= 0:
        return []

    yaml_path = Path(path) if path is not None else FAILURE_CASES_PATH
    cases = load_failure_cases(path=yaml_path)
    if not cases:
        return []

    raw_tokens, expanded_tokens = _tokenize_query(query)
    fts_scores: dict[str, float] = {}
    if expanded_tokens:
        match_expr = _build_fts_match_expr(expanded_tokens)
        if match_expr:
            conn = _get_fts_connection("failures", yaml_path, cases, cache_db_path)
            try:
                rows = conn.execute(
                    """
                    SELECT case_id,
                           bm25(failures_fts, 0.0, 5.0, 4.0, 3.5, 4.5, 2.5, 2.0) AS rank_score
                    FROM failures_fts
                    WHERE failures_fts MATCH ?
                    """,
                    (match_expr,),
                ).fetchall()
                for cid, bm25_val in rows:
                    fts_scores[str(cid)] = max(0.05, -float(bm25_val))
            finally:
                if cache_db_path is not None:
                    conn.close()

    chart_targets = _expand_chart_targets(chart_type) if chart_type else set()
    domain_targets = _expand_domain_targets(domain) if domain else set()
    tag_targets = set(_normalize_tags_arg(tags))

    ranked: list[dict[str, Any]] = []
    for case in cases:
        cid = str(case["id"])
        case_charts = {_canon_slug(ct) for ct in (case.get("applicable_chart_types") or [])}
        case_domains = {_canon_slug(d) for d in (case.get("domains") or [])}
        case_tags = {_canon_slug(t) for t in (case.get("tags") or [])}
        is_universal_chart = "all" in case_charts
        is_universal_domain = "all" in case_domains

        haystack = " ".join(
            [
                cid,
                str(case.get("title", "")),
                str(case.get("title_en", "")),
                str(case.get("category", "")),
                str(case.get("source_origin", "")),
                str(case.get("verified_evidence", "")),
                str(case.get("symptom", "")),
                str(case.get("root_cause", "")),
                str(case.get("detection_rule", "")),
                str(case.get("fix_recipe", "")),
                " ".join(case_charts),
                " ".join(case_domains),
                " ".join(case_tags),
            ]
        ).lower()

        explicit_chart_hit = bool(chart_targets) and (
            bool(case_charts & chart_targets) or bool(case_tags & chart_targets)
        )
        if chart_targets and not explicit_chart_hit:
            # Allow universal ("all") pitfalls only when a query/tag also targets them.
            if not (is_universal_chart and (raw_tokens or tag_targets)):
                continue

        explicit_domain_hit = bool(domain_targets) and bool(case_domains & domain_targets)
        if domain_targets and not (explicit_domain_hit or is_universal_domain):
            continue

        if tag_targets:
            all_facets = case_tags | case_charts | case_domains | {_canon_slug(cid)}
            if not any(
                any(t in f or f in t for f in all_facets) for t in tag_targets
            ):
                continue

        text_score = fts_scores.get(cid, 0.0)
        matched_terms: list[str] = []
        for tok in raw_tokens:
            if tok in cid or tok in case_tags or tok in case_charts:
                text_score += 4.5
                matched_terms.append(tok)
            elif tok in haystack:
                text_score += 2.5
                matched_terms.append(tok)
        for tok in expanded_tokens:
            if tok in raw_tokens:
                continue
            if tok in cid or tok in case_tags or tok in case_charts:
                text_score += 2.0
                if tok not in matched_terms:
                    matched_terms.append(tok)
            elif tok in haystack:
                text_score += 0.8
                if tok not in matched_terms:
                    matched_terms.append(tok)

        if raw_tokens and text_score <= 0.0:
            continue

        sev_weight = _SEVERITY_WEIGHT.get(str(case.get("severity", "")).lower(), 1.0)
        score = text_score + 0.35 * sev_weight
        if explicit_chart_hit:
            score += 4.5
        if explicit_domain_hit:
            score += 3.0
        if tag_targets:
            score += 3.5

        templates = list(case.get("recommended_scifig_templates") or [])
        components = list(case.get("recommended_scifig_components") or [])

        enriched = copy.deepcopy(case)
        enriched["score"] = round(score, 4)
        enriched["matched_terms"] = matched_terms
        enriched["pitfall_summary"] = (
            f"[{str(case.get('severity', 'major')).upper()}] "
            f"{case.get('title_en') or case.get('title')}: {case.get('fix_recipe', '')}"
        )
        enriched["applicable_scifig"] = {
            "templates": templates,
            "components": components,
        }
        ranked.append(enriched)

    ranked.sort(
        key=lambda item: (
            -float(item["score"]),
            -_SEVERITY_WEIGHT.get(str(item.get("severity", "")).lower(), 0.0),
            str(item.get("id", "")),
        )
    )
    return ranked[:limit] if limit is not None else ranked


# ---------------------------------------------------------------------------
# User Preference Persistence (Strict Source Separation)
# ---------------------------------------------------------------------------
def _invalidate_yaml_cache_for(path: Path) -> None:
    try:
        resolved = str(path.resolve())
    except OSError:
        resolved = str(path)
    stale_keys = [k for k in _YAML_CACHE if k[0] == resolved]
    for k in stale_keys:
        _YAML_CACHE.pop(k, None)


def record_user_preference(
    figure_id: str,
    chosen_version: str,
    attributes: Mapping[str, Any] | None = None,
    source: str = "user_selected",
    notes: str = "",
    *,
    path: str | Path | None = None,
) -> dict[str, Any]:
    """Record a figure design choice in ``.scifig/knowledge/user_preferences.yaml``.

    Strictly validates ``source in ("user_selected", "agent_recommended")`` and
    stores human selections and agent recommendations in separate top-level
    lists so automated agent scores never masquerade as user preferences.
    """
    if source not in ALLOWED_PREFERENCE_SOURCES:
        raise ValueError(
            f"Invalid preference source={source!r}; must be one of {ALLOWED_PREFERENCE_SOURCES}."
        )
    fig_clean = str(figure_id).strip() if figure_id is not None else ""
    ver_clean = str(chosen_version).strip() if chosen_version is not None else ""
    if not fig_clean:
        raise ValueError("figure_id must be a non-empty string.")
    if not ver_clean:
        raise ValueError("chosen_version must be a non-empty string.")
    if attributes is None:
        attrs_dict: dict[str, Any] = {}
    elif isinstance(attributes, Mapping):
        attrs_dict = copy.deepcopy(dict(attributes))
    else:
        raise TypeError(
            f"attributes must be a mapping (dict), got {type(attributes).__name__}."
        )

    yaml_path = Path(path) if path is not None else USER_PREFERENCES_PATH
    doc = load_user_preferences(source=None, path=yaml_path)
    assert isinstance(doc, dict)

    now = _dt.datetime.now(_dt.timezone.utc).astimezone()
    entry: dict[str, Any] = {
        "timestamp": now.isoformat(timespec="seconds"),
        "figure_id": fig_clean,
        "chosen_version": ver_clean,
        "attributes": attrs_dict,
        "source": source,
        "notes": str(notes or "").strip(),
    }

    doc.setdefault("schema_version", "3.0.0")
    doc["updated_at"] = now.date().isoformat()
    doc.setdefault(
        "policy",
        {
            "allowed_sources": list(ALLOWED_PREFERENCE_SOURCES),
            "strict_separation": True,
        },
    )
    doc.setdefault("user_selected", [])
    doc.setdefault("agent_recommended", [])
    if not isinstance(doc[source], list):
        doc[source] = []
    doc[source].append(entry)

    yaml_path.parent.mkdir(parents=True, exist_ok=True)
    rendered_yaml = yaml.safe_dump(
        doc,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    with open(yaml_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(_USER_PREFERENCES_HEADER)
        fh.write(rendered_yaml)

    _invalidate_yaml_cache_for(yaml_path)
    return copy.deepcopy(entry)


def get_knowledge_summary(
    *,
    paper_path: str | Path | None = None,
    failure_path: str | Path | None = None,
    preferences_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return audit counts across paper cases, failure cases, and preferences."""
    all_papers = load_paper_cases(verified_only=False, path=paper_path)
    verified = [p for p in all_papers if p.get("verification_status") == "verified"]
    unverified = [p for p in all_papers if p.get("verification_status") == "needs_verification"]
    failures = load_failure_cases(path=failure_path)
    prefs = load_user_preferences(source=None, path=preferences_path)
    assert isinstance(prefs, dict)

    sev_counts: dict[str, int] = {}
    for fc in failures:
        sev = str(fc.get("severity", "unspecified"))
        sev_counts[sev] = sev_counts.get(sev, 0) + 1

    domain_counts: dict[str, int] = {}
    for p in verified:
        for d in p.get("domains") or []:
            domain_counts[str(d)] = domain_counts.get(str(d), 0) + 1

    return {
        "total_papers": len(all_papers),
        "verified_papers": len(verified),
        "needs_verification_papers": len(unverified),
        "visually_inspected_papers": sum(1 for p in all_papers if p.get("visually_inspected")),
        "public_code_papers": sum(1 for p in all_papers if p.get("has_public_code")),
        "verified_domain_counts": dict(sorted(domain_counts.items())),
        "failure_cases_total": len(failures),
        "failure_cases_by_severity": sev_counts,
        "user_selected_preferences": len(prefs.get("user_selected") or []),
        "agent_recommended_preferences": len(prefs.get("agent_recommended") or []),
    }


# ---------------------------------------------------------------------------
# Lightweight CLI Entrypoint (`python -m scifig.reference`)
# ---------------------------------------------------------------------------
def _main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scifig.reference",
        description="Search SciFig Classic verified reference papers and failure anti-patterns.",
    )
    parser.add_argument("query", nargs="?", default="", help="Free-text search query.")
    parser.add_argument("--domain", default=None, help="Filter by research domain.")
    parser.add_argument("--chart-type", default=None, help="Filter by chart type.")
    parser.add_argument("--tags", default=None, help="Comma-separated tag filter.")
    parser.add_argument("--limit", type=int, default=8, help="Max results (default: 8).")
    parser.add_argument(
        "--include-unverified",
        action="store_true",
        help="Include entries marked verification_status='needs_verification'.",
    )
    parser.add_argument(
        "--failures",
        action="store_true",
        help="Search failure_cases.yaml pitfalls instead of paper_cases.yaml.",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print knowledge base verification & coverage summary as JSON.",
    )
    args = parser.parse_args(argv)

    if args.summary:
        print(json.dumps(get_knowledge_summary(), ensure_ascii=False, indent=2))
        return 0

    if args.failures:
        hits = search_failure_cases(
            query=args.query,
            chart_type=args.chart_type,
            tags=args.tags,
            domain=args.domain,
            limit=args.limit,
        )
    else:
        hits = search_references(
            query=args.query,
            domain=args.domain,
            chart_type=args.chart_type,
            tags=args.tags,
            limit=args.limit,
            include_unverified=args.include_unverified,
        )
    print(json.dumps(hits, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
