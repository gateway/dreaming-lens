"""SVG artifacts and accounting through synchronous and durable public CLI flows."""

import hashlib
import json
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import metered_response, response
from job_helpers import inspect, submit
from test_svg import SVG

from openai_tools import ImageClient, ImageOptions, cli
from openai_tools.images.requests import ImageRequest

AUTHOR_USAGE = {
    "model": "unverified-author",
    "input_tokens": 50,
    "output_tokens": 100,
    "reasoning_tokens": 20,
    "total_tokens": 150,
}


def test_svg_legacy_snapshot_without_author_selection_reloads(tmp_path):
    request = ImageRequest("icon", ImageOptions(output_format="svg"))
    request.snapshot(tmp_path)
    path = tmp_path / "request.json"
    legacy = json.loads(path.read_text())
    del legacy["options"]["svg_model"]
    data = json.dumps(legacy).encode()
    path.chmod(0o600)
    path.write_bytes(data)
    loaded = ImageRequest.load(tmp_path, hashlib.sha256(data).hexdigest())
    assert loaded.options.svg_model is None
    assert "svg" not in loaded.options.request_parameters()


@pytest.mark.parametrize("background", [False, True])
@pytest.mark.parametrize("svg_model", [None, "chosen-author"])
def test_svg_cli_delivers_original_and_all_usage_without_replay(
    background, svg_model, tmp_path, monkeypatch, capsys
):
    calls = []
    selection = ["--svg-model", svg_model] if svg_model else []

    def handler(request):
        calls.append(request)
        sent = json.loads(request.content)
        assert sent.get("svg") == ({"model": svg_model} if svg_model else None)
        assert "svg_model" not in sent
        body = response(SVG).json()
        body["usage"] = metered_response(request).json()["usage"]
        body["svg_usage"] = AUTHOR_USAGE
        return httpx.Response(200, json=body, headers={"x-request-id": "req-svg"})

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    if background:
        root, job, _ = submit(tmp_path, monkeypatch, capsys, "--format", "svg", *selection)
        snapshot = json.loads((root / job["job_id"] / "request.json").read_text())
        assert snapshot["options"]["svg_model"] == svg_model
        assert "svg" not in snapshot["options"]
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
                    "icon",
                    "--format",
                    "svg",
                    *selection,
                    "--output-dir",
                    str(tmp_path),
                ]
            )
            == 0
        )
        receipt = json.loads(capsys.readouterr().out)
    assert len(calls) == 1
    original = Path(receipt["images"][0])
    assert original.suffix == ".svg" and original.read_bytes() == SVG
    assert receipt["vector"]["preview_status"] == "unavailable_no_renderer"
    assert receipt["vector"]["media_type"] == "image/svg+xml"
    assert receipt["options"].get("svg") == ({"model": svg_model} if svg_model else None)
    assert receipt["usage"]["svg_usage"] == AUTHOR_USAGE
    assert receipt["usage"]["output_tokens"] == 1000
    assert receipt["accounting"]["usage"] == receipt["usage"]
    assert receipt["accounting"]["estimate"]["estimated_usd"] is None
    assert "Incomplete SVG" in receipt["accounting"]["estimate"]["reason"]
    assert cli.main(["accounting", "import", receipt["manifest"]]) == 0
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is False
    assert cli.main(["accounting", "status"]) == 0
    records = json.loads(capsys.readouterr().out)["records"]
    assert len(records) == 1
    assert records[0]["usage"]["svg_usage"] == AUTHOR_USAGE


def test_svg_usage_survives_artifact_write_failure(tmp_path, monkeypatch, capsys):
    body = response(SVG).json()
    body["svg_usage"] = AUTHOR_USAGE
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

    def fail_svg(path, *args, **kwargs):
        if path.suffix == ".svg":
            raise OSError("private path")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_svg)
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "icon",
                "--format",
                "svg",
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 1
    )
    error = json.loads(capsys.readouterr().err)
    assert error["usage"]["svg_usage"] == AUTHOR_USAGE
    assert error["accounting"]["usage"]["svg_usage"] == AUTHOR_USAGE
    recovery = json.loads((Path(error["run_dir"]) / "recovery.json").read_text())
    assert recovery["usage"]["svg_usage"] == AUTHOR_USAGE
    assert not (Path(error["run_dir"]) / "manifest.json").exists()
    assert "private path" not in error["message"]
