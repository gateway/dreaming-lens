"""Minimal native registrations; the model can prepare but never approve spending."""

from __future__ import annotations

from typing import Any

from .workflow import Workflow


def register_workflow(ctx: Any) -> None:
    workflow = Workflow(ctx)
    options = {
        "model": {"type": "string"},
        "size": {"type": "string"},
        "quality": {"type": "string"},
        "complexity": {"type": "string"},
        "preset": {"type": "string"},
        "aspect": {"type": "string"},
        "resolution": {"type": "string"},
    }
    definitions = (
        (
            "preflight",
            "Prepare one private image request without network or key reads. Reuse request_id "
            "for duplicate invocation. The user must run /lens approve ID and answer a fresh "
            "Cancel-first choice to spend. Only PNG generation or editing a prior same-session "
            "original by ID is supported; never accept file paths or approval tokens.",
            {
                "request_id": {"type": "string"},
                "operation": {"enum": ["generate", "edit"], "type": "string"},
                "prompt": {"type": "string", "maxLength": 4000},
                "options": {"type": "object", "properties": options, "additionalProperties": False},
                "reference_id": {"type": "string"},
            },
            ["request_id", "operation", "prompt"],
            workflow.preflight,
        ),
        (
            "status",
            "Read only this owner session's status and receipt. A completed request returns its "
            "verified original_path in native host path syntax, recovering the file if needed "
            "without a key or network. The model can see this local path; no automatic upload. "
            "Unknown outcomes never replay. Accept only a request ID, never a file path.",
            {"id": {"type": "string"}},
            ["id"],
            workflow.status,
        ),
        (
            "accounting",
            "Read the same-session request's usage and dated cost estimate. This local receipt "
            "is not a provider charge or credit balance; missing usage and balance remain unknown.",
            {"id": {"type": "string"}},
            ["id"],
            workflow.accounting,
        ),
    )
    for suffix, description, properties, required, handler in definitions:
        name = "dreaming_lens_" + suffix
        ctx.register_tool(
            name=name,
            toolset="dreaming_lens",
            schema={
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            },
            handler=handler,
        )
    # No registered model tool, provider or hook can enter this command handler.
    if callable(getattr(ctx, "register_command", None)):
        ctx.register_command(
            "lens",
            workflow.command,
            description="Approve one prepared image request, cancel it, or recover its original.",
            args_hint="approve|status|cancel ID",
            argument_mode="text",
        )
