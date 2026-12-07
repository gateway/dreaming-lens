"""Script the skill's real CLI path with offline SDK workers, not skill-text assertions."""

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from image_helpers import picture
from PIL import Image

from openai_tools import cli


def command(capsys, *args):
    assert cli.main(list(args)) == 0
    output = capsys.readouterr()
    assert output.err == ""
    return json.loads(output.out)


@pytest.fixture
def offline_workers(monkeypatch, request):
    """Replace only the process/provider boundary; keep submit and storage real."""
    launch = subprocess.Popen
    processes = []

    def offline_launch(args, **kwargs):
        assert args[1:4] == ["-m", "openai_tools.cli", "jobs"]
        process = launch(
            [
                sys.executable,
                str(Path(__file__).with_name("job_worker_fixture.py")),
                args[-1],
                args[5],
                getattr(request, "param", "metered"),
            ],
            **kwargs,
        )
        processes.append(process)
        return process

    monkeypatch.setattr(subprocess, "Popen", offline_launch)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-only-key")
    monkeypatch.delenv("OPENAI_ADMIN_KEY", raising=False)
    yield processes
    for process in processes:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=8)


@pytest.fixture
def observed_ledger(tmp_path, capsys):
    ledger = tmp_path / "ledger.sqlite3"
    accounting = ("--accounting-db", str(ledger))
    observed = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    baseline = command(
        capsys,
        "accounting",
        "baseline",
        *accounting,
        "--amount",
        "10",
        "--observed-at",
        observed,
        "--scope",
        "Offline acceptance grant",
    )
    assert baseline["source"] == "manual billing observation"
    before = command(capsys, "accounting", "status", *accounting)
    return accounting, baseline, before


@pytest.mark.parametrize("operation", ["generate", "edit"])
def test_chat_commands_deliver_media_dimensions_usage_and_scoped_accounting(
    tmp_path, monkeypatch, capsys, offline_workers, observed_ledger, operation
):
    root = tmp_path / "jobs"
    root.mkdir()
    (root / "release").touch()
    accounting, baseline, before = observed_ledger
    request = [
        "--prompt",
        "A blue robot",
        "--aspect",
        "1:1",
        "--resolution",
        "1k",
        "--output-dir",
        str(tmp_path / "outputs"),
        *accounting,
    ]
    if operation == "edit":
        reference = tmp_path / "reference.png"
        reference.write_bytes(picture())
        request += ["--image", str(reference)]
    preflight = command(capsys, "image", operation, *request, "--dry-run")
    assert preflight["resolved_size"] == "1024x1024"
    assert preflight["preflight_estimate"]["estimated_usd"] is None
    job = command(capsys, "jobs", "submit", operation, *request, "--jobs-dir", str(root))
    assert offline_workers[0].wait(timeout=8) == 0
    monkeypatch.delenv("OPENAI_API_KEY")
    location = (job["job_id"], "--jobs-dir", str(root))
    assert cli.main(["jobs", "watch", *location]) == 0
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [event["state"] for event in events] == [
        "queued",
        "running",
        "running",
        "saving",
        "completed",
    ]
    assert all(event["elapsed_seconds"] >= 0 for event in events)
    result = command(capsys, "jobs", "results", *location)
    receipt = result["receipt"]
    manifest = Path(receipt.pop("manifest"))
    assert json.loads(manifest.read_text()) == receipt
    assert receipt["requested_dimensions"] == preflight["requested_dimensions"]
    assert receipt["resolved_size"] == preflight["resolved_size"]
    with Image.open(receipt["images"][0]) as image:
        assert list(image.size) == receipt["actual_dimensions"][0] == [1024, 1024]
    assert Path(receipt["images"][0]).is_absolute()
    assert receipt["usage"]["total_tokens"] == 1100
    run = receipt["accounting"]
    assert run["run_id"] == job["run_id"]
    assert run["estimate"]["estimated_usd"] == "0.03056"
    assert run["estimate"]["pricing_date"] == "2026-12-01"
    assert run["before"]["estimated_usd"] == before["totals"]["estimated_usd"] == "0"
    assert run["after"]["estimated_usd"] == "0.03056"
    after = command(capsys, "accounting", "status", *accounting)
    assert before["as_of"] <= run["finished_at"] <= after["as_of"]
    assert after["balance"]["projected_remaining_usd"] == "9.96944"
    assert after["balance"]["last_observation"] == baseline
    assert after["balance"]["external_activity_unaccounted"] is True
    assert after["balance"]["authoritative_current_usd"] is None
    assert after["provider_reported_spend_usd"] is None
    assert after["provider_access"] == "not queried"
    assert cli.main(["jobs", "watch", *location, "--after", str(events[-1]["sequence"])]) == 0
    assert capsys.readouterr().out == ""
    assert command(capsys, "jobs", "status", *location)["state"] == "completed"
    assert len(offline_workers) == 1
    assert (root / "dispatch.txt").read_text() == "request\n"
    assert len(command(capsys, "accounting", "status", *accounting)["records"]) == 1


@pytest.mark.parametrize("offline_workers", ["request"], indirect=True)
def test_delivery_without_admin_or_balance_keeps_incomplete_cost_unknown(
    tmp_path, monkeypatch, capsys, offline_workers
):
    root = tmp_path / "jobs"
    root.mkdir()
    (root / "release").touch()
    before = command(capsys, "accounting", "status")
    assert before["balance"]["last_observation"] is None
    job = command(
        capsys,
        "jobs",
        "submit",
        "generate",
        "--prompt",
        "A robot",
        "--output-dir",
        str(tmp_path / "outputs"),
        "--jobs-dir",
        str(root),
    )
    assert offline_workers[0].wait(timeout=8) == 0
    monkeypatch.delenv("OPENAI_API_KEY")
    result = command(capsys, "jobs", "results", job["job_id"], "--jobs-dir", str(root))
    assert result["state"] == "completed"
    assert Path(result["receipt"]["images"][0]).is_file()
    assert result["receipt"]["usage"]["total_tokens"] == 10
    run = result["receipt"]["accounting"]
    assert run["estimate"]["estimated_usd"] is None
    assert run["estimate"]["reason"]
    assert run["after"]["known_estimated_usd"] == "0"
    assert run["after"]["unknown_runs"] == 1
    after = command(capsys, "accounting", "status")
    assert after["totals"]["estimated_usd"] is None
    assert after["balance"]["projected_remaining_usd"] is None
    assert after["balance"]["authoritative_current_usd"] is None
    assert after["provider_access"] == "not queried"
    assert (root / "dispatch.txt").read_text() == "request\n"
