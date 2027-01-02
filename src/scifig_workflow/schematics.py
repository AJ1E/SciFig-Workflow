"""Dependency-free deterministic vector schematics and exact academic tables.

Graph specs use ``nodes`` (or ``stages``/``components``) with unique ``id``
values and ``edges`` with ``source``/``target``. Coordinates, layers, labels,
counts, tensor dimensions, frozen flags, and edge kinds are explicit inputs.
No graph layout or scientific quantity is inferred nondeterministically.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
import textwrap
from collections.abc import Mapping
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, Polygon, Rectangle

from .workflow import canvas

SCHEMATIC_KINDS = (
    "algorithm_flowchart", "network_diagram", "neural_arch", "control_block",
    "system_arch", "math_geometry",
)


def _export(fig, out_dir):
    if out_dir is None:
        return dict(files={}, sha256={})
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    files = {}
    with mpl.rc_context({"pdf.fonttype": 42, "svg.hashsalt": "SciFig"}):
        for name in ("figure.png", "figure.pdf", "figure.svg", "outlined.svg"):
            path = dest / name
            if path.suffix == ".svg":
                with mpl.rc_context({"svg.fonttype": "path" if name == "outlined.svg" else "none"}):
                    with path.open("w", encoding="utf-8", newline="\n") as stream:
                        fig.savefig(stream, format="svg", metadata={"Date": None})
            elif path.suffix == ".pdf":
                fig.savefig(path, metadata={"CreationDate": None, "ModDate": None})
            else:
                fig.savefig(path, dpi=300)
            files[name] = str(path.resolve())
    return dict(files=files, sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                                    for name, path in files.items()})


def _latex(value):
    replacements = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
                    "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
                    "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
                    "\n": r"\newline{}", "\r": ""}
    return "".join(replacements.get(c, c) for c in str(value))


def render_three_line_table(headers, rows, *, title="", caption="", footnotes=None,
                            alignments=None, width_mm=146.5, font=None, out_dir=None):
    """Render exact cell text and three rules; export CSV without numeric coercion.

    Values are stringified exactly once (``str``), never rounded, sorted, or
    aggregated. TeX text is escaped; callers can add mathematical markup to a
    copy themselves. Alignment values are left/center/right or l/c/r.
    """
    headers = list(headers)
    original_rows = [list(r[h] for h in headers) if isinstance(r, Mapping) else list(r) for r in rows]
    if not headers or any(len(row) != len(headers) for row in original_rows):
        raise ValueError("Supply headers and rows with exactly one cell per header.")
    strings = [[str(value) for value in row] for row in original_rows]
    labels = [str(h) for h in headers]
    footnotes = [footnotes] if isinstance(footnotes, str) else list(footnotes or [])
    aliases = {"l": "left", "c": "center", "r": "right"}
    if alignments is None:
        auto_aligns = []
        for col_i in range(len(headers)):
            col_vals = [str(r[col_i]).strip() for r in strings if str(r[col_i]).strip()]
            num_like = sum(1 for v in col_vals if v.upper() in {"DNC", "OOM", "N/A", "—", "-"} or any(ch.isdigit() for ch in v))
            auto_aligns.append("right" if (col_i > 0 and col_vals and num_like == len(col_vals)) else "left")
        aligns = auto_aligns
    else:
        aligns = [aliases.get(a, a) for a in alignments]
    if len(aligns) != len(headers) or any(a not in ("left", "center", "right") for a in aligns):
        raise ValueError("Give one left/center/right alignment per column.")
    raw = io.StringIO(newline="")
    writer = csv.writer(raw, lineterminator="\n")
    writer.writerow(labels)
    writer.writerows(strings)
    csv_text = raw.getvalue()
    latex_lines = [r"\begin{table}", r"\centering"]
    if title or caption:
        latex_lines.append(r"\caption{" + _latex(" ".join(s for s in (title, caption) if s)) + "}")
    latex_lines.extend([r"\begin{tabular}{" + "".join(a[0] for a in aligns) + "}",
                        r"\toprule[1.5pt]", " & ".join(map(_latex, labels)) + r" \\",
                        r"\midrule[0.75pt]"])
    latex_lines.extend(" & ".join(map(_latex, row)) + r" \\" for row in strings)
    latex_lines.extend([r"\bottomrule[1.5pt]", r"\end{tabular}"])
    latex_lines.extend(r"\par\footnotesize " + _latex(note) for note in footnotes)
    latex_lines.append(r"\end{table}")
    latex = "\n".join(latex_lines) + "\n"

    def md_cell(value):
        return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>").replace("\r", "")

    md_rows = ["| " + " | ".join(map(md_cell, labels)) + " |",
               "| " + " | ".join({"left": ":---", "center": ":---:", "right": "---:"}[a] for a in aligns) + " |"]
    md_rows.extend("| " + " | ".join(map(md_cell, row)) + " |" for row in strings)
    markdown = ((title + "\n\n") if title else "") + "\n".join(md_rows) + "\n"
    if caption or footnotes:
        markdown += "\n" + "\n\n".join(str(v) for v in [caption, *footnotes] if v) + "\n"
    lengths = [
        max(
            len(str(labels[i]).split("\n")[0]) + 5,
            max((len(str(row[i]).split("\n")[0]) for row in strings), default=0) + 3,
        )
        for i in range(len(headers))
    ]
    fractions = np.asarray(lengths, dtype=float) / sum(lengths)
    font_size = min(9.5, width_mm / 25.4 * 72 / (sum(lengths) * 0.56))
    font_size = max(3.0, font_size)
    max_title_chars = max(24, int((width_mm / 25.4 * 72 * 0.90) / (9.5 * 0.56)))
    wrapped_title = textwrap.fill(str(title), width=max_title_chars) if title else ""
    title_lines = wrapped_title.count("\n") + 1 if wrapped_title else 0
    max_note_chars = max(30, int((width_mm / 25.4 * 72 * 0.92) / (7.5 * 0.54)))
    wrapped_notes = [textwrap.fill(str(n), width=max_note_chars) for n in ([caption] if caption else []) + footnotes]
    total_note_lines = sum(n.count("\n") + 1 for n in wrapped_notes)
    row_heights = [max(str(cell).count("\n") + 1 for cell in row) for row in [labels, *strings]]
    row_pt = max(13, font_size * 1.6)
    title_pt = (title_lines * 13 + 10) if wrapped_title else 4
    note_pt = total_note_lines * 12 + len(wrapped_notes) * 7 + (10 if total_note_lines else 6)
    height_pt = title_pt + sum(row_heights) * row_pt + note_pt
    with canvas(width_mm, font=font) as fig:
        fig.set_layout_engine("none")
        fig.set_size_inches(width_mm / 25.4, height_pt / 72)
        ax = fig.add_axes((0.035, 0.02, 0.93, 0.96))
        ax.set(xlim=(0, 1), ylim=(0, height_pt))
        ax.axis("off")
        top = height_pt - title_pt
        if wrapped_title:
            ax.text(0.5, height_pt - 3, wrapped_title, ha="center", va="top", fontsize=9.5, weight="bold")
        positions = np.r_[0, np.cumsum(fractions)]
        cursor = top
        ax.plot([0, 1], [cursor, cursor], color="black", linewidth=1.5, solid_capstyle="butt")
        for index, (row, lines) in enumerate(zip([labels, *strings], row_heights, strict=True)):
            h = lines * row_pt
            for column, value in enumerate(row):
                a = aligns[column]
                xpos = {"left": positions[column] + 0.012,
                        "center": (positions[column] + positions[column + 1]) / 2,
                        "right": positions[column + 1] - 0.012}[a]
                ax.text(xpos, cursor - h / 2, value, ha=a, va="center", fontsize=font_size,
                        weight="bold" if index == 0 else "normal", parse_math=False)
            cursor -= h
            if index == 0:
                ax.plot([0, 1], [cursor, cursor], color="black", linewidth=0.75, solid_capstyle="butt")
        ax.plot([0, 1], [cursor, cursor], color="black", linewidth=1.5, solid_capstyle="butt")
        for note in wrapped_notes:
            n_lines = note.count("\n") + 1
            cursor -= 6
            ax.text(0, cursor, note, va="top", fontsize=7.5, parse_math=False)
            cursor -= n_lines * 11
        exported = _export(fig, out_dir)
    if out_dir is not None:
        for name, value in (("table.tex", latex), ("table.md", markdown), ("data.csv", csv_text)):
            path = Path(out_dir) / name
            path.write_text(value, encoding="utf-8", newline="\n")
            exported["files"][name] = str(path.resolve())
            exported["sha256"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(fig=fig, figure=fig, headers=headers, rows=original_rows,
                latex_booktabs=latex, markdown=markdown, data_csv=csv_text,
                rule_widths_pt=[1.5, 0.75, 1.5], font_size_pt=font_size,
                warnings=["Essential table text is below 7 pt; split the table or increase width."] if font_size < 7 else [],
                **exported)


def _graph(kind, spec):
    raw_nodes = spec.get("nodes", spec.get("stages", spec.get("components", spec.get("layers", []))))
    nodes = [dict(n) if isinstance(n, Mapping) else dict(id=str(n), label=str(n)) for n in raw_nodes]
    ids = [n.get("id") for n in nodes]
    if not ids or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Supply non-empty, unique string node IDs.")
    edges = []
    raw_edges = spec.get("edges")
    if raw_edges is None:
        raw_edges = list(zip(ids, ids[1:])) if kind != "network_diagram" else []
    for raw in raw_edges:
        edge = dict(raw) if isinstance(raw, Mapping) else dict(source=raw[0], target=raw[1])
        edge["source"] = edge.get("source", edge.get("from"))
        edge["target"] = edge.get("target", edge.get("to"))
        if edge["source"] not in ids or edge["target"] not in ids:
            raise ValueError(f"Dangling edge: {edge['source']!r} -> {edge['target']!r}.")
        edges.append(edge)
    lookup = {n["id"]: n for n in nodes}
    for obj in [*nodes, *edges]:
        if "count" in obj and (not isinstance(obj["count"], int) or isinstance(obj["count"], bool) or obj["count"] < 0):
            raise ValueError("Counts must be nonnegative integers.")
    for node in nodes:
        outgoing = [e for e in edges if e["source"] == node["id"] and not e.get("feedback")]
        if len(outgoing) < 2 or "count" not in node or node.get("overlapping_branches"):
            continue
        counts = [e.get("count", lookup[e["target"]].get("count")) for e in outgoing]
        if any(count is None for count in counts):
            raise ValueError(f"Supply all branch counts for {node['id']} to reconcile its input count.")
        if sum(counts) != node["count"]:
            raise ValueError(f"Branch counts for {node['id']} do not reconcile: {sum(counts)} != {node['count']}.")
    return nodes, edges


def _positions(nodes, edges, layout):
    if layout not in ("layered", "circular"):
        raise ValueError("layout must be layered or circular.")
    positions = {}
    if layout == "circular":
        for i, node in enumerate(nodes):
            angle = math.pi / 2 - 2 * math.pi * i / len(nodes)
            positions[node["id"]] = (2 * math.cos(angle), 2 * math.sin(angle))
    else:
        # Stable Kahn traversal: cycles stay in a final layer, rather than looping.
        levels = {n["id"]: 0 for n in nodes}
        remaining = {n["id"] for n in nodes}
        depth = 0
        while remaining:
            ready = [n["id"] for n in nodes if n["id"] in remaining and not any(
                e["target"] == n["id"] and e["source"] in remaining and not e.get("feedback")
                and not e.get("skip") and e.get("kind") != "residual" for e in edges)]
            if not ready:
                ready = [n["id"] for n in nodes if n["id"] in remaining]
            for node_id in ready:
                levels[node_id] = depth
                remaining.remove(node_id)
            depth += 1
        for node in nodes:
            levels[node["id"]] = node.get("layer", levels[node["id"]])
        layers = sorted(set(levels.values()), key=lambda v: (isinstance(v, str), v))
        for index, layer in enumerate(layers):
            group = [n for n in nodes if levels[n["id"]] == layer]
            for row, node in enumerate(group):
                positions[node["id"]] = (index * 3.3, (len(group) - 1) * 0.95 - row * 1.9)
    for node in nodes:
        if "pos" in node:
            point = node["pos"]
            if len(point) != 2 or not all(math.isfinite(v) for v in point):
                raise ValueError("Node pos must contain two finite coordinates.")
            positions[node["id"]] = tuple(point)
    return positions


def _containers(ax, spec, positions):
    groups = list(spec.get("containers", []))
    # Only treat spec['layers'] as containers when they are container dicts referencing existing node IDs
    for item in spec.get("layers", []):
        if isinstance(item, Mapping) and (item.get("nodes") or item.get("components")):
            groups.append(item)
    repeat = spec.get("repeat", spec.get("repeat_groups", []))
    if isinstance(repeat, Mapping):
        repeat = [repeat]
    groups.extend(dict(group, repeat=True) for group in repeat)
    for group in groups:
        ids = group.get("nodes", group.get("components", []))
        if not ids or any(i not in positions for i in ids):
            raise ValueError("Container nodes must reference existing node IDs.")
        points = [positions[i] for i in ids]
        x0, x1 = min(p[0] for p in points) - 1.15, max(p[0] for p in points) + 1.15
        y0, y1 = min(p[1] for p in points) - 0.7, max(p[1] for p in points) + 0.9
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="none", edgecolor="#69747c",
                               linewidth=0.8, linestyle="--" if group.get("repeat") else "-", zorder=0))
        label = group.get("label", group.get("id", ""))
        if group.get("times") is not None:
            label += f" × {group['times']}"
        ax.text(x0 + 0.08, y1 - 0.05, label, ha="left", va="top", fontsize=8, parse_math=True)


def _geometry(ax, spec):
    ax.set_aspect("equal", adjustable="box")
    if spec.get("axes", True):
        ax.axhline(0, color="#5b6166", linewidth=0.65)
        ax.axvline(0, color="#5b6166", linewidth=0.65)
    else:
        ax.axis("off")
    for vector in spec.get("vectors", []):
        start = vector.get("start", vector.get("origin", [0, 0]))
        end = vector.get("end")
        if end is None:
            end = np.asarray(start) + np.asarray(vector["components"])
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=11,
                                     color=vector.get("color", "#155b91"), linewidth=1.2))
        if vector.get("label"):
            ax.annotate(vector["label"], end, xytext=(4, 5), textcoords="offset points", parse_math=True)
    for polygon in spec.get("polygons", []):
        if isinstance(polygon, Mapping):
            points, label = polygon["points"], polygon.get("label")
        else:
            points, label = polygon, None
        ax.add_patch(Polygon(points, closed=True, fill=False, linewidth=1.0, edgecolor="#155b91"))
        if label:
            ax.text(*np.mean(points, axis=0), label, ha="center", parse_math=True)
    for circle in spec.get("circles", []):
        if not math.isfinite(circle["radius"]) or circle["radius"] <= 0:
            raise ValueError("Circle radius must be positive and finite.")
        ax.add_patch(Circle(circle.get("center", (0, 0)), circle["radius"], fill=False, linewidth=1.0))
    for line in [*spec.get("lines", []), *spec.get("projections", [])]:
        a, b = line["start"], line["end"]
        ax.plot([a[0], b[0]], [a[1], b[1]], linestyle=line.get("linestyle", "--"), linewidth=0.8, color="#59656e")
        if line.get("label"):
            ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, line["label"], parse_math=True)
    for text in spec.get("annotations", []):
        ax.text(*text.get("xy", text.get("pos", (0, 0))), text.get("text", text.get("label", "")), parse_math=True)
    ax.autoscale_view()
    ax.margins(0.18)
    if spec.get("xlim") is not None:
        ax.set_xlim(spec["xlim"])
    if spec.get("ylim") is not None:
        ax.set_ylim(spec["ylim"])


def render_schematic(kind, spec, *, width_mm=146.5, theme="paper", font=None, out_dir=None):
    """Render one of six schematic types with validated explicit topology."""
    from .selector import check_prohibited_design
    if kind not in SCHEMATIC_KINDS:
        raise ValueError(f"Choose a schematic kind from {SCHEMATIC_KINDS}.")
    prohibited = check_prohibited_design(spec)
    if not prohibited["allowed"]:
        raise ValueError(" ".join(v["reason"] for v in prohibited["violations"]))
    positions = {}
    nodes, edges = ([], []) if kind == "math_geometry" else _graph(kind, spec)
    with canvas(width_mm, theme, font) as fig:
        ax = fig.add_subplot()
        if kind == "math_geometry":
            _geometry(ax, spec)
        else:
            ax.set_aspect("equal", adjustable="box")
            positions = _positions(nodes, edges, spec.get("layout", "layered"))
            _containers(ax, spec, positions)
            patches = {}
            for node in nodes:
                point = positions[node["id"]]
                x, y = point
                shape = node.get("shape", node.get("kind", node.get("type", "block")))
                frozen = node.get("frozen") or node.get("trainable") is False
                style = dict(facecolor="white", edgecolor="#155b91", linewidth=1.1,
                             linestyle="--" if frozen else "-", zorder=3)
                label = node.get("label", "" if shape in {"sum", "summing", "junction"} else node["id"])
                dimension = node.get("tensor_dims", node.get("dimensions"))
                if dimension is not None:
                    label += "\n" + (" × ".join(map(str, dimension)) if isinstance(dimension, (list, tuple)) else str(dimension))
                if "count" in node:
                    label += f"\nn = {node['count']}"
                max_line = max((len(part) for part in str(label).split("\n")), default=4)
                node_fs = 6.6 if max_line >= 14 else 7.8
                if shape in {"decision", "diamond"}:
                    patch = Polygon([(x - 0.95, y), (x, y + 0.6), (x + 0.95, y), (x, y - 0.6)], **style)
                elif shape in {"sum", "summing", "junction"}:
                    patch = Circle(point, 0.30, **style)
                else:
                    box_w = min(2.85, max(1.85, max_line * 0.145 + 0.42))
                    patch = Rectangle((x - box_w / 2, y - 0.48), box_w, 0.96, **style)
                ax.add_patch(patch)
                patches[node["id"]] = patch
                if not (shape in {"sum", "summing", "junction"} and node.get("signs")):
                    ax.text(x, y, label, ha="center", va="center", fontsize=node_fs, zorder=4, parse_math=True)
                if frozen:
                    ax.text(x, y - 0.52, "frozen", ha="center", va="top", fontsize=7, color="#59656e")
                for sign, offset in zip(node.get("signs", []), [(-0.14, 0.08), (0.04, -0.16), (0.12, 0.10)]):
                    ax.text(x + offset[0], y + offset[1], sign, ha="center", va="center", fontsize=8, zorder=5)
            for edge in edges:
                source, target = edge["source"], edge["target"]
                a, b = positions[source], positions[target]
                feedback = edge.get("feedback", False)
                residual = edge.get("skip") or edge.get("kind") == "residual"
                radius = edge.get("rad", -0.26 if feedback else 0.30 if residual or source == target else 0)
                directed = edge.get("directed", spec.get("directed", True))
                ax.add_patch(FancyArrowPatch(a, b, patchA=patches[source], patchB=patches[target],
                                             arrowstyle="-|>" if directed else "-", mutation_scale=10,
                                             connectionstyle=f"arc3,rad={radius}", shrinkA=3, shrinkB=3,
                                             linestyle="--" if edge.get("kind", edge.get("type")) == "control" else "-",
                                             color="#394b59", linewidth=0.9, zorder=2))
                label = edge.get("label", edge.get("signal", edge.get("weight", "")))
                if label != "":
                    ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + (0.24 if not feedback else -1.15),
                            str(label), ha="center", va="bottom", fontsize=7.5, parse_math=True,
                            bbox=dict(facecolor="white", edgecolor="none", pad=1), zorder=5)
                if edge.get("sign"):
                    ax.text(b[0] - 0.25, b[1] - (0.32 if feedback else -0.15), edge["sign"], fontsize=9, zorder=5)
            xs, ys = zip(*positions.values())
            ax.set(xlim=(min(xs) - 1.5, max(xs) + 1.5),
                   ylim=(min(ys) - (2.45 if any(e.get("feedback") for e in edges) else 1.1), max(ys) + 1.3))
            ax.axis("off")
        if spec.get("title"):
            ax.set_title(spec["title"])
        exported = _export(fig, out_dir)
    return dict(fig=fig, figure=fig, kind=kind, positions=positions,
                topology=dict(nodes=len(nodes), edges=len(edges), validated=True), **exported)


def render_chart(kind, spec, *, width_mm=146.5, theme="paper", font=None, out_dir=None):
    """Executable renderer route for every catalog entry.

    Numeric chart specs use ``rows``, ``x``, ``y`` and the optional arguments of
    ``render_generic_plot``. ECDF/histogram use raw y values; no statistics or
    raw observations are synthesized from summaries.
    """
    from .plots import PLOT_KINDS, render_generic_plot
    from .selector import CHART_CATALOG, check_prohibited_design
    if kind not in {entry["id"] for entry in CHART_CATALOG}:
        raise ValueError(f"Unknown chart kind {kind!r}.")
    design = check_prohibited_design(spec)
    if not design["allowed"]:
        raise ValueError(" ".join(v["reason"] for v in design["violations"]))
    if kind in SCHEMATIC_KINDS:
        return render_schematic(kind, spec, width_mm=width_mm, theme=theme, font=font, out_dir=out_dir)
    if kind == "three_line_table":
        return render_three_line_table(spec["headers"], spec["rows"], title=spec.get("title", ""),
                                       caption=spec.get("caption", ""), footnotes=spec.get("footnotes"),
                                       alignments=spec.get("alignments"), width_mm=width_mm, font=font, out_dir=out_dir)
    with canvas(width_mm, theme, font) as fig:
        if kind in {"ecdf", "histogram"}:
            if spec.get("data_level") == "summary":
                raise ValueError("Distribution renderers require raw observations.")
            values = np.asarray([float(r[spec["y"]]) for r in spec["rows"]])
            if not values.size or not np.all(np.isfinite(values)):
                raise ValueError("Supply finite raw observations.")
            ax = fig.add_subplot()
            if kind == "ecdf":
                ordered = np.sort(values)
                ax.step(np.r_[ordered[0], ordered], np.r_[0, np.arange(1, len(values) + 1) / len(values)], where="post")
                ax.set_ylabel("Empirical cumulative probability")
            else:
                ax.hist(values, bins=spec.get("bins", "auto"), color="#155b91", edgecolor="white")
                ax.set_ylabel("Count")
            ax.set_xlabel(spec["y"])
            if spec.get("title"):
                ax.set_title(spec["title"])
        else:
            aliases = {"cleveland_dot": "point_interval", "forest": "point_interval",
                       "log_semilog": "line", "time_series": "line"}
            accepted = {"x", "y", "z", "group", "facet", "low", "high", "stat", "baseline",
                        "higher_is_better", "orientation", "sort_by", "log_x", "log_y",
                        "xlabel", "ylabel", "zlabel", "title"}
            options = {key: val for key, val in spec.items() if key in accepted}
            if kind == "log_semilog":
                options.setdefault("log_y", True)
            native_kind = kind if kind in PLOT_KINDS else aliases.get(kind, kind)
            if kind == "cleveland_dot" and kind not in PLOT_KINDS:
                ax = fig.add_subplot()
                values = [float(row[spec["y"]]) for row in spec["rows"]]
                if not all(math.isfinite(v) for v in values):
                    raise ValueError("Supply finite numeric dot values.")
                labels = [str(row[spec["x"]]) for row in spec["rows"]]
                ax.scatter(values, np.arange(len(values)), color="#155b91")
                ax.set_yticks(np.arange(len(values)), labels)
                ax.invert_yaxis()
                ax.set_xlabel(spec["y"])
            else:
                render_generic_plot(fig, spec["rows"], kind=native_kind, theme=theme, **options)
        exported = _export(fig, out_dir)
    return dict(fig=fig, figure=fig, kind=kind, **exported)
