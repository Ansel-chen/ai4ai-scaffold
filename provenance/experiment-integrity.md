# Experiment integrity

This page summarizes the audit trail behind the canonical seven-condition result. It is not a substitute for the original per-item audit; it tells you what was checked and where the gaps are.

## Canonical run

| Item | Value |
|---|---|
| Final run | `frozen-test-resume-20261110-01` |
| Status | `completed` |
| Completion time | 2026-11-10 01:17 (Asia/Shanghai) |
| Conditions | 7 (4 direct + 3 scaffolds) |
| Items per condition | 3,705 |
| Scored predictions | 25,935 |
| Unique response IDs | checked |
| Parent process | exited |
| Owned model services | exited / `owned_services_exited` true |
| GPU compute processes after completion | none |

## What was checked

The final report's independent completion audit checked, per condition:

- the fixed input set and unique item IDs;
- the exact request payload sent to the Student/model;
- the raw response and API usage;
- the journal entry and original score;
- the fixed denominator (3,705, including cap/error rows);
- duplicate/missing items;
- the source candidate hash and selection provenance;
- the no-Student-call count;
- cap counts by benchmark.

It also checked:

- 25,935 predictions with unique response IDs;
- 21 local model files by SHA-256;
- the eight-segment source chain and the complete/in-flight records;
- 3,705-item candidate replay for the three frozen scaffolds (prompt equality, final answer, Student-call counts);
- the absence of new analysis model calls (`new_model_calls_for_analysis: 0`, `no_new_model_calls: true`).

The compact audited analysis is [`../reports/data/final-seven-analysis.json`](../reports/data/final-seven-analysis.json). The original audit receipt is in the private run store (`runs/frozen-test-resume-20261110-01/completion-audit.json`).

## Inheritance and new work

The final segment inherited **20,284** verified complete predictions from earlier segments and added **5,651**. Of the new predictions, **2,080** were real new Student API calls (27B 1,852, DeepSeek 228); the rest were produced by the original program logic. The logic total (25,935) is not the number of new API calls.

The eight-segment status chain:

| Segment | Status |
|---|---|
| `frozen-test-resume-20261110-01` | completed |
| `frozen-test-final-20261109-01` | interrupted_by_user |
| `frozen-test-memory-resume-20261109-01` | failed |
| `frozen-test-extension-20261109-01` | failed |
| `frozen-test-resume-20261109-01` | failed |
| `frozen-test-resume-20261103-02` | interrupted_by_user |
| `frozen-test-resume-20261103-01` | failed |
| `frozen-test-20261103-01` | failed |

Earlier segments are preserved; they are not rewritten to `completed`. A successful request was never re-sent merely because a later segment resumed.

## Candidate replay

For the three frozen scaffolds, the audit replayed the candidate code with zero model calls on all 3,705 items and compared the rendered prompts, final answers, and Student-call counts to the original records:

| Candidate | Exact prompts | Only set-order difference | Final/call differences |
|---|---:|---:|---:|
| 9B scaffold | 3,705 | 0 | 0 |
| 27B scaffold | 3,147 | 558 | 0 |
| DeepSeek scaffold | 3,705 | 0 | 0 |

The 558 set-order differences are a reproducibility boundary: the 27B code iterates over Python sets. The original requests and scores are unchanged. The replay does **not** prove that set order has no score effect; it only shows that final answers and call counts matched in this offline process.

## Validation and ablation

- The 195-item screen has seven valid conditions and one failed 2B self-builder. The final test's seven rows are exactly those seven valid conditions; the 2B self-builder is not quietly replaced by Vanilla.
- The 2×2 ablation completed 15,795 valid calls (4 × 3,705 + 195 exact-request repeat). Its raw journals and per-item scores were audited; the repeat probe found 1 changed answer (Hi-ToM) with no change in total correct.
- The GEPA follow-up analyses are separate; their audits are summarized in `reports/data/selector-*.json` and `reports/data/gepa-code-audit.json`.

## Known gaps

- **One DeepSeek response body** was not saved before a parse error; it cannot be reconstructed. It is not a model zero.
- **Four in-flight requests** at a pause are preserved as requested, not scored.
- **Eleven 9B candidate `IndexError` rows** are scored zero under the fixed denominator as candidate execution failures.
- **No full human semantic audit**; 11 complete + 2 partial cases were read.
- **No Builder-variance estimate**; one independent build per model.
- **The test is not blind**; it was observed during development.
- **Provider aliases** cannot be frozen to a weight revision.
- **The final test's cumulative time limit was removed by user decision** after a budget stop; the report distinguishes pre-extension and post-extension data.
- **The 3,705 test labels and raw traces are withheld** from the public repository.

## What "audited" does and does not mean

It means: the published aggregate can be traced to per-item records, the denominator is fixed, successful response IDs are unique, and the source/data/model hashes were checked. It does **not** mean: every semantic label is correct, every case was read by a human, the model is deterministic, or the result generalizes to new stories.
