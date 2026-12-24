"""Build the local host package without including the development checkout."""

import json
import subprocess
from pathlib import Path

from skill_helpers import skill_files

ROOT = Path(__file__).resolve().parents[1]


def build(destination):
    return subprocess.run(
        ["make", "codex-plugin", f"CODEX_PLUGIN_DIR={destination}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_candidate_is_self_contained_and_preserves_canonical_resources(tmp_path):
    destination = tmp_path / "candidate café"
    result = build(destination)
    assert result.returncode == 0, result.stderr
    catalog = json.loads((destination / ".agents/plugins/marketplace.json").read_text())
    entry = catalog["plugins"][0]
    plugin = destination / entry["source"]["path"]
    manifest = json.loads((plugin / "plugin.json").read_text())
    assert manifest["name"] == entry["name"] == "dreaming-lens"
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert manifest["version"]
    assert (plugin / "README.md").read_bytes() == (ROOT / "packaging/codex/README.md").read_bytes()
    assert plugin.resolve().is_relative_to(destination.resolve())
    resources = {
        f"skills/{name}/{relative}": data
        for name in ("create", "setup", "prompt")
        for relative, data in skill_files(ROOT / "skills" / name).items()
    }
    for name, data in resources.items():
        assert (plugin / name).read_bytes() == data
    files = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
    expected = {
        "plugins/dreaming-lens/.gitattributes",
        ".agents/plugins/marketplace.json",
        "plugins/dreaming-lens/plugin.json",
        "plugins/dreaming-lens/README.md",
        "plugins/dreaming-lens/LICENSE",
        "plugins/dreaming-lens/skills/create/.project-images-owned.json",
        "plugins/dreaming-lens/skills/setup/.project-images-owned.json",
        "plugins/dreaming-lens/skills/prompt/.project-images-owned.json",
        "plugins/dreaming-lens/runtime/openai_tools_images-0.2.2-py3-none-any.whl",
        "plugins/dreaming-lens/runtime/requirements.txt",
        "plugins/dreaming-lens/runtime/manifest.json",
    } | {"plugins/dreaming-lens/" + name for name in resources}
    assert files == expected
    assert (plugin / ".gitattributes").read_bytes() == (ROOT / ".gitattributes").read_bytes()
    assert not any(p.is_symlink() for p in destination.rglob("*"))


def test_rebuild_keeps_modified_skill_and_unrelated_user_outputs(tmp_path):
    destination = tmp_path / "candidate"
    assert build(destination).returncode == 0
    output = destination / "artwork.png"
    output.write_bytes(b"user original")
    entry = destination / "plugins/dreaming-lens/skills/create/SKILL.md"
    entry.write_text("User customization\n")
    result = build(destination)
    assert result.returncode != 0
    assert "Preserved modified/unowned file" in result.stderr
    assert entry.read_text() == "User customization\n"
    assert output.read_bytes() == b"user original"


def test_shared_marketplace_supports_both_native_hosts(tmp_path):
    destination = tmp_path / "shared marketplace"
    result = subprocess.run(
        ["python3", "scripts/build_plugins.py", "both", str(destination)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    codex = json.loads((destination / ".agents/plugins/marketplace.json").read_text())
    claude = json.loads((destination / ".claude-plugin/marketplace.json").read_text())
    plugin = destination / codex["plugins"][0]["source"]["path"]
    assert plugin == destination / claude["plugins"][0]["source"]
    assert (plugin / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    for host, manifest in (("codex", "plugin.json"), ("claude", ".claude-plugin/plugin.json")):
        assert (plugin / manifest).read_bytes() == (
            ROOT / f"packaging/{host}/plugin.json"
        ).read_bytes()
    runtime = plugin / "runtime"
    manifest = json.loads((runtime / "manifest.json").read_text())
    assert set(manifest["files"]) == {
        "openai_tools_images-0.2.2-py3-none-any.whl",
        "requirements.txt",
    }


def test_independent_codex_and_claude_builds_have_identical_runtime_identity(tmp_path):
    inventories = []
    for host in ("codex", "claude", "codex"):
        destination = tmp_path / f"{host}-{len(inventories)}"
        result = subprocess.run(
            ["python3", "scripts/build_plugins.py", host, str(destination)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        runtime = destination / "plugins/dreaming-lens/runtime"
        inventories.append({path.name: path.read_bytes() for path in runtime.iterdir()})
    assert inventories[0] == inventories[1] == inventories[2]
