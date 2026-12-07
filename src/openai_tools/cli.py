"""Thin project command router; domain commands own their arguments and behavior."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Sequence
from typing import NoReturn

from . import configuration, credential_commands
from .accounting import commands as accounting_commands
from .billing import commands as billing_commands
from .images import ImageClient, session_commands
from .images import commands as image_commands
from .images import manifests as image_manifests
from .jobs import commands as job_commands


class _ArgumentParser(argparse.ArgumentParser):
    key_command = False

    def error(self, message: str) -> NoReturn:
        if self.key_command or self.prog.startswith("dreaming-lens keys"):
            message = (
                "Invalid key command; use dreaming-lens keys --help. Keys are never arguments."
            )
        super().error(message)


def _parser() -> _ArgumentParser:
    parser = _ArgumentParser(prog="dreaming-lens")
    parser.add_argument("--version", action="version", version="dreaming-lens 0.2.0")
    commands = parser.add_subparsers(dest="resource", required=True)
    configuration.add_parser(commands)
    credential_commands.add_parser(commands)
    image_commands.add_parser(commands)
    accounting = accounting_commands.add_parser(commands)
    image_manifests.add_parser(accounting)
    billing_commands.add_parser(accounting)
    job_commands.add_parser(commands)
    session_commands.add_parser(commands)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = _parser()
    # Parse errors can happen before the command when an unsupported global flag precedes it.
    parser.key_command = "keys" in arguments
    args = parser.parse_args(arguments)
    try:
        configuration.configure(args)
        if args.resource == "keys":
            return credential_commands.run(args)
        if args.resource == "doctor":
            return configuration.doctor(args)
        if args.resource == "sessions":
            result = session_commands.run(args)
        elif args.resource == "jobs":
            result = job_commands.run(args, ImageClient)
        elif args.resource == "image":
            result = image_commands.run(args, ImageClient)
        elif args.operation in ("import", "reprice"):
            result = image_manifests.run(args)
        elif args.operation == "sync":
            result = billing_commands.run(args)
        else:
            result = accounting_commands.run(args)
        return result
    except (OSError, sqlite3.Error):
        message = "Could not read inputs or update local files. Check paths and permissions."
    except ValueError as exc:
        message = str(exc)
    print(json.dumps({"status": "error", "message": message}), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
