"""Cancellation explains billing without changing dispatch or retained results."""

from test_hermes_catalog import catalog as catalog
from test_hermes_catalog import sdk_backend
from test_hermes_catalog_boundaries import native_workflow as native_workflow
from test_hermes_catalog_boundaries import preview


def test_approval_explains_cancellation_before_spending(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.answer = "cancel"
    result = w.command(a, "approve", first["id"])
    question, choices = w.prompts[0]
    assert "does not automatically refund credits" in question
    assert "Completed work remains billable" in question
    assert choices[0]["value"] == "cancel"
    assert result["state"] == "cancelled"
    assert "not been sent" in result["billing_notice"]
    assert not w.requests and not w.reads


def test_cancel_preview_explains_no_dispatch_without_reading_key(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    result = w.command(a, "cancel", first["id"])
    assert result["state"] == "cancelled"
    assert "not been sent" in result["billing_notice"]
    assert not w.requests and not w.reads and not w.prompts


def test_cancel_after_dispatch_preserves_completed_work(native_workflow, monkeypatch):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    backend = sdk_backend()
    factory = backend.HTTPTransport
    during_dispatch = []

    def transport(request):
        during_dispatch.append(w.command(a, "cancel", first["id"]))
        return factory().handle_request(request)

    monkeypatch.setattr(backend, "HTTPTransport", lambda **kw: backend.MockTransport(transport))
    completed = w.command(a, "approve", first["id"])
    assert during_dispatch[0]["state"] == "unknown_outcome"
    assert "may still be billable" in during_dispatch[0]["billing_notice"]
    assert "does not automatically refund credits" in during_dispatch[0]["billing_notice"]
    cancelled = w.command(a, "cancel", first["id"])
    assert cancelled["state"] == completed["state"] == "complete"
    assert cancelled["receipt"] == completed["receipt"]
    assert cancelled["sha256"] == completed["sha256"]
    assert "Completed work remains billable" in cancelled["billing_notice"]
    assert "does not automatically refund credits" in cancelled["billing_notice"]
    assert w.call(a, "accounting", {"id": first["id"]}) == cancelled
    assert len(w.requests) == len(w.reads) == len(w.prompts) == 1


def test_cancel_unknown_outcome_does_not_promise_a_charge_or_refund(native_workflow):
    w = native_workflow
    a = w.create()
    first = preview(a, w)
    w.status = "network"
    failed = w.command(a, "approve", first["id"])
    result = w.command(a, "cancel", first["id"])
    assert result == failed
    assert result["state"] == "unknown_outcome"
    assert "may still be billable" in result["billing_notice"]
    assert "final charges are unknown" in result["billing_notice"]
    assert "does not automatically refund credits" in result["billing_notice"]
    assert w.command(a, "approve", first["id"]) == result
    assert len(w.requests) == len(w.reads) == len(w.prompts) == 1
