"""Offline SDK transport behind the real CLI and real background process boundary."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx2 as httpx
from session_helpers import response_body

from openai_tools import ImageClient, cli

arguments = sys.argv[1:]
root = Path(arguments[arguments.index("--jobs-dir") + 1])
launch = subprocess.Popen


def offline_launch(args, **kwargs):
    return launch([sys.executable, __file__, *args[3:]], **kwargs)


def handler(request):
    body = json.loads(request.read())
    with (root / "dispatch.jsonl").open("a") as output:
        output.write(json.dumps(body) + "\n")
    while os.environ.get("SESSION_WAIT_FOR_RELEASE") and not (root / "release").exists():
        time.sleep(0.01)
    return httpx.Response(200, json=response_body(2 if body.get("previous_response_id") else 1))


subprocess.Popen = offline_launch
cli.ImageClient = lambda **kw: ImageClient(
    "offline-key", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
)
sys.exit(cli.main(arguments))
