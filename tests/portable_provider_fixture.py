"""Copied as sitecustomize only into an isolated offline subprocess fixture."""

import base64
import functools
import importlib
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path


def no_network(*args, **kwargs):
    raise RuntimeError("Offline fixture forbids network access")


# Fail closed even if a later optional import/sitecustomize setup fails.
socket.socket.connect = no_network

# Load fixture dependencies after blocking sockets: sitecustomize import errors
# otherwise let Python continue into the real CLI with its default transport.
httpx = importlib.import_module("httpx2")
OpenAI = importlib.import_module("openai").OpenAI
Image = importlib.import_module("PIL.Image")
openai_tools = importlib.import_module("openai_tools")
importlib.import_module("openai_tools.credential_commands")


class EmptyStore:
    key = os.environ.get("OPENAI_TOOLS_TEST_STORED_KEY")

    def get_password(self, service, account):
        if os.environ.get("OPENAI_TOOLS_TEST_FORBID_STORAGE"):
            raise SystemExit("Keyless operation consulted storage")
        if "worker" in sys.argv and self.key:
            raise RuntimeError("Worker must use its inherited key without storage access")
        return self.key

    def set_password(self, service, account, key):
        self.key = key

    def delete_password(self, service, account):
        self.key = None


openai_tools.credentials._backend = EmptyStore

original_settings_load = openai_tools.credentials.credential_file.load


def guarded_settings_load():
    if os.environ.get("OPENAI_TOOLS_TEST_FORBID_STORAGE") or "worker" in sys.argv:
        raise SystemExit("Keyless operation or worker consulted credential settings")
    return original_settings_load()


openai_tools.credentials.credential_file.load = guarded_settings_load

original_client = openai_tools.ImageClient
buffer = io.BytesIO()
Image.new("RGB", (1024, 1024)).save(buffer, format="PNG")
encoded = base64.b64encode(buffer.getvalue()).decode()


def wait_at(stage):
    if os.environ.get("OPENAI_TOOLS_TEST_STAGE") != stage:
        return
    root = Path(os.environ["OPENAI_TOOLS_OFFLINE_LOG"]).parent
    (root / (stage + ".ready")).touch()
    while not (root / "release").exists():
        time.sleep(0.01)


original_popen = subprocess.Popen


def popen(arguments, *args, **kwargs):
    worker = list(arguments[1:5]) == [
        "-m",
        "openai_tools.cli",
        "jobs",
        "worker",
    ]
    if os.environ.get("OPENAI_TOOLS_TEST_QUEUE") and worker:
        return None
    process = original_popen(arguments, *args, **kwargs)
    if os.name == "nt" and worker:
        root = Path(os.environ["OPENAI_TOOLS_OFFLINE_LOG"]).parent
        with (root / "worker-pids.txt").open("a", encoding="ascii") as output:
            output.write(str(process.pid) + "\n")
    return process


subprocess.Popen = popen
original_open = Path.open


def open_path(path, *args, **kwargs):
    if (
        path.name == "manifest.json"
        and args
        and args[0] == "x"
        and os.environ.get("OPENAI_TOOLS_TEST_STAGE") == "saving"
    ):
        os._exit(9)
    return original_open(path, *args, **kwargs)


Path.open = open_path


def handler(request):
    body = json.loads(request.read()) if request.url.path.endswith("responses") else {}
    record = {
        "endpoint": request.url.path,
        "executable": sys.executable,
        "package": openai_tools.__file__,
        "cwd": os.getcwd(),
        "body": body,
    }
    with Path(os.environ["OPENAI_TOOLS_OFFLINE_LOG"]).open("a") as output:
        output.write(json.dumps(record) + "\n")
    wait_at("request")
    if request.url.path.endswith("models"):
        response = {"object": "list", "data": []}
    elif body:
        turn = 2 if body.get("previous_response_id") else 1
        response = {
            "id": f"resp-{turn}",
            "object": "response",
            "created_at": 1,
            "status": "completed",
            "model": "gpt-6-luna",
            "output": [
                {
                    "id": f"ig-{turn}",
                    "type": "image_generation_call",
                    "status": "completed",
                    "output_format": "png",
                    "result": encoded,
                }
            ],
            "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
        }
    else:
        response = {
            "created": 1,
            "data": [{"b64_json": encoded}],
            "usage": {"input_tokens": 2, "output_tokens": 8, "total_tokens": 10},
        }
    return httpx.Response(200, headers={"x-request-id": "req-offline"}, json=response)


def factory(*args, **kwargs):
    wait_at("before")
    expected = args[0] if args else kwargs.get("api_key")
    if expected is None:
        expected = os.environ.get("OPENAI_API_KEY", os.environ.get("OPENAI_TOOLS_TEST_STORED_KEY"))
    if expected is None:
        expected = openai_tools.credentials.resolve_key()

    def authorized(request):
        if request.headers.get("authorization") != f"Bearer {expected}":
            raise RuntimeError("Offline authorization mismatch")
        return handler(request)

    return original_client(
        *args, http_client=httpx.Client(transport=httpx.MockTransport(authorized)), **kwargs
    )


openai_tools.ImageClient = factory
openai_tools.images.ImageClient = factory


def discovery(**kwargs):
    kwargs["http_client"].close()
    return OpenAI(**{**kwargs, "http_client": httpx.Client(transport=httpx.MockTransport(handler))})


openai_tools.credential_commands.OpenAI = discovery


def record_file_failure(error):
    module, function = "external", "external"
    traceback = error.__traceback__
    while traceback is not None:
        name = traceback.tb_frame.f_globals.get("__name__", "")
        if name.startswith("openai_tools."):
            module, function = name, traceback.tb_frame.f_code.co_name
        traceback = traceback.tb_next
    report = {"module": module, "function": function, "exception": type(error).__name__}
    for name in ("errno", "winerror", "sqlite_errorcode"):
        value = getattr(error, name, None)
        report[name] = value if isinstance(value, int) else None
    try:
        root = Path(os.environ["OPENAI_TOOLS_OFFLINE_LOG"]).parent
        with (root / "local-file-errors.jsonl").open("a", encoding="ascii") as output:
            output.write(json.dumps(report) + "\n")
    except OSError:
        pass  # A diagnostic must not hide the original failure.


def diagnose_files(function):
    @functools.wraps(function)
    def diagnosed(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (OSError, sqlite3.Error) as error:
            record_file_failure(error)
            raise

    return diagnosed


# Test-only failure metadata before the real CLI sanitizes errors. No strings from
# exceptions, filenames, arguments, prompts, credentials or provider bodies are logged.
fixture_cli = importlib.import_module("openai_tools.cli")
fixture_cli.configuration.configure = diagnose_files(fixture_cli.configuration.configure)
fixture_cli.job_commands.run = diagnose_files(fixture_cli.job_commands.run)
fixture_cli.session_commands.run = diagnose_files(fixture_cli.session_commands.run)
