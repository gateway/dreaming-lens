"""Exercise the installed shell entry point without Python or uv on PATH."""

import hashlib
import io
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/setup/scripts/setup.sh"
MAC = sys.platform == "darwin"
PLATFORM = "aarch64-apple-darwin" if MAC else "x86_64-unknown-linux-gnu"


@pytest.fixture
def bootstrap(tmp_path):
    script = tmp_path / "plugin café/skills/setup/scripts/setup.sh"
    script.parent.mkdir(parents=True)
    binary = b'#!/bin/sh\nprintf "%s\\n" "$*"\nprintf "%s" "${OPENAI_API_KEY-unset}"\n'
    archive = tmp_path / "download.tar.gz"
    with tarfile.open(archive, "w:gz") as output:
        for name, data in (("uvx", b"unused"), ("uv", binary)):
            entry = tarfile.TarInfo(f"uv-{PLATFORM}/{name}")
            entry.size = len(data)
            output.addfile(entry, io.BytesIO(data))
    text = SCRIPT.read_text()
    text = text.replace(
        "9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5"
        if MAC
        else "f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9",
        hashlib.sha256(archive.read_bytes()).hexdigest(),
    ).replace(
        "e3884223f0cef50c8691167411c9607bc9f4dbf62f936a783abc8a5a250cde80"
        if MAC
        else "fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313",
        hashlib.sha256(binary).hexdigest(),
    )
    # Fixtures replace external OS/download boundaries in a copied entry point;
    # the shipped script has no URL/hash/platform override environment variables.
    text = text.replace(
        "set -eu\n",
        'set -eu\nuname() { case "$1" in -s) echo '
        + ("Darwin" if MAC else "Linux")
        + ";; -m) echo "
        + ("arm64" if MAC else "x86_64")
        + ";; esac; }\n",
        1,
    )
    script.write_text(text)
    path = tmp_path / "system-tools"
    path.mkdir()
    for name in (
        "dirname",
        "uname",
        "mkdir",
        "stat",
        "id",
        "mktemp",
        "rm",
        "rmdir",
        "mv",
        "chmod",
        "tar",
        "gzip",
        "shasum",
        "sha256sum",
        "awk",
        "env",
        "cp",
        "sh",
    ):
        source = shutil.which(name)
        if source:
            (path / name).symlink_to(source)
    curl = path / "curl"
    curl.write_text(f'#!/bin/sh\nfor last; do :; done\ncp "{archive}" "$last"\n')
    curl.chmod(0o700)
    home = tmp_path / "private lens café"
    env = {
        "HOME": str(tmp_path),
        "PATH": str(path),
        "OPENAI_API_KEY": "private-key-sentinel",
        "UV_INDEX_URL": "untrusted",
    }
    return script, home, env, archive


def invoke(bootstrap, *arguments):
    script, home, env, _ = bootstrap
    return subprocess.run(
        ["/bin/sh", str(script), "--home", str(home), *arguments],
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )


def test_first_use_and_repeat_need_no_user_uv_python_or_key(bootstrap):
    script, home, env, _ = bootstrap
    assert not (Path(env["PATH"]) / "python3").exists()
    assert not (Path(env["PATH"]) / "uv").exists()
    result = invoke(bootstrap)
    assert result.returncode == 0, result.stderr
    assert "--managed-python" in result.stdout and "setup.py" in result.stdout
    assert str(script.with_suffix(".py")) in result.stdout
    assert result.stdout.endswith("unset\n") or result.stdout.endswith("unset")
    assert "private-key-sentinel" not in result.stdout + result.stderr
    cache = home / f"bootstrap/uv-0.13.13-{PLATFORM}/uv"
    assert cache.stat().st_mode & 0o777 == 0o700
    bootstrap[3].unlink()
    assert invoke(bootstrap).returncode == 0


def test_corrupt_download_is_never_executed_or_activated(bootstrap):
    _, home, _, archive = bootstrap
    archive.write_bytes(b"corrupt download")
    result = invoke(bootstrap)
    assert result.returncode != 0 and "checksum" in result.stderr
    assert not list(home.glob("bootstrap/uv-*"))


def cache_snapshot(cache):
    result = {}
    for path in cache.iterdir():
        stat = path.lstat()
        content = path.readlink() if path.is_symlink() else path.read_bytes()
        result[path.name] = (stat.st_ino, stat.st_mode, stat.st_mtime_ns, content)
    return result


@pytest.mark.parametrize("problem", ["modified", "partial", "symlink"])
def test_unowned_or_incomplete_tool_cache_is_preserved(bootstrap, problem):
    _, home, _, _ = bootstrap
    assert invoke(bootstrap).returncode == 0
    cache = next((home / "bootstrap").glob("uv-*"))
    executable = cache / "uv"
    if problem == "modified":
        executable.write_bytes(b"user modification")
    elif problem == "partial":
        executable.unlink()
    else:
        executable.rename(home / "outside")
        executable.symlink_to(home / "outside")
    before = cache_snapshot(cache)
    result = invoke(bootstrap)
    assert result.returncode != 0
    assert cache_snapshot(cache) == before


