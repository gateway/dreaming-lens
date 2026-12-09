import json
import os
import subprocess
import sys
import time
from pathlib import Path

from openai_tools import cli

FIXTURE = str(Path(__file__).with_name("session_cli_fixture.py"))


def process_command(*args, key=True):
    environment = os.environ.copy()
    if key:
        environment["OPENAI_API_KEY"] = "offline-key"
    else:
        environment.pop("OPENAI_API_KEY", None)
    return subprocess.run(
        [sys.executable, FIXTURE, *args],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )


def test_full_session_workflow_resumes_in_new_process_then_exits_to_one_off(tmp_path):
    location = ["--jobs-dir", str(tmp_path / "jobs")]
    first = json.loads(
        process_command(
            "sessions",
            "start",
            "--prompt",
            "A cinematic observatory",
            "--output-dir",
            str(tmp_path / "outputs"),
            *location,
        ).stdout
    )
    process_command("jobs", "watch", first["job_id"], *location, key=False)
    state = json.loads(
        process_command(
            "sessions", "show", first["session"]["session_id"], *location, key=False
        ).stdout
    )
    assert state["head"] == first["job_id"]
    second = json.loads(
        process_command(
            "sessions", "edit", state["session_id"], "--prompt", "Change the lantern", *location
        ).stdout
    )
    process_command("jobs", "watch", second["job_id"], *location, key=False)
    before = json.loads(
        process_command("sessions", "history", state["session_id"], *location, key=False).stdout
    )
    resumed = json.loads(
        process_command("sessions", "resume", state["session_id"], *location, key=False).stdout
    )
    assert resumed["head"] == second["job_id"]
    again = json.loads(
        process_command("sessions", "resume", state["session_id"], *location, key=False).stdout
    )
    for original, recovered, repeated in zip(
        before["turns"], resumed["turns"], again["turns"], strict=True
    ):
        assert recovered["elapsed_seconds"] == original["elapsed_seconds"]
        assert repeated["elapsed_seconds"] == original["elapsed_seconds"]
        assert recovered["updated_at"] == original["updated_at"]
        assert repeated["updated_at"] == original["updated_at"]
        assert recovered["receipt"] == original["receipt"]
        assert recovered["accounting"] == original["accounting"]
    calls_path = tmp_path / "jobs" / "dispatch.jsonl"
    calls = [json.loads(line) for line in calls_path.read_text().splitlines()]
    assert len(calls) == 2
    assert calls[1]["previous_response_id"] == "resp-1"
    assert calls[1]["tools"][0]["action"] == "edit"
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "A separate one-off artwork",
                "--output-dir",
                str(tmp_path / "one-off"),
                "--dry-run",
            ]
        )
        == 0
    )
    assert calls_path.read_text().count("previous_response_id") == 1
    for path in (tmp_path / "jobs").rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0 or path.name == "dispatch.jsonl"


def test_killed_session_worker_and_competing_worker_never_replay(tmp_path, monkeypatch):
    root = tmp_path / "jobs"
    monkeypatch.setenv("SESSION_WAIT_FOR_RELEASE", "1")
    location = ["--jobs-dir", str(root)]
    # Start a single explicit turn, keeping its worker in a live mock request.
    first = json.loads(
        process_command(
            "sessions",
            "start",
            "--prompt",
            "An observatory",
            "--output-dir",
            str(tmp_path / "outputs"),
            *location,
        ).stdout
    )
    dispatch = root / "dispatch.jsonl"
    deadline = time.monotonic() + 8
    while not dispatch.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert dispatch.exists()
    process_command("jobs", "worker", first["job_id"], *location)
    # Use jobs cancel to stop the actual worker safely, rather than saving/reusing a PID.
    process_command("jobs", "cancel", first["job_id"], *location, key=False)
    process_command("jobs", "watch", first["job_id"], *location, key=False)
    state = json.loads(
        process_command(
            "sessions", "resume", first["session"]["session_id"], *location, key=False
        ).stdout
    )
    assert state["head"] is None
    assert state["turns"][0]["state"] == "unknown_outcome"
    process_command("jobs", "worker", first["job_id"], *location)
    assert len(dispatch.read_text().splitlines()) == 1
