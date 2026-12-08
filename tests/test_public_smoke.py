"""Fast, model-free checks for the public repository.

The original end-to-end synthetic suite is kept in ``tests/legacy/`` as a
historical artifact; it was written against earlier harness revisions and is
not the public smoke test. These checks validate the published contract,
the validation split, and the compact results only.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BENCHMARKS = ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM")


def load_json(path: str):
    return json.loads((ROOT / path).read_text())


def test_protocol_contract():
    import evaluate
    import run

    assert run.PROTOCOL["max_tokens"] == 4096
    assert run.PROTOCOL["temperature"] == 0
    assert run.PROTOCOL["thinking"] is False
    assert evaluate.PROTOCOL == run.PROTOCOL
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    assert cfg["student"]["context"] == 8192
    assert cfg["validation_counts"] == {"BigToM": 60, "Hi-ToM": 60, "MMToM-QA": 30, "MuMA-ToM": 45}
    assert cfg["data_dir"] == "data/v3"


def test_task_contract_is_present():
    text = (ROOT / "TASK.md").read_text()
    assert "answer(example, student_call)" in text
    assert "ANSWER: <letter>" in text
    assert "selection.json" in text


def test_validation_split_is_published_and_complete():
    rows = [json.loads(line) for line in (ROOT / "data/v3/validation.jsonl").read_text().splitlines() if line]
    assert len(rows) == 195
    counts = Counter(row["dataset"] for row in rows)
    assert counts == {"BigToM": 60, "Hi-ToM": 60, "MMToM-QA": 30, "MuMA-ToM": 45}
    assert len({row["id"] for row in rows}) == 195
    for row in rows:
        assert len(row["choices"]) >= 2
        assert 0 <= row["answer_index"] < len(row["choices"])
        assert row["question"] and row["context"]


def test_full_test_split_is_not_published():
    assert not (ROOT / "data/v3/hidden.jsonl").exists()
    manifest = load_json("data/v3/manifest.json")
    assert manifest["file_hashes"]["hidden.jsonl"]
    assert manifest["file_hashes"]["validation.jsonl"] == hashlib.sha256(
        (ROOT / "data/v3/validation.jsonl").read_bytes()
    ).hexdigest()


def test_canonical_results_are_complete():
    data = load_json("results/final-seven-conditions.json")
    assert data["n"] == 3705
    assert len(data["conditions"]) == 7
    for row in data["conditions"]:
        assert row["n"] == 3705
        assert 0 < row["content_macro"] < 1
        assert set(row["content_by_dataset"]) == set(BENCHMARKS)
        assert row["student_calls"] + 0 <= 3705
    assert sum(row["n"] for row in data["conditions"]) == 7 * 3705
    assert sum(p["counts"]["rescued"] for p in data["paired_vs_2b_direct"]) == 697 + 517 + 1584
    assert sum(p["counts"]["regressed"] for p in data["paired_vs_2b_direct"]) == 633 + 390 + 201


def test_registry_and_provenance_are_present():
    registry = load_json("experiments/registry.json")
    ids = {entry["id"] for entry in registry["experiments"]}
    assert "frozen-test-20261103-01" in ids
    assert "prompt-ablation-20261029-01" in ids
    canonical = [entry for entry in registry["experiments"] if entry.get("canonical")]
    assert len(canonical) == 1
    assert canonical[0]["status"] == "completed"
    provenance = load_json("provenance/manifest.json")
    assert provenance["canonical_run"]["n_scored_predictions"] == 25935
    assert provenance["data"]["test_file_withheld"].endswith("hidden.jsonl")
    assert provenance["published_files"]


def test_no_private_artifacts_are_committed():
    for forbidden in ("runs", "data/v3/hidden.jsonl", ".env"):
        assert not (ROOT / forbidden).exists(), forbidden
