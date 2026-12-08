# Withheld artifacts

The public repository ships code, the 195-item validation split, compact results, and curated reports. It does **not** ship the raw run store, the 3,705-item test labels, model weights, keys, or internal slides/papers.

This is not an accident of packaging. The raw store is large and contains per-item test labels and model traces; the test labels are the most sensitive part. The public evidence is designed to be auditable at the summary level without turning the repository into an answer key.

## Inventory

| Artifact | Approx. size | Location (private) | Why withheld | Public substitute |
|---|---:|---|---|---|
| Raw run store | **4.7 GB**, 115 run directories | `runs/` | Per-item prompts/responses, test labels, API usage, journals, checkpoints, paired traces | `results/`, `provenance/`, reports |
| 3,705-item development test | ~6.4 MB | `data/v3/hidden.jsonl` | Already-used development test; publishing labels would make it a public answer key | `data/v3/manifest.json` records its SHA-256; `prepare_data.py` can rebuild locally |
| Model weights | ~13 GB | shared cache / `models/` | Size; not redistributable here | model names and config; download from official sources |
| API keys | — | `.env` | Secret | `.env.example` with empty variables |
| Internal group-meeting slides and paper PDFs | ~60 MB | `组会/` | Not authored here / not redistributable | `docs/10-literature.md` links public papers |
| Full paired traces | ~78 MB (3 × 3,705) | `reports/trace-followup-20261103/test-paired-traces.jsonl` | Contains full test questions/gold and both answers | aggregate counts in `results/`; bounded cases in the report |
| Per-run audit receipts | MBs | `runs/*/completion-audit.json`, `runs/*-backup-receipt.json` | Paths and hashes of private artifacts | summarized in `experiment-integrity.md` |

The sizes are approximate and were measured when this repository was assembled. The raw store was not copied.

## What is published instead

- **Aggregate results**: per-condition macro, per-benchmark Content, paired rescue/regress counts, CIs, call/cap counts.
- **Compact analyses**: `reports/data/*.json` — the audited analysis files, with private path strings removed.
- **Reports**: the original Chinese reports, path-redacted, with the numbers and limitations unchanged.
- **Data provenance**: upstream commits/URLs/SHA-256; the validation split; the test-file hash.
- **Audit summary**: what was checked, what was missing, and what could not be reconstructed.

## Specific gaps that are preserved, not papered over

- **One DeepSeek response body was never saved** before a JSON parse error (2026-11-03). It cannot be reconstructed; it is not counted as a model zero and not fabricated. The successful requests around it are preserved.
- **Four in-flight requests** at a user pause are preserved as requested, not scored. They are not silently retried into the denominator.
- **Eleven 9B candidate `IndexError` rows** are real candidate execution failures, scored zero under the fixed denominator. They are not API failures and were not repaired by the operator.
- **Seven earlier segments** of the final lineage failed, were interrupted by the user, or hit a budget/service boundary; see the final report. They are preserved as separate statuses, not collapsed into a clean single run.
- **No full semantic human audit** of all 3,705 items. Machine checks cover all predictions; human reading is 11 complete + 2 partial cases.

## Can I get the raw data?

The repository does not provide a download. The author can be contacted about research collaboration or a controlled audit. Do not assume that a public GitHub repository implies permission to redistribute third-party benchmark data or model outputs.

## Verification without the raw store

You can still:

1. Rebuild the data from pinned public sources and check the manifest against `data/v3/manifest.json`.
2. Recompute the macro/paired tables from `reports/data/*.json` and compare with `results/`.
3. Re-run the synthetic tests.
4. Inspect the code path and the reports' per-item counts.
5. Ask for a specific audit artifact (e.g., a hash receipt) rather than the whole store.

What you cannot do without the raw store is re-score the exact 25,935 predictions or read every paired trace. That limitation is stated in the README and in `docs/09-limitations.md`.
