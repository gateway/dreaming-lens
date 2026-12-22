"""Copy the canonical skill; prune only unchanged files recorded by an earlier sync."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath

MANIFEST = ".project-images-owned.json"
ROOT = Path(__file__).resolve().parents[1]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked_path(root: Path, name: str) -> Path:
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or name != relative.as_posix():
        raise ValueError(f"Invalid owned path: {name}")
    if not relative.parts or name == MANIFEST:
        raise ValueError(f"Invalid owned path: {name}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Refusing skill symlink: {path}")
    return path


def previous_files(destination: Path) -> dict[str, str]:
    manifest = destination / MANIFEST
    if manifest.is_symlink():
        raise ValueError(f"Refusing skill symlink: {manifest}")
    if not manifest.exists():
        return {}
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid skill ownership manifest")
    for name, checksum in data.items():
        checked_path(destination, name)
        if not isinstance(checksum, str) or len(checksum) != 64:
            raise ValueError("Invalid skill ownership checksum")
    return data


def canonical_files(source: Path) -> dict[str, bytes]:
    if source.is_symlink() or not (source / "SKILL.md").is_file():
        raise ValueError("Source must be a canonical skill directory with SKILL.md")
    files = {}
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        checked_path(source, name)
        if path.is_file():
            files[name] = path.read_bytes()
    entry = files["SKILL.md"].decode("utf-8")
    marker = "<!-- shared-creative-direction -->"
    if marker in entry:
        guide = checked_path(ROOT, "skills/create/references/creative-direction.md")
        guidance = guide.read_text(encoding="utf-8")
        files["SKILL.md"] = "".join(
            guidance if line.startswith(marker) else line
            for line in entry.splitlines(keepends=True)
        ).encode("utf-8")
        files.pop("references/creative-direction.md", None)
    return files


def check_conflicts(
    destination: Path,
    files: dict[str, bytes],
    previous: dict[str, str],
    *,
    adopt_legacy_entry: bool,
) -> None:
    for name, data in files.items():
        target = checked_path(destination, name)
        if not target.exists():
            continue
        if not target.is_file():
            raise ValueError(f"Skill file conflicts with directory: {target}")
        current = digest(target.read_bytes())
        if current == digest(data) or current == previous.get(name):
            continue
        # Adoption explicitly authorizes replacing the old entry, never other user files.
        if adopt_legacy_entry and name == "SKILL.md" and not previous:
            continue
        raise ValueError(f"Preserved modified/unowned file; resolve conflict before sync: {target}")


def sync_skill(source: Path, destination: Path, *, adopt_legacy_entry: bool = False) -> None:
    if destination.is_symlink():
        raise ValueError(f"Refusing skill symlink: {destination}")
    source, destination = source.absolute(), destination.absolute()
    resolved_source, resolved_destination = source.resolve(), destination.resolve()
    if resolved_source.is_relative_to(resolved_destination) or resolved_destination.is_relative_to(
        resolved_source
    ):
        raise ValueError("Source and destination must be separate directories")
    files = canonical_files(source)
    previous = previous_files(destination)
    check_conflicts(destination, files, previous, adopt_legacy_entry=adopt_legacy_entry)
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        target = checked_path(destination, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name in previous.keys() - files.keys():
        target = checked_path(destination, name)
        if target.is_file() and digest(target.read_bytes()) == previous[name]:
            target.unlink()
        elif target.exists():
            print(f"Preserved modified stale file: {target}", file=sys.stderr)
    owned = {name: digest(data) for name, data in files.items()}
    (destination / MANIFEST).write_text(
        json.dumps(owned, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--destination", type=Path, action="append")
    parser.add_argument(
        "--adopt-legacy-entry",
        action="store_true",
        help="Explicitly replace a differing unowned SKILL.md during legacy migration",
    )
    args = parser.parse_args()
    sources = (
        [args.source]
        if args.source
        else [ROOT / "skills" / name for name in ("create", "setup", "prompt")]
    )
    if args.destination and not args.source:
        sources = sources[:1]
    try:
        for source in sources:
            destinations = args.destination or [
                ROOT / owner / "skills" / source.name for owner in (".agents", ".claude")
            ]
            for destination in destinations:
                sync_skill(source, destination, adopt_legacy_entry=args.adopt_legacy_entry)
    except (OSError, ValueError) as exc:
        print(f"Skill sync failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
