"""Descriptive CSV checks. Never infer a sampling design from a header."""
import math
import re
from pathlib import Path

from .workflow import read_table, require_columns


def _finite(value):
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def _summary(values):
    present = [v for v in values if v.strip()]
    n = sum(_finite(v) for v in present)
    return dict(missing=len(values) - len(present), distinct_present=len(set(present)),
                finite_numbers=n, surrounding_spaces=sum(v.strip() != v for v in present),
                kind=("empty" if not present else "numeric" if len(present) == n
                      else "mixed" if n else "text or non-finite"))


def diagnose(path, *, x=None, y=None, group=None, unit=None):
    """Profile columns and suggest questions. Unit denotes an observation ID."""
    rows = read_table(Path(path).read_bytes())
    roles = [v for v in (x, y, group, unit) if v is not None]
    require_columns(rows, roles)
    if len(roles) != len(set(roles)) or (x is None) != (y is None):
        raise ValueError("Supply both --x and --y or neither. Use distinct columns for each role.")
    columns = {k: _summary([r[k] for r in rows]) for k in rows[0]}
    duplicates = len(rows) - len({tuple(r.values()) for r in rows})
    notes = ["Confirm the independent sampling unit and units of measurement. Row count is not sample size."]
    result = dict(rows=len(rows), columns=columns, duplicate_rows=duplicates,
                  suggestions=notes, line_order=None)
    if duplicates:
        notes.append("Review exact repeats against the source. Never deduplicate automatically.")
    if unit:
        c = columns[unit]
        result["repeated_unit_rows"] = len(rows) - c["missing"] - c["distinct_present"]
        if c["missing"] or c["surrounding_spaces"]:
            notes.append("Resolve blank or padded unit IDs before matching observations.")
        if result["repeated_unit_rows"]:
            notes.append("Repeated IDs: inspect trajectories or matched pairs. Avoid independent-row error bars.")
    if group:
        c = columns[group]
        if c["missing"] or c["surrounding_spaces"] or c["distinct_present"] > 6:
            notes.append("Inspect group names and count. Correct blanks or padding and split over six groups.")
    tokens = {k: set(re.split(r"[^a-z0-9]+", k.casefold())) for k in columns}
    if any(t & {"mean", "avg", "median", "se", "sd", "ci", "sem", "p95", "summary"}
           or re.search("均值|平均|中位数|标准差|置信区间", k) for k, t in tokens.items()):
        notes.append("Possible summaries: show supplied estimates and defined endpoints only. "
                     "Do not invent raw points, distributions or intervals.")
    if not x:
        notes.append("Map --x and --y explicitly. Add --unit for repeated IDs and --group for series.")
        return result
    index = bool(tokens[x] & {"row", "index", "id", "unnamed"} or re.search("行号|编号|序号", x))
    if index:
        notes.append("Possible row index or ID: confirm a substantive x variable before connecting points.")
    if tokens[x] & {"time", "epoch", "minute", "day", "step", "year", "date", "hour"} or re.search("时间|日期|年份", x):
        notes.append("Possible time axis: keep gaps visible. Time steps are not independent replicates.")
    if columns[x]["kind"] != "numeric" or columns[x]["missing"]:
        notes.append("Resolve missing or non-numeric x. Encode dates explicitly or use a categorical display.")
        return result
    if columns[y]["kind"] != "numeric":
        notes.append("Resolve non-numeric, non-finite or empty y before plotting.")
        return result
    series = {}
    for r in rows:
        series.setdefault(r.get(group), []).append((float(r[x]), r[y].strip()))
    ordered = all(all(a[0] < b[0] for a, b in zip(vals, vals[1:])) for vals in series.values())
    result["line_order"] = "strictly increasing within series" if ordered else "repeated or unordered x"
    if not ordered:
        notes.append("Review repeated or unordered x. For observed pairs consider scatter. "
                     "Check IDs and order before joining points.")
    if columns[y]["missing"]:
        notes.append("Blank y breaks a plain line. Scatter and interval plots require complete values.")
    if any(not any(v for _, v in vals) for vals in series.values()):
        notes.append("At least one series has no observed y. Resolve it before plotting.")
    elif ordered and not index:
        notes.append("Use a line only for an ordered process within each series. "
                     "For unrelated observations consider scatter.")
    return result
