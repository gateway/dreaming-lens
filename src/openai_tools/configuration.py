"""Explicit CLI state locations and credential-free installation diagnostics."""

from __future__ import annotations

import argparse
import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from typing import Any


def require_posix() -> None:
    if os.name != "posix" or sys.platform == "win32":
        raise ValueError(
            "This CLI requires POSIX process signals and file locks; Windows is unsupported."
        )


def configure(args: argparse.Namespace) -> None:
    if sys.platform == "win32":
        if args.resource == "keys":
            return  # Credential Manager uses no project files or portable state paths.
    else:
        require_posix()
    configured = os.environ.get("OPENAI_TOOLS_HOME")
    home = Path(configured).expanduser() if configured else Path(".openai-tools")
    if configured and not home.is_absolute():
        raise ValueError(
            "OPENAI_TOOLS_HOME must be an absolute path, independent of the working directory."
        )
    args.private_dir = home / "requests"
    for name, environment, fallback in (
        ("accounting_db", "OPENAI_TOOLS_ACCOUNTING_DB", home / "accounting.sqlite3"),
        ("jobs_dir", "OPENAI_TOOLS_JOBS_DIR", home / "jobs"),
    ):
        explicit = getattr(args, name, None)
        configured_path = os.environ.get(environment)
        if (
            not explicit
            and configured_path
            and not Path(configured_path).expanduser().is_absolute()
        ):
            raise ValueError(f"{environment} must be an absolute path.")
        path = explicit or configured_path or fallback
        setattr(args, name, Path(path).expanduser())
    if sys.platform == "win32":
        from . import windows_paths

        windows_paths.check(args, home)
    for name in ("private_dir", "accounting_db", "jobs_dir"):
        setattr(args, name, getattr(args, name).resolve())


def add_parser(commands: Any) -> None:
    command = commands.add_parser(
        "doctor", help="Check installation and explicit paths without writes or API calls"
    )
    command.add_argument("--jobs-dir", type=Path)
    command.add_argument("--accounting-db", type=Path)
    command.add_argument("--output-dir", type=Path)


def _check_path(path: Path, *, directory: bool) -> None:
    if path.exists() and not (path.is_dir() if directory else path.is_file()):
        raise ValueError(
            "Configured path must be a directory."
            if directory
            else "Configured ledger must be a file."
        )
    ancestor = path
    while not ancestor.exists():
        if ancestor.parent == ancestor:
            raise ValueError("Configured drive or filesystem root is unavailable.")
        ancestor = ancestor.parent
    if not os.access(ancestor, os.W_OK | (os.X_OK if ancestor.is_dir() else 0)):
        raise ValueError("Configured path is not writable; check permissions.")
    if ancestor != path and not ancestor.is_dir():
        raise ValueError("Configured parent path must be a directory.")


def doctor(args: argparse.Namespace) -> int:
    paths = {
        "accounting_db": args.accounting_db,
        "jobs_dir": args.jobs_dir,
        "private_requests": args.private_dir,
    }
    if args.output_dir is not None:
        paths["output_dir"] = args.output_dir.expanduser().resolve()
    for name, path in paths.items():
        _check_path(path, directory=name != "accounting_db")
    print(
        json.dumps(
            {
                "status": "ready",
                "version": version("openai-tools-images"),
                "python": sys.version.split()[0],
                "worker_executable": sys.executable,
                "platform": sys.platform,
                **(
                    {"windows_scope": "native_jobs_and_local_storage"}
                    if sys.platform == "win32"
                    else {}
                ),
                "api_key_configured": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
                "stored_key": "not_checked",
                "paths": {name: str(path) for name, path in paths.items()},
                "storage_mode": "explicit portable home"
                if os.environ.get("OPENAI_TOOLS_HOME")
                else "project-relative legacy defaults",
                "note": "No API call or write performed; api_key_configured checks environment "
                "only. Credential storage was not checked; use keys status. "
                "Presence does not verify access. "
                "Filesystem checks are advisory.",
            }
        )
    )
    return 0
