"""Project-owned command interface. The official OpenAI executable is not used."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from ..accounting import AccountingStore
from . import (
    ImageError,
    ImageOptions,
    ImageResult,
    inspection_commands,
)
from .artifacts import PreviewWriter, dimension_metadata, save_artifacts
from .options import DEFAULT_MODEL
from .pricing import preflight_estimate
from .requests import ImageRequest


def add_parser(commands: Any) -> None:
    image = commands.add_parser("image", help="Generate or edit images using your OpenAI API key")
    operations = image.add_subparsers(dest="operation", required=True)
    inspection_commands.add_parsers(operations)
    for operation in ("generate", "edit"):
        command = operations.add_parser(operation)
        add_request_arguments(command, operation)


def add_request_arguments(command: Any, operation: str) -> None:
    prompt = command.add_mutually_exclusive_group(required=True)
    prompt.add_argument("--prompt")
    prompt.add_argument("--prompt-file", type=Path)
    command.add_argument("--output-dir", required=True, type=Path)
    command.add_argument("--model", default=DEFAULT_MODEL)
    command.add_argument("--count", type=int, default=1)
    command.add_argument("--frame-count", type=int, help="GIF frames, from 2 to 16 (default 9)")
    command.add_argument(
        "--frame-duration-ms", type=int, help="GIF frame delay, 20-2000 in 10 ms steps"
    )
    command.add_argument(
        "--partial-images",
        type=int,
        help="Opt into streaming with 0-3 incomplete previews (count must be 1)",
    )
    command.add_argument("--size")
    command.add_argument("--aspect", help="WIDTH:HEIGHT ratio, e.g. 16:9")
    command.add_argument("--resolution", type=_resolution, help="1k, 2k, 4k or target long edge")
    command.add_argument("--preset", choices=("draft", "standard", "final"))
    command.add_argument("--complexity")
    command.add_argument("--output-compression", type=int)
    command.add_argument("--quality")
    command.add_argument("--format", dest="output_format", default="png")
    command.add_argument("--svg-model", help="SVG author model ID (SVG generation only)")
    command.add_argument("--background", default="auto")
    command.add_argument("--timeout", type=float, default=300)
    command.add_argument("--dry-run", action="store_true")
    command.add_argument("--accounting-db", type=Path)
    if operation == "edit":
        command.add_argument("--image", action="append", required=True, type=Path)
        command.add_argument("--mask", type=Path)
        command.add_argument("--markup", type=Path)
        command.add_argument("--parent-manifest", type=Path)
        command.add_argument("--parent-image", type=int, default=1)


def run(args: argparse.Namespace, client_factory: Any) -> int:
    if args.operation in ("inspect", "compare"):
        return inspection_commands.run(args)
    run_dir = None
    result = None
    snapshot_dir = None
    try:
        request = read_request(args)
        prompt, options = request.prompt, request.options
        if args.output_dir.exists() and not args.output_dir.is_dir():
            raise ValueError("output-dir must be a directory")
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "status": "dry_run",
                        "operation": args.operation,
                        "options": options.request_parameters(),
                        "preflight_estimate": preflight_estimate(),
                        **dimension_metadata(options),
                        "edit": request.edit_metadata(),
                        "output_dir": str(args.output_dir.resolve()),
                    }
                )
            )
            return 0
        with client_factory(
            timeout=args.timeout, accounting_store=AccountingStore(args.accounting_db)
        ) as client:
            # Reserve a writable destination before making a paid request.
            args.output_dir.mkdir(parents=True, exist_ok=True)
            run_dir = Path(tempfile.mkdtemp(prefix="image-", dir=args.output_dir)).resolve()
            if request.operation == "edit":
                args.private_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
                args.private_dir.chmod(0o700)
                snapshot_dir = Path(tempfile.mkdtemp(prefix="edit-", dir=args.private_dir))
                request.snapshot(snapshot_dir)
            previews = PreviewWriter(run_dir)
            callback = previews if options.partial_images is not None else None
            if args.operation == "generate":
                result = client.generate(prompt, options=options, on_preview=callback)
            else:
                result = client.edit(
                    prompt,
                    images=request.images,
                    mask=request.mask,
                    markup=request.markup,
                    options=options,
                    on_preview=callback,
                )
        receipt = save_artifacts(
            result,
            operation=args.operation,
            options=options,
            destination=run_dir,
            edit=request.edit_metadata(snapshot_dir),
            previews=previews.entries,
        )
        print(json.dumps(receipt.to_dict()))
        return 0
    except (ImageError, ValueError, OSError) as exc:
        return _report_error(exc, run_dir, result)


def _resolution(value: str) -> str | int:
    return int(value) if value.isascii() and value.isdigit() else value


def _report_error(
    exc: ImageError | ValueError | OSError, run_dir: Path | None, result: ImageResult | None
) -> int:
    if isinstance(exc, OSError):
        message = "Could not read inputs or write output files. Check paths and permissions."
    else:
        message = str(exc)
    error: dict[str, Any] = {"status": "error", "message": message}
    if isinstance(exc, ImageError):
        error.update(
            http_status=exc.status,
            request_id=exc.request_id,
            usage=exc.usage,
            accounting=exc.accounting,
        )
    if result is not None:
        error.update(usage=result.usage, accounting=result.accounting, request_id=result.request_id)
    if run_dir is not None:
        error["run_dir"] = str(run_dir)
    print(json.dumps(error), file=sys.stderr)
    return 1


def read_request(args: argparse.Namespace) -> ImageRequest:
    prompt = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file else args.prompt
    options = ImageOptions(
        model=args.model,
        n=args.count,
        partial_images=args.partial_images,
        frame_count=args.frame_count,
        frame_duration_ms=args.frame_duration_ms,
        size=args.size,
        quality=args.quality,
        output_format=args.output_format,
        svg_model=args.svg_model,
        background=args.background,
        aspect=args.aspect,
        resolution=args.resolution,
        preset=args.preset,
        complexity=args.complexity,
        output_compression=args.output_compression,
    )
    return ImageRequest(
        prompt,
        options,
        args.operation,
        tuple(args.image) if args.operation == "edit" else (),
        args.mask if args.operation == "edit" else None,
        args.timeout,
        markup=args.markup if args.operation == "edit" else None,
        parent_manifest=args.parent_manifest if args.operation == "edit" else None,
        parent_image=args.parent_image if args.operation == "edit" else 1,
    )
