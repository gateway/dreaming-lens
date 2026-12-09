import json
import subprocess
from pathlib import Path

import httpx2 as httpx
from image_helpers import picture, response
from job_helpers import inspect, submit

from openai_tools import ImageClient, cli

REAL_POPEN = subprocess.Popen


def test_submit_returns_private_job_and_cancel_prevents_dispatch(tmp_path, monkeypatch, capsys):
    root, job, launched = submit(tmp_path, monkeypatch, capsys)
    assert job["state"] == "queued"
    assert job["run_id"]
    assert "sensitive prompt" not in json.dumps(job)
    assert "job-secret" not in repr(launched)
    assert root.stat().st_mode & 0o777 == 0o700
    for path in root.rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0
            assert b"job-secret" not in path.read_bytes()
    assert cli.main(["jobs", "cancel", job["job_id"], "--jobs-dir", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "interrupted"
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    assert cli.main(["jobs", "watch", job["job_id"], "--jobs-dir", str(root)]) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [e["state"] for e in events] == ["queued", "interrupted"]


def test_worker_completion_reattaches_without_repeating_paid_request(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys, "--preset", "final", "--size", "1024x1024")
    calls = []

    def handler(request):
        calls.append(request)
        return response()

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    worker = ["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]
    assert cli.main(worker) == 0
    assert cli.main(worker) == 0
    assert cli.main(["jobs", "results", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "completed"
    assert Path(result["receipt"]["images"][0]).read_bytes() == picture()
    assert result["receipt"]["accounting"]["run_id"] == job["run_id"]
    assert result["receipt"]["requested_dimensions"]["size"] == "1024x1024"
    assert len(calls) == 1
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(["jobs", "watch", job["job_id"], "--jobs-dir", str(root)]) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [e["state"] for e in events] == ["queued", "running", "running", "saving", "completed"]
    assert all("percent" not in e and "sensitive prompt" not in json.dumps(e) for e in events)
    assert (
        cli.main(
            [
                "jobs",
                "watch",
                job["job_id"],
                "--jobs-dir",
                str(root),
                "--after",
                str(events[-1]["sequence"]),
            ]
        )
        == 0
    )
    assert capsys.readouterr().out == ""


def wait_for(predicate):
    import time

    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("worker did not reach expected phase")


def start_worker(root, job_id, mode="request"):
    import os
    import sys

    return REAL_POPEN(
        [
            sys.executable,
            str(Path(__file__).with_name("job_worker_fixture.py")),
            str(root),
            job_id,
            mode,
        ],
        env=os.environ.copy(),
    )


def test_competing_workers_and_crash_never_replay(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    first = start_worker(root, job["job_id"])
    try:
        wait_for(lambda: (root / "dispatch.txt").exists())
        assert inspect(root, job, capsys)["state"] == "running"
        second = start_worker(root, job["job_id"])
        assert second.wait(timeout=8) == 0
        first.kill()
        first.wait(timeout=8)
        recovered = inspect(root, job, capsys)
        assert recovered["state"] == "unknown_outcome"
        assert recovered["accounting"]["run_id"] == job["run_id"]
        assert recovered["accounting"]["status"] == "pending"
        assert start_worker(root, job["job_id"]).wait(timeout=8) == 0
        assert (root / "dispatch.txt").read_text() == "request\n"
    finally:
        if first.poll() is None:
            first.kill()
            first.wait(timeout=8)


def test_cancel_stops_active_local_worker_without_claiming_remote_cancellation(
    tmp_path, monkeypatch, capsys
):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    process = start_worker(root, job["job_id"])
    try:
        wait_for(lambda: (root / "dispatch.txt").exists())
        assert cli.main(["jobs", "cancel", job["job_id"], "--jobs-dir", str(root)]) == 0
        capsys.readouterr()
        assert process.wait(timeout=8) == 0
        result = inspect(root, job, capsys)
        assert result["state"] == "unknown_outcome"
        assert result["cancel_requested"] is True
        assert "charges may continue" in result["message"]
        assert (root / "dispatch.txt").read_text() == "request\n"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=8)


def test_worker_saving_failure_keeps_usage_and_received_files(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret",
            http_client=httpx.Client(transport=httpx.MockTransport(lambda r: response())),
            **kw,
        ),
    )
    original_open = Path.open

    def fail_manifest(path, *args, **kwargs):
        if path.name == "manifest.json":
            raise OSError("disk full job-secret")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_manifest)
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "failed"
    assert result["accounting"]["status"] == "complete"
    assert result["accounting"]["run_id"] == job["run_id"]
    assert result["usage"]["total_tokens"] == 10
    assert (Path(job["output_dir"]) / "001.png").read_bytes() == picture()
    assert "job-secret" not in json.dumps(result)
    assert not (Path(job["output_dir"]) / "manifest.json").exists()


def test_changed_snapshot_is_rejected_without_dispatch(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    snapshot = root / job["job_id"] / "request.json"
    snapshot.chmod(0o600)
    snapshot.write_text('{"prompt":"tampered"}')
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "failed"
    assert result["dispatched"] is False


def test_edit_uses_snapshot_after_original_files_change(tmp_path, monkeypatch, capsys):
    reference = tmp_path / "reference.png"
    reference.write_bytes(picture())
    root, job, _ = submit(
        tmp_path, monkeypatch, capsys, "--image", str(reference), operation="edit"
    )
    reference.write_bytes(b"changed original")
    calls = []

    def handler(request):
        calls.append(request)
        assert picture() in request.read()
        assert b"changed original" not in request.read()
        return response()

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    assert inspect(root, job, capsys)["state"] == "completed"
    assert len(calls) == 1


def test_crash_while_saving_keeps_provider_success_distinct(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    (root / "release").touch()
    assert start_worker(root, job["job_id"], "saving").wait(timeout=8) == 9
    result = inspect(root, job, capsys)
    assert result["state"] == "interrupted"
    assert result["accounting"]["status"] == "complete"
    assert result["usage"]["total_tokens"] == 10
    assert str(Path(job["output_dir"]) / "001.png") in result["retained_files"]
    assert start_worker(root, job["job_id"]).wait(timeout=8) == 0
    assert (root / "dispatch.txt").read_text() == "request\n"


def test_crash_before_dispatch_is_interrupted_not_unknown(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    process = start_worker(root, job["job_id"], "before")
    try:
        wait_for(lambda: (root / "starting.txt").exists())
        process.kill()
        process.wait(timeout=8)
        result = inspect(root, job, capsys)
        assert result["state"] == "interrupted"
        assert result["dispatched"] is False
        assert result["accounting"]["status"] == "not_dispatched"
        assert not (root / "dispatch.txt").exists()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=8)


def test_timeout_keeps_unknown_outcome_and_never_retries(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys, "--timeout", "0.1")
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("secret response")

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    worker = ["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]
    assert cli.main(worker) == 0
    assert cli.main(worker) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "unknown_outcome"
    assert result["accounting"]["status"] == "unknown_outcome"
    assert result["accounting"]["run_id"] == job["run_id"]
    assert len(calls) == 1
    assert "secret response" not in json.dumps(result)


def test_completed_job_cancellation_preserves_success(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    (root / "release").touch()
    assert start_worker(root, job["job_id"]).wait(timeout=8) == 0
    assert cli.main(["jobs", "cancel", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "completed"
    assert result["cancel_requested"] is False


def test_worker_launch_failure_exposes_recoverable_job(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    # This queued fixture remains inspectable even if a worker never starts.
    assert inspect(root, job, capsys)["state"] == "queued"
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: (_ for _ in ()).throw(OSError()))
    assert (
        cli.main(
            [
                "jobs",
                "submit",
                "generate",
                "--prompt",
                "Robot",
                "--output-dir",
                str(tmp_path / "outputs"),
                "--jobs-dir",
                str(root),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "failed"
    assert result["dispatched"] is False
    assert result["accounting"]["status"] == "not_dispatched"
    assert result["run_id"]


def test_state_store_failure_after_response_does_not_discard_paid_output(
    tmp_path, monkeypatch, capsys
):
    import sqlite3

    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret",
            http_client=httpx.Client(transport=httpx.MockTransport(lambda r: response())),
            **kw,
        ),
    )
    original_connect = sqlite3.connect

    class FailingConnection(sqlite3.Connection):
        def execute(self, sql, parameters=(), /):
            if (
                str(root / "jobs.sqlite3") == self.path
                and sql.startswith("UPDATE jobs")
                and '"state": "saving"' in parameters[0]
            ):
                raise sqlite3.OperationalError("job store full")
            return super().execute(sql, parameters)

    def connect(path, **kwargs):
        connection = original_connect(path, factory=FailingConnection, **kwargs)
        connection.path = str(path)
        return connection

    monkeypatch.setattr(sqlite3, "connect", connect)
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert (Path(job["output_dir"]) / "001.png").read_bytes() == picture()
    assert result["state"] == "completed"
    assert result["receipt"]["accounting"]["run_id"] == job["run_id"]


def test_undispatched_cancellation_releases_reservation_from_consumption(
    tmp_path, monkeypatch, capsys
):
    from openai_tools.accounting import AccountingStore

    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    assert cli.main(["jobs", "cancel", job["job_id"], "--jobs-dir", str(root)]) == 0
    cancelled = json.loads(capsys.readouterr().out)
    assert cancelled["accounting"]["status"] == "not_dispatched"
    ledger = AccountingStore(tmp_path / "default-ledger.sqlite3").status()
    assert ledger["totals"]["unknown_runs"] == 0
    assert ledger["totals"]["runs"] == 0
    assert len(ledger["records"]) == 1
    store = AccountingStore(tmp_path / "default-ledger.sqlite3")
    store.observe_balance(
        amount="10", observed_at="2026-11-01T00:00:00Z", expires_at=None, scope="test"
    )
    assert store.status()["balance"]["projected_remaining_usd"] == "10"


def test_status_keeps_job_evidence_when_ledger_is_unavailable(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    ledger = tmp_path / "default-ledger.sqlite3"
    ledger.rename(tmp_path / "saved-ledger.sqlite3")
    result = inspect(root, job, capsys)
    assert result["state"] == "queued"
    assert result["accounting"] is None
    assert result["accounting_inspection_error"]
    assert not ledger.exists()


def test_full_job_database_does_not_block_independent_artifact_saving(
    tmp_path, monkeypatch, capsys
):
    import sqlite3

    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    unavailable = False
    original_connect = sqlite3.connect

    def connect(path, **kwargs):
        if unavailable and Path(path) == root / "jobs.sqlite3":
            raise sqlite3.OperationalError("state store unavailable")
        return original_connect(path, **kwargs)

    def handler(request):
        nonlocal unavailable
        unavailable = True
        return response()

    monkeypatch.setattr(sqlite3, "connect", connect)
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 1
    capsys.readouterr()
    unavailable = False
    result = inspect(root, job, capsys)
    assert result["accounting"]["status"] == "complete"
    destination = Path(job["output_dir"])
    assert (destination / "001.png").read_bytes() == picture()
    assert (
        json.loads((destination / "manifest.json").read_text())["accounting"]["run_id"]
        == job["run_id"]
    )


def test_legacy_terminal_elapsed_survives_later_bookkeeping(tmp_path, monkeypatch, capsys):
    import uuid

    from openai_tools.jobs.store import JobStore

    store = JobStore(tmp_path / "jobs")
    job_id = str(uuid.uuid4())
    store.directory(job_id).mkdir()
    store.create(
        {
            "job_id": job_id,
            "state": "completed",
            "created_at": 100,
            "updated_at": 110,
            "dispatched": True,
            "run_id": "legacy-run",
            "accounting_db": str(tmp_path / "missing-ledger"),
            "output_dir": str(tmp_path),
        }
    )
    monkeypatch.setattr("openai_tools.jobs.store.time.time", lambda: 1000)
    store.update(job_id, message="Local evidence recovered")
    assert cli.main(["jobs", "status", job_id, "--jobs-dir", str(store.root)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["updated_at"] == 1000
    assert result["execution_finished_at"] == 110
    assert result["elapsed_seconds"] == 10
