# Protocol

This is the protocol of the **canonical frozen seven-condition test** (2026-11-03 to 2026-11-10). Earlier campaigns differ in budgets and task text; those differences are listed at the end and in [`04-experiments.md`](04-experiments.md).

## Models and roles

| Role | Model | Serving | Weights | Context | Output cap |
|---|---|---|---|---:|---:|
| Student | `Qwen/Qwen3.5-2B` | local vLLM, BF16 | frozen, never trained | 8,192 | 4,096 |
| 9B Builder / direct | `Qwen/Qwen3.5-9B-AWQ` | local vLLM, AWQ | frozen | 131,072 | 32,768 (Builder) / 4,096 (direct) |
| 27B Builder / direct | `qwen3.5-27b` | Alibaba DashScope compatible API | frozen API alias | 131,072 | 16K thinking + 16K answer (Builder) / 4,096 (direct) |
| DeepSeek Builder / direct | `deepseek-flash` | DeepSeek API | frozen API alias | 1,048,576 | 65,536 (Builder) / 4,096 (direct) |
| 2B self-builder | same 2B weights, coding profile | local vLLM | frozen | 131,072 | 32,768 |

All direct answerers and the Student use the **same answer contract**: user-only messages, `temperature=0`, `thinking=false`, `max_tokens=4096`. The Builder's coding profile is different and is recorded separately: thinking is enabled for the coding models, with the Qwen official thinking/precise-coding sampling (`temperature=0.6`, `top_p=0.95`, `top_k=20`, `min_p=0`, presence/repetition penalties 0) for the local Qwen path. DeepSeek uses `reasoning_effort=high`.

**Equal output caps are not equal compute.** Different tokenizers, reasoning modes, and actual output lengths mean the same 4,096 cap does not equalize inference work. The reports give actual output tokens, medians, and cap hits.

## Builder loop

- Up to **3 build rounds**, 1,800 s per round, 14,400 s total build budget in the main protocol.
- Each round starts a **fresh Qwen Code session** (no chat resume, no automatic memory, no automatic dream). Only the verified source, `feedback.json`, `errors.jsonl`, and read-only checkpoints are inherited.
- Native Qwen Code auto-compaction is blocked by a local gateway that recognizes the two compaction request shapes and rejects them before the model sees them. This is a host-side protection, not a model instruction. A blocked compression is a recorded infrastructure failure, not a candidate score.
- The Builder may use six file tools only: `read_file`, `glob`, `grep_search`, `list_directory`, `edit`, `write_file`. No shell, no test runner, no network.
- The host audits every claimed edit by replaying the successful tool call and comparing the resulting file. A file that exists without a matching successful edit is not accepted as provenance.
- The Builder selects one **validated** checkpoint at the end. The host does not re-select the highest score. `0` means "keep the fixed Vanilla baseline". A malformed or unvalidated selection fails the run; it is not repaired by the operator.
- Generation failure, preflight failure, and validation failure each consume a round. Three failed attempts are not three completed feedback iterations.

## The scaffold contract

`answer(example, student_call) -> str`

- `example` has only `dataset`, `context`, `question`, `choices`.
- `choices` is variable-length; A/B/C/… map to `choices[0..]`. The scaffold must preserve the original letter mapping when it asks the Student to choose.
- The return value's **last non-empty line** must be `ANSWER: <letter>`; a bare letter fails Strict.
- The scaffold may call the Student zero or more times, may compute the answer directly, or mix both. The final answer need not equal the last Student reply.
- Allowed imports: `re`, `math`, `json`, `collections`, `itertools`, `string`.
- Allowed builtins are a restricted list (see `TASK.md`); this is an execution contract, not a complete Python sandbox.
- Memorizing validation answers or hard-coding an answer table is prohibited. A fixed answer table is not a ToM method.

## Data

| Split | Items | Use |
|---|---:|---|
| Validation | 195 | Builder sees inputs and real feedback; used for checkpoint selection. |
| Development test (called `hidden` in code) | 3,705 | Frozen final evaluation; no test feedback to any Builder. |
| Total | 3,900 | Four-benchmark equal-weight macro. |

The split is fixed by `random.Random(260812307).sample`, 5% per benchmark. Benchmark counts are 60/60/30/45 validation and 1,140/1,140/570/855 test. Same-story overlap across the split is allowed and counted. The test set has been observed during the project; it is **not blind**. See [`08-data.md`](08-data.md).

## Metrics

For each item, the frozen scorer produces:

