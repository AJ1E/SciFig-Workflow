"""Discover TeX Live, compile documents, and verify the resulting PDFs.

Shell escape is disabled explicitly by default. This is a compiler setting,
not a sandbox: callers should still isolate hostile TeX input themselves.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any

_tex_base = os.environ.get("SCIFIG_TEXLIVE_BASE")
TEXLIVE_BASE = Path(_tex_base).expanduser() if _tex_base else None
TEX_TOOLS = ("pdflatex", "xelatex", "lualatex", "latexmk", "bibtex", "biber", "tlmgr")
# The 29 required functional package checks; TeX Live bundle names sometimes
# differ from the actual .sty name (graphics/graphicx, caption/subcaption).
REQUIRED_PACKAGES = (
    "tikz", "pgfplots", "ctex", "xeCJK", "fontspec", "unicode-math",
    "amsmath", "amsfonts", "amssymb", "mathtools", "geometry", "graphicx",
    "booktabs", "tabularx", "longtable", "multirow", "threeparttable",
    "siunitx", "caption", "subcaption", "hyperref", "cleveref", "biblatex",
    "standalone", "beamer", "xcolor", "enumitem", "fancyhdr", "microtype",
)
ADDITIONAL_PACKAGE_FILES = (
    "gb7714-2015.bbx", "titlesec.sty", "setspace.sty", "tocloft.sty",
    "zhnumber.sty", "lualatex-math.sty", "etoolbox.sty", "xstring.sty",
    "environ.sty", "trimspaces.sty", "calc.sty", "float.sty", "listings.sty",
    "algorithm2e.sty", "forest.sty", "circuitikz.sty", "FandolSong-Regular.otf",
)
AUX_SUFFIXES = (
    ".aux", ".log", ".toc", ".out", ".bbl", ".bcf", ".blg",
    ".fdb_latexmk", ".fls", ".nav", ".snm", ".run.xml", ".vrb", ".xdv",
)


def _root_from_tool(path: Path) -> Path | None:
    for parent in path.resolve().parents:
        if (parent / "tlpkg" / "texlive.tlpdb").is_file():
            return parent
    return None


def find_texlive_root() -> Path | None:
    """Return an installed TeX Live root, including in shells with stale PATH."""
    for name in ("tlmgr", "xelatex", "pdflatex"):
        found = shutil.which(name)
        if found and (root := _root_from_tool(Path(found))):
            return root
    if TEXLIVE_BASE is None:
        return None
    if (TEXLIVE_BASE / "tlpkg" / "texlive.tlpdb").is_file():
        return TEXLIVE_BASE
    roots = sorted(TEXLIVE_BASE.glob("*/tlpkg/texlive.tlpdb"), reverse=True)
    return roots[0].parent.parent if roots else None


def resolve_tex_tool(name: str) -> Path | None:
    """Resolve a tool without modifying PATH or invoking a shell."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.exe|\.bat)?", name):
        raise ValueError("Tool name must be a plain executable name")
    found = shutil.which(name)
    if found:
        return Path(found).resolve()
    names = (name,) if Path(name).suffix else (name + ".exe", name + ".bat", name)
    root = find_texlive_root()
    dirs = [root / "bin" / "windows"] if root else []
    if TEXLIVE_BASE is not None:
        dirs.extend(sorted(TEXLIVE_BASE.glob("*/bin/windows"), reverse=True))
    for directory in dict.fromkeys(dirs):
        for candidate in names:
            path = directory / candidate
            if path.is_file():
                return path.resolve()
    return None


def _environment(tool: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(tool.parent) + os.pathsep + env.get("PATH", "")
    if os.name == "nt":
        # TeX Live's bundled Perl does not recognize Unix C.UTF-8 on Windows.
        env.update(LC_ALL="C", LC_CTYPE="C", LANG="C")
    return env


def _run(command: list[str], cwd: Path, env: dict[str, str], timeout: float) -> dict[str, Any]:
    start = time.monotonic()
    # A process group lets us stop latexmk's compiler/backend children as well.
    kwargs: dict[str, Any] = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, **kwargs)
    timed_out = False
    try:
        data, _ = proc.communicate(timeout=max(0.01, timeout))
    except subprocess.TimeoutExpired:
        timed_out = True
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        proc.kill()
        data, _ = proc.communicate()
    return {"command": command, "returncode": proc.returncode,
            "timed_out": timed_out, "seconds": round(time.monotonic() - start, 3),
            "output": data.decode("utf-8", "replace")}


