"""Validated image requests and private immutable input snapshots for local jobs."""

from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..storage import check_paths
from .client import ImageSource, prepare_edit, validate_prompt
from .conversation import SessionContext
from .lineage import digest, parent_metadata
from .options import ImageOptions


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    options: ImageOptions
    operation: str = "generate"
    images: tuple[ImageSource, ...] = ()
    mask: ImageSource | None = None
    timeout: float = 300
    markup: ImageSource | None = None
    parent_manifest: Path | None = None
    parent_image: int = 1
    session: SessionContext | None = None
    _sources: tuple[str, ...] = field(init=False, default=())
    _parent: dict[str, Any] | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        validate_prompt(self.prompt)
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("timeout must be a positive finite number of seconds")
        if self.operation not in ("generate", "edit"):
            raise ValueError("operation must be generate or edit")
        if self.session is not None:
            self.session.validate(self.options, self.mask, self.markup)
        if self.operation == "generate" and (
            self.images or self.mask is not None or self.markup is not None or self.parent_manifest
        ):
            raise ValueError("generate does not accept image inputs")
        if self.parent_manifest is None and self.parent_image != 1:
            raise ValueError("parent-image requires parent-manifest")
        if self.images or (self.operation == "edit" and self.session is None):
            self.options.validate_edit(mask=self.mask is not None, markup=self.markup is not None)
            uploads, overlay = prepare_edit(self.images, self.mask, markup=self.markup)
            sources = tuple(
                str(Path(source).resolve()) if isinstance(source, (str, Path)) else "encoded bytes"
                for source in self.images
            )
            object.__setattr__(self, "_sources", sources)
            object.__setattr__(self, "images", tuple(upload[1] for upload in uploads))
            if overlay is not None:
                object.__setattr__(
                    self, "markup" if self.markup is not None else "mask", overlay[1]
                )
            if self.parent_manifest is not None:
                object.__setattr__(
                    self,
                    "_parent",
                    parent_metadata(
                        self.parent_manifest,
                        self.parent_image,
                        tuple(upload[1] for upload in uploads),
                    ),
                )

    def snapshot(self, directory: Path) -> str:
        check_paths([(directory, True)])
        inputs = {}
        for index, data in enumerate(self.images):
            assert isinstance(data, bytes)
            inputs[f"reference-{index}"] = _save_input(directory, f"reference-{index}", data)
        if self.mask is not None:
            assert isinstance(self.mask, bytes)
            inputs["mask"] = _save_input(directory, "mask", self.mask)
        if self.markup is not None:
            assert isinstance(self.markup, bytes)
            inputs["markup"] = _save_input(directory, "markup", self.markup)
        options = {
            **{k: v for k, v in self.options.request_parameters().items() if k != "svg"},
            **self.options.requested_dimensions,
            "preset": self.options.preset,
            "svg_model": self.options.svg_model,
        }
        data = json.dumps(
            {
                "prompt": self.prompt,
                "operation": self.operation,
                "options": options,
                "timeout": self.timeout,
                "inputs": inputs,
                "sources": self._sources,
                "parent": self._parent,
                "session": asdict(self.session) if self.session is not None else None,
            },
            sort_keys=True,
        ).encode()
        _save_input(directory, "request.json", data)
        return hashlib.sha256(data).hexdigest()

    @classmethod
    def load(cls, directory: Path, fingerprint: str) -> ImageRequest:
        data = _read_input(directory, "request.json", fingerprint)
        request = json.loads(data)
        inputs = request["inputs"]
        references = [
            _read_input(directory, f"reference-{index}", inputs[f"reference-{index}"])
            for index in range(len(inputs) - int("mask" in inputs) - int("markup" in inputs))
        ]
        mask = _read_input(directory, "mask", inputs["mask"]) if "mask" in inputs else None
        result = cls(
            request["prompt"],
            ImageOptions(**{k: v for k, v in request["options"].items() if k != "stream"}),
            request["operation"],
            tuple(references),
            mask,
            request["timeout"],
            markup=_read_input(directory, "markup", inputs["markup"])
            if "markup" in inputs
            else None,
            session=SessionContext(**request["session"]) if request.get("session") else None,
        )
        object.__setattr__(result, "_sources", tuple(request.get("sources", result._sources)))
        object.__setattr__(result, "_parent", request.get("parent"))
        return result

    def edit_metadata(self, directory: Path | None = None) -> dict[str, Any] | None:
        """Number-to-source mapping with byte hashes and optional private snapshot paths."""
        if self.operation != "edit":
            return None
        references = []
        for index, (data, source) in enumerate(zip(self.images, self._sources, strict=True)):
            assert isinstance(data, bytes)
            ref = {"number": index + 1, "source": source, "sha256": digest(data)}
            if directory is not None:
                ref["snapshot"] = str(directory.resolve() / f"reference-{index}")
            references.append(ref)
        overlays = {}
        for name in ("mask", "markup"):
            data = getattr(self, name)
            if data is not None:
                overlays[name] = {"sha256": digest(data)}
                if directory is not None:
                    overlays[name]["snapshot"] = str(directory.resolve() / name)
        return {"references": references, **overlays, "parent": self._parent}


def _save_input(directory: Path, name: str, data: bytes) -> str:
    path = directory / name
    with path.open("xb") as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())
    if os.name != "nt":
        path.chmod(0o400)
    return hashlib.sha256(data).hexdigest()


def _read_input(directory: Path, name: str, digest: str) -> bytes:
    if Path(name).name != name:
        raise ValueError("invalid snapshot input name")
    check_paths([(directory / name, True)])
    data = (directory / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("private request/input snapshot changed; dispatch refused")
    return data
