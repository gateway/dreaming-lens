"""Offline subprocess fixture shared by POSIX and native Windows worker acceptance."""

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from openai_tools.storage import private_directory


def powershell_environment():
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


def wait_detached(root):
    import _winapi

    log = root / "worker-pids.txt"
    if not log.exists():
        return
    for pid in dict.fromkeys(map(int, log.read_text().splitlines())):
        try:
            handle = _winapi.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE only, never terminate.
        except OSError as exc:
            if getattr(exc, "winerror", None) == 87:  # Already exited.
                continue
            raise
        try:
            if _winapi.WaitForSingleObject(handle, 30000) != 0:
                raise TimeoutError("Detached offline fixture worker did not exit; files retained")
        finally:
            _winapi.CloseHandle(handle)


def wait_for(predicate):
    deadline = time.monotonic() + 60
    while not predicate():
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for offline worker evidence")
        time.sleep(0.05)


@pytest.fixture
def entrypoint(tmp_path):
    # Windows runner TEMP may use a short-name alias outside the lexical profile.
    root = (
        Path.home() / ("dreaming-lens-test café 日本語 " + uuid.uuid4().hex)
        if os.name == "nt"
        else tmp_path / "native café 日本語"
    )
    private_directory(root)
    mock = root / "transport"
    mock.mkdir()
    shutil.copyfile(
        Path(__file__).with_name("portable_provider_fixture.py"), mock / "sitecustomize.py"
    )
    environment = {k: v for k, v in os.environ.items() if not k.startswith("OPENAI_")}
    environment.update(
        OPENAI_TOOLS_HOME=str(root / "state"),
        OPENAI_API_KEY="synthetic-entrypoint-secret",
        OPENAI_TOOLS_OFFLINE_LOG=str(root / "dispatch.jsonl"),
        PYTHONPATH=str(mock),
        PYTHONUTF8="1",
    )
    first, second = root / "first cwd", root / "second cwd"
    first.mkdir()
    second.mkdir()
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    processes = []
    executable = Path(python).parent / ("openai-tools.exe" if os.name == "nt" else "openai-tools")

    def call(*arguments, key=True, cwd=first, code=0):
        env = environment.copy()
        if not key:
            env.pop("OPENAI_API_KEY", None)
            env["OPENAI_TOOLS_TEST_FORBID_STORAGE"] = "1"
        result = subprocess.run(
            [str(executable), *map(str, arguments)],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        diagnostic = ""
        if result.returncode != code:
            path = root / "local-file-errors.jsonl"
            if path.is_file():
                diagnostic = "\n" + path.read_text(encoding="ascii")[-2000:]
        assert result.returncode == code, result.stdout + result.stderr + diagnostic
        assert "synthetic-entrypoint-secret" not in result.stdout + result.stderr
        lines = (result.stdout if code == 0 else result.stderr).splitlines()
        return json.loads(lines[-1]) if lines else {}

    def worker(job, stage=None):
        env = environment.copy()
        if stage:
            env["OPENAI_TOOLS_TEST_STAGE"] = stage
        process = subprocess.Popen(
            [python, "-m", "openai_tools.cli", "jobs", "worker", job["job_id"]],
            env=env,
            cwd=second,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        processes.append(process)
        return process

    yield call, worker, environment, root, second
    for process in processes:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=30)
    if os.name == "nt":
        # A failed watch can leave a detached worker holding its cwd/output briefly.
        # Wait for an OS process handle before deleting; persisted PIDs are never killed.
        wait_detached(root)
        shutil.rmtree(root)


def dispatches(environment):
    path = Path(environment["OPENAI_TOOLS_OFFLINE_LOG"])
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def queued(entrypoint):
    call, _, environment, root, _ = entrypoint
    environment["OPENAI_TOOLS_TEST_QUEUE"] = "1"
    return call("jobs", "submit", "generate", "--prompt", "offline", "--output-dir", root / "art")
