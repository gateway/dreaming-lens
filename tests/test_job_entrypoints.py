"""Native Windows/POSIX real entrypoint and offline SDK worker acceptance.

python -m pytest tests/test_job_entrypoints.py
Uses temporary user-profile paths, synthetic environment keys and blocked network.
No vault access, installation, provider calls or CI configuration.
"""

import json
from pathlib import Path

import pytest
from entrypoint_helpers import dispatches, queued, wait_for
from entrypoint_helpers import entrypoint as entrypoint


def test_direct_key_check_images_lineage_and_ledger(entrypoint):
    call, _, environment, root, second = entrypoint
    report = call("keys", "check")
    assert report["access_verified"] is True
    assert report["balance"] == "unknown" and report["image_access"] == "unverified"
    original = call("image", "generate", "--prompt", "offline", "--output-dir", root / "art")
    source = Path(original["images"][0])
    before = source.read_bytes()
    edited = call(
        "image",
        "edit",
        "--prompt",
        "change the light",
        "--image",
        source,
        "--parent-manifest",
        original["manifest"],
        "--output-dir",
        root / "art",
        cwd=second,
    )
    assert source.read_bytes() == before
    assert Path(edited["images"][0]).read_bytes() == before
    assert edited["edit"]["parent"]["manifest"] == original["manifest"]
    assert Path(edited["edit"]["references"][0]["snapshot"]).read_bytes() == before
    job = call(
        "jobs",
        "submit",
        "edit",
        "--prompt",
        "change the sky",
        "--image",
        source,
        "--parent-manifest",
        original["manifest"],
        "--output-dir",
        root / "art",
    )
    call("jobs", "watch", job["job_id"], key=False, cwd=second)
    recovered = call("jobs", "results", job["job_id"], key=False, cwd=second)
    receipt = recovered["receipt"]
    assert recovered["state"] == "completed"
    assert recovered["accounting"]["run_id"] == job["run_id"]
    assert receipt["edit"]["parent"]["manifest"] == original["manifest"]
    assert Path(receipt["edit"]["references"][0]["snapshot"]).read_bytes() == before
    assert Path(receipt["images"][0]).read_bytes() == source.read_bytes() == before
    call("jobs", "worker", job["job_id"], key=False)
    comparison = call(
        "image",
        "compare",
        source,
        receipt["images"][0],
        "--output-dir",
        root / "comparison",
        key=False,
        cwd=second,
    )
    assert comparison["status"] == "inspection_ready"
    assert Path(comparison["html"]).is_file()
    assert comparison["images"][0]["sha256"] == comparison["images"][1]["sha256"]
    assert comparison["images"][1]["evidence"]["lineage"]["edit"] == receipt["edit"]
    assert call("accounting", "status", key=False)["totals"]["runs"] == 3
    assert len(dispatches(environment)) == 4
    for path in root.rglob("*"):
        if path.is_file():
            assert b"synthetic-entrypoint-secret" not in path.read_bytes()


def test_detached_worker_survives_submitter_exit_and_new_cwd(entrypoint):
    call, _, environment, root, second = entrypoint
    job = call("jobs", "submit", "generate", "--prompt", "offline", "--output-dir", root / "art")
    call("jobs", "watch", job["job_id"], key=False, cwd=second)
    done = call("jobs", "results", job["job_id"], key=False, cwd=second)
    assert done["state"] == "completed"
    call("jobs", "worker", job["job_id"], key=False)
    assert Path(done["receipt"]["images"][0]).is_file()
    assert done["accounting"]["run_id"] == job["run_id"]
    assert call("jobs", "cancel", job["job_id"], key=False)["state"] == "completed"
    assert len(dispatches(environment)) == 1


def test_competing_claims_dispatch_once_and_release_on_exit(entrypoint):
    call, worker, environment, root, _ = entrypoint
    job = queued(entrypoint)
    first = worker(job, "request")
    wait_for(lambda: (root / "request.ready").exists())
    assert worker(job).wait(timeout=60) == 0
    assert len(dispatches(environment)) == 1
    (root / "release").touch()
    assert first.wait(timeout=60) == 0
    assert call("jobs", "results", job["job_id"], key=False)["state"] == "completed"
    assert worker(job).wait(timeout=60) == 0
    assert len(dispatches(environment)) == 1


