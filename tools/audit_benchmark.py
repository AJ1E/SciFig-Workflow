"""Run paired live-figure probes and rebuild the original twelve gallery cases.

Run with each installed version in turn, using a fresh --out directory each time.
One prediction per figure: any warning or error counts. Manual prompts do not.
These constructed probes measure specific behaviours, not field accuracy.
"""
import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pypdf import PdfReader

from scifig_workflow import audit_figure, gallery, inspect_file, plot


CASES = ("intervals", "paired", "tradeoff", "band", "outage", "ecdf", "box",
         "residuals", "heatmaps", "kalman", "flow", "panels")
PROBES = ("empty_colorbar", "overlap", "page_clip", "axes_clip", "faint", "log",
          "scatter_legend", "line_legend", "scatter_note", "scatter_limits",
          "line_limits", "rotated_note", "markevery", "segment",
          "mark_rim", "rim_clip", "transparent_key", "dash_gap")


def specimen(name, bad):
    """Keep scales fixed. Each pair changes one parameter or position."""
    fig = Figure(figsize=(4, 3), dpi=120)
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.set(xlim=(0, 1), ylim=(0, 1), xticks=[0, .5, 1], yticks=[0, .5, 1])
    centre = dict(ha="center", va="center")
    box = dict(facecolor="white", edgecolor="0.7", pad=2)
    if name == "empty_colorbar":
        image = ax.imshow([[1, 2], [3, 4]], extent=(0, 1, 0, 1))
        # Leave the outline and ticks intact.
        fig.colorbar(image, ax=ax).solids.set_visible(not bad)
    elif name == "overlap":
        ax.text(.4, .5, "Control", **centre)
        ax.text(.48 if bad else .7, .5, "Treated", **centre)
    elif name == "page_clip":
        fig.text(.97 if bad else .5, .94, "Experiment", **centre)
    elif name == "axes_clip":
        ax.text(.98 if bad else .75, .5, "Endpoint", clip_on=True, **centre)
    elif name == "faint":
        ax.text(.5, .5, "Threshold", color="0.91" if bad else "0.2", **centre)
    elif name == "log":
        ax.set_yscale("log")
        ax.set_ylim(.1, 10)
        ax.plot([.2, .5, .8], [1, 0 if bad else .5, 2])
    elif name in ("scatter_legend", "line_legend"):
        xy = ([.2, .5, .8], [.3, .5, .3])
        if name == "scatter_legend":
            ax.scatter(*xy, label="Observed")
        else:
            ax.plot(*xy, "o-", label="Observed")
        ax.legend(loc="center" if bad else "upper center", framealpha=1)
    elif name in ("scatter_note", "rotated_note"):
        # In the rotated control, the point is clear of the label but
        # inside its axis-aligned bounding box.
        ax.scatter([.2, .5, .8], [.25, .5, .25])
        if name == "rotated_note":
            xy = (.5, .5) if bad else (.43, .6)
            ax.annotate("Measurement", xy, rotation=45, bbox=box, **centre)
        else:
            ax.annotate("Peak", (.5, .5 if bad else .7), bbox=box, **centre)
    elif name in ("scatter_limits", "line_limits"):
        # All three recorded points must be visible.
        xy = ([.2, .5, .8], [.25, .5, 1.1 if bad else .9])
        if name == "scatter_limits":
            ax.scatter(*xy)
        else:
            ax.plot(*xy, "o-")
    elif name in ("markevery", "segment"):
        style = dict(marker="o", markevery=1) if name == "markevery" else {}
        ax.plot([.2, .5, .8], [.5, .5, .5], **style)
        ax.text(.5, .5 if bad else .7, "Reading", bbox=box, **centre)
    elif name == "mark_rim":
        # Only the top of the circle is obscured. Its centre stays visible.
        ax.scatter([.5], [.5], s=24**2)
        ax.text(.5, .565 if bad else .7, "Reading", bbox=box, **centre)
    elif name == "rim_clip":
        # Require the entire symbol, including its right edge, to be visible.
        ax.scatter([.985 if bad else .9], [.5], s=24**2)
    elif name == "transparent_key":
        # Cross the key's lower padding, clear of the label and handle.
        ax.plot([.15, .85], [.42, .42], label="Observed")
        ax.legend(loc="center", borderpad=1.5, framealpha=1 if bad else 0)
    elif name == "dash_gap":
        # At 1 pt line width the control consists of two dashes separated
        # by an equal length of empty space around the centred label.
        third = .8 * ax.bbox.width * 72 / fig.dpi / 3
        style = "-" if bad else (0, (third, third))
        ax.plot([.1, .9], [.5, .5], lw=1, ls=style)
        ax.text(.5, .5, "Reading", bbox=box, **centre)
    else:
        raise ValueError(name)
    return fig


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(out):
    counts = dict(TP=0, FP=0, FN=0, TN=0)
    rows = []
    out.mkdir()
    for name in PROBES:
        for bad in (True, False):
            fig = specimen(name, bad)
            issues = audit_figure(fig)
            positive = any(i["severity"] in ("error", "warning") for i in issues)
            category = ("T" if positive == bad else "F") + ("P" if positive else "N")
            counts[category] += 1
            image = out / f"{name}-{'bad' if bad else 'control'}.png"
            fig.canvas.print_png(image)
            rows.append(dict(image=image.name, sha256=digest(image), bad=bad,
                             outcome=category, issues=issues))
    return dict(counts=counts, probes=rows)


