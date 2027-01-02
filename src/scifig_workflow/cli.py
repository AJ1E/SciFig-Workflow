"""Command-line entry point for OpenSciFig 4.0 (scifig-workflow)."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__, diagnose, gallery, inspect_file, plot, recommend, verify
from .blind_review import prepare_blind_review, summarize_blind_review
from .candidates import generate_candidates
from .pipeline import EXECUTION_MODES, run_pipeline
from .placement import PLACEMENT_PROFILES, audit_placement, read_docx_layout, resolve_latex_width
from .planning import init_plan, route_content, validate_plan
from .plots import PLOT_KINDS, STATS
from .profiles import ART_TYPES, PROFILES, apply_profile
from .schematics import render_schematic, render_three_line_table
from .science_audit import audit_science
from .selector import CHART_CATALOG, select_chart
from .workflow import CASES, RESOURCES, THEMES


def _dump(payload) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False, default=str))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scifig-workflow")
    parser.add_argument("--version", action="version", version=__version__)
    actions = parser.add_subparsers(required=True, dest="action")

    # ---- Classic v0.1–v0.3 compatible subcommands (100% preserved) ----
    actions.add_parser("list", help="Show cases, plot kinds, catalog types, and themes")
    sample = actions.add_parser("sample", help="Write a small UTF-8 CSV")
    sample.add_argument("file", type=Path)

    examples = actions.add_parser("gallery", help="Rebuild one or all examples")
    examples.add_argument("--case", choices=CASES)
    examples.add_argument("--seed", type=int, default=42)
    examples.add_argument("--input", type=Path)

    diag = actions.add_parser("diagnose", help="Profile a CSV without inferring independent samples")
    diag.add_argument("path", type=Path)
    for k in ("x", "y", "group", "unit"):
        diag.add_argument("--" + k, help="Observation ID column" if k == "unit" else None)

    rec = actions.add_parser("recommend", help="Recommend chart kinds and list statistical ambiguities")
    rec.add_argument("path", type=Path)
    for k in ("x", "y", "group", "unit"):
        rec.add_argument("--" + k, help="Observation ID column" if k == "unit" else None)

    verify_cmd = actions.add_parser("verify", help="Check input, export and code hashes and versions")
    verify_cmd.add_argument("path", type=Path)
    verify_cmd.add_argument("--input", type=Path)

    graph = actions.add_parser("plot", help="Plot a UTF-8 CSV")
    graph.add_argument("path", type=Path)
    for k in ("x", "y", "z", "group", "facet", "xlabel", "ylabel", "zlabel", "title", "font", "low", "high", "baseline"):
        graph.add_argument("--" + k, required=k in {"x", "y"})
    graph.add_argument("--theme", choices=THEMES, default="paper")
    graph.add_argument("--width-mm", type=float, default=160)
    graph.add_argument("--kind", choices=PLOT_KINDS, default="line")
    graph.add_argument("--stat", choices=STATS, default=None)
    graph.add_argument("--higher-is-better", nargs="?", const="y", default=None,
                       choices=("y", "x", "both", "none"))
    graph.add_argument("--orientation", choices=("vertical", "horizontal"), default=None)
    graph.add_argument("--sort", dest="sort_by", choices=("input", "asc", "desc"), default=None)
    graph.add_argument("--log-x", action="store_true")
    graph.add_argument("--log-y", action="store_true")

    for cmd in (examples, graph):
        cmd.add_argument("--dpi", type=int, default=300)
        cmd.add_argument("--out", type=Path, default=Path("figures"))

    check = actions.add_parser("check", help="Inspect a PDF, SVG, PNG or TIFF")
    check.add_argument("path", type=Path)
    check.add_argument("--width-mm", type=float)
    check.add_argument("--profile", choices=PROFILES)
    check.add_argument("--art", choices=ART_TYPES, default="auto")

    for cmd in (examples, graph, check):
        cmd.add_argument("--strict", action="store_true", help="Also exit 1 on warnings")

    # ---- OpenSciFig 4.0 Scientific Workflow subcommands ----
    plan_cmd = actions.add_parser("plan", help="Initialize, validate, or route a 12-field FigurePlan")
    plan_cmd.add_argument("plan_action", choices=("init", "validate", "route"))
    plan_cmd.add_argument("path", nargs="?", type=Path, help="Plan JSON path (for validate/route)")
    plan_cmd.add_argument("--figure-id", default="fig_01")
    plan_cmd.add_argument("--question", default=None)
    plan_cmd.add_argument("--task", default="compare")
    plan_cmd.add_argument("--claim", default=None)
    plan_cmd.add_argument("--width-mm", type=float, default=146.5)
    plan_cmd.add_argument("--venue-profile", default="chinese_a4_146_5")
    plan_cmd.add_argument("--readiness", choices=("draft", "ready_for_render", "ready_for_submission"), default="draft")
    plan_cmd.add_argument("--out", type=Path, default=None)

    sel_cmd = actions.add_parser("select", help="26-type task-based chart & three-line table selector")
    sel_cmd.add_argument("path", nargs="?", type=Path, help="Optional CSV or FigurePlan JSON")
    sel_cmd.add_argument("--purpose", default=None)
    for k in ("x", "y", "group", "unit"):
        sel_cmd.add_argument("--" + k, default=None)
    sel_cmd.add_argument("--exact-lookup", action="store_true")
    sel_cmd.add_argument("--width-mm", type=float, default=None)

    sci_cmd = actions.add_parser("science-audit", help="Run scientific/statistical correctness audit + 100-pt rubric")
    sci_cmd.add_argument("--data", type=Path, default=None)
    sci_cmd.add_argument("--plan", type=Path, default=None)
    sci_cmd.add_argument("--stats-meta", type=Path, default=None)
    sci_cmd.add_argument("--caption", default=None)
    sci_cmd.add_argument("--body-text", default=None)
    sci_cmd.add_argument("--out", type=Path, default=None)

    plc_cmd = actions.add_parser("placement", help="Check DOCX/LaTeX widths, scaling, and real manuscript placement")
    plc_cmd.add_argument("path", type=Path, help="Figure artifact (PDF/SVG/PNG) or DOCX template")
    plc_cmd.add_argument("--width-mm", type=float, default=None)
    plc_cmd.add_argument("--profile", choices=sorted(PLACEMENT_PROFILES), default=None)
    plc_cmd.add_argument("--docx", type=Path, default=None, help="Read target width from a DOCX template")
    plc_cmd.add_argument("--latex-expr", default=None, help="Resolve a LaTeX width expression (e.g. 0.95\\linewidth)")
    plc_cmd.add_argument("--docx-layout-only", action="store_true", help="Only extract page/column widths from a DOCX")
    plc_cmd.add_argument("--verify-word", action="store_true", help="Run live Word COM insertion + PDF export + page audit")
    plc_cmd.add_argument("--verify-latex", action="store_true", help="Run live TeX Live compilation + PDF page audit")
    plc_cmd.add_argument("--caption", default="")
    plc_cmd.add_argument("--out", type=Path, default=Path("placement_preview"))

    cand_cmd = actions.add_parser("candidates", help="Generate 2-3 structurally distinct design candidates")
    cand_cmd.add_argument("path", type=Path)
    for k in ("x", "y", "group", "facet", "low", "high"):
        cand_cmd.add_argument("--" + k, required=k in {"x", "y"})
    cand_cmd.add_argument("--stat", choices=STATS, default=None)
    cand_cmd.add_argument("--width-mm", type=float, default=146.5)
    cand_cmd.add_argument("--theme", choices=THEMES, default="ml_conference")
    cand_cmd.add_argument("--count", type=int, default=3)
    cand_cmd.add_argument("--dpi", type=int, default=200)
    cand_cmd.add_argument("--out", type=Path, default=Path("candidates_out"))

    br_cmd = actions.add_parser("blind-review", help="Prepare anonymized blind sheets or summarize independent reviews")
    br_cmd.add_argument("br_action", choices=("prepare", "summarize"))
    br_cmd.add_argument("target", type=Path, help="Candidate map JSON (for prepare) or sealed_key.json (for summarize)")
    br_cmd.add_argument("--responses", type=Path, default=None, help="JSON list of reviewer responses (for summarize)")
    br_cmd.add_argument("--figure-id", default="figure")
    br_cmd.add_argument("--seed", type=int, default=42)
    br_cmd.add_argument("--no-swap", action="store_true")
    br_cmd.add_argument("--out", type=Path, default=Path("blind_review_out"))

    sch_cmd = actions.add_parser("schematic", help="Render deterministic vector schematic or three-line table from JSON")
    sch_cmd.add_argument("kind", choices=(
        "algorithm_flowchart", "network_diagram", "neural_arch",
        "control_block", "system_arch", "math_geometry", "three_line_table",
    ))
    sch_cmd.add_argument("spec", type=Path, help="JSON specification file")
    sch_cmd.add_argument("--width-mm", type=float, default=146.5)
    sch_cmd.add_argument("--theme", choices=THEMES, default="paper")
    sch_cmd.add_argument("--font", default=None)
    sch_cmd.add_argument("--out", type=Path, default=Path("schematic_out"))

    run_cmd = actions.add_parser("run", help="Unified OpenSciFig 4.0 end-to-end production pipeline")
    run_cmd.add_argument("path", type=Path)
    for k in ("x", "y", "z", "group", "facet", "xlabel", "ylabel", "zlabel", "title", "font", "low", "high", "baseline"):
        run_cmd.add_argument("--" + k, required=k in {"x", "y"})
    run_cmd.add_argument("--kind", choices=PLOT_KINDS, default=None)
    run_cmd.add_argument("--stat", choices=STATS, default=None)
    run_cmd.add_argument("--higher-is-better", nargs="?", const="y", default=None,
                         choices=("y", "x", "both", "none"))
    run_cmd.add_argument("--orientation", choices=("vertical", "horizontal"), default=None)
    run_cmd.add_argument("--sort", dest="sort_by", choices=("input", "asc", "desc"), default=None)
    run_cmd.add_argument("--log-x", action="store_true")
    run_cmd.add_argument("--log-y", action="store_true")
    run_cmd.add_argument("--theme", choices=THEMES, default=None)
    run_cmd.add_argument("--width-mm", type=float, default=146.5)
    run_cmd.add_argument("--dpi", type=int, default=300)
    run_cmd.add_argument("--mode", choices=EXECUTION_MODES, default="standard")
    run_cmd.add_argument("--config", type=Path, default=None)
    run_cmd.add_argument("--plan", type=Path, default=None)
    run_cmd.add_argument("--question", default=None)
    run_cmd.add_argument("--claim", dest="main_claim", default=None)
    run_cmd.add_argument("--caption", default=None)
    run_cmd.add_argument("--body-text", default=None)
    run_cmd.add_argument("--stats-meta", type=Path, default=None)
    run_cmd.add_argument("--placement-profile", choices=sorted(PLACEMENT_PROFILES), default=None)
    run_cmd.add_argument("--density-profile", default=None)
    run_cmd.add_argument("--docx", dest="docx_path", type=Path, default=None)
    run_cmd.add_argument("--latex-expr", default=None)
    run_cmd.add_argument("--safe-reflow", action="store_true", default=None)
    run_cmd.add_argument("--verify-word", action="store_true", default=None)
    run_cmd.add_argument("--verify-latex", action="store_true", default=None)
    run_cmd.add_argument("--candidate-count", type=int, default=2)
    run_cmd.add_argument("--out", type=Path, default=Path("figures"))

    opts = vars(parser.parse_args(argv))
    action = opts.pop("action")
    strict = opts.pop("strict", False)
    try:
        if action in ("diagnose", "recommend", "verify"):
            fn = {"diagnose": diagnose, "recommend": recommend, "verify": verify}[action]
            result = fn(**opts)
            _dump(result)
            return int(not result.get("matches", True))
        if action == "list":
            _dump(dict(
                version=__version__,
                cases=CASES,
                plot_kinds=list(PLOT_KINDS),
                catalog_types=[c["id"] for c in CHART_CATALOG],
                themes=list(THEMES),
                execution_modes=list(EXECUTION_MODES),
                placement_profiles=sorted(PLACEMENT_PROFILES),
            ))
            return 0
        if action == "sample":
            with opts["file"].open("xb") as f:
                f.write(RESOURCES.joinpath("sample.csv").read_bytes())
            return 0
        if action == "check":
            profile, art = opts.pop("profile"), opts.pop("art")
            if art != "auto" and not profile:
                parser.error("Choose --profile when specifying --art.")
            report = inspect_file(**opts)
            if profile:
                report = apply_profile(report, profile, art)
            _dump(report)
            results = [report]
            blocking = {"error", "warning"} if strict else {"error"}
            return int(any(issue["severity"] in blocking for result in results for issue in result["issues"]))
        if action in ("gallery", "plot"):
            results = gallery(**opts).values() if action == "gallery" else [plot(**opts)]
            for report in results:
                print(report.get("case", "plot"), report["rows"], "rows", report["input_sha256"][:12])
                for item in report["issues"]:
                    print(item["severity"], item["object"], item["message"], file=sys.stderr)
            blocking = {"error", "warning"} if strict else {"error"}
            return int(any(issue["severity"] in blocking for result in results for issue in result["issues"]))
        if action == "plan":
            sub_act = opts["plan_action"]
            if sub_act == "init":
                res = init_plan(
                    figure_id=opts["figure_id"],
                    question=opts["question"],
                    task=opts["task"],
                    main_claim=opts["claim"],
                    width_mm=opts["width_mm"],
                    venue_profile=opts["venue_profile"],
                )
                if opts["out"]:
                    opts["out"].parent.mkdir(parents=True, exist_ok=True)
                    opts["out"].write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
                _dump(res)
                return 0
            if not opts["path"]:
                parser.error(f"plan {sub_act} requires a plan JSON path.")
            plan_data = json.loads(opts["path"].read_text(encoding="utf-8"))
            res = validate_plan(plan_data, readiness=opts["readiness"]) if sub_act == "validate" else route_content(plan_data)
            if opts["out"]:
                opts["out"].parent.mkdir(parents=True, exist_ok=True)
                opts["out"].write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            _dump(res)
            return 0 if res.get("valid", True) else 1
        if action == "select":
            src = opts["path"]
            plan_obj = None
            if src is not None and src.suffix.lower() == ".json":
                plan_obj = json.loads(src.read_text(encoding="utf-8"))
                src = None
            res = select_chart(
                src,
                purpose=opts["purpose"],
                x=opts["x"],
                y=opts["y"],
                group=opts["group"],
                unit=opts["unit"],
                exact_lookup=opts["exact_lookup"],
                width_mm=opts["width_mm"],
                plan=plan_obj,
            )
            _dump(res)
            return 0
        if action == "science-audit":
            plan_obj = json.loads(opts["plan"].read_text(encoding="utf-8")) if opts["plan"] else None
            smeta = json.loads(opts["stats_meta"].read_text(encoding="utf-8")) if opts["stats_meta"] else None
            res = audit_science(
                data_path=opts["data"],
                plan=plan_obj,
                stats_meta=smeta,
                caption=opts["caption"],
                body_text=opts["body_text"],
            )
            if opts["out"]:
                opts["out"].parent.mkdir(parents=True, exist_ok=True)
                opts["out"].write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8", newline="\n")
            _dump(res)
            return 1 if res.get("veto") else 0
        if action == "placement":
            p = opts["path"]
            if opts["docx_layout_only"] or p.suffix.lower() == ".docx":
                res = read_docx_layout(p)
                _dump(res)
                return 0
            if opts["latex_expr"] and not p.exists():
                _dump(resolve_latex_width(opts["latex_expr"]))
                return 0
            res = audit_placement(
                p,
                target_width_mm=opts["width_mm"],
                profile=opts["profile"],
                docx_path=opts["docx"],
                latex_expr=opts["latex_expr"],
            )
            if opts["verify_word"]:
                try:
                    from scifig.documents.placement_verify import verify_figure_in_word  # type: ignore

                    res["word_verification"] = verify_figure_in_word(
                        p,
                        out_dir=opts["out"] / "word",
                        width_mm=res.get("target_width_mm") or opts["width_mm"] or 146.5,
                        caption=opts["caption"],
                        docx_template=opts["docx"],
                    )
                except ImportError:
                    res["word_verification"] = {"status": "unverified", "capability_missing": "scifig-workflow-classic[documents,pdf]"}
            if opts["verify_latex"]:
                try:
                    from scifig.documents.placement_verify import verify_figure_in_latex  # type: ignore

                    res["latex_verification"] = verify_figure_in_latex(
                        p,
                        out_dir=opts["out"] / "latex",
                        textwidth_mm=res.get("target_width_mm") or opts["width_mm"] or 146.5,
                        caption=opts["caption"],
                    )
                except ImportError:
                    res["latex_verification"] = {"status": "unverified", "capability_missing": "scifig-workflow-classic[pdf]"}
            _dump(res)
            return int(any(i.get("severity") == "error" for i in res.get("issues", [])))
        if action == "candidates":
            res = generate_candidates(
                opts["path"],
                x=opts["x"],
                y=opts["y"],
                group=opts["group"],
                facet=opts["facet"],
                low=opts["low"],
                high=opts["high"],
                stat=opts["stat"],
                width_mm=opts["width_mm"],
                theme=opts["theme"],
                count=opts["count"],
                out_dir=opts["out"],
                dpi=opts["dpi"],
            )
            _dump(res)
            return 0
        if action == "blind-review":
            if opts["br_action"] == "prepare":
                cmap = json.loads(opts["target"].read_text(encoding="utf-8"))
                res = prepare_blind_review(
                    cmap,
                    out_dir=opts["out"],
                    figure_id=opts["figure_id"],
                    seed=opts["seed"],
                    include_swap=not opts["no_swap"],
                )
                _dump(res)
                return 0
            responses = json.loads(opts["responses"].read_text(encoding="utf-8")) if opts["responses"] else []
            res = summarize_blind_review(opts["target"], responses)
            _dump(res)
            return 0
        if action == "schematic":
            spec = json.loads(opts["spec"].read_text(encoding="utf-8"))
            if opts["kind"] == "three_line_table":
                res = render_three_line_table(
                    spec["headers"],
                    spec["rows"],
                    title=spec.get("title", ""),
                    caption=spec.get("caption", ""),
                    footnotes=spec.get("footnotes"),
                    alignments=spec.get("alignments"),
                    width_mm=opts["width_mm"],
                    font=opts["font"],
                    out_dir=opts["out"],
                )
            else:
                res = render_schematic(
                    opts["kind"],
                    spec,
                    width_mm=opts["width_mm"],
                    theme=opts["theme"],
                    font=opts["font"],
                    out_dir=opts["out"],
                )
            out_clean = {k: v for k, v in res.items() if k not in ("fig", "figure")}
            _dump(out_clean)
            return 0
        if action == "run":
            smeta = json.loads(opts["stats_meta"].read_text(encoding="utf-8")) if opts["stats_meta"] else None
            res = run_pipeline(
                opts["path"],
                x=opts["x"],
                y=opts["y"],
                z=opts["z"],
                group=opts["group"],
                facet=opts["facet"],
                low=opts["low"],
                high=opts["high"],
                kind=opts["kind"],
                stat=opts["stat"],
                baseline=opts["baseline"],
                higher_is_better=opts["higher_is_better"],
                orientation=opts["orientation"],
                sort_by=opts["sort_by"],
                log_x=opts["log_x"],
                log_y=opts["log_y"],
                xlabel=opts["xlabel"],
                ylabel=opts["ylabel"],
                zlabel=opts["zlabel"],
                title=opts["title"],
                theme=opts["theme"],
                font=opts["font"],
                width_mm=opts["width_mm"],
                dpi=opts["dpi"],
                out=opts["out"],
                mode=opts["mode"],
                config=opts["config"],
                plan=opts["plan"],
                question=opts["question"],
                main_claim=opts["main_claim"],
                caption=opts["caption"],
                body_text=opts["body_text"],
                stats_meta=smeta,
                placement_profile=opts["placement_profile"],
                density_profile=opts["density_profile"],
                docx_path=opts["docx_path"],
                latex_expr=opts["latex_expr"],
                safe_reflow=opts["safe_reflow"],
                verify_word=opts["verify_word"],
                verify_latex=opts["verify_latex"],
                candidate_count=opts["candidate_count"],
            )
            summary = {
                "schema": res["schema"],
                "mode": res["mode"],
                "kind": res["kind"],
                "out_dir": res["out_dir"],
                "assessment_json": str(Path(res["out_dir"]) / "figure.assessment.json"),
                "density_tier": res["density"]["tier"] if res.get("density") else None,
                "density_score": res["density"]["complexity_score"] if res.get("density") else None,
                "rubric_range": res["science_audit"]["rubric"]["score_range"] if res.get("science_audit") else None,
                "veto": res["veto"],
                "visual_review_status": res["visual_review_status"],
                "submission_eligible": res["submission_eligible"],
            }
            _dump(summary)
            return 1 if res["veto"] else 0
    except (ValueError, OSError, csv.Error, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
