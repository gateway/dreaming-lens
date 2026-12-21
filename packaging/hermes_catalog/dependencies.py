"""Check host-managed packages without resolving, installing or changing them."""

from __future__ import annotations

import json
import re
from importlib import import_module, metadata
from pathlib import Path


class RuntimeUnavailable(Exception):
    """Missing, incompatible or unusable host packages; no raw diagnostics."""


def runtime_report() -> dict[str, str]:
    return {
        "status": "error",
        "category": "runtime_unavailable",
        "message": (
            "The host's OpenAI SDK or Pillow is missing, incompatible or unusable. "
            "Ask the Hermes operator to restore compatible host-managed packages using the "
            "reviewed plugin requirements, then reload the plugin through host controls. "
            "Dreaming Lens does not install or replace packages. Preserve private data and "
            "inspect existing request IDs before preparing any new paid request."
        ),
    }


def require_runtime(*, images: bool = False) -> None:
    """Use the manifest as the only bounds source; prereleases fail closed."""
    modules = {"openai": "openai", "pillow": "PIL.Image"}
    try:
        manifest = json.loads(Path(__file__).with_name("plugin.yaml").read_text())
        requirements = manifest["python_dependencies"]
        if not isinstance(requirements, list) or len(requirements) != len(modules):
            raise RuntimeUnavailable
        checked = set()
        for requirement in requirements:
            bounds = re.fullmatch(r"(openai|pillow)>=(\d+)(?:\.(\d+))?,<(\d+)", requirement)
            if bounds is None or bounds[1] in checked:
                raise RuntimeUnavailable
            name, major, minor, ceiling = bounds.groups()
            checked.add(name)
            if name == "pillow" and not images:
                continue
            release = re.fullmatch(
                r"(\d+)\.(\d+)(?:\.\d+)*(?:\.post\d+)?(?:\+[a-zA-Z0-9.]+)?",
                metadata.version(name),
            )
            if release is None or not (
                (int(major), int(minor or 0))
                <= (int(release[1]), int(release[2]))
                < (int(ceiling), 0)
            ):
                raise RuntimeUnavailable
        # Imports can fail even with valid distribution metadata (e.g. native Pillow).
        for name in checked:
            if name != "pillow" or images:
                import_module(modules[name])
    except Exception:
        raise RuntimeUnavailable from None
