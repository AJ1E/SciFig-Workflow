"""Command-line entry point."""
import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__, gallery, inspect_file, plot
from .workflow import CASES, RESOURCES, THEMES


def main(argv=None):
    parser = argparse.ArgumentParser(prog="scifig-workflow")
    parser.add_argument("--version", action="version", version=__version__)
    actions = parser.add_subparsers(required=True, dest="action")
    actions.add_parser("list", help="Show cases and themes")
    sample = actions.add_parser("sample", help="Write a small UTF-8 CSV")
    sample.add_argument("file", type=Path)
    examples = actions.add_parser("gallery", help="Rebuild one or all examples")
    examples.add_argument("--case", choices=CASES)
    examples.add_argument("--seed", type=int, default=42)
    examples.add_argument("--input", type=Path)
    graph = actions.add_parser("plot", help="Plot a UTF-8 CSV")
    graph.add_argument("path", type=Path)
    for k in ("x", "y", "group", "xlabel", "ylabel", "title", "font", "low", "high"):
        graph.add_argument("--"+k, required=k in {"x","y"})
    graph.add_argument("--theme", choices=THEMES, default="paper")
    graph.add_argument("--width-mm", type=float, default=160)
    graph.add_argument("--kind", choices=["line","scatter"], default="line")
    graph.add_argument("--log-y", action="store_true")
    for cmd in (examples, graph):
        cmd.add_argument("--dpi", type=int, default=300)
        cmd.add_argument("--out", type=Path, default=Path("figures"))
    check = actions.add_parser("check", help="Inspect a PDF, SVG or PNG")
    check.add_argument("path", type=Path)
    check.add_argument("--width-mm", type=float)
    opts = vars(parser.parse_args(argv))
    action = opts.pop("action")
    try:
        if action == "list":
            print(json.dumps(dict(cases=CASES, themes=list(THEMES)), indent=2))
            return 0
        if action == "sample":
            with opts["file"].open("xb") as f:
                f.write(RESOURCES.joinpath("sample.csv").read_bytes())
            return 0
        if action == "check":
            report = inspect_file(**opts)
            print(json.dumps(report, indent=2, allow_nan=False))
            results = [report]
        else:
            results = gallery(**opts).values() if action == "gallery" else [plot(**opts)]
            for report in results:
                print(report.get("case", "plot"), report["rows"], "rows", report["input_sha256"][:12])
                for item in report["issues"]:
                    print(item["severity"], item["object"], item["message"], file=sys.stderr)
        return int(any(issue["severity"]=="error" for result in results for issue in result["issues"]))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
