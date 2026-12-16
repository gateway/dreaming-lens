import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import picture
from session_helpers import install_client, response_body, session_call, work

from openai_tools import cli
from openai_tools.accounting import AccountingStore
from openai_tools.images.conversation import SessionContext
from openai_tools.images.requests import ImageRequest
from openai_tools.jobs.service import submit
from openai_tools.jobs.store import JobStore


@pytest.fixture(autouse=True)
def session_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)


@pytest.mark.parametrize(
    "outcome", ["timeout", "expired", "invalid_json", "invalid_image", "no_id"]
)
def test_failed_turn_preserves_head_and_never_replays(tmp_path, monkeypatch, capsys, outcome):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    first = session_call(tmp_path, capsys)
    work(tmp_path, first, capsys)
    session_id = first["session"]["session_id"]
    second = session_call(tmp_path, capsys, "edit", session_id)
    calls = []

    def handler(request):
        calls.append(request)
        if outcome == "timeout":
            raise httpx.ReadTimeout("secret timeout")
        if outcome == "expired":
            return httpx.Response(
                404,
                headers={"x-request-id": "expired"},
                json={
                    "error": {
                        "param": "previous_response_id",
                        "code": "previous_response_not_found",
                        "message": "secret expired",
                    }
                },
            )
        if outcome == "invalid_json":
            return httpx.Response(200, text="secret invalid")
        body = response_body(2)
        if outcome == "invalid_image":
            body["output"][0]["result"] = "bad image"
        else:
            body["output"][0].pop("id")
        return httpx.Response(200, json=body)

    install_client(monkeypatch, handler)
    state = work(tmp_path, second, capsys)
    assert state["head"] == first["job_id"]
    assert state["pending"] == second["job_id"]
    assert state["turns"][1]["state"] in ("failed", "unknown_outcome")
    worker = ["jobs", "worker", second["job_id"], "--jobs-dir", str(tmp_path / "jobs")]
    assert cli.main(worker) == 0
    monkeypatch.delenv("OPENAI_API_KEY")
    session_call(tmp_path, capsys, "resume", session_id)
    assert len(calls) == 1
    assert "secret" not in json.dumps(state)
    if outcome == "expired":
        assert "expired" in state["turns"][1]["message"]
    if outcome == "timeout":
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
            == 1
        )
        capsys.readouterr()


def test_concurrent_submissions_reserve_one_head_and_keep_sessions_isolated(
    tmp_path, monkeypatch, capsys
):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    first = session_call(tmp_path, capsys)
    work(tmp_path, first, capsys)
    other = session_call(tmp_path, capsys)
    store = JobStore(tmp_path / "jobs")
    parent = store.read(first["job_id"])
    saved = ImageRequest.load(store.directory(first["job_id"]), parent["fingerprint"])
    context = SessionContext(
        first["session"]["session_id"],
        parent_job_id=first["job_id"],
        previous_response_id="resp-1",
        previous_image_id="ig-1",
    )
    request = ImageRequest("Make the moon turquoise", saved.options, "edit", session=context)

    def compete(_):
        try:
            return submit(
                request,
                jobs_dir=store.root,
                output_dir=tmp_path / "outputs",
                accounting_db=tmp_path / "default-ledger.sqlite3",
            )
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(compete, range(2)))
    assert sum(isinstance(result, dict) for result in results) == 1
    assert "conflict" in next(result for result in results if isinstance(result, str))
    state = session_call(tmp_path, capsys, "show", context.session_id)
    assert len(state["turns"]) == 2
    other_state = session_call(tmp_path, capsys, "show", other["session"]["session_id"])
    assert len(other_state["turns"]) == 1
    records = AccountingStore(tmp_path / "default-ledger.sqlite3").status()["records"]
    assert sum(record["status"] == "not_dispatched" for record in records) == 1


def test_changed_saved_head_is_rejected_before_a_new_paid_turn(tmp_path, monkeypatch, capsys):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    Path(state["turns"][0]["receipt"]["images"][0]).write_bytes(b"changed original")
    assert (
        cli.main(
            [
                "sessions",
                "edit",
                state["session_id"],
                "--prompt",
                "Change",
                "--jobs-dir",
                str(tmp_path / "jobs"),
            ]
        )
        == 1
    )
    assert "changed" in capsys.readouterr().err


def test_library_cannot_continue_a_head_with_unrelated_remote_context(
    tmp_path, monkeypatch, capsys
):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    first = session_call(tmp_path, capsys)
    work(tmp_path, first, capsys)
    store = JobStore(tmp_path / "jobs")
    parent = store.read(first["job_id"])
    saved = ImageRequest.load(store.directory(first["job_id"]), parent["fingerprint"])
    context = SessionContext(
        first["session"]["session_id"],
        parent_job_id=first["job_id"],
        previous_response_id="unrelated-response",
        previous_image_id="ig-1",
    )
    with pytest.raises(ValueError, match="context"):
        submit(
            ImageRequest("Edit", saved.options, "edit", session=context),
            jobs_dir=store.root,
            output_dir=tmp_path / "outputs",
            accounting_db=tmp_path / "default-ledger.sqlite3",
        )


@pytest.mark.parametrize(
    "arguments",
    [
        ["--conversation-model", "gpt-6.2-astra"],
        ["--model", "gpt-image-2.5-sunburst"],
        ["--format", "gif"],
        ["--format", "svg"],
        ["--size", "2048x2048"],
    ],
)
def test_unverified_session_controls_fail_keyless_before_job_allocation(
    tmp_path, capsys, arguments
):
    assert (
        cli.main(
            [
                "sessions",
                "start",
                "--prompt",
                "Illustrated observatory",
                "--output-dir",
                str(tmp_path / "outputs"),
                "--jobs-dir",
                str(tmp_path / "jobs"),
                "--dry-run",
                *arguments,
            ]
        )
        == 1
    )
    capsys.readouterr()
    assert not (tmp_path / "jobs").exists()


