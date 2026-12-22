"""Offline previews and a single-use synchronous local slash-command spend route."""

from __future__ import annotations

import hashlib
import json
import sys
from importlib import import_module
from pathlib import Path
from typing import Any

from .access import Refused, command_owner, owner
from .dependencies import RuntimeUnavailable, require_runtime, runtime_report
from .receipts import receipt
from .state import Journal, identifier


def safe_result(callback: Any, *args: Any, **kwargs: Any) -> str:
    try:
        return json.dumps(callback(*args, **kwargs))
    except RuntimeUnavailable:
        return json.dumps(runtime_report())
    except Refused as error:
        report = {"status": "error", "category": str(error)}
        if str(error) in {"unsafe_storage", "storage_unavailable"}:
            report["message"] = (
                "Check the active Hermes profile's private storage. "
                + (
                    "On Windows, use a local profile inside the current user's home, without "
                    "network/device paths, aliases or reparse points; retain private ACLs. "
                    if sys.platform == "win32"
                    else "Check the current user's ownership, 0700 directories and 0600 files; "
                    "avoid symlinks, aliases and additional ACL grants. "
                )
                + "Check write access, free space and filesystem availability. Do not delete "
                "existing data or weaken permissions. After repair, if a request ID was returned, "
                "inspect it with /lens status ID. If preparation returned no ID, prepare again "
                "with the same request_id and unchanged content. Never automatically resubmit "
                "uncertain work."
            )
        return json.dumps(report)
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

    @property
    def root(self) -> Path | None:
        """Hermes resolves profile data per invocation, outside registration context."""
        try:
            return Path(self.ctx.state.data_dir)
        except Exception:
            # A host property or invalid path can embed private filesystem details.
            return None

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
        return safe_result(self._status, args, delivery=True)

    def accounting(self, args: dict[str, Any], **kwargs: Any) -> str:
        return safe_result(self._status, args, delivery=False)

    def _status(self, args: dict[str, Any], *, delivery: bool) -> dict[str, Any]:
        if set(args) != {"id"}:
            raise Refused("invalid_request")
        journal = Journal(owner(self.ctx, self.root))
        return self._report(journal, identifier(args["id"]), delivery=delivery)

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
            return self._report(journal, record_id, delivery=True)
        if action == "cancel":
            journal.transition(record_id, "preview", "cancelled")
            journal.transition(record_id, "approving", "cancelled")
            return journal.report(record_id)
        if not journal.transition(record_id, "preview", "approving"):
            return self._report(journal, record_id, delivery=True)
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
            self._check_owner(journal, session_id, session_key)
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

    def _report(self, journal: Journal, record_id: str, *, delivery: bool) -> dict[str, Any]:
        self._check_owner(journal, journal.owner.session, journal.owner.route)
        report = journal.report(record_id, delivery=delivery)
        self._check_owner(journal, journal.owner.session, journal.owner.route)
        return report

    def _check_owner(self, journal: Journal, session_id: str, session_key: str) -> None:
        if command_owner(self.ctx, self.root, session_id, session_key) != journal.owner:
            raise Refused("owner_mismatch")

    def _dispatch(
        self,
        journal: Journal,
        record_id: str,
        spec: dict[str, Any],
        session_id: str,
        session_key: str,
    ) -> dict[str, Any]:
        require_runtime(images=True)
        engine = import_module(f"{__package__}.runtime.images.engine")
        provider = import_module(f"{__package__}.provider")
        options = import_module(f"{__package__}.runtime.images.options")
        if provider.unsafe_debug_logging():
            raise Refused("diagnostics_unavailable")
        secrets = import_module("agent.secret_scope")
        home = secrets.current_secret_scope_home()
        root = self.root
        if home is None or root is None or Path(home) != root.parent.parent:
            raise Refused("credential_scope_mismatch")
        self._check_owner(journal, session_id, session_key)
        key = provider.scoped_key()
        if key is None:
            raise Refused("credential_unavailable")
        reference = spec.get("reference_id")
        images = [journal.original(reference)] if reference else []
        if images and hashlib.sha256(images[0]).hexdigest() != spec["reference_sha256"]:
            raise Refused("reference_changed")
        with provider.scoped_client(key, operation=spec["operation"]) as sdk:
            # Final interruption/profile check and durable single-use claim precede network.
            self._check_owner(journal, session_id, session_key)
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
            else:
                journal.finish(
                    record_id,
                    "complete",
                    receipt(result.model, spec["operation"], result.accounting, "complete"),
                    result.images[0],
                )
        return self._report(journal, record_id, delivery=True)
