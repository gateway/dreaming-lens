"""One bounded SDK model-discovery request; credential resolution belongs to callers."""

from __future__ import annotations

from typing import Any

from openai import APIConnectionError, APIResponseValidationError, APIStatusError, OpenAI


def check_connection(client: OpenAI) -> dict[str, Any]:
    report = connection_report()
    try:
        response = client.models.with_raw_response.list()
        response.parse()
        report.update(
            status="ok",
            category="accepted",
            access_verified=True,
            http_status=response.status_code,
            request_id=response.headers.get("x-request-id"),
            message="OpenAI accepted model discovery. Image permissions, quota and credit "
            "remain unverified; no image or inference request was made.",
        )
    except (APIStatusError, APIConnectionError, APIResponseValidationError, ValueError) as exc:
        report.update(connection_failure(exc))
    return report


def connection_report() -> dict[str, Any]:
    return {
        "status": "error",
        "endpoint": "GET /v1/models",
        "key_source": "unavailable",
        "access_verified": False,
        "image_access": "unverified",
        "balance": "unknown",
        "http_status": None,
        "request_id": None,
    }


def connection_failure(
    exc: APIStatusError | APIConnectionError | APIResponseValidationError | ValueError,
) -> dict[str, Any]:
    if isinstance(exc, APIStatusError):
        category, message = _check_rejection(exc.status_code)
        return {
            "category": category,
            "message": message,
            "http_status": exc.status_code,
            "request_id": exc.request_id,
        }
    if isinstance(exc, APIConnectionError):
        return {
            "category": "connection_error",
            "message": "Could not connect to OpenAI within the request timeout. "
            "Credential validity is unknown; no retry was made.",
        }
    return {
        "category": "invalid_response",
        "message": "OpenAI returned an invalid discovery response. "
        "Access remains unverified; no retry was made.",
    }


def _check_rejection(status: int) -> tuple[str, str]:
    if status == 401:
        return "authentication_rejected", (
            "OpenAI rejected authentication for model discovery. Check the selected credential, "
            "project, endpoint permissions and IP policy. A restricted key may deny discovery "
            "without being globally invalid. No retry was made."
        )
    if status == 403:
        return "access_denied", (
            "OpenAI denied model discovery. Check endpoint permissions, project and regional "
            "policy; this does not establish that the key is invalid. No retry was made."
        )
    if status == 429:
        return "rate_or_account_limit", (
            "OpenAI reported a rate or account limit. Check project limits and billing locally; "
            "available credit remains unknown. No retry was made."
        )
    return "provider_error", "OpenAI rejected model discovery; no retry was made."
