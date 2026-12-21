"""Keep ambient SDK settings and raw diagnostics outside the credential boundary."""

from __future__ import annotations

import logging
import re
from importlib import import_module
from typing import Any, cast


def scoped_key() -> str | None:
    """Resolve only a dedicated key already bound to the active Hermes scope."""
    secrets = import_module("agent.secret_scope")
    scope = secrets.current_secret_scope()
    name = "DREAMING_LENS_OPENAI_API_KEY"
    # A single-profile scope miss may fall back to environ in get_secret.
    key = secrets.get_secret(name) if scope is not None and scope.get(name) is not None else None
    return key if isinstance(key, str) and key.strip() else None


def unsafe_debug_logging() -> bool:
    # Raw HTTP diagnostics can log before transport/SDK sanitization takes effect.
    names = (
        "openai",
        "openai._base_client",
        "openai._response",
        "httpx",
        "httpx2",
        "httpcore",
        "httpcore.connection",
        "httpcore.http11",
        "httpcore.http2",
        "httpcore.proxy",
        "httpcore2",
        "httpcore2.connection",
        "httpcore2.http11",
        "httpcore2.http2",
        "httpcore2.proxy",
    )
    return any(logging.getLogger(name).isEnabledFor(logging.DEBUG) for name in names)


class SafeTransport:
    """Public HTTP transport protocol; never pass raw errors or metadata to SDK logs."""

    def __init__(self, inner: Any, error_type: Any) -> None:
        self.inner = inner
        self.error_type = error_type

    def handle_request(self, request: Any) -> Any:
        try:
            response = self.inner.handle_request(request)
            encoding = response.headers.get("content-encoding")
            response.headers.clear()
            response.headers["content-type"] = "application/json"
            if encoding in {"gzip", "deflate"}:
                response.headers["content-encoding"] = encoding
            response.extensions.pop("reason_phrase", None)
            response.extensions.pop("http_version", None)
            return response
        except Exception:
            raise self.error_type("Connection transport failed", request=request) from None

    def close(self) -> None:
        self.inner.close()

    def __enter__(self) -> SafeTransport:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


def validated_body_headers(request: Any, operation: str) -> dict[str, str]:
    if operation == "check":
        return {}
    body = request.read()
    if request.headers.get("content-length") != str(len(body)):
        raise ValueError("Unapproved request framing")
    content_type = request.headers.get("content-type", "")
    if operation == "generate":
        if content_type != "application/json":
            raise ValueError("Unapproved request encoding")
    else:
        match = re.fullmatch(r"multipart/form-data; boundary=([a-f0-9]{32})", content_type)
        if match is None:
            raise ValueError("Unapproved upload encoding")
        boundary = match[1].encode()
        if not body.startswith(b"--" + boundary + b"\r\n") or not body.endswith(
            b"--" + boundary + b"--\r\n"
        ):
            raise ValueError("Unapproved upload framing")
    return {"Content-Type": content_type, "Content-Length": str(len(body))}


def scoped_client(key: str, *, operation: str = "check") -> Any:
    from openai import DefaultHttpxClient, OpenAI

    # SDK 2 uses httpx; SDK 3 uses httpx2. Use the SDK's public client backend.
    backend_name = next(
        base.__module__.split(".")[0]
        for base in DefaultHttpxClient.__mro__
        if base.__module__.split(".")[0] in {"httpx", "httpx2"}
    )
    backend = import_module(backend_name)

    endpoints = {
        "check": ("GET", "models"),
        "generate": ("POST", "images/generations"),
        "edit": ("POST", "images/edits"),
    }
    method, endpoint = endpoints[operation]
    sent = False

    def request_boundary(request: Any) -> None:
        nonlocal sent
        if (
            sent
            or request.method != method
            or str(request.url) != "https://api.openai.com/v1/" + endpoint
        ):
            raise ValueError("Unapproved connection-check destination")
        sent = True
        body_headers = validated_body_headers(request, operation)
        request.headers.clear()
        request.headers.update(
            {
                **body_headers,
                "Host": "api.openai.com",
                "Accept": "application/json",
                "Authorization": "Bearer " + key,
                "X-Stainless-Raw-Response": "true",
            }
        )

    http_client = DefaultHttpxClient(
        trust_env=False,
        follow_redirects=False,
        transport=cast(
            Any,
            SafeTransport(backend.HTTPTransport(trust_env=False, retries=0), backend.ConnectError),
        ),
        event_hooks={"request": [request_boundary]},
    )
    try:
        return OpenAI(
            api_key=key,
            admin_api_key="",
            organization="",
            project="",
            webhook_secret="",
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=10 if operation == "check" else 120,
            http_client=http_client,
        )
    except Exception:
        http_client.close()
        raise
