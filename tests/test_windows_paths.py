"""Windows path policy is exercised before resolution, content reads or writes."""

import json
from pathlib import Path

import pytest

from openai_tools import cli

WINDOWS_DRIVE = "C:"
WINDOWS_ROOT = WINDOWS_DRIVE + r"\sandbox\studio"
UNC_PREFIX = "\\" * 2


@pytest.mark.parametrize(
    "path",
    [
        UNC_PREFIX + r"server\share\art",
        UNC_PREFIX + "?" + "\\" + WINDOWS_ROOT + r"\art",
        WINDOWS_DRIVE + "art",
        r"\art",
        WINDOWS_ROOT + r"\file:secret",
        WINDOWS_ROOT + r"\NUL.png",
        WINDOWS_ROOT + r"\COM1",
        WINDOWS_ROOT + r"\LPT².png",
        WINDOWS_ROOT + r"\trailing.\file",
        WINDOWS_ROOT + r"\trailing \file",
        WINDOWS_ROOT + r"\..\outside",
        WINDOWS_ROOT + r"\a\CONOUT$",
    ],
)
def test_unsafe_windows_names_are_rejected(path):
    from openai_tools.windows_paths import check_name

    with pytest.raises(ValueError, match="Windows paths"):
        check_name(path)


def test_local_absolute_and_relative_unicode_names_are_accepted():
    from openai_tools.windows_paths import check_name

    check_name(WINDOWS_ROOT + r"\café 日本語\art.png")
    check_name(r"artwork\reference.png")


@pytest.mark.parametrize("kind", ["prompt", "image", "output", "state"])
def test_cli_rejects_redirect_before_preflight_reads(tmp_path, monkeypatch, capsys, kind):
    monkeypatch.setattr("sys.platform", "win32")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("synthetic-private-prompt")
    alias = tmp_path / "redirect"
    alias.symlink_to(outside, target_is_directory=True)
    arguments = [
        "image",
        "generate",
        "--prompt",
        "A painted night market",
        "--output-dir",
        str(tmp_path / "art"),
        "--dry-run",
    ]
    if kind == "prompt":
        arguments[2:4] = ["--prompt-file", str(alias / "private.txt")]
    elif kind == "image":
        arguments = ["image", "edit", "--image", str(alias / "private.txt"), *arguments[2:]]
    elif kind == "output":
        arguments[5] = str(alias / "art")
    else:
        monkeypatch.setenv("OPENAI_TOOLS_HOME", str(alias / "state"))
    assert cli.main(arguments) == 1
    output = capsys.readouterr()
    assert "reparse" in output.err
    assert "synthetic-private-prompt" not in output.out + output.err
    assert sorted(p.name for p in outside.iterdir()) == ["private.txt"]


def test_acl_failure_stops_before_prompt_read(tmp_path, monkeypatch, capsys):
    from openai_tools import windows_paths

    monkeypatch.setattr("sys.platform", "win32")

    def unsafe(paths):
        raise ValueError("Windows paths have unsafe permissions.")

    monkeypatch.setattr(windows_paths, "check_permissions", unsafe)
    prompt = tmp_path / "private.txt"
    prompt.write_text("synthetic-private-prompt")
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: pytest.fail("prompt read before ACL"))
    assert (
        cli.main(
            [
                "image",
                "generate",
                "--prompt-file",
                str(prompt),
                "--output-dir",
                str(tmp_path / "art"),
                "--dry-run",
            ]
        )
        == 1
    )
    assert "permissions" in capsys.readouterr().err


def test_local_keys_ignore_unrelated_unsafe_state_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setenv("OPENAI_TOOLS_HOME", "unrelated-relative-state")
    assert cli.main(["keys", "select", "windows"]) == 0
    assert json.loads(capsys.readouterr().out)["storage"] == "windows"


@pytest.mark.parametrize("exists,private", [(False, False), (True, True)])
def test_missing_private_path_checks_parent_integrity_not_parent_privacy(
    tmp_path, monkeypatch, exists, private
):
    from openai_tools import windows_paths

    target = tmp_path / "private"
    if exists:
        target.mkdir()
    checked = []
    monkeypatch.setattr(windows_paths, "check_permissions", checked.extend)
    windows_paths.check_paths([(target, True)])
    assert checked == [(target if exists else tmp_path, private)]


def test_session_start_without_image_list_is_supported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")
    assert (
        cli.main(
            [
                "sessions",
                "start",
                "--prompt",
                "A painted night market",
                "--output-dir",
                str(tmp_path / "art"),
                "--dry-run",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "dry_run"


def test_parent_manifest_artifact_redirect_is_rejected_before_read(tmp_path, monkeypatch):
    from openai_tools.images.lineage import parent_metadata

    monkeypatch.setattr("sys.platform", "win32")
    original = tmp_path / "original.png"
    original.write_bytes(b"retained-artifact")
    redirect = tmp_path / "redirect.png"
    redirect.symlink_to(original)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"schema_version": 5, "status": "complete", "images": [str(redirect)]})
    )
    with pytest.raises(ValueError, match="reparse"):
        parent_metadata(manifest, 1, (b"retained-artifact",))


def test_missing_parent_artifact_fails_safely_without_creating_it(tmp_path, monkeypatch):
    from openai_tools.images.lineage import parent_metadata

    monkeypatch.setattr("sys.platform", "win32")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"schema_version": 5, "status": "complete", "images": ["missing.png"]})
    )
    with pytest.raises(FileNotFoundError):
        parent_metadata(manifest, 1, (b"retained-artifact",))
    assert not (tmp_path / "missing.png").exists()


def test_inspection_manifest_redirect_is_rejected_before_read(tmp_path, monkeypatch):
    from openai_tools.images.inspection import _evidence

    monkeypatch.setattr("sys.platform", "win32")
    private = tmp_path / "private-evidence.json"
    private.write_text("private")
    (tmp_path / "manifest.json").symlink_to(private)
    with pytest.raises(ValueError, match="reparse"):
        _evidence(tmp_path / "original.png", "unused")


@pytest.mark.parametrize("after", [0, 4])
def test_windows_watch_cursor_is_numeric_not_an_inspection_path(monkeypatch, after):
    from openai_tools import jobs

    monkeypatch.setattr("sys.platform", "win32")
    seen = []
    monkeypatch.setattr(jobs.commands, "run", lambda args, client: seen.append(args.after) or 0)
    assert cli.main(["jobs", "watch", "synthetic-job", "--after", str(after)]) == 0
    assert seen == [after]
