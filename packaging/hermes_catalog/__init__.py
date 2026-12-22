"""Native Hermes boundary; importing and registering never access credentials."""

from __future__ import annotations

import json
from functools import partial
from importlib import import_module
from pathlib import Path
from typing import Any

from .dependencies import RuntimeUnavailable, require_runtime, runtime_report


def handle_connection_check(args: dict[str, Any], *, ctx: Any, **kwargs: Any) -> str:
    """Only a user-requested check can enter the credential consumption path."""
    if args != {"confirm": "one_non_generating_request"}:
        return json.dumps({"status": "error", "category": "authorization_required"})
    try:
        if (
            ctx.fork_origin()
            or ctx.turn_origin() is not None
            or ctx.current_cron_execution() is not None
            or ctx.in_delegated_child(include_subprocesses=True)
        ):
            return json.dumps({"status": "error", "category": "authorization_required"})
        require_runtime()
        provider = import_module(f"{__package__}.provider")
        checker = import_module(f"{__package__}.connection_check")
        # Import the SDK before checking: OPENAI_LOG may enable debug on import.
        if provider.unsafe_debug_logging():
            return json.dumps(
                {
                    "status": "error",
                    "category": "diagnostics_unavailable",
                    "message": "Disable SDK and HTTP debug logging, then request the check again.",
                }
            )
        key = provider.scoped_key()
        if key is None:
            return json.dumps({"status": "error", "category": "credential_unavailable"})
        with provider.scoped_client(key) as client:
            report = checker.check_connection(client)
        report["key_source"] = "hermes"
        report["request_id"] = None
    except RuntimeUnavailable:
        report = runtime_report()
    except Exception:
        # Host/SDK errors may embed credentials; never stringify or propagate them.
        report = {"status": "error", "category": "check_unavailable"}
    return json.dumps(report)


def register(ctx: Any) -> None:
    ctx.register_tool(
        name="dreaming_lens_connection_check",
        toolset="dreaming_lens",
        schema={
            "name": "dreaming_lens_connection_check",
            "description": "Only when the user explicitly requests a connection check: make one "
            "non-generating OpenAI model-discovery request. No image, inference or balance check.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirm": {"type": "string", "enum": ["one_non_generating_request"]}
                },
                "required": ["confirm"],
                "additionalProperties": False,
            },
        },
        handler=partial(handle_connection_check, ctx=ctx),
    )
    tools = import_module(f"{__package__}.tools")
    tools.register_workflow(ctx)
    for name, description in (
        ("setup", "Configure a private Hermes key and request a non-generating connection check."),
        ("prompt", "Draft or revise image prompt text without tools or spending."),
        ("create", "Preview a PNG generation or edit and get the command to approve it."),
    ):
        ctx.register_skill(name, Path(__file__).parent / "skills" / name / "SKILL.md", description)
