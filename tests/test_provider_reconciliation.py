import json
from functools import partial

import httpx2 as httpx
import pytest
from image_helpers import metered_response
from provider_helpers import SYNC, page, sync

from openai_tools import ImageClient, cli
from openai_tools.billing import commands as billing_commands
from openai_tools.billing.client import ProviderUsageClient


def test_missing_admin_key_is_optional_and_generation_still_works(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "generation-only")
    assert cli.main(SYNC) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["provider_access"] == "unavailable"
    assert "OPENAI_ADMIN_KEY" in result["reason"]
    with ImageClient(
        accounting_store=tmp_path / "default-ledger.sqlite3",
        http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
    ) as images:
        assert images.generate("Robot").images
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["runs"] == 1
    assert status["provider_reported_spend_usd"] is None
    assert status["balance"]["authoritative_current_usd"] is None


def test_paginated_sync_replaces_corrected_aggregates_without_changing_local_costs(
    tmp_path,
    capsys,
):
    database = tmp_path / "default-ledger.sqlite3"
    with ImageClient(
        "generation",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
    ) as images:
        local = images.generate("private prompt").accounting
    calls = []
    version = [0]

    def handler(request):
        calls.append(request)
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer admin-only"
        assert request.headers["openai-organization"] == "org-test"
        assert request.url.params.get_list("project_ids[]") == ["proj-a", "proj-b"]
        assert request.url.params["start_time"] == "1767225600"
        assert request.url.params["end_time"] == "1767398400"
        if request.url.path.endswith("/costs"):
            second = request.url.params.get("page") == "cost-page-2"
            value = "0.2" if second else ("0.1" if version[0] == 0 else "0.05")
            return httpx.Response(
                200,
                json=page(
                    {
                        "object": "organization.costs.result",
                        "amount": {"value": float(value), "currency": "usd"},
                        "project_id": "proj-a",
                        "line_item": "image tokens",
                        "unexpected_private_field": "must not persist",
                    },
                    second=second,
                    cursor=None if second else "cost-page-2",
                ),
            )
        second = request.url.params.get("page") == "image-page-2"
        return httpx.Response(
            200,
            json=page(
                {
                    "object": "organization.usage.images.result",
                    "images": 3,
                    "num_model_requests": 2,
                    "project_id": "proj-b",
                    "model": "image-model",
                },
                second=second,
                cursor=None if second else "image-page-2",
            ),
        )

    with ProviderUsageClient(
        "admin-only",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as client:
        for index, expected in enumerate(("0.3", "0.3", "0.25")):
            version[0] = index // 2
            result = client.sync(
                database,
                organization_id="org-test",
                project_ids=["proj-b", "proj-a"],
                start_time="2026-01-01T00:00:00Z",
                end_time="2026-01-03T00:00:00Z",
            )
            assert result["provider_access"] == "available"
            assert result["snapshot"]["costs"]["totals_by_currency"] == {"usd": expected}
    assert len(calls) == 12
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["known_estimated_usd"] == "0.03056"
    assert status["records"][0]["estimate"] == local["estimate"]
    reconciliation = status["reconciliation"]
    assert len(reconciliation["snapshots"]) == 1
    snapshot = reconciliation["latest"]
    assert snapshot["scope"] == {
        "provider": "openai",
        "organization_id": "org-test",
        "project_ids": ["proj-a", "proj-b"],
    }
    assert snapshot["window"] == {
        "start_time": 1767225600,
        "end_time": 1767398400,
        "bucket_width": "1d",
    }
    assert snapshot["age_seconds"] >= 0
    assert snapshot["completeness"] == "paginated response; provider reporting may lag or change"
    assert snapshot["single_job_attribution"] is False
    assert len(snapshot["costs"]["buckets"]) == 2
    assert len(snapshot["image_usage"]["buckets"]) == 2
    assert status["provider_reported_spend_usd"] == "0.25"
    assert status["balance"]["authoritative_current_usd"] is None
    assert "must not persist" not in json.dumps(status)
    assert "private prompt" not in json.dumps(status)


@pytest.mark.parametrize("failure", [401, 403, 429, 500, "connection", "pagination", "shape"])
def test_failed_cli_sync_retains_last_snapshot_without_retry_or_sensitive_output(
    failure,
    tmp_path,
    monkeypatch,
    capsys,
):
    database = tmp_path / "default-ledger.sqlite3"
    with ProviderUsageClient(
        "admin",
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=page()))
        ),
    ) as client:
        original = sync(client, database)["snapshot"]
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path.endswith("/costs"):
            return httpx.Response(200, json=page())
        if failure == "connection":
            raise httpx.ConnectError("secret admin-only private prompt", request=request)
        if failure == "pagination":
            return httpx.Response(200, json=page(cursor="same"))
        if failure == "shape":
            return httpx.Response(200, json={"data": "private provider body"})
        return httpx.Response(
            failure, json={"error": {"message": "secret admin-only private prompt"}}
        )

    monkeypatch.setattr(
        billing_commands,
        "ProviderUsageClient",
        partial(
            ProviderUsageClient,
            "admin-only",
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ),
    )
    assert cli.main(SYNC) == 0
    output = capsys.readouterr()
    assert json.loads(output.out)["provider_access"] == "unavailable"
    assert not output.err
    assert "secret" not in output.out and "private" not in output.out
    assert len(calls) == (3 if failure == "pagination" else 2)
    assert cli.main(["accounting", "status"]) == 0
    latest = json.loads(capsys.readouterr().out)["reconciliation"]["latest"]
    assert latest["fetched_at"] == original["fetched_at"]
    assert latest["costs"] == original["costs"]


