# Audited analyses and design snapshots

These files are copied from the project's audited reports and are the machine-readable source for the compact tables in `../../results/`.

| File | Source | What it contains |
|---|---|---|
| `final-seven-analysis.json` | `reports/trace-followup-20261103/test-analysis.json` | Per-condition checks, paired counts/CI, direct 27B vs DeepSeek comparison, inheritance/audit metadata. |
| `prompt-ablation-analysis.json` | `reports/prompt-ablation-20261029/analysis.json` | Four condition summaries, contrasts/interaction, cluster counts, repeat probe, limitations. |
| `eight-validation-analysis.json` | `reports/eight-validation-20261102/analysis.json` | Eight-condition 195-item screen, selected checkpoints, feedback access, paired changes. |
| `dataset-routing-analysis.json` | `reports/dataset-routing-4k-20261029.json` | Three-condition 4K routing rebuild and paired comparisons. |
| `selector-ablation-summary.json` | `reports/scaffold-methods-20261110/stage0-20261130/selector-ablation-summary-20261130.json` | Pareto/current_best per-seed results, per-dataset metrics, costs. |
| `selector-offline-audit.json` | same directory, `offline-audit.json` | Offline re-scoring/audit of the selector runs. |
| `gepa-code-audit.json` | `reports/scaffold-methods-20261110/stage2-20261130/gepa-code-finaldev-audit-20261203.json` | GEPA-code final-development chain audit. |
| `frozen-test-design.md` | `reports/trace-followup-20261103/design.md` | Original frozen-test design note. |
| `prompt-ablation-design.md` | `reports/prompt-ablation-20261029/design.md` | Original ablation design note. |
| `eight-validation-design.md` | `reports/eight-validation-20261102/design.md` | Original eight-condition design note. |
| `literature-source-inventory.json` | `reports/scaffold-methods-20261110/local-source-inventory.json` | Local paper/slide inventory and hashes. |
| `literature-reviewed-sources.json` | `reports/scaffold-methods-20261110/reviewed-source-files.json` | Official source files actually read for the method review. |
| `literature-official-repo-audit.json` | `reports/scaffold-methods-20261110/official-repository-audit.json` | Official repo/commit audit. |

The full raw runs and per-item traces are not included. See `../../provenance/`.
