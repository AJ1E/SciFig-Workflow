"""Pre-plot scientific narrative planning, content routing, and paper-level style contracts.

Implements Core Upgrade 1 (12-field FigurePlan + deterministic routing of content
across figure, caption, body text, three-line table, supplement, or split figures)
and paper-wide consistency governance (method colors/linestyles/markers, variable
symbols, and metric units across figures in the same manuscript).
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

REQUIRED_PLAN_FIELDS: tuple[str, ...] = (
    "figure_purpose",
    "main_claim",
    "evidence",
    "comparison",
    "variables",
    "experimental_conditions",
    "uncertainty",
    "target_audience",
    "publication_target",
    "key_takeaway",
    "caption_plan",
    "data_provenance",
)

READER_TASKS: tuple[str, ...] = (
    "compare",
    "trend",
    "relationship",
    "distribution",
    "uncertainty",
    "composition",
    "tradeoff",
    "sensitivity",
    "ablation",
    "mechanism",
    "topology",
    "geometry",
    "exact_lookup",
)

CLAIM_TYPES: tuple[str, ...] = (
    "descriptive",
    "associational",
    "causal",
    "methodological",
    "theoretical",
)

ROUTING_DESTINATIONS: tuple[str, ...] = (
    "figure",
    "caption",
    "body_text",
    "three_line_table",
    "supplement",
    "split_figure",
)


def _canonical_sha256(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _is_nonempty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return len(value) > 0
    return True


def init_plan(
    *,
    figure_id: str = "fig_01",
    question: str | None = None,
    task: str = "compare",
    main_claim: str | None = None,
    claim_type: str = "descriptive",
    width_mm: float | None = 146.5,
    venue_profile: str = "chinese_a4_146_5",
    audience: str = "researchers",
    domain: str = "general",
) -> dict[str, Any]:
    """Create a schema-complete 12-field FigurePlan draft without inventing results."""
    if task not in READER_TASKS:
        raise ValueError(f"Choose task from {list(READER_TASKS)}.")
    if claim_type not in CLAIM_TYPES:
        raise ValueError(f"Choose claim_type from {list(CLAIM_TYPES)}.")
    return {
        "schema": "scifig.figure_plan/4.0",
        "figure_id": figure_id,
        "state": "draft",
        "figure_purpose": {
            "task": task,
            "question": question,
            "exact_lookup_priority": "high" if task == "exact_lookup" else "low",
        },
        "main_claim": {
            "id": "claim_primary",
            "text": main_claim,
            "claim_type": claim_type,
            "secondary_claims": [],
        },
        "evidence": {
            "sources": [],
            "metrics": [],
            "includes_failure_cases": None,
        },
        "comparison": {
            "design": "unknown",
            "baselines": [],
            "focal_methods": [],
            "paired": False,
            "pair_key": None,
        },
        "variables": {
            "independent": [],
            "dependent": [],
            "grouping": [],
            "faceting": [],
            "units": {},
        },
        "experimental_conditions": {
            "factors": {},
            "constants": {},
            "observed_combinations": [],
        },
        "uncertainty": {
            "kind": None,
            "method": None,
            "level": None,
            "independent_unit": None,
            "n_independent": None,
            "n_repeats": None,
            "reason_if_none": None,
        },
        "target_audience": {
            "audience": audience,
            "domain": domain,
            "allowed_abbreviations": [],
        },
        "publication_target": {
            "venue_profile": venue_profile,
            "layout": "single_column" if (width_mm is not None and width_mm <= 95) else "full_width",
            "width_mm": width_mm,
            "max_height_mm": 220.0,
            "latex_width_expr": None,
        },
        "key_takeaway": {
            "sentence": None,
            "supporting_claim_ids": ["claim_primary"],
        },
        "caption_plan": {
            "purpose_sentence": None,
            "panel_clauses": {},
            "methods_and_uncertainty": None,
            "denominators_and_exclusions": None,
            "abbreviations_defined": {},
        },
        "data_provenance": {
            "read_only_inputs": [],
            "generation_script": None,
            "transformations": [],
            "privacy_scope": "public_synthetic",
        },
        "panels": [],
        "content_units": [],
        "paper_contract": None,
    }


@dataclass(frozen=True)
class FigurePlan:
    """Typed wrapper around the 12-field OpenSciFig 4.0 FigurePlan dictionary."""

    data: dict[str, Any] = field(default_factory=init_plan)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "FigurePlan":
        if not isinstance(payload, Mapping):
            raise ValueError("FigurePlan must be a mapping.")
        return cls(data=deepcopy(dict(payload)))

    @classmethod
    def from_json(cls, path: str | Path) -> "FigurePlan":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    def to_dict(self) -> dict[str, Any]:
        return deepcopy(self.data)

    def to_json(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return out

    def digest(self) -> str:
        return _canonical_sha256(self.data)


def validate_plan(
    plan: FigurePlan | Mapping[str, Any],
    *,
    readiness: str = "draft",
) -> dict[str, Any]:
    """Validate structural completeness and readiness gates of a FigurePlan.

    Readiness levels:
    - ``draft``: checks all 12 top-level keys exist and structural types are valid.
    - ``ready_for_render``: additionally requires research question, variables/panel
      definition, target width, and explicit uncertainty semantics when bands/bars exist.
    - ``ready_for_submission``: additionally requires units, caption plan, data
      provenance digests, and resolved claim-graph structure.
    """
    if readiness not in ("draft", "ready_for_render", "ready_for_submission"):
        raise ValueError("readiness must be 'draft', 'ready_for_render', or 'ready_for_submission'.")
    if not isinstance(plan, (FigurePlan, Mapping)):
        raise ValueError("FigurePlan must be a mapping.")
    data = plan.to_dict() if isinstance(plan, FigurePlan) else dict(plan)
    findings: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []

    def add(code: str, severity: str, pointer: str, message: str) -> None:
        findings.append(dict(code=code, severity=severity, pointer=pointer, message=message))

    # 1. All 12 mandatory fields must be present and non-null mappings
    for key in REQUIRED_PLAN_FIELDS:
        if key not in data:
            add("missing_required_field", "error", f"/{key}", f"Missing mandatory FigurePlan field '{key}'.")
        elif data[key] is None or not isinstance(data[key], Mapping):
            add("invalid_field_type", "error", f"/{key}", f"Field '{key}' must be an object/mapping.")

    if "content_units" in data and data["content_units"] is not None and not isinstance(data["content_units"], list):
        add("invalid_field_type", "error", "/content_units", "Field 'content_units' must be a list.")
    if "panels" in data and data["panels"] is not None and not isinstance(data["panels"], list):
        add("invalid_field_type", "error", "/panels", "Field 'panels' must be a list.")

    # 2. Task & claim graph validation
    purpose = data.get("figure_purpose") or {}
    if isinstance(purpose, Mapping):
        task = purpose.get("task")
        if task is not None and task not in READER_TASKS:
            add("invalid_task", "error", "/figure_purpose/task", f"Unknown task {task!r}.")
        if not _is_nonempty(purpose.get("question")):
            sev = "warning" if readiness == "draft" else "error"
            add("missing_question", sev, "/figure_purpose/question", "Specify the research question this figure answers.")
            unresolved.append(dict(pointer="/figure_purpose/question", reason="Research question not yet defined."))

    claim = data.get("main_claim") or {}
    independent_roots = 1
    if isinstance(claim, Mapping):
        ctype = claim.get("claim_type")
        if ctype is not None and ctype not in CLAIM_TYPES:
            add("invalid_claim_type", "error", "/main_claim/claim_type", f"Unknown claim_type {ctype!r}.")
        if not _is_nonempty(claim.get("text")):
            sev = "suggestion" if readiness == "draft" else ("warning" if readiness == "ready_for_render" else "error")
            add("missing_main_claim", sev, "/main_claim/text", "State the primary scientific claim or hypothesis.")
            unresolved.append(dict(pointer="/main_claim/text", reason="Primary claim text is empty."))
        secondaries = claim.get("secondary_claims")
        if secondaries is None:
            secondaries = []
        elif not isinstance(secondaries, list):
            add("invalid_secondary_claim", "error", "/main_claim/secondary_claims", "secondary_claims must be a list.")
            secondaries = []
        seen_ids = {claim.get("id", "claim_primary")}
        for idx, sec in enumerate(secondaries):
            if not isinstance(sec, Mapping):
                add("invalid_secondary_claim", "error", f"/main_claim/secondary_claims/{idx}", "Secondary claim must be an object.")
                continue
            sid = sec.get("id") or f"secondary_{idx}"
            if sid in seen_ids:
                add("duplicate_claim_id", "error", f"/main_claim/secondary_claims/{idx}", f"Duplicate claim ID {sid!r}.")
            seen_ids.add(sid)
            rel = sec.get("relation", "supports")
            if rel == "independent":
                independent_roots += 1
        if independent_roots > 1:
            add(
                "multiple_independent_claims",
                "warning",
                "/main_claim/secondary_claims",
                f"Figure declares {independent_roots} independent scientific claims; default principle is one main claim per figure (consider splitting).",
            )

    # 3. Publication target & width
    pub = data.get("publication_target") or {}
    if isinstance(pub, Mapping):
        width = pub.get("width_mm")
        if width is None:
            sev = "suggestion" if readiness == "draft" else "error"
            add("missing_target_width", sev, "/publication_target/width_mm", "Specify final placed width in mm before rendering.")
            unresolved.append(dict(pointer="/publication_target/width_mm", reason="Final placement width unknown."))
        elif not isinstance(width, (int, float)) or not (30.0 <= float(width) <= 400.0):
            add("invalid_target_width", "error", "/publication_target/width_mm", f"width_mm={width!r} outside [30, 400] mm.")

    # 4. Variables & units
    variables = data.get("variables") or {}
    if isinstance(variables, Mapping):
        has_vars = _is_nonempty(variables.get("independent")) or _is_nonempty(variables.get("dependent"))
        has_panels = _is_nonempty(data.get("panels"))
        if not has_vars and not has_panels and readiness != "draft":
            add("missing_variables", "error", "/variables", "Declare independent/dependent variables or explicit panel specs.")
        if readiness == "ready_for_submission" and has_vars and not _is_nonempty(variables.get("units")):
            add("missing_units", "error", "/variables/units", "Declare physical units (or 'dimensionless') before submission.")

    # 5. Uncertainty honesty
    unc = data.get("uncertainty") or {}
    if isinstance(unc, Mapping):
        ukind = unc.get("kind")
        if ukind == "ci":
            if not _is_nonempty(unc.get("method")) or unc.get("level") is None:
                sev = "warning" if readiness == "draft" else "error"
                add("incomplete_ci_definition", sev, "/uncertainty", "Confidence intervals must declare both method (e.g. bootstrap/t/Wald) and level (e.g. 0.95).")
        elif ukind in (None, "none") and not _is_nonempty(unc.get("reason_if_none")):
            if readiness == "ready_for_submission":
                add("missing_uncertainty_reason", "warning", "/uncertainty/reason_if_none", "Declare uncertainty representation or state why none applies (e.g., deterministic single solve).")
        if readiness != "draft" and ukind not in (None, "none") and not _is_nonempty(unc.get("independent_unit")):
            add("missing_independent_unit", "warning", "/uncertainty/independent_unit", "Name the independent sampling unit (e.g., problem instance, seed, participant).")

    # 6. Caption & provenance for submission
    cap = data.get("caption_plan") or {}
    if readiness == "ready_for_submission" and isinstance(cap, Mapping):
        if not _is_nonempty(cap.get("purpose_sentence")):
            add("missing_caption_purpose", "error", "/caption_plan/purpose_sentence", "Provide a caption purpose/takeaway sentence before submission.")
    prov = data.get("data_provenance") or {}
    if readiness == "ready_for_submission" and isinstance(prov, Mapping):
        if not _is_nonempty(prov.get("read_only_inputs")):
            add("missing_data_provenance", "warning", "/data_provenance/read_only_inputs", "Record read-only input source paths/SHA-256 digests.")

    has_error = any(item["severity"] == "error" for item in findings)
    return {
        "valid": not has_error,
        "readiness": readiness,
        "independent_claim_count": independent_roots,
        "findings": findings,
        "unresolved": unresolved,
        "plan_sha256": _canonical_sha256(data),
    }


def route_content(plan: FigurePlan | Mapping[str, Any]) -> dict[str, Any]:
    """Deterministically route content units and decide keep / facet / split / figure+table.

    Enforces:
    - One primary scientific question per figure by default.
    - Multiple panels supporting ONE coherent research question are preserved.
    - Critical counterevidence and failure cases are NEVER silently dropped.
    """
    data = plan.to_dict() if isinstance(plan, FigurePlan) else dict(plan)
    validation = validate_plan(data, readiness="draft")

    routes: dict[str, list[dict[str, Any]]] = {dest: [] for dest in ROUTING_DESTINATIONS}
    decisions: list[dict[str, Any]] = []

    raw_units = data.get("content_units")
    units = raw_units if isinstance(raw_units, list) else []
    for idx, unit in enumerate(units):
        if not isinstance(unit, Mapping):
            continue
        uid = str(unit.get("id") or f"unit_{idx + 1}")
        kind = str(unit.get("kind") or "detail").lower()
        essential = unit.get("essential_for_claim") is True
        is_failure = unit.get("is_failure_or_counterevidence") is True
        exact_lookup = unit.get("requires_exact_lookup") is True
        independent_claim = unit.get("independent_claim") is True
        text = str(unit.get("text") or uid)

        if kind in ("decoding_key", "axis_unit", "panel_label", "interval_key"):
            dest, rule, reason = "figure", "R00_DECODING", "Required to decode axes, series, or uncertainty directly on the figure."
        elif is_failure:
            dest, rule, reason = "figure", "R01_PRESERVE_FAILURE", "Failure or counterevidence qualifying the primary claim must remain visible (never silently dropped)."
        elif independent_claim:
            dest, rule, reason = "split_figure", "R06_SPLIT_CLAIM", "Serves an independent scientific claim; split into a separate figure to prevent dashboard overload."
        elif exact_lookup and kind in ("exact_numbers", "metric_table", "parameter_table"):
            dest, rule, reason = "three_line_table", "R02_EXACT_LOOKUP", "Exact numerical lookup is clearer and less cluttered in a three-line table."
        elif kind in ("experimental_setup", "hyperparameters", "denominator_detail", "uncertainty_method", "acronym_definition", "exclusion_note"):
            dest, rule, reason = "caption", "R03_CAPTION_DETAILS", "Experimental conditions, statistical definitions, and acronym expansions belong in the caption rather than inside the plot frame."
        elif kind in ("derivation", "discussion", "literature_comparison", "limitation", "causal_interpretation"):
            dest, rule, reason = "body_text", "R04_BODY_PROSE", "Theoretical reasoning, limitations, and discussion belong in manuscript prose, not duplicated in the figure."
        elif kind in ("auxiliary_diagnostic", "exhaustive_ablation", "raw_dictionary", "secondary_robustness") and not essential:
            dest, rule, reason = "supplement", "R05_SUPPLEMENT", "Secondary diagnostic or exhaustive configuration table belongs in Supplementary Material with a cross-reference."
        else:
            dest, rule, reason = "figure", "R01_PRIMARY_EVIDENCE", "Directly supports the primary research question."

        item = {
            "id": uid,
            "kind": kind,
            "text": text,
            "destination": dest,
            "rule_id": rule,
            "reason": reason,
            "must_retain": essential or is_failure,
        }
        routes[dest].append(item)
        decisions.append(item)

    # Split vs facet vs keep vs figure+table synthesis
    ind_claims = validation["independent_claim_count"]
    conds = data.get("experimental_conditions") or {}
    factors = conds.get("factors") if isinstance(conds, Mapping) else {}
    observed_combos = conds.get("observed_combinations") if isinstance(conds, Mapping) else []
    n_conditions = len(observed_combos) if observed_combos else (
        sum(len(v) for v in factors.values() if isinstance(v, (list, tuple))) if isinstance(factors, Mapping) else 0
    )
    comp = data.get("comparison") or {}
    n_methods = len(comp.get("baselines") or []) + len(comp.get("focal_methods") or [])
    purpose = data.get("figure_purpose") or {}
    exact_priority = purpose.get("exact_lookup_priority", "low")
    panels = data.get("panels") or []

    rationale: list[str] = []
    if ind_claims > 1 or routes["split_figure"]:
        layout_decision = "split_figures"
        rationale.append(
            f"Detected {ind_claims} independent claim root(s) and {len(routes['split_figure'])} independent content unit(s); split into focused figures sharing a consistent PaperStyleContract."
        )
    elif (exact_priority == "high" and not panels) or (routes["three_line_table"] and not routes["figure"] and not panels):
        layout_decision = "three_line_table"
        rationale.append("Exact numeric lookup is the primary reader task; use a publication three-line table.")
    elif routes["three_line_table"] and (routes["figure"] or panels):
        layout_decision = "figure_plus_table"
        rationale.append("Visual trend/comparison belongs in the figure while exact numerical lookup moves to a companion three-line table.")
    elif n_conditions >= 3 or n_methods > 6:
        layout_decision = "small_multiples_facet"
        rationale.append(
            f"High condition/method load (conditions={n_conditions}, methods={n_methods}): use shared-axis small multiples with one shared borderless legend instead of crowding one axes."
        )
    else:
        layout_decision = "single_focused_figure"
        rationale.append("Single coherent scientific claim fits a focused single-panel or coherent multi-panel figure.")

    # Coherent multi-panel safeguard note
    if len(panels) > 1 and ind_claims == 1:
        rationale.append(
            f"Retaining {len(panels)} coherent panels supporting one primary claim is explicitly permitted when visual grammar, reading order, and final-width legibility hold."
        )

    return {
        "schema": "scifig.content_routing/4.0",
        "figure_id": data.get("figure_id"),
        "layout_decision": layout_decision,
        "independent_claim_count": ind_claims,
        "routes": routes,
        "decisions": decisions,
        "rationale": rationale,
        "validation_valid": validation["valid"],
    }


@dataclass
class PaperStyleContract:
    """Paper-wide consistency contract across figures in a single manuscript.

    Enforces:
    - Same algorithm/method -> same color, linestyle, and marker across all figures.
    - Same mathematical variable -> same symbol string across all figures.
    - Same metric -> same physical unit across all figures.
    """

    paper_id: str
    style_preset: str = "ml_conference"
    methods: dict[str, dict[str, str]] = field(default_factory=dict)
    variables: dict[str, str] = field(default_factory=dict)
    metric_units: dict[str, str] = field(default_factory=dict)
    baselines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "scifig.paper_contract/4.0",
            "paper_id": self.paper_id,
            "style_preset": self.style_preset,
            "methods": deepcopy(self.methods),
            "variables": dict(self.variables),
            "metric_units": dict(self.metric_units),
            "baselines": list(self.baselines),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PaperStyleContract":
        return cls(
            paper_id=str(payload.get("paper_id") or "paper"),
            style_preset=str(payload.get("style_preset") or "ml_conference"),
            methods={str(k): dict(v) for k, v in (payload.get("methods") or {}).items()},
            variables={str(k): str(v) for k, v in (payload.get("variables") or {}).items()},
            metric_units={str(k): str(v) for k, v in (payload.get("metric_units") or {}).items()},
            baselines=[str(x) for x in (payload.get("baselines") or [])],
        )


def check_paper_contract_drift(
    contract: PaperStyleContract | Mapping[str, Any],
    figure_observations: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Detect cross-figure color, linestyle, marker, symbol, or unit drift against a paper contract.

    Each entry in ``figure_observations`` is a dict like:
    ``{"figure_id": "fig2", "methods": {"Ours": {"color": "#155b91", "linestyle": "-", "marker": "o"}},
       "variables": {"horizon": "N"}, "metric_units": {"solve_time": "ms"}}``.
    """
    c = contract if isinstance(contract, PaperStyleContract) else PaperStyleContract.from_dict(contract)
    drifts: list[dict[str, Any]] = []

    for obs in figure_observations:
        fid = str(obs.get("figure_id") or "unknown_figure")
        for method, spec in (obs.get("methods") or {}).items():
            expected = c.methods.get(method)
            if not expected or not isinstance(spec, Mapping):
                continue
            for attr in ("color", "linestyle", "marker"):
                exp_v = expected.get(attr)
                got_v = spec.get(attr)
                if exp_v is not None and got_v is not None and str(exp_v).lower() != str(got_v).lower():
                    drifts.append({
                        "figure_id": fid,
                        "category": "method_encoding_drift",
                        "severity": "warning",
                        "item": f"{method}.{attr}",
                        "expected": exp_v,
                        "observed": got_v,
                        "message": f"In {fid}, method {method!r} uses {attr}={got_v!r} instead of paper contract {exp_v!r}.",
                    })
        for var, sym in (obs.get("variables") or {}).items():
            exp_sym = c.variables.get(var)
            if exp_sym is not None and str(sym) != str(exp_sym):
                drifts.append({
                    "figure_id": fid,
                    "category": "variable_symbol_drift",
                    "severity": "warning",
                    "item": var,
                    "expected": exp_sym,
                    "observed": sym,
                    "message": f"In {fid}, variable {var!r} uses symbol {sym!r} instead of contract {exp_sym!r}.",
                })
        for metric, unit in (obs.get("metric_units") or {}).items():
            exp_u = c.metric_units.get(metric)
            if exp_u is not None and str(unit) != str(exp_u):
                drifts.append({
                    "figure_id": fid,
                    "category": "metric_unit_drift",
                    "severity": "error",
                    "item": metric,
                    "expected": exp_u,
                    "observed": unit,
                    "message": f"In {fid}, metric {metric!r} uses unit {unit!r} instead of contract {exp_u!r}.",
                })

    return {
        "consistent": len(drifts) == 0,
        "checked_figures": len(figure_observations),
        "drift_count": len(drifts),
        "drifts": drifts,
    }
