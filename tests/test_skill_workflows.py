"""Agent command sequences through the public CLI, with only dispatch mocked."""

import base64
import hashlib
import json
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import picture, response

from openai_tools import ImageClient, cli


def command(capsys, *args):
    assert cli.main(list(map(str, args))) == 0
    output = capsys.readouterr()
    assert output.err == ""
    return json.loads(output.out) if output.out else None


@pytest.fixture
def workflow(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-secret")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    calls = []

    def install(handler):
        def transport(request):
            calls.append(request)
            return handler(request)

        monkeypatch.setattr(
            cli,
            "ImageClient",
            lambda **kw: ImageClient(
                "offline-secret",
                http_client=httpx.Client(transport=httpx.MockTransport(transport)),
                **kw,
            ),
        )

    def finish(job):
        command(capsys, "jobs", "worker", job["job_id"])
        return command(capsys, "jobs", "results", job["job_id"])

    return install, calls, finish


def test_direct_revision_carries_controls_and_delivers_unchanged_original(
    tmp_path, monkeypatch, capsys, workflow
):
    install, calls, finish = workflow
    original_bytes = picture(mode="RGBA", size=(2160, 3840), fmt="WEBP")
    install(lambda _: response(original_bytes))
    prompt = tmp_path / "private prompt.txt"
    prompt.write_text("An intricate amber conservatory with indigo mechanical orchids.")
    controls = (
        "--model",
        "gpt-image-2.6-sunburst",
        "--aspect",
        "9:16",
        "--resolution",
        "4k",
        "--quality",
        "xhigh",
        "--complexity",
        "low",
        "--format",
        "webp",
        "--background",
        "transparent",
        "--output-compression",
        "91",
    )
    request = ("--prompt-file", prompt, "--output-dir", tmp_path / "originals", *controls)
    doctor = command(capsys, "doctor", "--output-dir", tmp_path / "originals")
    assert not Path(doctor["paths"]["accounting_db"]).exists()
    before = command(capsys, "accounting", "status")
    preflight = command(capsys, "image", "generate", *request, "--dry-run")
    assert preflight["resolved_size"] == "2160x3840"
    assert calls == []
    first = command(capsys, "jobs", "submit", "generate", *request)
    original = finish(first)["receipt"]
    artifact = Path(original["images"][0])
    manifest_before = Path(original["manifest"]).read_bytes()
    prompt.write_text("Only turn the mechanical orchids coral; keep composition and lettering.")
    revision = (*request, "--image", artifact, "--parent-manifest", original["manifest"])
    dry_edit = command(capsys, "image", "edit", *revision, "--dry-run")
    assert dry_edit["options"] == preflight["options"]
    second = command(capsys, "jobs", "submit", "edit", *revision)
    edited = finish(second)["receipt"]
    assert edited["options"] == original["options"] == preflight["options"]
    assert edited["requested_dimensions"] == original["requested_dimensions"]
    assert edited["resolved_size"] == "2160x3840"
    assert edited["actual_dimensions"] == [[2160, 3840]]
    assert edited["edit"]["parent"]["artifact"] == str(artifact)
    monkeypatch.delenv("OPENAI_API_KEY")
    report = command(
        capsys,
        "image",
        "compare",
        artifact,
        edited["images"][0],
        "--output-dir",
        tmp_path / "comparison",
    )
    assert [image["label"] for image in report["images"]] == ["Before", "After"]
    assert (tmp_path / "comparison" / "inspection.json").is_file()
    for saved in (artifact, Path(edited["images"][0])):
        assert saved.read_bytes() == original_bytes
        assert (
            hashlib.sha256(saved.read_bytes()).hexdigest()
            == hashlib.sha256(original_bytes).hexdigest()
        )
    assert Path(original["manifest"]).read_bytes() == manifest_before
    assert prompt.read_text() not in json.dumps(edited)
    command(capsys, "jobs", "status", second["job_id"])
    command(capsys, "jobs", "results", second["job_id"])
    assert command(capsys, "accounting", "status")["totals"]["runs"] == 2
    assert before["totals"]["runs"] == 0
    assert len(calls) == 2
    generation = json.loads(calls[0].read())
    assert generation["output_compression"] == 91
    assert generation["quality"] == "xhigh"
    assert b"gpt-image-2.6-sunburst" in calls[1].read()


@pytest.mark.parametrize("outcome", ["missing_usage", "timeout"])
def test_uncertain_cost_and_timeout_survive_keyless_reattachment_without_replay(
    tmp_path, monkeypatch, capsys, workflow, outcome
):
    install, calls, finish = workflow

    def handler(request):
        if outcome == "timeout":
            raise httpx.ReadTimeout("private provider error")
        return httpx.Response(
            200, json={"created": 1, "data": [{"b64_json": base64.b64encode(picture()).decode()}]}
        )

    install(handler)
    request = ("--prompt", "Private creative request", "--output-dir", tmp_path / "originals")
    command(capsys, "image", "generate", *request, "--dry-run")
    job = command(capsys, "jobs", "submit", "generate", *request)
    result = finish(job)
    monkeypatch.delenv("OPENAI_API_KEY")
    repeated = command(capsys, "jobs", "results", job["job_id"])
    assert repeated["state"] == result["state"]
    assert "Private creative request" not in json.dumps(repeated)
    assert "private provider error" not in json.dumps(repeated)
    ledger = command(capsys, "accounting", "status")
    assert ledger["totals"]["estimated_usd"] is None
    assert ledger["totals"]["unknown_runs"] == 1
    assert ledger["balance"]["authoritative_current_usd"] is None
    if outcome == "timeout":
        assert result["state"] == "unknown_outcome"
    else:
        assert result["state"] == "completed"
        assert result["receipt"]["usage"] is None
        assert Path(result["receipt"]["images"][0]).is_file()
    assert len(calls) == 1
