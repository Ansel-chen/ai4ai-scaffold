# Experiment log

This is the complete public index of the project's major experiments. The machine-readable version is [`../experiments/registry.json`](../experiments/registry.json). Numbers below are rounded for orientation; the tables in [`05-results.md`](05-results.md) and the JSON files in [`../results/`](../results/) are authoritative.

## Timeline

| Date (Asia/Shanghai) | ID | Kind | N | Status | One-line result |
|---|---|---|---:|---|---|
| 2026-10-09/10 | `data-v3-construction` | data | 3,900 | completed | 195 validation + 3,705 development test; fixed 5% split |
| 2026-10-10–15 | early loops | main (historical) | 3,705 | completed | 768–2,048 budgets; 9B gains did not hold |
| 2026-10-19 | `five-groups-2048` | main (historical) | 3,705 | completed | uniform 2,048-budget five conditions |
| 2026-10-21/22 | `five-groups-4k-20261021` | main | 3,705 | completed | 2B 46.40, 9B 55.97, DeepSeek 64.54, 9B scaffold 50.34, DeepSeek scaffold 86.49 (Strict) |
| 2026-10-29 | `self-scaffold-20261029-01` | main | 3,705 | **failed** | 3/3 candidate rounds failed tool-call protection; Vanilla retained |
| 2026-10-29 | `dataset-routing-4k-20261029-01` | main | 3,705 | completed | 9B 47.07, DeepSeek 86.02, 2B self failed; 9B did not reproduce 50.34 |
| 2026-10-29–11-02 | `prompt-ablation-20261029-01` | diagnostic | 3,705 × 4 | completed | U-A 49.05, U-D 47.57, R-A 42.33, R-D 47.20 Content macro |
| 2026-11-02 | `paired-validation-20261102` | validation screen | 195 | completed with one failure | 7 valid rows; 2B self failed; DeepSeek scaffold 92.78 Strict |
| 2026-11-03–11-10 | `frozen-test-20261103-01` | **canonical main** | 3,705 × 7 | completed | 2B 46.74, 9B 60.83, 27B 68.51, DeepSeek 68.94; 9B scaffold 48.72, 27B scaffold 51.64, DeepSeek system 86.29 Content |
| 2026-11-11–11-26 | `gepa-prompt-20261111` | follow-up | 3,705 | completed | GEPA prompt Pareto mean 47.45 vs seed 46.75; NPO control 48.00 |
| 2026-11-30 | `selector-ablation-20261130` | follow-up | 3,705 | completed | Pareto 47.45 vs current_best 46.89; −0.56 pp, 1/3 seeds positive |
| 2026-12-01/03 | `gepa-code-20261203` | follow-up | 3,705 | completed | GEPA-code candidate 46.41 Content; no paired Vanilla baseline |

---

## 1. Data v3 and the reproduction audit (2026-10-09/10)

**Question.** Can the four benchmark sources be converted into a common multiple-choice format with traceable provenance and a fixed 195/3,705 split?

**Actions.**

- Pinned every upstream file to a commit and SHA-256 in `data/upstream/sources.json`.
- Ran the official BigToM `generate_conditions.py` unchanged; used the four forward belief/action CSVs (800 items).
- Built 400 goal items from the original Desire Question and aware/unaware labels. Where the official answer pair was ambiguous, used the original two answer candidates or Yes/No; no model-generated labels.
- Restored Hi-ToM's official Note (observation, communication, trust assumptions).
- Adapted MMToM-QA as text questions and MuMA-ToM with strict episode association.
- Found and fixed a BigToM single-option conversion bug from an earlier version.
- Fixed the validation split at 5% per benchmark with `random.Random(260812307).sample`.

**Result.** 1,200 BigToM + 1,200 Hi-ToM + 600 MMToM-QA + 900 MuMA-ToM = 3,900. Validation 195, development test 3,705. Same-story overlap across the split is counted and disclosed. The test labels are withheld from the public repository.

**Evidence status.** Data/provenance; no model score. See [`../data/QUALITY.md`](../data/QUALITY.md) and [`08-data.md`](08-data.md).

---

## 2. Early loops and protocol stabilization (2026-10-10–15)

**Question.** Does a 9B Builder improve a frozen 2B Student? How should feedback be presented; how should code errors, output caps, and context compaction be handled?

