"""Built instruction contracts, not assertions about live model compliance."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from test_hermes_catalog import load_plugin, register

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "references/creative-direction.md"


@pytest.fixture(scope="module", params=["codex", "claude", "hermes", "hermes-native"])
def creative_package(request, tmp_path_factory):
    destination = tmp_path_factory.mktemp(request.param) / "package"
    if request.param == "hermes-native":
        command = ["scripts/build_hermes_catalog.py", str(destination)]
    else:
        host = request.param
        command = ["scripts/build_plugins.py", host, str(destination)]
    result = subprocess.run([sys.executable, *command], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return request.param, destination / "plugins/dreaming-lens"


def test_built_discovery_local_links_and_canonical_parity(creative_package, monkeypatch):
    host, plugin = creative_package
    create_name = "create"
    canonical = (ROOT / "skills/create" / REFERENCE).read_bytes()
    assert set(p.name for p in (plugin / "skills").iterdir()) == {
        create_name,
        "setup",
        "prompt",
    }
    for name in (create_name, "prompt"):
        skill = plugin / "skills" / name
        entry = (skill / "SKILL.md").read_text(encoding="utf-8")
        assert f"name: {name}" in entry
        assert "description:" in entry and "prompt" in entry.lower()
        assert canonical.decode() in entry
        assert "shared-creative-direction" not in entry
        assert not (skill / REFERENCE).exists()
        for link in re.findall(r"\]\(([^)]+)\)", entry):
            if "://" not in link:
                target = skill / link
                assert target.resolve().is_relative_to(skill.resolve()) and target.is_file()
    prompt = (plugin / "skills/prompt/SKILL.md").read_text(encoding="utf-8")
    assert "action verbs" in prompt.lower()
    assert "without any tool" in prompt
    assert "Stop" in prompt
    if host == "hermes-native":
        _, skills = register(load_plugin(plugin, monkeypatch))
        assert set(skills) == {"setup", "create", "prompt"}
        receipt = json.loads((plugin / "source-receipt.json").read_text(encoding="utf-8"))
        for name in ("create", "prompt"):
            path = f"skills/{name}/SKILL.md"
            assert (
                receipt["files"][path] == hashlib.sha256((plugin / path).read_bytes()).hexdigest()
            )


# Scenario cues must survive every actual build. These guard the instruction
# contract only; no offline test can prove an LLM follows prose or renders well.
@pytest.mark.parametrize(
    "scenario,cues",
    [
        ("text-only action request", ["text-only", "action verbs"]),
        ("sparse creation", ["sparse", "composition", "visible"]),
        ("detailed creation", ["detailed", "negative constraints", "output options"]),
        ("quoted multilingual copy", ["language", "quoted copy", "Typography"]),
        ("verbatim", ["verbatim", "unchanged"]),
        ("multiple references", ["reference roles", "data", "identity"]),
        ("targeted revision", ["change", "freeze", "unaffected text"]),
        ("approval integrity", ["final prompt", "preflight", "approval", "retry"]),
    ],
)
def test_packaged_scenario_guidance(creative_package, scenario, cues):
    _, plugin = creative_package
    guide = (plugin / "skills/prompt/SKILL.md").read_text(encoding="utf-8")
    assert all(cue in guide for cue in cues), scenario


def test_editable_prompt_sync_preserves_user_changes(tmp_path):
    destination = tmp_path / "prompt"
    command = [
        sys.executable,
        "scripts/sync_skills.py",
        "--source",
        "skills/prompt",
        "--destination",
        str(destination),
    ]
    first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    reference = destination / "SKILL.md"
    assert (ROOT / "skills/create" / REFERENCE).read_text(encoding="utf-8") in reference.read_text(
        encoding="utf-8"
    )
    reference.write_text("Personal creative direction")
    second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    assert second.returncode != 0 and "Preserved modified/unowned" in second.stderr
    assert reference.read_text(encoding="utf-8") == "Personal creative direction"


@pytest.mark.parametrize(
    "linked",
    [
        "skills",
        "skills/create",
        "skills/create/references",
        "skills/create/references/creative-direction.md",
    ],
)
def test_shared_source_symlinks_fail_closed(tmp_path, linked):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "skills", source / "skills")
    shutil.copytree(ROOT / "scripts", source / "scripts")
    target = source / linked
    external = tmp_path / "external"
    target.rename(external)
    target.symlink_to(external, target_is_directory=external.is_dir())
    destination = tmp_path / "output"
    result = subprocess.run(
        [
            sys.executable,
            str(source / "scripts/sync_skills.py"),
            "--source",
            str(source / "skills/prompt"),
            "--destination",
            str(destination),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and "symlink" in result.stderr
    assert not destination.exists()


def test_native_hermes_rejects_stray_prompt_source(tmp_path):
    source = tmp_path / "source"
    for name in ("skills", "scripts", "packaging/hermes_catalog"):
        shutil.copytree(ROOT / name, source / name)
    (source / "skills/prompt/private.txt").write_text("Unapproved fixture")
    result = subprocess.run(
        [sys.executable, str(source / "scripts/build_hermes_catalog.py"), str(tmp_path / "output")],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0 and "Unexpected catalog skill material" in result.stderr
    assert not (tmp_path / "output").exists()


def test_sdist_contains_prompt_and_builds_inline_skills(tmp_path):
    result = subprocess.run(
        ["uv", "build", "--sdist", "--out-dir", str(tmp_path / "dist")],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    (archive,) = (tmp_path / "dist").glob("*.tar.gz")
    with tarfile.open(archive) as bundle:
        bundle.extractall(tmp_path / "source", filter="data")
    (source,) = (tmp_path / "source").iterdir()
    assert (source / "skills/prompt/SKILL.md").is_file()
    result = subprocess.run(
        [sys.executable, str(source / "scripts/build_hermes_catalog.py"), str(tmp_path / "built")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    prompt = tmp_path / "built/plugins/dreaming-lens/skills/prompt/SKILL.md"
    assert (ROOT / "skills/create" / REFERENCE).read_text(encoding="utf-8") in prompt.read_text(
        encoding="utf-8"
    )
