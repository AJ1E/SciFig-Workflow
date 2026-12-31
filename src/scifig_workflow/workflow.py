"""Render local CSV files and deterministic examples without pyplot state."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import platform
import tempfile
import warnings
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, NullFormatter, MaxNLocator
from matplotlib.transforms import ScaledTranslation
from matplotlib.font_manager import FontProperties, findfont
from PIL import Image

from .audit import audit_figure
from .provenance import digest, source_hashes, versions
from .cases import CASES, draw, make_data
from .info import CASE_INFO

RESOURCES = files(__package__)
THEMES = json.loads(RESOURCES.joinpath("themes.json").read_text("utf-8"))
COMPARISONS = {"intervals", "paired", "band", "heatmaps"}
COLORS = ["#155b91", "#b24914", "#007666", "#714386", "#845700", "#474c53"]
MARKERS = ["o", "s", "^", "D", "v", "P"]


def read_table(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, None)
    if not header or not all(h.strip() for h in header) or len(set(header)) != len(header):
        raise ValueError("Supply a UTF-8 CSV header with unique, non-empty column names.")
    rows = []
    for fields in reader:
        if not fields:
            raise ValueError(f"Line {reader.line_num}: remove the empty row or supply all fields.")
        if len(fields) != len(header):
            raise ValueError(f"Line {reader.line_num}: expected {len(header)} fields. Check commas and quotes.")
        rows.append(dict(zip(header, fields, strict=True)))
    if not rows:
        raise ValueError("Empty table. Add measurements below the header.")
    return rows


def number(value, field, line):
    try:
        v = float(value)
        if math.isfinite(v):
            return v
    except ValueError:
        pass
    raise ValueError(f"Record {line}, {field}: supply a finite number without units.")


def require_columns(rows, fields):
    missing = set(fields) - rows[0].keys()
    if missing:
        raise ValueError(f"Missing columns {sorted(missing)}. Choose from {list(rows[0])}.")


def records_csv(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def case_table(raw, example):
    rows = read_table(raw)
    require_columns(rows, example)
    if rows[0].keys() != example.keys():
        raise ValueError(f"Match the example header exactly: {list(example)}.")
    for i, row in enumerate(rows, 1):
        for k, kind in example.items():
            if not row[k].strip():
                raise ValueError(f"Record {i}: fill missing {k}.")
            if isinstance(kind, str) and row[k] != row[k].strip():
                raise ValueError(f"Record {i}: remove surrounding whitespace from {k}.")
            if not isinstance(kind, str):
                row[k] = number(row[k], k, i)
    return rows


@contextmanager
def canvas(width, theme="paper", font=None, baseline=False):
    if not math.isfinite(width) or not 65 <= width <= 300:
        raise ValueError("Choose a finished width from 65 to 300 mm.")
    if theme not in THEMES:
        raise ValueError(f"Choose a theme from {list(THEMES)}.")
    if font:
        try:
            findfont(FontProperties(family=[font]), fallback_to_default=False)
        except ValueError as exc:
            raise ValueError("Font missing. Install that family or omit --font for DejaVu Sans.") from exc
    params = {k: v for k, v in mpl.rcParamsDefault.items() if k != "backend"}
    params.update({"pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "SciFig",
                   "font.family": [font or "DejaVu Sans"], "text.parse_math": False,
                   "figure.facecolor": "white", "savefig.facecolor": "white"})
    if not baseline:
        params.update(THEMES[theme])
    with mpl.rc_context(params), warnings.catch_warnings():
        warnings.filterwarnings("error", message="Glyph .* missing from font.*")
        w = width / 25.4
        fig = Figure(figsize=(w, max(2.7, w * 4.4 / 7.2)), layout="constrained")
        FigureCanvasAgg(fig)
        try:
            yield fig
        except UserWarning as exc:
            raise ValueError("A glyph could not be rendered. Select an installed font covering your labels.") from exc


def save(fig, dest, raw, metadata, dpi, source, script, base=None):
    if not isinstance(dpi, int) or not 72 <= dpi <= 600:
        raise ValueError("Choose an integer PNG resolution of 72 to 600 dpi.")
    dest = Path(dest)
    dest.mkdir(exist_ok=True, parents=True)
    if source is not None and (dest / "data.csv").exists() and metadata.get("case"):
        raise ValueError("That case folder contains data.csv. Use a fresh --out for custom data.")
    issues = audit_figure(fig)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        temp = Path(tmp)
        if source is None:
            (temp / "data.csv").write_bytes(raw)
        fig.savefig(temp / "figure.png", dpi=dpi)
        fig.savefig(temp / "figure.pdf", dpi=dpi, metadata={"CreationDate": None, "ModDate": None})
        # Git stores SVGs with LF. Hash the same bytes on every platform.
        for name, fonttype in (("figure.svg", "none"), ("outlined.svg", "path")):
            with mpl.rc_context({"svg.fonttype": fonttype}), (temp / name).open(
                "w", encoding="utf-8", newline="\n"
            ) as stream:
                fig.savefig(stream, format="svg", dpi=dpi, metadata={"Date": None})
        with Image.open(temp / "figure.png") as preview:
            preview.thumbnail((640, 420), Image.Resampling.LANCZOS)
            preview.convert("RGB").save(temp / "thumb.png")
        if base:
            base(temp / "baseline.png")
        metadata.update({
            "input_sha256": digest(raw), "input": "data.csv" if source is None else "user-supplied CSV",
            "script": script, "script_sha256": digest(RESOURCES.joinpath(script).read_bytes()),
            "python": platform.python_version(),
            "schema": 2, "sources": source_hashes(), "versions": versions(),
            "size_mm": [round(x * 25.4, 4) for x in fig.get_size_inches()],
            "dpi": dpi, "issues": issues,
            "files": {p.name: digest(p.read_bytes()) for p in sorted(temp.iterdir())},
        })
        (temp / "manifest.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                                            encoding="utf-8", newline="\n")
        targets = [(p, dest / p.name) for p in temp.iterdir()]
        if source is not None and any(t.resolve() == Path(source).resolve() for _, t in targets):
            raise ValueError("Choose a separate output directory to protect your source file.")
        if source is not None and any(target.exists() for _, target in targets):
            warnings.warn("Replacing existing outputs. Use separate --out directories to keep variants.",
                          RuntimeWarning, stacklevel=2)
        for p, target in sorted(targets, key=lambda pair: pair[1].name == "manifest.json"):
            os.replace(p, target)
    return metadata


def gallery(case=None, *, out="figures", input=None, seed=42, dpi=300):
    """Build one case or the whole gallery. User tables are never copied."""
    if input is not None and not case:
        raise ValueError("Choose one --case when supplying --input.")
    results = {}
    for key in ([case] if case else CASES):
        if key not in CASES:
            raise ValueError(f"Choose a case from {list(CASES)}.")
        example = make_data(key, seed)
        raw = records_csv(example) if input is None else Path(input).read_bytes()
        rows = case_table(raw, example[0])

        def baseline(path):
            with canvas(182.88, baseline=True) as original:
                draw(key, rows, original, baseline=True)
                original.savefig(path, dpi=dpi)

        with canvas(182.88) as fig:
            draw(key, rows, fig)
            args = f"--seed {seed}" if input is None else "--input MY.csv"
            meta = dict(case=key, rows=len(rows), seed=seed if input is None else None,
                        synthetic=input is None, **CASE_INFO[key],
                        command=f"scifig-workflow gallery --case {key} {args} --dpi {dpi} --out figures")
            results[key] = save(fig, Path(out) / key, raw, meta, dpi, input, "cases.py",
                                baseline if key in COMPARISONS else None)
    return results


def _series_legend(ax, handles, labels):
    """Choose a column count from rendered text widths in the active font."""
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Center the legend on the axes. Leave room for the y labels on narrow plots.
    width = ax.bbox.width * .98
    title = ax.title.get_window_extent(renderer)
    offset = max(0, title.y1 - ax.bbox.y1) if ax.title.get_text() else 0
    transform = ax.transAxes + ScaledTranslation(0, (offset + 2) / fig.dpi, fig.dpi_scale_trans)
    for n in range(min(3, len(labels)), 0, -1):
        legend = ax.legend(handles, list(map(str, range(len(labels)))), loc="lower center", bbox_to_anchor=(.5, 1),
                           bbox_transform=transform, borderaxespad=.2, borderpad=.25,
                           columnspacing=1.1, handlelength=1.6, handletextpad=.5,
                           numpoints=1, ncols=n)
        for text, label in zip(legend.get_texts(), labels, strict=True):
            text.set_text(label)
        box = legend.get_window_extent(renderer)
        if box.width <= width or n == 1:
            break
    if box.width > width:
        # Wrap at whitespace only. A single long identifier should stay searchable.
        # Leave it intact and let the bounds audit flag any remaining overflow.
        available = width - (box.width - max(
            t.get_window_extent(renderer).width for t in legend.get_texts()))
        for text in legend.get_texts():
            label = text.get_text()
            if " " not in label or "\n" in label or "  " in label:
                continue
            prop = text.get_fontproperties()
            lines = []
            for word in label.split(" "):
                candidate = lines[-1] + " " + word if lines else word
                if lines and renderer.get_text_width_height_descent(candidate, prop, False)[0] <= available:
                    lines[-1] = candidate
                else:
                    lines.append(word)
            text.set_text("\n".join(lines))
        box = legend.get_window_extent(renderer)
    # Preserve space for data and labels when stacking many groups.
    needed = (box.height + offset + 6) / fig.dpi + 1.9
    if needed > fig.get_figheight():
        fig.set_figheight(needed)


def plot(path, *, x, y, group=None, low=None, high=None, kind="line", log_y=False,
         xlabel=None, ylabel=None, title=None, theme="paper", font=None, width_mm=160,
         dpi=300, out="figures"):
    """Plot raw observations. Empty y cells break a line at the recorded x."""
    raw = Path(path).read_bytes()
    rows = read_table(raw)
    if bool(low) != bool(high):
        raise ValueError("Supply both --low and --high interval columns.")
    if kind not in {"line", "scatter"}:
        raise ValueError("Choose line or scatter.")
    fields = [x, y] + [v for v in (group, low, high) if v]
    require_columns(rows, fields)
    if len(fields) != len(set(fields)):
        raise ValueError("Map each column to one role only.")
    groups = {}
    missing = 0
    for i, row in enumerate(rows, 1):
        key = row[group] if group else ""
        if group and not key.strip():
            raise ValueError(f"Record {i}: supply a group label.")
        a = number(row[x], x, i)
        if not row[y].strip() and not low and kind == "line":
            missing += 1
            b = u = v = math.nan
        else:
            b = number(row[y], y, i)
            u, v = (number(row[low], low, i), number(row[high], high, i)) if low else (b, b)
            if not u <= b <= v:
                raise ValueError(f"Record {i}: check that low <= y <= high.")
            if log_y and u <= 0:
                raise ValueError(f"Record {i}: a log axis requires positive values and bounds.")
        if key != key.strip():
            raise ValueError(f"Record {i}: remove surrounding whitespace from group labels.")
        data = groups.setdefault(key, [])
        if kind == "line" and data and data[-1][0] >= a:
            raise ValueError(f"Record {i}: duplicate or unordered x. Sort within group or use scatter for repeats.")
        data.append((a, b, u, v))
    if len(groups) > 6:
        raise ValueError("Split more than six groups into panels or choose a smaller set explicitly.")
    with canvas(width_mm, theme, font) as fig:
        ax = fig.subplots()
        handles = []
        for j, (name, data) in enumerate(groups.items()):
            a, b, u, v = np.array(data).T
            if not np.isfinite(b).any():
                raise ValueError("Every group needs at least one observed y value.")
            color = "#252525" if theme == "mono" else COLORS[j]
            line, = ax.plot(a, b, marker=MARKERS[j], ms=4.5, color=color, label=name,
                            ls=["-", "--", "-.", ":","--","-."][j] if kind == "line" else "none")
            handles.append(line)
            np.testing.assert_equal(line.get_xydata(), np.column_stack([a, b]))
            if low:
                ax.errorbar(a, b, yerr=[b-u, v-b], fmt="none", ecolor=color, capsize=3)
        ax.set(xlabel=xlabel or x, ylabel=ylabel or y, title=title or "")
        if log_y:
            ax.set_yscale("log")
            # Default log tick labels contain TeX, while user text is literal.
            ymin, ymax = ax.get_ylim()
            span = math.log10(ymax) - math.log10(ymin)
            if span < 1e-7:
                raise ValueError("Log tick labels would be indistinguishable. Use a linear axis.")
            if span < .55:
                ticks = MaxNLocator(nbins=4).tick_values(ymin, ymax)
                ax.set_yticks(ticks[(ticks >= ymin) & (ticks <= ymax)])
            elif span < 3:
                # A decade-only locator can give a single label, e.g. for 2..40.
                decades = np.arange(math.floor(math.log10(ymin)), math.ceil(math.log10(ymax)) + 1)
                factors = [1, 2, 5] if span < 2.1 else [1, 3]
                ticks = (np.power(10., decades[:, None]) * factors).ravel()
                ax.set_yticks(ticks[(ticks >= ymin) & (ticks <= ymax)])
            ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.10g}"))
            ax.yaxis.set_minor_formatter(NullFormatter())
        ax.grid(axis="y", color="#dce5ea", linewidth=.6)
        ax.set_axisbelow(True)
        if group:
            _series_legend(ax, handles, list(groups))
        options = dict(x=x, y=y, group=group, low=low, high=high, kind=kind, log_y=log_y,
                       xlabel=xlabel, ylabel=ylabel, title=title, theme=theme, font=font,
                       width_mm=width_mm, dpi=dpi)
        meta = dict(rows=len(rows), missing_y=missing, options=options, seed=None,
                    statistic="Raw y with supplied bounds" if low else "Raw y",
                    processing="Input order within group. No aggregation. " + (
                        "Empty y breaks a line." if kind == "line" and not low else "Complete observations required."),
                    command=["scifig-workflow", "plot", "MY.csv"] +
                    [token for k, val in options.items() if val is not None and val is not False
                     for token in (["--"+k.replace("_","-")] + ([] if val is True else [str(val)]))] + ["--out", "figures"])
        return save(fig, out, raw, meta, dpi, path, "workflow.py")
