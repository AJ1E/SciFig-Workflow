"""CLI, Template registry, and Project Init integration tests for Classic."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
import yaml

from scifig import PROJECT_ROOT, __version__ as RUNTIME_VERSION
from scifig.project_init import init_project

EXPECTED_VERSION = RUNTIME_VERSION


def _run_cli(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["COLUMNS"] = "200"
    return subprocess.run(
        [sys.executable, "-m", "scifig.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def test_cli_info_and_list():
    version = _run_cli("--version")
    assert version.returncode == 0
    assert EXPECTED_VERSION in version.stdout

    r1 = _run_cli("info")
    assert r1.returncode == 0
    assert "Version" in r1.stdout
    assert EXPECTED_VERSION in r1.stdout

    r2 = _run_cli("list", "--styles")
    assert r2.returncode == 0
    assert "chinese_academic" in r2.stdout
    assert "ieee_inspired" in r2.stdout
    assert "acm_inspired" in r2.stdout

    r3 = _run_cli("list")
    assert r3.returncode == 0
    assert "01_single_line" in r3.stdout
    assert "40_data_train_infer_pipeline" in r3.stdout
    assert "48_action_filmstrip_sequence" in r3.stdout


def test_project_init_lightweight(tmp_path: Path):
    proj = tmp_path / "demo_research_proj"
    proj.mkdir()
    init_project(proj, project_name="DemoPaper", default_style="ieee_inspired", journal="ieee")
    assert (proj / ".scifig" / "config.yaml").exists()
    assert (proj / ".scifig" / "colors.yaml").exists()
    assert not (proj / ".venv").exists()
    assert not (proj / "templates").exists()


def test_all_48_templates_present():
    reg = yaml.safe_load((PROJECT_ROOT / "registry" / "templates.yaml").read_text(encoding="utf-8"))
    templates = reg["templates"]
    assert len(templates) == 48
    for t in templates:
        d = PROJECT_ROOT / t["path"]
        assert (d / "template.py").exists(), f"Missing template.py in {t['id']}"


def test_bundled_public_profiles_and_local_override(tmp_path: Path, monkeypatch):
    from scifig.documents.profile_schema import list_profiles, load_profile

    monkeypatch.setenv("SCIFIG_LOCAL_DIR", str(tmp_path / "private_local"))
    profs = list_profiles()
    ids = {p["profile_id"] for p in profs}
    assert len(ids) >= 9
    assert {"en_ieee_paper", "en_acm_paper", "zh_grad_course_paper", "zh_master_thesis_generic"} <= ids

    # Add a private local profile outside Git and confirm priority resolution
    priv_dir = tmp_path / "private_local" / "profiles"
    priv_dir.mkdir(parents=True)
    base = load_profile("en_ieee_paper")
    base["profile_id"] = "private_lab_thesis"
    base["name"] = "Private Lab Profile"
    (priv_dir / "private_lab_thesis.yaml").write_text(
        yaml.safe_dump(base, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    loaded = load_profile("private_lab_thesis")
    assert loaded["profile_id"] == "private_lab_thesis"
    scopes = {p["profile_id"]: p["scope"] for p in list_profiles()}
    assert scopes["private_lab_thesis"] == "local_private"
    assert scopes["en_ieee_paper"] == "bundled_public"
