"""Keep installed CLI identity and marketplace cache versions tied to the package."""

import json
import tomllib
from pathlib import Path

import pytest

from openai_tools import cli

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_README = ROOT / "packaging/public/README.md"
if not PUBLIC_README.is_file():
    PUBLIC_README = ROOT / "README.md"
NATIVE_PUBLIC_SHA = "a9c4a227d56732ec89cce8386f4289329448d956"


def test_shipped_version_matches_lock_manifests_and_cli(capsys):
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    locked = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
    assert next(p["version"] for p in locked if p["name"] == project["name"]) == version
    for host in ("codex", "claude"):
        manifest = json.loads((ROOT / f"packaging/{host}/plugin.json").read_text(encoding="utf-8"))
        assert manifest["version"] == version
    with pytest.raises(SystemExit) as result:
        cli.main(["--version"])
    assert result.value.code == 0
    assert capsys.readouterr().out.strip() == f"dreaming-lens {version}"


@pytest.mark.parametrize(
    "host,commands",
    [
        (
            "claude",
            (
                "claude plugin install dreaming-lens --marketplace gateway/dreaming-lens"
                " --scope user",
                "claude plugin marketplace add gateway/dreaming-lens --scope user",
                "claude plugin install dreaming-lens@dreaming-lens --scope user",
                "claude plugin list --json",
            ),
        ),
        (
            "codex",
            (
                "codex plugin marketplace add gateway/dreaming-lens --json",
                "codex plugin add dreaming-lens@dreaming-lens --json",
                "codex plugin list --json",
            ),
        ),
        (
            "hermes_catalog",
            (
                "hermes plugins install 'https://github.com/gateway/dreaming-lens.git"
                f"#plugins/dreaming-lens' --ref {NATIVE_PUBLIC_SHA} --no-enable",
                "hermes plugins list",
                "hermes plugins enable dreaming-lens",
                "hermes plugins config dreaming-lens",
            ),
        ),
    ],
)
def test_public_quickstart_and_host_guides_keep_the_same_install_commands(host, commands):
    public = PUBLIC_README.read_text(encoding="utf-8")
    guide = (
        (ROOT / f"packaging/{host}/README.md")
        .read_text(encoding="utf-8")
        .replace("FULL_DEV13_PUBLIC_SHA", NATIVE_PUBLIC_SHA)
    )
    for command in commands:
        assert command in public
        assert command in guide


def test_native_guide_selects_current_preview_from_immutable_release_pin():
    guide = (ROOT / "packaging/hermes_catalog/README.md").read_text(encoding="utf-8")
    public = PUBLIC_README.read_text(encoding="utf-8")
    assert "preview `0.3.0-dev.13`" in guide
    assert (
        "hermes plugins install 'https://github.com/gateway/dreaming-lens.git"
        "#plugins/dreaming-lens' --ref FULL_DEV13_PUBLIC_SHA --no-enable"
    ) in guide
    assert "full 40-character public" in guide
    assert "https://github.com/gateway/dreaming-lens/releases" in guide
    assert "dev.12" not in guide
    assert "unreleased" not in guide
    assert "`0.3.0-dev.13`" in public
    assert "dev.12" not in public
    assert "unreleased" not in public