- **Strict** — final non-empty line is `ANSWER: <letter>` and matches gold.
- **Content** — a conservative parser extracts an explicit final answer and matches gold, regardless of surrounding text.
- **Format** — the final answer is parseable as a letter, regardless of correctness.
- **raw_*** — only on items with a successful last Student call; `raw_n` is reported separately. A raw Student subset is not the same denominator as the system score.
- **no_student_call** — items where the final answer was produced without calling the Student. This is observed execution provenance; it does not prove which part of a hybrid scaffold determined the answer.

**Primary metric:** Content macro, the unweighted mean of the four benchmark accuracies. Strict is reported alongside because it was the pre-declared primary in the original frozen-test design; Content-first presentation is a later analysis choice and is labeled as such. Format is diagnostic.

## Statistics

- Paired item counts: `preserved_correct`, `rescued`, `regressed`, `both_wrong`.
- Macro delta: equal-weight mean of per-benchmark deltas, not a pooled item difference.
- Interval: paired cluster bootstrap by `source.group_id` **within each benchmark** (BigToM 200, Hi-ToM 120, MMToM-QA 133, MuMA-ToM 225 groups), 20,000 draws, percentile 95%, seed 311103, four benchmarks equally weighted, pointwise, **exploratory, no multiplicity correction**.
- The interval reflects item/story sampling. It does **not** include Builder-generation variance, API alias drift, or checkpoint-selection variance.
- A single build per Builder has no standard deviation. Do not compute one from candidate rounds.

## Failure, cap, and denominator rules

- **Output cap:** `finish_reason=length` or actual output reaching the request cap is recorded as an output-limit hit. The item stays in the fixed denominator; there is no automatic retry or continuation. A cap is not automatically a loop, and a loop is not automatically the only cause.
- **API/transport failure:** the complete attempt is preserved, the phase stops, and the item is **not** counted as a model zero. It can be retried only in a separately admitted resume segment with the same payload.
- **Candidate execution error:** a scaffold exception with a real prediction row is scored under the fixed denominator as zero (for example, 11 `IndexError` rows in the 9B scaffold). This is different from an API/transport failure and is preserved as a candidate-failure record.
- **Missing response / in-flight request:** preserved as requested/attempted; not silently converted to a model zero.
- **Paused run:** status `interrupted_by_user`; complete and incomplete records kept; resume only after an explicit user instruction.

## Protocol versions and differences

| Version / campaign | Answer budget | Builder budget | TASK | Feedback | Notes |
|---|---:|---|---|---|---|
| v3 / early loops (Oct 10–15) | 768–2,048 | 7,200 s, 3 rounds | original | scores + errors | historical; not mixed into 4K tables |
| v4 (Oct 15) | 2,048 | 14,400 s | original | scores + errors | builtin `frozenset` fix; DeepSeek source unchanged |
| v5 / 4K (Oct 19–22) | 4,096 | 14,400 s | original | scores + errors | two direct re-measurements; scaffolds selected under 2K then re-evaluated at 4K |
| dataset-routing 4K (Oct 29) | 4,096 | 14,400 s | original + explicit dataset-routing hint | scores + errors | routing hint and 4K build changed together |
| 2×2 ablation (Oct 29–Nov 2) | 4,096 | no Builder | human-recombined prompt texts | n/a | 4 conditions × 3,705, 15,795 calls |
| eight-condition screen (Nov 2) | 4,096 | 14,400 s | routing hint | paired-validation-v1 | 195 items, seven valid conditions |
| **frozen seven-condition (Nov 3–10)** | **4,096** | **14,400 s, 3 rounds** | routing hint | paired-validation-v1 | **canonical**; 3,705 × 7; no total test-time limit after a later user override |

The final test's *Builder* protocol still has the 3-round/14,400 s budget. The *evaluation* phase's cumulative wall-clock limit was removed by explicit user decision after a budget stop; each request still keeps its 4,096 cap and API/service failure rules. This is recorded so the final result is not described as "within the original 39,600 s evaluation budget".

## What is deliberately not controlled

- Model serving aliases: `qwen3.5-27b` and `deepseek-flash` returned the expected model IDs, but provider-side weight revisions cannot be frozen.
- Cross-day/service-reload numerical behavior; the final lineage spans eight segments and a GPU reservation change.
- Set-iteration order in one 27B candidate: 558/3,705 rendered prompts differ only in the order of enumerated rows/groups. The original requests and scores are unchanged; this is a reproducibility boundary, not a rescore.
- Builder variance: one independent build per model.
- Human reading: the final report reads 11 complete non-truncated cases plus the beginning/end of 2 truncated cases; it is not a full semantic audit of 3,705 items.
