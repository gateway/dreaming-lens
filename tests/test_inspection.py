import hashlib
import json

from PIL import Image

from openai_tools import cli


def test_keyless_compare_preserves_originals_and_orders_bounded_previews(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    before, after, reference = [tmp_path / name for name in ("before.png", "after.png", "ref.png")]
    for path in (before, after, reference):
        Image.new("RGBA", (1800, 900), (20, 30, 40, 100)).save(path)
    originals = {path: path.read_bytes() for path in (before, after, reference)}
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 4,
                "status": "complete",
                "images": [str(after)],
                "model": "saved-model",
                "edit": {"parent": {"artifact": str(before)}},
                "accounting": {
                    "estimate": {"status": "estimated", "estimated_usd": "0.12"},
                    "before": {"known_estimated_usd": "1"},
                    "after": {"known_estimated_usd": "1.12"},
                },
            }
        )
    )
    destination = tmp_path / "comparison"
    assert (
        cli.main(
            [
                "image",
                "compare",
                str(before),
                str(after),
                "--reference",
                str(reference),
                "--output-dir",
                str(destination),
                "--max-edge",
                "600",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert [entry["label"] for entry in report["images"]] == ["Before", "After", "Reference 1"]
    for entry, path in zip(report["images"], originals, strict=True):
        assert path.read_bytes() == originals[path]
        assert entry["sha256"] == hashlib.sha256(originals[path]).hexdigest()
        assert entry["dimensions"] == [1800, 900]
        with Image.open(entry["preview"]) as preview:
            assert preview.size == (600, 300)
            assert preview.mode == "RGBA"
    assert report["images"][0]["evidence"]["cost"]["status"] == "unknown"
    saved = report["images"][1]["evidence"]
    assert saved["cost"]["estimated_usd"] == "0.12"
    assert saved["lineage"]["edit"]["parent"]["artifact"] == str(before)
    assert saved["accounting_before"]["known_estimated_usd"] == "1"
    assert (destination / "index.html").is_file()
    assert json.loads((destination / "inspection.json").read_text()) == report


def test_inspect_library_orients_exif_without_changing_encoded_original(tmp_path):
    import io

    from openai_tools.images import inspect_images

    image = Image.new("RGB", (300, 600))
    exif = image.getexif()
    exif[274] = 6
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    source = tmp_path / "oriented.jpg"
    source.write_bytes(buffer.getvalue())
    report = inspect_images([source], output_dir=tmp_path / "report", max_edge=300)
    assert report["images"][0]["dimensions"] == [300, 600]
    assert report["images"][0]["preview_dimensions"] == [300, 150]
    assert source.read_bytes() == buffer.getvalue()


def test_inspect_rejects_existing_output_directory_without_overwriting(tmp_path, capsys):
    source = tmp_path / "001-preview.png"
    Image.new("RGB", (16, 16)).save(source)
    original = source.read_bytes()
    assert cli.main(["image", "inspect", str(source), "--output-dir", str(tmp_path)]) == 1
    assert source.read_bytes() == original
    assert not (tmp_path / "inspection.json").exists()
    capsys.readouterr()


def test_inspect_rejects_bad_missing_and_oversized_inputs_before_writing(tmp_path, capsys):
    bad, huge, large_file = [tmp_path / name for name in ("bad.png", "huge.png", "large.png")]
    bad.write_bytes(b"not an image")
    Image.new("RGB", (4097, 4096)).save(huge)
    with large_file.open("wb") as output:
        output.truncate(50 * 1024 * 1024)
    for index, source in enumerate((bad, huge, large_file, tmp_path / "missing.png")):
        destination = tmp_path / f"report-{index}"
        assert cli.main(["image", "inspect", str(source), "--output-dir", str(destination)]) == 1
        assert not destination.exists()
        capsys.readouterr()


def test_inspect_rejects_changed_saved_hash_and_malformed_manifest(tmp_path, capsys):
    source = tmp_path / "image.png"
    Image.new("RGB", (16, 16)).save(source)
    manifest = tmp_path / "manifest.json"
    for value in (
        [],
        {
            "schema_version": 5,
            "status": "complete",
            "images": [str(source)],
            "image_sha256": ["incorrect"],
        },
    ):
        manifest.write_text(json.dumps(value))
        destination = tmp_path / "report"
        assert cli.main(["image", "inspect", str(source), "--output-dir", str(destination)]) == 1
        assert not destination.exists()
        capsys.readouterr()


def test_inspect_bounds_and_html_escaping(tmp_path, capsys):
    import pytest

    from openai_tools.images import inspect_images

    source = tmp_path / '<script>".png'
    Image.new("RGB", (16, 16)).save(source)
    for paths, edge in (([], 1100), ([source] * 17, 1100), ([source], 1), ([source], 1601)):
        with pytest.raises(ValueError):
            inspect_images(paths, output_dir=tmp_path / "bad", max_edge=edge)
    report = inspect_images([source], output_dir=tmp_path / "safe", labels=['<script>"'])
    html = (tmp_path / "safe" / "index.html").read_text()
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert report["images"][0]["preview_dimensions"] == [16, 16]


def test_inspection_rejects_dangling_output_symlink_without_creating_target(tmp_path):
    import pytest

    from openai_tools.images import inspect_images

    source = tmp_path / "image.png"
    Image.new("RGB", (16, 16)).save(source)
    destination = tmp_path / "report-link"
    target = tmp_path / "absent-target"
    destination.symlink_to(target, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        inspect_images([source], output_dir=destination)
    assert not target.exists()
