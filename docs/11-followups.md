# Follow-up method comparisons

After the seven-condition test, the project moved from "can a strong Builder help?" to "which outer-loop mechanism helps, and at what cost?" These experiments were run in a **separate local GEPA working tree**, not in the harness code shipped here. This page documents the results and the reasons they are not a new-method claim.

## Why a separate tree

- The official GEPA library is a large dependency with its own optimizer, adapter, and logging.
- The follow-ups need a different candidate representation (prompt text, then Python code) and a different budget accounting.
- Keeping them separate prevents the public harness from becoming a mixed framework and preserves the original AI4AI runs unchanged.

The local GEPA project pinned the official repository at commit `ce5b0d6e3d6af6c6dbec6de2c54536bbb961d309` (package 0.1.4). It uses the official `gepa.optimize` and `DefaultAdapter` for the prompt space, and a local adapter for the code space. The project did not rewrite the optimizer or add a custom reflection strategy.

## Fixed setup

| Item | Value |
|---|---|
| Student | Qwen3.5-2B BF16, temp 0, thinking false, 8,192 context, 4,096 output, one call per item in the code space |
| Teacher | qwen3.5-27b API; thinking 16K + answer 16K, Qwen sampling |
| Search data | 146 training / 48 validation / 1 isolation item, drawn from the observed pool |
| Development test | 3,705 items; observed, not blind |
| Prompt baseline | Same initial prompt, same system+user message shape |
| Code interface | `answer(example, student_call)`, exactly one Student call per item |
| Selection | 48-item validation, equal-weight Content macro; ties to earlier candidate |
| Seeds | 261201, 261202, 261203 |
| Budget | Native runs: up to 20 Teacher requests, 1,000 nominal Student optimization evaluations; actual usage reported. Not all methods consume the same amount. |

The 48-item validation set is small. A 21/48 → 24/48 change is 3 items. Do not read a 1–2 pp difference as a stable method effect.

## 1. GEPA prompt vs seed baseline

| Seed | Seed baseline | GEPA Pareto | GEPA current_best | NPO control |
|---:|---:|---:|---:|---:|
| 261201 | 46.75 | 45.67 | 46.83 | 47.76 |
| 261202 | 46.75 | 48.28 | 46.34 | 49.02 |
| 261203 | 46.75 | 48.40 | 47.49 | 47.21 |
| **Mean** | **46.75** | **47.45** | **46.89** | **48.00** |
| Range | — | 45.67–48.40 | 46.34–47.49 | 47.21–49.02 |

All values are Content macro on the 3,705-item development test. The seed baseline is the same initial prompt under the same message shape, so the comparison is at least message-compatible; it is not an equal-token or equal-cost comparison.

**What it suggests:** on this small sample, prompt optimization can move the score by a few points, but the seed-to-seed spread is larger than the difference between GEPA and current_best. NPO's simple single-lineage baseline is competitive on score while using more tokens.

**What it does not show:** that GEPA is better than NPO, that either generalizes to new stories, or that the gain is stable across searches. Three seeds are descriptive.

## 2. Selector ablation: instance Pareto vs current_best

Same official GEPA, same start, model, feedback batch, acceptance rule, validation set, and budget. The only switch is `candidate_selection_strategy`.

| Seed | Pareto | current_best | current_best − Pareto |
|---:|---:|---:|---:|
| 261201 | 45.665 | 46.827 | +1.16 pp |
| 261202 | 48.282 | 46.338 | −1.94 pp |
| 261203 | 48.399 | 47.493 | −0.91 pp |
| **Mean** | **47.449** | **46.886** | **−0.56 pp** |

Positive seeds: **1/3**. The current_best mean is +0.14 pp over the seed baseline (2/3 seeds positive), while Pareto is +0.70 pp over the seed baseline (2/3 seeds positive). The ranges overlap heavily.

The fixed 300-completed-optimization-score checkpoint was also reconstructed from each run's complete validation records; it is a cost-controlled comparison, not an independent test.

**Interpretation:** this is not evidence that Pareto selection is harmful in general. It is evidence that, in this small candidate pool and noisy 48-item validation, the selection strategy did not produce a stable advantage. A method claim would need more seeds and a larger validation/selection set.

## 3. GEPA-code: one selected candidate

| Metric | Value |
|---|---:|
| Run | `gepa-code-qwen27-s261201-finaldev-resume4-20261203` |
| Data | 3,705 development items |
| Content macro | 46.41% |
| Strict macro | 46.18% |
| Format macro | 81.37% |
| Student requests | 3,705 |
| Complete responses | 3,702 |
| Interrupted / failed requests | 3 (scored zero, preserved) |
| Output-limit hits | 670 / 3,705 (18.08%) |
| Candidate SHA-256 | `f59bb28a065287cc56613313953676f839ad68efb7de14987b6720496329fe59` |

**Important:** there is **no same-3,705 paired Vanilla baseline** for this candidate. The 46.41% is a candidate score, not an improvement claim. The candidate was selected on the 48-item validation set, and then evaluated once on the development test.

**Cap concentration:** 352/1,140 Hi-ToM and 262/855 MuMA-ToM responses hit the 4,096 cap. The report's descriptive association is strong: only 9/670 truncated responses were Content-correct (1.34%) vs 1,751/3,032 untruncated (57.75%). This is not a causal estimate; truncation is correlated with task difficulty and with the prompt's tendency to over-expand.

**Hypothesis for the next run:** shortening the reasoning prompt and requiring an earlier explicit option may reduce truncation. That is a hypothesis, not a demonstrated gain. It would need a paired validation comparison and then a new-story confirmation.

## 4. What the follow-ups collectively say

1. **Prompt space is not free.** GEPA can improve over a seed on some seeds, but the spread across three seeds is large and NPO is competitive.
2. **Selection strategy matters less than the candidate pool and metric noise** in this small sample. The Pareto-vs-current_best difference is not stable.
3. **Code-space optimization is feasible but cap-bound.** GEPA-code produced a valid candidate and a complete 3,705-item record, but 18% cap hits and no paired baseline prevent a performance claim.
4. **The measurement problem remains the bottleneck.** Without repeated independent builds and a new-story held-out set, a 1–3 pp difference cannot be attributed to a method.

## 5. What would make this a method paper

- Run **repeated independent builds** for each method (the roadmap suggests five as an exploratory target, not a power calculation).
- Match actual Teacher tokens/requests and Student optimization calls, not just "20 requests".
- Pre-declare a **new-story** confirmation set and do not use it for selection or human case reading.
- Report the distribution of final scores, the number of runs that beat the seed, the number that regress, and the worst subgroup.
- Include a cost curve at a fixed number of completed optimization evaluations (the 300-call checkpoint is a start).
- Freeze the provider model revision or at least record a revision ID; otherwise a re-run is a different condition.
- For code-space methods, run the **same 3,705 paired Vanilla** baseline and report the no-Student-call fraction.

Until then, the follow-ups are development evidence and a set of hypotheses, not a new method.

## 6. Where the raw follow-up records are

The GEPA working tree is separate from this repository. Its reports used here are:

- [`../reports/2026-11-30-followup-roadmap.md`](../reports/2026-11-30-followup-roadmap.md)
- [`../reports/2026-11-30-selector-ablation.md`](../reports/2026-11-30-selector-ablation.md)
- [`../reports/2026-12-03-gepa-code-finaldev.md`](../reports/2026-12-03-gepa-code-finaldev.md)

The compact values are in [`../results/followups-gepa-npo.json`](../results/followups-gepa-npo.json). The raw calls, candidates, and per-item records are in the private GEPA run store and are not published.
