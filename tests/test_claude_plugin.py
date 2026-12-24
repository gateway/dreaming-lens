"""Inspect the self-contained Claude candidate and its safe rebuild behavior."""

import json
import subprocess
from pathlib import Path

from skill_helpers import skill_files

ROOT = Path(__file__).resolve().parents[1]


def build(destination):
    return subprocess.run(
        ["make", "claude-plugin", f"CLAUDE_PLUGIN_DIR={destination}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_claude_catalog_resolves_complete_private_data_free_plugin(tmp_path):
    destination = tmp_path / "Claude candidate café"
    result = build(destination)
    assert result.returncode == 0, result.stderr
    catalog = json.loads((destination / ".claude-plugin/marketplace.json").read_text())
    entry = catalog["plugins"][0]
    plugin = destination / entry["source"]
    manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
    assert catalog["name"] == "dreaming-lens"
    assert catalog["owner"]["name"]
    assert manifest["name"] == entry["name"] == "dreaming-lens"
    assert manifest["version"] == "0.2.2"
    assert (plugin / "README.md").read_bytes() == (ROOT / "packaging/claude/README.md").read_bytes()
    assert plugin.resolve().is_relative_to(destination.resolve())
    resources = {
        f"skills/{name}/{relative}": data
        for name in ("create", "setup", "prompt")
        for relative, data in skill_files(ROOT / "skills" / name).items()
    }
    for name, data in resources.items():
        assert (plugin / name).read_bytes() == data
    files = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
    assert files == {
        "plugins/dreaming-lens/.gitattributes",
        ".claude-plugin/marketplace.json",
        "plugins/dreaming-lens/.claude-plugin/plugin.json",
        "plugins/dreaming-lens/README.md",
        "plugins/dreaming-lens/LICENSE",
        "plugins/dreaming-lens/skills/create/.project-images-owned.json",
        "plugins/dreaming-lens/skills/setup/.project-images-owned.json",
        "plugins/dreaming-lens/skills/prompt/.project-images-owned.json",
        "plugins/dreaming-lens/runtime/openai_tools_images-0.2.2-py3-none-any.whl",
        "plugins/dreaming-lens/runtime/requirements.txt",
        "plugins/dreaming-lens/runtime/manifest.json",
    } | {"plugins/dreaming-lens/" + name for name in resources}
    assert not any(p.is_symlink() for p in destination.rglob("*"))


def test_claude_rebuild_preserves_user_skill_and_original(tmp_path):
    destination = tmp_path / "candidate"
    assert build(destination).returncode == 0
    original = destination / "user.png"
    original.write_bytes(b"user original")
    reference = destination / "plugins/dreaming-lens/skills/create/references/delivery.md"
    reference.write_text("User delivery instructions\n")
    result = build(destination)
    assert result.returncode != 0
    assert "Preserved modified/unowned file" in result.stderr
    assert reference.read_text() == "User delivery instructions\n"
    assert original.read_bytes() == b"user original"
