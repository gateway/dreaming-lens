import json
from functools import partial
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import metered_response
from job_helpers import submit
from provider_helpers import SYNC, page, sync

from openai_tools import ImageClient, cli
from openai_tools.accounting import AccountingStore
from openai_tools.billing.client import ProviderUsageClient


def test_job_receipts_capture_cached_provider_and_balance_observations(tmp_path, capsys):
    database = tmp_path / "default-ledger.sqlite3"
    cli.main(["accounting", "baseline", "--amount", "10", "--observed-at", "2020-01-01T00:00:00Z"])
    capsys.readouterr()
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200, json={"object": "page", "data": [], "has_more": False, "next_page": None}
        )

    with ProviderUsageClient(
        "admin", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    ) as billing:
        billing.sync(
            database,
            organization_id="org-test",
            project_ids=[],
            start_time=SYNC[5],
            end_time=SYNC[7],
        )
    with ImageClient(
        "generation",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
    ) as images:
        receipt = images.generate("Robot").accounting
    before, after = receipt["observations_before"], receipt["observations_after"]
    assert before["provider"]["scope"]["organization_id"] == "org-test"
    assert before["provider"]["fetched_at"] == after["provider"]["fetched_at"]
    assert "buckets" not in json.dumps(before)
    assert after["provider"]["single_job_attribution"] is False
    assert before["balance"]["projected_remaining_usd"] == "10"
    assert after["balance"]["projected_remaining_usd"] == "9.96944"
    assert after["balance"]["authoritative_current_usd"] is None
    assert len(calls) == 2  # Generation consumes cached observations; no extra admin queries.
    assert cli.main(["accounting", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["records"][0]["observations_before"] == before


def test_background_receipts_keep_snapshots_through_results_import_and_no_replay(
    tmp_path,
    monkeypatch,
    capsys,
):
    database = tmp_path / "default-ledger.sqlite3"
    version = [0]

    def billing_response(request):
        rows = (
            []
            if version[0] == 0
            else [
                {"object": "organization.costs.result", "amount": {"value": 0.3, "currency": "usd"}}
            ]
        )
        return httpx.Response(
            200, json=page(*rows) if request.url.path.endswith("/costs") else page()
        )

    with ProviderUsageClient(
        "admin", http_client=httpx.Client(transport=httpx.MockTransport(billing_response))
    ) as billing:
        sync(billing, database)
        root, job, _ = submit(tmp_path, monkeypatch, capsys)
        calls = []

        def image_response(request):
            calls.append(request)
            version[0] = 1
            sync(billing, database)
            return metered_response(request)

        monkeypatch.setattr(
            cli,
            "ImageClient",
            partial(
                ImageClient, http_client=httpx.Client(transport=httpx.MockTransport(image_response))
            ),
        )
        worker = ["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]
        assert cli.main(worker) == 0
        assert cli.main(worker) == 0
    for _ in range(2):
        assert cli.main(["jobs", "results", job["job_id"], "--jobs-dir", str(root)]) == 0
        result = json.loads(capsys.readouterr().out)
    receipt = result["receipt"]["accounting"]
    assert receipt["observations_before"]["provider"]["totals_by_currency"] == {}
    assert receipt["observations_after"]["provider"]["totals_by_currency"] == {"usd": "0.3"}
    assert receipt["observations_after"]["provider"]["single_job_attribution"] is False
    assert receipt["estimate"]["estimated_usd"] == "0.03056"
    manifest = Path(result["receipt"]["manifest"])
    assert json.loads(manifest.read_text())["accounting"] == receipt
    assert cli.main(["accounting", "import", str(manifest)]) == 0
    imported = json.loads(capsys.readouterr().out)["imports"][0]
    assert imported["imported"] is False
    assert imported["observations_before"] == receipt["observations_before"]
    assert imported["observations_after"] == receipt["observations_after"]
    assert len(calls) == 1


def test_expired_observation_and_manual_renewal_are_distinct(capsys):
    for amount, observed, expires in [
        ("10", "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"),
        ("5", "2026-03-01T00:00:00Z", "2026-04-01T00:00:00Z"),
    ]:
        assert (
            cli.main(
                [
                    "accounting",
                    "baseline",
                    "--amount",
                    amount,
                    "--observed-at",
                    observed,
                    "--expires-at",
                    expires,
                ]
            )
            == 0
        )
        observation = json.loads(capsys.readouterr().out)
        assert observation["observed_usd"] == amount
        assert cli.main(["accounting", "status", "--at", "2026-03-15T00:00:00Z"]) == 0
        balance = json.loads(capsys.readouterr().out)["balance"]
        assert balance["projected_remaining_usd"] == ("0" if amount == "10" else "5")
        assert balance["authoritative_current_usd"] is None
        assert balance["last_observation"]["observed_usd"] == amount


def test_cross_ledger_manifest_import_preserves_captured_observations_without_promoting_them(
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
    ) as billing:
        sync(billing, database)
    assert (
        cli.main(
            ["accounting", "baseline", "--amount", "10", "--observed-at", "2020-01-01T00:00:00Z"]
        )
        == 0
    )
    capsys.readouterr()
    monkeypatch.setattr(
        cli,
        "ImageClient",
        partial(
            ImageClient,
            "key",
            http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
        ),
    )
    assert cli.main(["image", "generate", "--prompt", "Robot", "--output-dir", str(tmp_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    source = result["accounting"]
    manifest = Path(result["manifest"])
    data = json.loads(manifest.read_text())
    data["accounting"]["observations_before"]["private_prompt"] = "must not persist"
    data["accounting"]["observations_after"]["provider"]["raw_error"] = "must not persist"
    manifest.write_text(json.dumps(data))
    destination = tmp_path / "destination.sqlite3"
    # Source receipt evidence must not replace a different account's observations.
    AccountingStore(destination).observe_balance(
        amount="20",
        observed_at="2020-01-01T00:00:00Z",
        expires_at=None,
        scope="Different account",
    )
    with ProviderUsageClient(
        "admin",
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=page()))
        ),
    ) as billing:
        sync(billing, destination, organization_id="org-other")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    for expected in (True, False):
        assert (
            cli.main(["accounting", "import", str(manifest), "--accounting-db", str(destination)])
            == 0
        )
        imported = json.loads(capsys.readouterr().out)["imports"][0]
        assert imported["imported"] is expected
        assert imported["observations_before"] == source["observations_before"]
        assert imported["observations_after"] == source["observations_after"]
    assert cli.main(["accounting", "status", "--accounting-db", str(destination)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["reconciliation"]["latest"]["scope"]["organization_id"] == "org-other"
    assert status["balance"]["last_observation"]["scope"] == "Different account"
    assert status["balance"]["observation_age_seconds"] > 365 * 86400
    assert status["balance"]["authoritative_current_usd"] is None
    assert (
        status["records"][0]["observations_before"]["provider"]["scope"]["organization_id"]
        == "org-test"
    )
    assert "must not persist" not in json.dumps(status)


@pytest.mark.parametrize(
    "observation",
    [
        {},
        {"provider": None, "balance": {"authoritative_current_usd": "100"}},
        {
            "provider": None,
            "balance": {
                "authoritative_current_usd": None,
                "external_activity_unaccounted": True,
                "reason": {"private_prompt": "must not persist"},
            },
        },
    ],
)
def test_malformed_or_authoritative_imported_observations_fail_safely(
    observation, tmp_path, capsys
):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "model": "gpt-image-2.6-flare",
                "operation": "generate",
                "usage": None,
                "accounting": {"observations_before": observation},
            }
        )
    )
    assert cli.main(["accounting", "import", str(manifest)]) == 1
    output = capsys.readouterr()
    assert json.loads(output.err)["status"] == "error"
    assert "must not persist" not in output.err
    assert cli.main(["accounting", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["records"] == []
