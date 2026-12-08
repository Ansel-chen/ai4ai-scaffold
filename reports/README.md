# Reports

These are the original lab reports (Chinese), curated for the public repository. They are the primary narrative evidence for the numbers in `results/` and `docs/`. They have not been rewritten to fit the public summary; the only edits are:

- a public-repository note at the top,
- redaction of private filesystem paths (`private://…`, `~/…`),
- a few relative links updated to point at files that are included here.

The numbers, tables, limitations, and claims are unchanged.

## Start with these

| Report | What it answers | Why read it |
|---|---|---|
| [`2026-11-10-frozen-seven-condition-test.md`](2026-11-10-frozen-seven-condition-test.md) | Canonical seven-condition result: 3,705 items, paired rescue/harm, DeepSeek program analysis, 27B/DeepSeek direct comparison, audit scope. | The main result. |
| [`2026-11-02-prompt-ablation-2x2.md`](2026-11-02-prompt-ablation-2x2.md) | Human-controlled 2×2 prompt ablation; interaction; Hi-ToM cap behavior. | The cleanest diagnostic experiment. |
| [`2026-11-02-eight-condition-validation.md`](2026-11-02-eight-condition-validation.md) | 195-item screen and Builder selection; seven valid conditions, 2B self failure. | How the frozen test's conditions were chosen. |
| [`2026-10-29-dataset-routing-4k.md`](2026-10-29-dataset-routing-4k.md) | 4K rebuild with the dataset-routing hint; 9B 47.07, DeepSeek 86.02, 2B retained Vanilla. | Why the routing hint is not a single-factor result. |
| [`2026-10-21-five-groups-4k.md`](2026-10-21-five-groups-4k.md) | Earlier five-condition 4K campaign. | Historical comparison; note the 2K-selected scaffolds. |
| [`2026-10-29-six-groups-4k.md`](2026-10-29-six-groups-4k.md) | 2B self-builder failure and six-group descriptive table. | Negative result and batch difference. |
| [`2026-11-02-research-direction.md`](2026-11-02-research-direction.md) | The research question and the feedback/search roadmap. | Why the project moved to paired feedback and method comparison. |
| [`2026-11-10-methods-and-literature-review.md`](2026-11-10-methods-and-literature-review.md) | Literature and method screening: GEPA, ADAS, UserHarness, NPO, AFlow, Meta-Skills, HC, Recuris. | The literature map in detail. |
| [`2026-11-30-followup-roadmap.md`](2026-11-30-followup-roadmap.md) | Follow-up protocol: GEPA/NPO prompt space, code space, selection, new-story held-out. | What was planned after the seven-condition test. |
| [`2026-11-30-selector-ablation.md`](2026-11-30-selector-ablation.md) | GEPA Pareto vs current_best, three seeds. | The selector result and its caveats. |
| [`2026-12-03-gepa-code-finaldev.md`](2026-12-03-gepa-code-finaldev.md) | GEPA-code candidate on 3,705 items. | A feasibility/cap result, not a Vanilla improvement. |
| [`2026-11-02-qwen-api-admission.md`](2026-11-02-qwen-api-admission.md) | Qwen API connectivity admission. | Why the 27B Builder was added; not a ToM result. |

## Machine-readable data

`data/` contains the smaller audited analyses and protocol/design snapshots that the reports refer to:

- `final-seven-analysis.json`
- `prompt-ablation-analysis.json`
- `eight-validation-analysis.json`
- `selector-ablation-summary.json`
- `selector-offline-audit.json`
- `gepa-code-audit.json`
- `dataset-routing-analysis.json`
- design/protocol notes (`frozen-test-design.md`, `prompt-ablation-design.md`, `eight-validation-design.md`)
- literature source inventory and official-repo audit

The **full** raw records — per-item prompts, responses, API usage, journals, calls, and 11,115 paired traces — are in the private run store, not here. They are summarized in [`../provenance/experiment-integrity.md`](../provenance/experiment-integrity.md) and [`../provenance/withheld-artifacts.md`](../provenance/withheld-artifacts.md).

## Link policy

Some original links point to `runs/…`, `test-cases/…`, or `analysis.json` in the private tree. Those links are intentionally not rewritten into fake public paths. A broken link means "the original artifact is private and is not shipped", not "the number is missing". Where a compact analysis is included, the link was updated to `data/…`.

## Reading the Chinese reports

The reports are written for the project's internal record. Key terms:

- **验证集** — 195-item validation split, used for Builder feedback/selection.
- **开发测试 / hidden** — 3,705-item development test, not blind.
- **Strict / Content / Format** — the three metrics; Content is the public primary.
- **救回 / 损害** — rescued / regressed relative to paired Vanilla.
- **触顶** — output-limit hit.
- **脚手架** — scaffold; **直答** — direct answer.
