"""Offline subprocess provider; exercised through the public CLI."""

import json
import os
import sys
import time
from pathlib import Path

import httpx2 as httpx
from image_helpers import metered_response, response
from stream_helpers import event

from openai_tools import ImageClient, cli

root, job_id = sys.argv[1:3]
mode = sys.argv[3] if len(sys.argv) > 3 else "request"
if mode == "saving":
    original_open = Path.open

    def crash_manifest(path, *args, **kwargs):
        if path.name == "manifest.json":
            os._exit(9)
        return original_open(path, *args, **kwargs)

    Path.open = crash_manifest


def factory(**kwargs):
    if mode == "before":
        (Path(root) / "starting.txt").touch()
        while not (Path(root) / "release").exists():
            time.sleep(0.01)
    return ImageClient(
        os.environ["OPENAI_API_KEY"],
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        **kwargs,
    )


class WaitingStream(httpx.SyncByteStream):
    def __iter__(self):
        yield f"data: {json.dumps(event('partial_image', partial_image_index=0))}\n\n".encode()
        while not (Path(root) / "release").exists():
            time.sleep(0.01)
        yield f"data: {json.dumps(event('completed'))}\n\n".encode()


def handler(request):
    with (Path(root) / "dispatch.txt").open("a") as output:
        output.write("request\n")
    if mode == "streaming":
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=WaitingStream()
        )
    while not (Path(root) / "release").exists():
        time.sleep(0.01)
    return metered_response(request) if mode == "metered" else response()


cli.ImageClient = factory
sys.exit(cli.main(["jobs", "worker", job_id, "--jobs-dir", root]))
