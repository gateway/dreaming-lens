"""Source payload identity and real SDK image contracts without a Hermes runtime."""

import base64
import hashlib
import importlib
import json
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest
from image_helpers import picture
from test_hermes_catalog import SECRET, load_plugin, register, sdk_backend
from test_hermes_catalog import catalog as catalog

ROOT = Path(__file__).resolve().parents[1]


def test_source_receipt_binds_exact_shared_bytes_and_versions(catalog):
    receipt = json.loads((catalog / "source-receipt.json").read_text())
    manifest = json.loads((catalog / "plugin.yaml").read_text())
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert receipt["plugin_version"] == manifest["version"] == "0.3.0-dev.13"
    for name in ("README.md", "skills/setup/SKILL.md"):
        assert f"preview `{manifest['version']}`" in (catalog / name).read_text()
    assert receipt["library_version"] == project["version"]
    assert receipt["capability_version"] == "2026-12-01"
    assert receipt["requires_python"] == project["requires-python"]
    assert manifest["python_dependencies"] == ["openai>=2.54,<4", "pillow>=12,<14"]
    files = {
        p.relative_to(catalog).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in catalog.rglob("*")
        if p.is_file() and p.name != "source-receipt.json"
    }
    assert receipt["files"] == files
    shared = receipt["shared_sources"]
    assert "images/engine.py" in shared
    for name in shared:
        assert (catalog / "runtime" / name).read_bytes() == (
            ROOT / "src/openai_tools" / name
        ).read_bytes()
    assert (
        receipt["runtime_sha256"]
        == hashlib.sha256(
            json.dumps(
                {name: value for name, value in files.items() if name.startswith("runtime/")},
                sort_keys=True,
            ).encode()
        ).hexdigest()
    )
    assert not any(
        word in name
        for name in files
        for word in ("credentials", "cli.py", "jobs", "session", ".whl", ".pyc", ".exe")
    )


@pytest.mark.parametrize("operation", ["generate", "edit"])
def test_built_shared_engine_uses_scoped_key_and_original_reference_bytes(
    catalog, monkeypatch, operation
):
    httpx = sdk_backend()
    scoped = "synthetic-active-profile"
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-conflict")
    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: {SECRET: scoped}, get_secret=lambda _: scoped),
    )
    plugin = load_plugin(catalog, monkeypatch)
    provider = importlib.import_module(plugin.__package__ + ".provider")
    engine = importlib.import_module(plugin.__package__ + ".runtime.images.engine")
    assert "credentials" not in " ".join(
        name for name in sys.modules if name.startswith(plugin.__package__ + ".")
    )
    requests = []
    reference = picture(fmt="JPEG")
    output = picture()

    def transport(request):
        requests.append(request)
        assert request.method == "POST"
        assert request.headers["authorization"] == "Bearer " + scoped
        endpoint = "generations" if operation == "generate" else "edits"
        assert str(request.url) == "https://api.openai.com/v1/images/" + endpoint
        if operation == "edit":
            assert reference in request.content
            assert b'name="image[]"' in request.content
            assert b"gpt-image-2.6-flare" in request.content
        else:
            assert json.loads(request.content)["model"] == "gpt-image-2.6-flare"
        return httpx.Response(
            200,
            json={"data": [{"b64_json": base64.b64encode(output).decode()}]},
        )

    # Only this test harness constructs a POST-capable SDK; no shipped tool does.
    from openai import OpenAI

    sdk = OpenAI(
        api_key=provider.scoped_key(),
        base_url="https://api.openai.com/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(transport), trust_env=False),
    )
    with engine.ImageEngine(sdk) as images:
        kwargs = {"images": [reference]} if operation == "edit" else {}
        result = getattr(images, operation)("A painted observatory", **kwargs)
    assert result.images == (output,)
    assert result.actual_dimensions == ((1024, 1024),)
    assert result.accounting["recorded"] is False
    assert len(requests) == 1
    tools, _ = register(plugin)
    assert set(tools) == {
        "dreaming_lens_connection_check",
        "dreaming_lens_preflight",
        "dreaming_lens_status",
        "dreaming_lens_accounting",
    }


