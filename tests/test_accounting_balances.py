import json
from datetime import UTC, datetime, timedelta

import httpx2 as httpx
import pytest
from image_helpers import metered_response

from openai_tools import ImageClient, cli


def test_balance_observation_projection_and_whole_grant_expiry_are_distinct(tmp_path, capsys):
    now = datetime.now(UTC)
    observed = (now - timedelta(days=1)).isoformat()
    expiry = (now + timedelta(days=365)).isoformat()
    after_expiry = (now + timedelta(days=366)).isoformat()
    assert (
        cli.main(
            [
                "accounting",
                "baseline",
                "--amount",
                "10.00",
                "--observed-at",
                observed,
                "--expires-at",
                expiry,
                "--scope",
                "Test account grant",
            ]
        )
        == 0
    )
    baseline = json.loads(capsys.readouterr().out)
    assert baseline["observed_usd"] == "10.00"
    database = tmp_path / "default-ledger.sqlite3"
    with ImageClient(
        "key",
        accounting_store=database,
        http_client=httpx.Client(transport=httpx.MockTransport(metered_response)),
    ) as images:
        images.generate("Robot")
    assert cli.main(["accounting", "status"]) == 0
    balance = json.loads(capsys.readouterr().out)["balance"]
    assert balance["projected_remaining_usd"] == "9.96944"
    assert balance["authoritative_current_usd"] is None
    assert balance["last_observation"]["observed_usd"] == "10.00"
    assert balance["external_activity_unaccounted"] is True
    assert balance["observation_age_seconds"] > 0
    cli.main(["accounting", "status", "--at", after_expiry])
    expired = json.loads(capsys.readouterr().out)["balance"]
    assert expired["projected_remaining_usd"] == "0"
    assert "expired" in expired["reason"]
    assert expired["authoritative_current_usd"] is None


@pytest.mark.parametrize(
    "args",
    [
        ["--amount", "NaN", "--observed-at", "2020-01-01T00:00:00Z"],
        ["--amount", "-1", "--observed-at", "2020-01-01T00:00:00Z"],
        ["--amount", "10", "--observed-at", "2020-01-01"],
        ["--amount", "10", "--observed-at", "2999-01-01T00:00:00Z"],
        [
            "--amount",
            "10",
            "--observed-at",
            "2020-01-01T00:00:00Z",
            "--expires-at",
            "2019-01-01T00:00:00Z",
        ],
    ],
)
def test_invalid_balance_observations_fail_locally(args, monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert cli.main(["accounting", "baseline", *args]) == 1
    assert json.loads(capsys.readouterr().err)["status"] == "error"


def test_unknown_cost_prevents_an_authoritative_looking_projection(tmp_path, capsys):
    cli.main(["accounting", "baseline", "--amount", "10", "--observed-at", "2020-01-01T00:00:00Z"])
    capsys.readouterr()

    def handler(request):
        body = metered_response(request).json()
        body.pop("usage")
        return httpx.Response(200, json=body)

    with ImageClient(
        "key",
        accounting_store=tmp_path / "default-ledger.sqlite3",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as images:
        images.generate("Robot")
    cli.main(["accounting", "status"])
    status = json.loads(capsys.readouterr().out)
    assert status["balance"]["projected_remaining_usd"] is None
    assert status["balance"]["authoritative_current_usd"] is None
    assert status["totals"]["estimated_usd"] is None
