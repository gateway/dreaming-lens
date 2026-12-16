"""Validate local Windows user paths before content access or state creation."""

from __future__ import annotations

import argparse
import os
import re
import stat
from pathlib import Path, PureWindowsPath

ERROR = (
    "Windows paths must be local user paths without devices, streams, dot components, "
    "symlinks, junctions or reparse points; permissions must prevent other users changing them."
)


def check_name(value: str) -> None:
    path = PureWindowsPath(value)
    if (path.drive or path.root) and not re.fullmatch(r"[A-Za-z]:\\", path.anchor):
        raise ValueError(ERROR)
    for part in path.parts[1:] if path.anchor else path.parts:
        name = part.split(".")[0].upper()
        if (
            part in (".", "..")
            or part.endswith((".", " "))
            or any(ord(c) < 32 or c in '<>:"|?*' for c in part)
            or name in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
            or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]", name)
        ):
            raise ValueError(ERROR)


def _existing(path: Path) -> Path:
    nearest = None
    for component in (path, *path.parents):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(ERROR)
        if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
            raise ValueError(ERROR)
        if nearest is None:
            nearest = component
    if nearest is None:
        raise ValueError("Configured drive or filesystem root is unavailable.")
    return nearest


def check_permissions(paths: list[tuple[Path, bool]]) -> None:
    if os.name != "nt":
        return
    profile = Path.home()
    requests: dict[str, bool] = {}
    for path, private in paths:
        if not path.is_relative_to(profile):
            raise ValueError(ERROR)
        requests[str(path)] = requests.get(str(path), False) or private
        # Check writable parents inside the profile as well as the leaf.
        for parent in path.parents:
            if parent.is_relative_to(profile):
                requests.setdefault(str(parent), False)
    from .windows_security import check_acl

    for name, private in requests.items():
        check_acl(Path(name), private=private)


def check(args: argparse.Namespace, home: Path) -> None:
    paths = [
        (home, True),
        (args.private_dir, True),
        (args.jobs_dir, True),
        (args.accounting_db, True),
    ]
    for name in (
        "output_dir",
        "prompt_file",
        "mask",
        "markup",
        "parent_manifest",
        "before",
        "after",
    ):
        path = getattr(args, name, None)
        if isinstance(path, Path):
            paths.append((path, name == "prompt_file"))
    for name in ("image", "images", "reference", "manifests"):
        paths.extend((path, False) for path in (getattr(args, name, None) or []))
    check_paths(paths)


def check_paths(paths: list[tuple[Path, bool]]) -> None:
    """Validate before resolving; private paths also refuse other users' read access."""
    absolute = []
    for path, private in paths:
        path = path.expanduser()
        if os.name == "nt":
            check_name(str(path))
        path = path.absolute()  # Keep reparse components visible until after validation.
        existing = _existing(path)
        absolute.append((existing, private and existing == path))
    check_permissions(absolute)
