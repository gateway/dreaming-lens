"""Validate local Windows user paths before content access or state creation."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
from pathlib import Path, PureWindowsPath

ERROR = (
    "Windows paths must be local user paths without devices, streams, dot components, "
    "symlinks, junctions or reparse points; permissions must prevent other users changing them."
)

# No path interpolation or content reads. Only SID/ACL metadata enters this child.
ACL_CHECK = r"""$ErrorActionPreference = 'Stop'
try {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $trusted = @($user, 'S-1-5-18', 'S-1-5-32-544')
    $requests = [Console]::In.ReadToEnd() | ConvertFrom-Json
    foreach ($request in $requests) {
        $acl = Get-Acl -LiteralPath $request.path
        if ($trusted -notcontains $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value) {
            throw 'owner'
        }
        $rules = $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
        if ($rules.Count -eq 0) { throw 'empty ACL' }
        foreach ($rule in $rules) {
            if ($rule.PropagationFlags -band
                [Security.AccessControl.PropagationFlags]::InheritOnly) {
                continue
            }
            if ($rule.AccessControlType -ne 'Allow' -or
                $trusted -contains $rule.IdentityReference.Value) { continue }
            # Write, Delete, DeleteSubdirectoriesAndFiles, ChangePermissions, TakeOwnership.
            if ($request.private -or ([int]$rule.FileSystemRights -band 0xD0156)) {
                throw 'unsafe ACL'
            }
        }
    }
    [Console]::Out.Write('checked')
} catch { exit 1 }
"""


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
    powershell(ACL_CHECK, [{"path": p, "private": v} for p, v in requests.items()])


def powershell(script: str, payload: object) -> None:
    try:
        result = subprocess.run(
            [
                str(
                    Path(os.environ["SYSTEMROOT"])
                    / "System32/WindowsPowerShell/v1.0/powershell.exe"
                ),
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=30,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ},
        )
        if result.returncode or result.stdout != "checked":
            raise ValueError(ERROR)
    except (OSError, KeyError, subprocess.SubprocessError):
        raise ValueError(
            "Windows path permissions could not be checked; operation stopped."
        ) from None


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
        if path is not None:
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
        absolute.append((_existing(path), private))
    check_permissions(absolute)
