"""SciFig Classic command-line tools."""

from __future__ import annotations

import importlib
import importlib.metadata as importlib_metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

import click

from .paths import PROJECT_ROOT, REGISTRY_DIR, TEMPLATES_DIR, GALLERY_DIR, load_yaml_file
from .updater import DISTRIBUTION, check_updates

TOOL_CHECKS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Typst", ("typst",), "Vector math/neural schematics & lossless PDF publishing"),
    ("D2", ("d2",), "Declarative ELK system/DAG architecture diagrams"),
    ("Inkscape", ("inkscape",), "SVG editing / SVG→PDF path conversion & --query-all"),
    ("Draw.io Desktop", ("drawio", "draw.io"), "Editable architecture diagrams"),
    ("Graphviz dot", ("dot",), "Programmatic directed graphs"),
    ("Poppler pdftoppm", ("pdftoppm",), "PDF page rendering"),
    ("Poppler pdffonts", ("pdffonts",), "PDF font embedding audit"),
)


def _console():
    from rich.console import Console

    width = None
    try:
        if not sys.stdout.isatty():
            width = int(os.environ.get("COLUMNS", "130"))
    except Exception:
        width = 130
    return Console(highlight=False, emoji=False, width=width)


console = _console()


def _version() -> str:
    try:
        return importlib_metadata.version(DISTRIBUTION)
    except importlib_metadata.PackageNotFoundError:
        from . import __version__
        return __version__


def _load_yaml(path: Path) -> Any:
    return load_yaml_file(path)


def _venv_python() -> Path:
    return Path(sys.executable)


def _child_env(**extra: str) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("MPLBACKEND", "Agg")
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", **extra)
    return env


def _templates() -> list[dict[str, Any]]:
    data = _load_yaml(REGISTRY_DIR / "templates.yaml")
    raw: list[Any] = []
    if isinstance(data, dict):
        raw = data.get("templates") or data.get("items") or []
    elif isinstance(data, list):
        raw = data
    out: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            continue
        tid = str(entry.get("id") or entry.get("name") or entry.get("template") or f"template_{idx + 1}")
        item = dict(entry)
        item["id"] = tid
        item.setdefault("title", entry.get("title_zh") or tid)
        item.setdefault("title_en", entry.get("title_english") or "")
        item["category"] = str(entry.get("category") or entry.get("group") or "uncategorized")
        domains = entry.get("domain") or entry.get("domains") or []
        if isinstance(domains, str):
            domains = [domains]
        item["domains"] = [str(d) for d in domains]
        item.setdefault("tags", entry.get("keywords") or [])
        item["script"] = entry.get("script") or entry.get("file") or ""
        if not item["script"] and entry.get("path"):
            cand = PROJECT_ROOT / str(entry["path"]) / "template.py"
            if cand.is_file():
                item["script"] = cand.relative_to(PROJECT_ROOT).as_posix()
        out.append(item)
    return out


def _styles() -> dict[str, dict[str, Any]]:
    try:
        from .styles import list_styles

        result = list_styles()
        if isinstance(result, dict):
            return result
    except Exception:
        pass
    data = _load_yaml(REGISTRY_DIR / "styles.yaml")
    styles = data.get("styles") if isinstance(data, dict) else None
    return styles if isinstance(styles, dict) else {}


def _open_path(path: Path) -> bool:
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        return webbrowser.open(path.resolve().as_uri())
    except Exception:
        return False


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------
@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=_version(), prog_name="scifig-classic")
def main() -> None:
    """SciFig Classic — local scientific plotting and figure checks."""


