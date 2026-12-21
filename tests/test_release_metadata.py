"""Keep installed CLI identity and marketplace cache versions tied to the package."""

import json
import tomllib
from pathlib import Path

import pytest

from openai_tools import cli

ROOT = Path(__file__).resolve().parents[1]


def test_shipped_version_matches_lock_manifests_and_cli(capsys):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    version = project["version"]
    locked = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    assert next(p["version"] for p in locked if p["name"] == project["name"]) == version
    for host in ("codex", "claude"):
        manifest = json.loads((ROOT / f"packaging/{host}/plugin.json").read_text())
        assert manifest["version"] == version
    with pytest.raises(SystemExit) as result:
        cli.main(["--version"])
    assert result.value.code == 0
    assert capsys.readouterr().out.strip() == f"dreaming-lens {version}"
