"""Offline previews and a single-use synchronous local slash-command spend route."""

from __future__ import annotations

import hashlib
import json
from importlib import import_module
from pathlib import Path
from typing import Any

from .access import Refused, command_owner, owner
from .receipts import receipt
from .state import Journal, identifier


def safe_result(callback: Any, *args: Any, **kwargs: Any) -> str:
    try:
        return json.dumps(callback(*args, **kwargs))
    except Refused as error:
        return json.dumps({"status": "error", "category": str(error)})
    except Exception:
        # No raw host, SDK, filesystem or SQLite diagnostic may escape to host logs.
        return json.dumps({"status": "error", "category": "workflow_unavailable"})


def preview_spec(args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"request_id", "operation", "prompt", "options", "reference_id"}:
        raise Refused("invalid_request")
    identifier(args.get("request_id"))
    operation = args.get("operation")
    prompt = args.get("prompt")
    options = args.get("options", {})
    if operation not in {"generate", "edit"} or not isinstance(prompt, str):
        raise Refused("invalid_request")
    if not prompt.strip() or len(prompt) > 4000 or not isinstance(options, dict):
        raise Refused("invalid_request")
    if set(options) - {"model", "size", "quality", "complexity", "preset", "aspect", "resolution"}:
        raise Refused("invalid_options")
    if not all(isinstance(value, str) for value in options.values()):
        raise Refused("invalid_options")
    module = import_module(f"{__package__}.runtime.images.options")
    try:
        resolved = module.ImageOptions(**options).request_parameters()
    except (ValueError, TypeError):
        raise Refused("invalid_options") from None
    reference = args.get("reference_id")
    if (operation == "edit") != (reference is not None):
        raise Refused("invalid_reference")
    if reference is not None:
        identifier(reference)
    return {
        "operation": operation,
        "prompt": prompt,
        "options": resolved,
        "reference_id": reference,
    }


