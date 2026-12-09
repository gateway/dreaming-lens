"""SVG costs through the public SDK and explicit local CLI repricing."""

import base64
import json

import httpx2 as httpx
import pytest
from image_helpers import client
from test_svg import SVG

from openai_tools import ImageOptions


def svg_response(request):
    return httpx.Response(
        200,
        headers={"x-request-id": "req-svg-cost"},
        json={
            "created": 1,
            "data": [{"b64_json": base64.b64encode(SVG).decode()}],
            "usage": {
                "input_tokens": 259,
                "input_tokens_details": {"text_tokens": 259, "image_tokens": 0},
                "output_tokens": 1449,
                "output_tokens_details": {"text_tokens": 0, "image_tokens": 1449},
                "total_tokens": 1708,
            },
            "svg_usage": {
                "input_tokens": 1768,
                "model": "gpt-6-luna",
                "output_tokens": 10001,
                "reasoning_tokens": 466,
                "total_tokens": 11769,
            },
        },
    )


def test_svg_cost_includes_reference_and_openai_author_without_double_counting_reasoning():
    with client(svg_response) as images:
        result = images.generate(
            "An observatory", options=ImageOptions(output_format="svg", svg_model="gpt-6-luna")
        )
    # Flare 0.044765 + Luna 0.0051773; reasoning is already in author output.
    assert result.accounting["estimate"]["estimated_usd"] == "0.0499423"
    assert result.accounting["estimate"]["pricing_date"] == "2026-12-02"
    assert result.usage["svg_usage"]["reasoning_tokens"] == 466
    assert "unverified" not in result.usage["svg_cost_completeness"]


@pytest.mark.parametrize(
    "mutation",
    [
        {"model": "another-openai-model"},
        {"input_tokens": True},
        {"output_tokens": -1},
        {"total_tokens": 11770},
        {"reasoning_tokens": 10002},
        {"reasoning_tokens": None},
        {"cached_tokens": 100},
        {"cache_creation_tokens": 100},
    ],
)
def test_unsupported_author_usage_stays_unknown_and_raw_fields_survive(mutation):
    def handler(request):
        body = svg_response(request).json()
        body["svg_usage"].update(mutation)
        return httpx.Response(200, json=body)

    with client(handler) as images:
        result = images.generate("Observatory", options=ImageOptions(output_format="svg"))
    assert result.accounting["estimate"]["estimated_usd"] is None
    for key, value in mutation.items():
        assert result.usage["svg_usage"][key] == value


def test_explicit_repricing_preserves_originals_and_is_idempotent(tmp_path, monkeypatch, capsys):
    from openai_tools import cli
    from openai_tools.accounting import AccountingStore

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    database = tmp_path / "ledger.sqlite3"
    store = AccountingStore(database)
    usage = svg_response(None).json()
    raw_usage = {**usage["usage"], "svg_usage": usage["svg_usage"]}
    historical = {
        "schema_version": 3,
        "model": "gpt-image-2.6-flare",
        "operation": "generate",
        "request_id": "req-svg-cost",
        "usage": raw_usage,
        "accounting": {
            "run_id": "historical-svg",
            "estimate": {
                "estimated_usd": None,
                "pricing_version": "old",
                "pricing_date": "2026-12-01",
            },
        },
    }
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(historical))
    original_bytes = manifest.read_bytes()
    assert cli.main(["accounting", "import", str(manifest), "--accounting-db", str(database)]) == 0
    capsys.readouterr()
    original = store.get("historical-svg")
    command = ["accounting", "reprice", "historical-svg", "--accounting-db", str(database)]
    assert cli.main(command) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["repriced"] is True
    updated = store.get("historical-svg")
    assert updated["estimate"]["estimated_usd"] == "0.0499423"
    assert updated["estimate_history"] == [
        {"estimate": original["estimate"], "replaced_at": updated["repriced_at"]}
    ]
    for key in ("usage", "before", "after", "observations_before", "observations_after"):
        assert updated[key] == original[key]
    assert cli.main(command) == 0
    assert json.loads(capsys.readouterr().out)["repriced"] is False
    assert store.get("historical-svg") == updated
    assert store.status()["totals"]["runs"] == 1
    assert store.status()["totals"]["known_estimated_usd"] == "0.0499423"
    assert manifest.read_bytes() == original_bytes


def test_unpriceable_run_is_not_rewritten(tmp_path, capsys):
    from openai_tools import cli
    from openai_tools.accounting import AccountingStore

    database = tmp_path / "ledger.sqlite3"
    store = AccountingStore(database)
    run_id = store.start("gpt-image-2.6-flare", "generate")
    original = store.get(run_id)
    assert cli.main(["accounting", "reprice", run_id, "--accounting-db", str(database)]) == 1
    assert "Cannot reprice" in json.loads(capsys.readouterr().err)["message"]
    assert store.get(run_id) == original


def test_import_does_not_trust_saved_price_over_invalid_svg_author_usage(tmp_path, capsys):
    from openai_tools import cli

    body = svg_response(None).json()
    body["svg_usage"]["input_tokens"] = True
    manifest = tmp_path / "invalid.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": {**body["usage"], "svg_usage": body["svg_usage"]},
                "accounting": {
                    "estimate": {
                        "estimated_usd": "0",
                        "pricing_version": "historic",
                        "pricing_date": "2026-12-01",
                    }
                },
            }
        )
    )
    assert cli.main(["accounting", "import", str(manifest)]) == 0
    record = json.loads(capsys.readouterr().out)["imports"][0]
    assert record["estimate"]["estimated_usd"] is None


@pytest.mark.parametrize("inputs,expected", [(272000, "0.0769655"), (272001, "0.10666595")])
def test_luna_long_context_rates_apply_to_entire_author_request(inputs, expected):
    def handler(request):
        body = svg_response(request).json()
        body["svg_usage"].update(input_tokens=inputs, total_tokens=inputs + 10001)
        return httpx.Response(200, json=body)

    with client(handler) as images:
        result = images.generate("Observatory", options=ImageOptions(output_format="svg"))
    assert result.accounting["estimate"]["estimated_usd"] == expected


@pytest.mark.parametrize("author", [None, [], {}])
def test_missing_or_malformed_svg_author_keeps_full_cost_unknown(author):
    def handler(request):
        body = svg_response(request).json()
        body["svg_usage"] = author
        return httpx.Response(200, json=body)

    with client(handler) as images:
        result = images.generate("Observatory", options=ImageOptions(output_format="svg"))
    assert result.usage["svg_usage"] == author
    assert result.usage["total_tokens"] == 1708
    assert result.accounting["estimate"]["estimated_usd"] is None