def test_successful_cli_sync_and_status_preserve_distinct_currencies(tmp_path, monkeypatch, capsys):
    def handler(request):
        assert request.url.host == "api.openai.com"
        assert request.headers["authorization"] == "Bearer admin-only"
        assert request.headers.get("openai-project", "") == ""
        if request.url.path.endswith("/costs"):
            return httpx.Response(
                200,
                json=page(
                    {
                        "object": "organization.costs.result",
                        "amount": {"value": 0.1, "currency": "usd"},
                    },
                    {
                        "object": "organization.costs.result",
                        "amount": {"value": 0.2, "currency": "usd"},
                    },
                    {
                        "object": "organization.costs.result",
                        "amount": {"value": -0.05, "currency": "eur"},
                    },
                ),
            )
        return httpx.Response(200, json=page())

    monkeypatch.setenv("OPENAI_ADMIN_KEY", "admin-only")
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-be-used")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://must-not-be-used.invalid")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "must-not-filter-organization")
    monkeypatch.setattr(
        billing_commands,
        "ProviderUsageClient",
        partial(
            ProviderUsageClient, http_client=httpx.Client(transport=httpx.MockTransport(handler))
        ),
    )
    assert cli.main(SYNC) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["snapshot"]["costs"]["totals_by_currency"] == {"usd": "0.3", "eur": "-0.05"}
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["provider_reported_spend_usd"] == "0.3"
    assert status["totals"]["runs"] == 0
    assert status["balance"]["projected_remaining_usd"] is None


