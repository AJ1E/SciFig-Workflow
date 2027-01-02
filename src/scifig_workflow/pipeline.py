"""Unified OpenSciFig 4.0 production pipeline with configurable execution modes.

Connects all seven OpenSciFig 4.0 core upgrades into one deterministic, offline-capable
workflow while keeping every existing v0.3.0 plotting & verification contract intact:

1. Scientific narrative planning & content routing (``planning.py``)
2. Information overload & density inspection + safe auto-reflow (``density.py``)
3. 26-type task-based chart & three-line table selection (``selector.py``, ``schematics.py``)
4. Evidence-backed academic visual system + CVD/grayscale checks (``visual_system.py``)
5. Real Word/LaTeX placement scaling & manuscript page preview (``placement.py``, Classic bridge)
6. Scientific/statistical correctness audit + 100-point rubric + vetoes (``science_audit.py``)
7. Multi-design structural candidates & honest blind review (``candidates.py``, ``blind_review.py``)

Execution modes:
- ``fast``: quick render + core geometry audit (minimal overhead).
- ``standard``: plan + chart selection + render + density + accessibility + science audit + 100-pt rubric.
- ``strict``: standard + placement scaling + refactor proposals + multi-design candidates + blind packet.
- ``submission``: strict + optional real Word/LaTeX manuscript PDF verification; blocks submission_eligible
  until visual/domain sign-off and zero vetoes are recorded.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any, Mapping

from .blind_review import prepare_blind_review
from .candidates import generate_candidates
from .density import apply_safe_reflow, inspect_density, propose_refactors
from .placement import audit_placement
from .planning import init_plan, route_content, validate_plan
from .plots import PLOT_KINDS, render_generic_plot
from .science_audit import audit_science
from .selector import select_chart
from .visual_system import audit_accessibility, simulate_cvd_and_grayscale
from .workflow import canvas, read_table, require_columns, save

EXECUTION_MODES: tuple[str, ...] = ("fast", "standard", "strict", "submission")

DEFAULT_MODE_CHECKS: dict[str, dict[str, bool]] = {
    "fast": {
        "planning": False,
        "selection": False,
        "density": False,
        "accessibility": False,
        "cvd_previews": False,
        "science_audit": False,
        "placement": False,
        "candidates": False,
        "blind_review": False,
        "safe_reflow": False,
        "verify_word": False,
        "verify_latex": False,
    },
    "standard": {
        "planning": True,
        "selection": True,
        "density": True,
        "accessibility": True,
        "cvd_previews": True,
        "science_audit": True,
        "placement": True,
        "candidates": False,
        "blind_review": False,
        "safe_reflow": False,
        "verify_word": False,
        "verify_latex": False,
    },
    "strict": {
        "planning": True,
        "selection": True,
        "density": True,
        "accessibility": True,
        "cvd_previews": True,
        "science_audit": True,
        "placement": True,
        "candidates": True,
        "blind_review": True,
        "safe_reflow": False,
        "verify_word": False,
        "verify_latex": False,
    },
    "submission": {
        "planning": True,
        "selection": True,
        "density": True,
        "accessibility": True,
        "cvd_previews": True,
        "science_audit": True,
        "placement": True,
        "candidates": True,
        "blind_review": True,
        "safe_reflow": False,
        "verify_word": True,
        "verify_latex": True,
    },
}


def load_workflow_config(
    mode: str = "standard",
    config: Mapping[str, Any] | str | Path | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build merged check toggles for an execution mode plus optional JSON config/overrides."""
    if mode not in EXECUTION_MODES:
        raise ValueError(f"Choose mode from {list(EXECUTION_MODES)}.")
    checks = deepcopy(DEFAULT_MODE_CHECKS[mode])
    density_profile = "default"
    placement_profile = None
    theme = None
    if config is not None:
        if isinstance(config, (str, Path)):
            raw = json.loads(Path(config).read_text(encoding="utf-8"))
        else:
            raw = dict(config)
        if isinstance(raw.get("checks"), Mapping):
            for k, v in raw["checks"].items():
                if k in checks:
                    checks[k] = bool(v)
        for k, v in raw.items():
            if k in checks:
                checks[k] = bool(v)
        if raw.get("density_profile"):
            density_profile = str(raw["density_profile"])
        if raw.get("placement_profile"):
            placement_profile = str(raw["placement_profile"])
        if raw.get("theme"):
            theme = str(raw["theme"])
    if overrides:
        for k, v in overrides.items():
            if k in checks and v is not None:
                checks[k] = bool(v)
    return {
        "mode": mode,
        "checks": checks,
        "density_profile": density_profile,
        "placement_profile": placement_profile,
        "theme": theme,
    }


