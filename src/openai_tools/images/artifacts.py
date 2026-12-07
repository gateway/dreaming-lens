"""Exclusive image persistence shared by synchronous commands and job workers."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .client import ImageResult
from .options import CAPABILITY_VERSION, ImageOptions
from .streaming import ImagePreview


def dimension_metadata(options: ImageOptions) -> dict[str, Any]:
    return {
        "requested_dimensions": options.requested_dimensions,
        "resolved_size": options.size,
        "preset": options.preset,
        "capability_version": CAPABILITY_VERSION,
    }


@dataclass(frozen=True)
class ArtifactReceipt:
    manifest: Path
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {**self.data, "manifest": str(self.manifest)}


def save_artifacts(
    result: ImageResult,
    *,
    operation: str,
    options: ImageOptions,
    destination: Path,
    edit: dict[str, Any] | None = None,
    previews: list[dict[str, Any]] | None = None,
) -> ArtifactReceipt:
    """Save without overwriting. A missing manifest means incomplete persistence.

    recovery.json retains received usage before writing image bytes. On failure,
    retain the directory and any partial files; retrying persistence is not a new
    provider request. An entirely full/unavailable filesystem can prevent evidence
    writes too, so callers must also retain the result/accounting receipt.
    """
    destination = destination.resolve()
    paths = [
        str(destination / f"{i:03d}.{result.output_format}")
        for i in range(1, len(result.images) + 1)
    ]
    manifest = {
        "schema_version": 4 if edit is not None else 3,
        "status": "complete",
        "operation": operation,
        "model": result.model,
        "request_id": result.request_id,
        "usage": result.usage,
        "accounting": result.accounting,
        "options": options.request_parameters(),
        **dimension_metadata(options),
        "actual_dimensions": result.actual_dimensions,
        "images": paths,
    }
    if result.output_format == "svg":
        manifest["vector"] = {
            "media_type": "image/svg+xml",
            "validation": "static-vector-subset",
            "preview_status": "unavailable_no_renderer",
            "dimensions": "SVG viewport; requested size controls the reference raster",
        }
    if result.animations:
        manifest["animations"] = result.animations
    if previews:
        manifest["previews"] = previews
    if edit is not None:
        manifest["edit"] = edit
    if result.session is not None:
        manifest.update(
            schema_version=5,
            operation="session",
            session=result.session,
            options=result.session["effective_tool"],
            image_sha256=[hashlib.sha256(data).hexdigest() for data in result.images],
        )
    _write_json(destination / "recovery.json", {**manifest, "status": "saving"})
    for path, data in zip(paths, result.images, strict=True):
        with Path(path).open("xb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
    manifest_path = destination / "manifest.json"
    _write_json(manifest_path, manifest)
    return ArtifactReceipt(manifest_path, manifest)


def _write_json(path: Path, data: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


class PreviewWriter:
    """Save incomplete media separately from numbered final artifacts."""

    def __init__(self, destination: Path) -> None:
        self.destination = destination
        self.entries: list[dict[str, Any]] = []

    def __call__(self, preview: ImagePreview) -> None:
        path = self.destination / f"preview-incomplete-{preview.index}.{preview.output_format}"
        with path.open("xb") as output:
            output.write(preview.data)
            output.flush()
            os.fsync(output.fileno())
        self.entries.append(
            {"path": str(path.resolve()), "index": preview.index, "incomplete": True}
        )