# ---------------------------------------------------------------------------
# doctor
# ---------------------------------------------------------------------------
@main.command()
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON only")
def doctor(as_json: bool) -> None:
    """Check local resources and dependencies without network access."""
    from .fonts import resolve_font_stack, get_font_profile

    templates, styles = _templates(), _styles()
    files = [t[key] for t in templates for key in ("script", "data")]
    files.extend(item["mplstyle"] for item in styles.values())
    missing = [name for name in files if not (PROJECT_ROOT / name).is_file()]
    versions = check_updates()
    valid = (len(templates) == 48 and len(styles) == 11 and not missing
             and versions["installed"]
             and all(d["satisfied"] for d in versions["dependencies"].values()))
    fonts = resolve_font_stack("sans_zh")
    cjk = [f for f in fonts if f in get_font_profile("sans_zh")["cjk_candidates"]]
    report = {
        "ok": valid, "version": _version(), "python": platform.python_version(),
        "templates": len(templates), "styles": len(styles), "missing": missing,
        "cjk_fonts": cjk, **versions,
        "optional_tools": {
            name: any(shutil.which(x) for x in names) for name, names, _ in TOOL_CHECKS
        },
    }
    if as_json:
        click.echo(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        click.echo(f"SciFig Classic {_version()} / Python {platform.python_version()}")
        click.echo(f"{len(templates)} templates, {len(styles)} styles")
        click.echo("CJK fonts: " + (", ".join(cjk) or "none detected. Install Noto Sans CJK SC."))
        click.echo("Optional tools on PATH: " + (", ".join(k for k, v in report["optional_tools"].items() if v) or "none"))
        click.echo("Core checks passed." if valid else "Core checks failed. See doctor --json.")
    if not valid:
        raise SystemExit(1)


# list
# ---------------------------------------------------------------------------
@main.command("list")
@click.option("--category", default=None, help="Filter templates by category")
@click.option("--domain", default=None, help="Filter templates by research domain")
@click.option("--styles", is_flag=True, help="List registered styles instead of templates")
def list_cmd(category: str | None, domain: str | None, styles: bool) -> None:
    """List registered templates or styles."""
    from rich import box
    from rich.table import Table

    if styles:
        items = _styles()
        table = Table(title=f"Registered Styles ({len(items)})", box=box.SIMPLE_HEAVY)
        table.add_column("Name", style="bold")
        table.add_column("Display name")
        table.add_column("Font profile")
        table.add_column("Palette")
        table.add_column("Width (mm)", justify="right")
        for name, entry in items.items():
            if not isinstance(entry, dict):
                continue
            table.add_row(
                name,
                str(entry.get("display_name") or name),
                str(entry.get("font_profile") or ""),
                str(entry.get("palette") or ""),
                str(entry.get("default_width_mm") or ""),
            )
        console.print(table)
        return

    entries = _templates()
    cat_filter = category.lower() if category else None
    dom_filter = domain.lower() if domain else None
    if cat_filter:
        entries = [t for t in entries if t["category"].lower() == cat_filter]
    if dom_filter:
        entries = [t for t in entries if dom_filter in [d.lower() for d in t.get("domains", [])]]
    if not entries:
        console.print("[yellow]No templates matched. Check registry/templates.yaml or filter values.[/yellow]")
        return
    table = Table(title=f"Registered Templates ({len(entries)})", box=box.SIMPLE_HEAVY)
    table.add_column("ID", style="bold")
    table.add_column("Title")
    table.add_column("Category")
    table.add_column("Domain")
    table.add_column("Status")
    for t in entries:
        script = str(t.get("script") or "")
        script_exists = bool(script and (PROJECT_ROOT / script).is_file())
        table.add_row(
            t["id"],
            str(t.get("title") or ""),
            t["category"],
            ", ".join(t.get("domains") or []),
            "[green]ready[/green]" if script_exists else "[yellow]pending[/yellow]",
        )
    console.print(table)


# ---------------------------------------------------------------------------
# gallery
# ---------------------------------------------------------------------------
@main.command()
@click.option("--build", is_flag=True, help="Rebuild gallery/index.html (default action)")
@click.option("--open", "open_browser", is_flag=True, help="Open the gallery in the default browser")
@click.option("--render", is_flag=True, help="Render 48 PNG previews into gallery/previews")
def gallery(build: bool, open_browser: bool, render: bool) -> None:
    """Build the offline static HTML gallery and optionally open it."""
    from .gallery import build_gallery

    if render:
        for entry in _templates():
            path = GALLERY_DIR / "previews" / entry["id"]
            path.parent.mkdir(parents=True, exist_ok=True)
            click.echo(f"Rendering {entry['id']}")
            args = ["--out", str(path.resolve()), "--formats", "png", "--dpi", "120"]
            proc = _run_template_script(PROJECT_ROOT / entry["script"], args, _child_env())
            if proc.returncode:
                raise click.ClickException(proc.stderr)
    result = build_gallery()
    console.print(
        f"[green]Gallery built:[/green] {result['output']}  "
        f"({result['bytes']:,} bytes · {result['templates']} templates · {result['styles']} styles)"
    )
    if result.get("missing_previews"):
        console.print(f"[yellow]{result['missing_previews']} template preview image(s) missing. Use gallery --render to generate them.[/yellow]")
    if open_browser:
        if _open_path(Path(result["output"])):
            console.print(f"Opened {result['output']} in browser.")
        else:
            console.print(f"[yellow]Could not open browser automatically; open: {result['output']}[/yellow]")


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------
@main.command()
@click.option("--project", "project_path", required=True, type=click.Path(), help="Target research project directory")
@click.option("--style", "default_style", default="chinese_academic", show_default=True, help="Default style name")
@click.option("--journal", default="chinese_academic", show_default=True, help="Default journal config id")
@click.option("--force", is_flag=True, help="Overwrite existing SciFig starter files")
def init(project_path: str, default_style: str, journal: str, force: bool) -> None:
    """Initialize a research project with .scifig/ config and figures/ starter kit."""
    if default_style not in _styles():
        raise click.UsageError(f"Unknown style: {default_style}")
    from .project_init import init_project

    try:
        result = init_project(project_path, default_style=default_style, journal=journal, force=force)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Initialization failed:[/red] {type(exc).__name__}: {exc}")
        raise SystemExit(1)
    console.print(f"[green]Project initialized:[/green] {result['project_dir']}")
    for rel, info in result["files"].items():
        style = "green" if info["status"] == "created" else "yellow"
        console.print(f"  [{style}]{info['status']:>7}[/{style}]  {rel}")
    if result["skipped"]:
        console.print("[dim]Existing files were skipped (use --force to overwrite).[/dim]")
    console.print(
        "\nNext steps:\n"
        f"  1. Edit {Path(result['project_dir']) / '.scifig' / 'config.yaml'} and colors.yaml\n"
        f"  2. Run the example:  \"{_venv_python()}\" \"{Path(result['project_dir']) / 'figures' / 'example_plot.py'}\"\n"
        f"  3. Audit it:        scifig-classic review \"{Path(result['project_dir']) / 'figures' / 'example_plot'}\" --data \"{Path(result['project_dir']) / 'figures' / 'example_plot_data.csv'}\" --cvd"
    )


# ---------------------------------------------------------------------------
# plot
# ---------------------------------------------------------------------------
def _run_template_script(script: Path, args: list[str], env: dict[str, str], timeout: int = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(_venv_python()), str(script)] + args,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


@main.command()
@click.argument("template_id")
@click.option("--data", "data_path", type=click.Path(), default=None, help="Input CSV/data file")
@click.option("--out", "out_stem", default=None, help="Output stem (without extension)")
@click.option("--style", "style_name", default=None, help="Style name from registry/styles.yaml")
@click.option("--formats", default="png,svg,pdf", show_default=True, help="Comma-separated output formats")
@click.option("--dpi", default=600, type=int, show_default=True, help="Raster DPI")
def plot(template_id: str, data_path: str | None, out_stem: str | None, style_name: str | None, formats: str, dpi: int) -> None:
    """Render a template by ID or two-digit number. Defaults to bundled examples."""
    entries = _templates()
    key = template_id.strip().lower()
    match = None
    for t in entries:
        candidates = {t["id"].lower(), str(t.get("name") or "").lower(), str(t.get("title") or "").lower()}
        script = str(t.get("script") or "")
        if script:
            candidates.add(t["id"].split("_")[0])
            candidates.add(Path(script).parent.name.lower())
        if key in candidates:
            match = t
            break
    if match is None:
        console.print(f"[red]Unknown template id:[/red] {template_id}")
        console.print("Available: " + ", ".join(t["id"] for t in entries[:20]) + (" …" if len(entries) > 20 else ""))
        raise SystemExit(1)

    script_rel = str(match.get("script") or "")
    script = (PROJECT_ROOT / script_rel) if script_rel else None
    if script is None or not script.is_file():
        console.print(f"[red]Template script not found:[/red] {script_rel or '(no script registered)'}")
        console.print(f"Expected under: {TEMPLATES_DIR}")
        raise SystemExit(1)

    if match["category"] == "architecture" and data_path:
        raise click.UsageError("Architecture templates are fixed illustrations. Edit their source instead of supplying CSV.")
    if style_name is None:
        from .paths import get_project_settings
        style_name = get_project_settings()[1].get("default_style")
    if style_name and style_name not in _styles():
        raise click.UsageError(f"Unknown style: {style_name}")
    # Resolve data path
    data_resolved: Path | None = None
    if data_path:
        data_resolved = Path(data_path).expanduser()
        if not data_resolved.is_absolute():
            data_resolved = (Path.cwd() / data_resolved).resolve()
        if not data_resolved.is_file():
            console.print(f"[red]Data file not found:[/red] {data_resolved}")
            raise SystemExit(1)
    elif match.get("data") and match["category"] != "architecture":
        cand = PROJECT_ROOT / str(match["data"])
        if cand.is_file():
            data_resolved = cand

    # Resolve output stem
    if out_stem:
        out_resolved = Path(out_stem).expanduser()
        if not out_resolved.is_absolute():
            out_resolved = (Path.cwd() / out_resolved).resolve()
    else:
        out_resolved = (Path.cwd() / match["id"]).resolve()
    out_resolved.parent.mkdir(parents=True, exist_ok=True)

    args: list[str] = []
    if data_resolved is not None:
        args += ["--data", str(data_resolved)]
    args += ["--out", str(out_resolved), "--formats", formats, "--dpi", str(dpi)]
    if style_name:
        args += ["--style", style_name]

    env = _child_env(
        SCIFIG_DATA=str(data_resolved or ""),
        SCIFIG_OUT=str(out_resolved),
        SCIFIG_STYLE=style_name or "",
        SCIFIG_FORMATS=formats,
        SCIFIG_DPI=str(dpi),
        SCIFIG_TEMPLATE_ID=match["id"],
    )

    console.print(f"Running template [bold]{match['id']}[/bold] → {out_resolved}")
    started = time.time()
    try:
        proc = _run_template_script(script, args, env)
    except subprocess.TimeoutExpired:
        console.print("[red]Template execution timed out.[/red]")
        raise SystemExit(1)

    if proc.stdout:
        console.print(proc.stdout.rstrip(), markup=False)
    if proc.stderr:
        # Filter noisy matplotlib font fallback lines unless failed
        err = proc.stderr.rstrip()
        if proc.returncode == 0 and "findfont" in err and len(err.splitlines()) <= 4:
            pass
        else:
            console.print(err, markup=False, style="yellow" if proc.returncode == 0 else "red")
    elapsed = time.time() - started
    if proc.returncode != 0:
        console.print(f"[red]Template failed with exit code {proc.returncode} ({elapsed:.1f}s)[/red]")
        raise SystemExit(proc.returncode)

    click.echo(f"Done in {elapsed:.1f}s — {formats} + .meta.json")
    review_cmd = f"scifig-classic review \"{out_resolved}\""
    if data_path and data_resolved is not None:
        review_cmd += f" --data \"{data_resolved}\""
    console.print(f"Next: {review_cmd} --cvd")


# ---------------------------------------------------------------------------
# review / validate
# ---------------------------------------------------------------------------
@main.command()
@click.argument("path", type=click.Path())
@click.option("--data", "data_files", multiple=True, type=click.Path(), help="Linked raw CSV (repeatable)")
@click.option("--cvd", is_flag=True, help="Generate CVD/grayscale previews")
@click.option("--out-json", "out_json", type=click.Path(), default=None, help="Write full audit JSON to this file")
@click.option("--width-mm", type=float, default=None, help="Expected physical width in mm")
@click.option("--min-dpi", type=int, default=300, show_default=True, help="Minimum acceptable raster DPI")
@click.option("--journal", default=None, help="Journal config id (config/journals/<id>.yaml)")
def review(path: str, data_files: tuple[str, ...], cvd: bool, out_json: str | None, width_mm: float | None, min_dpi: int, journal: str | None) -> None:
    """Audit a figure (100-point rubric + veto + optional CVD previews)."""
    from .audit import audit_figure, format_audit_report

    result = audit_figure(
        path,
        data_files=list(data_files) or None,
        expected_width_mm=width_mm,
        min_dpi=min_dpi,
        generate_cvd=cvd,
        journal=journal,
    )
    format_audit_report(result, style="rich", console=console)
    if out_json:
        out_path = Path(out_json).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        console.print(f"Audit JSON written: {out_path.resolve()}")


@main.command()
@click.argument("path", type=click.Path())
@click.option("--data", "data_files", multiple=True, type=click.Path(), help="Linked raw CSV (repeatable)")
@click.option("--min-dpi", type=int, default=300, show_default=True, help="Minimum acceptable raster DPI")
@click.option("--width-mm", type=float, default=None, help="Expected physical width in mm")
@click.option("--journal", default=None, help="Journal config id")
@click.option("--cvd", is_flag=True, help="Generate CVD previews before validating accessibility evidence")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON summary")
def validate(path: str, data_files: tuple[str, ...], min_dpi: int, width_mm: float | None, journal: str | None, cvd: bool, as_json: bool) -> None:
    """Machine-checkable validation for CI (exit code 0 = pass, 1 = fail)."""
    from .audit import audit_figure

    result = audit_figure(
        path,
        data_files=list(data_files) or None,
        expected_width_mm=width_mm,
        min_dpi=min_dpi,
        generate_cvd=cvd,
        journal=journal,
    )
    thresholds = result.get("thresholds") or {}
    pass_threshold = float(thresholds.get("pass_threshold", 90))
    auto_errors = [e for e in result.get("errors", []) if not e.startswith("[accessibility] cvd_previews_generated")]
    # auto_checks_passed already excludes warning-level checks; recompute explicit reasons
    error_checks = []
    for cat in (result.get("rubric") or {}).get("categories", []):
        for chk in cat.get("checks", []):
            if not chk.get("ok") and chk.get("severity", "error") == "error":
                error_checks.append(f"[{cat['key']}] {chk['name']}: {chk['detail']}")
    passed = bool(
        (not result.get("veto"))
        and (not error_checks)
        and float(result.get("projected_score", 0)) >= pass_threshold
    )
    summary = {
        "input": result.get("input"),
        "passed": passed,
        "verdict": result.get("verdict"),
        "veto": result.get("veto"),
        "veto_reasons": result.get("veto_reasons", []),
        "auto_score": result.get("score"),
        "projected_score": result.get("projected_score"),
        "pass_threshold": pass_threshold,
        "errors": error_checks,
        "manual_review_required": True,
        "needs_visual_review_count": len(result.get("needs_visual_review", [])),
    }
    if as_json:
        click.echo(json.dumps(summary, ensure_ascii=False, indent=2, default=str))
        raise SystemExit(0 if passed else 1)

    status = "[bold green]PASS[/bold green]" if passed else "[bold red]FAIL[/bold red]"
    console.print(f"SciFig validation: {status}  ({result.get('input')})")
    console.print(f"  verdict: {result.get('verdict')}")
    console.print(
        f"  automated score: {result.get('score')} / 100  ·  projected if manual review passes: "
        f"{result.get('projected_score')} / 100  ·  threshold: {pass_threshold}"
    )
    if result.get("veto"):
        console.print("[red]VETO:[/red]")
        for reason in result.get("veto_reasons", []):
            console.print(f"  • {reason}")
    if error_checks:
        console.print("[red]Automated check failures:[/red]")
        for err in error_checks:
            console.print(f"  • {err}")
    if float(result.get("projected_score", 0)) < pass_threshold and not result.get("veto") and not error_checks:
        console.print(
            f"[yellow]Projected score {result.get('projected_score')} is below the pass threshold {pass_threshold}.[/yellow]"
        )
    console.print("[cyan]Note: automation never certifies visual quality — a human must open the rendered image and complete the visual/scientific review.[/cyan]")
    raise SystemExit(0 if passed else 1)


# ---------------------------------------------------------------------------
# export
# ---------------------------------------------------------------------------
def _parse_formats(raw: str) -> list[str]:
    aliases = {"tif": "tiff"}
    out: list[str] = []
    for item in raw.split(","):
        key = item.strip().lower().lstrip(".")
        key = aliases.get(key, key)
        if not key:
            continue
        if key not in ("pdf", "png", "eps", "tiff"):
            raise click.BadParameter(f"Unsupported format {item!r}. Supported: pdf, png, eps, tiff")
        if key not in out:
            out.append(key)
    if not out:
        raise click.BadParameter("At least one format is required (pdf, png, eps, tiff).")
    return out


def _export_svg(svg_path: Path, formats: list[str], dpi: int) -> int:
    inkscape = shutil.which("inkscape")
    stem = svg_path.with_suffix("")
    failures = 0
    if inkscape:
        for fmt in formats:
            out = Path(str(stem) + "." + fmt)
            try:
                if fmt == "tiff":
                    tmp_png = Path(str(stem) + "._tiff_tmp.png")
                    cmd = [inkscape, str(svg_path), f"--export-filename={tmp_png}", f"--export-dpi={dpi}"]
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                    if proc.returncode != 0 or not tmp_png.is_file():
                        console.print(f"[red]Inkscape PNG export failed for TIFF:[/red] {(proc.stderr or proc.stdout or '').strip()[:400]}")
                        failures += 1
                        continue
                    from PIL import Image

                    with Image.open(tmp_png) as im:
                        im.convert("RGB").save(out, format="TIFF", compression="tiff_lzw", dpi=(dpi, dpi))
                    try:
                        tmp_png.unlink()
                    except OSError:
                        pass
                else:
                    cmd = [inkscape, str(svg_path), f"--export-filename={out}"]
                    if fmt == "png":
                        cmd.append(f"--export-dpi={dpi}")
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                    if proc.returncode != 0 or not out.is_file():
                        console.print(f"[red]Inkscape export failed ({fmt}):[/red] {(proc.stderr or proc.stdout or '').strip()[:400]}")
                        failures += 1
                        continue
                console.print(f"  [green]exported[/green] {out}  ({out.stat().st_size:,} bytes)")
            except Exception as exc:  # noqa: BLE001
                console.print(f"[red]Export error ({fmt}):[/red] {type(exc).__name__}: {exc}")
                failures += 1
        return 1 if failures else 0

    # Fallback without Inkscape: PyMuPDF handles SVG -> PDF / PNG
    console.print("[yellow]Inkscape not found on PATH; using PyMuPDF fallback for PDF/PNG (EPS/TIFF require Inkscape).[/yellow]")
    try:
        try:
            import pymupdf as fitz
        except ImportError:  # pragma: no cover
            import fitz  # type: ignore

        doc = fitz.open(str(svg_path))
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]Cannot convert SVG without Inkscape:[/red] {type(exc).__name__}: {exc}")
        return 1
    try:
        for fmt in formats:
            out = Path(str(stem) + "." + fmt)
            try:
                if fmt == "pdf":
                    pdf_bytes = doc.convert_to_pdf()
                    out.write_bytes(pdf_bytes)
                elif fmt == "png":
                    pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
                    pix.save(str(out))
                else:
                    console.print(f"[red]Cannot export {fmt} without Inkscape. Install Inkscape and retry.[/red]")
                    failures += 1
                    continue
                console.print(f"  [green]exported[/green] {out}  ({out.stat().st_size:,} bytes) [PyMuPDF fallback]")
            except Exception as exc:  # noqa: BLE001
                console.print(f"[red]Export error ({fmt}):[/red] {type(exc).__name__}: {exc}")
                failures += 1
    finally:
        try:
            doc.close()
        except Exception:
            pass
    return 1 if failures else 0


