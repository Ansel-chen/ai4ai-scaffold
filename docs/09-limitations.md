# Limitations and claim boundaries

The project is deliberately explicit about what the evidence does **not** establish. This page is the canonical list; if a summary or an AI agent's answer conflicts with it, this page and the audited reports win.

## 1. Evidence scope

### 1.1 The test set is not blind

The 3,705-item development test has been observed throughout the project. The 195 validation items were used for Builder feedback and checkpoint selection. Story groups cross the split. The test is called `hidden` in the code because it was hidden from the Builder during a run, not because it is a new-story held-out set.

**Consequence:** all results are development evidence. They support "this worked on the observed items under this protocol", not "this generalizes to new ToM stories".

### 1.2 One independent build per Builder

Each Builder produced one build trajectory. The three candidate rounds within a build are not three independent samples. There is no Builder-variance estimate, no run-level standard deviation, and no estimate of how often a rebuild would improve.

**Consequence:** the 27B +4.90 pp result is one draw from the Builder distribution. The project cannot claim stability, and it does not.

### 1.3 No new-story confirmation set

The project did not have a set of stories that were never used for any Builder feedback, validation, selection, or human case reading. Later follow-up work uses a 146/48/1 split from the same observed pool; it is not a new-story held-out set either.

**Consequence:** claims are about development improvement, not generalization.

### 1.4 Human reading is limited

The final report reads **11 complete non-truncated cases** plus the beginning and end of **2 truncated cases**. It does not read all 3,705 items, all 11,115 paired traces, or all truncated responses. Machine checks cover all items; semantic interpretation is a smaller, explicitly bounded claim.

## 2. Measurement

### 2.1 System score vs Student capability

A scaffold can answer directly, call the Student, or mix. The score is the **system's** score. DeepSeek's 86.29% is 93.8% program-direct; 9B's 48.72% calls the Student every time but still reads/normalizes the raw answer.

**Consequence:** do not describe any scaffold score as "the Student's ToM ability". Report the no-Student-call fraction and the raw-vs-final difference.

### 2.2 Content is not reasoning

Content parses an explicit final answer; a correct final answer does not prove a faithful inference process. Strict adds a format requirement. Neither scores intermediate reasoning, belief tracking, or causal faithfulness.

**Consequence:** the project can say "the system answered more items correctly", not "the model understands ToM better".

### 2.3 Macro is not pooled accuracy

The primary metric is the unweighted mean of four benchmark accuracies. Benchmark sizes differ, so the macro is not the pooled item accuracy. A change in a small benchmark can move the macro more than the same number of items in a larger one.

**Consequence:** report both macro and per-benchmark counts; do not convert a net item count directly into a macro delta.

### 2.4 Strict vs Content

27B direct is higher on Strict but slightly lower on Content than DeepSeek direct. DeepSeek has 203 Content-correct/Strict-wrong items (174 Hi-ToM); 27B has 2. The Strict difference is largely formatting.

**Consequence:** a Strict-only ranking can reverse the semantic ranking. The project presents Content first and labels the choice as a later analysis decision; the original frozen-test design pre-declared Strict as primary.

### 2.5 Raw Student vs final scaffold output

For 9B, the raw last-Student Content macro is 41.71%, while the final returned-answer Content macro is 48.72%. The +7.01 pp is reading/normalization/override by the scaffold. For 27B and DeepSeek, zero-call items make a raw macro undefined for part of the denominator.

**Consequence:** do not compare raw Student subsets to full system scores as if they were the same denominator.

## 3. Data

### 3.1 Local adaptation, not the author's exact data

The v3 data aligns with the AI4AI paper's 1,200-item structure and 195/3,705 split size, but the author's exact option representation, initial-belief setting, seed, and whether their results include validation items are unknown. The goal-item construction is a local adaptation with explicit provenance, not a claim of exact reproduction.

### 3.2 Story overlap

Same-story groups cross the validation/test boundary (BigToM 52, Hi-ToM 52, MMToM-QA 26, MuMA-ToM 40). The split is fixed for comparability, not for independence.

### 3.3 Label issues

Hi-ToM has known source label conflicts; the project preserves the frozen gold and does not adjudicate them. BigToM goal candidates are checked against source text, but the text alignment is not a general semantic proof. MMToM-QA is used text-only, not multimodal. One normalized duplicate MMToM input is retained.

### 3.4 Test labels withheld

The 3,705 test labels are not in the public repository. This is an integrity choice, but it also means an out-of-the-box reproduction of the published scores is not possible without rebuilding the split and accepting the model/service differences.

## 4. Execution and serving

### 4.1 Model aliases are not frozen weights

`qwen3.5-27b` and `deepseek-flash` are provider aliases. The reports record the returned model IDs, usage, and dates, but the provider can change the underlying revision. A re-run is not guaranteed to use identical weights.

### 4.2 Cross-day and service-reload effects

The final test spans eight segments, multiple service restarts, and a GPU reservation change from 0.85 to 0.80 (explicitly authorized). KV capacity, batching, and numerics can change outputs. The 2B direct batch differs slightly between the 4K five-group run (46.40) and the final run (46.74).

### 4.3 Set iteration order

One 27B candidate iterates over Python sets when rendering containers/agents/action groups. In a zero-model replay, 558/3,705 prompts differ only in the order of enumerated rows/groups; final answers and call counts are identical. The original requests and scores are unchanged. A future re-run may see a different order.

