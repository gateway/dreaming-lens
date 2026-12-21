"""Agent-visible native originals through owner-scoped built status registrations."""

import importlib
from pathlib import Path

import pytest
from test_hermes_catalog import catalog as catalog
from test_hermes_catalog_boundaries import native_workflow as native_workflow
from test_hermes_catalog_boundaries import preview


def test_status_recovers_generated_and_edited_original_with_native_path(native_workflow):
    w = native_workflow
    a = w.create(profile="profile with spaces café")
    a.scope["key"] = "synthetic-private-key"
    first = preview(a, w)
    for request in (first, None):
        if request is None:
            request = preview(a, w, "edit", operation="edit", reference_id=first["id"])
        completed = w.command(a, "approve", request["id"])
        path = Path(completed["original_path"])
        path.unlink()
        reads = len(w.reads)
        key = a.scope["key"]
        a.scope["key"] = None
        status = w.call(a, "status", {"id": request["id"]})
        assert status["original_path"] == str(path)
        assert "profile with spaces café" in str(path)
        assert path.read_bytes() == w.original
        assert status["sha256"] == completed["sha256"]
        assert status["receipt"] == completed["receipt"]
        assert "original_path" not in w.call(a, "accounting", {"id": request["id"]})
        assert "original_path" not in preview(a, w)
        assert len(w.reads) == reads
        a.scope["key"] = key
    assert len(w.requests) == len(w.reads) == len(w.prompts) == 2
    assert w.original in w.requests[-1].content


@pytest.mark.parametrize(
    "phase", ["preview", "approving", "cancelled", "dispatching", "unknown_outcome"]
)
def test_status_never_delivers_incomplete_states(native_workflow, phase):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    module = importlib.import_module(w.plugin.__package__ + ".state")
    access = importlib.import_module(w.plugin.__package__ + ".access")
    with w.bind(a.scope):
        journal = module.Journal(access.owner(a.ctx, Path(a.ctx.state.data_dir)))
        if phase != "preview":
            assert journal.transition(first["id"], "preview", phase)
    status = w.call(a, "status", {"id": first["id"]})
    assert "original_path" not in status
    assert not w.requests and not w.reads and not w.prompts


def test_status_rechecks_owner_after_materializing_path(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.command(a, "approve", first["id"])
    module = importlib.import_module(w.plugin.__package__ + ".state")
    deliver = module.Journal.deliver

    def rotate(journal, record_id):
        path = deliver(journal, record_id)
        a.scope["env"]["HERMES_SESSION_ID"] = "different-owner"
        return path

    monkeypatch.setattr(module.Journal, "deliver", rotate)
    result = w.call(a, "status", {"id": first["id"]})
    assert result["category"] == "owner_mismatch"
    assert "original_path" not in result
    assert len(w.requests) == len(w.reads) == len(w.prompts) == 1
