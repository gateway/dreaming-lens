"""Incomplete Responses costs through jobs, keyless history and local accounting."""

import json

import httpx2 as httpx
import pytest
from image_helpers import metered_response
from session_helpers import install_client, response_body, session_call, work

from openai_tools import cli


@pytest.mark.parametrize(
    ("component", "problem", "known"),
    [
        ("mainline", "missing", "0.03056"),
        ("mainline", "shape", "0.03056"),
        ("mainline", "boolean", "0.03056"),
        ("mainline", "tier", "0.03056"),
        ("image_tool", "missing", "0.00002"),
        ("image_tool", "shape", "0.00002"),
        ("image_tool", "boolean", "0.00002"),
        ("image_tool", "totals", "0.00002"),
    ],
)
def test_incomplete_components_keep_known_subtotal_without_counting_item_usage(
    component, problem, known, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: None)
    body = response_body()
    tool = metered_response(None).json()["usage"]
    # This duplicate per-item measurement must never fill a missing aggregate.
    body["output"][0]["usage"] = dict(tool)
    body["tool_usage"] = {"image_gen": dict(tool)}
    owner = body if component == "mainline" else body["tool_usage"]
    key = "usage" if component == "mainline" else "image_gen"
    if problem == "missing":
        owner.pop(key)
    elif problem == "shape":
        owner[key] = ["unparsed raw usage"]
    elif problem == "boolean":
        owner[key]["output_tokens"] = True
    elif problem == "tier":
        body["service_tier"] = "unverified-tier"
    else:
        owner[key]["total_tokens"] += 1
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=body)

    install_client(monkeypatch, handler)
    job = session_call(tmp_path, capsys)
    completed = work(tmp_path, job, capsys)
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    history = session_call(tmp_path, capsys, "history", job["session"]["session_id"])
    costs = history["turns"][0]["costs"]
    assert costs["components"][component]["estimated_usd"] is None
    assert costs["known_estimated_usd"] == known
    assert costs["unknown_components"] == 1
    assert costs["estimated_usd"] is None
    assert costs["pricing_date"] == "2026-12-02"
    assert history["costs"]["known_estimated_usd"] == known
    assert history["turns"][0]["usage"] == completed["turns"][0]["usage"]
    assert cli.main(["accounting", "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["totals"]["unknown_runs"] == 1
    assert status["totals"]["estimated_usd"] is None
    assert status["balance"]["authoritative_current_usd"] is None
    assert status["provider_access"] == "not queried"
    assert len(calls) == 1
