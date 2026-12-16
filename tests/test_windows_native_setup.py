"""Executable Windows 11 x64 tests. All downloads/uv installs use an offline fixture.

Run with: python -m pytest tests/test_windows_native_setup.py
No provider calls, host installation, credentials, or execution-policy changes.
"""

import base64
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="requires native Windows 11 x64")


def invoke(script, environment, *args):
    powershell = Path(environment["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.run(
        [
            str(powershell),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "RemoteSigned",
            "-File",
            str(script),
            *map(str, args),
        ],
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )


def quote_ps(value):
    return "'" + str(value).replace("'", "''") + "'"


@pytest.fixture
def native(tmp_path):
    environment = {
        name: os.environ[name]
        for name in (
            "SYSTEMROOT",
            "USERPROFILE",
            "LOCALAPPDATA",
            "TEMP",
            "TMP",
            "PROCESSOR_ARCHITECTURE",
        )
    }
    environment.update(
        OPENAI_API_KEY="synthetic-forbidden-key", UV_INDEX_URL="synthetic-forbidden-index"
    )
    plugin = tmp_path / "plugin café 日本語"
    scripts = plugin / "skills/setup/scripts"
    scripts.mkdir(parents=True)
    for name in ("setup.py", "setup.ps1", "windows-security.ps1"):
        shutil.copyfile(ROOT / "skills/setup/scripts" / name, scripts / name)
    log = tmp_path / "commands.log"
    source = Path(__file__).with_name("windows_uv_fixture.cs").read_text()
    source = source.replace("__PYTHON__", sys.executable.replace('"', '""'))
    source = source.replace("__LOG__", str(log).replace('"', '""'))
    compiler = tmp_path / "compile.ps1"
    binary = tmp_path / "uv.exe"
    compiler.write_text(
        "$ErrorActionPreference = 'Stop'\nAdd-Type -Language CSharp -OutputType ConsoleApplication "
        + "-OutputAssembly "
        + quote_ps(binary)
        + " -TypeDefinition @'\n"
        + source
        + "\n'@\n",
        encoding="utf-8-sig",
    )
    compiled = invoke(compiler, environment)
    assert compiled.returncode == 0, compiled.stderr
    archive = tmp_path / "official-fixture.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.write(binary, "uv.exe")
        output.writestr("uvw.exe", b"unused")
        output.writestr("uvx.exe", b"unused")
    script = scripts / "setup.ps1"
    text = script.read_text()
    text = text.replace(
        "b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a",
        hashlib.sha256(archive.read_bytes()).hexdigest(),
    ).replace(
        "4a12fcdd93f9502ee58f5919c4492c70ceeff9380990f5a8eb296837afa2defd",
        hashlib.sha256(binary.read_bytes()).hexdigest(),
    )
    start = text.index("                $url =")
    end = text.index("                if ((Get-FileHash -LiteralPath $archive", start)
    # Replace only the external HTTP boundary in a COPY, never a production override.
    text = (
        text[:start]
        + "                [IO.File]::Copy("
        + quote_ps(archive)
        + ", $archive)\n"
        + text[end:]
    )
    script.write_text(text, encoding="utf-8-sig")
    runtime = plugin / "runtime"
    runtime.mkdir()
    wheel = runtime / "openai_tools_images-0.2.0-py3-none-any.whl"
    wheel.write_bytes(b"offline fixture wheel; not installed")
    (runtime / "requirements.txt").write_bytes(b"offline-fixture==1\n")
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in runtime.iterdir()}
    identity = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    (runtime / "manifest.json").write_text(json.dumps({"identity": identity, "files": files}))
    return script, environment, tmp_path / "private café 日本語", archive, log


def installed(native):
    script, environment, home, _, _ = native
    result = invoke(script, environment, "--home", home)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout.splitlines()[-1])
    assert report["status"] == "installed"
    return Path(report["executable"])


def test_native_cold_repeat_launcher_relocation_and_preflight(native, tmp_path):
    script, environment, home, archive, log = native
    launcher = installed(native)
    assert launcher == home / "bin/dreaming-lens.ps1"
    commands = [
        [base64.b64decode(v).decode() for v in line.split("|")]
        for line in log.read_text().splitlines()
    ]
    assert len(commands) == 4 and "--require-hashes" in commands[2]
    state = home / "state"
    state.mkdir()
    original = state / "original.png"
    original.write_bytes(b"preserve")
    archive.unlink()
    assert invoke(script, environment, "--home", home).returncode == 0
    assert len(log.read_text().splitlines()) == 5  # bootstrap run only; completed runtime reused
    shutil.rmtree(script.parents[3])
    safe = dict(environment, OPENAI_TOOLS_HOME=str(state))
    safe.pop("OPENAI_API_KEY")
    for arguments in (
        ("--version",),
        ("--help",),
        ("doctor",),
        (
            "image",
            "generate",
            "--prompt",
            'A "night" café \\',
            "--output-dir",
            str(tmp_path / "art"),
            "--dry-run",
        ),
    ):
        result = invoke(launcher, safe, *arguments)
        assert result.returncode == 0, result.stdout + result.stderr
    assert not (tmp_path / "art").exists() and original.read_bytes() == b"preserve"
    result = invoke(launcher, safe, "keys", "select", "file")
    assert result.returncode == 1 and "Credential Manager" in result.stderr


