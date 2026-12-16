"""CLI adapter for local background jobs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ..images.commands import add_request_arguments
from .service import cancel, status, submit, watch


def add_parser(commands: Any) -> None:
    jobs = commands.add_parser("jobs", help="Submit and inspect local background image jobs")
    operations = jobs.add_subparsers(dest="job_operation", required=True)
    submission = operations.add_parser("submit").add_subparsers(dest="operation", required=True)
    for operation in ("generate", "edit"):
        command = submission.add_parser(operation)
        add_request_arguments(command, operation)
        _location(command)
    for operation in ("status", "watch", "results", "cancel", "worker"):
        command = operations.add_parser(operation)
        command.add_argument("job_id")
        command.add_argument("--accounting-db", type=Path)
        _location(command)
        if operation == "watch":
            command.add_argument("--after", type=int, default=0)


def _location(command: Any) -> None:
    command.add_argument(
        "--jobs-dir",
        type=Path,
    )


def run(args: argparse.Namespace, client_factory: Any) -> int:
    if args.job_operation == "submit":
        from ..images.commands import read_request

        request = read_request(args)
        if args.dry_run:
            raise ValueError("Use image generate/edit --dry-run for local preflight.")
        result = submit(
            request,
            jobs_dir=args.jobs_dir,
            output_dir=args.output_dir,
            accounting_db=args.accounting_db,
        )
    elif args.job_operation == "worker":
        from .worker import run_worker

        return run_worker(args.job_id, jobs_dir=args.jobs_dir, client_factory=client_factory)
    elif args.job_operation == "watch":
        for event in watch(args.job_id, jobs_dir=args.jobs_dir, after=args.after):
            print(json.dumps(event), flush=True)
        return 0
    elif args.job_operation == "cancel":
        result = cancel(args.job_id, jobs_dir=args.jobs_dir)
    else:
        result = status(args.job_id, jobs_dir=args.jobs_dir)
    print(json.dumps(result))
    return 0
