"""Setup readiness through built registrations; no host or provider execution."""

import importlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_hermes_catalog import catalog as catalog
from test_hermes_catalog import load_plugin, register
from test_hermes_catalog_boundaries import native_workflow as native_workflow
from test_hermes_catalog_boundaries import preview


def test_registration_does_not_read_dynamic_profile_directory(catalog, monkeypatch):
    class UnboundState:
        @property
        def data_dir(self):
            pytest.fail("Registration has no bound profile; defer its path lookup")

    register(load_plugin(catalog, monkeypatch), SimpleNamespace(state=UnboundState()))


@pytest.mark.parametrize("profile", ["profile with spaces", "profil café 日本語", "nested/profile"])
def test_registered_entries_follow_active_profile_without_credentials(native_workflow, profile):
    w = native_workflow
    first = w.create()
    other = w.create(profile)
    # One registration survives profile rebinding; use its original entry points.
    other.tools = first.tools
    other.commands = first.commands
    initial = preview(first, w)
    rebound = preview(other, w)
    assert initial["state"] == rebound["state"] == "preview"
    assert initial["id"] != rebound["id"]
    for host in (first, other):
        result = initial if host is first else rebound
        root = Path(host.scope["home"]) / "plugin-data/lens/requests-v8"
        assert (root / "requests.sqlite3").is_file()
        assert w.call(host, "status", {"id": result["id"]})["state"] == "preview"
        assert w.command(host, "cancel", result["id"])["state"] == "cancelled"
    assert w.call(other, "status", {"id": initial["id"]})["category"] == "request_unavailable"
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize("flavour", ["posix", "windows"])
def test_built_owner_accepts_native_absolute_profile_paths(native_workflow, monkeypatch, flavour):
    from pathlib import PurePosixPath, PureWindowsPath

    w = native_workflow
    host = w.create()
    access = importlib.import_module(w.plugin.__package__ + ".access")
    path_type = PureWindowsPath if flavour == "windows" else PurePosixPath
    home = (
        PureWindowsPath("D:", "/", "profiles", "Profile café")
        if flavour == "windows"
        else PurePosixPath("/profiles/café")
    )
    assert home.is_absolute()
    if flavour == "windows":
        assert home.drive == "D:"
    root = home / "plugin-data" / "dreaming-lens"
    monkeypatch.setattr(access, "Path", path_type)
    host.scope["secret_home"] = str(home)
    ctx = SimpleNamespace(**{**vars(host.ctx), "state": SimpleNamespace(data_dir=str(root))})
    with w.bind(host.scope):
        assert access.owner(ctx, root).root == root / "requests-v8"
        with pytest.raises(access.Refused, match="host_context_unavailable"):
            access.owner(ctx, path_type("relative/plugin-data/dreaming-lens"))
    assert not w.reads and not w.requests


def test_host_storage_property_failure_is_safe_at_registration(catalog, monkeypatch):
    class BrokenState:
        @property
        def data_dir(self):
            raise OSError("private-registration-canary")

    tools, _ = register(load_plugin(catalog, monkeypatch), SimpleNamespace(state=BrokenState()))
    result = json.loads(tools["dreaming_lens_preflight"].handler({}))
    assert result["category"] == "host_context_unavailable"
    assert "private-registration-canary" not in json.dumps(result)


