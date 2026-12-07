"""Stream previews in the existing durable CLI job flow."""

import json
from pathlib import Path

import httpx2 as httpx
from image_helpers import metered_response, picture
from job_helpers import inspect, submit
from stream_helpers import event, stream_response

from openai_tools import ImageClient, cli


def test_job_retains_incomplete_preview_and_delivers_only_final_artifact(
    tmp_path, monkeypatch, capsys
):
    root, job, _ = submit(tmp_path, monkeypatch, capsys, "--partial-images", "2")
    requests = []

    def handler(request):
        requests.append(request)
        return stream_response(
            event("partial_image", partial_image_index=0),
            event("completed", usage=metered_response(request).json()["usage"]),
        )

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    location = [job["job_id"], "--jobs-dir", str(root)]
    assert cli.main(["jobs", "worker", *location]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "completed"
    preview = result["previews"][0]
    assert preview["incomplete"] is True
    assert Path(preview["path"]).read_bytes() == picture()
    assert "incomplete" in Path(preview["path"]).name
    receipt = result["receipt"]
    assert receipt["usage"]["total_tokens"] == 1100
    assert receipt["accounting"]["run_id"] == job["run_id"]
    assert receipt["accounting"]["usage"] == receipt["usage"]
    assert receipt["accounting"]["estimate"]["estimated_usd"] is None
    assert len(receipt["images"]) == 1
    assert preview["path"] not in receipt["images"]
    assert Path(receipt["images"][0]).read_bytes() == picture()
    monkeypatch.delenv("OPENAI_API_KEY")
    assert cli.main(["jobs", "watch", *location]) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    previews = [row for row in events if row.get("message", "").startswith("Incomplete")]
    assert len(previews) == 1
    assert previews[0]["state"] == "running"
    assert cli.main(["jobs", "watch", *location, "--after", str(events[-1]["sequence"])]) == 0
    assert capsys.readouterr().out == ""
    assert cli.main(["jobs", "worker", *location]) == 0
    assert len(requests) == 1
    assert cli.main(["accounting", "import", receipt["manifest"]]) == 0
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is False
    assert cli.main(["accounting", "status"]) == 0
    assert len(json.loads(capsys.readouterr().out)["records"]) == 1


def test_premature_stream_retains_preview_without_final_or_replay(tmp_path, monkeypatch, capsys):
    root, job, _ = submit(tmp_path, monkeypatch, capsys, "--partial-images", "1")
    calls = []

    def handler(request):
        calls.append(request)
        return stream_response(event("partial_image", partial_image_index=0))

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    location = [job["job_id"], "--jobs-dir", str(root)]
    assert cli.main(["jobs", "worker", *location]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "unknown_outcome"
    assert result["request_id"] == "req-stream"
    assert result["accounting"]["estimate"]["estimated_usd"] is None
    assert Path(result["previews"][0]["path"]).read_bytes() == picture()
    assert not (Path(result["output_dir"]) / "001.png").exists()
    assert "receipt" not in result
    assert cli.main(["jobs", "worker", *location]) == 0
    assert len(calls) == 1
    assert cli.main(["accounting", "status"]) == 0
    ledger = json.loads(capsys.readouterr().out)
    assert len(ledger["records"]) == 1
    assert ledger["totals"]["unknown_runs"] == 1


def test_cancelling_stream_retains_preview_and_reconnect_does_not_replay(
    tmp_path, monkeypatch, capsys
):
    from test_jobs import start_worker, wait_for

    root, job, _ = submit(tmp_path, monkeypatch, capsys, "--partial-images", "1")
    process = start_worker(root, job["job_id"], "streaming")
    try:
        path = Path(job["output_dir"]) / "preview-incomplete-0.png"
        wait_for(path.exists)
        location = [job["job_id"], "--jobs-dir", str(root)]
        assert cli.main(["jobs", "cancel", *location]) == 0
        capsys.readouterr()
        assert process.wait(timeout=8) == 0
        result = inspect(root, job, capsys)
        assert result["state"] == "unknown_outcome"
        assert result["cancel_requested"] is True
        assert path.read_bytes() == picture()
        assert result["previews"][0]["incomplete"] is True
        assert result["accounting"]["estimate"]["estimated_usd"] is None
        assert not (Path(job["output_dir"]) / "manifest.json").exists()
        assert start_worker(root, job["job_id"], "streaming").wait(timeout=8) == 0
        assert (root / "dispatch.txt").read_text() == "request\n"
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=8)


def test_synchronous_stream_cli_retains_previews_but_prints_one_final_receipt(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline",
            http_client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda r: stream_response(
                        event("partial_image", partial_image_index=0), event("completed")
                    )
                )
            ),
            **kw,
        ),
    )
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "draw",
                "--partial-images",
                "1",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 0
    )
    receipt = json.loads(capsys.readouterr().out)
    assert len(receipt["images"]) == 1
    assert receipt["previews"][0]["incomplete"] is True
    assert Path(receipt["previews"][0]["path"]).read_bytes() == picture()
