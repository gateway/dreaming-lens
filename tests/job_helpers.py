"""Shared public CLI setup and inspection for offline job workflows."""

import json

from openai_tools import cli


def submit(tmp_path, monkeypatch, capsys, *extra, operation="generate", prompt="sensitive prompt"):
    launched = []
    monkeypatch.setenv("OPENAI_API_KEY", "job-secret")
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: launched.append((a, kw)))
    root = tmp_path / "jobs"
    assert (
        cli.main(
            [
                "jobs",
                "submit",
                operation,
                "--jobs-dir",
                str(root),
                "--prompt",
                prompt,
                "--output-dir",
                str(tmp_path / "outputs"),
                *extra,
            ]
        )
        == 0
    )
    job = json.loads(capsys.readouterr().out)
    return root, job, launched


def inspect(root, job, capsys):
    assert cli.main(["jobs", "status", job["job_id"], "--jobs-dir", str(root)]) == 0
    return json.loads(capsys.readouterr().out)
