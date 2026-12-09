import json
from pathlib import Path

import pytest

from openai_tools import cli


@pytest.mark.parametrize("schema", [1, 2])
def test_historical_manifest_import_is_idempotent_across_paths(tmp_path, capsys, schema):
    manifest = {
        "schema_version": schema,
        "model": "gpt-image-2.6-flare",
        "operation": "generate",
        "request_id": "req-historical",
        "usage": {
            "input_tokens": 100,
            "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
            "output_tokens": 1000,
            "total_tokens": 1100,
        },
        "images": ["/original/output.png"],
        "prompt": "must not be persisted",
    }
    source, copy = tmp_path / "manifest.json", tmp_path / "copy.json"
    source.write_text(json.dumps(manifest))
    copy.write_text(json.dumps(manifest, indent=2))
    for path, expected in ((source, True), (source, False), (copy, False)):
        assert cli.main(["accounting", "import", str(path)]) == 0
        result = json.loads(capsys.readouterr().out)["imports"][0]
        assert result["imported"] is expected
        assert result["observations_before"] is None
        assert result["observations_after"] is None
    cli.main(["accounting", "status"])
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["runs"] == 1
    assert status["totals"]["estimated_usd"] == "0.03056"
    assert "must not be persisted" not in json.dumps(status)


def test_distinct_manifests_without_request_ids_do_not_collapse_identical_usage(tmp_path, capsys):
    path = tmp_path / "manifest.json"
    for image_path in ("/run-one/image.png", "/run-two/image.png"):
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "model": "unknown-historical-model",
                    "operation": "edit",
                    "usage": {"total_tokens": 10},
                    "images": [image_path],
                }
            )
        )
        assert cli.main(["accounting", "import", str(path)]) == 0
        assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is True
    cli.main(["accounting", "status"])
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["runs"] == 2
    assert status["totals"]["unknown_runs"] == 2
    assert status["totals"]["estimated_usd"] is None


def test_current_manifest_preserves_dated_estimate_and_is_imported_only_once(tmp_path, capsys):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "request_id": "old-pricing-request",
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 1000,
                    "total_tokens": 1100,
                    "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
                },
                "accounting": {
                    "run_id": "historical-run",
                    "estimate": {
                        "estimated_usd": "0.125",
                        "pricing_version": "historic-snapshot",
                        "pricing_date": "2026-10-01",
                    },
                },
            }
        )
    )
    for expected in (True, False):
        assert cli.main(["accounting", "import", str(path)]) == 0
        record = json.loads(capsys.readouterr().out)["imports"][0]
        assert record["imported"] is expected
        assert record["estimate"]["estimated_usd"] == "0.125"
        assert record["estimate"]["pricing_version"] == "historic-snapshot"
    cli.main(["accounting", "status"])
    assert json.loads(capsys.readouterr().out)["totals"]["estimated_usd"] == "0.125"


def test_explicit_manifest_import_recovers_received_usage_after_ledger_write_failure(
    tmp_path,
    monkeypatch,
    capsys,
):
    import httpx2 as httpx
    from image_helpers import metered_response

    from openai_tools import ImageClient

    database = tmp_path / "default-ledger.sqlite3"
    saved = tmp_path / "saved.sqlite3"

    def handler(request):
        database.rename(saved)
        database.mkdir()
        return metered_response(request)

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
            **kwargs,
        ),
    )
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 0
    response = json.loads(capsys.readouterr().out)
    assert response["accounting"]["recorded"] is False
    assert response["accounting"]["estimate"]["estimated_usd"] == "0.03056"
    database.rmdir()
    saved.rename(database)
    assert cli.main(["accounting", "status"]) == 0
    reserved = json.loads(capsys.readouterr().out)["records"][0]
    for expected in (True, False):
        assert cli.main(["accounting", "import", response["manifest"]]) == 0
        record = json.loads(capsys.readouterr().out)["imports"][0]
        assert record["imported"] is expected
        assert record["run_id"] == response["accounting"]["run_id"]
        assert record["finished_at"] == response["accounting"]["finished_at"]
        assert record["observations_before"] == reserved["observations_before"]
    cli.main(["accounting", "status"])
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["runs"] == 1
    assert status["totals"]["unknown_runs"] == 0
    assert status["totals"]["estimated_usd"] == "0.03056"


def test_generated_manifest_import_does_not_double_count_an_existing_local_run(
    tmp_path,
    monkeypatch,
    capsys,
):
    import httpx2 as httpx
    from image_helpers import metered_response

    from openai_tools import ImageClient

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key",
            http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
            **kwargs,
        ),
    )
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 0
    response = json.loads(capsys.readouterr().out)
    assert cli.main(["accounting", "import", response["manifest"]]) == 0
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is False
    cli.main(["accounting", "status"])
    assert json.loads(capsys.readouterr().out)["totals"]["estimated_usd"] == "0.03056"


