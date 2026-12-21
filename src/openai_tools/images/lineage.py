"""Validated links to an existing saved artifact; never change reference order."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from ..storage import check_paths


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parent_metadata(path: Path, image_number: int, references: tuple[bytes, ...]) -> dict[str, Any]:
    check_paths([(path, False)])
    path = path.resolve()
    data = path.read_bytes()
    manifest = json.loads(data)
    if not isinstance(manifest, dict) or manifest.get("schema_version") not in (1, 2, 3, 4, 5):
        raise ValueError("parent must be a supported image manifest")
    if manifest.get("status") != "complete":
        raise ValueError("parent manifest must describe a complete saved run")
    images = manifest.get("images")
    if (
        not isinstance(images, list)
        or type(image_number) is not int
        or not 1 <= image_number <= len(images)
    ):
        raise ValueError("parent-image must select an existing one-based manifest image")
    if not isinstance(images[image_number - 1], str):
        raise ValueError("parent artifact must be a file path")
    artifact = Path(images[image_number - 1])
    if sys.platform == "win32":
        from ..windows_paths import check_name

        if os.name == "nt":
            check_name(str(artifact))  # Joining first can hide a drive-relative Windows name.
        check_paths([(path.parent / artifact, False)])
    artifact = (path.parent / artifact).resolve()
    with artifact.open("rb") as source:
        artifact_data = source.read(50 * 1024 * 1024)
    artifact_digest = digest(artifact_data)
    validate_image_hash(manifest, image_number, artifact_digest)
    numbers = [index for index, ref in enumerate(references, 1) if digest(ref) == artifact_digest]
    if not numbers:
        raise ValueError("selected parent artifact must be included in the ordered --image inputs")
    accounting = manifest.get("accounting") or {}
    if not isinstance(accounting, dict) or not isinstance(accounting.get("run_id", ""), str):
        raise ValueError("parent accounting run_id must be a string when present")
    return {
        "manifest": str(path),
        "manifest_sha256": digest(data),
        "run_id": accounting.get("run_id"),
        "image_number": image_number,
        "artifact": str(artifact),
        "artifact_sha256": artifact_digest,
        "reference_numbers": numbers,
    }


def validate_image_hash(manifest: dict[str, Any], image_number: int, sha256: str) -> None:
    """Check selected original against recorded hashes when the receipt includes them."""
    hashes = manifest.get("image_sha256")
    if hashes is not None and (
        not isinstance(hashes, list)
        or len(hashes) != len(manifest["images"])
        or hashes[image_number - 1] != sha256
    ):
        raise ValueError("saved manifest image hash differs from inspected original")