def _write_json(path: Path, payload: Any) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return str(path)


def run_pipeline(
    csv_path: str | Path,
    *,
    x: str,
    y: str,
    z: str | None = None,
    group: str | None = None,
    facet: str | None = None,
    low: str | None = None,
    high: str | None = None,
    kind: str | None = None,
    stat: str | None = None,
    baseline: str | None = None,
    higher_is_better: str | None = None,
    orientation: str | None = None,
    sort_by: str | None = None,
    log_x: bool = False,
    log_y: bool = False,
    xlabel: str | None = None,
    ylabel: str | None = None,
    zlabel: str | None = None,
    title: str | None = None,
    theme: str | None = None,
    font: str | None = None,
    width_mm: float = 146.5,
    dpi: int = 300,
    out: str | Path = "figures",
    mode: str = "standard",
    config: Mapping[str, Any] | str | Path | None = None,
    plan: Mapping[str, Any] | str | Path | None = None,
    question: str | None = None,
    main_claim: str | None = None,
    caption: str | None = None,
    body_text: str | None = None,
    stats_meta: Mapping[str, Any] | None = None,
    placement_profile: str | None = None,
    density_profile: str | None = None,
    docx_path: str | Path | None = None,
    latex_expr: str | None = None,
    safe_reflow: bool | None = None,
    verify_word: bool | None = None,
    verify_latex: bool | None = None,
    candidate_count: int = 2,
    visual_review: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the unified OpenSciFig 4.0 end-to-end workflow from a read-only CSV.

    Works 100% offline without any LLM/VLM. Any visual or domain judgment not
    supplied via ``visual_review`` is honestly marked as ``pending_visual_review``
    (never treated as passed).
    """
    src = Path(csv_path)
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_workflow_config(
        mode=mode,
        config=config,
        overrides={
            "safe_reflow": safe_reflow,
            "verify_word": verify_word,
            "verify_latex": verify_latex,
        },
    )
    checks = cfg["checks"]
    eff_theme = theme or cfg.get("theme") or "ml_conference"
    eff_density_profile = density_profile or cfg["density_profile"]
    eff_placement_profile = placement_profile or cfg["placement_profile"] or (
        "chinese_a4_146_5" if abs(width_mm - 146.5) < 1.0 else ("ieee_single" if width_mm <= 95 else None)
    )

    # 1. Scientific narrative plan & routing
    plan_dict: dict[str, Any] | None = None
    plan_validation = None
    content_routing = None
    if plan is not None:
        if isinstance(plan, (str, Path)):
            plan_dict = json.loads(Path(plan).read_text(encoding="utf-8"))
        else:
            plan_dict = deepcopy(dict(plan))
    elif checks["planning"]:
        plan_dict = init_plan(
            figure_id=out_dir.name or "figure",
            question=question or f"How does {y} vary with {x}" + (f" across {group}" if group else "") + "?",
            main_claim=main_claim,
            width_mm=width_mm,
            venue_profile=eff_placement_profile or "custom",
        )
        plan_dict["variables"]["independent"] = [x]
        plan_dict["variables"]["dependent"] = [y]
        if group:
            plan_dict["variables"]["grouping"] = [group]
        if facet:
            plan_dict["variables"]["faceting"] = [facet]
        if stat or low:
            plan_dict["uncertainty"]["kind"] = stat or "supplied_bounds"
        if caption:
            plan_dict["caption_plan"]["purpose_sentence"] = caption
        plan_dict["normalization_disclosed"] = True

    if plan_dict is not None:
        readiness = "ready_for_submission" if mode == "submission" else ("ready_for_render" if mode in ("standard", "strict") else "draft")
        plan_validation = validate_plan(plan_dict, readiness=readiness)
        content_routing = route_content(plan_dict)
        _write_json(out_dir / "figure.plan.json", {
            "plan": plan_dict,
            "validation": plan_validation,
            "routing": content_routing,
        })

    # 2. Smart 26-type chart & table selection
    selection_report = None
    chosen_kind = kind
    if checks["selection"] or chosen_kind is None:
        selection_report = select_chart(
            src,
            x=x,
            y=y,
            group=group,
            width_mm=width_mm,
            plan=plan_dict,
        )
        if chosen_kind is None:
            x_is_cat = False
            try:
                _rows_probe = read_table(src.read_bytes())
                float(_rows_probe[0][x])
            except Exception:
                x_is_cat = True
            for rec in selection_report.get("recommendations", []):
                rk = rec["kind"]
                if rk not in PLOT_KINDS:
                    continue
                if rk in ("heatmap", "confusion") and (z is None or group is not None):
                    continue
                if rk == "ablation" and group is not None:
                    continue
                if rk in ("cleveland_dot", "forest") and not x_is_cat:
                    continue
                if rk == "multi_panel" and facet is None and group is None:
                    continue
                chosen_kind = rk
                break
            chosen_kind = chosen_kind or "line"
    if chosen_kind not in PLOT_KINDS:
        raise ValueError(f"Unsupported empirical plot kind {chosen_kind!r}; choose from {list(PLOT_KINDS)}.")

    # 3. Render live Matplotlib figure & run live density/reflow/science checks BEFORE closing figure!
    raw = src.read_bytes()
    rows = read_table(raw)
    fields = [x, y] + [v for v in (z, group, facet, low, high) if v]
    require_columns(rows, fields)

    density_report = None
    refactor_proposals = None
    reflow_summary = None
    accessibility_report = None
    science_report = None
    cvd_outputs = None

    with canvas(width_mm, eff_theme, font) as fig:
        rendered = render_generic_plot(
            fig,
            rows,
            x=x,
            y=y,
            z=z,
            group=group,
            facet=facet,
            low=low,
            high=high,
            kind=chosen_kind,
            stat=stat,
            baseline=baseline,
            higher_is_better=higher_is_better,
            orientation=orientation,
            sort_by=sort_by,
            log_x=log_x,
            log_y=log_y,
            xlabel=xlabel,
            ylabel=ylabel,
            zlabel=zlabel,
            title=title,
            theme=eff_theme,
        )

        # Safe non-semantic reflow if explicitly enabled
        if checks["safe_reflow"]:
            reflow_summary = apply_safe_reflow(fig, target_width_mm=width_mm)

        # Live density & overload audit
        if checks["density"]:
            density_report = inspect_density(
                fig,
                plan=plan_dict,
                width_mm=width_mm,
                profile=eff_density_profile,
                chart_family=chosen_kind,
            )
            refactor_proposals = propose_refactors(density_report, plan=plan_dict)

        # Accessibility audit on actual rendered Matplotlib series artists & colormaps
        if checks["accessibility"]:
            from matplotlib.colors import to_hex
            from matplotlib.container import BarContainer

            live_styles: list[dict[str, Any]] = []
            seen_lbls: set[str] = set()
            live_cmap: str | None = None
            for ax in fig.axes:
                if not ax.get_visible() or getattr(ax, "_colorbar", None) is not None:
                    continue
                for ln in ax.lines:
                    lbl = ln.get_label()
                    if not ln.get_visible() or lbl.startswith("_") or lbl in seen_lbls:
                        continue
                    seen_lbls.add(lbl)
                    live_styles.append({
                        "label": lbl,
                        "color": ln.get_color(),
                        "linestyle": ln.get_linestyle(),
                        "marker": "" if ln.get_marker() in (None, "", " ", "None") else str(ln.get_marker()),
                    })
                for container in ax.containers:
                    if not isinstance(container, BarContainer):
                        continue
                    lbl = container.get_label()
                    if not lbl or lbl.startswith("_") or lbl in seen_lbls:
                        continue
                    patches = [p for p in container.patches if p.get_visible()]
                    if not patches:
                        continue
                    seen_lbls.add(lbl)
                    fc = patches[0].get_facecolor()
                    hatch = patches[0].get_hatch() or ""
                    live_styles.append({
                        "label": lbl,
                        "color": to_hex(fc, keep_alpha=False),
                        "linestyle": "",
                        "marker": "",
                        "hatch": str(hatch),
                    })
                for col in ax.collections:
                    lbl = col.get_label()
                    if col.get_visible() and lbl and not lbl.startswith("_") and lbl not in seen_lbls:
                        fcs = col.get_facecolor()
                        if len(fcs) > 0:
                            seen_lbls.add(lbl)
                            live_styles.append({
                                "label": lbl,
                                "color": to_hex(fcs[0], keep_alpha=False),
                                "linestyle": "",
                                "marker": "o",
                            })
                for img in [*ax.images, *ax.collections]:
                    if hasattr(img, "get_cmap") and getattr(img, "get_array", lambda: None)() is not None:
                        live_cmap = getattr(img.get_cmap(), "name", live_cmap)
            if live_styles or live_cmap:
                accessibility_report = audit_accessibility(live_styles, colormap_name=live_cmap)
            else:
                accessibility_report = {
                    "status": "unverified",
                    "passed": False,
                    "verification": "unverified",
                    "series_count": 0,
                    "findings": [],
                    "message": "Artist encoding extraction is not supported for this plot type; inspect rendered image and CVD previews directly.",
                }

        # Save figure via existing deterministic save() (writes manifest.json schema=2 intact!)
        options = dict(
            x=x, y=y, group=group, low=low, high=high, kind=chosen_kind,
            log_x=log_x, log_y=log_y, xlabel=xlabel, ylabel=ylabel, title=title,
            theme=eff_theme, font=font, width_mm=width_mm, dpi=dpi,
        )
        for ok, ov in (("z", z), ("facet", facet), ("stat", stat), ("baseline", baseline),
                       ("higher_is_better", higher_is_better), ("orientation", orientation),
                       ("sort_by", sort_by), ("zlabel", zlabel)):
            if ov is not None:
                options[ok] = ov

        replay_cmd = [
            "scifig-workflow", "run", src.name,
            "--x", x, "--y", y, "--kind", chosen_kind,
            "--theme", eff_theme, "--width-mm", str(width_mm), "--dpi", str(dpi),
            "--mode", mode, "--out", out_dir.name or "figures",
        ]
        for flag, val in (
            ("--z", z), ("--group", group), ("--facet", facet), ("--low", low), ("--high", high),
            ("--stat", stat), ("--baseline", baseline), ("--higher-is-better", higher_is_better),
            ("--orientation", orientation), ("--sort", sort_by),
            ("--xlabel", xlabel), ("--ylabel", ylabel), ("--zlabel", zlabel),
            ("--title", title), ("--font", font),
        ):
            if val is not None:
                replay_cmd.extend([flag, str(val)])
        if log_x:
            replay_cmd.append("--log-x")
        if log_y:
            replay_cmd.append("--log-y")

        meta = dict(
            rows=len(rows),
            missing_y=rendered["missing_y"],
            options=options,
            seed=None,
            statistic=rendered["statistic"],
            processing=rendered["processing"],
            command=replay_cmd,
        )
        manifest = save(fig, out_dir, raw, meta, dpi, src, "workflow.py")

        # 4. Placement scaling & exported PDF audit
        placement_report = None
        if checks["placement"]:
            placement_report = audit_placement(
                out_dir / "figure.pdf",
                target_width_mm=width_mm,
                profile=eff_placement_profile,
                docx_path=docx_path,
                latex_expr=latex_expr,
            )

        # Optional real Word / LaTeX manuscript verification (Classic adapter)
        manuscript_verification: dict[str, Any] = {}
        if checks["verify_word"]:
            try:
                from scifig.documents.placement_verify import verify_figure_in_word  # type: ignore

                manuscript_verification["word"] = verify_figure_in_word(
                    out_dir / "outlined.svg",
                    out_dir=out_dir / "manuscript_preview" / "word",
                    width_mm=width_mm,
                    caption=caption or title or f"{y} vs {x}",
                )
            except ImportError:
                manuscript_verification["word"] = {
                    "status": "unverified",
                    "capability_missing": "scifig-workflow-classic[documents,pdf]",
                }
        if checks["verify_latex"]:
            try:
                from scifig.documents.placement_verify import verify_figure_in_latex  # type: ignore

                manuscript_verification["latex"] = verify_figure_in_latex(
                    out_dir / "figure.pdf",
                    out_dir=out_dir / "manuscript_preview" / "latex",
                    textwidth_mm=width_mm,
                    caption=caption or title or f"{y} vs {x}",
                )
            except ImportError:
                manuscript_verification["latex"] = {
                    "status": "unverified",
                    "capability_missing": "scifig-workflow-classic[pdf]",
                }
        if placement_report is not None and manuscript_verification:
            all_verified_and_passed = all(
                v.get("status") == "verified" and v.get("passed") is True
                for v in manuscript_verification.values()
            )
            placement_report["manuscript_verified"] = all_verified_and_passed

        # 5. CVD & grayscale previews
        if checks["cvd_previews"]:
            cvd_outputs = simulate_cvd_and_grayscale(out_dir / "figure.png", out_dir / "cvd")

        # 6. Scientific / statistical correctness + 100-point rubric + veto gates
        if checks["science_audit"]:
            science_report = audit_science(
                fig=fig,
                data_path=src,
                plan=plan_dict,
                stats_meta=dict(stats_meta) if stats_meta else None,
                caption=caption,
                body_text=body_text,
                density_report=density_report,
                placement_report=placement_report,
                accessibility_report=accessibility_report,
                visual_review=dict(visual_review) if visual_review else None,
                reproducibility_meta={
                    "input_sha256": manifest.get("input_sha256"),
                    "script_sha256": manifest.get("script_sha256"),
                    "manifest_files": manifest.get("files"),
                },
            )

    # 7. Multi-design structurally distinct candidates + blind review packet
    candidates_report = None
    blind_packet = None
    if checks["candidates"]:
        candidates_report = generate_candidates(
            src,
            x=x,
            y=y,
            group=group,
            facet=facet,
            low=low,
            high=high,
            stat=stat,
            width_mm=width_mm,
            theme=eff_theme,
            count=max(2, min(3, candidate_count)),
            out_dir=out_dir / "candidates",
            dpi=min(dpi, 200),
        )
        if checks["blind_review"] and len(candidates_report.get("candidates", [])) >= 2:
            blind_packet = prepare_blind_review(
                candidates_report,
                out_dir=out_dir / "blind_review",
                figure_id=out_dir.name or "figure",
            )

    vr_passed = bool(
        isinstance(visual_review, Mapping)
        and (
            (visual_review.get("reviewed") is True and visual_review.get("passed") is not False)
            or (
                visual_review.get("visual_review_status") == "completed"
                and visual_review.get("passed") is True
                and int(visual_review.get("valid_response_count", 0)) > 0
            )
        )
    )
    visual_status = (
        "completed"
        if vr_passed
        else ("not_requested" if mode == "fast" else "pending_visual_review")
    )
    veto = bool(science_report and science_report.get("veto"))
    submission_eligible = bool(
        science_report
        and science_report.get("submission_eligible")
        and not veto
        and visual_status == "completed"
    )

    assessment = {
        "schema": "scifig.assessment/4.0",
        "mode": mode,
        "checks_enabled": checks,
        "kind": chosen_kind,
        "theme": eff_theme,
        "width_mm": width_mm,
        "out_dir": str(out_dir),
        "manifest": manifest,
        "plan_validation": plan_validation,
        "content_routing": content_routing,
        "selection": selection_report,
        "density": density_report,
        "refactor_proposals": refactor_proposals,
        "safe_reflow": reflow_summary,
        "accessibility": accessibility_report,
        "cvd_previews": cvd_outputs,
        "placement": placement_report,
        "manuscript_verification": manuscript_verification or None,
        "science_audit": science_report,
        "candidates": candidates_report,
        "blind_review_packet": blind_packet,
        "visual_review_status": visual_status,
        "veto": veto,
        "submission_eligible": submission_eligible,
        "honest_boundary_note": (
            "Deterministic checks completed offline. Visual perception, domain validity, "
            "and manuscript sign-off require inspecting rendered PNGs/PDF pages unless visual_review_status=='completed'."
        ),
    }
    _write_json(out_dir / "figure.assessment.json", assessment)
    return assessment
