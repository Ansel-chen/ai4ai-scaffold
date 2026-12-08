# Experiment index

`registry.json` is the machine-readable index used by AI agents and scripts. It is intentionally compact: one entry per major experiment, with date, kind, status, N, number of conditions, headline, whether it is canonical, and the public sources.

## Status vocabulary

| Status | Meaning |
|---|---|
| `completed` | All planned conditions finished and were evaluated under the stated protocol. |
| `completed-with-one-failure` | Overall campaign usable, but at least one condition failed and is preserved as failed (not silently replaced). |
| `failed` | The condition did not produce a valid candidate or a complete evaluation. The raw record is preserved; it is not a model score of zero unless the report says so. |
| `interrupted_by_user` | Stopped on explicit user request; complete and in-flight records preserved. |
| `paused` | Not running; may be resumed only after explicit instruction. |

## Canonical vs historical

`frozen-test-20261103-01` is the canonical seven-condition result. Other main campaigns are historical: they use different budgets, task text, feedback versions, or selection histories. Do not merge them into one table.

## Entry schema

```json
{
  "id": "frozen-test-20261103-01",
  "date": "2026-11-03 to 2026-11-10",
  "kind": "main | diagnostic | validation-screen | follow-up | data",
  "status": "completed | failed | ...",
  "question": "one sentence",
  "n": 3705,
  "conditions": 7,
  "headline": "one or two sentences with the key numbers",
  "canonical": true,
  "sources": ["reports/...", "results/..."]
}
```

## How to add an entry

1. Run the experiment under a pre-declared protocol; preserve failures and in-flight requests.
2. Write a report under `reports/` with the actual per-item audit path.
3. Add compact numbers to `results/` (do not hand-edit an audited JSON).
4. Add the registry entry with the real status and sources.
5. If the new experiment is not canonical, say so; do not overwrite the canonical result.

## Quick view

| ID | Canonical | Status | Headline |
|---|---|---|---|
| `frozen-test-20261103-01` | **yes** | completed | 27B scaffold 51.64 vs 2B 46.74 Content (+4.90 pp); 9B +1.98 (CI crosses 0); DeepSeek system 86.29 (93.8% no Student call) |
| `prompt-ablation-20261029-01` | no | completed | 2×2 prompt interaction; analysis is not a free win |
| `paired-validation-20261102` | no | completed with one failure | 195-item screen; seven valid rows; 2B self failed |
| `dataset-routing-4k-20261029-01` | no | completed | 9B 47.07, DeepSeek 86.02; routing hint + 4K build changed together |
| `self-scaffold-20261029-01` | no | failed | 3/3 candidate rounds failed tool protection; Vanilla retained |
| `five-groups-4k-20261021` | no | completed | earlier 4K campaign; scaffolds selected under 2K |
| `gepa-prompt-20261111` | no | completed | GEPA prompt 47.45 mean vs seed 46.75; NPO 48.00 |
| `selector-ablation-20261130` | no | completed | Pareto 47.45 vs current_best 46.89; −0.56 pp, 1/3 seeds positive |
| `gepa-code-20261203` | no | completed | one candidate 46.41 Content; no paired Vanilla baseline |

Open `registry.json` for the exact sources.
