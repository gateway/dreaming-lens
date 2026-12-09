"""Credential rejection through the actual CLI, SDK and durable worker boundary."""

import json

import httpx2 as httpx
from job_helpers import inspect, submit

from openai_tools import ImageClient, cli


def test_worker_401_is_actionable_safe_and_never_replayed(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys)
    calls = []

    def reject(request):
        calls.append(request)
        assert request.headers["authorization"] == "Bearer job-secret"
        return httpx.Response(
            401,
            headers={"x-request-id": "req_auth_fixture"},
            json={"error": {"message": "private job-secret", "code": "invalid_api_key"}},
        )

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            http_client=httpx.Client(transport=httpx.MockTransport(reject)), **kw
        ),
    )
    worker = ["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]
    assert cli.main(worker) == 0
    assert cli.main(worker) == 0
    result = inspect(root, job, capsys)
    assert len(calls) == 1
    assert result["state"] == "failed"
    assert result["http_status"] == 401
    assert result["request_id"] == "req_auth_fixture"
    assert result["usage"] is None
    assert result["accounting"]["estimate"]["status"] == "unknown"
    assert result["retained_files"] == []
    assert "job-secret" not in json.dumps(result)
    assert "authentication" in result["message"].lower()
    assert "keys check" in result["message"]


def test_stored_key_is_forwarded_in_memory_to_worker_sdk(tmp_path, monkeypatch, capsys):
    from openai_tools import credentials
    from openai_tools.images.options import ImageOptions
    from openai_tools.images.requests import ImageRequest
    from openai_tools.jobs import service

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(credentials, "stored_key", lambda: "stored-fixture-only")
    launched = []
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: launched.append(kw))
    root = tmp_path / "jobs"
    job = service.submit(
        ImageRequest(prompt="fixture", options=ImageOptions(), operation="generate"),
        jobs_dir=root,
        output_dir=tmp_path / "output",
        accounting_db=tmp_path / "ledger.sqlite3",
    )
    assert launched[0]["env"]["OPENAI_API_KEY"] == "stored-fixture-only"
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert b"stored-fixture-only" not in path.read_bytes()
    # Emulate exactly the launched child environment, then forbid another store lookup.
    monkeypatch.setenv("OPENAI_API_KEY", launched[0]["env"]["OPENAI_API_KEY"])
    monkeypatch.setattr(credentials, "stored_key", lambda: (_ for _ in ()).throw(AssertionError()))
    calls = []

    def reject(request):
        assert request.headers["authorization"] == "Bearer stored-fixture-only"
        calls.append(request)
        return httpx.Response(401, json={"error": {"message": "private"}})

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            http_client=httpx.Client(transport=httpx.MockTransport(reject)), **kw
        ),
    )
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    assert len(calls) == 1
    assert inspect(root, job, capsys)["http_status"] == 401