def validate(folder, source):
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    data_hash = digest(source)
    files = manifest["files"]
    required = {"figure.pdf", "figure.png", "figure.svg", "outlined.svg", "thumb.png"}
    if source.parent == folder:
        required.add("data.csv")
    if not required <= files.keys() or data_hash != manifest["input_sha256"]:
        raise ValueError("Incomplete manifest or mismatched input SHA-256")
    for filename, expected in files.items():
        if digest(folder / filename) != expected:
            raise ValueError(f"SHA-256 mismatch for {filename}")
    return dict(input_sha256=data_hash, checked_files=len(files), issues=manifest["issues"])


def rebuild(out):
    # Time only gallery() calls. Check exported files separately.
    results = {}
    combined = hashlib.sha256()
    for case in CASES:
        row = results[case] = {}
        folder = out / case
        try:
            start = perf_counter()
            try:
                gallery(case, out=out, seed=42, dpi=300)
            finally:
                row["seconds"] = perf_counter() - start
            row.update(validate(folder, folder / "data.csv"))
            combined.update((folder / "data.csv").read_bytes())
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
    complete = all("error" not in row for row in results.values())
    return dict(seed=42, dpi=300, seconds=sum(row["seconds"] for row in results.values()),
                concatenated_csv_sha256=combined.hexdigest() if complete else None, cases=results)


def chinese(out, font):
    source = out / "input.csv"
    source.write_text("时间,温度,组别\n1,20,对照\n2,21,对照\n1,22,实验\n2,24,实验\n",
                      encoding="utf-8", newline="\n")
    folder = out / "chinese"
    plot(source, x="时间", y="温度", group="组别", font=font, out=folder)
    result = validate(folder, source)
    pdf = folder / "figure.pdf"
    fonts = inspect_file(pdf)["fonts"]
    pdf_text = PdfReader(pdf).pages[0].extract_text()
    svg = ElementTree.parse(folder / "figure.svg")
    svg_text = "\n".join("".join(node.itertext()) for node in svg.findall(".//{*}text"))
    labels = ("时间", "温度", "对照", "实验")
    if not fonts or not all(f["embedded"] for f in fonts):
        raise ValueError("Cannot confirm embedded PDF fonts")
    if not all(label in pdf_text and label in svg_text for label in labels):
        raise ValueError("Missing Chinese text in PDF or SVG")
    return dict(font=font, pdf_fonts=fonts, verified_labels=labels, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New output directory")
    parser.add_argument("--font", help="Installed family for an optional Chinese CSV test")
    args = parser.parse_args()
    try:
        args.out.mkdir(parents=True)
    except FileExistsError:
        parser.error("Choose a new directory for --out")
    packages = ("scifig-workflow", "matplotlib", "numpy", "Pillow", "pypdf")
    report = dict(python=platform.python_version(), system=platform.system(),
                  versions={key: version(key) for key in packages})
    with mpl.rc_context({k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}):
        report.update(measure(args.out / "probes"))
        report["gallery"] = rebuild(args.out / "gallery")
        if args.font:
            try:
                report["chinese"] = chinese(args.out, args.font)
            except Exception as exc:
                report["chinese"] = dict(font=args.font, error=f"{type(exc).__name__}: {exc}")
    path = args.out / "report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")
    cases = report["gallery"]["cases"]
    failed = [key for key, row in cases.items() if "error" in row]
    print(report["counts"], f"Gallery {len(cases)-len(failed)}/{len(cases)}",
          f"{report['gallery']['seconds']:.3f} s", path)
    if failed or "error" in report.get("chinese", {}):
        raise SystemExit("Build or verification failed. See report.json for details.")


if __name__ == "__main__":
    main()
