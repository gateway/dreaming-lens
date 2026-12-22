"""Explicit bootstrap preservation and credential boundaries, without network or keys."""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/setup/scripts/setup.py"
spec = importlib.util.spec_from_file_location("plugin_setup", SCRIPT)
setup = importlib.util.module_from_spec(spec)
previous_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
spec.loader.exec_module(setup)
sys.dont_write_bytecode = previous_bytecode


def write_bundle(runtime, content=b"offline wheel fixture"):
    runtime.mkdir(exist_ok=True)
    wheel = runtime / "openai_tools_images-0.2.1-py3-none-any.whl"
    wheel.write_bytes(content)
    (runtime / "requirements.txt").write_text("offline-fixture==1\n")
    files = {p.name: setup.checksum(p) for p in (wheel, runtime / "requirements.txt")}
    identity = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    (runtime / "manifest.json").write_text(json.dumps({"identity": identity, "files": files}))
    return identity


@pytest.fixture
def installation(tmp_path, monkeypatch):
    runtime = tmp_path / "plugin runtime"
    write_bundle(runtime)
    calls = []

    def run(arguments, environment):
        calls.append((arguments, environment))
        if "venv" in arguments:
            target = Path(arguments[-1]) / "bin"
            target.mkdir(parents=True)
            executable = target / "openai-tools"
            executable.write_text(
                "#!/bin/sh\nexec " + sys.executable + " -c 'import json,os,sys; "
                'print(json.dumps({"arguments":sys.argv[1:], '
                '"home":os.environ.get("OPENAI_TOOLS_HOME")}))\' "$@"\n'
            )
            executable.chmod(0o700)

    monkeypatch.setattr(setup, "run", run)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-generation-sentinel")
    monkeypatch.delenv("OPENAI_TOOLS_HOME", raising=False)
    monkeypatch.setenv("UV_INDEX_URL", "https://untrusted.invalid/private-index")
    return runtime, tmp_path / "private lens café", calls


