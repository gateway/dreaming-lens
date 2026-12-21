"""Exercise complete skill copies and ownership-aware cleanup through the script."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sync_skills.py"


def sync(source, destination, *, success=True, adopt=False):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--source", str(source), "--destination", str(destination)]
        + (["--adopt-legacy-entry"] if adopt else []),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert (result.returncode == 0) is success, result.stderr
    return result


@pytest.fixture
def folders(tmp_path):
    source = tmp_path / "canonical"
    source.mkdir()
    (source / "SKILL.md").write_text("Canonical entry\n")
    (source / "references").mkdir()
    (source / "references" / "work.md").write_text("Workflow\n")
    return source, tmp_path / "installed"


def test_sync_updates_all_resources_removes_only_unchanged_owned_stale_files(folders):
    source, destination = folders
    destination.mkdir()
    (destination / "SKILL.md").write_text("Legacy installed entry\n")
    (destination / "personal.md").write_text("Keep me\n")
    sync(source, destination, adopt=True)
    reference = destination / "references" / "work.md"
    assert reference.read_bytes() == (source / "references" / "work.md").read_bytes()
    reference.write_text("Installed user edit\n")
    sync(source, destination, success=False)
    assert reference.read_text() == "Installed user edit\n"
    reference.write_text("Workflow\n")
    (source / "references" / "work.md").unlink()
    (source / "references" / "new.md").write_text("Replacement\n")
    sync(source, destination)
    assert not reference.exists()
    assert (destination / "references" / "new.md").read_text() == "Replacement\n"
    assert (destination / "personal.md").read_text() == "Keep me\n"
    previous = {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}
    sync(source, destination)
    assert all(p.read_bytes() == data for p, data in previous.items())


def test_unowned_entry_requires_explicit_adoption(folders):
    source, destination = folders
    destination.mkdir()
    entry = destination / "SKILL.md"
    entry.write_text("Unrelated user skill\n")
    sync(source, destination, success=False)
    assert entry.read_text() == "Unrelated user skill\n"
    assert not (destination / "references").exists()
    sync(source, destination, adopt=True)
    assert entry.read_bytes() == (source / "SKILL.md").read_bytes()


@pytest.mark.parametrize("name", ["SKILL.md", "references/work.md", "references"])
def test_source_symlinks_fail_without_changing_destination(folders, tmp_path, name):
    source, destination = folders
    sync(source, destination)
    path = source / name
    if path.is_dir():
        (path / "work.md").unlink()
        path.rmdir()
        target = destination / "references"
    else:
        path.unlink()
        target = destination / name
    path.symlink_to(target)
    before = {p: p.read_bytes() for p in destination.rglob("*") if p.is_file()}
    sync(source, destination, success=False)
    assert all(p.read_bytes() == data for p, data in before.items())


def test_installed_ownership_manifest_cannot_become_canonical_source(folders, tmp_path):
    source, destination = folders
    sync(source, destination)
    third = tmp_path / "another copy"
    sync(destination, third, success=False)
    assert not third.exists()


def test_modified_stale_and_unowned_conflicts_are_preserved(folders):
    source, destination = folders
    sync(source, destination)
    old = destination / "references" / "work.md"
    old.write_text("Personal notes\n")
    (source / "references" / "work.md").unlink()
    sync(source, destination)
    assert old.read_text() == "Personal notes\n"
    (source / "references" / "work.md").write_text("New canonical contents\n")
    sync(source, destination, success=False)
    assert old.read_text() == "Personal notes\n"


@pytest.mark.parametrize("target", ["entry", "reference", "directory", "manifest"])
def test_sync_refuses_symlinks_without_touching_their_targets(folders, tmp_path, target):
    source, destination = folders
    destination.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_text("Keep\n")
    paths = {
        "entry": destination / "SKILL.md",
        "reference": destination / "references" / "work.md",
        "directory": destination / "references",
        "manifest": destination / ".project-images-owned.json",
    }
    paths[target].parent.mkdir(parents=True, exist_ok=True)
    paths[target].symlink_to(outside if target == "directory" else sentinel)
    sync(source, destination, success=False)
    assert sentinel.read_text() == "Keep\n"
    assert list(outside.iterdir()) == [sentinel]


def test_sync_rejects_manifest_paths_outside_skill(folders, tmp_path):
    source, destination = folders
    sync(source, destination)
    outside = tmp_path / "outside.md"
    outside.write_text("Keep\n")
    (destination / ".project-images-owned.json").write_text(json.dumps({"../outside.md": "x"}))
    sync(source, destination, success=False)
    assert outside.read_text() == "Keep\n"


def test_default_sync_has_no_drift_and_all_relative_links_resolve(tmp_path):
    source = SCRIPT.parents[1] / "skills" / "create"
    destination = tmp_path / "installed"
    sync(source, destination)
    for path in source.rglob("*"):
        if path.is_file():
            installed = destination / path.relative_to(source)
            assert installed.read_bytes() == path.read_bytes()
            # Markdown links are delivery resources, not wording assertions.
            for link in re.findall(r"\]\(([^)]+)\)", installed.read_text()):
                if "://" not in link and not link.startswith(("#", "/")):
                    assert (installed.parent / link.split("#")[0]).is_file(), link


@pytest.mark.parametrize("skill", ["setup", "create"])
def test_credential_instructions_separate_native_windows_from_posix(skill):
    text = (SCRIPT.parents[1] / "skills" / skill / "SKILL.md").read_text()
    windows, rest = text.split("## Windows 11 x64\n", 1)[1].split("## macOS and Linux\n", 1)
    posix, shared = rest.split("## Shared checks and connection rules\n", 1)
    assert "Git Bash" in windows and "native Windows" in windows
    assert "Credential Manager" in windows and "keys set" in windows
    assert "keys select windows" in windows and "powershell.exe" in windows
    assert "credentials.json" not in windows and "$HOME/.local" not in windows
    assert "credentials.json" in posix and "keys select keychain" in posix
    assert "keys select file" in posix and "keys set" in posix
    assert "Credential Manager" not in posix and "powershell.exe" not in posix
    assert "keys check" in shared and "explicit" in shared
    assert "10-second timeout" in shared and "no retries" in shared
    assert "balance" in shared and "unknown" in shared
