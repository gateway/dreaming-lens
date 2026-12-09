"""Explicit opt-in CLI session submissions and keyless history; one turn per job."""

from __future__ import annotations

import argparse
import json
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..jobs.service import submit
from ..jobs.store import JobStore
from .artifacts import dimension_metadata
from .conversation import SessionContext
from .options import DEFAULT_MODEL, ImageOptions
from .pricing import preflight_estimate
from .requests import ImageRequest
from .sessions import _validate_receipt, release, show


def add_parser(commands: Any) -> None:
    actions = commands.add_parser(
        "sessions", help="Opt into Responses image conversations"
    ).add_subparsers(dest="operation", required=True)
    for operation in ("start", "edit", "show", "history", "resume", "release"):
        command = actions.add_parser(operation)
        if operation != "start":
            command.add_argument("session_id")
        command.add_argument(
            "--jobs-dir",
            type=Path,
        )
        command.add_argument("--accounting-db", type=Path)
        if operation == "release":
            command.add_argument("--job-id", required=True)
        if operation in ("start", "edit"):
            _turn_arguments(command, start=operation == "start")


def _turn_arguments(command: Any, *, start: bool) -> None:
    prompt = command.add_mutually_exclusive_group(required=True)
    prompt.add_argument("--prompt")
    prompt.add_argument("--prompt-file", type=Path)
    command.add_argument("--image", action="append", type=Path, default=[])
    command.add_argument("--timeout", type=float, default=300)
    command.add_argument("--dry-run", action="store_true")
    if start:
        command.add_argument("--output-dir", type=Path, required=True)
        command.add_argument("--model", default=DEFAULT_MODEL, help="Image tool model")
        command.add_argument("--conversation-model", default="gpt-6-luna")
        command.add_argument("--size", default="1024x1024")
        command.add_argument("--quality", default="medium")
        command.add_argument("--format", dest="output_format", default="png")
        command.add_argument("--background", default="auto")
        command.add_argument("--output-compression", type=int)


def run(args: argparse.Namespace) -> int:
    if args.operation == "release":
        result = release(args.session_id, args.job_id, jobs_dir=args.jobs_dir)
    elif args.operation == "resume":
        from .session_recovery import resume

        result = resume(args.session_id, jobs_dir=args.jobs_dir)
    elif args.operation not in ("start", "edit"):
        result = show(args.session_id, jobs_dir=args.jobs_dir)
    else:
        request, output_dir, ledger = _request(args)
        if args.dry_run:
            assert request.session is not None
            result = {
                "status": "dry_run",
                "session_id": request.session.session_id,
                "conversation_model": request.session.model,
                "continuation": asdict(request.session),
                "effective_tool": request.session.tool(
                    request.options, references=bool(request.images)
                ),
                **dimension_metadata(request.options),
                "edit": request.edit_metadata(),
                "preflight_estimate": preflight_estimate(),
            }
        else:
            result = submit(
                request, jobs_dir=args.jobs_dir, output_dir=output_dir, accounting_db=ledger
            )
    print(json.dumps(result))
    return 0


def _request(args: argparse.Namespace) -> tuple[ImageRequest, Path, Path]:
    prompt = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
    if args.operation == "start":
        options = ImageOptions(
            model=args.model,
            size=args.size,
            quality=args.quality,
            output_format=args.output_format,
            background=args.background,
            output_compression=args.output_compression,
        )
        context = SessionContext(str(uuid.uuid4()), args.conversation_model)
        output_dir, ledger = args.output_dir, args.accounting_db
    else:
        session = show(args.session_id, jobs_dir=args.jobs_dir)
        if session["pending"] is not None or session["head"] is None:
            raise ValueError(
                "Session has a pending/failed turn. Inspect history and retained evidence; "
                "no restart was made. Use one-off editing or explicitly start a new session."
            )
        store = JobStore(args.jobs_dir)
        parent = store.read(session["head"])
        _validate_receipt(parent, parent["receipt"])
        saved = ImageRequest.load(store.directory(parent["job_id"]), parent["fingerprint"])
        receipt = parent["receipt"]["session"]
        options = saved.options
        context = SessionContext(
            args.session_id,
            receipt["model"],
            parent["job_id"],
            receipt["response_id"],
            receipt["image_id"],
        )
        output_dir, ledger = Path(parent["output_dir"]).parent, Path(parent["accounting_db"])
    return (
        ImageRequest(
            prompt,
            options,
            "edit" if args.image or context.parent_job_id else "generate",
            tuple(args.image),
            timeout=args.timeout,
            session=context,
        ),
        output_dir,
        ledger,
    )
