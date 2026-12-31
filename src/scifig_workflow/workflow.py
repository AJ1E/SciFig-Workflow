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
from matplotlib.font_manager import FontProperties, findfont
from PIL import Image

from .audit import audit_figure
from .cases import CASES, draw, make_data
from .info import CASE_INFO
from .plots import PLOT_KINDS, render_generic_plot
from .provenance import digest, source_hashes, versions

RESOURCES = files(__package__)
THEMES = json.loads(RESOURCES.joinpath("themes.json").read_text("utf-8"))
COMPARISONS = {"intervals", "paired", "band", "heatmaps"}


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


def _render_png_buffer(fig, dpi):
    """Draw *fig* once on its Agg canvas at *dpi* and return (renderer, rgba ndarray)."""
    fig.set_dpi(dpi)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    rgba = np.asarray(fig.canvas.buffer_rgba())
    return renderer, rgba


def save(fig, dest, raw, metadata, dpi, source, script, base=None):
    if not isinstance(dpi, int) or not 72 <= dpi <= 600:
        raise ValueError("Choose an integer PNG resolution of 72 to 600 dpi.")
    dest = Path(dest)
    dest.mkdir(exist_ok=True, parents=True)
    if source is not None and (dest / "data.csv").exists() and metadata.get("case"):
        raise ValueError("That case folder contains data.csv. Use a fresh --out for custom data.")

    orig_dpi = fig.get_dpi()
    orig_engine = fig.get_layout_engine()
    try:
        # Single Agg draw at target DPI feeds audit_figure, figure.png, and thumb.png.
        renderer, rgba = _render_png_buffer(fig, dpi)
        issues = audit_figure(fig, _renderer=renderer, _buffer=rgba)
        rgb_image = Image.fromarray(rgba, mode="RGBA").convert("RGB")
        # Layout positions are solved; avoid re-running constrained_layout across PDF/SVG exports.
        if orig_engine is not None:
            fig.set_layout_engine("none")
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            temp = Path(tmp)
            if source is None:
                (temp / "data.csv").write_bytes(raw)
            rgb_image.save(temp / "figure.png", format="PNG", dpi=(dpi, dpi), compress_level=1)
            thumb = rgb_image.copy()
            thumb.thumbnail((640, 420), Image.Resampling.LANCZOS)
            thumb.save(temp / "thumb.png", format="PNG", compress_level=1)
            fig.savefig(temp / "figure.pdf", dpi=dpi, metadata={"CreationDate": None, "ModDate": None})
            # Git stores SVGs with LF. Hash the same bytes on every platform.
            for name, fonttype in (("figure.svg", "none"), ("outlined.svg", "path")):
                with mpl.rc_context({"svg.fonttype": fonttype}), (temp / name).open(
                    "w", encoding="utf-8", newline="\n"
                ) as stream:
                    fig.savefig(stream, format="svg", dpi=dpi, metadata={"Date": None})
            if base:
                base(temp / "baseline.png")
            sources = source_hashes()
            script_hash = sources.get(script) or digest(RESOURCES.joinpath(script).read_bytes())
            metadata.update({
                "input_sha256": digest(raw), "input": "data.csv" if source is None else "user-supplied CSV",
                "script": script, "script_sha256": script_hash,
                "python": platform.python_version(),
                "schema": 2, "sources": sources, "versions": versions(),
                "size_mm": [round(x * 25.4, 4) for x in fig.get_size_inches()],
                "dpi": dpi, "issues": issues,
                "files": {p.name: digest(p.read_bytes()) for p in sorted(temp.iterdir())},
            })
            (temp / "manifest.json").write_text(
                json.dumps(metadata, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                encoding="utf-8", newline="\n",
            )
            targets = [(p, dest / p.name) for p in temp.iterdir()]
            if source is not None and any(t.resolve() == Path(source).resolve() for _, t in targets):
                raise ValueError("Choose a separate output directory to protect your source file.")
            if source is not None and any(target.exists() for _, target in targets):
                warnings.warn("Replacing existing outputs. Use separate --out directories to keep variants.",
                              RuntimeWarning, stacklevel=2)
            for p, target in sorted(targets, key=lambda pair: pair[1].name == "manifest.json"):
                os.replace(p, target)
    finally:
        if orig_engine is not None:
            fig.set_layout_engine(orig_engine)
        fig.set_dpi(orig_dpi)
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
                _, buf = _render_png_buffer(original, dpi)
                Image.fromarray(buf, mode="RGBA").convert("RGB").save(
                    path, format="PNG", dpi=(dpi, dpi), compress_level=1
                )

        with canvas(182.88) as fig:
            draw(key, rows, fig)
            args = f"--seed {seed}" if input is None else "--input MY.csv"
            meta = dict(case=key, rows=len(rows), seed=seed if input is None else None,
                        synthetic=input is None, **CASE_INFO[key],
                        command=f"scifig-workflow gallery --case {key} {args} --dpi {dpi} --out figures")
            results[key] = save(fig, Path(out) / key, raw, meta, dpi, input, "cases.py",
                                baseline if key in COMPARISONS else None)
    return results


def plot(path, *, x, y, z=None, group=None, facet=None, low=None, high=None,
         kind="line", stat=None, baseline=None, higher_is_better=None,
         orientation=None, sort_by=None, log_x=False, log_y=False,
         xlabel=None, ylabel=None, zlabel=None, title=None,
         theme="paper", font=None, width_mm=160, dpi=300, out="figures"):
    """Plot a local UTF-8 CSV across 13 publication-ready chart types with strict honesty."""
    raw = Path(path).read_bytes()
    rows = read_table(raw)
    if bool(low) != bool(high):
        raise ValueError("Supply both --low and --high interval columns.")
    if kind not in PLOT_KINDS:
        raise ValueError(f"Choose --kind from {list(PLOT_KINDS)}.")
    fields = [x, y] + [v for v in (z, group, facet, low, high) if v]
    require_columns(rows, fields)
    if len(fields) != len(set(fields)):
        raise ValueError("Map each column to one role only.")

    with canvas(width_mm, theme, font) as fig:
        rendered = render_generic_plot(
            fig, rows, x=x, y=y, z=z, group=group, facet=facet,
            low=low, high=high, kind=kind, stat=stat, baseline=baseline,
            higher_is_better=higher_is_better, orientation=orientation,
            sort_by=sort_by, log_x=log_x, log_y=log_y, xlabel=xlabel, ylabel=ylabel,
            zlabel=zlabel, title=title, theme=theme,
        )
        options = dict(x=x, y=y, group=group, low=low, high=high, kind=kind, log_x=log_x, log_y=log_y,
                       xlabel=xlabel, ylabel=ylabel, title=title, theme=theme, font=font,
                       width_mm=width_mm, dpi=dpi)
        for opt_k, opt_v in (
            ("z", z), ("facet", facet), ("stat", stat), ("baseline", baseline),
            ("higher_is_better", higher_is_better), ("orientation", orientation),
            ("sort_by", sort_by), ("zlabel", zlabel),
        ):
            if opt_v is not None:
                options[opt_k] = opt_v

        def _flag_name(k):
            return "--sort" if k == "sort_by" else "--" + k.replace("_", "-")

        cmd_tokens = []
        for k, val in options.items():
            if val is None or val is False:
                continue
            cmd_tokens.append(_flag_name(k))
            if val is not True:
                cmd_tokens.append(str(val))

        meta = dict(
            rows=len(rows),
            missing_y=rendered["missing_y"],
            options=options,
            seed=None,
            statistic=rendered["statistic"],
            processing=rendered["processing"],
            command=["scifig-workflow", "plot", "MY.csv"] + cmd_tokens + ["--out", "figures"],
        )
        return save(fig, out, raw, meta, dpi, path, "workflow.py")
