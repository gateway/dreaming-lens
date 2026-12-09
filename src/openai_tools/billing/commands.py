"""Explicit optional billing sync; ordinary image commands never query admin APIs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .client import ProviderUsageClient


def add_parser(actions: Any) -> None:
    parser = actions.add_parser("sync", help="Fetch optional organization Usage/Costs snapshots")
    parser.add_argument("--accounting-db", type=Path)
    parser.add_argument("--organization-id", required=True)
    parser.add_argument("--project-id", action="append", default=[])
    parser.add_argument("--start-time", required=True, help="Inclusive ISO timestamp")
    parser.add_argument("--end-time", required=True, help="Exclusive ISO timestamp")


def run(args: argparse.Namespace) -> int:
    with ProviderUsageClient() as client:
        result = client.sync(
            args.accounting_db,
            organization_id=args.organization_id,
            project_ids=args.project_id,
            start_time=args.start_time,
            end_time=args.end_time,
        )
    print(json.dumps(result))
    return 0
