"""Exercise the built native plugin with host stubs, never Hermes itself."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SECRET = "DREAMING_LENS_OPENAI_API_KEY"


def sdk_backend():
    import openai

    return __import__(
        next(
            base.__module__.split(".")[0]
            for base in openai.DefaultHttpxClient.__mro__
            if base.__module__.split(".")[0] in {"httpx", "httpx2"}
        )
    )


@pytest.fixture
def catalog(tmp_path):
    destination = tmp_path / "native café"
    result = subprocess.run(
        [
            "make",
            "hermes-catalog-plugin",
            f"HERMES_CATALOG_DIR={destination}",
            f"PLUGIN_PYTHON={sys.executable}",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    return destination / "plugins/dreaming-lens"


def load_plugin(catalog, monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    spec = importlib.util.spec_from_file_location("catalog_fixture", catalog / "__init__.py")
    plugin = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, plugin)
    spec.loader.exec_module(plugin)
    return plugin


def register(plugin, context=None):
    tools, skills = {}, {}

    def tool(*, name, toolset, schema, handler, **kwargs):
        tools[name] = SimpleNamespace(schema=schema, handler=handler, options=kwargs)

    ctx = context or SimpleNamespace(
        fork_origin=lambda: "",
        turn_origin=lambda: None,
        in_delegated_child=lambda **kwargs: False,
        current_cron_execution=lambda: None,
    )
    ctx.register_tool = tool
    ctx.register_skill = lambda name, path, description: skills.setdefault(name, path)
    plugin.register(ctx)
    return tools, skills


def test_native_build_registers_bounded_workflow_and_safe_skills(catalog, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Registration must not resolve credentials")

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=forbidden, get_secret=forbidden),
    )
    tools, skills = register(load_plugin(catalog, monkeypatch))
    assert set(tools) == {
        "dreaming_lens_connection_check",
        "dreaming_lens_preflight",
        "dreaming_lens_status",
        "dreaming_lens_accounting",
    }
    assert set(skills) == {"setup", "create", "prompt"}
    assert all(path.is_file() for path in skills.values())
    manifest = json.loads((catalog / "plugin.yaml").read_text())
    assert manifest["config_schema"]["api_key"] == {
        "type": "secret",
        "env": SECRET,
        "label": "OpenAI API key",
        "description": "Dedicated OpenAI API key; API usage is billed separately.",
    }
    assert manifest["provides_tools"] == list(tools)
    assert manifest["provides_hooks"] == []
    assert manifest["requires_env"] == [{"name": SECRET, "secret": True}]
    assert manifest["python_dependencies"] == ["openai>=2.54,<4", "pillow>=12,<14"]
    text = "\n".join(path.read_text() for path in skills.values())
    assert "hermes plugins config dreaming-lens" in text
    assert "/lens approve" in text
    for legacy in ("keys set", "keys check", "setup.py", "OPENAI_API_KEY=", "uv run"):
        assert legacy not in text
    assert not any(catalog.rglob("*.whl"))
    assert not (catalog / "plugin.json").exists()


def test_requested_check_uses_scoped_key_at_real_sdk_transport(catalog, monkeypatch, caplog):
    caplog.set_level("INFO")
    httpx = sdk_backend()
    key = "scoped-transport-canary"
    for name in (
        SECRET,
        "OPENAI_API_KEY",
        "OPENAI_ADMIN_KEY",
        "OPENAI_ORG_ID",
        "OPENAI_PROJECT_ID",
    ):
        monkeypatch.setenv(name, "ambient-must-not-travel")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://unapproved.invalid/v1")
    monkeypatch.setenv("HTTPS_PROXY", "http://unapproved.invalid:8080")
    monkeypatch.setenv("SSL_CERT_FILE", "/missing/ambient-ca")
    monkeypatch.setenv(
        "OPENAI_CUSTOM_HEADERS",
        "authorization: Bearer ambient-must-not-travel\nX-Other-Token: ambient-must-not-travel",
    )
    reads, requests = [], []

    def get_secret(name):
        reads.append(name)
        return key

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: {SECRET: key}, get_secret=get_secret),
    )

    def transport(request):
        requests.append(request)
        assert request.method == "GET"
        assert str(request.url) == "https://api.openai.com/v1/models"
        assert set(request.extensions["timeout"].values()) == {10}
        assert request.headers["authorization"] == "Bearer " + key
        assert set(request.headers) == {
            "host",
            "accept",
            "authorization",
            "x-stainless-raw-response",
        }
        return httpx.Response(
            200, json={"object": "list", "data": []}, headers={"x-request-id": key, "x-echo": key}
        )

    def factory(**kwargs):
        assert kwargs["trust_env"] is False
        assert kwargs["retries"] == 0
        return httpx.MockTransport(transport)

    monkeypatch.setattr(httpx, "HTTPTransport", factory)
    tools, _ = register(load_plugin(catalog, monkeypatch))
    result = tools["dreaming_lens_connection_check"].handler(
        {"confirm": "one_non_generating_request"}
    )
    report = json.loads(result)
    assert report["category"] == "accepted"
    assert report["access_verified"] is True
    assert report["image_access"] == "unverified"
    assert report["balance"] == "unknown"
    assert report["request_id"] is None
    assert len(requests) == 1
    assert reads == [SECRET]
    assert key not in result + caplog.text
    assert "ambient-must-not-travel" not in result + caplog.text


@pytest.mark.parametrize("scope", [None, {}, {"OPENAI_API_KEY": "foreign"}, {SECRET: None}])
def test_missing_scope_or_key_never_resolves_ambient_secret(catalog, monkeypatch, scope):
    monkeypatch.setenv(SECRET, "ambient-conflict")

    def forbidden(*args, **kwargs):
        pytest.fail("No secret lookup or provider call is allowed for an absent scoped key")

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: scope, get_secret=forbidden),
    )
    tools, _ = register(load_plugin(catalog, monkeypatch))
    result = tools["dreaming_lens_connection_check"].handler(
        {"confirm": "one_non_generating_request"}
    )
    assert json.loads(result)["category"] == "credential_unavailable"
    assert "ambient-conflict" not in result


@pytest.fixture
def native_host(catalog, monkeypatch, caplog):
    caplog.set_level("INFO")
    httpx = sdk_backend()
    state = SimpleNamespace(scope={SECRET: "profile-a-canary"}, requests=[], status=200, reads=[])

    def get_secret(name):
        state.reads.append(name)
        return state.scope.get(name)

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: state.scope, get_secret=get_secret),
    )

    def transport(request):
        state.requests.append(request)
        key = state.scope[SECRET]
        if state.status == "network":
            raise httpx.ConnectError(key, request=request)
        if state.status == "invalid":
            return httpx.Response(200, content=b"{", headers={"x-echo": key})
        body = (
            {"object": "list", "data": []} if state.status == 200 else {"error": {"message": key}}
        )
        return httpx.Response(
            state.status,
            json=body,
            headers={"x-request-id": key, "location": "https://unapproved.invalid/" + key},
            extensions={"reason_phrase": key.encode(), "http_version": key.encode()},
        )

    monkeypatch.setattr(httpx, "HTTPTransport", lambda **kwargs: httpx.MockTransport(transport))
    plugin = load_plugin(catalog, monkeypatch)
    state.context = SimpleNamespace(
        fork_origin=lambda: "",
        turn_origin=lambda: None,
        in_delegated_child=lambda **kwargs: False,
        current_cron_execution=lambda: None,
    )
    tools, _ = register(plugin, state.context)
    state.handler = tools["dreaming_lens_connection_check"].handler
    state.plugin = plugin
    return state


def test_profile_switch_key_change_and_removal_are_seen_at_each_invocation(native_host):
    host = native_host
    for key in ("profile-a-canary", "profile-b-canary", "profile-b-new-canary"):
        host.scope = {SECRET: key}
        result = host.handler({"confirm": "one_non_generating_request"})
        assert json.loads(result)["access_verified"] is True
        assert host.requests[-1].headers["authorization"] == "Bearer " + key
    host.scope = {}
    assert (
        json.loads(host.handler({"confirm": "one_non_generating_request"}))["category"]
        == "credential_unavailable"
    )
    assert len(host.requests) == len(host.reads) == 3
    tools, _ = register(host.plugin)
    assert callable(tools["dreaming_lens_connection_check"].handler)


@pytest.mark.parametrize(
    ("status", "category"),
    [
        (401, "authentication_rejected"),
        (403, "access_denied"),
        (429, "rate_or_account_limit"),
        (500, "provider_error"),
        (302, "provider_error"),
        ("invalid", "invalid_response"),
        ("network", "connection_error"),
    ],
)
def test_raw_failures_never_escape_or_retry(native_host, caplog, status, category):
    host = native_host
    host.status = status
    result = host.handler({"confirm": "one_non_generating_request"})
    assert json.loads(result)["category"] == category
    assert json.loads(result)["access_verified"] is False
    assert len(host.requests) == 1
    assert "profile-a-canary" not in result + caplog.text


@pytest.mark.parametrize(
    "logger", ["openai._base_client", "httpcore.http11", "httpcore2.connection", "httpx", "httpx2"]
)
def test_unsafe_debug_logging_fails_before_reading_secret(native_host, caplog, logger):
    caplog.set_level("DEBUG", logger=logger)
    result = native_host.handler({"confirm": "one_non_generating_request"})
    assert json.loads(result)["category"] == "diagnostics_unavailable"
    assert not native_host.reads
    assert not native_host.requests


@pytest.mark.parametrize(
    ("args", "context"),
    [
        ({}, {}),
        ({"confirm": True}, {}),
        ({"api_key": "bad"}, {}),
    ],
)
def test_check_needs_explicit_request_and_originating_turn(native_host, args, context):
    result = native_host.handler(args, **context)
    assert json.loads(result)["category"] == "authorization_required"
    assert not native_host.reads
    assert not native_host.requests


@pytest.mark.parametrize("key", ["", "   ", None, 42])
def test_empty_or_invalid_scoped_key_is_refused(native_host, key):
    native_host.scope = {SECRET: key}
    result = native_host.handler({"confirm": "one_non_generating_request"})
    assert json.loads(result)["category"] == "credential_unavailable"
    assert not native_host.requests


def test_sdk_import_debug_setting_refuses_before_secret_lookup(catalog):
    script = """