**What happened.**

- The first conditions used 768- and 2,048-token answer budgets and a 9B local Builder through Qwen Code.
- A 2026-10-15 continuation produced a 9B candidate at 46.42% versus Vanilla 46.43% on 3,705 items, with 543 rescued and 611 regressed (descriptive; not a clean independent repeat).
- The harness was tightened: restricted imports/builtins, exact `ANSWER:` format, source-edit replay, fresh sessions, no auto-compaction, output-cap records, and a distinction between API failures and candidate errors.
- DeepSeek was added as a stronger Builder reference; the 9B/DeepSeek direct-answer conditions were added later.

**Why it matters.** It established that a plausible-looking 9B improvement can vanish on the full development set, and that the measurement/provenance rules need to be part of the protocol, not an afterthought.

**Evidence status.** Historical. These runs are not mixed into the final 4K table. See the internal review in [`../reports/2026-11-10-methods-and-literature-review.md`](../reports/2026-11-10-methods-and-literature-review.md).

---

## 3. Five-condition 2K campaign (2026-10-19)

**Question.** With a uniform 2,048 answer budget, how do 2B direct, 9B direct, DeepSeek direct, 9B Builder, and DeepSeek Builder compare?

**Design.** One paired Vanilla per run; Builder writes code, validates on 195 items, selects a checkpoint, host freezes and evaluates on 3,705. No test feedback.

**Result.** The campaign fixed the main table structure, the "R counts independent runs, not candidate revisions" rule, and the no-Student-call accounting. The exact scores are historical and were later superseded by the 4K campaign; do not mix them with the final table.

**Evidence status.** Historical. The public report is [`../reports/2026-10-21-five-groups-4k.md`](../reports/2026-10-21-five-groups-4k.md) (the report focuses on the 4K follow-up but records the 2K → 4K provenance).

---

## 4. Five-condition 4K campaign (2026-10-21/22)

**Question.** At a uniform 4,096 answer budget, what are the five main conditions?

**Conditions.** 2B direct, 9B direct, DeepSeek direct, 9B scaffold → 2B, DeepSeek scaffold system.

**Result (Strict macro).**

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Strict macro | Content macro |
|---|---:|---:|---:|---:|---:|---:|
| 2B direct | 66.49 | 45.18 | 40.00 | 33.92 | 46.40 | 46.40 |
| 9B direct | 60.70 | 42.02 | 52.28 | 68.89 | 55.97 | 60.98 |
| DeepSeek direct | 83.51 | 62.54 | 44.04 | 68.07 | 64.54 | 68.53 |
| 9B scaffold → 2B | 75.53 | 37.46 | 48.95 | 39.42 | 50.34 | 50.42 |
| DeepSeek scaffold system | 84.82 | 79.56 | 90.00 | 91.58 | 86.49 | 86.49 |

**Important caveat.** Both scaffold rows were selected on the 195-item validation set under the earlier **2K** answer budget and then re-evaluated at 4K. They are fixed-source configuration diagnostics, not fresh 4K Builder replications. The 9B and DeepSeek direct rows were measured in this campaign; the 2B row differs slightly from the final seven-condition run (46.40 vs 46.74) because of cross-batch execution differences.

**Evidence status.** Historical, but the numbers are valid for their stated protocol. See [`../reports/2026-10-21-five-groups-4k.md`](../reports/2026-10-21-five-groups-4k.md).

---

## 5. 2B self-builder (2026-10-29)

**Question.** Can the frozen 2B model, using the same coding profile as the 9B Builder, write a scaffold for itself?

**Design.** New `--builder self`, 128K coding context, 32K output, thinking true, original Qwen sampling. It starts from STUB, gets the same validation feedback and three rounds, selects a checkpoint, and is evaluated on 3,705 items if successful.

**Result.** All three candidate rounds failed Qwen Code tool-call protection. The model's raw selection was `{"run": "000", ...}`, which the host rejected; the run is preserved as failed. No self-written candidate was validated, so there is no 2B self-build score. The model was not repaired or re-selected by the operator.

**Evidence status.** Failed run; retained intentionally. See [`../reports/2026-10-29-six-groups-4k.md`](../reports/2026-10-29-six-groups-4k.md).

---

## 6. Dataset-routing 4K rebuild (2026-10-29)

