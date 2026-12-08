# Results

All numbers below are from the **frozen seven-condition development test** unless marked otherwise. Full precision is in [`../results/final-seven-conditions.json`](../results/final-seven-conditions.json); the original audited analysis is [`../reports/data/final-seven-analysis.json`](../reports/data/final-seven-analysis.json). The source report is [`../reports/2026-11-10-frozen-seven-condition-test.md`](../reports/2026-11-10-frozen-seven-condition-test.md).

**Do not read this page as a leaderboard.** The test set is an observed development set, each Builder produced one build, and the intervals describe item sampling — not Builder variance.

![Seven-condition results](../docs/assets/final-results.png)

## 1. Canonical seven-condition table

Content is the primary metric; Strict and Format are diagnostic. Δ is relative to 2B direct. For scaffold rows, Δ is the paired macro delta; for direct rows it is the difference of macro scores (descriptive, no paired CI).

| # | Condition | Builder | Answerer | Content macro | Strict macro | Format macro | Δ Content | Rescued | Regressed | Student calls | No-call | Cap hits |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2B direct (Vanilla) | — | Qwen3.5-2B | 46.74% | 46.74% | 100.00% | — | — | — | 3,705 | 0 | 0 |
| 2 | 9B direct | — | Qwen3.5-9B-AWQ | 60.83% | 55.75% | 85.59% | +14.09 pp | — | — | 3,705 | 0 | 217 |
| 3 | 27B direct | — | qwen3.5-27b | 68.51% | 68.46% | 97.87% | +21.77 pp | — | — | 3,705 | 0 | 97 |
| 4 | DeepSeek direct | — | deepseek-flash | 68.94% | 64.09% | 93.26% | +22.20 pp | — | — | 3,705 | 0 | 0 |
| 5 | 9B scaffold → 2B | Qwen3.5-9B | Qwen3.5-2B | 48.72% | 48.72% | 99.76% | +1.98 pp | 697 | 633 | 3,705 | 0 | 828 |
| 6 | 27B scaffold → 2B | qwen3.5-27b | Qwen3.5-2B | 51.64% | 51.62% | 98.16% | +4.90 pp | 517 | 390 | 3,475 | 230 | 84 |
| 7 | DeepSeek scaffold system | deepseek-flash | program (+ optional 2B) | 86.29% | 86.29% | 100.00% | +39.55 pp | 1,584 | 201 | 228 | 3,477 | 0 |

Notes:

- **No-call** is the number of items whose final answer was produced without any Student call. For 27B, 230/3,705 = 6.2%; for DeepSeek, 3,477/3,705 = 93.8%.
- **Cap hits** are counted from `finish_reason=length` / actual output reaching the request cap. They remain in the fixed denominator.
- The 9B scaffold has 11 candidate `IndexError` rows. Those are real candidate execution failures, scored zero under the fixed denominator. They are not API failures and were not repaired by the operator.
- Content and Strict are equal for most rows because the scaffold's final format is parseable. They differ where the direct model's final answer is correct but not in the strict `ANSWER:` format (notably 9B, 27B, DeepSeek direct, and the 27B scaffold's Hi-ToM items).

## 2. Per-benchmark Content

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Macro |
|---|---:|---:|---:|---:|---:|
| 2B direct | 66.93 | 45.53 | 40.35 | 34.15 | 46.74 |
| 9B direct | 76.67 | 43.07 | 53.51 | 70.06 | 60.83 |
| 27B direct | 91.58 | 68.25 | 53.51 | 60.70 | 68.51 |
| DeepSeek direct | 83.68 | 76.23 | 45.79 | 70.06 | 68.94 |
| 9B scaffold → 2B | 81.58 | 30.44 | 41.23 | 41.64 | 48.72 |
| 27B scaffold → 2B | 66.05 | 45.53 | 53.68 | 41.29 | 51.64 |
| DeepSeek scaffold system | 87.37 | 84.56 | 89.12 | 84.09 | 86.29 |

The macro is the unweighted mean of the four benchmark percentages, not the pooled item accuracy. Because benchmark sizes differ, the pooled number would be dominated by BigToM/Hi-ToM.

## 3. Paired changes vs 2B direct

Each scaffold is paired with the same item's 2B direct answer. Counts sum to 3,705. The macro delta is the equal-weight mean of per-benchmark differences, so it is **not** `(rescued − regressed) / 3,705`.

| Candidate | Preserved correct | Rescued | Regressed | Both wrong | Content Δ | 95% item-cluster CI | Positive? |
|---|---:|---:|---:|---:|---:|---|---|
| 9B scaffold → 2B | 1,171 | 697 | 633 | 1,204 | +1.98 pp | [−0.21, +4.15] | No (crosses 0) |
| 27B scaffold → 2B | 1,414 | 517 | 390 | 1,384 | +4.90 pp | [+3.22, +6.64] | Yes |
| DeepSeek scaffold system | 1,603 | 1,584 | 201 | 317 | +39.55 pp | [+37.34, +41.76] | Yes (program system) |

The DeepSeek row is a program-system comparison: 93.8% of its answers do not call the Student. The interval describes item sampling for the fixed code; it does not include Builder variance.

### 27B's BigToM is net negative

| Benchmark | 2B | 27B scaffold | Δ | Rescued | Regressed | Net correct | 95% CI |
|---|---:|---:|---:|---:|---:|---:|---|
| BigToM | 66.93 | 66.05 | −0.88 pp | 122 | 132 | −10 | [−3.10, +1.32] |
| Hi-ToM | 45.53 | 45.53 | 0.00 pp | 190 | 190 | 0 | [−3.96, +4.06] |
| MMToM-QA | 40.35 | 53.68 | +13.33 pp | 112 | 36 | +76 | [+8.93, +18.01] |
| MuMA-ToM | 34.15 | 41.29 | +7.13 pp | 93 | 32 | +61 | [+4.76, +9.55] |

The macro gain is carried by MMToM-QA and MuMA-ToM; BigToM is slightly negative and Hi-ToM is flat. This is the clearest evidence against a simple "stronger Builder is uniformly better" story.

### 27B BigToM by condition

| Subtype | N | 2B correct | 27B scaffold correct | Rescued | Regressed |
|---|---:|---:|---:|---:|---:|
| aware_belief | 185 | 12 | 17 | 14 | 9 |
| aware_goal | 191 | 128 | 159 | 47 | 16 |
| aware_action | 193 | 157 | 105 | 3 | 55 |
| unaware_belief | 190 | 188 | 187 | 1 | 2 |
| unaware_goal | 192 | 162 | 122 | 8 | 48 |
| unaware_action | 189 | 116 | 163 | 49 | 2 |

aware_goal and unaware_action together rescue 96 items; aware_action and unaware_goal together regress 103. The failure is not one uniform "negation bug": the scaffold sometimes recognizes awareness correctly but still maps it to the wrong action, and sometimes treats a state update as an object-identity change.

## 4. DeepSeek: program vs Student

| Benchmark | Zero-call items | Accuracy on zero-call | Student-call items | Accuracy on Student-call |
|---|---:|---:|---:|---:|
| BigToM | 1,016 / 1,140 | 88.19% | 124 | 80.65% |
| Hi-ToM | 1,140 / 1,140 | 84.56% | 0 | — |
| MMToM-QA | 502 / 570 | 93.63% | 68 | 55.88% |
| MuMA-ToM | 819 / 855 | 85.71% | 36 | 47.22% |

The subsets are selected by whether the program's rules match. Their accuracy difference is not a causal estimate of "calling the Student helps/hurts". It does show that the 86.29% system score is mostly a deterministic solver, not a 2B capability result.

## 5. 27B vs DeepSeek direct

| Metric | 27B direct | DeepSeek direct | Difference | 95% CI | Paired counts |
|---|---:|---:|---:|---|---|
| Content macro | 68.51 | 68.94 | −0.43 pp | [−2.08, +1.22] | 2,286 both correct; 662 both wrong; 360 Deep-only; 397 27B-only |
| Strict macro | 68.46 | 64.09 | +4.38 pp | [+2.80, +5.97] | 2,141 both correct; 722 both wrong; 503 Deep-only; 339 27B-only |

DeepSeek has 203 items that are Content-correct but Strict-wrong; 174 of them are Hi-ToM. 27B has only 2. The Strict ranking therefore flips relative to Content, and the gap is mostly formatting rather than a semantic advantage. Per benchmark, 27B is higher on BigToM (about +7.9 pp) and MMToM-QA (+7.7), lower on Hi-ToM (about −8.0) and MuMA-ToM (−9.4).

## 6. 2×2 prompt ablation

Human-controlled recombination of frozen prompt texts; not a Builder artifact. Each condition has 3,705 items. Full detail: [`../reports/2026-11-02-prompt-ablation-2x2.md`](../reports/2026-11-02-prompt-ablation-2x2.md).

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Content macro | Strict macro | Format macro | Cap hits | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| U-A unified + analysis | 76.58 | 31.67 | 47.72 | 40.23 | **49.05** | 49.05 | 85.81 | 570 | 4,226,528 |
| U-D unified + answer only | 68.33 | 44.65 | 42.11 | 35.20 | 47.57 | 47.57 | 100.00 | 0 | 18,525 |
| R-A routed + analysis | 68.86 | 26.49 | 37.37 | 36.61 | 42.33 | 42.05 | 76.68 | 882 | 5,745,414 |
| R-D routed + answer only | 67.46 | 42.81 | 42.63 | 35.91 | 47.20 | 47.20 | 100.00 | 0 | 18,525 |

### Pre-declared macro contrasts (percentage points)

| Contrast | Estimate | 95% item-cluster CI | Reading |
|---|---:|---|---|
| Analysis effect, unified (U-A − U-D) | +1.48 | [−0.66, +3.66] | Not conclusive overall; BigToM +8.25, Hi-ToM −12.98 |
| Analysis effect, routed (R-A − R-D) | −4.87 | [−7.03, −2.74] | Negative |
| Routing effect, analysis (R-A − U-A) | −6.72 | [−8.67, −4.79] | Negative |
| Routing effect, direct (R-D − U-D) | −0.37 | [−1.31, +0.55] | Near zero |
| Analysis main effect | −1.70 | [−3.60, +0.18] | Suggestive negative, crosses 0 |
| Routing main effect | −3.55 | [−4.66, −2.42] | Negative |
| Interaction | −6.35 | [−8.44, −4.28] | Strong; the two factors are not additive |

The BigToM analysis benefit under the unified prompt does not generalize to Hi-ToM. At the fixed 4K cap, analysis groups hit the cap on 570/3,705 (U-A) and 882/3,705 (R-A). The ablation does not measure internal reasoning; it measures an instruction intervention.

## 7. 195-item validation screen

This is **validation/selection evidence**, not test evidence. It is useful for understanding which checkpoints were frozen, not for ranking the final conditions.

| Condition | Big | Hi | MM | Mu | Strict macro | Content macro | Selected round |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B direct | 56.67 | 35.00 | 33.33 | 35.56 | 40.14 | 40.14 | — |
| 9B direct | 58.33 | 26.67 | 60.00 | 64.44 | 52.36 | 56.67 | — |
| 27B direct | 85.00 | 73.33 | 53.33 | 57.78 | 67.36 | 67.36 | — |
| DeepSeek direct | 78.33 | 58.33 | 43.33 | 62.22 | 60.56 | 66.67 | — |
| 2B self-builder | — | — | — | — | — | — | failed |
| 9B scaffold → 2B | 88.33 | 28.33 | 43.33 | 40.00 | 50.00 | 50.00 | 3 |
| 27B scaffold → 2B | 70.00 | 41.67 | 63.33 | 40.00 | 53.75 | 53.75 | 3 |
| DeepSeek scaffold system | 100.00 | 80.00 | 100.00 | 91.11 | 92.78 | 92.78 | 3 |

Paired Strict changes on 195: 9B 47 rescued / 27 regressed (+9.86 pp); 27B 37 / 14 (+13.61 pp); DeepSeek 107 / 9 (+52.64 pp, 194/195 no Student call). The model-selected round was 3 for all three successful Builders. 9B's validated round 2 was higher (51.53) than its selected round 3 (50.00); the operator did not override the model's choice.

## 8. Earlier 4K five-condition campaign

This table is historical. The scaffolds were selected under 2K and re-evaluated at 4K, so it is **not** a fresh 4K build. It is useful as a descriptive comparison and to show batch differences.

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Strict macro | Content macro |
|---|---:|---:|---:|---:|---:|---:|
| 2B direct | 66.49 | 45.18 | 40.00 | 33.92 | 46.40 | 46.40 |
| 9B direct | 60.70 | 42.02 | 52.28 | 68.89 | 55.97 | 60.98 |
| DeepSeek direct | 83.51 | 62.54 | 44.04 | 68.07 | 64.54 | 68.53 |
| 9B scaffold → 2B | 75.53 | 37.46 | 48.95 | 39.42 | 50.34 | 50.42 |
| DeepSeek scaffold system | 84.82 | 79.56 | 90.00 | 91.58 | 86.49 | 86.49 |

The final test's 2B direct is 46.74, not 46.40; the final 9B scaffold is 48.72, not 50.34. Do not mix the two tables. The differences are batch/execution effects and, for the scaffolds, a different build/selection history.

## 9. Follow-up method comparisons

Separate GEPA working tree; observed development data; not part of the canonical table.

| Stage | Method | Result | Caveat |
|---|---|---|---|
| Prompt | GEPA Pareto (3 seeds) | 45.67 / 48.28 / 48.40; mean 47.45 | seed baseline 46.75; large seed spread |
| Prompt | GEPA current_best (3 seeds) | 46.83 / 46.34 / 47.49; mean 46.89 | −0.56 pp vs Pareto; 1/3 seeds positive |
| Prompt | NPO (3 seeds) | 47.76 / 49.02 / 47.21; mean 48.00 | more Teacher/Student tokens; not equal cost |
| Code | GEPA-code selected candidate | Content 46.41; Strict 46.18; Format 81.37 | **no paired Vanilla baseline**; 670/3,705 cap hits; 3 interrupted calls |

Full detail: [`11-followups.md`](11-followups.md), [`../reports/2026-11-30-selector-ablation.md`](../reports/2026-11-30-selector-ablation.md), [`../reports/2026-12-03-gepa-code-finaldev.md`](../reports/2026-12-03-gepa-code-finaldev.md).

## 10. What is not comparable

- **Validation vs test:** 195 vs 3,705; validation is used for selection.
- **2K vs 4K:** different answer budgets and, for the scaffolds, different build/selection histories.
- **Old vs new TASK:** the 2026-10-29 campaign added the dataset-routing sentence; it is a different condition.
- **Old vs new feedback:** paired-validation-v1 was introduced on 2026-11-02; earlier builds saw a different feedback shape.
- **Direct vs scaffold:** a direct model answers every item itself; a scaffold may skip the Student and compute directly.
- **Content vs Strict:** a model can be semantically right and format-wrong; the difference is not a reasoning gain.
- **Single build vs repeated build:** no Builder-variance estimate exists. Candidate rounds within one build are not independent samples.