def test_home_symlink_and_plugin_home_fail_before_downloading(bootstrap):
    script, home, _, archive = bootstrap
    outside = home.parent / "outside"
    outside.mkdir()
    home.symlink_to(outside)
    assert invoke(bootstrap).returncode != 0
    assert list(outside.iterdir()) == []
    home.unlink()
    result = invoke(bootstrap, "--home", str(script.parents[3] / "data"))
    assert result.returncode != 0 and archive.is_file()


def test_unsupported_platform_and_help_do_not_create_home(bootstrap):
    script, home, _, _ = bootstrap
    script.write_text(
        script.read_text().replace("echo Darwin" if MAC else "echo Linux", "echo FreeBSD")
    )
    assert invoke(bootstrap).returncode != 0
    assert not home.exists()
    assert invoke(bootstrap, "--help").returncode == 0
    assert not home.exists()


def test_unsafe_archive_names_fail_without_filesystem_extraction(bootstrap):
    script, home, _, archive = bootstrap
    old_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    with tarfile.open(archive, "w:gz") as output:
        entry = tarfile.TarInfo("../../outside")
        entry.size = 4
        output.addfile(entry, io.BytesIO(b"keep"))
    script.write_text(
        script.read_text().replace(old_hash, hashlib.sha256(archive.read_bytes()).hexdigest())
    )
    result = invoke(bootstrap)
    assert result.returncode != 0 and "Unsafe" in result.stderr
    assert not (home.parent / "outside").exists()
    assert list((home / "bootstrap").iterdir()) == []


def test_failed_partial_download_cleans_only_its_temporary_directory(bootstrap):
    _, home, env, _ = bootstrap
    curl = Path(env["PATH"]) / "curl"
    curl.write_text('#!/bin/sh\nfor last; do :; done\nprintf partial > "$last"\nexit 1\n')
    home.mkdir(mode=0o700)
    original = home / "original.png"
    original.write_bytes(b"preserve")
    result = invoke(bootstrap)
    assert result.returncode != 0 and "download failed" in result.stderr
    assert original.read_bytes() == b"preserve"
    assert list((home / "bootstrap").iterdir()) == []


def test_missing_gzip_fails_before_creating_home_or_downloading(bootstrap):
    _, home, env, _ = bootstrap
    (Path(env["PATH"]) / "gzip").unlink()
    result = invoke(bootstrap)
    assert result.returncode != 0 and "tool unavailable: gzip" in result.stderr
    assert not home.exists()


@pytest.mark.parametrize("problem", ["permissions", "lock", "python-symlink"])
def test_unsafe_private_directories_and_existing_lock_are_retained(bootstrap, problem):
    _, home, _, _ = bootstrap
    home.mkdir(mode=0o700)
    if problem == "permissions":
        home.chmod(0o755)
        protected = home
    else:
        tools = home / "bootstrap"
        tools.mkdir(mode=0o700)
        protected = tools / (".setup-lock" if problem == "lock" else "python")
        if problem == "lock":
            protected.mkdir()
        else:
            protected.symlink_to(home.parent)
    before = protected.lstat()
    assert invoke(bootstrap).returncode != 0
    assert protected.lstat().st_mode == before.st_mode
    assert protected.lstat().st_ino == before.st_ino


@pytest.mark.parametrize(
    ("system_directory", "root_variable"), [("System32", "SYSTEMROOT"), ("Sysnative", "SystemRoot")]
)
def test_git_bash_delegates_to_native_powershell_before_posix_checks(
    bootstrap, system_directory, root_variable
):
    script, home, env, _ = bootstrap
    script.write_text(
        script.read_text().replace("echo Darwin" if MAC else "echo Linux", "echo MINGW64_NT")
    )
    tools = Path(env["PATH"])
    cygpath = tools / "cygpath"
    cygpath.write_text('#!/bin/sh\nfor last; do :; done\nprintf "%s\\n" "$last"\n')
    cygpath.chmod(0o700)
    # PATH may contain a shim. System32 redirection also matters with 32-bit MSYS.
    poison = tools / "powershell.exe"
    poison.write_text("#!/bin/sh\nexit 91\n")
    poison.chmod(0o700)
    env[root_variable] = str(home.parent / "Windows café")
    env["PSModulePath"] = "incompatible-parent-modules"
    powershell = (
        Path(env[root_variable]) / system_directory / "WindowsPowerShell/v1.0/powershell.exe"
    )
    powershell.parent.mkdir(parents=True)
    powershell.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" "arg-conversion=$MSYS2_ARG_CONV_EXCL" '
        '"module-path=$PSModulePath"\n'
    )
    powershell.chmod(0o700)
    result = invoke(bootstrap)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "RemoteSigned",
        "-File",
        str(script.with_suffix(".ps1")),
        "--home",
        str(home),
        "arg-conversion=*",
        "module-path=" + str(Path(env[root_variable]) / "System32/WindowsPowerShell/v1.0/Modules"),
    ]
    assert not home.exists()
