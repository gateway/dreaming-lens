import base64
import json

import httpx2 as httpx
from image_helpers import picture

from openai_tools import ImageClient, cli


def session_call(tmp_path, capsys, operation="start", session_id=None, *extra):
    args = ["sessions", operation]
    if session_id:
        args.append(session_id)
    args += ["--jobs-dir", str(tmp_path / "jobs")]
    if operation in ("start", "edit"):
        args += ["--prompt", "Edit a richly illustrated observatory", *extra]
        if operation == "start":
            args += ["--output-dir", str(tmp_path / "outputs")]
    assert cli.main(args) == 0
    return json.loads(capsys.readouterr().out)


def response_body(turn=1, image=True):
    return {
        "id": f"resp-{turn}",
        "object": "response",
        "created_at": 1,
        "status": "completed",
        "model": "gpt-6-luna",
        "service_tier": "default",
        "output": [
            {
                "id": f"ig-{turn}",
                "type": "image_generation_call",
                "status": "completed",
                "output_format": "png",
                "result": base64.b64encode(picture()).decode(),
            }
        ]
        if image
        else [],
        "usage": {
            "input_tokens": 100,
            "output_tokens": 20,
            "total_tokens": 120,
            "input_tokens_details": {"cached_tokens": 0},
            "output_tokens_details": {"reasoning_tokens": 10},
        },
    }


def install_client(monkeypatch, handler):
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "test-key", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )


def work(tmp_path, job, capsys):
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(tmp_path / "jobs")]) == 0
    return session_call(tmp_path, capsys, "show", job["session"]["session_id"])
