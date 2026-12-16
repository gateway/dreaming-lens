"""Trusted local-session binding; model arguments never identify an owner."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any


class Refused(Exception):
    """Only a fixed category crosses the plugin boundary."""


@dataclass(frozen=True)
class Owner:
    root: Path
    identity: str
    session: str
    route: str
    legacy_identity: str


def owner(ctx: Any, root: Path | None) -> Owner:
    if root is None or not root.is_absolute() or root.parent.name != "plugin-data":
        raise Refused("host_context_unavailable")
    context = import_module("tools.context")
    if not context.host_feature_enabled("tool_host_artifacts"):
        raise Refused("host_context_unavailable")
    session = import_module("gateway.session_context")
    read = session.bound_session_env
    route = session.bound_session_key()
    canonical = read("HERMES_SESSION_CHAT_ID")
    session_id = read("HERMES_SESSION_ID")
    home = import_module("agent.secret_scope").current_secret_scope_home()
    if (
        not route
        or not session_id
        or not canonical
        or read("HERMES_SESSION_PLATFORM") != "local"
        or home is None
        or Path(home) != root.parent.parent
        or Path(ctx.state.data_dir) != root
        or len(ctx.session_viewers()) != 1
    ):
        raise Refused("local_session_required")
    if (
        ctx.fork_origin()
        or ctx.turn_origin() is not None
        or ctx.current_cron_execution() is not None
        or ctx.in_delegated_child(include_subprocesses=True)
        or context.is_interrupted()
    ):
        raise Refused("origin_unavailable")
    legacy = [str(root), route, canonical]
    legacy_identity = hashlib.sha256(json.dumps(legacy).encode()).hexdigest()
    # Route/chat survive reset and compression; neither proves the current agent session.
    identity = hashlib.sha256(json.dumps(["session-v10", *legacy, session_id]).encode()).hexdigest()
    return Owner(root / "requests-v8", identity, session_id, route, legacy_identity)


def command_owner(ctx: Any, root: Path | None, session_id: Any, session_key: Any) -> Owner:
    bound = owner(ctx, root)
    if (session_id, session_key) != (bound.session, bound.route):
        raise Refused("owner_mismatch")
    return bound