def _export_script(script: Path, formats: list[str], dpi: int) -> int:
    fmt_csv = ",".join(formats)
    env = _child_env(SCIFIG_FORMATS=fmt_csv, SCIFIG_DPI=str(dpi))
    args = ["--formats", fmt_csv, "--dpi", str(dpi)]
    console.print(f"Running plotting script with export overrides: {script}")
    console.print(f"  formats={fmt_csv}  dpi={dpi}  python={_venv_python()}")
    try:
        proc = _run_template_script(script, args, env)
    except subprocess.TimeoutExpired:
        console.print("[red]Script execution timed out.[/red]")
        return 1
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0 and re.search(r"unrecognized arguments|error: argument|unrecognized argument", combined, re.IGNORECASE):
        console.print("[yellow]Script rejected --formats/--dpi; retrying with SCIFIG_FORMATS / SCIFIG_DPI environment overrides…[/yellow]")
        try:
            proc = _run_template_script(script, [], env)
        except subprocess.TimeoutExpired:
            console.print("[red]Script execution timed out.[/red]")
            return 1
    if proc.stdout:
        console.print(proc.stdout.rstrip(), markup=False)
    if proc.stderr:
        console.print(proc.stderr.rstrip(), style="yellow" if proc.returncode == 0 else "red")
    if proc.returncode != 0:
        console.print(f"[red]Script failed with exit code {proc.returncode}[/red]")
    else:
        console.print(f"[green]Export overrides applied:[/green] formats={fmt_csv}, dpi={dpi} (outputs written next to {script.name})")
    return proc.returncode


