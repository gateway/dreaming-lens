"""Windows diagnostics and dry runs remain keyless after enabling native jobs."""

import json

import pytest

from openai_tools import cli, credential_file


@pytest.mark.parametrize(
    "arguments",
    [
        ["doctor"],
        [
            "image",
            "generate",
            "--prompt",
            "A painted night market",
            "--output-dir",
            "art",
            "--dry-run",
        ],
        [
            "sessions",
            "start",
            "--prompt",
            "A painted night market",
            "--output-dir",
            "art",
            "--dry-run",
        ],
    ],
)
def test_windows_keyless_commands_leave_no_state(tmp_path, monkeypatch, capsys, arguments):
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "state café"))

    def forbidden(*args, **kwargs):
        pytest.fail("Windows preflight must not access credentials or providers")

    monkeypatch.setattr(credential_file, "load", forbidden)
    monkeypatch.setattr(cli, "ImageClient", forbidden)
    assert cli.main(arguments) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] in {"ready", "dry_run"}
    if arguments == ["doctor"]:
        assert report["windows_scope"] == "native_jobs_and_local_storage"
        assert report["stored_key"] == "not_checked"
    assert list(tmp_path.iterdir()) == []


def test_doctor_missing_drive_or_root_stops_without_loop(monkeypatch):
    from pathlib import Path

    from openai_tools.configuration import _check_path

    monkeypatch.setattr(Path, "exists", lambda self: False)
    with pytest.raises(ValueError, match="drive or filesystem root"):
        _check_path(Path("/missing-root/never-created"), directory=True)


def test_git_bash_uses_process_policy_that_honors_machine_policy():
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "skills/setup/scripts/setup.sh"
    assert "-ExecutionPolicy RemoteSigned" in script.read_text()
    assert "-ExecutionPolicy Bypass" not in script.read_text()
