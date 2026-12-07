import base64
import hashlib
import json
from pathlib import Path

import httpx2 as httpx
from image_helpers import picture
from session_helpers import install_client, response_body, session_call, work

from openai_tools import cli


def test_explicit_session_two_turns_use_saved_context_and_immutable_outputs(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    calls = []

    def handler(request):
        body = json.loads(request.read())
        calls.append(body)
        if body.get("previous_response_id"):
            assert all(item.get("type") != "item_reference" for item in body["input"])
        assert request.url.path == "/v1/responses"
        return httpx.Response(
            200, headers={"x-request-id": f"req-{len(calls)}"}, json=response_body(len(calls))
        )

    install_client(monkeypatch, handler)
    first = session_call(tmp_path, capsys)
    session_id = first["session"]["session_id"]
    state = work(tmp_path, first, capsys)
    assert state["head"] == first["job_id"]
    original = Path(state["turns"][0]["receipt"]["images"][0])
    original_hash = hashlib.sha256(original.read_bytes()).hexdigest()
    second = session_call(tmp_path, capsys, "edit", session_id)
    state = work(tmp_path, second, capsys)
    assert state["head"] == second["job_id"]
    assert calls[0]["model"] == "gpt-6-luna"
    assert calls[0]["tools"][0]["model"] == "gpt-image-2.6-flare"
    assert calls[0]["tools"][0]["action"] == "generate"
    assert calls[0]["tool_choice"] == {"type": "image_generation"}
    assert calls[1]["previous_response_id"] == "resp-1"
    assert calls[1]["tools"][0]["action"] == "edit"
    assert all(item.get("type") != "item_reference" for item in calls[1]["input"])
    assert original_hash == hashlib.sha256(original.read_bytes()).hexdigest()
    assert state["turns"][1]["receipt"]["images"] != [str(original)]
    assert state["turns"][1]["session"]["parent_job_id"] == first["job_id"]
    monkeypatch.delenv("OPENAI_API_KEY")
    history = session_call(tmp_path, capsys, "history", session_id)
    assert len(history["turns"]) == 2
    assert len(calls) == 2


def test_session_prices_model_and_aggregate_tool_usage_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    body = response_body()
    body["usage"]["input_tokens_details"] = {
        "cached_tokens": 50,
        "cache_write_tokens": 0,
        "cache_write_tokens_details": {"ttl_12h_tokens": 0, "ttl_30m_tokens": 0},
    }
    body["tool_usage"] = {
        "image_gen": {
            "input_tokens": 100,
            "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
            "output_tokens": 1000,
            "total_tokens": 1100,
        }
    }
    body["output"][0]["usage"] = body["tool_usage"]["image_gen"]
    install_client(monkeypatch, lambda _: httpx.Response(200, json=body))
    first = session_call(tmp_path, capsys)
    state = work(tmp_path, first, capsys)
    costs = state["turns"][0]["receipt"]["session"]["costs"]
    assert costs["estimated_usd"] == "0.0305755"
    assert costs["components"]["mainline"]["estimated_usd"] == "0.0000155"
    assert costs["components"]["image_tool"]["estimated_usd"] == "0.03056"
    assert state["costs"]["estimated_usd"] == "0.0305755"


def test_ordered_new_references_are_snapshotted_and_pending_turn_blocks_competitor(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    references = [tmp_path / "first.jpg", tmp_path / "second.webp"]
    expected = [picture(fmt="JPEG"), picture(fmt="WEBP")]
    for path, data in zip(references, expected, strict=True):
        path.write_bytes(data)
    job = session_call(
        tmp_path,
        capsys,
        "start",
        None,
        "--image",
        str(references[0]),
        "--image",
        str(references[1]),
    )
    for path in references:
        path.write_bytes(b"changed")
    calls = []

    def handler(request):
        body = json.loads(request.read())
        calls.append(body)
        content = body["input"][0]["content"]
        assert [
            base64.b64decode(item["image_url"].split(",")[1]) for item in content[1:]
        ] == expected
        assert body["tools"][0]["action"] == "edit"
        return httpx.Response(200, json=response_body())

    install_client(monkeypatch, handler)
    session_id = job["session"]["session_id"]
    assert (
        cli.main(
            [
                "sessions",
                "edit",
                session_id,
                "--prompt",
                "change",
                "--jobs-dir",
                str(tmp_path / "jobs"),
            ]
        )
        == 1
    )
    assert "pending" in capsys.readouterr().err
    state = work(tmp_path, job, capsys)
    refs = state["turns"][0]["receipt"]["edit"]["references"]
    assert [ref["number"] for ref in refs] == [1, 2]
    assert [Path(ref["snapshot"]).read_bytes() for ref in refs] == expected
    assert len(calls) == 1


def test_text_only_outcome_retains_raw_usage_without_advancing_head(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body(image=False)))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    assert state["head"] is None
    assert state["pending"] == job["job_id"]
    turn = state["turns"][0]
    assert turn["state"] == "failed"
    assert turn["accounting"]["status"] == "invalid_response"
    assert turn["usage"]["responses"]["usage"]["total_tokens"] == 120
    assert state["costs"]["known_estimated_usd"] == "0.00002"
    assert state["costs"]["unknown_components"] == 1
    assert (tmp_path / "jobs" / job["job_id"] / "response.json").exists()


def test_rejected_turn_requires_explicit_release_and_never_dispatches_on_release(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    first = session_call(tmp_path, capsys)
    state = work(tmp_path, first, capsys)
    session_id = state["session_id"]
    second = session_call(tmp_path, capsys, "edit", session_id)
    install_client(
        monkeypatch,
        lambda _: httpx.Response(
            400,
            headers={"x-request-id": "rejected"},
            json={"error": {"message": "secret rejection", "param": "input", "code": None}},
        ),
    )
    state = work(tmp_path, second, capsys)
    assert state["head"] == first["job_id"]
    assert state["pending"] == second["job_id"]
    monkeypatch.delenv("OPENAI_API_KEY")
    assert (
        cli.main(
            [
                "sessions",
                "release",
                session_id,
                "--job-id",
                second["job_id"],
                "--jobs-dir",
                str(tmp_path / "jobs"),
            ]
        )
        == 0
    )
    released = json.loads(capsys.readouterr().out)
    assert released["pending"] is None
    assert released["head"] == first["job_id"]
    assert len(released["turns"]) == 2
    assert "secret rejection" not in json.dumps(released)


def test_session_manifest_import_is_idempotent_and_does_not_submit(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    body = response_body()
    body["tool_usage"] = {
        "image_gen": {
            "input_tokens": 100,
            "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
            "output_tokens": 1000,
            "total_tokens": 1100,
        }
    }
    install_client(monkeypatch, lambda _: httpx.Response(200, json=body))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    receipt = state["turns"][0]["receipt"]
    args = [
        "accounting",
        "import",
        receipt["manifest"],
        "--accounting-db",
        str(tmp_path / "import.db"),
    ]
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is True
    assert cli.main(args) == 0
    result = json.loads(capsys.readouterr().out)["imports"][0]
    assert result["imported"] is False
    assert result["estimate"]["estimated_usd"] == "0.03058"


def test_resume_recovers_complete_artifacts_after_final_state_failure_without_resubmit(
    tmp_path, monkeypatch, capsys
):
    from openai_tools.jobs.store import JobStore

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response_body())

    install_client(monkeypatch, handler)
    job = session_call(tmp_path, capsys)
    update = JobStore.update

    def fail_completion(self, job_id, **changes):
        if changes.get("state") == "completed":
            raise OSError("full private store")
        return update(self, job_id, **changes)

    monkeypatch.setattr(JobStore, "update", fail_completion)
    state = work(tmp_path, job, capsys)
    assert state["head"] is None
    original = Path(job["output_dir"]) / "001.png"
    original_bytes = original.read_bytes()
    monkeypatch.setattr(JobStore, "update", update)
    monkeypatch.delenv("OPENAI_API_KEY")
    state = session_call(tmp_path, capsys, "resume", state["session_id"])
    assert state["head"] == job["job_id"]
    assert state["pending"] is None
    assert original.read_bytes() == original_bytes
    assert len(calls) == 1


def test_release_cannot_unreserve_a_queued_turn_that_may_still_start(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    job = session_call(tmp_path, capsys)
    assert (
        cli.main(
            [
                "sessions",
                "release",
                job["session"]["session_id"],
                "--job-id",
                job["job_id"],
                "--jobs-dir",
                str(tmp_path / "jobs"),
            ]
        )
        == 1
    )
    assert "pending" in capsys.readouterr().err


def test_raw_evidence_write_failure_keeps_usage_and_independent_output(
    tmp_path, monkeypatch, capsys
):
    import os

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    job = session_call(tmp_path, capsys)
    real_open = os.open

    def fail_response(path, *a, **kw):
        if Path(path).name == "response.json":
            raise OSError("response storage full")
        return real_open(path, *a, **kw)

    monkeypatch.setattr(os, "open", fail_response)
    state = work(tmp_path, job, capsys)
    assert state["head"] == job["job_id"]
    turn = state["turns"][0]
    assert turn["usage"]["responses"]["usage"]["input_tokens"] == 100
    assert turn["receipt"]["session"]["evidence_error"]
    assert Path(turn["receipt"]["images"][0]).read_bytes() == picture()
