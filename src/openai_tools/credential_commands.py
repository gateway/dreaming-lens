"""Hidden-input onboarding, local presence and an explicit read-only connection check."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import warnings
from typing import Any

from openai import (
    APIConnectionError,
    APIResponseValidationError,
    APIStatusError,
    DefaultHttpxClient,
    OpenAI,
)

from . import credentials


def add_parser(commands: Any) -> None:
    keys = commands.add_parser("keys", help="Manage a local OS-stored OpenAI generation key")
    operations = keys.add_subparsers(dest="key_operation", required=True)
    operations.add_parser("set", help="Read hidden terminal input and save/replace the stored key")
    operations.add_parser("status", help="Report presence only; OS access may require permission")
    operations.add_parser(
        "check", help="Check GET /models once; no images, inference or balance check"
    )
    operations.add_parser("remove", help="Remove only this application's stored generation key")


def _hidden_key() -> str:
    if not sys.stdin.isatty():
        raise credentials.CredentialError("Key setup requires an interactive local terminal.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass("OpenAI API key (hidden; stored in OS secure storage): ")
    except getpass.GetPassWarning:
        raise credentials.CredentialError(
            "Cannot read hidden input safely in this terminal."
        ) from None
    except (EOFError, KeyboardInterrupt):
        raise credentials.CredentialError(
            "Key setup cancelled; no storage change attempted."
        ) from None


def run(args: argparse.Namespace) -> int:
    if args.key_operation == "check":
        return _check()
    environment_key = "OPENAI_API_KEY" in os.environ
    if args.key_operation == "status":
        try:
            present = credentials.stored_key() is not None
        except credentials.CredentialError as exc:
            print(
                json.dumps(
                    {
                        "status": "error",
                        "environment_key": environment_key,
                        "stored_key": "unavailable",
                        "access_verified": False,
                        "message": str(exc),
                    }
                )
            )
            return 1
        result = {"stored_key": "present" if present else "absent", "access_verified": False}
    elif args.key_operation == "set":
        credentials.save_key(_hidden_key())
        result = {"stored_key": "present", "access_verified": False}
    else:
        credentials.remove_key()
        result = {"stored_key": "absent", "access_verified": False}
    print(json.dumps({"status": "ok", "environment_key": environment_key, **result}))
    return 0


def _check() -> int:
    report: dict[str, Any] = {
        "status": "error",
        "endpoint": "GET /v1/models",
        "key_source": "environment" if "OPENAI_API_KEY" in os.environ else "secure_storage",
        "access_verified": False,
        "image_access": "unverified",
        "balance": "unknown",
        "http_status": None,
        "request_id": None,
    }
    try:
        key = credentials.resolve_key()
        with OpenAI(
            api_key=key,
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=10,
            http_client=DefaultHttpxClient(follow_redirects=False),
        ) as client:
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
    except credentials.CredentialError as exc:
        report.update(category="credential_unavailable", message=str(exc))
    except APIStatusError as exc:
        category, message = _check_rejection(exc.status_code)
        report.update(
            category=category,
            message=message,
            http_status=exc.status_code,
            request_id=exc.request_id,
        )
    except APIConnectionError:
        report.update(
            category="connection_error",
            message="Could not connect to OpenAI within "
            "the request timeout. Credential validity is unknown; no retry was made.",
        )
    except (APIResponseValidationError, ValueError):
        report.update(
            category="invalid_response",
            message="OpenAI returned an invalid discovery "
            "response. Access remains unverified; no retry was made.",
        )
    print(json.dumps(report))
    return 0 if report["access_verified"] else 1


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
