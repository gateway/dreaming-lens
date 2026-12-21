"""Local raster inspection derivatives and saved evidence; no provider or ledger writes."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from ..storage import check_paths
from .inputs import _load
from .lineage import digest, validate_image_hash


def inspect_images(
    images: Sequence[Path],
    *,
    output_dir: Path,
    max_edge: int = 1100,
    labels: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Write an exclusive report directory; originals are never modified.

    PNG/JPEG/WebP stills only, at most 16 images of <50 MiB / 16,777,216 pixels.
    Labels retain caller order. Adjacent manifests supply historical evidence only;
    missing/unrelated metadata means unknown cost, never a fresh ledger estimate.
    """
    if not 1 <= len(images) <= 16 or not 128 <= max_edge <= 1600:
        raise ValueError("inspect needs 1-16 images and max-edge from 128 to 1600")
    names = (
        list(labels) if labels is not None else [f"Image {n}" for n in range(1, len(images) + 1)]
    )
    if len(names) != len(images) or any(not isinstance(name, str) or not name for name in names):
        raise ValueError("each inspected image needs one nonempty label")
    if output_dir.is_symlink():
        raise ValueError("inspection output-dir must not be a symlink")
    destination = output_dir.resolve()
    entries = [_inspect(path.resolve(), name) for path, name in zip(images, names, strict=True)]
    # Exclusive directory creation prevents collisions with originals, symlinks or old reports.
    destination.mkdir(parents=True, exist_ok=False)
    for index, (entry, data) in enumerate(entries, 1):
        preview = destination / f"{index:03d}-preview.png"
        with Image.open(io.BytesIO(data)) as image:
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            oriented.convert("RGBA").save(preview, format="PNG")
            entry.update(preview=str(preview), preview_dimensions=list(oriented.size))
    report = {
        "schema_version": 1,
        "status": "inspection_ready",
        "images": [entry for entry, _ in entries],
        "html": str(destination / "index.html"),
        "report": str(destination / "inspection.json"),
        "assessment": "Local previews only; creative acceptance requires visual inspection.",
    }
    (destination / "index.html").write_text(_html(report), encoding="utf-8")
    (destination / "inspection.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def _inspect(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    data, fmt, dimensions = _load(path, max_pixels=16_777_216)
    return {
        "label": label,
        "original": str(path),
        "sha256": digest(data),
        "bytes": len(data),
        "format": fmt,
        "dimensions": list(dimensions),
        "evidence": _evidence(path, digest(data)),
    }, data


def _evidence(path: Path, sha256: str) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "cost": {"status": "unknown", "estimated_usd": None},
        "lineage": None,
        "reason": "No matching adjacent saved manifest; costs and lineage unknown.",
    }
    manifest_path = path.parent / "manifest.json"
    check_paths([(manifest_path, False)])
    if not manifest_path.is_file():
        return evidence
    with manifest_path.open("rb") as source:
        data = source.read(2 * 1024 * 1024)
    if len(data) >= 2 * 1024 * 1024:
        raise ValueError("inspection manifest must be under 2 MiB")
    manifest = json.loads(data)
    if not isinstance(manifest, dict) or manifest.get("schema_version") not in (1, 2, 3, 4, 5):
        raise ValueError("unsupported inspection manifest")
    images = manifest.get("images")
    if not isinstance(images, list) or any(not isinstance(item, str) for item in images):
        raise ValueError("inspection manifest needs image paths")
    paths = [(manifest_path.parent / item).resolve() for item in images]
    if path not in paths or manifest.get("status") != "complete":
        return evidence
    validate_image_hash(manifest, paths.index(path) + 1, sha256)
    accounting = manifest.get("accounting") or {}
    if not isinstance(accounting, dict):
        raise ValueError("inspection manifest accounting must be an object")
    return {
        "manifest": str(manifest_path),
        "manifest_sha256": digest(data),
        "model": manifest.get("model"),
        "run_id": accounting.get("run_id"),
        "requested_dimensions": manifest.get("requested_dimensions"),
        "resolved_size": manifest.get("resolved_size"),
        "cost": accounting.get("estimate") or evidence["cost"],
        "accounting_before": accounting.get("before"),
        "accounting_after": accounting.get("after"),
        "lineage": {"edit": manifest.get("edit"), "session": manifest.get("session")},
        "reason": "Saved manifest estimates and snapshots; not invoices or current credit.",
    }


def _html(report: dict[str, Any]) -> str:
    cards = []
    for entry in report["images"]:
        original = escape(Path(entry["original"]).as_uri(), quote=True)
        metadata = escape(json.dumps(entry, indent=2))
        cards.append(
            f"<section><h2>{escape(entry['label'])}</h2>"
            f'<a href="{original}">Original</a> · '
            f"{entry['dimensions'][0]} × {entry['dimensions'][1]}"
            f'<img src="{Path(entry["preview"]).name}" alt="{escape(entry["label"], quote=True)}">'
            f"<details><summary>Dimensions, hashes, lineage and cost evidence</summary>"
            f"<pre>{metadata}</pre></details></section>"
        )
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Image inspection</title><style>"
        "body{font:16px system-ui;margin:2rem;background:#15191c;color:#eee}"
        "main{display:flex;gap:1rem;align-items:start;flex-wrap:wrap}"
        "section{flex:1 1 320px;min-width:0}img{display:block;width:100%;height:auto;margin:1rem 0}"
        "a{color:#9bd7fa}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}"
        "</style><h1>Image inspection</h1><p>Ordered local previews. "
        "Costs are saved estimates; creative acceptance requires visual inspection.</p>"
        "<main>" + "".join(cards) + "</main></html>\n"
    )