def test_explicit_install_refresh_and_uninstall_preserve_state_and_old_runtime(installation):
    runtime, home, calls = installation
    launcher = setup.install(home, runtime, "uv")
    assert len(calls) == 4
    assert all("OPENAI_API_KEY" not in env and "UV_INDEX_URL" not in env for _, env in calls)
    assert "--require-hashes" in calls[1][0] and "--no-deps" in calls[2][0]
    old_identity = setup.bundle(runtime)[0]
    state = home / "state"
    state.mkdir()
    original = state / "original.png"
    original.write_bytes(b"preserve original")
    setup.install(home, runtime, "uv")
    assert len(calls) == 4
    write_bundle(runtime, b"new offline wheel fixture")
    setup.install(home, runtime, "uv")
    assert len(calls) == 8
    assert (home / "runtime" / old_identity / "bin/openai-tools").is_file()
    for path in runtime.iterdir():
        path.unlink()
    runtime.rmdir()
    result = subprocess.run([str(launcher), "doctor"], capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == {"arguments": ["doctor"], "home": str(state)}
    env = {**os.environ, "OPENAI_TOOLS_HOME": str(home / "previous-state")}
    result = subprocess.run(
        [str(launcher), "--version"], env=env, capture_output=True, text=True, check=True
    )
    assert json.loads(result.stdout)["home"] == str(home / "previous-state")
    assert original.read_bytes() == b"preserve original"
    assert launcher.stat().st_mode & 0o777 == 0o700


def test_tampered_bundle_fails_before_installing_or_creating_home(installation):
    runtime, home, calls = installation
    (runtime / "requirements.txt").write_text("unexpected dependency\n")
    with pytest.raises(ValueError, match="checksum mismatch"):
        setup.install(home, runtime, "uv")
    assert calls == [] and not home.exists()


@pytest.mark.parametrize(
    "name",
    [
        ".setup.lock",
        "bin",
        "runtime",
        "bin/openai-tools",
        "bin/.launcher.sha256",
        "bin/dreaming-lens",
        "bin/.dreaming-lens.sha256",
    ],
)
def test_setup_refuses_symlinks_and_preserves_outside_target(installation, tmp_path, name):
    runtime, home, calls = installation
    outside = tmp_path / "outside"
    outside.write_bytes(b"keep")
    link = home / name
    link.parent.mkdir(parents=True)
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        setup.install(home, runtime, "uv")
    assert outside.read_bytes() == b"keep" and calls == []


def test_setup_preserves_modified_launcher_and_incomplete_environment(installation):
    runtime, home, calls = installation
    launcher = setup.install(home, runtime, "uv")
    launcher.write_text("user customization\n")
    with pytest.raises(ValueError, match="modified launcher"):
        setup.install(home, runtime, "uv")
    assert launcher.read_text() == "user customization\n" and len(calls) == 4
    launcher.unlink()
    identity = setup.bundle(runtime)[0]
    (home / "runtime" / identity / ".ready").unlink()
    with pytest.raises(ValueError, match="Incomplete runtime retained"):
        setup.install(home, runtime, "uv")
    assert len(calls) == 4


def test_setup_rejects_ready_marker_symlink(installation, tmp_path):
    runtime, home, calls = installation
    setup.install(home, runtime, "uv")
    ready = home / "runtime" / setup.bundle(runtime)[0] / ".ready"
    ready.unlink()
    outside = tmp_path / "outside"
    outside.write_text("keep")
    ready.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        setup.install(home, runtime, "uv")
    assert outside.read_text() == "keep" and len(calls) == 4


@pytest.mark.parametrize("changed", ["bin", "entrypoint", "permission"])
def test_completed_runtime_reuse_rejects_redirected_or_unusable_entrypoint(installation, changed):
    runtime, home, calls = installation
    setup.install(home, runtime, "uv")
    target = home / "runtime" / setup.bundle(runtime)[0]
    executable = target / "bin/openai-tools"
    if changed == "permission":
        executable.chmod(0o600)
    else:
        path = target / "bin" if changed == "bin" else executable
        outside = home / "outside-runtime"
        path.rename(outside)
        path.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink|executable"):
        setup.install(home, runtime, "uv")
    assert len(calls) == 4


def test_subprocess_failure_does_not_expose_output_or_credentials(monkeypatch):
    monkeypatch.setattr(
        setup.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(a, 1, b"private", b"private"),
    )
    with pytest.raises(ValueError, match="Runtime setup command failed") as error:
        setup.run(["uv", "venv"], {})
    assert "private" not in str(error.value)


def test_new_runtime_failure_keeps_old_launcher_worker_and_state(installation, monkeypatch):
    runtime, home, calls = installation
    launcher = setup.install(home, runtime, "uv")
    old_launcher = launcher.read_bytes()
    old_runtime = home / "runtime" / setup.bundle(runtime)[0]
    state = home / "state"
    state.mkdir()
    (state / "original.png").write_bytes(b"preserve")
    write_bundle(runtime, b"new version")

    def fail(arguments, environment):
        raise ValueError("Runtime setup command failed")

    monkeypatch.setattr(setup, "run", fail)
    with pytest.raises(ValueError, match="setup command failed"):
        setup.install(home, runtime, "uv")
    assert launcher.read_bytes() == old_launcher
    assert (old_runtime / ".ready").is_file()
    assert (state / "original.png").read_bytes() == b"preserve"
    result = subprocess.run([str(launcher), "--version"], capture_output=True, check=True)
    assert json.loads(result.stdout)["arguments"] == ["--version"]
    assert home.stat().st_mode & 0o777 == 0o700 and len(calls) == 4


def test_public_launcher_and_legacy_launcher_share_runtime_and_preserve_key(
    installation, monkeypatch
):
    from openai_tools import credentials

    runtime, home, calls = installation
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    stored = {(credentials.SERVICE, credentials.ACCOUNT): "synthetic-key-preservation-sentinel"}
    reads = []

    class Backend:
        def get_password(self, service, account):
            reads.append((service, account))
            return stored[(service, account)]

    monkeypatch.setattr(credentials, "_backend", Backend)
    credentials.select_storage("keychain")
    launcher = setup.install(home, runtime, "uv")
    assert launcher.name == "dreaming-lens"
    legacy = home / "bin/openai-tools"
    assert legacy.read_bytes() == launcher.read_bytes()
    assert reads == []
    write_bundle(runtime, b"new runtime fixture")
    assert setup.install(home, runtime, "uv") == launcher
    assert legacy.read_bytes() == launcher.read_bytes()
    assert reads == []
    assert credentials.resolve_key() == "synthetic-key-preservation-sentinel"
    assert reads == [("openai-tools", "OPENAI_API_KEY")]
    for executable in (launcher, legacy):
        result = subprocess.run([str(executable), "--version"], capture_output=True, check=True)
        assert json.loads(result.stdout)["home"] == str(home / "state")


@pytest.mark.parametrize("name", ["dreaming-lens", ".dreaming-lens.sha256"])
def test_public_launcher_conflict_does_not_replace_legacy_install(installation, name):
    runtime, home, calls = installation
    setup.install(home, runtime, "uv")
    legacy = home / "bin/openai-tools"
    before = legacy.read_bytes()
    conflict = home / "bin" / name
    conflict.write_text("user customization\n")
    write_bundle(runtime, b"new runtime fixture")
    with pytest.raises(ValueError, match="modified launcher"):
        setup.install(home, runtime, "uv")
    assert conflict.read_text() == "user customization\n"
    assert legacy.read_bytes() == before
    assert len(calls) == 4


@pytest.mark.parametrize("storage", ["file", "keychain"])
def test_refresh_preserves_explicit_storage_choice_and_file_record(installation, storage):
    from openai_tools import credential_file, credentials

    runtime, home, calls = installation
    credentials.save_key("synthetic-upgrade-key")
    credentials.select_storage(storage)
    settings = Path.home() / ".config/dreaming-lens/credentials.json"
    before = settings.read_bytes()
    setup.install(home, runtime, "uv")
    write_bundle(runtime, b"new runtime fixture")
    setup.install(home, runtime, "uv")
    assert settings.read_bytes() == before
    assert credential_file.load().storage == storage
    assert credential_file.load().key == "synthetic-upgrade-key"


def test_requirements_checksum_is_exact_even_after_git_crlf_conversion(installation):
    runtime, home, calls = installation
    requirements = runtime / "requirements.txt"
    requirements.write_bytes(requirements.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="checksum mismatch"):
        setup.install(home, runtime, "uv")
    assert calls == [] and not home.exists()


def test_setup_lock_is_nonblocking_and_retains_existing_lock(installation):
    runtime, home, calls = installation
    home.mkdir()
    lock = home / ".setup.lock"
    lock.mkdir()
    with pytest.raises(ValueError, match="Setup may be running"):
        setup.install(home, runtime, "uv")
    assert lock.is_dir() and calls == []


def test_posix_existing_lock_file_upgrades_and_contention_is_nonblocking(installation):
    import fcntl

    runtime, home, calls = installation
    home.mkdir()
    lock = home / ".setup.lock"
    lock.write_bytes(b"legacy lock file")
    before = lock.stat().st_ino
    setup.install(home, runtime, "uv")
    assert lock.read_bytes() == b"legacy lock file" and lock.stat().st_ino == before
    with lock.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match="Setup may be running"):
            setup.install(home, runtime, "uv")
        contender = subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import runpy,sys; from pathlib import Path; "
                "runpy.run_path(sys.argv[1])['install']"
                "(Path(sys.argv[2]), Path(sys.argv[3]), 'uv')",
                str(SCRIPT),
                str(home),
                str(runtime),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert contender.returncode == 1 and "Setup may be running" in contender.stderr
    setup.install(home, runtime, "uv")
    assert len(calls) == 4