def test_output_write_failure_keeps_usage_in_ledger_and_stderr(tmp_path, monkeypatch, capsys):
    import httpx2 as httpx
    from image_helpers import metered_response

    from openai_tools import ImageClient

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kwargs: ImageClient(
            "key",
            http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
            **kwargs,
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
    assert error["usage"]["total_tokens"] == 1100
    assert error["accounting"]["estimate"]["estimated_usd"] == "0.03056"
    cli.main(["accounting", "status"])
    assert json.loads(capsys.readouterr().out)["totals"]["estimated_usd"] == "0.03056"


def test_manifest_without_raw_usage_cannot_turn_a_saved_estimate_into_known_consumption(
    tmp_path,
    capsys,
):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": None,
                "accounting": {
                    "run_id": "missing-usage",
                    "estimate": {
                        "estimated_usd": "1.00",
                        "pricing_version": "old",
                        "pricing_date": "2026-10-01",
                    },
                },
            }
        )
    )
    assert cli.main(["accounting", "import", str(path)]) == 0
    record = json.loads(capsys.readouterr().out)["imports"][0]
    assert record["estimate"]["estimated_usd"] is None
    assert record["after"]["unknown_runs"] == 1


@pytest.mark.parametrize(
    "usage",
    [
        {
            "input_tokens": -1,
            "output_tokens": 0,
            "total_tokens": -1,
            "input_tokens_details": {"text_tokens": -1, "image_tokens": 0},
        },
        {
            "input_tokens": 1,
            "output_tokens": 0,
            "total_tokens": 1,
            "input_tokens_details": {"text_tokens": True, "image_tokens": 0},
        },
        {"total_tokens": 100},
    ],
)
def test_saved_zero_estimate_cannot_make_malformed_usage_known(tmp_path, capsys, usage):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": usage,
                "accounting": {
                    "estimate": {
                        "estimated_usd": "0",
                        "pricing_version": "historical",
                        "pricing_date": "2026-10-01",
                    }
                },
            }
        )
    )
    assert cli.main(["accounting", "import", str(path)]) == 0
    record = json.loads(capsys.readouterr().out)["imports"][0]
    assert record["estimate"]["estimated_usd"] is None
    assert record["after"]["unknown_runs"] == 1


@pytest.mark.parametrize(
    ("started", "finished", "projected"),
    [
        ("2019-01-01T00:00:00Z", "2019-01-01T00:01:00Z", "10"),
        ("2021-01-01T00:00:00Z", "2021-01-01T00:01:00Z", "9.875"),
        ("2021-01-01T00:00:00Z", None, None),
    ],
)
def test_import_preserves_completion_time_for_balance_projection(
    tmp_path,
    capsys,
    started,
    finished,
    projected,
):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 1000,
                    "total_tokens": 1100,
                    "input_tokens_details": {"text_tokens": 80, "image_tokens": 20},
                },
                "accounting": {
                    "started_at": started,
                    "finished_at": finished,
                    "estimate": {
                        "estimated_usd": "0.125",
                        "pricing_version": "historic-snapshot",
                        "pricing_date": "2019-01-01",
                    },
                },
            }
        )
    )
    assert cli.main(["accounting", "import", str(path)]) == 0
    record = json.loads(capsys.readouterr().out)["imports"][0]
    assert record["finished_at"] == (finished.replace("Z", "+00:00") if finished else None)
    assert record["imported_at"] is not None
    cli.main(["accounting", "baseline", "--amount", "10", "--observed-at", "2020-01-01T00:00:00Z"])
    capsys.readouterr()
    cli.main(["accounting", "status"])
    balance = json.loads(capsys.readouterr().out)["balance"]
    assert balance["projected_remaining_usd"] == projected
    assert balance["authoritative_current_usd"] is None


@pytest.mark.parametrize(
    ("started", "finished"),
    [
        ("2021-01-01T00:00:00Z", "2020-01-01T00:00:00Z"),
        ("2020-01-01T00:00:00Z", "2021-01-01T00:00:00"),
        ("2999-01-01T00:00:00Z", None),
        (None, "2999-01-01T00:00:00Z"),
    ],
)
def test_invalid_imported_call_timing_is_rejected(tmp_path, capsys, started, finished):
    path = tmp_path / "manifest.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": None,
                "accounting": {"started_at": started, "finished_at": finished},
            }
        )
    )
    assert cli.main(["accounting", "import", str(path)]) == 1
    assert json.loads(capsys.readouterr().err)["status"] == "error"
