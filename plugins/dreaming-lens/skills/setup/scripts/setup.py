"""Explicit, keyless installation of the bundled runtime using uv standard tooling."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_directory(path: Path) -> None:
    for component in (path, *path.parents):
        if component.is_symlink():
            raise ValueError("Setup paths must not contain symlinks.")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)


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
    return (
        "#!/bin/sh\n# Dreaming Lens managed launcher.\nset -eu\n"
        'lens_home=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)\n'
        'export OPENAI_TOOLS_HOME="${OPENAI_TOOLS_HOME:-$lens_home/state}"\n'
        f'exec "$lens_home/runtime/{identity}/bin/openai-tools" "$@"\n'
    ).encode()


def check_executable(target: Path) -> None:
    executable = target / "bin/openai-tools"
    if (target / "bin").is_symlink() or executable.is_symlink():
        raise ValueError("Refusing runtime bin or entrypoint symlink.")
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("Runtime executable unavailable; existing runtimes retained.")


def ensure_runtime(target: Path, identity: str, wheel: Path, requirements: Path, uv: str) -> None:
    if target.is_symlink():
        raise ValueError("Refusing runtime symlink.")
    ready = target / ".ready"
    if ready.is_symlink():
        raise ValueError("Refusing runtime marker symlink.")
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
        python = str(target / "bin/python")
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
        run([str(target / "bin/openai-tools"), "--version"], environment)
        ready.write_text(identity + "\n")


def install(home: Path, runtime: Path, uv: str) -> Path:
    identity, wheel, requirements = bundle(runtime)
    safe_directory(home)
    if (home / ".setup.lock").is_symlink():
        raise ValueError("Refusing setup lock symlink.")
    with (home / ".setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        safe_directory(home / "bin")
        safe_directory(home / "runtime")
        launchers = (
            (home / "bin/openai-tools", home / "bin/.launcher.sha256"),
            (home / "bin/dreaming-lens", home / "bin/.dreaming-lens.sha256"),
        )
        for launcher, receipt in launchers:
            if launcher.is_symlink() or receipt.is_symlink():
                raise ValueError("Refusing launcher or receipt symlink.")
            if launcher.exists() and (
                not receipt.is_file() or checksum(launcher) != receipt.read_text().strip()
            ):
                raise ValueError(
                    "Preserved an unowned or modified launcher; choose another setup home."
                )
        temporary = home / "bin/.launcher-new"
        if temporary.is_symlink():
            raise ValueError("Refusing temporary launcher symlink.")
        ensure_runtime(home / "runtime" / identity, identity, wheel, requirements, uv)
        data = launcher_bytes(identity)
        for launcher, receipt in launchers:
            temporary.write_bytes(data)
            temporary.chmod(0o700)
            temporary.replace(launcher)
            receipt.write_text(hashlib.sha256(data).hexdigest() + "\n")
    return home / "bin/dreaming-lens"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / ".local/share/dreaming-lens")
    parser.add_argument("--uv", help="Private verified uv executable supplied by setup.sh")
    args = parser.parse_args()
    try:
        if os.name != "posix" or not args.home.is_absolute():
            raise ValueError("Setup requires POSIX and an absolute private home.")
        runtime = Path(__file__).resolve().parents[3] / "runtime"
        if args.home.resolve().is_relative_to(runtime.parent):
            raise ValueError("Setup home must be outside the plugin/cache.")
        uv = args.uv or shutil.which("uv")
        if uv is None:
            raise ValueError(
                "Run this skill's bundled setup.sh entry point to prepare private tools."
            )
        os.umask(0o077)
        launcher = install(args.home, runtime, uv)
        print(
            json.dumps(
                {
                    "status": "installed",
                    "executable": str(launcher),
                    "state_default": str(args.home / "state"),
                    "note": "No key read or provider call. Default hidden key entry uses an "
                    "unencrypted file protected by user permissions, readable by same-user "
                    "programs. Optional OS storage requires keys select keychain. Run this "
                    "executable with keys set yourself in a local terminal. Keep existing "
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
