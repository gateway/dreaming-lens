"""Real executable/worker boundaries; also run against the separately installed wheel."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from credential_terminal import hidden_setup


@pytest.fixture
def portable(tmp_path):
    mock = tmp_path / "offline transport"
    mock.mkdir()
    shutil.copyfile(
        Path(__file__).with_name("portable_provider_fixture.py"), mock / "sitecustomize.py"
    )
    environment = os.environ.copy()
    for name in (
        "OPENAI_TOOLS_ACCOUNTING_DB",
        "OPENAI_TOOLS_JOBS_DIR",
        "VIRTUAL_ENV",
        "OPENAI_TOOLS_TEST_STORED_KEY",
        "OPENAI_TOOLS_TEST_FORBID_STORAGE",
    ):
        environment.pop(name, None)
    environment.update(
        HOME=str(tmp_path),
        OPENAI_TOOLS_HOME=str(tmp_path / "private café"),
        OPENAI_API_KEY="offline-only-secret",
        OPENAI_TOOLS_OFFLINE_LOG=str(tmp_path / "dispatch.jsonl"),
        PYTHONPATH=str(mock),
    )
    first, second = tmp_path / "first cwd", tmp_path / "second 日本語"
    first.mkdir()
    second.mkdir()
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    executable = str(Path(python).parent / "openai-tools")

    def call(*arguments, cwd=first, key=True, code=0):
        env = environment.copy()
        if not key:
            env.pop("OPENAI_API_KEY", None)
        result = subprocess.run(
            [executable, *map(str, arguments)],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert result.returncode == code, result.stderr
        assert "offline-only-secret" not in result.stdout + result.stderr
        lines = (result.stdout if code == 0 else result.stderr).splitlines()
        return json.loads(lines[-1]) if lines else {}

    return call, environment, first, second


def test_real_terminal_hides_setup_input(portable):
    call, environment, first, second = portable
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    executable = Path(python).parent / "openai-tools"
    code, transcript = hidden_setup(
        executable, environment, "onboarding-sentinel-terminal", cwd=first
    )
    assert code == 0
    assert json.loads(transcript.splitlines()[-1])["stored_key"] == "present"
    assert "UNENCRYPTED" in transcript and "running as your user" in transcript


def test_file_key_reaches_detached_worker_and_keyless_recovery(portable, tmp_path):
    call, environment, first, second = portable
    environment.pop("OPENAI_API_KEY")
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    sentinel = "synthetic-file-worker-key"
    code, _ = hidden_setup(Path(python).parent / "openai-tools", environment, sentinel, cwd=first)
    assert code == 0
    assert call("keys", "status")["storage"] == "file"
    job = call(
        "jobs", "submit", "generate", "--prompt", "offline", "--output-dir", tmp_path / "jobs"
    )
    call("keys", "remove")
    environment["OPENAI_TOOLS_TEST_FORBID_STORAGE"] = "1"
    call("doctor", key=False)
    call("jobs", "watch", job["job_id"], cwd=second, key=False)
    assert call("jobs", "results", job["job_id"], key=False)["state"] == "completed"
    call("jobs", "worker", job["job_id"], key=False)
    records = Path(environment["OPENAI_TOOLS_OFFLINE_LOG"]).read_text().splitlines()
    assert len(records) == 1
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert sentinel.encode() not in path.read_bytes()


def test_stored_key_reaches_real_worker_without_storage_access_or_persisting_key(
    portable, tmp_path
):
    call, environment, first, second = portable
    sentinel = "onboarding-sentinel-worker"
    environment.pop("OPENAI_API_KEY")
    environment["OPENAI_TOOLS_TEST_STORED_KEY"] = sentinel
    call("keys", "select", "keychain")
    assert call("keys", "status")["stored_key"] == "present"
    assert call("doctor")["stored_key"] == "not_checked"
    foreground = call(
        "image", "generate", "--prompt", "offline", "--output-dir", tmp_path / "foreground"
    )
    assert Path(foreground["images"][0]).is_file()
    job = call(
        "jobs", "submit", "generate", "--prompt", "offline", "--output-dir", tmp_path / "jobs"
    )
    environment.pop("OPENAI_TOOLS_TEST_STORED_KEY")
    environment["OPENAI_TOOLS_TEST_FORBID_STORAGE"] = "1"
    call("jobs", "watch", job["job_id"], cwd=second, key=False)
    assert call("jobs", "results", job["job_id"], key=False)["state"] == "completed"
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert sentinel.encode() not in path.read_bytes()


def test_executable_foreground_artifacts_and_keyless_inspection(portable, tmp_path):
    call, environment, first, second = portable
    outputs = tmp_path / "original artwork 日本語"
    args = ("--prompt", "private fixture prompt", "--output-dir", outputs)
    assert call("image", "generate", *args, "--dry-run", key=False)["status"] == "dry_run"
    assert not outputs.exists()
    assert not Path(environment["OPENAI_TOOLS_HOME"]).exists()
    original = call("image", "generate", *args)
    artifact = Path(original["images"][0])
    before = artifact.read_bytes()
    edited = call("image", "edit", *args, "--image", artifact, cwd=second)
    assert Path(edited["images"][0]).read_bytes() == before
    assert artifact.read_bytes() == before
    assert edited["manifest"] != original["manifest"]
    snapshot = Path(edited["edit"]["references"][0]["snapshot"])
    assert snapshot.is_relative_to(Path(environment["OPENAI_TOOLS_HOME"]))
    assert snapshot.read_bytes() == before
    assert snapshot.stat().st_mode & 0o077 == 0
    for directory in outputs.iterdir():
        assert {path.name for path in directory.iterdir()} == {
            "001.png",
            "manifest.json",
            "recovery.json",
        }
        assert "private fixture prompt" not in (directory / "manifest.json").read_text()
    call(
        "image", "inspect", artifact, "--output-dir", tmp_path / "inspection", cwd=second, key=False
    )
    report = call("accounting", "status", cwd=second, key=False)
    assert report["totals"]["runs"] == 2
    assert not (first / ".openai-tools").exists()
    assert not (second / ".openai-tools").exists()


def test_real_background_worker_reattach_session_resume_and_no_replay(portable, tmp_path):
    call, environment, first, second = portable
    environment["OPENAI_TOOLS_TEST_FORBID_STORAGE"] = "1"
    outputs = tmp_path / "originals"
    job = call("jobs", "submit", "generate", "--prompt", "offline", "--output-dir", outputs)
    call("jobs", "watch", job["job_id"], cwd=second, key=False)
    result = call("jobs", "results", job["job_id"], cwd=second, key=False)
    assert result["state"] == "completed"
    call("jobs", "worker", job["job_id"], cwd=second, key=False)
    session = call("sessions", "start", "--prompt", "private session", "--output-dir", outputs)
    call("jobs", "watch", session["job_id"], cwd=second, key=False)
    session_id = session["session"]["session_id"]
    resumed = call("sessions", "resume", session_id, cwd=second, key=False)
    assert resumed["head"] == session["job_id"]
    edit = call("sessions", "edit", session_id, "--prompt", "change the light", cwd=second)
    call("jobs", "watch", edit["job_id"], cwd=first, key=False)
    history = call("sessions", "history", session_id, cwd=first, key=False)
    assert history["head"] == edit["job_id"]
    assert len(history["turns"]) == 2
    assert call("sessions", "resume", session_id, cwd=first, key=False)["head"] == edit["job_id"]
    calls = [
        json.loads(line)
        for line in Path(environment["OPENAI_TOOLS_OFFLINE_LOG"]).read_text().splitlines()
    ]
    assert len(calls) == 3
    assert calls[2]["body"]["previous_response_id"] == "resp-1"
    assert all(
        Path(row["executable"]) == Path(os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable))
        for row in calls
    )
    assert calls[0]["cwd"] == str(first)
    if os.environ.get("OPENAI_TOOLS_EXPECT_INSTALLED"):
        checkout = Path(__file__).resolve().parents[1]
        installed = Path(os.environ["OPENAI_TOOLS_TEST_PYTHON"]).parent.parent
        assert all(Path(row["package"]).is_relative_to(installed) for row in calls)
        assert all(not Path(row["package"]).is_relative_to(checkout / "src") for row in calls)
    assert call("accounting", "status", cwd=second, key=False)["totals"]["runs"] == 3
    assert not (second / ".openai-tools").exists()
    for path in Path(environment["OPENAI_TOOLS_HOME"]).rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0
            assert b"offline-only-secret" not in path.read_bytes()


def test_missing_credentials_permissions_and_collisions_do_not_dispatch(portable, tmp_path):
    call, environment, first, second = portable
    (first / ".env").write_text("OPENAI_API_KEY=must-not-auto-load\n")
    output = tmp_path / "output"
    error = call(
        "jobs",
        "submit",
        "generate",
        "--prompt",
        "private",
        "--output-dir",
        output,
        key=False,
        code=1,
    )
    assert "OPENAI_API_KEY" in error["message"]
    assert not output.exists()
    assert not Path(environment["OPENAI_TOOLS_HOME"]).exists()
    output.write_text("existing original")
    call("image", "generate", "--prompt", "private", "--output-dir", output, code=1)
    assert output.read_text() == "existing original"
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    try:
        call("image", "generate", "--prompt", "private", "--output-dir", locked / "child", code=1)
        call("doctor", "--jobs-dir", locked / "jobs", code=1)
    finally:
        locked.chmod(0o700)
    assert not Path(environment["OPENAI_TOOLS_OFFLINE_LOG"]).exists()


def test_absolute_environment_overrides_reuse_existing_project_history(portable, tmp_path):
    call, environment, first, second = portable
    legacy = first / ".openai-tools"
    environment.pop("OPENAI_TOOLS_HOME")
    environment["OPENAI_TOOLS_ACCOUNTING_DB"] = str(legacy / "accounting.sqlite3")
    environment["OPENAI_TOOLS_JOBS_DIR"] = str(legacy / "jobs")
    job = call(
        "jobs", "submit", "generate", "--prompt", "legacy", "--output-dir", tmp_path / "originals"
    )
    call("jobs", "watch", job["job_id"], cwd=second, key=False)
    original = call("accounting", "status", cwd=first, key=False)
    # Opting into a home does not override individually configured existing locations.
    environment["OPENAI_TOOLS_HOME"] = str(tmp_path / "new home")
    assert call("jobs", "status", job["job_id"], cwd=second, key=False)["state"] == "completed"
    repeated = call("accounting", "status", cwd=second, key=False)
    assert repeated["records"] == original["records"]
    assert repeated["totals"]["runs"] == 1
    assert not (tmp_path / "new home").exists()
    assert not (second / ".openai-tools").exists()


def test_installed_python_help_version_and_doctor_do_not_allocate_state(portable):
    call, environment, first, second = portable
    python = os.environ.get("OPENAI_TOOLS_TEST_PYTHON", sys.executable)
    command = str(Path(python).parent / "openai-tools")
    for argument in ("--version", "--help"):
        result = subprocess.run(
            [command, argument],
            env=environment,
            cwd=second,
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        assert "dreaming-lens" in result.stdout
    assert call("doctor", key=False)["api_key_configured"] is False
    result = subprocess.run(
        [python],
        input=(
            "from openai_tools import ImageClient; "
            "client = ImageClient(api_key='explicit-offline'); "
            "result = client.generate('offline Python API'); client.close(); "
            "assert result.images[0].startswith(b'\\x89PNG'); print(result.request_id)"
        ),
        env=environment,
        cwd=second,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.strip() == "req-offline"
    assert not Path(environment["OPENAI_TOOLS_HOME"]).exists()
