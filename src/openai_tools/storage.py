"""Local state creation: POSIX modes or private inheritable Windows ACLs."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path


def check_paths(paths: list[tuple[Path, bool]]) -> None:
    if sys.platform == "win32":
        from .windows_paths import check_paths as check_windows_paths

        check_windows_paths(paths)


def private_directory(path: Path) -> None:
    if os.name == "nt":
        from .windows_storage import private_directory as create_windows_directory

        create_windows_directory(path)
    else:
        check_paths([(path, True)])
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.chmod(0o700)


def database(path: Path) -> Path:
    check_paths([(path, True)])
    path = path.expanduser().resolve()
    if sys.platform == "win32":
        private_directory(path.parent)
    else:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _sqlite_sidecars(path)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError("accounting database must be a regular file") from None
    else:
        os.close(descriptor)
    if os.name != "nt":
        path.chmod(0o600)
    return path


def _sqlite_sidecars(path: Path) -> None:
    # Parent privacy/inheritance is established before SQLite can create/recover files.
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        try:
            check_paths([(sidecar, True)])
        except FileNotFoundError as exc:
            # A commit can delete a sidecar between lstat and the native ACL lookup.
            # Only that exact missing leaf is optional, never its parent or a denied ACL.
            if exc.errno != 2 or exc.filename != str(sidecar):
                raise
