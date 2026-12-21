"""Owner rotation and compatibility through built native registrations, offline only."""

import hashlib
import importlib
import json
import sqlite3
from pathlib import Path

import pytest
from test_hermes_catalog import catalog as catalog
from test_hermes_catalog_boundaries import native_workflow as native_workflow
from test_hermes_catalog_boundaries import preview


@pytest.mark.parametrize("phase", ["preview", "complete", "unknown_outcome"])
def test_same_route_new_session_cannot_inherit_requests(native_workflow, phase):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    if phase != "preview":
        w.status = "network" if phase == "unknown_outcome" else 200
        assert w.command(a, "approve", first["id"])["state"] == phase
    counts = (len(w.requests), len(w.reads), len(w.prompts))
    a.scope["env"]["HERMES_SESSION_ID"] = "new-agent-session"
    for action in ("status", "cancel", "approve"):
        assert w.command(a, action, first["id"])["category"] == "request_unavailable"
    for tool in ("status", "accounting"):
        assert w.call(a, tool, {"id": first["id"]})["category"] == "request_unavailable"
    assert (
        preview(a, w, "foreign-edit", operation="edit", reference_id=first["id"])["category"]
        == "request_unavailable"
    )
    assert counts == (len(w.requests), len(w.reads), len(w.prompts))


def test_session_rotation_during_choice_consumes_old_approval(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    original_session = a.scope["env"]["HERMES_SESSION_ID"]
    w.after_prompt = lambda: a.scope["env"].update(HERMES_SESSION_ID="rotated-session")
    assert w.command(a, "approve", first["id"])["category"] == "owner_mismatch"
    a.scope["env"]["HERMES_SESSION_ID"] = original_session
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    assert not w.requests and not w.reads and len(w.prompts) == 1


def test_same_owner_reconnect_and_key_rotation_recover_without_replay(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    complete = w.command(a, "approve", first["id"])
    fresh = w.create()
    fresh.scope["key"] = "rotated-key"
    assert w.call(fresh, "accounting", {"id": first["id"]})["receipt"] == complete["receipt"]
    Path(complete["original_path"]).unlink()
    recovered = w.command(fresh, "status", first["id"])
    assert Path(recovered["original_path"]).read_bytes() == w.original
    assert w.command(fresh, "approve", first["id"])["receipt"] == complete["receipt"]
    edit = preview(fresh, w, "edit-after-reconnect", operation="edit", reference_id=first["id"])
    assert w.command(fresh, "approve", edit["id"])["state"] == "complete"
    assert w.original in w.requests[-1].content
    assert len(w.requests) == len(w.reads) == len(w.prompts) == 2


@pytest.mark.parametrize("phase", ["preview", "approving", "dispatching", "complete"])
def test_legacy_owner_is_retained_but_never_adopted_or_redispatched(native_workflow, phase):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    root = Path(a.scope["home"]) / "plugin-data/lens"
    legacy = hashlib.sha256(
        json.dumps([str(root), a.scope["route"], a.scope["env"]["HERMES_SESSION_CHAT_ID"]]).encode()
    ).hexdigest()
    with sqlite3.connect(root / "requests-v8/requests.sqlite3") as db:
        db.execute("UPDATE requests SET owner=?,state=? WHERE id=?", (legacy, phase, first["id"]))
    assert preview(a, w)["category"] == "legacy_owner_unavailable"
    assert w.command(a, "approve", first["id"])["category"] == "request_unavailable"
    assert w.command(a, "status", first["id"])["category"] == "request_unavailable"
    with sqlite3.connect(root / "requests-v8/requests.sqlite3") as db:
        assert db.execute("SELECT owner,state FROM requests").fetchall() == [(legacy, phase)]
    assert not w.requests and not w.reads and not w.prompts


def test_final_guard_precedes_secret_read_when_owner_changes(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    provider = importlib.import_module(w.plugin.__package__ + ".provider")
    monkeypatch.setattr(
        provider,
        "unsafe_debug_logging",
        lambda: a.scope["env"].update(HERMES_SESSION_ID="rotated-before-key") or False,
    )
    assert w.command(a, "approve", first["id"])["category"] == "owner_mismatch"
    assert not w.reads and not w.requests


@pytest.mark.parametrize(
    "field", ["HERMES_SESSION_ID", "HERMES_SESSION_CHAT_ID", "HERMES_SESSION_PLATFORM"]
)
def test_ambient_identity_cannot_fill_missing_host_binding(native_workflow, monkeypatch, field):
    w = native_workflow
    a = w.create()
    monkeypatch.setenv(field, a.scope["env"].pop(field))
    assert preview(a, w)["category"] == "local_session_required"
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize("keyword", ["session_id", "session_key"])
def test_slash_context_must_match_current_host_binding(native_workflow, keyword):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    context = {"session_id": a.scope["env"]["HERMES_SESSION_ID"], "session_key": a.scope["route"]}
    context[keyword] = "foreign-context"
    with w.bind(a.scope):
        result = json.loads(a.commands["lens"]("approve " + first["id"], **context))
    assert result["category"] == "owner_mismatch"
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize("field", ["HERMES_SESSION_ID", "HERMES_SESSION_CHAT_ID"])
def test_bound_identity_change_during_choice_cannot_read_secret(native_workflow, field):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    previous = a.scope["env"][field]
    w.after_prompt = lambda: a.scope["env"].update({field: "other-owner"})
    assert w.command(a, "approve", first["id"])["category"] == "owner_mismatch"
    a.scope["env"][field] = previous
    assert w.command(a, "approve", first["id"])["state"] == "cancelled"
    assert not w.reads and not w.requests


@pytest.mark.parametrize("status, phase", [(200, "complete"), ("network", "unknown_outcome")])
def test_rotation_after_dispatch_retains_result_for_exact_owner(
    native_workflow, monkeypatch, status, phase
):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    engine = importlib.import_module(w.plugin.__package__ + ".runtime.images.engine")
    generate = engine.ImageEngine.generate
    previous = a.scope["env"]["HERMES_SESSION_ID"]
    w.status = status
    state = importlib.import_module(w.plugin.__package__ + ".state")
    deliveries = []
    deliver = state.Journal.deliver

    def track_delivery(journal, record_id):
        deliveries.append(record_id)
        return deliver(journal, record_id)

    monkeypatch.setattr(state.Journal, "deliver", track_delivery)

    def rotate(*args, **kwargs):
        try:
            return generate(*args, **kwargs)
        finally:
            a.scope["env"]["HERMES_SESSION_ID"] = "rotated-after-dispatch"

    monkeypatch.setattr(engine.ImageEngine, "generate", rotate)
    assert w.command(a, "approve", first["id"])["category"] == "owner_mismatch"
    assert not deliveries
    assert w.command(a, "status", first["id"])["category"] == "request_unavailable"
    a.scope["env"]["HERMES_SESSION_ID"] = previous
    a.scope["key"] = None
    recovered = w.command(a, "status", first["id"])
    assert recovered["state"] == phase
    if phase == "complete":
        assert recovered["receipt"]["usage"]["total_tokens"] == 30
        assert Path(recovered["original_path"]).read_bytes() == w.original
    else:
        assert "original_path" not in recovered
    assert w.command(a, "approve", first["id"])["receipt"] == recovered["receipt"]
    assert len(w.requests) == len(w.prompts) == len(w.reads) == 1