**Question.** Does an explicit hint that a scaffold may branch by `dataset` change what three Builders produce?

**Design.** The exact user-authorized sentence was added to `TASK.md` once. 9B, DeepSeek, and 2B each start from STUB, build with 4K validation/answer, select a checkpoint, and are evaluated on 3,705 items with a same-batch Vanilla.

**Result (Strict macro).**

| Condition | Test | Δ vs same-batch Vanilla | Student calls | No-call |
|---|---:|---:|---:|---:|
| Same-batch 2B Vanilla | 46.43 | — | 3,705 | 0% |
| 9B scaffold → 2B | 47.07 | +0.64 pp | 3,705 | 0% |
| DeepSeek scaffold system | 86.02 | +39.59 pp | 359 | 90.31% |
| 2B self-builder (retained Vanilla) | 46.64 | +0.21 pp (not attributable) | 3,705 | 0% |

**Interpretation.** The 9B result (47.07) did not reproduce the earlier 50.34; the change combined the routing hint and the 4K build budget, so it is **not** a single-factor "routing helped/hurt" result. The 2B retained-Vanilla difference (46.64 vs 46.43) comes from 50 answer changes across repeat inference with identical prompts; it is not a self-build gain. The DeepSeek code branches by dataset in practice, but a branch existing does not make the branch correct.

**Evidence status.** Completed, but non-canonical and not single-factor. See [`../reports/2026-10-29-dataset-routing-4k.md`](../reports/2026-10-29-dataset-routing-4k.md).

---

## 7. 2×2 prompt ablation (2026-10-29 to 2026-11-02)

**Question.** Two prompt-level factors: unified vs dataset-routed task steps; explicit analysis output vs answer only. Do they interact?

**Design.** Four conditions, each 3,705 items, plus a 195-item exact-request repeat probe. The task-step texts were extracted from the old/new frozen Teacher code by AST; the common question/Choices layout, full `ANSWER` instruction, and frozen Content/Strict scorer were held fixed. Student: 2B BF16, temp 0, thinking false, 4,096 output, 8,192 context, one call per item, up to 4 concurrent. Balanced interleaving by seed 291029. Total 15,795 valid calls.

**Result (Content macro).**

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Macro |
|---|---:|---:|---:|---:|---:|
| U-A unified + analysis | 76.58 | 31.67 | 47.72 | 40.23 | **49.05** |
| U-D unified + answer only | 68.33 | 44.65 | 42.11 | 35.20 | 47.57 |
| R-A routed + analysis | 68.86 | 26.49 | 37.37 | 36.61 | 42.33 |
| R-D routed + answer only | 67.46 | 42.81 | 42.63 | 35.91 | 47.20 |

**Key contrasts.** Analysis effect under unified prompt +8.25 pp on BigToM [5.62, 10.85], but −12.98 on Hi-ToM [−17.75, −8.24]; interaction on the macro −6.35 pp [−8.44, −4.28]. Analysis groups hit the 4K cap on 570 (U-A) and 882 (R-A) of 3,705 items; direct groups on 0.

**Interpretation.** "Print analysis" is not a free capability boost. Its effect depends on the task description and the output budget. This is a human-controlled prompt recombination, not a Builder artifact, and it does not measure internal reasoning.

**Evidence status.** Completed diagnostic; observed development data. See [`../reports/2026-11-02-prompt-ablation-2x2.md`](../reports/2026-11-02-prompt-ablation-2x2.md).

---

## 8. Eight-condition validation screen (2026-11-02)

**Question.** After adding 27B and `paired-validation-v1` feedback, which conditions should be frozen for the final test?

**Design.** 195 validation items, eight conditions: four direct (2B/9B/27B/DeepSeek) and four scaffolds (2B self, 9B, 27B, DeepSeek). Builders use up to 3 rounds, select a validated checkpoint; host evaluates the selected source. No 3,705 test evaluation.

**Result (Strict macro).**

