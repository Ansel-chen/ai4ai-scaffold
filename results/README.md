# Results

Compact, machine-readable tables derived from the audited analyses in `../reports/data/`. These are the tables used by the README and docs; full precision is preserved in JSON.

| File | What it contains |
|---|---|
| `final-seven-conditions.json` | Canonical 7-condition result: per-dataset Content, macro Content/Strict/Format, Student calls, no-call counts, cap hits, prediction SHA, paired rescue/regress counts and CIs, direct 27B vs DeepSeek. |
| `final-seven-conditions.csv` | Flat table of the canonical conditions. |
| `prompt-ablation-2x2.json` | Four conditions, per-dataset Content, Strict/Format, caps, output tokens, macro contrasts and interaction CIs. |
| `eight-condition-validation.json` | 195-item screen, selected checkpoints, paired Strict changes, the failed 2B self-builder. |
| `earlier-4k-five-groups.json` | Historical 4K five-condition campaign; not canonical. |
| `followups-gepa-npo.json` | GEPA prompt seeds, NPO, selector ablation, GEPA-code; caveats included. |
| `registry.json` | The experiment registry (also in `../experiments/registry.json`). |

## Regenerate

```bash
python scripts/build_results.py
python scripts/plot_results.py
```

The build script reads:

- `reports/data/final-seven-analysis.json`
- `reports/data/prompt-ablation-analysis.json`
- `reports/data/eight-validation-analysis.json`
- and the audited values in the reports for the earlier 4K and follow-up tables.

It does **not** read raw runs or run a model. Per-dataset values are rounded to four decimals in the report; macro values come from the audited analysis file to avoid rounding drift. If a value disagrees with the JSON in `reports/data/`, the latter wins.

## Interpretation rules

- Content macro = unweighted mean of four benchmark accuracies, not pooled item accuracy.
- `rescued` / `regressed` are paired against 2B direct on the same item; counts sum to 3,705.
- `no_student_call_fraction` is observed execution provenance, not proof of which component determined a hybrid answer.
- Cap hits remain in the fixed denominator.
- The intervals are exploratory item-cluster intervals, not Builder-variance intervals.
- The 3,705-item split is an observed development test, not blind.