@main.command()
@click.argument("source", type=click.Path(exists=True, dir_okay=False))
@click.option("--to", "to_formats", required=True, help="Comma-separated target formats: pdf,png,eps,tiff")
@click.option("--dpi", default=600, type=int, show_default=True, help="Raster DPI for PNG/TIFF")
def export(source: str, to_formats: str, dpi: int) -> None:
    """Convert an SVG via Inkscape (PyMuPDF fallback) or run a plotting script with export overrides."""
    src = Path(source).expanduser().resolve()
    formats = _parse_formats(to_formats)
    suffix = src.suffix.lower()
    if suffix == ".svg":
        console.print(f"Exporting SVG: {src} → {', '.join(formats)} (dpi={dpi})")
        code = _export_svg(src, formats, dpi)
    elif suffix == ".py":
        code = _export_script(src, formats, dpi)
    else:
        console.print(f"[red]Unsupported source type '{suffix}'. Provide an .svg file or a .py plotting script.[/red]")
        raise SystemExit(1)
    raise SystemExit(code)


# ---------------------------------------------------------------------------
# info
# ---------------------------------------------------------------------------
@main.command()
def info() -> None:
    """Print version, root path and resource counts."""
    from rich import box
    from rich.panel import Panel
    from rich.table import Table

    templates = _templates()
    styles = _styles()
    gallery_index = GALLERY_DIR / "index.html"
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Version", _version())
    table.add_row("Root", str(PROJECT_ROOT))
    table.add_row("Python", f"{platform.python_version()}  ({sys.executable})")
    table.add_row("Venv active", "yes" if sys.prefix != sys.base_prefix else "no")
    table.add_row("Templates", f"{len(templates)} registered")
    table.add_row("Styles", f"{len(styles)} registered")
    table.add_row("Gallery", f"{gallery_index} ({gallery_index.stat().st_size:,} bytes)" if gallery_index.is_file() else "not built (run: scifig-classic gallery --build)")
    table.add_row("Registries", ", ".join(f"{p.name}" for p in sorted(REGISTRY_DIR.glob("*.yaml"))) or "—")
    console.print(Panel(table, title="SciFig Info", border_style="cyan", box=box.ROUNDED))


