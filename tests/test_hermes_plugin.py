"""Check the transfer entry point and portable layout without importing/running Hermes."""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def build(destination, archive):
    return subprocess.run(
        [
            "make",
            "hermes-plugin",
            f"HERMES_PLUGIN_DIR={destination}",
            f"HERMES_PLUGIN_ARCHIVE={archive}",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.fixture
def package(tmp_path):
    destination = tmp_path / "Hermes café"
    archive = tmp_path / "dreaming-lens-hermes.zip"
    result = build(destination, archive)
    assert result.returncode == 0, result.stderr
    return destination / "plugins/dreaming-lens", archive


def test_transfer_preserves_portable_manifest_skills_links_and_runtime(package):
    plugin, archive = package
    manifest = json.loads((plugin / "plugin.json").read_text())
    portable = json.loads((ROOT / "packaging/codex/plugin.json").read_text())
    assert manifest == {**portable, "version": "0.2.0-hermes.3"}
    assert portable["version"] == "0.2.1"
    assert manifest["name"] == "dreaming-lens"
    assert manifest["license"] == "MIT"
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert (plugin / "README.md").read_bytes() == (ROOT / "packaging/hermes/README.md").read_bytes()
    expected = {".gitattributes", "plugin.json", "README.md", "LICENSE"}
    for name in ("setup", "create"):
        skill = plugin / "skills" / name
        text = (skill / "SKILL.md").read_text()
        frontmatter = text.split("---", 2)[1]
        assert f"\nname: {name}\n" in frontmatter
        assert 1 <= len(re.search(r"^description: (.+)$", frontmatter, re.M)[1]) <= 1024
        assert "required_environment_variables" not in frontmatter
        expected.add(f"skills/{name}/.project-images-owned.json")
        for source in (ROOT / "skills" / name).rglob("*"):
            if source.is_file():
                relative = source.relative_to(ROOT).as_posix()
                expected.add(relative)
                assert (plugin / relative).read_bytes() == source.read_bytes()
                if source.suffix == ".md":
                    for link in re.findall(r"\]\(([^)]+)\)", source.read_text()):
                        if "://" not in link and not link.startswith("/absolute/"):
                            target = (plugin / relative).parent / link.split("#")[0]
                            assert target.resolve().is_relative_to(plugin.resolve())
                            assert target.is_file(), link
    runtime = plugin / "runtime"
    assert [p.name for p in runtime.glob("*.whl")] == ["openai_tools_images-0.2.1-py3-none-any.whl"]
    receipt = json.loads((runtime / "manifest.json").read_text())
    expected.update("runtime/" + name for name in (*receipt["files"], "manifest.json"))
    for name, checksum in receipt["files"].items():
        assert hashlib.sha256((runtime / name).read_bytes()).hexdigest() == checksum
    assert "hermes" not in (runtime / "requirements.txt").read_text().lower()
    with zipfile.ZipFile(next(runtime.glob("*.whl"))) as wheel:
        sources = {
            p.relative_to(ROOT / "src").as_posix(): p
            for p in (ROOT / "src/openai_tools").rglob("*.py")
        }
        assert {n for n in wheel.namelist() if n.endswith(".py")} == set(sources)
        for name, source in sources.items():
            assert wheel.read(name) == source.read_bytes()
        assert not any("__pycache__" in n or n.endswith(".pyc") for n in wheel.namelist())
    assert {p.relative_to(plugin).as_posix() for p in plugin.rglob("*") if p.is_file()} == expected
    with zipfile.ZipFile(archive) as zipped:
        assert set(zipped.namelist()) == {"dreaming-lens/" + name for name in expected}
        for name in expected:
            assert zipped.read("dreaming-lens/" + name) == (plugin / name).read_bytes()
        assert not zipped.comment
        assert all(not info.extra and not info.comment for info in zipped.infolist())
    assert archive.with_suffix(".zip.sha256").read_text() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    )


def test_transfer_rebuild_is_reproducible_and_preserves_customized_skills(package):
    plugin, archive = package
    before = archive.read_bytes()
    assert build(plugin.parents[1], archive).returncode == 0
    assert archive.read_bytes() == before
    entry = plugin / "skills/setup/SKILL.md"
    entry.write_text("User customization\n")
    result = build(plugin.parents[1], archive)
    assert result.returncode != 0
    assert "Preserved modified/unowned file" in result.stderr
    assert entry.read_text() == "User customization\n"
    assert archive.read_bytes() == before


@pytest.mark.parametrize("unexpected", ["private.txt", "symlink"])
def test_archive_refuses_unexpected_material_without_replacing_transfer(package, unexpected):
    plugin, archive = package
    before = archive.read_bytes()
    extra = plugin / unexpected
    if unexpected == "symlink":
        extra.symlink_to(plugin / "README.md")
    else:
        extra.write_text("unexpected material")
    result = build(plugin.parents[1], archive)
    assert result.returncode != 0
    assert (
        "Unexpected Hermes package material" in result.stderr
        or "destination symlink" in result.stderr
    )
    assert archive.read_bytes() == before


@pytest.fixture
def builder(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "hermes_builder", ROOT / "scripts/build_plugins.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("unexpected", ["__pycache__/bad.pyc", ".env", "symlink"])
def test_canonical_source_contamination_cannot_enter_transfer(
    package, builder, tmp_path, unexpected
):
    plugin, archive = package
    before = archive.read_bytes()
    source = tmp_path / "source"
    for name in ("skills", "packaging"):
        shutil.copytree(ROOT / name, source / name)
    shutil.copyfile(ROOT / "LICENSE", source / "LICENSE")
    shutil.copyfile(ROOT / ".gitattributes", source / ".gitattributes")
    builder.ROOT = source
    # Reuse the already built wheel: this test exercises canonical resource admission.
    builder.bundle_runtime = lambda destination: None
    extra = source / "skills/create" / unexpected
    extra.parent.mkdir(parents=True, exist_ok=True)
    if unexpected == "symlink":
        extra.symlink_to(source / "LICENSE")
    else:
        extra.write_bytes(b"unreviewed fixture")
    with pytest.raises(ValueError, match="symlink|Unexpected Hermes package material"):
        builder.build("hermes", plugin.parents[1])
        builder.hermes_archive(plugin, archive)
    assert archive.read_bytes() == before


def test_archive_uses_runtime_version_without_a_second_version_owner(package, builder):
    plugin, archive = package
    runtime = plugin / "runtime"
    manifest = json.loads((runtime / "manifest.json").read_text())
    (wheel,) = runtime.glob("*.whl")
    next_name = "openai_tools_images-9.0.0-py3-none-any.whl"
    manifest["files"][next_name] = manifest["files"].pop(wheel.name)
    wheel.rename(runtime / next_name)
    (runtime / "manifest.json").write_text(json.dumps(manifest))
    builder.hermes_archive(plugin, archive)
    with zipfile.ZipFile(archive) as contents:
        assert "dreaming-lens/runtime/" + next_name in contents.namelist()


@pytest.mark.parametrize("linked", ["README.md", "runtime/requirements.txt", "root", "parent"])
def test_rebuild_rejects_links_before_writing_their_target(package, tmp_path, linked):
    plugin, archive = package
    before = archive.read_bytes()
    target = tmp_path / "unrelated.txt"
    target.write_bytes(b"preserve unrelated data")
    if linked in {"root", "parent"}:
        original = plugin if linked == "root" else plugin.parent
        moved = tmp_path / "moved"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
    else:
        entry = plugin / linked
        entry.unlink()
        entry.symlink_to(target)
    result = build(plugin.parents[1], archive)
    assert result.returncode != 0 and "destination symlink" in result.stderr
    assert target.read_bytes() == b"preserve unrelated data"
    assert archive.read_bytes() == before


@pytest.mark.parametrize("suffix", ["", ".sha256"])
def test_archive_refuses_linked_outputs_and_package_overlap(package, builder, tmp_path, suffix):
    plugin, archive = package
    target = tmp_path / "keep.txt"
    target.write_bytes(b"keep original")
    linked = archive.with_name(archive.name + suffix)
    linked.unlink()
    linked.symlink_to(target)
    with pytest.raises(ValueError, match="destination symlink"):
        builder.hermes_archive(plugin, archive)
    assert target.read_bytes() == b"keep original"
    with pytest.raises(ValueError, match="outside the package"):
        builder.hermes_archive(plugin, plugin / "README.md")


def test_build_allows_parent_alias_outside_selected_output_tree(tmp_path):
    alias = tmp_path / "parent-alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    result = build(alias / "new build", tmp_path / "transfer.zip")
    assert result.returncode == 0, result.stderr