def latex_doctor() -> dict[str, Any]:
    """Check installation size, seven tools, 29 packages, and extra resources."""
    root = find_texlive_root()
    tools: dict[str, Any] = {}
    for name in TEX_TOOLS:
        path = resolve_tex_tool(name)
        entry: dict[str, Any] = {"path": str(path) if path else None, "available": False}
        if path:
            try:
                result = _run([str(path), "--version"], path.parent, _environment(path), 120 if name == "biber" else 30)
                lines = result["output"].strip().splitlines()
                version_line = next((line for line in lines if name == "latexmk" and "Latexmk," in line), lines[0] if lines else "")
                entry.update(available=result["returncode"] == 0 and not result["timed_out"],
                             version=version_line, version_output=result["output"].strip(),
                             returncode=result["returncode"])
            except OSError as exc:
                entry["error"] = str(exc)
        tools[name] = entry
    kpse = resolve_tex_tool("kpsewhich")
    packages: dict[str, Any] = {}
    extras: dict[str, Any] = {}
    for target, files in ((packages, [p + (".cls" if p == "beamer" else ".sty") for p in REQUIRED_PACKAGES]),
                          (extras, ADDITIONAL_PACKAGE_FILES)):
        for filename in files:
            path = ""
            if kpse:
                result = _run([str(kpse), filename], kpse.parent, _environment(kpse), 15)
                path = result["output"].strip() if result["returncode"] == 0 else ""
            target[filename] = {"available": bool(path), "path": path or None}
    size = 0
    size_errors: list[str] = []
    if root:
        for directory, _, filenames in os.walk(root):
            for filename in filenames:
                try:
                    size += (Path(directory) / filename).stat().st_size
                except OSError as exc:
                    size_errors.append(str(exc))
    passed = bool(root) and all(t["available"] for t in tools.values()) and all(p["available"] for p in packages.values()) and all(p["available"] for p in extras.values())
    distribution = next((line for line in tools["tlmgr"].get("version_output", "").splitlines() if line.startswith("TeX Live ")), None)
    return {"passed": passed, "texlive_root": str(root) if root else None,
            "version": distribution, "tlmgr_revision": tools["tlmgr"].get("version"), "disk_usage_bytes": size,
            "disk_usage_mb": round(size / 1_000_000, 2), "disk_usage_gb": round(size / 1_000_000_000, 3),
            "disk_usage_errors": size_errors, "tools": tools, "packages": packages,
            "required_package_count": len(REQUIRED_PACKAGES), "additional_resources": extras}


def parse_latex_log(log_text: str) -> dict[str, Any]:
    """Extract fatal errors and actionable warnings from a TeX log."""
    errors = re.findall(r"^!\s+(.+)$", log_text, re.MULTILINE)
    errors += re.findall(r"^.+?\.tex:\d+:\s*((?=[^\n]*(?:Error|Undefined control sequence|Missing \$ inserted))[^\n]+)$", log_text, re.MULTILINE)
    if not errors and re.search(r"Emergency stop|Fatal error occurred", log_text):
        errors.append("Emergency stop / fatal error")
    boxes = re.findall(r"^(?:Overfull|Underfull) \\[hv]box[^\n]*(?:\n(?!\s*$|(?:Overfull|Underfull|LaTeX|Package|!)).*)?", log_text, re.MULTILINE)
    # Package warnings wrap across lines; collapse their continuation prefixes.
    flattened = re.sub(r"\n\s*(?:\([\w-]+\)\s*)?", " ", log_text)
    fonts = re.findall(r"(?:LaTeX Font Warning:|Package (?:fontspec|xeCJK|unicode-math) Warning:).*?(?:\.(?=\s)|$)", flattened)
    fonts += re.findall(r"^Missing character:.*$", log_text, re.MULTILINE)
    refs = re.findall(r"LaTeX Warning: (?:Reference|Citation)\s+.*?undefined[^.]*\.", flattened)
    summaries = re.findall(r"LaTeX Warning: There were undefined (?:references|citations)\.", flattened)
    return {"errors": list(dict.fromkeys(errors)), "box_warnings": boxes,
            "overfull_hbox_count": len(re.findall(r"^Overfull \\hbox", log_text, re.MULTILINE)),
            "overfull_vbox_count": len(re.findall(r"^Overfull \\vbox", log_text, re.MULTILINE)),
            "underfull_hbox_count": len(re.findall(r"^Underfull \\hbox", log_text, re.MULTILINE)),
            "underfull_vbox_count": len(re.findall(r"^Underfull \\vbox", log_text, re.MULTILINE)),
            "missing_font_warnings": list(dict.fromkeys(fonts)),
            "undefined_references": list(dict.fromkeys(refs)),
            "undefined_reference_summaries": list(dict.fromkeys(summaries)),
            "undefined_reference_count": len(refs) or len(summaries)}