class Workflow:
    def __init__(self, ctx: Any):
        self.ctx = ctx
        try:
            self.root: Path | None = Path(ctx.state.data_dir)
        except AttributeError:
            self.root = None

    def preflight(self, args: dict[str, Any], **kwargs: Any) -> str:
        return safe_result(self._preflight, args)

    def _preflight(self, args: dict[str, Any]) -> dict[str, Any]:
        bound = owner(self.ctx, self.root)
        spec = preview_spec(args)
        journal = Journal(bound)
        if spec["reference_id"] is not None:
            data = journal.original(spec["reference_id"])
            spec["reference_sha256"] = hashlib.sha256(data).hexdigest()
        row = journal.preview(args["request_id"], spec)
        return {
            **journal.report(row["id"]),
            "parameters": spec["options"],
            "estimated_usd": None,
            "approval_required": row["state"] == "preview",
            "next_step": "/lens "
            + ("approve " if row["state"] == "preview" else "status ")
            + row["id"],
        }

    def status(self, args: dict[str, Any], **kwargs: Any) -> str:
        return safe_result(self._status, args)

    def _status(self, args: dict[str, Any]) -> dict[str, Any]:
        if set(args) != {"id"}:
            raise Refused("invalid_request")
        return Journal(owner(self.ctx, self.root)).report(identifier(args["id"]))

    def command(
        self, raw_args: str, *, session_id: str = "", session_key: str = "", **kwargs: Any
    ) -> str:
        return safe_result(self._command, raw_args, session_id, session_key)

    def _command(self, raw_args: str, session_id: str, session_key: str) -> dict[str, Any]:
        bound = command_owner(self.ctx, self.root, session_id, session_key)
        parts = raw_args.split()
        if len(parts) != 2 or parts[0] not in {"approve", "status", "cancel"}:
            raise Refused("usage_lens_approve_status_cancel_id")
        action, record_id = parts[0], identifier(parts[1])
        journal = Journal(bound)
        row = journal.get(record_id)
        if action == "status":
            return journal.report(record_id, delivery=True)
        if action == "cancel":
            journal.transition(record_id, "preview", "cancelled")
            journal.transition(record_id, "approving", "cancelled")
            return journal.report(record_id)
        if not journal.transition(record_id, "preview", "approving"):
            return journal.report(record_id, delivery=True)
        spec = json.loads(row["spec"])
        controls = spec["options"]
        question = (
            "Dreaming Lens: one paid image "
            + ("generation" if spec["operation"] == "generate" else "edit")
            + " request.\n"
            "Model: "
            + controls["model"]
            + "; size: "
            + controls["size"]
            + "; quality: "
            + controls["quality"]
            + "; complexity: "
            + controls["complexity"]
            + ". PNG, one image. Cost and credit balance unknown.\n"
            "After dispatch, cancelling does not automatically refund credits. "
            "Work may still be billable. Completed work remains billable. "
            "Final charges depend on provider billing.\n"
            "Request: "
            + record_id
            + "\nReference: "
            + (spec["reference_id"] or "none")
            + "\nReference SHA-256: "
            + spec.get("reference_sha256", "none")
            + "\nExact prompt begins:\n"
            + spec["prompt"]
            + "\nExact prompt ends."
        )
        try:
            choice = self.ctx.ask_choice(
                question,
                [
                    {"value": "cancel", "label": "Cancel"},
                    {"value": "approve_once", "label": "Approve this one paid request"},
                ],
            )
            if command_owner(self.ctx, self.root, session_id, session_key) != bound:
                raise Refused("owner_mismatch")
            if journal.get(record_id)["spec"] != row["spec"]:
                raise Refused("request_changed")
            if choice != "approve_once":
                journal.transition(record_id, "approving", "cancelled")
                return journal.report(record_id)
            if journal.get(record_id)["state"] != "approving":
                return journal.report(record_id)
            return self._dispatch(journal, record_id, spec, session_id, session_key)
        finally:
            # Errors/cancellation before dispatch never leave a reusable approval.
            journal.transition(record_id, "approving", "cancelled")

    def _dispatch(
        self,
        journal: Journal,
        record_id: str,
        spec: dict[str, Any],
        session_id: str,
        session_key: str,
    ) -> dict[str, Any]:
        engine = import_module(f"{__package__}.runtime.images.engine")
        provider = import_module(f"{__package__}.provider")
        options = import_module(f"{__package__}.runtime.images.options")
        if provider.unsafe_debug_logging():
            raise Refused("diagnostics_unavailable")
        secrets = import_module("agent.secret_scope")
        home = secrets.current_secret_scope_home()
        if home is None or self.root is None or Path(home) != self.root.parent.parent:
            raise Refused("credential_scope_mismatch")
        key = provider.scoped_key()
        if key is None:
            raise Refused("credential_unavailable")
        reference = spec.get("reference_id")
        images = [journal.original(reference)] if reference else []
        if images and hashlib.sha256(images[0]).hexdigest() != spec["reference_sha256"]:
            raise Refused("reference_changed")
        with provider.scoped_client(key, operation=spec["operation"]) as sdk:
            # Final interruption/profile check and durable single-use claim precede network.
            if command_owner(self.ctx, self.root, session_id, session_key) != journal.owner:
                raise Refused("owner_mismatch")
            if not journal.transition(record_id, "approving", "dispatching"):
                raise Refused("request_conflict")
            try:
                client = engine.ImageEngine(sdk)
                controls = options.ImageOptions(**spec["options"])
                call = getattr(client, spec["operation"])
                result = call(
                    spec["prompt"], options=controls, **({"images": images} if images else {})
                )
            except engine.ImageError as error:
                journal.finish(
                    record_id,
                    "unknown_outcome",
                    receipt(
                        spec["options"]["model"],
                        spec["operation"],
                        error.accounting,
                        "unknown_outcome",
                    ),
                )
                return journal.report(record_id)
            journal.finish(
                record_id,
                "complete",
                receipt(result.model, spec["operation"], result.accounting, "complete"),
                result.images[0],
            )
        if command_owner(self.ctx, self.root, session_id, session_key) != journal.owner:
            raise Refused("owner_mismatch")
        return journal.report(record_id, delivery=True)