@pytest.mark.parametrize(
    "bad_page",
    [
        {"object": "page", "data": {}, "has_more": False, "next_page": None},
        page(
            {
                "object": "organization.costs.result",
                "project_id": "other-project",
                "amount": {"value": 1, "currency": "usd"},
            }
        ),
        page(
            {
                "object": "organization.costs.result",
                "project_id": "expected-project",
                "amount": {"value": True, "currency": "usd"},
            }
        ),
        page(
            {
                "object": "organization.costs.result",
                "project_id": "expected-project",
                "amount": {"value": 1, "currency": "123"},
            }
        ),
    ],
)
def test_invalid_provider_shape_or_scope_is_never_recorded_as_zero(bad_page, tmp_path, capsys):
    def handler(request):
        return httpx.Response(200, json=bad_page if request.url.path.endswith("/costs") else page())

    with ProviderUsageClient(
        "admin", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as client:
        result = sync(client, tmp_path / "default-ledger.sqlite3", project_ids=["expected-project"])
    assert result["provider_access"] == "unavailable"
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["provider_reported_spend_usd"] is None
    assert status["reconciliation"]["snapshots"] == []


def test_missing_cost_measurement_preserves_currency_and_remains_unknown(tmp_path, capsys):
    def handler(request):
        rows = [{"object": "organization.costs.result", "amount": {"currency": "usd"}}]
        return httpx.Response(
            200, json=page(*rows) if request.url.path.endswith("/costs") else page()
        )

    with ProviderUsageClient(
        "admin", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as client:
        result = sync(client, tmp_path / "default-ledger.sqlite3")
    assert result["provider_access"] == "available"
    assert result["snapshot"]["costs"]["totals_by_currency"] is None
    row = result["snapshot"]["costs"]["buckets"][0]["results"][0]
    assert row["amount"] == {"currency": "usd", "value": None}
    assert cli.main(["accounting", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["provider_reported_spend_usd"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"start_time": "2026-01-01"},
        {"start_time": "2026-01-01T00:00:00.001Z"},
        {"end_time": "2999-01-01T00:00:00Z"},
        {"end_time": "2025-01-01T00:00:00Z"},
        {"organization_id": ""},
        {"project_ids": [""]},
    ],
)
def test_invalid_sync_inputs_fail_before_network_or_local_writes(overrides, tmp_path):
    database = tmp_path / "absent.sqlite3"

    def unexpected(_):
        pytest.fail("invalid sync must not contact provider")

    with (
        ProviderUsageClient(
            "admin", http_client=httpx.Client(transport=httpx.MockTransport(unexpected))
        ) as client,
        pytest.raises(ValueError),
    ):
        sync(client, database, **overrides)
    assert not database.exists()


def test_delayed_removed_and_overlapping_query_snapshots_are_not_summed(tmp_path, capsys):
    database = tmp_path / "default-ledger.sqlite3"
    rows = []

    def handler(request):
        return httpx.Response(
            200, json=page(*rows) if request.url.path.endswith("/costs") else page()
        )

    with ProviderUsageClient(
        "admin", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as client:
        sync(client, database)
        rows.append(
            {"object": "organization.costs.result", "amount": {"value": 0.3, "currency": "usd"}}
        )
        assert sync(client, database)["snapshot"]["costs"]["totals_by_currency"] == {"usd": "0.3"}
        sync(client, database, end_time="2026-01-04T00:00:00Z")
        rows.clear()
        assert sync(client, database)["snapshot"]["costs"]["totals_by_currency"] == {}
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert len(status["reconciliation"]["snapshots"]) == 2
    assert status["reconciliation"]["latest"]["window"]["end_time"] == 1767398400
    assert status["provider_reported_spend_usd"] is None
    earlier = status["reconciliation"]["latest"]["fetch_started_at"]
    assert cli.main(["accounting", "status", "--at", earlier]) == 0
    assert json.loads(capsys.readouterr().out)["reconciliation"]["latest"]["fetched_after_as_of"]
    assert cli.main(["accounting", "status", "--at", "2026-01-01T00:00:00Z"]) == 0
    historical = json.loads(capsys.readouterr().out)
    assert historical["reconciliation"]["latest"]["fetched_after_as_of"] is True


def test_stale_provider_snapshot_exposes_age_without_becoming_current_credit(tmp_path, capsys):
    from datetime import datetime, timedelta

    database = tmp_path / "default-ledger.sqlite3"
    with ProviderUsageClient(
        "admin",
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=page()))
        ),
    ) as client:
        original = sync(client, database)["snapshot"]
    later = (datetime.fromisoformat(original["fetched_at"]) + timedelta(days=30)).isoformat()
    assert cli.main(["accounting", "status", "--at", later]) == 0
    status = json.loads(capsys.readouterr().out)
    latest = status["reconciliation"]["latest"]
    assert latest["age_seconds"] == 30 * 86400
    assert latest["fetched_at"] == original["fetched_at"]
    assert latest["scope"] == original["scope"]
    assert latest["single_job_attribution"] is False
    assert status["provider_access"] == "cached snapshot"
    assert status["balance"]["authoritative_current_usd"] is None
    assert status["balance"]["projected_remaining_usd"] is None
