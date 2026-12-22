"""Explicit, keyless installation of the bundled runtime using uv standard tooling."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reject_link(path: Path) -> None:
    for component in (path, *path.parents):
        if component.is_symlink() or (
            component.exists()
            and getattr(component.lstat(), "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("Setup paths must not contain symlinks or reparse points.")


def windows_environment() -> dict[str, str]:
    environment = {
        name: os.environ[name]
        for name in (
            "SYSTEMROOT",
            "WINDIR",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "PROGRAMFILES",
            "PROGRAMDATA",
            "TEMP",
            "TMP",
        )
        if name in os.environ
    }
    environment["PSMODULEPATH"] = str(
        Path(environment["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/Modules"
    )
    return environment


def safe_directory(path: Path) -> None:
    reject_link(path)
    if sys.platform == "win32":
        powershell = (
            Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        run(
            [
                str(powershell),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "RemoteSigned",
                "-File",
                str(Path(__file__).with_name("windows-security.ps1")),
                "-Directory",
                str(path),
            ],
            windows_environment(),
        )
    else:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)


@contextmanager
def setup_lock(home: Path) -> Iterator[None]:
    lock = home / ".setup.lock"
    reject_link(lock)
    if lock.exists() and (not lock.is_file() or lock.stat().st_nlink != 1):
        raise ValueError("Another Setup may be running, or lock is unsafe; existing data retained.")
    with lock.open("a+b") as stream:
        try:
            if sys.platform == "win32":
                import msvcrt

                if stream.tell() == 0:
                    stream.write(b"\0")
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("Another Setup may be running; existing data retained.") from None
        # Closing the descriptor releases either OS lock, including after a crash.
        yield


def bundle(root: Path) -> tuple[str, Path, Path]:
    data = json.loads((root / "manifest.json").read_text())
    files = data["files"]
    wheels = [
        name for name in files if re.fullmatch(r"openai_tools_images-[\w.]+-py3-none-any.whl", name)
    ]
    if len(wheels) != 1 or set(files) != {wheels[0], "requirements.txt"}:
        raise ValueError("Invalid bundled runtime inventory.")
    for name, expected in files.items():
        if (root / name).is_symlink() or checksum(root / name) != expected:
            raise ValueError("Bundled runtime checksum mismatch.")
    identity = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    if data["identity"] != identity:
        raise ValueError("Invalid bundled runtime identity.")
    return identity, root / wheels[0], root / "requirements.txt"


def run(arguments: list[str], environment: dict[str, str]) -> None:
    result = subprocess.run(arguments, env=environment, capture_output=True, timeout=600)
    if result.returncode:
        raise ValueError(
            "Runtime setup command failed. Check network/cache, Python availability and disk "
            "permissions; no key was read. Existing completed runtimes and data were retained."
        )


def launcher_bytes(identity: str) -> bytes:
    if sys.platform == "win32":
        return (
            "# Dreaming Lens managed launcher.\n"
            "$ErrorActionPreference = 'Stop'\n"
            "$start = New-Object Diagnostics.ProcessStartInfo\n"
            "$start.UseShellExecute = $false\n"
            "$start.CreateNoWindow = $args.Count -gt 0 -and "
            "$args[0] -in @('image', 'jobs', 'sessions')\n"
            "$start.RedirectStandardOutput = $true\n"
            "$start.StandardOutputEncoding = New-Object Text.UTF8Encoding($false)\n"
            "$start.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'\n"
            "if (-not $env:OPENAI_TOOLS_HOME) {\n"
            "    $start.EnvironmentVariables['OPENAI_TOOLS_HOME'] = [IO.Path]::GetFullPath(\n"
            "        (Join-Path $PSScriptRoot '../state'))\n"
            "}\n"
            f"$start.FileName = Join-Path $PSScriptRoot '../runtime/{identity}/"
            "Scripts/openai-tools.exe'\n"
            # Quote the Windows argv convention explicitly, including literal quotes,
            # empty arguments and trailing backslashes. PowerShell 5.1's & loses these.
            "$start.Arguments = ($args | ForEach-Object {\n"
            r"""    $value = [regex]::Replace([string]$_, '(\\*)"', '$1$1\"')"""
            "\n"
            r"""    '"' + [regex]::Replace($value, '(\\+)$', '$1$1') + '"'"""
            "\n"
            "}) -join ' '\n"
            "try { $process = [Diagnostics.Process]::Start($start) }\n"
            "catch {\n"
            "    [Console]::Error.WriteLine('Dreaming Lens launcher failed [runtime-start]. "
            "Check the managed runtime and permissions; existing data retained.')\n"
            "    exit 1\n"
            "}\n"
            "try {\n"
            "    while (($line = $process.StandardOutput.ReadLine()) -ne $null) {\n"
            "        Write-Output $line\n"
            "    }\n"
            "    $process.WaitForExit(); exit $process.ExitCode\n"
            "}\n"
            "finally { $process.Dispose() }\n"
        ).encode()
    return (
        "#!/bin/sh\n# Dreaming Lens managed launcher.\nset -eu\n"
        'lens_home=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)\n'
        'export OPENAI_TOOLS_HOME="${OPENAI_TOOLS_HOME:-$lens_home/state}"\n'
        f'exec "$lens_home/runtime/{identity}/bin/openai-tools" "$@"\n'
    ).encode()


def runtime_executable(target: Path) -> Path:
    return target / ("Scripts/openai-tools.exe" if sys.platform == "win32" else "bin/openai-tools")


def check_executable(target: Path) -> None:
    executable = runtime_executable(target)
    reject_link(executable)
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("Runtime executable unavailable; existing runtimes retained.")


def ensure_runtime(target: Path, identity: str, wheel: Path, requirements: Path, uv: str) -> None:
    reject_link(target)
    ready = target / ".ready"
    reject_link(ready)
    if ready.exists() and ready.read_text().strip() != identity:
        raise ValueError("Runtime marker or executable invalid; completed runtimes retained.")
    if ready.exists():
        check_executable(target)
    environment = {
        name: value
        for name, value in os.environ.items()
        if name
        in {
            "HOME",
            "PATH",
            "TMPDIR",
            "LANG",
            "UV_CACHE_DIR",
            "UV_OFFLINE",
            "UV_PYTHON_DOWNLOADS",
            "UV_PYTHON_INSTALL_DIR",
        }
    }
    if sys.platform == "win32":
        environment.update(
            windows_environment(), UV_PYTHON_INSTALL_BIN="false", UV_PYTHON_INSTALL_REGISTRY="0"
        )
    if not ready.is_file():
        if target.exists():
            raise ValueError(
                "Incomplete runtime retained. Choose another setup home or remove only "
                "that incomplete runtime before retrying."
            )
        run(
            [uv, "--no-config", "venv", "--managed-python", "--python", "3.11", str(target)],
            environment,
        )
        python = str(target / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python"))
        run(
            [
                uv,
                "--no-config",
                "pip",
                "install",
                "--python",
                python,
                "--require-hashes",
                "--only-binary",
                ":all:",
                "--default-index",
                "https://pypi.org/simple",
                "-r",
                str(requirements),
            ],
            environment,
        )
        run(
            [uv, "--no-config", "pip", "install", "--python", python, "--no-deps", str(wheel)],
            environment,
        )
        check_executable(target)
        run([str(runtime_executable(target)), "--version"], environment)
        ready.write_bytes((identity + "\n").encode("ascii"))


def install(home: Path, runtime: Path, uv: str) -> Path:
    identity, wheel, requirements = bundle(runtime)
    safe_directory(home)
    with setup_lock(home):
        safe_directory(home / "bin")
        safe_directory(home / "runtime")
        suffix = ".ps1" if sys.platform == "win32" else ""
        launchers = (
            (home / ("bin/openai-tools" + suffix), home / "bin/.launcher.sha256"),
            (home / ("bin/dreaming-lens" + suffix), home / "bin/.dreaming-lens.sha256"),
        )
        for launcher, receipt in launchers:
            reject_link(launcher)
            reject_link(receipt)
            if launcher.exists() and (
                not receipt.is_file() or checksum(launcher) != receipt.read_text().strip()
            ):
                raise ValueError(
                    "Preserved an unowned or modified launcher; choose another setup home."
                )
        temporary = home / "bin/.launcher-new"
        reject_link(temporary)
        ensure_runtime(home / "runtime" / identity, identity, wheel, requirements, uv)
        data = launcher_bytes(identity)
        for launcher, receipt in launchers:
            temporary.write_bytes(data)
            temporary.chmod(0o700)
            temporary.replace(launcher)
            receipt.write_bytes((hashlib.sha256(data).hexdigest() + "\n").encode("ascii"))
    return home / ("bin/dreaming-lens.ps1" if sys.platform == "win32" else "bin/dreaming-lens")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / ".local/share/dreaming-lens")
    parser.add_argument(
        "--uv", help="Private verified uv executable supplied by setup.sh or setup.ps1"
    )
    args = parser.parse_args()
    try:
        if (os.name != "posix" and sys.platform != "win32") or not args.home.is_absolute():
            raise ValueError("Setup requires a supported platform and an absolute private home.")
        runtime = Path(__file__).resolve().parents[3] / "runtime"
        if args.home.resolve().is_relative_to(runtime.parent):
            raise ValueError("Setup home must be outside the plugin/cache.")
        uv = args.uv or shutil.which("uv")
        if uv is None:
            raise ValueError(
                "Run this skill's setup.sh / setup.ps1 entry point to prepare private tools."
            )
        os.umask(0o077)
        launcher = install(args.home, runtime, uv)
        print(
            json.dumps(
                {
                    "status": "installed",
                    "executable": str(launcher),
                    "state_default": str(args.home / "state"),
                    "note": "Windows includes native jobs, images, accounting and key checks. "
                    "If key entry is needed, run keys select windows, then keys set yourself in a "
                    "local console; no plaintext fallback. Native acceptance remains "
                    "unverified unless separately recorded. Dreaming Lens owns this target, "
                    "not the host login/profile. OS access may require local permission. "
                    "An existing OPENAI_API_KEY needs no key entry. keys status reads the "
                    "store even with an environment key. No key read or provider call."
                    if sys.platform == "win32"
                    else "No key read or provider call. Default hidden key entry uses an "
                    "unencrypted file protected by user permissions, readable by same-user "
                    "programs. Dreaming Lens owns storage, not the host login/profile. "
                    "Keep an existing OPENAI_API_KEY or storage selection. Optional OS "
                    "storage requires keys select keychain (macOS Keychain or Linux Secret "
                    "Service); access may prompt for permission/unlock. keys status reads "
                    "selected storage even with an environment key. If key entry is needed, "
                    "run this executable with keys set yourself in a local terminal. Keep existing "
                    "history and output locations.",
                }
            )
        )
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        message = (
            str(exc)
            if isinstance(exc, ValueError)
            else "Could not install runtime; check bundle and private directory permissions."
        )
        print(json.dumps({"status": "error", "message": message}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
