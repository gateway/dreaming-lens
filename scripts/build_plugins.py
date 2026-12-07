"""Bundle canonical skills and a locally built, hash-pinned image runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from sync_skills import sync_skill

ROOT = Path(__file__).resolve().parents[1]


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
    plugin = destination / "plugins/project-images"
    for name in ("project-images", "project-images-setup"):
        sync_skill(ROOT / "skills" / name, plugin / "skills" / name)
    catalog = destination / (".agents/plugins" if host == "codex" else ".claude-plugin")
    catalog.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / f"packaging/{host}/marketplace.json", catalog / "marketplace.json")
    manifest = plugin if host == "codex" else plugin / ".claude-plugin"
    manifest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / f"packaging/{host}/plugin.json", manifest / "plugin.json")
    shutil.copyfile(ROOT / f"packaging/{host}/README.md", plugin / "README.md")
    shutil.copyfile(ROOT / "LICENSE", plugin / "LICENSE")
    bundle_runtime(plugin / "runtime")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=("codex", "claude", "both"))
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    if arguments.host == "both":
        build("codex", arguments.destination)
        plugin = arguments.destination / "plugins/project-images"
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
