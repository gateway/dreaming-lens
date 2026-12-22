"""Inspect the materialized files expected from editable skill sources."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def skill_files(source):
    spec = importlib.util.spec_from_file_location("skill_sync", ROOT / "scripts/sync_skills.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.canonical_files(source)
