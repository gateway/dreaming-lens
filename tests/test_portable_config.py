"""Portable configuration stays explicit and leaves legacy project history in place."""

import json

from openai_tools import cli


def test_portable_home_is_absolute_and_overrides_only_implicit_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "private café"))
    monkeypatch.delenv("OPENAI_TOOLS_ACCOUNTING_DB", raising=False)
    monkeypatch.delenv("OPENAI_TOOLS_JOBS_DIR", raising=False)
    assert cli.main(["doctor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["paths"]["accounting_db"] == str(tmp_path / "private café/accounting.sqlite3")
    assert report["paths"]["jobs_dir"] == str(tmp_path / "private café/jobs")
    assert not (tmp_path / "private café").exists()
    monkeypatch.setenv("OPENAI_TOOLS_HOME", "relative")
    assert cli.main(["doctor"]) == 1
    assert "absolute" in capsys.readouterr().err


def test_legacy_paths_and_explicit_overrides_remain_unchanged(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_TOOLS_HOME", raising=False)
    monkeypatch.delenv("OPENAI_TOOLS_ACCOUNTING_DB", raising=False)
    monkeypatch.delenv("OPENAI_TOOLS_JOBS_DIR", raising=False)
    assert cli.main(["accounting", "status"]) == 0
    capsys.readouterr()
    legacy = tmp_path / ".openai-tools/accounting.sqlite3"
    original = legacy.read_bytes()
    portable = tmp_path / "portable"
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(portable))
    monkeypatch.setenv("OPENAI_TOOLS_ACCOUNTING_DB", str(legacy))
    assert cli.main(["doctor", "--jobs-dir", str(tmp_path / "old jobs")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["paths"]["accounting_db"] == str(legacy)
    assert report["paths"]["jobs_dir"] == str(tmp_path / "old jobs")
    assert legacy.read_bytes() == original
    assert not portable.exists()


def test_doctor_is_keyless_private_and_detects_collisions(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_API_KEY", "sensitive-token")
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("OPENAI_TOOLS_ACCOUNTING_DB", raising=False)
    assert cli.main(["doctor"]) == 0
    output = capsys.readouterr().out
    assert "sensitive-token" not in output
    assert json.loads(output)["api_key_configured"] is True
    collision = tmp_path / "file"
    collision.write_text("retained")
    assert cli.main(["doctor", "--jobs-dir", str(collision)]) == 1
    assert collision.read_text() == "retained"
    assert "directory" in capsys.readouterr().err


def test_windows_storage_is_available_without_provider_access(monkeypatch, capsys):
    monkeypatch.setattr("sys.platform", "win32")
    assert cli.main(["accounting", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["totals"]["runs"] == 0


def test_persistent_environment_overrides_require_absolute_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "home"))
    for name, flag in (
        ("OPENAI_TOOLS_ACCOUNTING_DB", "--accounting-db"),
        ("OPENAI_TOOLS_JOBS_DIR", "--jobs-dir"),
    ):
        monkeypatch.setenv(name, "relative-private-path")
        assert cli.main(["doctor"]) == 1
        assert name in capsys.readouterr().err
        assert (
            cli.main(
                [
                    "doctor",
                    flag,
                    str(tmp_path / ("ledger" if flag == "--accounting-db" else "jobs")),
                ]
            )
            == 0
        )
        capsys.readouterr()
        monkeypatch.delenv(name)


def test_relative_cli_flags_override_environment_and_resolve_once(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "unused home"))
    monkeypatch.setenv("OPENAI_TOOLS_JOBS_DIR", str(tmp_path / "unused jobs"))
    monkeypatch.setenv("OPENAI_TOOLS_ACCOUNTING_DB", str(tmp_path / "unused ledger"))
    assert cli.main(["doctor", "--jobs-dir", "old jobs", "--accounting-db", "old ledger"]) == 0
    paths = json.loads(capsys.readouterr().out)["paths"]
    assert paths["jobs_dir"] == str(tmp_path / "old jobs")
    assert paths["accounting_db"] == str(tmp_path / "old ledger")
    assert not list(tmp_path.iterdir())