@pytest.mark.parametrize(
    "stage,state,ledger",
    [
        ("before", "interrupted", "not_dispatched"),
        ("request", "unknown_outcome", "pending"),
        ("saving", "interrupted", "complete"),
    ],
)
def test_interrupted_worker_recovers_without_replay(entrypoint, stage, state, ledger):
    call, worker, environment, root, _ = entrypoint
    job = queued(entrypoint)
    process = worker(job, stage)
    if stage == "saving":
        assert process.wait(timeout=60) == 9
    else:
        wait_for(lambda: (root / (stage + ".ready")).exists())
        process.kill()
        process.wait(timeout=30)
    result = call("jobs", "status", job["job_id"], key=False)
    assert result["state"] == state
    assert result["accounting"]["status"] == ledger
    assert worker(job).wait(timeout=60) == 0
    assert len(dispatches(environment)) == (0 if stage == "before" else 1)
    if stage == "saving":
        assert (Path(result["output_dir"]) / "001.png").is_file()
        assert (Path(result["output_dir"]) / "recovery.json").is_file()
    if stage == "request":
        assert call("accounting", "status", key=False)["totals"]["estimated_usd"] is None


@pytest.mark.parametrize("stage,state", [("before", "interrupted"), ("request", "unknown_outcome")])
def test_local_cancellation_stops_only_own_worker(entrypoint, stage, state):
    call, worker, environment, root, _ = entrypoint
    job = queued(entrypoint)
    process = worker(job, stage)
    wait_for(lambda: (root / (stage + ".ready")).exists())
    call("jobs", "cancel", job["job_id"], key=False)
    assert process.wait(timeout=60) == 0
    result = call("jobs", "status", job["job_id"], key=False)
    assert result["cancel_requested"] and result["state"] == state
    assert worker(job).wait(timeout=60) == 0
    assert len(dispatches(environment)) == (0 if stage == "before" else 1)


def test_queued_cancellation_never_dispatches_and_releases_ledger(entrypoint):
    call, worker, environment, _, _ = entrypoint
    job = queued(entrypoint)
    assert call("jobs", "cancel", job["job_id"], key=False)["state"] == "interrupted"
    assert worker(job).wait(timeout=60) == 0
    report = call("accounting", "status", key=False)
    assert report["totals"]["runs"] == 0
    assert report["records"][0]["status"] == "not_dispatched"
    assert not dispatches(environment)


def test_concurrent_jobs_share_sqlite_without_lost_usage(entrypoint):
    call, worker, environment, _, _ = entrypoint
    jobs = [queued(entrypoint) for _ in range(3)]
    processes = [worker(job) for job in jobs]
    assert all(process.wait(timeout=90) == 0 for process in processes)
    for job in jobs:
        done = call("jobs", "results", job["job_id"], key=False)
        assert done["state"] == "completed" and done["accounting"]["run_id"] == job["run_id"]
    records = call("accounting", "status", key=False)["records"]
    assert len(records) == len({record["run_id"] for record in records}) == 3
    assert len(dispatches(environment)) == 3


def test_session_reattachment_and_continuation_reuse_saved_lineage(entrypoint):
    call, _, environment, root, second = entrypoint
    job = call("sessions", "start", "--prompt", "offline", "--output-dir", root / "art")
    call("jobs", "watch", job["job_id"], key=False, cwd=second)
    session = job["session"]["session_id"]
    assert call("sessions", "resume", session, key=False)["head"] == job["job_id"]
    edit = call("sessions", "edit", session, "--prompt", "change the light", cwd=second)
    call("jobs", "watch", edit["job_id"], key=False)
    history = call("sessions", "history", session, key=False)
    assert history["head"] == edit["job_id"] and len(history["turns"]) == 2
    call("jobs", "worker", edit["job_id"], key=False)
    calls = dispatches(environment)
    assert len(calls) == 2 and calls[1]["body"]["previous_response_id"] == "resp-1"


def test_offline_file_diagnostic_excludes_messages_and_private_paths(entrypoint):
    call, _, _, root, _ = entrypoint
    call(
        "jobs",
        "submit",
        "generate",
        "--prompt-file",
        root / "private-sentinel.txt",
        "--output-dir",
        root / "art",
        key=False,
        code=1,
    )
    text = (root / "local-file-errors.jsonl").read_text(encoding="ascii")
    report = json.loads(text.splitlines()[-1])
    assert report["module"] == "openai_tools.images.commands"
    assert report["function"] == "read_request" and report["errno"] == 2
    assert set(report) == {
        "module",
        "function",
        "exception",
        "errno",
        "winerror",
        "sqlite_errorcode",
    }
    assert "private-sentinel" not in text and str(root) not in text
    assert "synthetic-entrypoint-secret" not in text