| Condition | Big | Hi | MM | Mu | Strict | Content | Selected round |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B direct | 56.67 | 35.00 | 33.33 | 35.56 | 40.14 | 40.14 | — |
| 9B direct | 58.33 | 26.67 | 60.00 | 64.44 | 52.36 | 56.67 | — |
| 27B direct | 85.00 | 73.33 | 53.33 | 57.78 | 67.36 | 67.36 | — |
| DeepSeek direct | 78.33 | 58.33 | 43.33 | 62.22 | 60.56 | 66.67 | — |
| 2B self | — | — | — | — | — | — | failed |
| 9B scaffold | 88.33 | 28.33 | 43.33 | 40.00 | 50.00 | 50.00 | 3 |
| 27B scaffold | 70.00 | 41.67 | 63.33 | 40.00 | 53.75 | 53.75 | 3 |
| DeepSeek scaffold | 100.00 | 80.00 | 100.00 | 91.11 | 92.78 | 92.78 | 3 |

**What it established.** The seven valid conditions and their selected checkpoints. It did **not** establish test performance: the same conditions later scored differently on 3,705 items (e.g., 9B scaffold 48.72, 27B scaffold 51.64). The 2B self-builder failed; the screen has seven rows, not eight.

**Evidence status.** Validation/selection evidence only. See [`../reports/2026-11-02-eight-condition-validation.md`](../reports/2026-11-02-eight-condition-validation.md).

---

## 9. Frozen seven-condition development test (2026-11-03 to 2026-11-10)

**Question.** Freeze the seven selected conditions and evaluate all 3,705 development items under one protocol.

**Design.** Four direct conditions (2B, 9B, 27B, DeepSeek) and three scaffolds (9B, 27B, DeepSeek). No Builder is run in this phase; the selected sources are frozen. Each condition is evaluated on the same 3,705 items with paired Vanilla. The run spans eight segments because of user pauses, budget stops, a GPU-memory startup failure, and a host phase-check bug. The final segment inherits verified complete predictions and adds the missing 5,651.

**Result (Content macro).**

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Content | Strict | No Student call |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B direct | 66.93 | 45.53 | 40.35 | 34.15 | 46.74 | 46.74 | 0% |
| 9B direct | 76.67 | 43.07 | 53.51 | 70.06 | 60.83 | 55.75 | 0% |
| 27B direct | 91.58 | 68.25 | 53.51 | 60.70 | 68.51 | 68.46 | 0% |
| DeepSeek direct | 83.68 | 76.23 | 45.79 | 70.06 | 68.94 | 64.09 | 0% |
| 9B scaffold → 2B | 81.58 | 30.44 | 41.23 | 41.64 | 48.72 | 48.72 | 0% |
| 27B scaffold → 2B | 66.05 | 45.53 | 53.68 | 41.29 | 51.64 | 51.62 | 6.2% |
| DeepSeek scaffold system | 87.37 | 84.56 | 89.12 | 84.09 | 86.29 | 86.29 | 93.8% |

**Paired vs 2B direct.** 9B: 697 rescued / 633 regressed, +1.98 pp [−0.21, 4.15]. 27B: 517 / 390, +4.90 pp [3.22, 6.64]. DeepSeek: 1,584 / 201, +39.55 pp [37.34, 41.76], but 93.8% of answers are program-direct.

**Evidence status.** **Canonical** for this repository. Observed development test, single build per Builder, not blind, no Builder-variance estimate. See [`../reports/2026-11-10-frozen-seven-condition-test.md`](../reports/2026-11-10-frozen-seven-condition-test.md).

---

## 10. GEPA prompt pilot and formal search (2026-11-11–26)

**Question.** Can the official GEPA library optimize a single prompt for 27B → 2B on the same ToM tasks?

**Design (separate GEPA working tree).** Fixed official GEPA commit `ce5b0d6...`, official `DefaultAdapter` and `gepa.optimize`, no custom reflection/search. Student 2B frozen; 27B Teacher; data 146 search-train / 48 validation / 1 isolation item, all drawn from the observed 195/3,705 pool. Three paired seeds: 261201, 261202, 261203. Primary result: 3,705 development evaluation of the selected prompt; baseline is the same initial prompt under the same system+user message shape.

**Result (Content macro on 3,705).**

| Seed | Seed baseline | GEPA Pareto | GEPA current_best | NPO control |
|---:|---:|---:|---:|---:|
| 261201 | 46.75 | 45.67 | 46.83 | 47.76 |
| 261202 | 46.75 | 48.28 | 46.34 | 49.02 |
| 261203 | 46.75 | 48.40 | 47.49 | 47.21 |
| **Mean** | **46.75** | **47.45** | **46.89** | **48.00** |