def test_windows_acl_helper_keeps_os_metadata_and_pins_inbox_modules(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(setup.sys, "platform", "win32")
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path / "Windows"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "application data"))
    monkeypatch.setenv("PSMODULEPATH", "incompatible-parent-modules")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-do-not-inherit")
    monkeypatch.setenv("UV_INDEX_URL", "untrusted-index")
    monkeypatch.setattr(setup, "run", lambda arguments, environment: calls.append(environment))
    setup.safe_directory(tmp_path / "private directory")
    assert calls[0]["APPDATA"] == str(tmp_path / "application data")
    assert calls[0]["PSMODULEPATH"] == str(
        tmp_path / "Windows/System32/WindowsPowerShell/v1.0/Modules"
    )
    assert "OPENAI_API_KEY" not in calls[0] and "UV_INDEX_URL" not in calls[0]


def test_windows_launcher_limits_console_suppression_to_image_and_job_commands(monkeypatch):
    monkeypatch.setattr(setup.sys, "platform", "win32")
    launcher = setup.launcher_bytes("synthetic-runtime").decode()
    policy = "$args.Count -gt 0 -and $args[0] -in @('image', 'jobs', 'sessions')"
    assert "$start.CreateNoWindow = " + policy in launcher
    assert "$start.UseShellExecute = $false" in launcher
    assert "RedirectStandardInput" not in launcher and "RedirectStandardError" not in launcher


