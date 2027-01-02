"""Unified maintenance CLI (``scifig-sync``) for the canonical SciFig repository.

Subcommands:
- ``status``: active repo checkout, Python interpreter, package import paths & versions,
  Git branch/SHA/remote, global skills consistency, private local dir, legacy PATH checks.
- ``doctor``: dependencies, toolchains (Word/TeX/Typst/D2/Graphviz/Inkscape/Git/gh),
  Classic templates/themes/profiles, namespace sanity, optional GitHub connectivity.
- ``verify``: pytest suites, skills/verify.py, tools/catalog.py --check, gallery manifests.
- ``publish-check``: Git cleanliness, tracked+untracked leak scan (generic patterns plus
  optional user-local patterns loaded from outside Git), skills/catalog/pytest gates,
  and wheel+sdist build + strict twine check.
- ``publish``: safe dry-run by default; with ``--execute``, runs publish-check and
  pushes safely (never ``--force``).
- ``rollback``: inspects or executes a verified external backup ``ROLLBACK.ps1``
  located via ``--backup-dir`` or ``SCIFIG_BACKUP_DIR``.
"""
from __future__ import annotations

import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from . import __file__ as WF_FILE, __version__ as WF_VERSION

GENERIC_LEAK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)[A-Za-z]:[/\\]Users[/\\][^/\\\s\"'<>|]+"),
    re.compile(r"(?i)[D-Z]:[/\\](?:Projects|Work|Research)[/\\][^/\\\s\"'<>|]+"),
    re.compile(r"/Users/[A-Za-z0-9._-]+/"),
    re.compile(r"/home/[A-Za-z0-9._-]+/"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


def _is_repo_root(path: Path) -> bool:
    return (path / ".git").exists() and (path / "pyproject.toml").is_file()


def resolve_repo_root(explicit: Path | None = None) -> tuple[Path, bool]:
    """Return ``(repo_root, in_repo_checkout)``.

    Works both from editable checkouts and wheel installs (falling back to cwd
    when invoked from a repository checkout).
    """
    if explicit is not None:
        p = explicit.expanduser().resolve()
        return p, _is_repo_root(p)
    pkg_parent = Path(__file__).resolve().parents[2]
    if _is_repo_root(pkg_parent):
        return pkg_parent, True
    cwd = Path.cwd().resolve()
    for candidate in (cwd, *cwd.parents):
        if _is_repo_root(candidate):
            return candidate, True
    return cwd, False


def _run(cmd: list[str], *, cwd: Path | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    return subprocess.run(
        cmd,
        cwd=str(cwd or Path.cwd()),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _git(*args: str, cwd: Path | None = None) -> tuple[int, str]:
    try:
        proc = _run(["git", *args], cwd=cwd, timeout=30)
        return proc.returncode, (proc.stdout or proc.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)


def _local_private_dir() -> Path:
    override = os.getenv("SCIFIG_LOCAL_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA", "").strip()
        if base:
            return Path(base) / "SciFig"
    return Path.home() / ".config" / "scifig"


def _load_extra_privacy_patterns() -> list[re.Pattern[str]]:
    """Load optional per-user private leak regexes from outside Git."""
    custom_file = os.getenv("SCIFIG_PRIVACY_PATTERNS_FILE", "").strip()
    path = Path(custom_file).expanduser() if custom_file else (_local_private_dir() / "privacy_patterns.txt")
    if not path.is_file():
        return []
    patterns: list[re.Pattern[str]] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(re.compile(line, re.IGNORECASE))
    return patterns


def _classic_info() -> dict[str, Any]:
    try:
        import scifig  # type: ignore

        info: dict[str, Any] = {
            "installed": True,
            "version": getattr(scifig, "__version__", None),
            "file": str(Path(scifig.__file__).resolve()),
            "project_root": str(getattr(scifig, "PROJECT_ROOT", "")),
        }
        try:
            from scifig.documents.profile_schema import list_profiles  # type: ignore

            profs = list_profiles()
            info["profiles_total"] = len(profs)
            info["profiles_private"] = [p["profile_id"] for p in profs if p.get("scope") == "local_private"]
            info["profiles_public"] = [p["profile_id"] for p in profs if p.get("scope") == "bundled_public"]
        except Exception as exc:  # pragma: no cover
            info["profiles_error"] = str(exc)
        return info
    except ImportError:
        return {"installed": False}


def _skills_status(repo_root: Path, in_repo: bool) -> dict[str, Any]:
    skills_src = repo_root / "skills"
    canonical = sorted(
        p.name for p in skills_src.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()
    ) if (in_repo and skills_src.is_dir()) else []
    home = Path.home()
    roots = [
        home / ".agents" / "skills",
        home / ".gemini" / "config" / "skills",
        home / ".codex" / "skills",
        home / ".claude" / "skills",
        home / ".config" / "opencode" / "skills",
    ]
    clients: dict[str, Any] = {}
    stale: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        linked = 0
        missing = []
        for name in canonical:
            dst = root / name
            if dst.exists():
                try:
                    resolved = dst.resolve()
                    if resolved == (skills_src / name).resolve():
                        linked += 1
                    else:
                        stale.append(f"{dst} -> {resolved}")
                except OSError:
                    stale.append(str(dst))
            else:
                missing.append(name)
        managed_names = set(canonical) | {n.removeprefix("scifig-") for n in canonical}
        for child in root.iterdir():
            if child.name in managed_names and not child.exists():
                stale.append(f"broken:{child}")
        clients[str(root)] = {"linked": linked, "expected": len(canonical), "missing": missing}
    consistent = bool(canonical) and not stale and all(c["linked"] == c["expected"] for c in clients.values())
    return {
        "canonical_count": len(canonical),
        "clients": clients,
        "stale_references": sorted(set(stale)),
        "consistent": consistent if in_repo else None,
    }


def collect_status(repo_root: Path | None = None) -> dict[str, Any]:
    root, in_repo = resolve_repo_root(repo_root)
    if in_repo:
        rc_sha, sha = _git("rev-parse", "HEAD", cwd=root)
        _, branch = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
        _, status_out = _git("status", "--porcelain=v1", cwd=root)
        _, remote_url = _git("remote", "get-url", "origin", cwd=root)
        rc_ab, ahead_behind = _git("rev-list", "--left-right", "--count", "HEAD...@{upstream}", cwd=root)
        dirty_files = [line for line in status_out.splitlines() if line.strip()]
        git_info = {
            "ok": rc_sha == 0,
            "branch": branch,
            "head_sha": sha if rc_sha == 0 else None,
            "origin": remote_url or None,
            "ahead_behind": ahead_behind if rc_ab == 0 else None,
            "dirty_count": len(dirty_files),
        }
    else:
        git_info = {"ok": False, "branch": None, "head_sha": None, "origin": None, "ahead_behind": None, "dirty_count": None}

    local_dir = _local_private_dir()
    venv_scripts = Path(sys.executable).resolve().parent
    cli_entries = {}
    for cmd in ("scifig-workflow", "scifig-classic", "scifig", "scifig-sync"):
        found = shutil.which(cmd)
        if not found:
            for ext in (".exe", ".cmd", ".ps1", ""):
                cand = venv_scripts / f"{cmd}{ext}"
                if cand.is_file():
                    found = str(cand)
                    break
        cli_entries[cmd] = found

    return {
        "repo_root": str(root),
        "in_repo_checkout": in_repo,
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "scifig_workflow": {
            "version": WF_VERSION,
            "file": str(Path(WF_FILE).resolve()),
            "cli": cli_entries["scifig-workflow"],
        },
        "scifig_classic": _classic_info(),
        "cli_entries": cli_entries,
        "git": git_info,
        "local_private_dir": {
            "path": str(local_dir),
            "exists": local_dir.is_dir(),
            "profiles": sorted(p.stem for p in (local_dir / "profiles").glob("*.y*ml"))
            if (local_dir / "profiles").is_dir() else [],
        },
        "skills": _skills_status(root, in_repo),
    }


def run_doctor(
    repo_root: Path | None = None,
    *,
    online: bool = False,
    check_word_com: bool = False,
) -> dict[str, Any]:
    root, in_repo = resolve_repo_root(repo_root)
    core_pkgs = ("scifig-workflow", "matplotlib", "numpy", "Pillow", "pypdf")
    opt_pkgs = (
        "scifig-workflow-classic", "scipy", "pandas", "seaborn", "PyMuPDF", "pypdfium2",
        "python-docx", "lxml", "latex2mathml", "bibtexparser", "PyYAML", "click", "rich",
    )
    if os.name == "nt":
        opt_pkgs = (*opt_pkgs, "pywin32")

    def _pkg_map(names: tuple[str, ...]) -> dict[str, str | None]:
        out = {}
        for name in names:
            try:
                out[name] = metadata.version(name)
            except metadata.PackageNotFoundError:
                out[name] = None
        return out

    core_status = _pkg_map(core_pkgs)
    opt_status = _pkg_map(opt_pkgs)
    tools = {
        t: shutil.which(t)
        for t in ("git", "gh", "xelatex", "pdflatex", "lualatex", "biber", "typst", "d2", "dot", "inkscape")
    }
    if tools["inkscape"] is None:
        win_ink = Path(r"C:\Program Files\Inkscape\bin\inkscape.exe")
        if win_ink.is_file():
            tools["inkscape"] = str(win_ink)

    classic = _classic_info()
    namespace_ok = True
    namespace_note = "scifig not installed"
    if classic.get("installed"):
        cf = Path(classic["file"]).resolve()
        dist_names = {
            d.metadata["Name"].lower()
            for d in metadata.distributions()
            if d.metadata and d.metadata.get("Name")
        }
        has_classic_dist = "scifig-workflow-classic" in dist_names
        has_unrelated_scifig = "scifig" in dist_names and not has_classic_dist
        has_classic_resources = (cf.parent / "resources" / "registry" / "templates.yaml").is_file()
        namespace_ok = (not has_unrelated_scifig) and has_classic_resources
        if not namespace_ok:
            namespace_note = f"Potential conflict with unrelated PyPI package 'scifig' at {cf}."
        else:
            namespace_note = f"scifig-workflow-classic verified at {cf}"

    word_health = None
    latex_health = None
    if classic.get("installed"):
        if check_word_com:
            try:
                from scifig.documents.word_com import word_com_health  # type: ignore

                word_health = word_com_health()
            except Exception as exc:  # pragma: no cover
                word_health = {"available": False, "error": str(exc)}
        else:
            winword = next(
                (
                    str(p) for p in (
                        Path(r"C:\Program Files\Microsoft Office\root\Office16\WINWORD.EXE"),
                        Path(r"C:\Program Files (x86)\Microsoft Office\root\Office16\WINWORD.EXE"),
                    ) if p.is_file()
                ),
                None,
            )
            word_health = {
                "probe": "static (pass --word-com for live COM probe)",
                "pywin32_installed": opt_status.get("pywin32") is not None,
                "executable_path": winword,
                "available": bool(winword and opt_status.get("pywin32")),
            }
        try:
            from scifig.documents.latex_engine import latex_doctor  # type: ignore

            latex_health = latex_doctor()
        except Exception as exc:  # pragma: no cover
            latex_health = {"passed": False, "error": str(exc)}

    github_ok = None
    if online and tools["gh"]:
        github_ok = _run(["gh", "auth", "status"], cwd=root, timeout=15).returncode == 0

    skills = _skills_status(root, in_repo)
    # Font diagnostics (check installed Latin & CJK families via matplotlib)
    font_diag: dict[str, Any] = {"checked": False, "latin_available": [], "cjk_available": []}
    try:
        from matplotlib import font_manager

        installed = {f.name for f in font_manager.fontManager.ttflist}
        latin_candidates = ["DejaVu Sans", "Arial", "Helvetica", "Times New Roman", "Liberation Sans", "STIXGeneral"]
        cjk_candidates = ["SimSun", "SimHei", "Microsoft YaHei", "Noto Sans CJK SC", "Noto Serif CJK SC", "Source Han Sans SC", "FangSong", "KaiTi"]
        font_diag = {
            "checked": True,
            "latin_available": [f for f in latin_candidates if f in installed],
            "cjk_available": [f for f in cjk_candidates if f in installed],
        }
    except Exception as exc:  # pragma: no cover
        font_diag["error"] = str(exc)

    v4_modules = {}
    for mod_name in (
        "planning", "density", "selector", "schematics",
        "visual_system", "science_audit", "placement",
        "candidates", "blind_review", "pipeline",
    ):
        try:
            __import__(f"scifig_workflow.{mod_name}")
            v4_modules[mod_name] = True
        except Exception:
            v4_modules[mod_name] = False

    ok = (
        all(v is not None for v in core_status.values())
        and namespace_ok
        and not skills["stale_references"]
        and all(v4_modules.values())
    )
    return {
        "ok": ok,
        "in_repo_checkout": in_repo,
        "core_packages": core_status,
        "optional_packages": opt_status,
        "toolchains": tools,
        "fonts": font_diag,
        "v4_modules": v4_modules,
        "classic": classic,
        "namespace": {"ok": namespace_ok, "note": namespace_note},
        "word_com": word_health,
        "latex": {
            "texlive_root": latex_health.get("texlive_root") if isinstance(latex_health, dict) else None,
            "passed": latex_health.get("passed") if isinstance(latex_health, dict) else None,
        },
        "skills": skills,
        "github_online_ok": github_ok,
    }


def _scan_text(rel: str, text: str, patterns: list[re.Pattern[str]], findings: list[dict[str, Any]]) -> None:
    for pat in patterns:
        m = pat.search(text)
        if m:
            findings.append({"file": rel, "pattern": pat.pattern, "match": m.group(0)[:60]})


def _scan_archive_entries(archive_path: Path, patterns: list[re.Pattern[str]]) -> list[dict[str, Any]]:
    import tarfile
    import zipfile

    issues: list[dict[str, Any]] = []
    forbidden_parts = {".local", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    try:
        if archive_path.suffix == ".whl" or archive_path.suffix == ".zip":
            with zipfile.ZipFile(archive_path) as zf:
                names = zf.namelist()
        elif archive_path.name.endswith(".tar.gz"):
            with tarfile.open(archive_path, "r:gz") as tf:
                names = tf.getnames()
        else:
            return issues
    except Exception as exc:
        return [{"file": archive_path.name, "reason": f"failed to inspect archive: {exc}"}]
    for name in names:
        parts = set(name.replace("\\", "/").split("/"))
        bad = parts & forbidden_parts
        if bad:
            issues.append({"file": f"{archive_path.name}:{name}", "reason": f"forbidden archive path segment {sorted(bad)}"})
        for pat in patterns:
            if pat.search(name):
                issues.append({"file": f"{archive_path.name}:{name}", "reason": "archive entry name matched privacy pattern"})
    return issues


def scan_private_leaks(repo_root: Path | None = None) -> list[dict[str, Any]]:
    """Scan tracked AND untracked non-ignored files (plus PNG/PDF metadata) for private paths or secrets."""
    root, _ = resolve_repo_root(repo_root)
    rc, files_out = _git("ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=root)
    if rc != 0:
        return [{"file": "<git>", "reason": f"git ls-files failed (rc={rc}); failing closed."}]
    if "\x00" in files_out:
        candidates = [entry for entry in files_out.split("\x00") if entry]
    else:
        candidates = [line.strip() for line in files_out.splitlines() if line.strip()]
    patterns = [*GENERIC_LEAK_PATTERNS, *_load_extra_privacy_patterns()]
    findings: list[dict[str, Any]] = []
    for rel in candidates:
        if rel.startswith(".local/") or "/.local/" in rel:
            findings.append({"file": rel, "reason": "unignored .local private file"})
            continue
        p = root / rel
        if not p.is_file():
            continue
        suf = p.suffix.lower()
        if suf in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            try:
                from PIL import Image

                with Image.open(p) as im:
                    meta_blob = " ".join(f"{k}={v}" for k, v in (im.info or {}).items() if isinstance(v, (str, bytes)))
                if meta_blob:
                    _scan_text(rel, meta_blob, patterns, findings)
            except Exception as exc:
                findings.append({"file": rel, "reason": f"failed to inspect image metadata: {exc}"})
            continue
        if suf == ".pdf":
            try:
                from pypdf import PdfReader

                reader = PdfReader(str(p))
                meta = reader.metadata or {}
                meta_blob = " ".join(f"{k}={v}" for k, v in meta.items() if v is not None)
                if meta_blob:
                    _scan_text(rel, meta_blob, patterns, findings)
            except Exception as exc:
                findings.append({"file": rel, "reason": f"failed to inspect PDF metadata: {exc}"})
            continue
        if suf in {".zip", ".whl", ".gz"}:
            findings.extend(_scan_archive_entries(p, patterns))
            continue
        try:
            text = p.read_bytes().decode("utf-8", errors="ignore")
        except OSError as exc:
            findings.append({"file": rel, "reason": f"failed to read file: {exc}"})
            continue
        _scan_text(rel, text, patterns, findings)
    return findings


def run_verify(repo_root: Path | None = None, *, include_classic: bool = False) -> dict[str, Any]:
    root, in_repo = resolve_repo_root(repo_root)
    if not in_repo:
        return {"passed": False, "error": f"Not inside a SciFig repository checkout: {root}", "steps": []}
    steps: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix=".sf_verify_", dir=root) as tmp_dir:
        tmp_base = Path(tmp_dir)
        checks = [
            ("pytest_main", [sys.executable, "-m", "pytest", "-q", f"--basetemp={tmp_base / 'm'}"], root),
            ("skills_verify", [sys.executable, "skills/verify.py"], root),
            ("catalog_check", [sys.executable, "tools/catalog.py", "--check"], root),
        ]
        if include_classic and (root / "classic" / "tests").is_dir():
            checks.append(
                (
                    "pytest_classic",
                    [sys.executable, "-m", "pytest", "-m", "not render", "-q", f"--basetemp={tmp_base / 'c'}"],
                    root / "classic",
                )
            )
        all_ok = True
        for name, cmd, cwd in checks:
            proc = _run(cmd, cwd=cwd, timeout=300)
            passed = proc.returncode == 0
            all_ok = all_ok and passed
            steps.append({
                "step": name,
                "passed": passed,
                "returncode": proc.returncode,
                "tail": (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-5:],
            })
    return {"passed": all_ok, "steps": steps}


def run_publish_check(
    repo_root: Path | None = None,
    *,
    build_packages: bool = True,
    include_classic: bool = False,
    allow_dirty: bool = False,
) -> dict[str, Any]:
    root, in_repo = resolve_repo_root(repo_root)
    if not in_repo:
        return {"passed": False, "error": f"Not inside a SciFig repository checkout: {root}"}
    leaks = scan_private_leaks(root)
    verify_res = run_verify(root, include_classic=include_classic)
    status = collect_status(root)
    git_info = status["git"]
    git_ready = (
        bool(git_info.get("ok"))
        and int(git_info.get("dirty_count", 1)) == 0
        and int(git_info.get("behind", 0)) == 0
    )
    patterns = [*GENERIC_LEAK_PATTERNS, *_load_extra_privacy_patterns()]
    build_steps: list[dict[str, Any]] = []
    build_ok = True
    if build_packages:
        with tempfile.TemporaryDirectory(prefix="scifig_dist_check_") as tmp:
            for pkg_name, pkg_dir in (("scifig-workflow", root), ("scifig-workflow-classic", root / "classic")):
                out_dir = Path(tmp) / pkg_name
                proc = _run([sys.executable, "-m", "build", "--outdir", str(out_dir), str(pkg_dir)], cwd=root)
                twine_ok = False
                twine_tail: list[str] = []
                archive_leaks: list[dict[str, Any]] = []
                if proc.returncode == 0:
                    artifacts = sorted(out_dir.iterdir())
                    for art in artifacts:
                        archive_leaks.extend(_scan_archive_entries(art, patterns))
                    tw = _run([sys.executable, "-m", "twine", "check", "--strict", *[str(p) for p in artifacts]], cwd=root)
                    twine_ok = tw.returncode == 0
                    twine_tail = (tw.stdout + "\n" + tw.stderr).strip().splitlines()[-5:]
                passed = proc.returncode == 0 and twine_ok and not archive_leaks
                build_ok = build_ok and passed
                build_steps.append({
                    "package": pkg_name,
                    "passed": passed,
                    "twine_strict_ok": twine_ok,
                    "archive_leaks": archive_leaks,
                    "tail": twine_tail or (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-5:],
                })
    passed = (not leaks) and verify_res["passed"] and build_ok and (git_ready or allow_dirty)
    return {
        "passed": passed,
        "git_ready": git_ready,
        "allow_dirty": allow_dirty,
        "privacy_leaks": leaks,
        "verify": verify_res,
        "git": git_info,
        "build_checks": build_steps,
    }


def run_rollback(*, backup_dir: Path | None = None, execute: bool = False) -> dict[str, Any]:
    target = backup_dir
    if target is None:
        env_dir = os.getenv("SCIFIG_BACKUP_DIR", "").strip()
        if env_dir:
            base = Path(env_dir).expanduser()
            if (base / "ROLLBACK.ps1").is_file():
                target = base
            elif base.is_dir():
                dirs = sorted((p for p in base.iterdir() if p.is_dir() and (p / "ROLLBACK.ps1").is_file()), reverse=True)
                if dirs:
                    target = dirs[0]
    if target is None or not (target / "ROLLBACK.ps1").is_file():
        return {
            "ok": False,
            "error": "Provide --backup-dir or set SCIFIG_BACKUP_DIR to a verified backup containing ROLLBACK.ps1.",
        }
    cmd = ["powershell", "-NoProfile", "-File", str(target / "ROLLBACK.ps1")]
    if not execute:
        cmd.append("-DryRun")
    proc = _run(cmd, cwd=target, timeout=120)
    return {
        "ok": proc.returncode == 0,
        "executed": execute,
        "backup_dir": str(target),
        "returncode": proc.returncode,
        "output_tail": (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-10:],
    }


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--repo", type=Path, default=argparse.SUPPRESS, help="Canonical repository root (auto-detected)"
    )
    parser = argparse.ArgumentParser(prog="scifig-sync", description="Unified SciFig maintenance CLI.")
    parser.add_argument("--repo", type=Path, default=None, help="Canonical repository root (auto-detected)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", parents=[common], help="Show active paths, versions, Git state, skills, and private overlay")
    doc = sub.add_parser("doctor", parents=[common], help="Check dependencies, toolchains, profiles, and namespace")
    doc.add_argument("--online", action="store_true", help="Also verify GitHub CLI connectivity")
    doc.add_argument("--word-com", action="store_true", help="Run live isolated Word COM health check (Windows)")
    ver = sub.add_parser("verify", parents=[common], help="Run automated test, skill, and catalog verification")
    ver.add_argument("--classic", action="store_true", help="Also run Classic non-render test suite")
    pub_chk = sub.add_parser("publish-check", parents=[common], help="Run privacy leak scan, tests, and package build checks")
    pub_chk.add_argument("--no-build", action="store_true", help="Skip building wheel/sdist and twine check")
    pub_chk.add_argument("--classic", action="store_true", help="Also run Classic non-render test suite")
    pub_chk.add_argument("--allow-dirty", action="store_true", help="Allow uncommitted working-tree edits during diagnostic dry runs")
    pub = sub.add_parser("publish", parents=[common], help="Safe publish gate (dry-run unless --execute is supplied)")
    pub.add_argument("--execute", action="store_true", help="Actually push current branch after passing publish-check")
    pub.add_argument("--remote", default="origin")
    rb = sub.add_parser("rollback", parents=[common], help="Inspect or run verified external backup rollback (dry-run by default)")
    rb.add_argument("--backup-dir", type=Path, default=None)
    rb.add_argument("--execute", action="store_true", help="Run rollback without -DryRun")

    opts = parser.parse_args(argv)
    repo = opts.repo.resolve() if opts.repo is not None else None
    if opts.command == "status":
        res = collect_status(repo)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if opts.command == "doctor":
        res = run_doctor(repo, online=opts.online, check_word_com=opts.word_com)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ok"] else 1
    if opts.command == "verify":
        res = run_verify(repo, include_classic=opts.classic)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 1
    if opts.command == "publish-check":
        res = run_publish_check(
            repo,
            build_packages=not opts.no_build,
            include_classic=opts.classic,
            allow_dirty=opts.allow_dirty,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 1
    if opts.command == "publish":
        chk = run_publish_check(repo, build_packages=True)
        if not chk["passed"]:
            print(json.dumps({"pushed": False, "publish_check": chk}, indent=2, ensure_ascii=False))
            return 1
        branch = chk["git"]["branch"]
        if not opts.execute:
            print(json.dumps({
                "pushed": False,
                "dry_run": True,
                "would_run": f"git push -u {opts.remote} {branch}",
                "publish_check_passed": True,
            }, indent=2, ensure_ascii=False))
            return 0
        if chk["git"]["dirty_count"] > 0:
            print(json.dumps({"pushed": False, "error": "Working tree has uncommitted changes."}, indent=2))
            return 1
        root, _ = resolve_repo_root(repo)
        rc, out = _git("push", "-u", opts.remote, branch, cwd=root)
        print(json.dumps({"pushed": rc == 0, "branch": branch, "output": out}, indent=2, ensure_ascii=False))
        return 0 if rc == 0 else 1
    if opts.command == "rollback":
        res = run_rollback(backup_dir=opts.backup_dir, execute=opts.execute)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ok"] else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