@pytest.mark.parametrize("status", [401, 429, 500, "network"])
def test_packaged_engine_never_replays_a_failed_request(catalog, monkeypatch, status):
    httpx = sdk_backend()
    plugin = load_plugin(catalog, monkeypatch)
    engine = importlib.import_module(plugin.__package__ + ".runtime.images.engine")
    requests = []

    def transport(request):
        requests.append(request)
        if status == "network":
            raise httpx.ConnectError("synthetic-secret", request=request)
        return httpx.Response(status, json={"error": {"message": "synthetic-secret"}})

    from openai import OpenAI

    sdk = OpenAI(
        api_key="synthetic-secret",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(transport)),
    )
    with engine.ImageEngine(sdk) as images, pytest.raises(engine.ImageError) as error:
        images.generate("A painted observatory")
    assert len(requests) == 1
    assert "synthetic-secret" not in str(error.value)
    assert error.value.accounting["status"] == "unknown_outcome"


def test_registration_cannot_enable_paid_dispatch(catalog, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unauthorized tool arguments must not resolve secrets")

    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=forbidden, get_secret=forbidden),
    )
    tools, _ = register(load_plugin(catalog, monkeypatch))
    handler = tools["dreaming_lens_connection_check"].handler
    for args in (
        {"confirm": "paid_generation"},
        {"confirm": "one_non_generating_request", "operation": "generate"},
        {"confirm": "one_non_generating_request", "images": ["private-reference.png"]},
    ):
        assert json.loads(handler(args))["category"] == "authorization_required"


def test_check_decodes_compressed_response_after_metadata_sanitization(catalog, monkeypatch):
    import gzip

    httpx = sdk_backend()
    key = "synthetic-compression-canary"
    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: {SECRET: key}, get_secret=lambda _: key),
    )

    def transport(request):
        return httpx.Response(
            200,
            headers={"content-encoding": "gzip", "x-request-id": key},
            stream=httpx.ByteStream(gzip.compress(b'{"object":"list","data":[]}')),
        )

    monkeypatch.setattr(httpx, "HTTPTransport", lambda **kwargs: httpx.MockTransport(transport))
    tools, _ = register(load_plugin(catalog, monkeypatch))
    result = tools["dreaming_lens_connection_check"].handler(
        {"confirm": "one_non_generating_request"}
    )
    assert json.loads(result)["category"] == "accepted"
    assert key not in result


@pytest.mark.parametrize(
    "keys",
    [("synthetic-profile-a", "synthetic-profile-b"), ("synthetic-old", "synthetic-replaced")],
)
def test_generated_original_is_the_edit_reference_across_scope_changes(catalog, monkeypatch, keys):
    from openai import OpenAI

    httpx = sdk_backend()
    plugin = load_plugin(catalog, monkeypatch)
    provider = importlib.import_module(plugin.__package__ + ".provider")
    engine = importlib.import_module(plugin.__package__ + ".runtime.images.engine")
    options_module = importlib.import_module(plugin.__package__ + ".runtime.images.options")
    scope = {SECRET: keys[0]}
    monkeypatch.setenv(SECRET, "ambient-secret-must-not-travel")
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-secret-must-not-travel")
    monkeypatch.setitem(
        sys.modules,
        "agent.secret_scope",
        SimpleNamespace(current_secret_scope=lambda: scope, get_secret=lambda name: scope[name]),
    )
    original = picture(size=(2048, 1152))
    edited = picture(mode="RGBA", size=(2048, 1152))
    requests = []
    options = options_module.ImageOptions(size="2048x1152", quality="high", complexity="high")

    def transport(request):
        from email.parser import BytesParser

        index = len(requests)
        requests.append(request)
        assert request.method == "POST"
        assert request.headers["authorization"] == "Bearer " + keys[index]
        if index == 0:
            assert request.url.path == "/v1/images/generations"
            fields = json.loads(request.content)
        else:
            assert request.url.path == "/v1/images/edits"
            message = BytesParser().parsebytes(
                ("Content-Type: " + request.headers["content-type"] + "\r\n\r\n").encode()
                + request.content
            )
            parts = {
                part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
                for part in message.get_payload()
            }
            assert parts.pop("image[]") == original
            fields = {name: value.decode() for name, value in parts.items()}
        assert {name: fields[name] for name in ("model", "size", "quality", "complexity")} == {
            "model": "gpt-image-2.6-flare",
            "size": "2048x1152",
            "quality": "high",
            "complexity": "high",
        }
        return httpx.Response(
            200,
            json={
                "data": [
                    {"b64_json": base64.b64encode(original if index == 0 else edited).decode()}
                ]
            },
        )

    def client():
        key = provider.scoped_key()
        assert key is not None
        return engine.ImageEngine(
            OpenAI(
                api_key=key,
                base_url="https://api.openai.com/v1",
                max_retries=0,
                http_client=httpx.Client(transport=httpx.MockTransport(transport), trust_env=False),
            )
        )

    with client() as images:
        first = images.generate("Paint an observatory at blue hour", options=options)
    assert first.images == (original,)
    scope[SECRET] = keys[1]
    with client() as images:
        second = images.edit("Warm the observatory lanterns", images=first.images, options=options)
    assert second.images == (edited,)
    assert second.actual_dimensions == ((2048, 1152),)
    for absent in ({}, {SECRET: None}):
        scope.clear()
        scope.update(absent)
        assert provider.scoped_key() is None
    assert len(requests) == 2


