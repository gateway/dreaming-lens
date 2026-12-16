import base64
import json

import httpx2 as httpx
import pytest
from image_helpers import metered_response, picture

from openai_tools import ImageClient, cli


def test_python_usage_records_decimal_cost_and_local_totals(tmp_path, capsys):
    database = tmp_path / "accounting.sqlite3"
    with ImageClient(
        "key",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
    ) as images:
        result = images.generate("private prompt")
    assert result.accounting["estimate"]["estimated_usd"] == "0.03056"
    assert result.accounting["before"]["known_estimated_usd"] == "0"
    assert result.accounting["after"]["known_estimated_usd"] == "0.03056"
    assert cli.main(["accounting", "status", "--accounting-db", str(database)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["estimated_usd"] == "0.03056"
    assert status["records"][0]["usage"]["total_tokens"] == 1100
    assert status["records"][0]["request_id"] == "req-metered"
    assert status["records"][0]["estimate"]["pricing_date"] == "2026-12-01"
    assert "private prompt" not in database.read_bytes().decode(errors="ignore")


def test_missing_usage_is_unknown_and_status_needs_no_key(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    database = tmp_path / "ledger.sqlite3"

    def handler(request):
        return httpx.Response(
            200,
            json={
                "created": 1,
                "data": [{"b64_json": base64.b64encode(picture()).decode()}],
            },
        )

    with ImageClient(
        "key",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as images:
        result = images.generate("Robot")
    assert result.accounting["estimate"]["estimated_usd"] is None
    assert cli.main(["accounting", "status", "--accounting-db", str(database)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["totals"] == {
        "runs": 1,
        "unknown_runs": 1,
        "known_estimated_usd": "0",
        "estimated_usd": None,
    }
    assert status["provider_access"] == "not queried"
    assert status["balance"]["authoritative_current_usd"] is None


def test_response_validation_failure_retains_received_usage_and_cost(tmp_path, capsys):
    import pytest

    from openai_tools import ImageError, ImageOptions

    database = tmp_path / "ledger.sqlite3"
    with (
        ImageClient(
            "key",
            accounting_store=database,
            http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
        ) as images,
        pytest.raises(ImageError) as error,
    ):
        images.generate("Robot", options=ImageOptions(size="1536x1024"))
    assert error.value.usage["total_tokens"] == 1100
    assert error.value.accounting["estimate"]["estimated_usd"] == "0.03056"
    cli.main(["accounting", "status", "--accounting-db", str(database)])
    status = json.loads(capsys.readouterr().out)
    assert status["records"][0]["status"] == "invalid_response"
    assert status["totals"]["estimated_usd"] == "0.03056"


def test_ambiguous_failure_leaves_unknown_cost_without_retry(tmp_path, capsys):
    import pytest

    from openai_tools import ImageError

    calls = []
    database = tmp_path / "ledger.sqlite3"

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("private-key")

    with (
        ImageClient(
            "key",
            accounting_store=database,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ) as images,
        pytest.raises(ImageError) as error,
    ):
        images.generate("Robot")
    assert len(calls) == 1
    assert error.value.accounting["estimate"]["estimated_usd"] is None
    assert error.value.accounting["finished_at"] is None
    cli.main(["accounting", "status", "--accounting-db", str(database)])
    status = json.loads(capsys.readouterr().out)
    assert status["records"][0]["status"] == "unknown_outcome"
    assert status["totals"]["unknown_runs"] == 1
    assert "private-key" not in json.dumps(status)


def test_cached_token_modalities_are_priced_without_float_rounding(tmp_path):
    def handler(request):
        original = metered_response(request)
        body = original.json()
        body["usage"]["input_tokens_details"].update(
            {
                "cached_tokens": 25,
                "cached_tokens_details": {"text_tokens": 20, "image_tokens": 5},
            }
        )
        return httpx.Response(200, json=body)

    with ImageClient(
        "key",
        accounting_store=tmp_path / "ledger.sqlite3",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as images:
        result = images.generate("Robot")
    assert result.accounting["estimate"]["estimated_usd"] == "0.030455"
    assert result.usage["input_tokens_details"]["cached_tokens"] == 25


def test_concurrent_calls_keep_exact_serialized_local_totals(tmp_path, capsys):
    from concurrent.futures import ThreadPoolExecutor
    from decimal import Decimal

    database = tmp_path / "shared.sqlite3"

    def generate(index):
        def handler(request):
            original = metered_response(request)
            return httpx.Response(
                200, json=original.json(), headers={"x-request-id": f"req-{index}"}
            )

        with ImageClient(
            "key",
            accounting_store=database,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ) as images:
            return images.generate("Robot").accounting

    with ThreadPoolExecutor(max_workers=4) as executor:
        receipts = list(executor.map(generate, range(8)))
    assert {item["after"]["known_estimated_usd"] for item in receipts} == {
        str(Decimal("0.03056") * index) for index in range(1, 9)
    }
    for receipt in receipts:
        assert Decimal(receipt["after"]["known_estimated_usd"]) - Decimal(
            receipt["before"]["known_estimated_usd"]
        ) == Decimal("0.03056")
    cli.main(["accounting", "status", "--accounting-db", str(database)])
    totals = json.loads(capsys.readouterr().out)["totals"]
    assert totals["runs"] == 8 and totals["unknown_runs"] == 0
    assert totals["estimated_usd"] == "0.24448"


@pytest.mark.parametrize(
    "mutation",
    [
        {"input_tokens_details": {"text_tokens": 100, "image_tokens": 0, "cached_tokens": 5}},
        {"input_tokens_details": {"text_tokens": True, "image_tokens": 99}},
        {"output_tokens_details": {"text_tokens": 10, "image_tokens": 990}},
        {"total_tokens": 999},
        {
            "input_tokens_details": {
                "text_tokens": 80,
                "image_tokens": 20,
                "cached_tokens": 0,
                "cached_tokens_details": {"text_tokens": 20, "image_tokens": 5},
            }
        },
    ],
)
def test_unusable_usage_breakdowns_remain_unknown(mutation):
    def handler(request):
        body = metered_response(request).json()
        body["usage"].update(mutation)
        return httpx.Response(200, json=body)

    with ImageClient(
        "key", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as images:
        result = images.generate("Robot")
    assert result.accounting["estimate"]["status"] == "unknown"
    assert result.accounting["estimate"]["estimated_usd"] is None
    assert result.accounting["recorded"] is False
    assert result.accounting["started_at"] <= result.accounting["finished_at"]


def test_interruption_after_dispatch_leaves_visible_pending_unknown(tmp_path, capsys):
    def handler(request):
        raise KeyboardInterrupt()

    with (
        ImageClient(
            "key",
            accounting_store=tmp_path / "default-ledger.sqlite3",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ) as images,
        pytest.raises(KeyboardInterrupt),
    ):
        images.generate("Robot")
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["records"][0]["status"] == "pending"
    assert status["totals"]["unknown_runs"] == 1
    assert status["totals"]["estimated_usd"] is None


def test_edit_uses_the_same_local_accounting_record(tmp_path):
    def handler(request):
        assert request.url.path == "/v1/images/edits"
        assert "multipart/form-data" in request.headers["content-type"]
        return metered_response(request)

    database = tmp_path / "private" / "ledger.sqlite3"
    with ImageClient(
        "key",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as images:
        result = images.edit("Blue", images=[picture()])
    assert result.accounting["operation"] == "edit"
    assert result.accounting["estimate"]["estimated_usd"] == "0.03056"
    assert database.stat().st_mode & 0o777 == 0o600
    assert database.parent.stat().st_mode & 0o777 == 0o700
