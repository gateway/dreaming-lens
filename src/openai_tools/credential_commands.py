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
from .connection_check import check_connection, connection_failure, connection_report


def add_parser(commands: Any) -> None:
    keys = commands.add_parser("keys", help="Manage the selected local OpenAI key storage")
    operations = keys.add_subparsers(dest="key_operation", required=True)
    operations.add_parser("set", help="Enter a key privately; save/replace in selected storage")
    operations.add_parser("status", help="Report selected storage and presence; no provider call")
    selection = operations.add_parser("select", help="Choose storage without reading OS keys")
    selection.add_argument("storage", choices=("file", "keychain", "windows"))
    operations.add_parser(
        "check", help="Check GET /models once; no images, inference or balance check"
    )
    operations.add_parser("remove", help="Remove only the selected key; keep storage selection")


def _hidden_key(storage: str) -> str:
    if not sys.stdin.isatty():
        raise credentials.CredentialError("Key setup requires an interactive local terminal.")
    explanation = (
        "Storage: $HOME/.config/dreaming-lens/credentials.json, an UNENCRYPTED file protected "
        "by user permissions. Other programs running as your user can read it. "
        "Use keys select keychain first if you prefer OS storage."
        if storage == "file"
        else "Storage: Windows Credential Manager, current user on this machine only."
        if storage == "windows"
        else "Storage: explicitly selected OS Keychain / Secret Service; the OS may ask permission."
    )
    print(explanation, file=sys.stderr)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(f"OpenAI API key (hidden; selected {storage} storage): ")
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
    if args.key_operation == "status":
        return _status()
    if args.key_operation == "select":
        credentials.select_storage(args.storage)
        result = {
            "storage": args.storage,
            "message": "Selection saved; no OS key accessed or migrated.",
        }
    elif args.key_operation == "set":
        storage = credentials.selected_storage()
        credentials.save_key(_hidden_key(storage))
        result = {"storage": storage, "stored_key": "present"}
    else:
        storage = credentials.selected_storage()
        credentials.remove_key()
        result = {"storage": storage, "stored_key": "absent"}
    print(
        json.dumps(
            {
                "status": "ok",
                "environment_key": "OPENAI_API_KEY" in os.environ,
                "access_verified": False,
                **result,
            }
        )
    )
    return 0


def _status() -> int:
    result: dict[str, Any] = {
        "status": "ok",
        "environment_key": "OPENAI_API_KEY" in os.environ,
        "access_verified": False,
    }
    try:
        result["storage"] = credentials.selected_storage()
        result["stored_key"] = "present" if credentials.stored_key() is not None else "absent"
        result["message"] = (
            "Precedence: explicit Python key, OPENAI_API_KEY, Windows Credential Manager. "
            "Windows uses one local native target; no plaintext fallback or key migration."
            if result["storage"] == "windows"
            else (
                "Precedence: explicit Python key, OPENAI_API_KEY, selected storage. "
                "File storage is unencrypted and readable by other programs running as your user. "
                "Existing OS keys are untouched; use keys select keychain to select one "
                "explicitly. "
                "Use keys select file to return; selection never migrates or deletes either key."
            )
        )
    except credentials.CredentialError as exc:
        result.update(status="error", stored_key="unavailable", message=str(exc))
    print(json.dumps(result))
    return 0 if result["status"] == "ok" else 1


def _check() -> int:
    report = connection_report()
    try:
        report["key_source"] = (
            "environment" if "OPENAI_API_KEY" in os.environ else credentials.selected_storage()
        )
        key = credentials.resolve_key()
        with OpenAI(
            api_key=key,
            base_url="https://api.openai.com/v1",
            max_retries=0,
            timeout=10,
            http_client=DefaultHttpxClient(follow_redirects=False),
        ) as client:
            source = report["key_source"]
            report.update(check_connection(client), key_source=source)
    except credentials.CredentialError as exc:
        report.update(category="credential_unavailable", message=str(exc))
    except (APIStatusError, APIConnectionError, APIResponseValidationError, ValueError) as exc:
        report.update(connection_failure(exc))
    print(json.dumps(report))
    return 0 if report["access_verified"] else 1