# ---------------------------------------------------------------------------
# SciFig Classic Commands: tokens, recommend, stats-check, compose, diagram,
# preflight, compare, reference
# ---------------------------------------------------------------------------
@main.group()
def tokens() -> None:
    """Design Tokens compiler and validator (W3C DTCG 3-layer system)."""


@tokens.command("compile")
@click.option("--out-dir", type=click.Path(), default=None, help="Output directory for compiled style files")
def tokens_compile(out_dir: str | None) -> None:
    """Compile config/design_tokens.yaml to Matplotlib/D2/Typst/Draw.io artifacts."""
    from .tokens import compile_tokens

    res = compile_tokens(out_dir=out_dir)
    click.echo(json.dumps(res, ensure_ascii=False, indent=2, default=str))


@tokens.command("validate")
@click.option("--venue", default=None, help="Optional venue name to validate")
@click.option("--json", "as_json", is_flag=True, default=True, help="Output machine-readable JSON")
def tokens_validate(venue: str | None, as_json: bool) -> None:
    """Validate config/design_tokens.yaml physical & contrast constraints."""
    from .tokens import load_design_tokens, validate_tokens

    tok = load_design_tokens(venue=venue)
    rep = validate_tokens(tok)
    click.echo(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    if any(issue.get("severity") == "error" for issue in rep):
        raise SystemExit(1)


@main.command()
@click.option("--question", "-q", "--scenario", "question", required=True, help="Research question or scenario name")
@click.option("--data", type=click.Path(exists=True), default=None, help="Optional CSV to auto-profile")
@click.option("--domain", default="general", help="Research domain")
@click.option("--methods", type=int, default=2, help="Number of methods compared")
@click.option("--samples", type=int, default=None, help="Sample size N")
@click.option("--paired", is_flag=True, help="Paired comparison")
@click.option("--time-series", is_flag=True, help="Time-series data")
@click.option("--multi-seed", is_flag=True, help="Multiple random seeds")
@click.option("--width-mm", type=float, default=140.0, help="Target figure width in mm")
@click.option("--json", "as_json", is_flag=True, default=True, help="Output machine-readable JSON")
def recommend(
    question: str,
    data: str | None,
    domain: str,
    methods: int,
    samples: int | None,
    paired: bool,
    time_series: bool,
    multi_seed: bool,
    width_mm: float,
    as_json: bool,
) -> None:
    """Recommend optimal chart types, alternatives, and statistical constraints."""
    from .recommend import RecommendationQuery, recommend_chart

    q = RecommendationQuery(
        research_question=question,
        csv_path=data,
        domain=domain,
        num_methods=methods,
        sample_size=samples,
        is_paired=paired,
        is_time_series=time_series,
        has_multi_seed=multi_seed,
        target_width_mm=width_mm,
    )
    res = recommend_chart(q)
    out = res.to_dict() if hasattr(res, "to_dict") else (dict(res) if isinstance(res, dict) else vars(res))
    click.echo(json.dumps(out, ensure_ascii=False, indent=2, default=str))


@main.command("stats-check")
@click.argument("csv_path", type=click.Path(exists=True))
@click.option("--chart-type", default="bar", help="Planned chart type (bar/line/dot/forest/etc.)")
@click.option("--value-col", "--col", "-c", "value_col", required=True, help="Numeric metric column name")
@click.option("--group-col", default=None, help="Grouping column name")
@click.option("--error-type", default=None, help="Declared error type (sd/sem/ci95_bootstrap/etc.)")
@click.option("--unit", default=None, help="Independent statistical unit (e.g. server, seed, day)")
@click.option("--paired", is_flag=True, help="Paired experimental design")
@click.option("--time-series", is_flag=True, help="Temporally ordered / overlapping series")
@click.option("--panel-width-mm", type=float, default=None, help="Panel physical width in mm")
@click.option("--json", "as_json", is_flag=True, default=True, help="Output machine-readable JSON")
def stats_check(
    csv_path: str,
    chart_type: str,
    value_col: str,
    group_col: str | None,
    error_type: str | None,
    unit: str | None,
    paired: bool,
    time_series: bool,
    panel_width_mm: float | None,
    as_json: bool,
) -> None:
    """Run statistical honesty audit on a CSV before plotting."""
    from .stats_audit import audit_statistical_plan

    rep = audit_statistical_plan(
        csv_path,
        chart_type=chart_type,
        value_col=value_col,
        group_col=group_col,
        error_type=error_type,
        unit=unit,
        paired=paired,
        time_series=time_series,
        panel_width_mm=panel_width_mm,
    )
    click.echo(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    if isinstance(rep, dict) and rep.get("errors"):
        raise SystemExit(1)


@main.command()
@click.argument("spec_path", type=click.Path(exists=True))
@click.option("--out", "-o", required=True, help="Output stem path (without extension)")
def compose(spec_path: str, out: str) -> None:
    """Render a declarative YAML/JSON FigureSpec via FigureComposer."""
    from .components import FigureComposer
    from .spec import load_figure_spec, validate_figure_spec

    spec = load_figure_spec(spec_path)
    errs = validate_figure_spec(spec)
    if errs:
        console.print("[red]FigureSpec validation failed:[/red]")
        for e in errs:
            console.print(f"  - {e}")
        raise SystemExit(1)
    comp = FigureComposer.from_spec(spec)
    res = comp.export(out)
    click.echo(json.dumps(res, ensure_ascii=False, indent=2, default=str))


@main.command()
@click.argument("source_path", type=click.Path(exists=True))
@click.option("--out", "-o", required=True, help="Output stem path")
@click.option("--venue", default="chinese_academic", help="Venue theme")
@click.option("--formats", default="svg,pdf,png", help="Comma-separated formats")
@click.option("--dpi", type=int, default=600, help="Raster PNG DPI")
@click.option("--layout", default="elk", help="D2 layout engine (elk/dagre)")
@click.option("--dual-track/--no-dual-track", default=True, help="Emit editable & outlined SVGs")
def diagram(source_path: str, out: str, venue: str, formats: str, dpi: int, layout: str, dual_track: bool) -> None:
    """Compile a D2 / Typst / SVG / Graphviz / Draw.io schematic cleanly."""
    from .backends import build_diagram

    fmts = tuple(f.strip() for f in formats.split(",") if f.strip())
    res = build_diagram(source_path, out, venue=venue, formats=fmts, dpi=dpi, dual_track=dual_track, layout=layout)
    click.echo(json.dumps(res, ensure_ascii=False, indent=2, default=str))


@main.command()
@click.argument("target_path", type=click.Path(exists=True))
@click.option("--data", multiple=True, type=click.Path(exists=True), help="Optional source CSV(s)")
@click.option("--venue", default=None, help="Target venue name")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
@click.option("--out-json", type=click.Path(), default=None, help="Write JSON report to path")
def preflight(target_path: str, data: tuple[str, ...], venue: str | None, as_json: bool, out_json: str | None) -> None:
    """Run deterministic SVG/PDF/geometry/PPI preflight quality check."""
    from .preflight import format_preflight_report, run_preflight

    rep = run_preflight(target_path, data_files=list(data) if data else None, venue=venue)
    if out_json:
        Path(out_json).write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if as_json:
        click.echo(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    else:
        console.print(format_preflight_report(rep))
    if not rep.get("passed", True):
        raise SystemExit(1)


@main.command()
@click.option("--figure-id", required=True, help="Figure ID (e.g. ml_fig3)")
@click.option("--v0", required=True, type=click.Path(exists=True), help="Baseline V0 PNG path")
@click.option("--v1", default=None, type=click.Path(exists=True), help="Refined V1 PNG path")
@click.option("--v2", required=True, type=click.Path(exists=True), help="Redesigned V2 PNG path")
@click.option("--out-dir", required=True, type=click.Path(), help="Output directory for blind pair sheets")
@click.option("--seed", type=int, default=42, help="Randomization seed")
@click.option("--swap/--no-swap", default=True, help="Also generate left-right swapped mirror sheets")
def compare(figure_id: str, v0: str, v1: str | None, v2: str, out_dir: str, seed: int, swap: bool) -> None:
    """Create anonymized side-by-side blind comparison sheets (with swap checks)."""
    from .blind_review import create_blind_session

    cands: dict[str, str] = {"V0": v0, "V2": v2}
    if v1:
        cands["V1"] = v1
    sess = create_blind_session(figure_id, cands, out_dir, seed=seed, include_swap=swap)
    click.echo(json.dumps(sess, ensure_ascii=False, indent=2, default=str))


@main.group()
def reference() -> None:
    """Search local .scifig/knowledge records (no library included)."""


@reference.command("search")
@click.argument("query", default="")
@click.option("--domain", default=None, help="Filter by research domain")
@click.option("--chart-type", default=None, help="Filter by chart type")
@click.option("--limit", type=int, default=8, help="Max results")
@click.option("--include-unverified", is_flag=True, help="Include records marked needs_verification")
@click.option("--failures", is_flag=True, help="Also show relevant failure anti-patterns")
@click.option("--json", "as_json", is_flag=True, default=True, help="Output machine-readable JSON")
def reference_search(
    query: str,
    domain: str | None,
    chart_type: str | None,
    limit: int,
    include_unverified: bool,
    failures: bool,
    as_json: bool,
) -> None:
    """Search user-provided records with SQLite FTS5."""
    from .reference import search_failure_cases, search_references

    hits = search_references(
        query=query,
        domain=domain,
        chart_type=chart_type,
        limit=limit,
        include_unverified=include_unverified,
    )
    out: dict[str, Any] = {"papers": hits}
    if failures:
        out["failure_cases"] = search_failure_cases(query=query, chart_type=chart_type)
    click.echo(json.dumps(out, ensure_ascii=False, indent=2, default=str))


@main.command("placement-verify")
@click.argument("figure_path", type=click.Path(exists=True))
@click.option("--backend", type=click.Choice(["word", "latex", "both"]), default="both", show_default=True)
@click.option("--width-mm", type=float, default=146.5, show_default=True, help="Target placed width in mm")
@click.option("--caption", default="", help="Caption text for realistic placement verification")
@click.option("--docx-template", type=click.Path(exists=True), default=None, help="Optional Word DOCX template copy source")
@click.option("--out-dir", type=click.Path(), default="placement_verify_out", show_default=True)
def placement_verify_cmd(
    figure_path: str,
    backend: str,
    width_mm: float,
    caption: str,
    docx_template: str | None,
    out_dir: str,
) -> None:
    """Verify real Word COM and/or TeX Live manuscript placement with rendered page previews."""
    from .documents.placement_verify import verify_figure_in_latex, verify_figure_in_word

    out = Path(out_dir)
    result: dict[str, Any] = {"figure_path": str(Path(figure_path).resolve()), "width_mm": width_mm}
    if backend in ("word", "both"):
        result["word"] = verify_figure_in_word(
            figure_path, out_dir=out / "word", width_mm=width_mm,
            caption=caption, docx_template=docx_template,
        )
    if backend in ("latex", "both"):
        result["latex"] = verify_figure_in_latex(
            figure_path, out_dir=out / "latex", textwidth_mm=width_mm,
            caption=caption,
        )
    click.echo(json.dumps(result, ensure_ascii=False, indent=2, default=str))


# Academic document engine commands are lazy-loaded and enabled by default.
# Set SCIFIG_CLASSIC_DOCUMENTS=0 to opt out.
if os.environ.get("SCIFIG_CLASSIC_DOCUMENTS", "1") != "0":
    from .documents.cli import register_document_commands
    register_document_commands(main)


if __name__ == "__main__":
    main()