import importlib.util, json, sys
from types import SimpleNamespace
def forbidden(*args):
    raise AssertionError("Secret lookup must never run")
sys.modules["agent.secret_scope"] = SimpleNamespace(
    current_secret_scope=forbidden, get_secret=forbidden)
spec = importlib.util.spec_from_file_location("first_import", sys.argv[1])
plugin = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plugin
spec.loader.exec_module(plugin)
ctx = SimpleNamespace(fork_origin=lambda: "", turn_origin=lambda: None,
    in_delegated_child=lambda **kwargs: False, current_cron_execution=lambda: None)
print(plugin.handle_connection_check({"confirm": "one_non_generating_request"}, ctx=ctx))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(catalog / "__init__.py")],
        env={"PATH": os.defpath, "OPENAI_LOG": "debug", "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["category"] == "diagnostics_unavailable"


@pytest.mark.parametrize("failure", ["secret", "constructor"])
def test_host_and_constructor_errors_are_safe(native_host, monkeypatch, caplog, failure):
    import openai

    closed = []

    def fail(*args, **kwargs):
        if failure == "constructor":
            client = kwargs["http_client"]
            monkeypatch.setattr(client, "close", lambda: closed.append(True))
        raise RuntimeError("profile-a-canary")

    if failure == "secret":
        monkeypatch.setattr(sys.modules["agent.secret_scope"], "get_secret", fail)
    else:
        monkeypatch.setattr(openai, "OpenAI", fail)
    result = native_host.handler({"confirm": "one_non_generating_request"})
    assert json.loads(result)["category"] == "check_unavailable"
    assert "profile-a-canary" not in result + caplog.text
    assert not native_host.requests
    assert closed == ([True] if failure == "constructor" else [])


def test_build_is_exact_reproducible_and_refuses_existing_user_material(catalog):
    files = {
        p.relative_to(catalog).as_posix(): p.read_bytes() for p in catalog.rglob("*") if p.is_file()
    }
    assert set(files) == {
        "__init__.py",
        "provider.py",
        "dependencies.py",
        "access.py",
        "state.py",
        "workflow.py",
        "tools.py",
        "receipts.py",
        "runtime/storage.py",
        "runtime/windows_storage.py",
        "runtime/windows_paths.py",
        "runtime/windows_security.py",
        "connection_check.py",
        "plugin.yaml",
        "README.md",
        "LICENSE",
        "skills/setup/SKILL.md",
        "skills/create/SKILL.md",
        "skills/prompt/SKILL.md",
        "source-receipt.json",
        "runtime/__init__.py",
        "runtime/images/__init__.py",
        "runtime/accounting/__init__.py",
        "runtime/accounting/estimates.py",
        *{
            "runtime/images/" + name + ".py"
            for name in (
                "accounting",
                "conversation_pricing",
                "engine",
                "gif",
                "inputs",
                "options",
                "pricing",
                "streaming",
                "svg",
            )
        },
    }
    assert (
        files["connection_check.py"] == (ROOT / "src/openai_tools/connection_check.py").read_bytes()
    )
    command = [sys.executable, "scripts/build_hermes_catalog.py", str(catalog.parents[1])]
    assert subprocess.run(command, cwd=ROOT, capture_output=True).returncode == 0
    (catalog / "README.md").write_text("User notes")
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0
    assert "Preserved modified/unowned" in result.stderr
    assert (catalog / "README.md").read_text() == "User notes"
    assert all(
        (catalog / name).read_bytes() == data for name, data in files.items() if name != "README.md"
    )


@pytest.mark.parametrize("contamination", ["private.txt", "symlink", "__pycache__/bad.pyc"])
def test_builder_refuses_contaminated_source(tmp_path, contamination):
    source = tmp_path / "source"
    template = source / "packaging/hermes_catalog"
    shutil.copytree(ROOT / "packaging/hermes_catalog", template)
    script = source / "scripts/build_hermes_catalog.py"
    script.parent.mkdir()
    shutil.copyfile(ROOT / "scripts/build_hermes_catalog.py", script)
    shutil.copyfile(ROOT / "scripts/sync_skills.py", source / "scripts/sync_skills.py")
    bad = template / contamination
    bad.parent.mkdir(parents=True, exist_ok=True)
    if contamination == "symlink":
        bad.symlink_to(template / "README.md")
    else:
        bad.write_text("Unexpected")
    destination = tmp_path / "output"
    result = subprocess.run(
        [sys.executable, str(script), str(destination)], capture_output=True, text=True
    )
    assert result.returncode != 0
    assert "catalog source" in result.stderr
    assert not destination.exists()


@pytest.mark.parametrize(
    ("method", "value"),
    [
        ("fork_origin", "plugin_fork:other"),
        ("turn_origin", "process_notification"),
        ("current_cron_execution", object()),
        ("in_delegated_child", True),
    ],
)
def test_real_host_background_context_is_refused(native_host, monkeypatch, method, value):
    monkeypatch.setattr(native_host.context, method, lambda **kwargs: value)
    result = native_host.handler({"confirm": "one_non_generating_request"})
    assert json.loads(result)["category"] == "authorization_required"
    assert not native_host.reads
    assert not native_host.requests


def test_builder_refuses_destination_symlink_without_external_writes(catalog, tmp_path):
    external = tmp_path / "external"
    external.mkdir()
    (catalog / "README.md").unlink()
    (catalog / "README.md").symlink_to(external / "notes.md")
    result = subprocess.run(
        [sys.executable, "scripts/build_hermes_catalog.py", str(catalog.parents[1])],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "destination symlink" in result.stderr
    assert not list(external.iterdir())


def test_rebuild_does_not_write_through_identical_hardlinks(catalog, tmp_path):
    target = catalog / "README.md"
    external = tmp_path / "operator-notes.md"
    os.link(target, external)
    before = external.stat().st_mtime_ns
    result = subprocess.run(
        [sys.executable, "scripts/build_hermes_catalog.py", str(catalog.parents[1])],
        cwd=ROOT,
        capture_output=True,
    )
    assert result.returncode == 0
    assert external.stat().st_mtime_ns == before


@pytest.mark.parametrize("name", ["LICENSE", "src/openai_tools/connection_check.py", "packaging"])
def test_builder_refuses_linked_shared_sources(tmp_path, name):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "packaging/hermes_catalog", source / "packaging/hermes_catalog")
    for relative in (
        "LICENSE",
        "src/openai_tools/connection_check.py",
        "scripts/build_hermes_catalog.py",
        "scripts/sync_skills.py",
    ):
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    shutil.copytree(ROOT / "skills", source / "skills")
    external = tmp_path / "external.py"
    external.write_text("Unexpected external bytes")
    target = source / name
    if target.is_dir():
        linked = tmp_path / "external-packaging"
        target.rename(linked)
        target.symlink_to(linked, target_is_directory=True)
    else:
        target.unlink()
        target.symlink_to(external)
    destination = tmp_path / "output"
    result = subprocess.run(
        [sys.executable, str(source / "scripts/build_hermes_catalog.py"), str(destination)],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "source symlink" in result.stderr
    assert not destination.exists()
