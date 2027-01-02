"""Tests for the unified scifig-sync maintenance CLI."""
from __future__ import annotations

import json
from pathlib import Path

from scifig_workflow import maintenance


def test_collect_status_reports_active_paths_and_versions():
    st = maintenance.collect_status()
    assert st["scifig_workflow"]["version"] == maintenance.WF_VERSION
    assert Path(st["scifig_workflow"]["file"]).is_file()
    assert st["python_executable"]
    assert "skills" in st
    assert "in_repo_checkout" in st


def test_run_doctor_core_packages_and_namespace():
    doc = maintenance.run_doctor(online=False)
    assert all(v is not None for v in doc["core_packages"].values())
    assert doc["namespace"]["ok"] is True


def test_scan_private_leaks_clean_repo_and_catches_generic_and_custom_leaks(tmp_path: Path, monkeypatch):
    # Clean repository check (no personal paths, tokens, or unignored .local files)
    leaks = maintenance.scan_private_leaks()
    assert leaks == [], f"Unexpected private leaks: {leaks}"

    # Generic home-path & token leak plus custom external pattern file
    fake_home = "C:\\Users\\" + "example_user\\secret.txt"
    fake_tok = "gho_" + "1234567890" + "abcdefghijklmno"
    (tmp_path / "bad.md").write_text(
        f"Leaked path: {fake_home} and token {fake_tok}\n",
        encoding="utf-8",
    )
    (tmp_path / "custom.txt").write_text("CONFIDENTIAL_LAB_TOKEN_XYZ\n", encoding="utf-8")
    pat_file = tmp_path / "extra_patterns.txt"
    pat_file.write_text("# comment\nCONFIDENTIAL_LAB_TOKEN_XYZ\n", encoding="utf-8")
    monkeypatch.setenv("SCIFIG_PRIVACY_PATTERNS_FILE", str(pat_file))
    monkeypatch.setattr(maintenance, "_git", lambda *args, cwd=None: (0, "bad.md\ncustom.txt\n"))
    found = maintenance.scan_private_leaks(tmp_path)
    flagged_files = {item["file"] for item in found}
    assert {"bad.md", "custom.txt"} <= flagged_files


def test_non_repo_directory_reports_in_repo_checkout_false(tmp_path: Path):
    st = maintenance.collect_status(tmp_path)
    assert st["in_repo_checkout"] is False
    assert st["git"]["ok"] is False


def test_cli_status_json(capsys):
    rc = maintenance.main(["status"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "scifig_workflow" in payload and "git" in payload


def test_privacy_scan_extended_patterns_and_fail_closed(tmp_path: Path, monkeypatch):
    # Fail closed if git ls-files errors
    monkeypatch.setattr(maintenance, "_git", lambda *args, cwd=None: (128, "fatal: not a git repo"))
    err_findings = maintenance.scan_private_leaks(tmp_path)
    assert err_findings and err_findings[0]["file"] == "<git>"

    # Catch macOS /Users/, ghp_, sk-proj-, and D:\Projects\ paths via NUL-delimited ls-files
    mac_path = "/Users/" + "alice/private"
    gh_pat = "ghp_" + "a1b2c3d4e5f6g7h8i9j0k1l2"
    sk_pat = "sk-proj-" + "a1b2c3d4e5f6g7h8i9j0k1l2"
    win_proj = "D:\\Projects\\" + "SecretPaper\\notes.txt"
    (tmp_path / "leak.txt").write_text(f"{mac_path}\n{gh_pat}\n{sk_pat}\n{win_proj}\n", encoding="utf-8")
    monkeypatch.setattr(maintenance, "_git", lambda *args, cwd=None: (0, "leak.txt\x00"))
    found = maintenance.scan_private_leaks(tmp_path)
    assert len(found) >= 4
