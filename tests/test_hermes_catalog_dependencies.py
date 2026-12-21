"""Host package reuse and refusal through built native entry points, without installs."""

import importlib
import json
import os
import subprocess
import sys

import pytest
from test_hermes_catalog import catalog as catalog
from test_hermes_catalog import load_plugin, register
from test_hermes_catalog_boundaries import native_workflow as native_workflow
from test_hermes_catalog_boundaries import preview


def test_registration_and_offline_preview_need_no_image_packages(catalog):
    script = """
import importlib.abc, importlib.util, json, sys
from types import SimpleNamespace
class NoPackages(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] in {'openai', 'PIL', 'keyring', 'openai_tools'}:
            raise AssertionError('Unnecessary image or credential import')
sys.meta_path.insert(0, NoPackages())
spec = importlib.util.spec_from_file_location('native_isolated', sys.argv[1])
plugin = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plugin
spec.loader.exec_module(plugin)
ctx = SimpleNamespace(register_tool=lambda **kw: None, register_skill=lambda *a, **kw: None)
plugin.register(ctx)
from native_isolated.workflow import preview_spec
assert preview_spec({'request_id': 'offline', 'operation': 'generate', 'prompt': 'Observatory'})
assert not {'openai', 'PIL'} & sys.modules.keys()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(catalog / "__init__.py")],
        env={"PATH": os.defpath},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("version", [None, "2.53.9", "4.0.0", "3.0.0rc1", "private-canary"])
def test_connection_refuses_bad_sdk_before_secret_or_import(catalog, monkeypatch, version):
    plugin = load_plugin(catalog, monkeypatch)
    dependencies = importlib.import_module(plugin.__package__ + ".dependencies")

    def host_version(name):
        if version is None:
            raise dependencies.metadata.PackageNotFoundError("private-canary")
        return version

    monkeypatch.setattr(dependencies.metadata, "version", host_version)
    monkeypatch.delitem(sys.modules, plugin.__package__ + ".connection_check", raising=False)
    tools, _ = register(plugin)
    result = json.loads(
        tools["dreaming_lens_connection_check"].handler({"confirm": "one_non_generating_request"})
    )
    assert result["category"] == "runtime_unavailable"
    assert "host" in result["message"] and "private-canary" not in json.dumps(result)
    assert plugin.__package__ + ".connection_check" not in sys.modules


@pytest.mark.parametrize(
    "name,value", [("openai", "4.0.0"), ("pillow", "11.9.0"), ("pillow", None)]
)
def test_approval_refuses_drift_before_secret_or_dispatch(
    native_workflow, monkeypatch, name, value
):
    w = native_workflow
    host = w.create()
    prepared = preview(host, w)
    dependencies = importlib.import_module(w.plugin.__package__ + ".dependencies")
    original = dependencies.metadata.version

    def host_version(package):
        if package != name:
            return original(package)
        if value is None:
            raise dependencies.metadata.PackageNotFoundError("private-canary")
        return value

    monkeypatch.setattr(dependencies.metadata, "version", host_version)
    result = w.command(host, "approve", prepared["id"])
    assert result["category"] == "runtime_unavailable"
    assert not w.reads and not w.requests
    assert w.command(host, "status", prepared["id"])["state"] == "cancelled"
    fresh = preview(host, w, request="after-drift")
    assert w.command(host, "cancel", fresh["id"])["state"] == "cancelled"


@pytest.mark.parametrize("sdk,pillow", [("2.54.0", "12.0.0"), ("3.61.0", "13.2.1")])
def test_compatible_versions_reuse_host_packages(catalog, monkeypatch, sdk, pillow):
    plugin = load_plugin(catalog, monkeypatch)
    dependencies = importlib.import_module(plugin.__package__ + ".dependencies")
    monkeypatch.setattr(
        dependencies.metadata, "version", {"openai": sdk, "pillow": pillow}.__getitem__
    )
    dependencies.require_runtime(images=True)
    manifest = json.loads((catalog / "plugin.yaml").read_text())
    assert manifest["python_dependencies"] == ["openai>=2.54,<4", "pillow>=12,<14"]
    receipt = json.loads((catalog / "source-receipt.json").read_text())
    assert receipt["python_dependencies"] == ["openai>=2.54,<4", "pillow>=12,<14"]


def test_saved_original_recovery_survives_package_drift(native_workflow, monkeypatch):
    from pathlib import Path

    w = native_workflow
    host = w.create()
    prepared = preview(host, w)
    assert w.command(host, "approve", prepared["id"])["state"] == "complete"
    reads, requests = len(w.reads), len(w.requests)
    dependencies = importlib.import_module(w.plugin.__package__ + ".dependencies")
    monkeypatch.setattr(dependencies.metadata, "version", lambda name: "0.0.0")
    saved = w.command(host, "status", prepared["id"])
    assert Path(saved["original_path"]).read_bytes() == w.original
    assert len(w.reads) == reads and len(w.requests) == requests


def test_connection_runtime_does_not_need_pillow(catalog, monkeypatch):
    plugin = load_plugin(catalog, monkeypatch)
    dependencies = importlib.import_module(plugin.__package__ + ".dependencies")
    original = dependencies.metadata.version

    def version(name):
        assert name != "pillow"
        return original(name)

    monkeypatch.setattr(dependencies.metadata, "version", version)
    dependencies.require_runtime()


def test_broken_package_import_is_sanitized(catalog, monkeypatch):
    plugin = load_plugin(catalog, monkeypatch)
    dependencies = importlib.import_module(plugin.__package__ + ".dependencies")

    def broken(name):
        raise ImportError("private-host-path-canary")

    monkeypatch.setattr(dependencies, "import_module", broken)
    with pytest.raises(dependencies.RuntimeUnavailable) as error:
        dependencies.require_runtime(images=True)
    assert "private-host-path-canary" not in str(error.value)
