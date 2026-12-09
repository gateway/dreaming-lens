import json
from pathlib import Path

import httpx2 as httpx
from image_helpers import picture, response

from openai_tools import ImageClient, cli


def test_dry_run_needs_no_key_network_or_output_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    output = tmp_path / "not-created"
    assert (
        cli.main(
            ["image", "generate", "--prompt", "Robot", "--output-dir", str(output), "--dry-run"]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "dry_run"
    assert not output.exists()


def test_cli_generation_saves_unique_artifacts_and_private_manifest(tmp_path, monkeypatch, capsys):
    requests = []

    def handler(request):
        requests.append(request)
        return response()

    def factory(**kwargs):
        return ImageClient(
            "private-key",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            **kwargs,
        )

    monkeypatch.setattr(cli, "ImageClient", factory)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("private-prompt", encoding="utf-8")
    args = ["image", "generate", "--prompt-file", str(prompt), "--output-dir", str(tmp_path)]
    manifests = []
    for _ in range(2):
        assert cli.main(args) == 0
        result = json.loads(capsys.readouterr().out)
        manifest = Path(result["manifest"])
        manifests.append(manifest)
        assert manifest.is_absolute() and manifest.exists()
        assert Path(result["images"][0]).read_bytes() == picture()
        assert "private-key" not in manifest.read_text()
        assert "private-prompt" not in manifest.read_text()
        assert result["request_id"] == "req-test"
        assert result["schema_version"] == 3
        assert result["resolved_size"] == "1024x1024"
        assert result["actual_dimensions"] == [[1024, 1024]]
        assert result["requested_dimensions"] == {"size": None, "aspect": None, "resolution": None}
    assert manifests[0] != manifests[1]
    assert len(requests) == 2


def test_cli_edit_uses_shared_library(tmp_path, monkeypatch, capsys):
    reference = tmp_path / "ref.png"
    reference.write_bytes(picture())

    def handler(request):
        assert request.url.path == "/v1/images/edits"
        return response()

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs
        ),
    )
    assert (
        cli.main(
            [
                "image",
                "edit",
                "--prompt",
                "Blue",
                "--image",
                str(reference),
                "--output-dir",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["operation"] == "edit"


def test_cli_provider_error_is_safe_and_not_success(tmp_path, monkeypatch, capsys):
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "private-key"}})

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "private-key",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            **kwargs,
        ),
    )
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 1
    streams = capsys.readouterr()
    assert not streams.out
    assert "private-key" not in streams.err
    error = json.loads(streams.err)
    assert error["http_status"] == 401
    assert not list(Path(error["run_dir"]).glob("manifest.json"))


def test_write_failure_reports_directory_without_repeating_request(tmp_path, monkeypatch, capsys):
    calls = []

    def handler(request):
        calls.append(request)
        return response()

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs
        ),
    )
    real_open = Path.open

    def fail_manifest(path, *args, **kwargs):
        if path.name == "manifest.json":
            raise OSError("disk full")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_manifest)
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert (Path(error["run_dir"]) / "001.png").read_bytes() == picture()
    assert len(calls) == 1


def test_dry_run_reports_requested_and_resolved_dimensions(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "Robot",
                "--output-dir",
                str(tmp_path / "missing"),
                "--preset",
                "final",
                "--aspect",
                "16:9",
                "--resolution",
                "1536",
                "--quality",
                "low",
                "--complexity",
                "medium",
                "--format",
                "webp",
                "--output-compression",
                "60",
                "--dry-run",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["options"]["size"] == "1536x864"
    assert payload["options"]["quality"] == "low"
    assert payload["options"]["complexity"] == "medium"
    assert payload["requested_dimensions"] == {"size": None, "aspect": "16:9", "resolution": 1536}
    assert payload["resolved_size"] == "1536x864"
    assert payload["capability_version"] == "2026-12-01"


def test_conflicting_sizes_fail_without_credentials_or_creating_output(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    output = tmp_path / "missing"
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "Robot",
                "--output-dir",
                str(output),
                "--size",
                "1024x1024",
                "--aspect",
                "16:9",
            ]
        )
        == 1
    )
    assert "conflicts with aspect" in json.loads(capsys.readouterr().err)["message"]
    assert not output.exists()


def test_dry_run_resolves_uncommon_aspect_within_area_limit(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    output = tmp_path / "missing"
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt",
                "Robot",
                "--output-dir",
                str(output),
                "--aspect",
                "1001:1000",
                "--resolution",
                "4k",
                "--dry-run",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["requested_dimensions"] == {
        "size": None,
        "aspect": "1001:1000",
        "resolution": "4k",
    }
    assert payload["resolved_size"] == "2880x2880"
    assert payload["options"]["size"] == "2880x2880"
    assert not output.exists()


def test_disk_failure_retains_usage_evidence(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key",
            http_client=httpx.Client(transport=httpx.MockTransport(lambda r: response())),
            **kwargs,
        ),
    )
    original_open = Path.open

    def fail_image(path, *args, **kwargs):
        if path.name == "001.png":
            raise OSError("disk full")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_image)
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 1
    error = json.loads(capsys.readouterr().err)
    evidence = json.loads((Path(error["run_dir"]) / "recovery.json").read_text())
    assert evidence["usage"]["total_tokens"] == 10
    assert evidence["accounting"]["run_id"] == error["accounting"]["run_id"]
    assert evidence["status"] == "saving"