def _inspect_pdf(path: Path) -> dict[str, Any]:
    import pymupdf
    fonts: dict[int, dict[str, Any]] = {}
    with pymupdf.open(path) as doc:
        for page in doc:
            for xref, ext, kind, base, resource, *_ in page.get_fonts(full=True):
                if xref in fonts:
                    continue
                embedded = bool(doc.extract_font(xref)[3]) if xref else False
                fonts[xref] = {"xref": xref, "name": base, "type": kind, "extension": ext,
                               "resource": resource, "embedded": embedded}
        type3 = sum("type3" in f["type"].lower().replace(" ", "") for f in fonts.values())
        unembedded = [f["name"] for f in fonts.values() if not f["embedded"]]
        return {"pages": len(doc), "file_size_bytes": path.stat().st_size,
                "fonts": list(fonts.values()), "type3_count": type3,
                "unembedded_fonts": unembedded, "all_fonts_embedded": not unembedded,
                "font_check_passed": not type3 and not unembedded, "valid": len(doc) > 0}


def compile_latex(tex_path: str | Path, engine: str = "xelatex", out_dir: str | Path | None = None,
                  bibliography: str = "auto", runs: int = 2, use_latexmk: bool = True,
                  shell_escape: bool = False, timeout_s: float = 180,
                  clean_aux: bool = False) -> dict[str, Any]:
    """Compile with latexmk (or explicit compiler/backend passes) and inspect PDF.

    ``bibliography`` accepts auto, none, bibtex, or biber. ``timeout_s`` is the
    budget for the entire build, including bibliography and compiler reruns.
    Auxiliary cleanup applies only to this job's known output filenames.
    """
    if engine not in ("pdflatex", "xelatex", "lualatex"):
        raise ValueError("engine must be pdflatex, xelatex, or lualatex")
    if bibliography not in ("auto", "none", "bibtex", "biber"):
        raise ValueError("bibliography must be auto, none, bibtex, or biber")
    if isinstance(runs, bool) or not isinstance(runs, int) or runs < 1 or timeout_s <= 0:
        raise ValueError("runs must be a positive integer and timeout_s must be positive")
    tex = Path(tex_path).resolve()
    if not tex.is_file() or tex.suffix.lower() != ".tex":
        raise FileNotFoundError(f"LaTeX source not found: {tex}")
    output = Path(out_dir).resolve() if out_dir is not None else tex.parent
    output.mkdir(parents=True, exist_ok=True)
    tool = resolve_tex_tool(engine)
    if tool is None:
        raise FileNotFoundError(f"TeX Live tool unavailable: {engine}")
    env = _environment(tool)
    escape = "-shell-escape" if shell_escape else "-no-shell-escape"
    flags = ["-interaction=nonstopmode", "-halt-on-error", "-file-line-error", escape,
             "-output-directory=" + str(output)]
    commands: list[dict[str, Any]] = []
    start = time.monotonic()
    failure: str | None = None
    backend_used: str | None = None
    mk = resolve_tex_tool("latexmk") if use_latexmk and bibliography in ("auto", "none") else None

    def run(command: list[str], cwd: Path = tex.parent) -> bool:
        nonlocal failure
        remaining = timeout_s - (time.monotonic() - start)
        if remaining <= 0:
            failure = "Compilation timed out"
            return False
        result = _run(command, cwd, env, remaining)
        commands.append(result)
        if result["timed_out"] or result["returncode"] != 0:
            failure = "Compilation timed out" if result["timed_out"] else f"Command failed with exit code {result['returncode']}"
            return False
        return True

    try:
        if mk:
            mode = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}[engine]
            # Ignore system/user/local rc files: a local latexmkrc is Perl code.
            # Override the engine executable so stale PATH cannot choose another installation.
            engine_command = '"' + tool.as_posix() + '" %O %S'
            command = [str(mk), "-norc", "-g", mode, "-" + engine + "=" + engine_command,
                       "-interaction=nonstopmode", "-halt-on-error", "-file-line-error",
                       "-latexoption=" + escape, "-outdir=" + str(output)]
            if bibliography == "none":
                command.append("-bibtex-")
            run(command + [str(tex)])
            if (output / (tex.stem + ".bcf")).exists() and bibliography != "none":
                backend_used = "biber"
            elif (output / (tex.stem + ".blg")).exists() and bibliography != "none":
                backend_used = "bibtex"
        else:
            command = [str(tool), *flags, str(tex)]
            if run(command):
                aux = output / (tex.stem + ".aux")
                backend = bibliography if bibliography in ("biber", "bibtex") else None
                if bibliography == "auto":
                    if (output / (tex.stem + ".bcf")).exists():
                        backend = "biber"
                    elif aux.exists() and "\\bibdata" in aux.read_text(encoding="utf-8", errors="replace"):
                        backend = "bibtex"
                if backend:
                    bibtool = resolve_tex_tool(backend)
                    if not bibtool:
                        failure = f"Bibliography tool unavailable: {backend}"
                    else:
                        backend_used = backend
                        # .bib files are relative to the source directory even with a separate output directory.
                        bibenv = env.get("BIBINPUTS", "")
                        env["BIBINPUTS"] = str(tex.parent) + os.pathsep + bibenv
                        env["BSTINPUTS"] = str(tex.parent) + os.pathsep + env.get("BSTINPUTS", "")
                        run([str(bibtool), tex.stem], output)
                if failure is None:
                    for _ in range(max(runs - 1, 2 if backend else 0)):
                        if not run(command):
                            break
    except OSError as exc:
        failure = str(exc)
    log_path = output / (tex.stem + ".log")
    parsed = parse_latex_log(log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else "")
    if failure:
        parsed["errors"].append(failure)
    pdf_path = output / (tex.stem + ".pdf")
    pdf: dict[str, Any] = {"valid": False, "pages": 0, "file_size_bytes": 0,
                           "font_check_passed": False, "fonts": [], "type3_count": 0}
    if pdf_path.exists() and failure is None:
        try:
            pdf = _inspect_pdf(pdf_path)
        except Exception as exc:
            parsed["errors"].append(f"PDF inspection failed: {exc}")
    elif failure is None:
        parsed["errors"].append("Compiler did not produce a PDF")
    result = {"passed": not parsed["errors"] and not parsed["undefined_reference_count"] and not parsed["missing_font_warnings"] and pdf["valid"] and pdf["font_check_passed"],
              "tex_path": str(tex), "pdf_path": str(pdf_path), "log_path": str(log_path),
              "engine": engine, "used_latexmk": bool(mk), "bibliography": bibliography,
              "bibliography_backend": backend_used, "shell_escape": shell_escape,
              "compile_time_s": round(time.monotonic() - start, 3),
              **parsed, "pdf": pdf, "commands": commands, "cleaned_aux": []}
    if clean_aux:
        for suffix in AUX_SUFFIXES:
            path = output / (tex.stem + suffix)
            if path.is_file():
                path.unlink()
                result["cleaned_aux"].append(str(path))
    return result
