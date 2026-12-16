import hashlib
import json
from pathlib import Path

import httpx2 as httpx
import pytest
from image_helpers import picture, response
from job_helpers import inspect, submit
from stream_helpers import event, stream_response

from openai_tools import ImageClient, cli


@pytest.mark.parametrize("streaming", [False, True])
def test_edit_job_retains_three_reference_mapping_markup_and_parent(
    tmp_path, monkeypatch, capsys, streaming
):
    references = [picture(), picture(fmt="JPEG"), picture(fmt="WEBP")]
    paths = [tmp_path / name for name in ("one.png", "two.jpg", "three.webp")]
    for path, data in zip(paths, references, strict=True):
        path.write_bytes(data)
    markup = tmp_path / "markup.png"
    markup.write_bytes(picture(mode="RGBA"))
    parent = tmp_path / "manifest.json"
    parent.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "status": "complete",
                "images": [str(paths[2])],
                "accounting": {"run_id": "parent-run"},
            }
        )
    )
    original_manifest = parent.read_bytes()
    root, job, _ = submit(
        tmp_path,
        monkeypatch,
        capsys,
        "--image",
        str(paths[0]),
        "--image",
        str(paths[1]),
        "--image",
        str(paths[2]),
        "--markup",
        str(markup),
        "--parent-manifest",
        str(parent),
        *(["--partial-images", "1"] if streaming else []),
        operation="edit",
        prompt="Use Image 3 lettering on Image 1; follow Image 2 proportions.",
    )
    for path in paths:
        path.write_bytes(b"changed after submission")
    markup.write_bytes(b"changed overlay")
    calls = []

    def handler(request):
        body = request.read()
        calls.append(request)
        assert body.index(references[0]) < body.index(references[1]) < body.index(references[2])
        assert b"Use Image 3 lettering on Image 1; follow Image 2 proportions." in body
        assert picture(mode="RGBA") in body
        assert b"changed" not in body
        if streaming:
            partial = event("partial_image", partial_image_index=0)
            partial["type"] = "image_edit.partial_image"
            final = event("completed")
            final["type"] = "image_edit.completed"
            return stream_response(partial, final)
        return response()

    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "job-secret", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw
        ),
    )
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "completed"
    edit = result["receipt"]["edit"]
    assert [ref["number"] for ref in edit["references"]] == [1, 2, 3]
    assert [ref["source"] for ref in edit["references"]] == [str(path) for path in paths]
    assert [Path(ref["snapshot"]).read_bytes() for ref in edit["references"]] == references
    assert edit["parent"]["run_id"] == "parent-run"
    assert edit["parent"]["reference_numbers"] == [3]
    assert edit["parent"]["artifact_sha256"] == hashlib.sha256(references[2]).hexdigest()
    assert parent.read_bytes() == original_manifest
    assert Path(result["receipt"]["images"][0]).read_bytes() == references[0]
    assert len(calls) == 1


def test_sync_revision_keeps_original_and_can_import_new_manifest(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "ImageClient",
        lambda **kw: ImageClient(
            "offline-secret",
            http_client=httpx.Client(transport=httpx.MockTransport(lambda _: response())),
            **kw,
        ),
    )
    ledger = tmp_path / "ledger.sqlite3"
    shared = ["--output-dir", str(tmp_path / "outputs"), "--accounting-db", str(ledger)]
    assert cli.main(["image", "generate", "--prompt", "Original", *shared]) == 0
    original = json.loads(capsys.readouterr().out)
    original_files = {
        Path(p): Path(p).read_bytes() for p in [*original["images"], original["manifest"]]
    }
    mask = tmp_path / "mask.png"
    mask.write_bytes(picture(mode="RGBA"))
    assert (
        cli.main(
            [
                "image",
                "edit",
                "--prompt",
                "Change only the transparent region in Image 1",
                "--image",
                original["images"][0],
                "--mask",
                str(mask),
                "--parent-manifest",
                original["manifest"],
                *shared,
            ]
        )
        == 0
    )
    edited = json.loads(capsys.readouterr().out)
    assert edited["schema_version"] == 4
    assert edited["edit"]["parent"]["run_id"] == original["accounting"]["run_id"]
    assert Path(edited["edit"]["references"][0]["snapshot"]).read_bytes() == picture()
    assert Path(edited["edit"]["mask"]["snapshot"]).read_bytes() == mask.read_bytes()
    assert edited["images"] != original["images"]
    assert all(path.read_bytes() == data for path, data in original_files.items())
    assert (
        cli.main(
            [
                "accounting",
                "import",
                edited["manifest"],
                "--accounting-db",
                str(tmp_path / "import.sqlite3"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["imports"][0]["imported"] is True


def test_parent_image_requires_a_parent_manifest_before_dispatch(tmp_path, monkeypatch, capsys):
    reference = tmp_path / "ref.png"
    reference.write_bytes(picture())
    monkeypatch.setattr(cli, "ImageClient", lambda **kw: pytest.fail("must not construct client"))
    assert (
        cli.main(
            [
                "image",
                "edit",
                "--prompt",
                "Recolor",
                "--image",
                str(reference),
                "--parent-image",
                "2",
                "--output-dir",
                str(tmp_path / "out"),
            ]
        )
        == 1
    )
    assert "parent-manifest" in capsys.readouterr().err


@pytest.mark.parametrize("snapshot_name", ["reference-1", "mask", "markup"])
def test_tampered_edit_snapshot_refuses_dispatch(tmp_path, monkeypatch, capsys, snapshot_name):
    reference = tmp_path / "ref.png"
    reference.write_bytes(picture())
    overlay = tmp_path / "overlay.png"
    overlay.write_bytes(picture(mode="RGBA"))
    kind = "--mask" if snapshot_name == "mask" else "--markup"
    root, job, _ = submit(
        tmp_path,
        monkeypatch,
        capsys,
        "--image",
        str(reference),
        "--image",
        str(reference),
        kind,
        str(overlay),
        operation="edit",
    )
    snapshot = root / job["job_id"] / snapshot_name
    snapshot.chmod(0o600)
    snapshot.write_bytes(b"tampered")
    monkeypatch.setattr(cli, "ImageClient", lambda **kw: pytest.fail("must not dispatch"))
    assert cli.main(["jobs", "worker", job["job_id"], "--jobs-dir", str(root)]) == 0
    result = inspect(root, job, capsys)
    assert result["state"] == "failed"
    assert result["dispatched"] is False
    assert result["accounting"]["status"] == "not_dispatched"


@pytest.mark.parametrize(
    "parent_image,match", [(0, "one-based"), (2, "one-based"), (1, "included")]
)
def test_invalid_parent_fails_local_preflight(tmp_path, monkeypatch, capsys, parent_image, match):
    reference = tmp_path / "ref.png"
    reference.write_bytes(picture())
    other = tmp_path / "other.jpg"
    other.write_bytes(picture(fmt="JPEG"))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"schema_version": 3, "status": "complete", "images": [str(other)]})
    )
    monkeypatch.setattr(cli, "ImageClient", lambda **kw: pytest.fail("must not dispatch"))
    assert (
        cli.main(
            [
                "image",
                "edit",
                "--prompt",
                "Recolor",
                "--image",
                str(reference),
                "--parent-manifest",
                str(manifest),
                "--parent-image",
                str(parent_image),
                "--output-dir",
                str(tmp_path / "missing"),
                "--dry-run",
            ]
        )
        == 1
    )
    assert match in capsys.readouterr().err
    assert not (tmp_path / "missing").exists()
