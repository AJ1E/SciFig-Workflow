"""Command-line entry point."""
import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__, diagnose, recommend, verify, gallery, inspect_file, plot
from .plots import PLOT_KINDS, STATS
from .profiles import ART_TYPES, PROFILES, apply_profile
from .workflow import CASES, RESOURCES, THEMES


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scifig-workflow")
    parser.add_argument("--version", action="version", version=__version__)
    actions = parser.add_subparsers(required=True, dest="action")
    actions.add_parser("list", help="Show cases, plot kinds and themes")
    sample = actions.add_parser("sample", help="Write a small UTF-8 CSV")
    sample.add_argument("file", type=Path)
    examples = actions.add_parser("gallery", help="Rebuild one or all examples")
    examples.add_argument("--case", choices=CASES)
    examples.add_argument("--seed", type=int, default=42)
    examples.add_argument("--input", type=Path)
    diag = actions.add_parser("diagnose", help="Profile a CSV without inferring independent samples")
    diag.add_argument("path", type=Path)
    for k in ("x", "y", "group", "unit"):
        diag.add_argument("--"+k, help="Observation ID column" if k == "unit" else None)
    rec = actions.add_parser("recommend", help="Recommend chart kinds and list statistical ambiguities")
    rec.add_argument("path", type=Path)
    for k in ("x", "y", "group", "unit"):
        rec.add_argument("--"+k, help="Observation ID column" if k == "unit" else None)
    verify_cmd = actions.add_parser("verify", help="Check input, export and code hashes and versions")
    verify_cmd.add_argument("path", type=Path)
    verify_cmd.add_argument("--input", type=Path)
    graph = actions.add_parser("plot", help="Plot a UTF-8 CSV")
    graph.add_argument("path", type=Path)
    for k in ("x", "y", "z", "group", "facet", "xlabel", "ylabel", "zlabel", "title", "font", "low", "high", "baseline"):
        graph.add_argument("--"+k, required=k in {"x","y"})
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
    opts = vars(parser.parse_args(argv))
    action = opts.pop("action")
    strict = opts.pop("strict", False)
    try:
        if action in ("diagnose", "recommend", "verify"):
            fn = {"diagnose": diagnose, "recommend": recommend, "verify": verify}[action]
            result = fn(**opts)
            print(json.dumps(result, indent=2, allow_nan=False))
            return int(not result.get("matches", True))
        if action == "list":
            print(json.dumps(dict(cases=CASES, plot_kinds=list(PLOT_KINDS), themes=list(THEMES)), indent=2))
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
            print(json.dumps(report, indent=2, allow_nan=False))
            results = [report]
        else:
            results = gallery(**opts).values() if action == "gallery" else [plot(**opts)]
            for report in results:
                print(report.get("case", "plot"), report["rows"], "rows", report["input_sha256"][:12])
                for item in report["issues"]:
                    print(item["severity"], item["object"], item["message"], file=sys.stderr)
        blocking = {"error", "warning"} if strict else {"error"}
        return int(any(issue["severity"] in blocking for result in results for issue in result["issues"]))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
