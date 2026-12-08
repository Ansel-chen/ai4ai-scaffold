# Tests

## Public smoke test

```bash
python -m pytest -q tests
```

`test_public_smoke.py` checks:

- the frozen protocol values in `run.py` / `evaluate.py`;
- the `TASK.md` Builder contract;
- the 195-item validation split and its hashes;
- that the 3,705-item test file is not published;
- the canonical result table and registry;
- the provenance manifest;
- that private artifacts (`runs/`, `.env`, test labels) are not committed.

No model or API call is made.

## Historical synthetic suite

`tests/legacy/legacy_core_checks.py` is the original end-to-end synthetic test file (fake model server, build/selection/evaluation loop). It was written against earlier harness revisions and **does not fully pass** against the later historical `run.py`; it is kept as an artifact, not as a gate. To run it explicitly:

```bash
python -m pytest -q tests/legacy/legacy_core_checks.py
```

Expect failures in the feedback/checkpoint tests that predate the later `paired-validation-v1` source-verification requirement. They are not evidence about the published results. The public smoke test is the maintained gate.
