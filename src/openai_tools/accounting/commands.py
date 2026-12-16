"""Keyless local-ledger command definitions and reporting."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .store import AccountingStore


def add_parser(commands: Any) -> Any:
    accounting = commands.add_parser(
        "accounting", help="Inspect local usage estimates without API access"
    )
    actions = accounting.add_subparsers(dest="operation", required=True)
    for action in ("status", "baseline"):
        parser = actions.add_parser(action)
        parser.add_argument("--accounting-db", type=Path)
        if action == "status":
            parser.add_argument("--at", help="ISO timestamp for a hypothetical balance projection")
        else:
            parser.add_argument(
                "--amount", required=True, help="Observed USD balance, decimal string"
            )
            parser.add_argument("--observed-at", required=True)
            parser.add_argument("--expires-at", help="Expiry of the entire observed grant")
            parser.add_argument("--scope", default="User-declared account; local ledger only")
    return actions


def run(args: argparse.Namespace) -> int:
    store = AccountingStore(args.accounting_db)
    if args.operation == "status":
        result = store.status(at=args.at)
    else:
        result = store.observe_balance(
            amount=args.amount,
            observed_at=args.observed_at,
            expires_at=args.expires_at,
            scope=args.scope,
        )
    print(json.dumps(result))
    return 0