### 4.4 Output caps

The 4,096 cap is a real constraint. Cap hits: 9B direct 217, 27B direct 97, 9B scaffold 828, 27B scaffold 84; 2B and DeepSeek 0. A cap is not automatically a loop, and a normal-ending failure is not a cap problem. The project reports both.

### 4.5 Tokenizer/compute differences

The same 4,096 output cap does not equalize compute across Qwen and DeepSeek tokenizers, thinking modes, or actual output lengths. The reports give actual output tokens and medians; the project does not claim equal compute.

### 4.6 Host/API failures

API/billing/transport failures are preserved as attempts, not model zeros. One DeepSeek response body was not saved before a parse error and cannot be reconstructed. Four in-flight requests at a pause are preserved as requested, not scored. Host phase-check bugs and GPU startup failures are recorded as infrastructure events, not model performance.

## 5. Protocol changes

### 5.1 Multiple answer budgets

The project used 768, 2,048, and 4,096 output budgets at different times. The 4K tables are not comparable to the 2K/768 tables. The final test keeps 4,096 per request.

### 5.2 Multiple TASK versions

The original TASK and the 2026-10-29 TASK differ by the explicit dataset-routing sentence. The 4K rebuild changed both the TASK and the build budget, so it is not a single-factor routing effect. The 2×2 ablation later recombined prompt texts, but it is a different design.

### 5.3 Feedback versions

The 2026-11-02 screen introduced `paired-validation-v1` feedback. Earlier builds saw scores/errors, not the paired categories. A comparison across feedback versions is not a clean feedback-effect estimate.

### 5.4 Evaluation time budget

The final test began under a 39,600 s cumulative evaluation budget, hit it, received a user-approved 14,400 s extension, then had the cumulative limit explicitly removed. The final report distinguishes data collected inside the original budget from data collected after the extension. It is **not** "all data inside the original pre-declared time budget".

### 5.5 2B self-builder

The 2B self-build failed all three rounds (Qwen Code tool-call protection), and its raw selection was rejected. There is no self-build score. The 195-item screen has seven valid rows, not eight. The operator did not repair the candidate or re-select for the model.

## 6. Statistics

- The 95% intervals are paired `source.group_id` cluster bootstrap intervals within each benchmark, 20,000 draws, percentile, pointwise, **exploratory**, without multiplicity correction.
- They describe item/story sampling for a fixed candidate. They do **not** include Builder-generation variance, API alias drift, or checkpoint-selection variance.
- The three GEPA seed repetitions are a small descriptive sample, not a power analysis. "1/3 seeds positive" is not a significance test.
- The 48-item validation set used for GEPA selection is small; a 21/48 → 24/48 change is 3 items.
- Multiple looks at the same development set can inflate apparent effects; the project did not run a formal sequential-analysis correction.

## 7. Follow-up work

- **GEPA prompt:** three seeds, observed development data; seed spread is large (45.67–48.40 for Pareto). Not a claim of stable improvement.
- **Selector ablation:** three seeds; current_best − Pareto −0.56 pp mean, 1/3 positive; too small to settle.
- **NPO:** not equal cost; it used more Teacher/Student tokens. The 48.00 mean is not an equal-budget comparison.
- **GEPA-code:** a single selected candidate, no same-3,705 paired Vanilla baseline; 670/3,705 cap hits; not an improvement claim.
- **No new method:** the repository documents baselines and comparisons, not a novel method with a confirmed gain.

## 8. Authorship and human involvement

- All scaffolds in the main conditions are model-generated. The operator did not write, repair, or re-select them.
- The 2×2 ablation is explicitly human-controlled prompt recombination. It is not a Builder artifact and must not be cited as one.
- The human read a bounded set of cases (11 full + 2 partial). The rest of the interpretation is machine-counted.
- The follow-up GEPA/NPO implementations are local adaptations of official/paper methods; they are not the authors' official ToM results.

## 9. Claims that are not supported

Do **not** write any of these without new evidence:

- "The 27B scaffold reliably improves the 2B Student."
- "The 2B Student reaches 86% on ToM."
- "The scaffolds generalize to new stories."
- "The 9B scaffold is better than Vanilla." (The interval crosses zero.)
- "Pareto selection is better than current_best." (The sample says the opposite direction, but is too small.)
- "GEPA-code improves over Vanilla." (No paired baseline.)
- "The 2×2 ablation shows internal reasoning is harmful."
- "The result is stable across Builders."
- "The 3,705 test is blind."
- "The 3,705 test labels are in the repository."
- "The AI4AI paper's exact data/results are reproduced."

## 10. What would strengthen the evidence

1. Repeated independent builds per condition, with a pre-declared number and a variance estimate.
2. A new-story confirmation set, untouched by Builder feedback, selection, or human case reading.
3. A pre-declared primary metric and selection rule, with the test evaluated once.
4. Matched Teacher/Student budgets across methods, including actual tokens and calls.
5. A component ablation that separates content, format, program-direct, Student-call, and output-budget effects.
6. A frozen model-serving snapshot (or at least a provider revision ID) for API models.
7. A full human audit of a random sample of rescued/regressed traces, with inter-rater agreement.

The follow-up roadmap in [`../reports/2026-11-30-followup-roadmap.md`](../reports/2026-11-30-followup-roadmap.md) lays out a more detailed path, including the warning that a new held-out set requires new story sources.
