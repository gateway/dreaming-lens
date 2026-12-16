"""Create private Windows directories after validating their existing ancestors."""

from __future__ import annotations

from pathlib import Path

from .windows_paths import check_paths
from .windows_security import check_acl, create_directory


def private_directory(path: Path) -> None:
    path = path.expanduser().absolute()
    check_paths([(path, True)])
    if not path.exists() and not path.parent.exists():
        private_directory(path.parent)
    create_directory(path)
    if not path.is_dir():
        raise ValueError("Private Windows state must be a directory; existing data retained.")
    check_paths([(path, True)])
    check_acl(path, private=True, directory=True)