@pytest.mark.parametrize("case", ["missing_mainline", "missing_tool", "cache_writes", "bad_cache"])
def test_partial_usage_has_known_subtotal_and_explicit_unknown_parts(
    tmp_path, monkeypatch, capsys, case
):
    body = response_body()
    body["tool_usage"] = {
        "image_gen": {
            "input_tokens": 100,
            "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
            "output_tokens": 1000,
            "total_tokens": 1100,
        }
    }
    if case == "missing_mainline":
        body["usage"] = None
    elif case == "missing_tool":
        body["tool_usage"] = None
    elif case == "cache_writes":
        body["usage"]["input_tokens_details"]["cache_write_tokens"] = 25
    else:
        body["usage"]["input_tokens_details"]["cached_tokens"] = 200
    install_client(monkeypatch, lambda _: httpx.Response(200, json=body))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    costs = state["turns"][0]["costs"]
    assert costs["estimated_usd"] is None
    assert costs["unknown_components"] == 1
    assert costs["known_estimated_usd"] == ("0.00002" if case == "missing_tool" else "0.03056")


def test_missing_original_ledger_is_not_recreated_for_a_continuation(tmp_path, monkeypatch, capsys):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    ledger = tmp_path / "default-ledger.sqlite3"
    ledger.rename(tmp_path / "preserved-ledger.sqlite3")
    assert (
        cli.main(
            [
                "sessions",
                "edit",
                state["session_id"],
                "--prompt",
                "Change",
                "--jobs-dir",
                str(tmp_path / "jobs"),
            ]
        )
        == 1
    )
    assert "ledger" in capsys.readouterr().err
    assert not ledger.exists()


def test_resume_reports_earlier_raw_gap_and_recovers_later_intact_pending_turn(
    tmp_path, monkeypatch, capsys
):
    import os

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=response_body(len(calls)))

    install_client(monkeypatch, handler)
    first = session_call(tmp_path, capsys)
    real_open = os.open

    def fail_first_response(path, *a, **kw):
        if Path(path).name == "response.json":
            raise OSError("raw response storage full")
        return real_open(path, *a, **kw)

    monkeypatch.setattr(os, "open", fail_first_response)
    state = work(tmp_path, first, capsys)
    assert state["head"] == first["job_id"]
    monkeypatch.setattr(os, "open", real_open)
    second = session_call(tmp_path, capsys, "edit", state["session_id"])
    update = JobStore.update

    def lose_final_state(self, job_id, **changes):
        if changes.get("state") == "completed":
            raise OSError("final job update failed")
        return update(self, job_id, **changes)

    monkeypatch.setattr(JobStore, "update", lose_final_state)
    state = work(tmp_path, second, capsys)
    assert state["pending"] == second["job_id"]
    monkeypatch.setattr(JobStore, "update", update)
    monkeypatch.delenv("OPENAI_API_KEY")
    state = session_call(tmp_path, capsys, "resume", state["session_id"])
    assert state["head"] == second["job_id"]
    assert state["pending"] is None
    assert state["recovery_status"] == "partial"
    assert state["recovery_warnings"][0]["job_id"] == first["job_id"]
    assert len(calls) == 2


@pytest.mark.parametrize("stop", ["cancel", "launch_failure"])
def test_undispatched_turn_is_zero_session_consumption_but_retains_history(
    tmp_path, monkeypatch, capsys, stop
):
    if stop == "launch_failure":

        def fail_launch(*a, **kw):
            raise OSError("launch failed")

        monkeypatch.setattr("subprocess.Popen", fail_launch)
    job = session_call(tmp_path, capsys)
    if stop == "cancel":
        assert (
            cli.main(["jobs", "cancel", job["job_id"], "--jobs-dir", str(tmp_path / "jobs")]) == 0
        )
        capsys.readouterr()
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
        == 0
    )
    state = json.loads(capsys.readouterr().out)
    assert len(state["turns"]) == 1
    assert state["turns"][0]["accounting"]["status"] == "not_dispatched"
    assert state["costs"]["unknown_components"] == 0
    assert state["costs"]["estimated_usd"] == "0"
    assert state["turns"][0]["costs"]["estimated_usd"] == "0"


def test_session_original_can_be_a_hashed_one_off_lineage_parent(tmp_path, monkeypatch, capsys):
    install_client(monkeypatch, lambda _: httpx.Response(200, json=response_body()))
    job = session_call(tmp_path, capsys)
    state = work(tmp_path, job, capsys)
    receipt = state["turns"][0]["receipt"]
    original = Path(receipt["images"][0]).read_bytes()
    arguments = [
        "image",
        "edit",
        "--prompt",
        "Change only the lantern",
        "--image",
        receipt["images"][0],
        "--parent-manifest",
        receipt["manifest"],
        "--output-dir",
        str(tmp_path / "one-off"),
        "--dry-run",
    ]
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(arguments) == 0
    dry = json.loads(capsys.readouterr().out)
    assert dry["edit"]["parent"]["run_id"] == receipt["accounting"]["run_id"]
    assert dry["edit"]["parent"]["reference_numbers"] == [1]
    assert Path(receipt["images"][0]).read_bytes() == original
    Path(receipt["images"][0]).write_bytes(picture(fmt="JPEG"))
    assert cli.main(arguments) == 1
    assert "hash differs" in capsys.readouterr().err