@pytest.mark.parametrize("name", ["runtime/images/engine.py", "source-receipt.json", "plugin.yaml"])
def test_rebuild_refuses_tampered_source_payload(catalog, name):
    import subprocess

    path = catalog / name
    path.write_bytes(b"changed fixture")
    result = subprocess.run(
        [sys.executable, "scripts/build_hermes_catalog.py", str(catalog.parents[1])],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Preserved modified/unowned" in result.stderr
    assert path.read_bytes() == b"changed fixture"


def test_built_runtime_imports_without_the_standalone_package(catalog):
    import subprocess

    script = """
import builtins, importlib, importlib.util, sys
original_import = builtins.__import__
def guarded_import(name, *args, **kwargs):
    if name.split(".")[0] in {"openai_tools", "keyring", "agent"}:
        raise AssertionError("Standalone or host credential import: " + name)
    return original_import(name, *args, **kwargs)
builtins.__import__ = guarded_import
spec = importlib.util.spec_from_file_location("isolated_catalog", sys.argv[1])
plugin = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plugin
spec.loader.exec_module(plugin)
engine = importlib.import_module("isolated_catalog.runtime.images.engine")
assert engine.ImageEngine
assert not any(name == "openai_tools" or name.startswith("openai_tools.") for name in sys.modules)
print("source closure imported without standalone or host credentials")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(catalog / "__init__.py")],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "source closure imported" in result.stdout


def test_source_closure_includes_lazy_relative_dependencies(catalog):
    import ast

    for path in (catalog / "runtime").rglob("*.py"):
        package = path.relative_to(catalog).parts[:-1]
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = package[: len(package) - node.level + 1]
                target = catalog.joinpath(*base, *(node.module or "").split("."))
                assert target.with_suffix(".py").is_file() or (target / "__init__.py").is_file(), (
                    path.relative_to(catalog),
                    node.module,
                )


def test_unexpected_usage_envelope_preserves_image_and_unknown_cost(catalog, monkeypatch):
    from openai import OpenAI

    httpx = sdk_backend()
    plugin = load_plugin(catalog, monkeypatch)
    engine = importlib.import_module(plugin.__package__ + ".runtime.images.engine")
    output = picture()
    requests = []

    def transport(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "data": [{"b64_json": base64.b64encode(output).decode()}],
                "usage": {"responses": []},
            },
        )

    sdk = OpenAI(
        api_key="synthetic-unexpected-usage",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(transport), trust_env=False),
    )
    with engine.ImageEngine(sdk) as images:
        result = images.generate("A painted observatory")
    assert result.images == (output,)
    assert result.usage == {"responses": []}
    assert result.accounting["estimate"]["estimated_usd"] is None
    assert result.accounting["status"] == "complete"
    assert len(requests) == 1
