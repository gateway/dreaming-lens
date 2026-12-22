"""Build the distinct, inspectable Hermes source milestone locally."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import tomllib
from pathlib import Path

from sync_skills import canonical_files, checked_path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_FILES = (
    "__init__.py",
    "provider.py",
    "dependencies.py",
    "access.py",
    "state.py",
    "workflow.py",
    "tools.py",
    "receipts.py",
    "manifest.json",
    "README.md",
    "skills/setup/SKILL.md",
    "skills/create/SKILL.md",
)
# Exact shared dependency closure. Never include standalone credentials, jobs or CLI.
SHARED_SOURCES = (
    "accounting/estimates.py",
    "storage.py",
    "windows_storage.py",
    "windows_paths.py",
    "windows_security.py",
    "images/accounting.py",
    "images/conversation_pricing.py",
    "images/engine.py",
    "images/gif.py",
    "images/inputs.py",
    "images/options.py",
    "images/pricing.py",
    "images/streaming.py",
    "images/svg.py",
)


def read_source(path: Path) -> bytes:
    if any(p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(ROOT)):
        raise ValueError("Refusing catalog source symlink")
    return path.read_bytes()


def source_payload() -> dict[str, bytes]:
    source = ROOT / "packaging/hermes_catalog"
    if any(
        path.is_symlink()
        for path in (*source.parents, source, *source.rglob("*"))
        if path.is_relative_to(ROOT)
    ):
        raise ValueError("Refusing catalog source symlink")
    if {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()} != set(
        TEMPLATE_FILES
    ):
        raise ValueError("Unexpected catalog source material")
    files = {name: read_source(source / name) for name in TEMPLATE_FILES}
    for name in ("create", "prompt"):
        skill = source / "skills/create" if name == "create" else ROOT / "skills/prompt"
        payload = canonical_files(checked_path(ROOT, skill.relative_to(ROOT).as_posix()))
        if set(payload) != {"SKILL.md"}:
            raise ValueError("Unexpected catalog skill material")
        files["skills/" + name + "/SKILL.md"] = payload["SKILL.md"]
    files["plugin.yaml"] = files.pop("manifest.json")
    files["LICENSE"] = read_source(ROOT / "LICENSE")
    files["connection_check.py"] = read_source(ROOT / "src/openai_tools/connection_check.py")
    for name in SHARED_SOURCES:
        files["runtime/" + name] = read_source(ROOT / "src/openai_tools" / name)
    for package in ("runtime", "runtime/images", "runtime/accounting"):
        files[package + "/__init__.py"] = (
            b'"""Private source namespace; no import side effects."""\n'
        )
    files["source-receipt.json"] = source_receipt(files)
    return files


def source_receipt(files: dict[str, bytes]) -> bytes:
    manifest = json.loads(files["plugin.yaml"])
    project = tomllib.loads(read_source(ROOT / "pyproject.toml").decode())["project"]
    options = ast.parse(files["runtime/images/options.py"])
    capability_version = next(
        ast.literal_eval(node.value)
        for node in options.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "CAPABILITY_VERSION" for t in node.targets)
    )
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())}
    runtime = {name: value for name, value in hashes.items() if name.startswith("runtime/")}
    receipt = {
        "schema_version": 1,
        "plugin_version": manifest["version"],
        "library_version": project["version"],
        "capability_version": capability_version,
        "requires_python": project["requires-python"],
        "requires_hermes": manifest["requires_hermes"],
        "python_dependencies": manifest["python_dependencies"],
        "shared_sources": list(SHARED_SOURCES),
        "runtime_sha256": hashlib.sha256(json.dumps(runtime, sort_keys=True).encode()).hexdigest(),
        "files": hashes,
    }
    return (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()


def build(destination: Path) -> None:
    files = source_payload()
    plugin = destination / "plugins/dreaming-lens"
    if any(p.is_symlink() for p in (*plugin.parents, plugin, *plugin.rglob("*"))):
        raise ValueError("Refusing catalog destination symlink")
    for path in plugin.rglob("*"):
        if path.is_file() and (
            path.relative_to(plugin).as_posix() not in files
            or path.read_bytes() != files[path.relative_to(plugin).as_posix()]
        ):
            raise ValueError("Preserved modified/unowned catalog material; use a clean destination")
    for name, data in files.items():
        target = plugin / name
        if target.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