**Caveat.** Seed variance is large (GEPA Pareto range 45.67–48.40). NPO used more Teacher/Student tokens; this is not an equal-cost claim. The data are observed; the provider-side model revision is not frozen across dates.

**Evidence status.** Follow-up method comparison; not part of the canonical seven-condition table. See [`../reports/2026-11-30-selector-ablation.md`](../reports/2026-11-30-selector-ablation.md) and [`11-followups.md`](11-followups.md).

---

## 11. Selector ablation and NPO control (2026-11-30)

**Question.** At matched budget, does GEPA's instance-Pareto parent selection beat `current_best` selection?

**Design.** Same official GEPA, same start, model, feedback batch, acceptance rule, validation set, and budget; the only switch is `candidate_selection_strategy`. Three paired seeds; 3,705-item development evaluation. A fixed 300-completed-optimization-score checkpoint is also reported for cost comparison.

**Result.** Pareto mean 47.449; current_best mean 46.886; current_best − Pareto = **−0.56 pp** (seed range −1.94 to +1.16), positive in **1/3** seeds. Current_best is not better than the seed baseline on average (+0.14 pp), and NPO (single lineage) is 48.00.

**Interpretation.** In this small sample, branching/Pareto selection did not show a stable advantage. This is a descriptive result, not proof that Pareto is useless: the candidate pool is small, the metric is noisy at 48 validation items, and the three seeds are not enough for a method claim.

**Evidence status.** Follow-up; observed development data. See [`../reports/2026-11-30-selector-ablation.md`](../reports/2026-11-30-selector-ablation.md).

---

## 12. GEPA-code final-development evaluation (2026-12-01/03)

**Question.** Can the official GEPA library optimize a **Python scaffold artifact** under the one-Student-call contract?

**Design.** A GEPA-code adapter around the same `answer(example, student_call)` interface; official optimizer; 27B Teacher; 2B Student; 48-item validation selection; then one 3,705-item development evaluation of the selected candidate. No test feedback.

**Result.** Selected candidate: Content **46.41%**, Strict **46.18%**, Format **81.37%**; 3,702/3,705 complete Student responses, 3 interrupted (scored zero), 670/3,705 output-limit hits. There is **no same-3,705 paired Vanilla baseline** for this candidate, so the result cannot be stated as an improvement over Vanilla. The candidate source SHA is `f59bb28a...`.

**Interpretation.** This is a pipeline/feasibility result and a warning about the 4K cap: 18.08% of responses hit the cap, concentrated in Hi-ToM and MuMA-ToM. The next testable hypothesis is that a shorter reasoning prompt / earlier explicit choice could reduce truncation, but that is a hypothesis, not a demonstrated gain.

**Evidence status.** Follow-up; single candidate, no paired baseline, observed development data. See [`../reports/2026-12-03-gepa-code-finaldev.md`](../reports/2026-12-03-gepa-code-finaldev.md).

---

## Failed, stopped, and excluded runs

These are part of the record, not footnotes:

- **2B self-builder** (2026-10-29): three tool-protection failures; raw selection rejected; no valid candidate.
- **Frozen-test budget stop** (2026-11-09): the original 39,600 s cumulative evaluation budget was exhausted; a later user-approved 14,400 s extension was added, then the cumulative limit was explicitly removed. The final report distinguishes data inside the original budget from data collected after the extension.
- **GPU startup failure** (2026-11-09): 12.88 GiB free vs 13.22 GiB required at 0.85 reservation; zero new answers; later resumed at 0.80 with explicit user authorization.
- **Host phase-check bug** (2026-11-09): a complete 9B scaffold record was rejected because `summary.execution_errors` was nonzero; the 11 candidate `IndexError` rows were verified as real candidate zeros, and a frozen-test-specific wrapper accepted the complete record without re-running it.
- **Qwen API Arrearage** (2026-11-02): the first 27B batch returned HTTP 400 Arrearage; zero successful answers; the run was stopped and archived, and the six non-27B conditions were run separately. After payment, a one-request recovery admission was used.
- **DeepSeek parse/body gap** (2026-11-03): one response body was not saved before a parse error; it cannot be reconstructed. It is preserved as a missing-body gap, not fabricated or counted as a model zero.

The audit trail for these is summarized in [`../provenance/experiment-integrity.md`](../provenance/experiment-integrity.md).