@pytest.mark.parametrize("marker", ["different-identity", ""])
def test_stale_runtime_receipt_is_rejected_without_reinstalling(installation, marker):
    runtime, home, calls = installation
    launcher = setup.install(home, runtime, "uv")
    before = launcher.read_bytes()
    ready = home / "runtime" / setup.bundle(runtime)[0] / ".ready"
    ready.write_text(marker)
    with pytest.raises(ValueError, match="marker or executable invalid"):
        setup.install(home, runtime, "uv")
    assert ready.read_text() == marker and launcher.read_bytes() == before
    assert len(calls) == 4


def test_rollback_reuses_retained_runtime_and_preserves_newer_one(installation):
    runtime, home, calls = installation
    launcher = setup.install(home, runtime, "uv")
    original = launcher.read_bytes()
    old_identity = setup.bundle(runtime)[0]
    write_bundle(runtime, b"incompatible same-version wheel")
    new_identity = setup.bundle(runtime)[0]
    setup.install(home, runtime, "uv")
    assert launcher.read_bytes() != original and len(calls) == 8
    write_bundle(runtime)
    setup.install(home, runtime, "uv")
    assert launcher.read_bytes() == original and len(calls) == 8
    assert {path.name for path in (home / "runtime").iterdir()} == {old_identity, new_identity}


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
def test_setup_handoff_preserves_environment_key_without_store_access(
    tmp_path, monkeypatch, capsys, platform
):
    from openai_tools import credentials

    home = tmp_path / "application"
    launcher = home / "bin/dreaming-lens"
    monkeypatch.setattr(setup.sys, "platform", platform)
    monkeypatch.setattr(setup.os, "umask", lambda mask: 0o077)
    monkeypatch.setattr(setup, "install", lambda *args: launcher)
    monkeypatch.setattr(setup.sys, "argv", ["setup.py", "--home", str(home), "--uv", "fake"])
    monkeypatch.setattr(credentials, "_backend", lambda: pytest.fail("unexpected OS access"))
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-existing-environment")
    assert setup.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["executable"] == str(launcher)
    assert "Dreaming Lens owns" in report["note"]
    assert "OPENAI_API_KEY" in report["note"] and "keys status reads" in report["note"]
    assert "synthetic-existing-environment" not in json.dumps(report)
    assert os.environ["OPENAI_API_KEY"] == "synthetic-existing-environment"


@pytest.mark.parametrize("platform", ["darwin", "linux", "win32"])
def test_portable_discovery_is_keyless_but_explicit_status_reads_selected_os_store(
    monkeypatch, capsys, platform
):
    from openai_tools import cli, credentials

    monkeypatch.setattr(credentials.sys, "platform", platform)
    storage = "windows" if platform == "win32" else "keychain"
    monkeypatch.setattr(credentials, "_backend", lambda: pytest.fail("unexpected OS access"))
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-existing-environment")
    assert cli.main(["keys", "select", storage]) == 0
    capsys.readouterr()
    for arguments in (["--version"], ["keys", "select", "--help"]):
        with pytest.raises(SystemExit) as result:
            cli.main(arguments)
        assert result.value.code == 0
        capsys.readouterr()
    assert cli.main(["doctor"]) == 0
    assert json.loads(capsys.readouterr().out)["stored_key"] == "not_checked"
    assert credentials.resolve_key() == "synthetic-existing-environment"
    reads = []

    class Store:
        def get_password(self, service, account):
            reads.append((service, account))
            return "synthetic-stored-secret"

    monkeypatch.setattr(credentials, "_backend", Store)
    assert cli.main(["keys", "status"]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["stored_key"] == "present"
    assert reads == [
        (
            credentials.WINDOWS_SERVICE if platform == "win32" else credentials.SERVICE,
            credentials.ACCOUNT,
        )
    ]
    assert "synthetic-stored-secret" not in output
