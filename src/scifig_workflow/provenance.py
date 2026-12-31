"""Compare local figures against a trusted manifest without running its commands."""
import hashlib
import json
import platform
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

SOURCES = ("workflow.py", "cases.py", "themes.json", "info.py", "audit.py", "provenance.py")
PACKAGES = ("scifig-workflow", "matplotlib", "numpy", "Pillow", "pypdf")
OUTPUTS = {"figure.png", "figure.pdf", "figure.svg", "outlined.svg", "thumb.png"}


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def source_hashes():
    return {k: digest(files(__package__).joinpath(k).read_bytes()) for k in SOURCES}


def versions():
    return {k: version(k) for k in PACKAGES}


def verify(path, *, input=None):
    """Check bytes, code and version drift. User tables must be supplied explicitly."""
    folder = Path(path)
    record = folder / "manifest.json"
    if record.is_symlink():
        raise ValueError("Use a regular manifest file.")
    meta = json.loads(record.read_text("utf-8"))
    if not isinstance(meta, dict) or meta.get("schema") != 2:
        raise ValueError("Expected a version 2 manifest. Rebuild earlier figures in a fresh folder.")
    bundled = meta.get("input") == "data.csv"
    if not bundled and meta.get("input") != "user-supplied CSV":
        raise ValueError("Unknown input type.")
    expected = OUTPUTS.copy()
    if bundled:
        expected.add("data.csv")
    if meta.get("case") in ("paired", "intervals", "band", "heatmaps"):
        expected.add("baseline.png")
    artifacts = meta.get("files")
    if not isinstance(artifacts, dict) or set(artifacts) != expected:
        raise ValueError("Unexpected file list. Use the original manifest and export names.")
    failed = []
    for name in sorted(expected):
        target = folder / name
        if target.is_symlink() or not target.is_file() or digest(target.read_bytes()) != artifacts[name]:
            failed.append(name)
    if not bundled and input is None:
        raise ValueError("Supply --input with the original CSV for a complete verification.")
    if input is not None:
        original = digest(Path(input).read_bytes())
    else:
        original = artifacts["data.csv"]
    if original != meta.get("input_sha256"):
        failed.append("input_sha256")
    sources = source_hashes()
    script = "cases.py" if "case" in meta else "workflow.py"
    if (meta.get("sources") != sources or meta.get("script") != script
            or meta.get("script_sha256") != sources[script]):
        failed.append("source_code")
    drift = [name for name, actual in (("versions", versions()), ("python", platform.python_version()))
             if meta.get(name) != actual]
    return dict(matches=not failed and not drift, changed=failed, environment_drift=drift,
                checked_files=len(expected), action="Rebuild in a fresh folder." if failed or drift else None)
