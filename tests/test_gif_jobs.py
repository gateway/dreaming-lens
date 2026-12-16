"""GIF delivery, immutable references and accounting via public CLI workflows."""

import json
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import metered_response, picture, response
from job_helpers import inspect, submit
from test_gif import animation

from openai_tools import ImageClient, cli


@pytest.mark.parametrize("background", [False, True])
def test_gif_cli_delivers_original_and_metadata_without_replay(
    background, tmp_path, monkeypatch, capsys
):
    data = animation()
    calls = []

    def handler(request):
        calls.append(request)
        body = response(data).json()
        body["usage"] = metered_response(request).json()["usage"]
        return httpx.Response(200, json=body, headers={"x-request-id": "req-gif"})

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    flags = ["--format", "gif", "--frame-count", "2", "--frame-duration-ms", "200"]
    if background:
        root, job, _ = submit(tmp_path, monkeypatch, capsys, *flags)
        location = [job["job_id"], "--jobs-dir", str(root)]
        assert cli.main(["jobs", "worker", *location]) == 0
        result = inspect(root, job, capsys)
        assert result["state"] == "completed"
        receipt = result["receipt"]
        assert cli.main(["jobs", "worker", *location]) == 0
        assert cli.main(["jobs", "results", *location]) == 0
        assert json.loads(capsys.readouterr().out)["receipt"]["images"] == receipt["images"]
    else:
        assert (
            cli.main(
                [
                    "image",
                    "generate",
                    "--prompt",
                    "A looping dot",
                    *flags,
                    "--output-dir",
                    str(tmp_path),
                ]
            )
            == 0
        )
        receipt = json.loads(capsys.readouterr().out)
    assert len(calls) == 1
    original = Path(receipt["images"][0])
    assert original.suffix == ".gif" and original.read_bytes() == data
    assert receipt["animations"][0]["frame_durations_ms"] == [200, 200]
    assert receipt["animations"][0]["duration_ms"] == 400
    assert receipt["actual_dimensions"] == [[32, 32]]
    assert receipt["options"]["size"] == "auto"
    assert receipt["usage"]["output_tokens"] == 1000
    assert receipt["accounting"]["estimate"]["estimated_usd"] == "0.03056"
    assert cli.main(["accounting", "import", receipt["manifest"]]) == 0
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is False
    assert cli.main(["accounting", "status"]) == 0
    assert len(json.loads(capsys.readouterr().out)["records"]) == 1


def test_gif_reference_job_snapshots_inputs_and_preserves_roles(tmp_path, monkeypatch, capsys):
    references = [tmp_path / "color.png", tmp_path / "subject.png"]
    inputs = [picture(size=(32, 48)), picture(size=(48, 32))]
    for path, data in zip(references, inputs, strict=True):
        path.write_bytes(data)
    prompt = "Image 1 supplies color; Image 2 supplies subject. Return to the starting pose."
    flags = [
        "--format",
        "gif",
        "--frame-count",
        "2",
        "--image",
        str(references[0]),
        "--image",
        str(references[1]),
    ]
    root, job, _ = submit(
        tmp_path,
        monkeypatch,
        capsys,
        *flags,
        operation="edit",
        prompt=prompt,
    )
    for path in references:
        path.write_bytes(b"changed after submission")

    def handler(request):
        assert request.content.index(inputs[0]) < request.content.index(inputs[1])
        assert prompt.encode() in request.content
        assert b"changed after submission" not in request.content
        return response(animation())

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "completed"
    receipt = result["receipt"]
    mapping = receipt["edit"]["references"]
    assert [ref["number"] for ref in mapping] == [1, 2]
    assert [ref["source"] for ref in mapping] == [str(path) for path in references]
    assert [Path(ref["snapshot"]).read_bytes() for ref in mapping] == inputs
    assert receipt["animations"][0]["frame_count"] == 2


@pytest.mark.parametrize("operation", [["image", "edit"], ["jobs", "submit", "edit"]])
@pytest.mark.parametrize("overlay", ["--mask", "--markup"])
def test_gif_cli_overlay_rejected_before_creating_state(operation, overlay, tmp_path, capsys):
    destination = tmp_path / "must-not-exist"
    assert (
        cli.main(
            [
                *operation,
                "--prompt",
                "Loop",
                "--format",
                "gif",
                "--image",
                "missing.png",
                overlay,
                "missing-overlay.png",
                "--output-dir",
                str(destination),
            ]
        )
        == 1
    )
    assert "GIF edits do not support mask or markup" in capsys.readouterr().err
    assert not destination.exists()


def test_gif_usage_and_original_metadata_survive_artifact_failure(tmp_path, monkeypatch, capsys):
    body = response(animation()).json()
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline",
            http_client=httpx.Client(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
            ),
            **kw,
        ),
    )
    original_open = Path.open

    def fail_gif(path, *args, **kwargs):
        if path.suffix == ".gif":
            raise OSError("private path")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_gif)
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "Loop",
                "--format",
                "gif",
                "--frame-count",
                "2",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 1
    )
    error = json.loads(capsys.readouterr().err)
    assert error["usage"]["total_tokens"] == 10
    assert error["accounting"]["usage"] == error["usage"]
    recovery = json.loads((Path(error["run_dir"]) / "recovery.json").read_text())
    assert recovery["animations"][0]["frame_durations_ms"] == [200, 200]
    assert not (Path(error["run_dir"]) / "manifest.json").exists()
    assert "private path" not in error["message"]


def test_gif_dry_run_has_explicit_defaults_and_does_not_create_state(tmp_path, capsys):
    output = tmp_path / "missing"
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "Loop",
                "--format",
                "gif",
                "--dry-run",
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["options"]["frame_count"] == 9
    assert result["options"]["frame_duration_ms"] == 200
    assert result["resolved_size"] == "auto"
    assert not output.exists()
