#!/usr/bin/env python3
"""Write provenance/manifest.json: hashes of every published file plus the
canonical source hashes. Does not read raw runs or model weights."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "provenance" / "manifest.json"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if rel == Path("provenance/manifest.json"):
            continue
        if ".git" in rel.parts or "__pycache__" in rel.parts or ".pytest_cache" in rel.parts:
            continue
        if p.name.endswith(".pyc"):
            continue
        files.append({
            "path": str(rel),
            "bytes": p.stat().st_size,
            "sha256": sha(p),
        })

    data_manifest = json.loads((ROOT / "data/v3/manifest.json").read_text())
    value = {
        "schema": "ai4ai-scaffold-public-provenance-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "repository": "https://github.com/Ansel-chen/ai4ai-scaffold",
        "canonical_run": {
            "run": "frozen-test-resume-20261110-01",
            "completed_at_asia_shanghai": "2026-11-10T01:17:31+08:00",
            "n_conditions": 7,
            "n_per_condition": 3705,
            "n_scored_predictions": 25935,
            "source_manifest_sha256": "386e8966cffced706760b15fa3581da71cba5d74190494bf7abae0b03865b92a",
            "analysis_sha256": "a9950fa9948629c53248b3c6e2aed94fe5ff76b38cd4ae55f82cb7182ad5a332",
            "trace_analysis_sha256": "aa479e35a3de8fe8028679b92acf401765ffb463c0ecf014013e655a777b03a5",
        },
        "data": {
            "version": data_manifest.get("version"),
            "split_seed": data_manifest.get("split_seed"),
            "validation_file": "data/v3/validation.jsonl",
            "validation_sha256": "c5dd8a3c776085a86a9e04cc1f447fd4b49b24f4d43dee66914b6c8e56d6a06b",
            "test_file_withheld": "data/v3/hidden.jsonl",
            "test_sha256_expected": data_manifest.get("file_hashes", {}).get("hidden.jsonl")
            or "2668fa168d3ebd3fc80007f0c8307eda00204cde6ee98316eccb9f8aee0c351b",
        },
        "withheld": {
            "raw_run_store_bytes_approx": "4.7 GB",
            "raw_run_directories_approx": 115,
            "paired_traces": 11115,
            "reason": "test labels, per-item model traces, and model outputs are not redistributed",
        },
        "published_files": files,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(f"wrote {OUT} with {len(files)} files")


if __name__ == "__main__":
    main()
