"""Explicit historical/current image manifest imports; never submit requests."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from ..accounting import AccountingStore, CostEstimate
from ..accounting.observations import imported_observations
from ..accounting.store import validate_record_times
from .pricing import estimate_image_usage, validate_image_usage


def add_parser(actions: Any) -> None:
    parser = actions.add_parser("import", help="Import saved image usage without replay")
    parser.add_argument("--accounting-db", type=Path)
    parser.add_argument("manifests", nargs="+", type=Path)
    parser = actions.add_parser("reprice", help="Explicitly revalue a saved image run")
    parser.add_argument("--accounting-db", type=Path)
    parser.add_argument("run_id")


def run(args: argparse.Namespace) -> int:
    store = AccountingStore(args.accounting_db)
    result = (
        store.reprice(args.run_id, estimate_image_usage)
        if args.operation == "reprice"
        else {"imports": [import_manifest(path, store) for path in args.manifests]}
    )
    print(json.dumps(result))
    return 0


def import_manifest(path: Path, store: AccountingStore) -> dict[str, Any]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int:
        raise ValueError("manifest must have an integer schema_version")
    if manifest["schema_version"] not in (1, 2, 3, 4, 5):
        raise ValueError("unsupported image manifest schema")
    operations = ("session",) if manifest["schema_version"] == 5 else ("generate", "edit")
    if not isinstance(manifest.get("model"), str) or manifest.get("operation") not in operations:
        raise ValueError("manifest needs a model and a supported operation for its schema")
    usage = manifest.get("usage")
    if usage is not None and not isinstance(usage, dict):
        raise ValueError("manifest usage must be an object or null")
    request_id = manifest.get("request_id")
    if request_id is not None and not isinstance(request_id, str):
        raise ValueError("manifest request_id must be a string or null")
    accounting = manifest.get("accounting") or {}
    if not isinstance(accounting, dict):
        raise ValueError("manifest accounting must be an object")
    estimate_data = accounting.get("estimate")
    estimate = (
        CostEstimate.from_dict(estimate_data)
        if isinstance(estimate_data, dict) and validate_image_usage(usage) is None
        else estimate_image_usage(manifest["model"], usage)
    )
    run_id = accounting.get("run_id")
    if run_id is not None and not isinstance(run_id, str):
        raise ValueError("manifest run_id must be a string")
    start, end = validate_record_times(accounting.get("started_at"), accounting.get("finished_at"))
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False)
    record = {
        "run_id": run_id,
        "model": manifest["model"],
        "operation": manifest["operation"],
        "request_id": request_id,
        "usage": usage,
        "estimate": estimate.to_dict(),
        "started_at": start,
        "finished_at": end,
        "observations_before": imported_observations(accounting.get("observations_before")),
        "observations_after": imported_observations(accounting.get("observations_after")),
    }
    return store.import_record(record, hashlib.sha256(canonical.encode()).hexdigest())
