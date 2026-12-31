"""Build a real LaTeX placement proof in a new directory. Requires pdflatex."""
import argparse
import json
from pathlib import Path
import subprocess

from scifig_workflow import inspect_file, plot, verify
from scifig_workflow.workflow import RESOURCES

DOCUMENT = r"""\documentclass[10pt]{article}
\usepackage[paperwidth=210mm,paperheight=297mm,margin=14mm]{geometry}
\usepackage{graphicx}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\begin{document}
\section*{Two temperature records}
The North sensor has no reading at minute 10. The South series continues through the gap.
Both sensors report in degrees Celsius. The three views below use the same ten rows.

\bigskip
\begin{minipage}[t]{88.9mm}
\textbf{a\quad Reduced from 182 mm}\par
\includegraphics[width=\linewidth]{wide/figure.pdf}
\end{minipage}\hfill
\begin{minipage}[t]{88.9mm}
\textbf{b\quad Drawn at 88.9 mm}\par
\includegraphics[width=\linewidth]{narrow/figure.pdf}
\end{minipage}

\bigskip
\textbf{c\quad Two-column width, 182 mm}\par
\includegraphics[width=\linewidth]{wide/figure.pdf}

\textbf{Figure 1.} Compare the tick labels, legend, and missing observation at the final size.
A smaller placement reduces both type and stroke widths. Drawing at the target width preserves type size.
\end{document}
"""


def build(folder):
    folder.mkdir(parents=True, exist_ok=False)
    table = folder / "measurements.csv"
    table.write_bytes(RESOURCES.joinpath("sample.csv").read_bytes())
    reports = {}
    for name, width in (("wide", 182), ("narrow", 88.9)):
        plot(table, x="minute", y="temperature_C", group="site", xlabel="Time (min)",
             ylabel="Temperature (°C)", width_mm=width, out=folder / name)
        if not verify(folder / name, input=table)["matches"]:
            raise ValueError("Unexpected changes to the table or outputs.")
        reports[name] = inspect_file(folder / name / "figure.pdf")
    reports["scaled"] = inspect_file(folder / "wide/figure.pdf", width_mm=88.9)
    (folder / "proof.tex").write_text(DOCUMENT, encoding="ascii")
    result = subprocess.run(["pdflatex", "-no-shell-escape", "-interaction=batchmode",
                             "-halt-on-error", "proof.tex"], cwd=folder,
                            stdout=subprocess.DEVNULL, timeout=90)
    if result.returncode:
        raise RuntimeError("Check your TeX installation and the local proof.log.")
    page = reports["page"] = inspect_file(folder / "proof.pdf")
    (folder / "measurements.json").write_text(json.dumps(reports, indent=2), encoding="utf8")
    for name, report in reports.items():
        print(name, "pt", report["min_text_pt"], report["min_stroke_pt"],
              "embedded", all(f["embedded"] for f in report["fonts"]))
    if len(page["pages"]) != 1 or not page["fonts"] or not all(f["embedded"] for f in page["fonts"]):
        raise ValueError("Check page breaks and font embedding.")
    for metric in ("min_text_pt", "min_stroke_pt"):
        if abs(page[metric] - reports["scaled"][metric]) > .015:
            raise ValueError(f"Unexpected placement for {metric}. Inspect the page.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="A new directory")
    build(parser.parse_args().out)