def test_prepare_and_cancel_without_configuring_key(native_workflow):
    w = native_workflow
    host = w.create()
    host.scope["key"] = None
    prepared = preview(host, w)
    assert prepared["state"] == "preview"
    assert prepared["parameters"]["size"] == "2048x1152"
    assert "original_path" not in prepared
    assert w.command(host, "cancel", prepared["id"])["state"] == "cancelled"
    assert w.command(host, "approve", prepared["id"])["state"] == "cancelled"
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize("kind", ["mode", "symlink", "hardlink"])
@pytest.mark.skipif(os.name == "nt", reason="POSIX modes and link fixtures")
def test_unsafe_storage_has_private_actionable_guidance(native_workflow, tmp_path, kind):
    w = native_workflow
    host = w.create()
    prepared = preview(host, w)
    root = Path(host.scope["home"]) / "plugin-data/lens/requests-v8"
    database = root / "requests.sqlite3"
    if kind == "mode":
        root.chmod(0o755)
    elif kind == "symlink":
        database.rename(root / "saved.sqlite3")
        database.symlink_to(root / "saved.sqlite3")
    else:
        os.link(database, tmp_path / "alias.sqlite3")
    result = w.command(host, "cancel", prepared["id"])
    assert result["category"] == "unsafe_storage"
    assert "owner" in result["message"] and "0700" in result["message"]
    assert "Do not delete" in result["message"]
    assert host.scope["home"] not in json.dumps(result)
    assert not w.reads and not w.requests


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin", "freebsd"])
@pytest.mark.parametrize("failure", [ValueError, PermissionError, OSError])
def test_storage_owner_failures_are_sanitized_and_platform_specific(
    native_workflow, monkeypatch, caplog, platform, failure
):
    w = native_workflow
    host = w.create()
    state = importlib.import_module(w.plugin.__package__ + ".state")
    workflow = importlib.import_module(w.plugin.__package__ + ".workflow")
    monkeypatch.setattr(workflow, "sys", SimpleNamespace(platform=platform))

    def fail(path):
        raise failure("private-path-and-key-canary")

    monkeypatch.setattr(state.storage, "private_directory", fail)
    result = preview(host, w)
    assert result["category"] in {"unsafe_storage", "storage_unavailable"}
    message = result["message"]
    assert ("Windows" in message) == (platform == "win32")
    assert ("0700" in message) == (platform != "win32")
    assert "Do not delete" in message and "status" in message
    assert "private-path-and-key-canary" not in json.dumps(result) + caplog.text
    assert host.scope["home"] not in json.dumps(result)
    assert not w.reads and not w.requests and not w.prompts


@pytest.mark.parametrize(
    "home", ["\\" * 2 + r"server\share\profile", "C:" + r"\sandbox\bad:stream"]
)
def test_windows_unsupported_home_uses_existing_path_owner(native_workflow, monkeypatch, home):
    w = native_workflow
    host = w.create()
    state = importlib.import_module(w.plugin.__package__ + ".state")
    workflow = importlib.import_module(w.plugin.__package__ + ".workflow")
    paths = importlib.import_module(w.plugin.__package__ + ".runtime.windows_paths")
    monkeypatch.setattr(workflow, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(state.storage, "private_directory", lambda path: paths.check_name(home))
    result = preview(host, w)
    assert result["category"] == "unsafe_storage"
    assert "Windows" in result["message"] and "current user's home" in result["message"]
    assert home not in json.dumps(result)
    assert not w.reads and not w.requests


def test_windows_name_validation_precedes_filesystem_probes(native_workflow, monkeypatch):
    w = native_workflow
    host = w.create()
    state = importlib.import_module(w.plugin.__package__ + ".state")
    paths = importlib.import_module(w.plugin.__package__ + ".runtime.windows_paths")
    monkeypatch.setattr(state, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(
        state.storage, "private_directory", lambda path: paths.check_name("\\" * 2 + "server")
    )

    def forbidden(path):
        pytest.fail("Invalid Windows storage must be refused before a filesystem probe")

    with monkeypatch.context() as probes:
        probes.setattr(Path, "is_symlink", forbidden)
        probes.setattr(Path, "exists", forbidden)
        result = preview(host, w)
    assert result["category"] == "unsafe_storage"
    assert not w.reads and not w.requests


def test_windows_outside_user_profile_refuses_before_acl_access(native_workflow, monkeypatch):
    w = native_workflow
    host = w.create()
    state = importlib.import_module(w.plugin.__package__ + ".state")
    workflow = importlib.import_module(w.plugin.__package__ + ".workflow")
    paths = importlib.import_module(w.plugin.__package__ + ".runtime.windows_paths")
    monkeypatch.setattr(workflow, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(paths, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(Path, "home", lambda: Path(host.scope["home"]) / "different-user")
    monkeypatch.setattr(
        state.storage, "private_directory", lambda path: paths.check_permissions([(path, True)])
    )
    result = preview(host, w)
    assert result["category"] == "unsafe_storage"
    assert "local profile" in result["message"]
    assert host.scope["home"] not in json.dumps(result)
    assert not w.reads and not w.requests
