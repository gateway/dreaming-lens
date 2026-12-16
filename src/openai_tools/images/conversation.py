"""Explicit Responses image turns; no continuation fallback or paid retry."""

from __future__ import annotations

import base64
import json
import os
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from openai import APIConnectionError, APIStatusError, APITimeoutError

from .client import ImageError, ImageResult, _decode_response
from .inputs import inspect_image
from .options import ImageOptions

if TYPE_CHECKING:
    from .accounting import ImageAccounting
    from .requests import ImageRequest


@dataclass(frozen=True)
class SessionContext:
    session_id: str
    model: str = "gpt-6-luna"
    parent_job_id: str | None = None
    previous_response_id: str | None = None
    previous_image_id: str | None = None

    def validate(self, options: ImageOptions, mask: Any, markup: Any) -> None:
        if str(uuid.UUID(self.session_id)) != self.session_id or self.model != "gpt-6-luna":
            raise ValueError("sessions require a UUID and the validated gpt-6-luna mainline model")
        continuation = (self.parent_job_id, self.previous_response_id, self.previous_image_id)
        if any(continuation) and not all(continuation):
            raise ValueError("session continuation requires parent job, response and image IDs")
        if options.n != 1 or options.partial_images is not None or mask or markup:
            raise ValueError("sessions require n=1 without previews, masks or markup")
        if options.output_format not in ("png", "jpeg", "webp") or options.svg_model:
            raise ValueError("sessions support only PNG, JPEG or WebP still output")
        if options.size not in ("auto", "1024x1024", "1024x1536", "1536x1024"):
            raise ValueError("session size must be auto, 1024x1024, 1024x1536 or 1536x1024")
        if options.complexity != "high":
            raise ValueError("sessions require default high complexity; use a one-off request")

    def tool(self, options: ImageOptions, *, references: bool) -> dict[str, Any]:
        parameters = options.request_parameters()
        return {
            "type": "image_generation",
            **{k: v for k, v in parameters.items() if k not in ("n", "complexity")},
            "action": "edit" if self.parent_job_id or references else "generate",
        }


def generate_turn(
    client: Any, request: ImageRequest, accounting: ImageAccounting, evidence_dir: Path
) -> ImageResult:
    context = request.session
    if context is None:
        raise ValueError("explicit session context required")
    context.validate(request.options, request.mask, request.markup)
    usage = None
    request_id = None
    try:
        raw = _send(client, request, evidence_dir)
        request_id = raw.headers.get("x-request-id")
        body = _body(raw)
        retained = _retain(evidence_dir, "response.json", {"request_id": request_id, "body": body})
        usage = usage_envelope(body, context.model)
        result = _result(body, request, request_id, usage)
        if not retained:
            assert result.session is not None
            result.session["evidence_error"] = (
                "Private raw response write failed; receipt retains usage."
            )
    except ImageError as exc:
        exc.usage = usage
        exc.accounting = accounting.finish(
            request_id=exc.request_id,
            usage=usage,
            status="invalid_response" if usage is not None else "unknown_outcome",
        )
        raise
    receipt = accounting.finish(request_id=request_id, usage=usage, status="complete")
    return replace(result, accounting=receipt)


def _send(client: Any, request: ImageRequest, evidence_dir: Path) -> Any:
    context = request.session
    assert context is not None
    content: list[dict[str, Any]] = [{"type": "input_text", "text": request.prompt}]
    for source in request.images:
        assert isinstance(source, bytes)
        fmt, _, _ = inspect_image(source)
        content.append(
            {
                "type": "input_image",
                "detail": "auto",
                "image_url": f"data:image/{fmt};base64,{base64.b64encode(source).decode()}",
            }
        )
    inputs: list[dict[str, Any]] = []
    inputs.append({"role": "user", "content": content})
    parameters: dict[str, Any] = {
        "model": context.model,
        "input": inputs,
        "store": True,
        "tools": [context.tool(request.options, references=bool(request.images))],
        "tool_choice": {"type": "image_generation"},
        "max_tool_calls": 1,
        "parallel_tool_calls": False,
        "service_tier": "default",
    }
    if context.previous_response_id:
        parameters["previous_response_id"] = context.previous_response_id
    try:
        return client.responses.with_raw_response.create(**parameters)
    except APIStatusError as exc:
        _retain(
            evidence_dir,
            "rejection.json",
            {
                "status": exc.status_code,
                "request_id": exc.request_id,
                "body": exc.body,
            },
        )
        expired = exc.param == "previous_response_id" or exc.code == "previous_response_not_found"
        message = (
            "Remote session context unavailable/expired. Inspect local history; explicitly start "
            "a new session with saved references or use a one-off edit. No restart was made."
            if expired
            else "OpenAI rejected the selected session model pair/options. Inspect model support "
            "and quota; no model substitution or retry was made."
        )
        raise ImageError(message, status=exc.status_code, request_id=exc.request_id) from None
    except (APITimeoutError, APIConnectionError):
        raise ImageError(
            "Session request outcome unknown; it may be billed. Inspect evidence "
            "before a deliberate new request; no retry was made."
        ) from None


def usage_envelope(body: dict[str, Any], model: str) -> dict[str, Any]:
    return {
        "responses": {
            "model": body.get("model"),
            "requested_model": model,
            "usage": body.get("usage"),
            "service_tier": body.get("service_tier"),
        },
        "tool_usage": body.get("tool_usage"),
        "image_generation": [
            {"id": item.get("id"), "usage": item.get("usage")}
            for item in body.get("output", [])
            if item.get("type") == "image_generation_call"
        ],
    }


def _body(raw: Any) -> dict[str, Any]:
    try:
        body = raw.http_response.json()
        if not isinstance(body, dict) or not isinstance(body.get("output"), list):
            raise ValueError("invalid response body")
        if any(not isinstance(item, dict) for item in body["output"]):
            raise ValueError("invalid output item")
        return body
    except ValueError:
        raise ImageError(
            "OpenAI returned invalid session JSON; no retry was made.",
            request_id=raw.headers.get("x-request-id"),
        ) from None


def _result(
    body: dict[str, Any], request: ImageRequest, request_id: str | None, usage: dict[str, Any]
) -> ImageResult:
    calls = [item for item in body.get("output", []) if item.get("type") == "image_generation_call"]
    if (
        body.get("status") != "completed"
        or not body.get("id")
        or len(calls) != 1
        or calls[0].get("status") != "completed"
        or not isinstance(calls[0].get("id"), str)
    ):
        raise ImageError(
            "Session returned no single completed image. Raw response retained; "
            "inspect it before another paid turn.",
            request_id=request_id,
        )
    assert request.session is not None
    if body.get("model") != request.session.model:
        raise ImageError(
            "Returned conversation model differs from the selected model; "
            "inspect retained response before continuing.",
            request_id=request_id,
        )
    response = SimpleNamespace(
        data=[SimpleNamespace(b64_json=calls[0].get("result"))], _request_id=request_id
    )
    result = _decode_response(response, request.options, usage)
    from .conversation_pricing import session_costs

    session = {
        **asdict(request.session),
        "response_id": body["id"],
        "image_id": calls[0]["id"],
        "effective_tool": request.session.tool(request.options, references=bool(request.images)),
        "costs": session_costs(request.options.model, usage),
    }
    return replace(result, session=session)


def _retain(directory: Path, name: str, body: dict[str, Any]) -> bool:
    try:
        descriptor = os.open(directory / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w") as file:
            json.dump(body, file)
            file.flush()
            os.fsync(file.fileno())
    except OSError:
        return False
    return True
