"""Bundle canonical skills and a locally built, hash-pinned image runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from sync_skills import sync_skill

ROOT = Path(__file__).resolve().parents[1]
HERMES_PLUGIN_VERSION = "0.2.0-hermes.3"


def check_hermes_paths(*roots: Path) -> None:
    """Refuse destination links before any build/archive write can follow them."""
    for root in roots:
        if any(path.is_symlink() for path in (root, *root.rglob("*"))):
            raise ValueError("Refusing Hermes destination symlink; existing files retained")


def bundle_runtime(destination: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="lens-build-") as temporary:
        output = Path(temporary)
        subprocess.run(["uv", "build", "--wheel", "--out-dir", str(output)], cwd=ROOT, check=True)
        requirements = output / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--frozen",
                "--no-dev",
                "--no-emit-project",
                "--no-header",
                "--no-annotate",
                "--format",
                "requirements-txt",
                "--output-file",
                str(requirements),
            ],
            cwd=ROOT,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        (wheel,) = output.glob("*.whl")
        checksums = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (wheel, requirements)
        }
        identity = hashlib.sha256(json.dumps(checksums, sort_keys=True).encode()).hexdigest()
        destination.mkdir(parents=True, exist_ok=True)
        for path in (wheel, requirements):
            shutil.copyfile(path, destination / path.name)
        (destination / "manifest.json").write_text(
            json.dumps({"identity": identity, "files": checksums}, indent=2, sort_keys=True) + "\n"
        )


def build(host: str, destination: Path) -> None:
    plugin = destination / "plugins/dreaming-lens"
    if host == "hermes":
        check_hermes_paths(destination)
    for name in ("create", "setup", "prompt"):
        sync_skill(ROOT / "skills" / name, plugin / "skills" / name)
    attributes = plugin / ".gitattributes"
    canonical = (ROOT / ".gitattributes").read_bytes()
    if attributes.is_symlink() or (
        attributes.exists() and (not attributes.is_file() or attributes.read_bytes() != canonical)
    ):
        raise ValueError("Preserved modified/unowned Git attributes; use a clean destination")
    attributes.write_bytes(canonical)
    if host != "hermes":
        catalog = destination / (".agents/plugins" if host == "codex" else ".claude-plugin")
        catalog.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / f"packaging/{host}/marketplace.json", catalog / "marketplace.json")
    manifest = plugin / ".claude-plugin" if host == "claude" else plugin
    manifest.mkdir(parents=True, exist_ok=True)
    portable_host = "codex" if host == "hermes" else host
    shutil.copyfile(ROOT / f"packaging/{portable_host}/plugin.json", manifest / "plugin.json")
    if host == "hermes":
        metadata = json.loads((manifest / "plugin.json").read_text())
        metadata["version"] = HERMES_PLUGIN_VERSION
        (manifest / "plugin.json").write_text(json.dumps(metadata, indent=2) + "\n")
    shutil.copyfile(ROOT / f"packaging/{host}/README.md", plugin / "README.md")
    shutil.copyfile(ROOT / "LICENSE", plugin / "LICENSE")
    bundle_runtime(plugin / "runtime")


def hermes_archive(plugin: Path, archive: Path) -> None:
    """Archive only the expected package; refuse stale or unrelated build material."""
    check_hermes_paths(plugin, archive, archive.with_suffix(archive.suffix + ".sha256"))
    if archive.resolve().is_relative_to(plugin.resolve()):
        raise ValueError("Hermes archive must be outside the package")
    expected = {".gitattributes", "plugin.json", "README.md", "LICENSE"}
    files = json.loads((plugin / "runtime/manifest.json").read_text())["files"]
    wheels = [
        name
        for name in files
        if name.startswith("openai_tools_images-")
        and name.endswith("-py3-none-any.whl")
        and Path(name).name == name
    ]
    if len(wheels) != 1 or set(files) != {wheels[0], "requirements.txt"}:
        raise ValueError("Unexpected Hermes runtime manifest")
    expected.update("runtime/" + name for name in (*files, "manifest.json"))
    for name in ("create", "setup", "prompt"):
        expected.add(f"skills/{name}/.project-images-owned.json")
        expected.add(f"skills/{name}/SKILL.md")
    expected.update(
        "skills/create/references/" + name + ".md"
        for name in ("delivery", "formats", "lifecycle", "requests", "sessions")
    )
    expected.update("skills/setup/scripts/setup." + suffix for suffix in ("py", "sh", "ps1"))
    expected.add("skills/setup/scripts/windows-security.ps1")
    paths = list(plugin.rglob("*"))
    if (
        any(path.is_symlink() for path in paths)
        or {path.relative_to(plugin).as_posix() for path in paths if path.is_file()} != expected
    ):
        raise ValueError("Unexpected Hermes package material; use a clean build destination")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for name in sorted(expected):
            info = zipfile.ZipInfo("dreaming-lens/" + name, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            output.writestr(info, (plugin / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + ".sha256").write_text(f"{checksum}  {archive.name}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("codex", "claude", "both", "hermes"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archive", type=Path, help="Hermes transfer ZIP and SHA256 sidecar")
    arguments = parser.parse_args()
    if arguments.archive and arguments.host != "hermes":
        parser.error("--archive is supported only for Hermes")
    if arguments.host == "both":
        build("codex", arguments.destination)
        plugin = arguments.destination / "plugins/dreaming-lens"
        for source, destination in (
            (
                "packaging/claude/marketplace.json",
                arguments.destination / ".claude-plugin/marketplace.json",
            ),
            ("packaging/claude/plugin.json", plugin / ".claude-plugin/plugin.json"),
        ):
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, destination)
    else:
        build(arguments.host, arguments.destination)
    if arguments.archive:
        hermes_archive(arguments.destination / "plugins/dreaming-lens", arguments.archive)