@pytest.mark.parametrize("problem", ["archive", "cache", "launcher", "requirements", "partial"])
def test_native_corruption_retains_owned_and_user_data(native, problem):
    script, environment, home, archive, _ = native
    if problem == "archive":
        archive.write_bytes(b"corrupt")
    else:
        launcher = installed(native)
        if problem == "cache":
            path = next((home / "bootstrap").glob("uv-*/uv.exe"))
        elif problem == "launcher":
            path = launcher
        elif problem == "requirements":
            path = script.parents[3] / "runtime/requirements.txt"
        else:
            path = next((home / "runtime").glob("*/.ready"))
            path.unlink()
        if problem != "partial":
            path.write_bytes(b"retain modification")
    result = invoke(script, environment, "--home", home)
    assert result.returncode != 0
    if problem != "archive" and problem != "partial":
        assert path.read_bytes() == b"retain modification"
    assert not list((home / "bootstrap").glob(".download-*"))


def test_native_installer_lock_crash_release_and_acl_rejection(native):
    script, environment, home, _, _ = native
    installed(native)
    lock = home / ".setup.lock"
    spec = importlib.util.spec_from_file_location("native_setup", script.with_suffix(".py"))
    setup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(setup)
    with setup.setup_lock(home):
        result = invoke(script, environment, "--home", home)
        assert result.returncode != 0
    assert lock.is_file()
    assert invoke(script, environment, "--home", home).returncode == 0
    changer = home / "unsafe-acl.ps1"
    changer.write_text(
        "$acl = Get-Acl -LiteralPath " + quote_ps(home) + "\n"
        "$sid = New-Object Security.Principal.SecurityIdentifier('S-1-1-0')\n"
        "$rule = New-Object Security.AccessControl.FileSystemAccessRule(\n"
        "$sid, 'ReadAndExecute', 'Allow')\n$acl.AddAccessRule($rule)\n"
        "Set-Acl -LiteralPath " + quote_ps(home) + " -AclObject $acl\n"
    )
    assert invoke(changer, environment).returncode == 0
    assert invoke(script, environment, "--home", home).returncode != 0


def test_native_two_launchers_preserve_caller_environment_after_success_and_failure(native):
    script, environment, home, _, _ = native
    first = installed(native)
    other = home.with_name(home.name + " second")
    assert invoke(script, environment, "--home", other).returncode == 0
    harness = home / "caller.ps1"
    harness.write_text(
        "$ErrorActionPreference = 'Stop'\n"
        "$env:OPENAI_TOOLS_HOME = $null\n"
        + "$one = & "
        + quote_ps(first)
        + " doctor | ConvertFrom-Json\n"
        + "if ($env:OPENAI_TOOLS_HOME) { throw 'caller changed after success' }\n"
        + "$two = & "
        + quote_ps(other / "bin/dreaming-lens.ps1")
        + " doctor | ConvertFrom-Json\n"
        + "if ($env:OPENAI_TOOLS_HOME) { throw 'caller changed by second launcher' }\n"
        + "if ($one.paths.jobs_dir -eq $two.paths.jobs_dir) { throw 'wrong state' }\n"
        + "$env:OPENAI_TOOLS_HOME = "
        + quote_ps(home / "explicit")
        + "\n"
        + "& "
        + quote_ps(first)
        + " keys select file\n"
        + "if ($LASTEXITCODE -ne 1) { throw 'failure not propagated' }\n"
        + "if ($env:OPENAI_TOOLS_HOME -ne "
        + quote_ps(home / "explicit")
        + ") { throw 'caller changed after failure' }\n",
        encoding="utf-8-sig",
    )
    result = invoke(harness, environment)
    assert result.returncode == 0, result.stdout + result.stderr


def test_native_launcher_forwards_literal_arguments_without_shell_evaluation(native):
    _, environment, home, _, log = native
    launcher = installed(native)
    arguments = ["--version", "", 'A "night" café 日本語\\', "a & b | $(whoami)", "trailing\\\\"]
    harness = home / "arguments.ps1"
    harness.write_text(
        "& "
        + quote_ps(launcher)
        + " @("
        + ", ".join(map(quote_ps, arguments))
        + ")\n"
        + "exit $LASTEXITCODE\n",
        encoding="utf-8-sig",
    )
    result = invoke(harness, environment)
    assert result.returncode == 0, result.stdout + result.stderr
    line = Path(str(log) + ".argv").read_text(encoding="utf-8").splitlines()[-1]
    assert [base64.b64decode(value).decode() for value in line.split("|")] == arguments


def test_native_bootstrap_lock_is_released_after_holder_termination(native):
    import time

    script, environment, home, _, _ = native
    installed(native)
    ready = home / "holder-ready"
    child = subprocess.Popen(
        [
            sys.executable,
            "-I",
            "-c",
            'import pathlib,sys,time; lock=open(sys.argv[1], "a+b"); '
            'pathlib.Path(sys.argv[2]).write_bytes(b"ready"); time.sleep(30)',
            str(home / "bootstrap/.setup-lock"),
            str(ready),
        ],
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists()
        assert invoke(script, environment, "--home", home).returncode != 0
    finally:
        child.kill()
        child.wait(timeout=10)
    assert invoke(script, environment, "--home", home).returncode == 0


def test_native_junction_home_fails_without_writing_target(native, tmp_path):
    script, environment, _, _, _ = native
    outside = tmp_path / "outside"
    outside.mkdir()
    alias = tmp_path / "junction"
    cmd = Path(environment["SYSTEMROOT"]) / "System32/cmd.exe"
    result = subprocess.run(
        [str(cmd), "/d", "/c", "mklink", "/J", str(alias), str(outside)],
        env=environment,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    try:
        assert invoke(script, environment, "--home", alias / "lens").returncode != 0
        assert list(outside.iterdir()) == []
    finally:
        alias.rmdir()
