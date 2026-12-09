"""Keyless inspect/compare arguments and local report delivery."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .inspection import inspect_images


def add_parsers(operations: Any) -> None:
    for operation in ("inspect", "compare"):
        command = operations.add_parser(operation, help="Create local raster inspection previews")
        if operation == "inspect":
            command.add_argument("images", nargs="+", type=Path)
        else:
            command.add_argument("before", type=Path)
            command.add_argument("after", type=Path)
            command.add_argument("--reference", action="append", type=Path, default=[])
        command.add_argument("--output-dir", type=Path, required=True, help="New report directory")
        command.add_argument("--max-edge", type=int, default=1100)


def run(args: argparse.Namespace) -> int:
    images, labels = getattr(args, "images", []), None
    if args.operation == "compare":
        images = [args.before, args.after, *args.reference]
        labels = ["Before", "After", *[f"Reference {n}" for n in range(1, len(args.reference) + 1)]]
    print(
        json.dumps(
            inspect_images(
                images, output_dir=args.output_dir, max_edge=args.max_edge, labels=labels
            )
        )
    )
    return 0
