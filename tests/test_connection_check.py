"""One explicit non-generating request with real SDK transport and fake credentials."""

import json

import httpx2 as httpx
import pytest
from openai import OpenAI

from openai_tools import cli, credential_commands, credentials


@pytest.mark.parametrize(
    ("status", "category"),
    [
        (200, "accepted"),
        (401, "authentication_rejected"),
        (403, "access_denied"),
        (429, "rate_or_account_limit"),
        (500, "provider_error"),
    ],
)
def test_check_is_bounded_safe_and_endpoint_specific(
    tmp_path, monkeypatch, capsys, status, category
):
    monkeypatch.setenv("OPENAI_API_KEY", "connection-fake-environment")
    monkeypatch.setattr(
        credentials, "stored_key", lambda: pytest.fail("environment takes priority")
    )
    calls = []

    def handler(request):
        calls.append(request)
        assert request.method == "GET"
        assert str(request.url) == "https://api.openai.com/v1/models"
        assert request.headers["authorization"] == "Bearer connection-fake-environment"
        body = (
            {"object": "list", "data": []}
            if status == 200
            else {"error": {"message": "private connection-fake-environment", "code": "private"}}
        )
        return httpx.Response(status, json=body, headers={"x-request-id": "req_check_fixture"})

    def factory(**kwargs):
        assert kwargs["max_retries"] == 0
        assert kwargs["timeout"] == 10
        kwargs["http_client"].close()
        return OpenAI(
            **{**kwargs, "http_client": httpx.Client(transport=httpx.MockTransport(handler))}
        )

    monkeypatch.setattr(credential_commands, "OpenAI", factory)
    assert cli.main(["keys", "check"]) == (0 if status == 200 else 1)
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert report["category"] == category
    assert report["http_status"] == status
    assert report["request_id"] == "req_check_fixture"
    assert report["key_source"] == "environment"
    assert report["access_verified"] is (status == 200)
    assert report["image_access"] == "unverified"
    assert report["balance"] == "unknown"
    assert len(calls) == 1
    assert "connection-fake" not in output.out + output.err
    assert "private" not in output.out + output.err
    assert not list(tmp_path.rglob("*.sqlite3"))


@pytest.mark.parametrize("failure", ["missing", "network"])
def test_check_missing_or_network_never_claims_invalid_key(monkeypatch, capsys, failure):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        credentials, "stored_key", lambda: None if failure == "missing" else "fake-stored"
    )

    def handler(request):
        raise httpx.ConnectError("fake-stored", request=request)

    def factory(**kwargs):
        kwargs["http_client"].close()
        return OpenAI(
            **{**kwargs, "http_client": httpx.Client(transport=httpx.MockTransport(handler))}
        )

    monkeypatch.setattr(credential_commands, "OpenAI", factory)
    assert cli.main(["keys", "check"]) == 1
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert report["category"] == (
        "credential_unavailable" if failure == "missing" else "connection_error"
    )
    assert report["access_verified"] is False
    assert report["key_source"] == "file"
    assert "fake-stored" not in output.out + output.err


def test_constructor_failure_is_a_safe_cli_report(monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-constructor-key")

    def fail(**kwargs):
        kwargs["http_client"].close()
        raise ValueError("fake-constructor-key")

    monkeypatch.setattr(credential_commands, "OpenAI", fail)
    assert cli.main(["keys", "check"]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out)["category"] == "invalid_response"
    assert "fake-constructor-key" not in output.out + output.err
