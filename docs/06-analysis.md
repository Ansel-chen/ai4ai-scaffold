# Analysis: where the gains and harms come from

This page explains the main patterns behind the numbers. It is a synthesis of the audited reports, not a new experiment. Every quoted case is from the observed 3,705-item development test; the original paired traces are withheld, but the reports contain the final answers and links to the private records.

## 1. The average gain hides opposite per-benchmark effects

For the 27B scaffold, Content macro rises +4.90 pp, but:

- MMToM-QA +13.33 pp and MuMA-ToM +7.13 pp carry the average.
- Hi-ToM is exactly flat (190 rescued, 190 regressed).
- BigToM is slightly negative (−0.88 pp; 122 rescued, 132 regressed).

This is not a "the scaffold is generally smarter" pattern. It is a set of task-specific rules that work on some question families and break on others. A method claim based only on the macro would hide the BigToM regression and the 390 items that were correct before and wrong after.

The 9B scaffold is worse: +1.98 pp with 633 regressions, and the interval crosses zero. Its Hi-ToM score falls from 45.53 to 30.44 while BigToM rises from 66.93 to 81.58. It is trading one benchmark for another, not lifting the system uniformly.

## 2. Failure mode A: negation and subject scope

The 27B BigToM regression is concentrated in unaware conditions:

| Subtype | Rescued | Regressed |
|---|---:|---:|
| aware_belief | 14 | 9 |
| aware_goal | 47 | 16 |
| aware_action | 3 | 55 |
| unaware_belief | 1 | 2 |
| unaware_goal | 8 | 48 |
| unaware_action | 49 | 2 |

A concrete case is `bigtom-0009-unaware-goal` (Abhay). The story says the character does **not** notice that a pot is leaking. The scaffold's positive `notice` pattern also matches the substring inside `does not notice`, sets the state to AWARE, and updates the goal to the new reality. The 2B direct answer was correct; the scaffold changed it to the wrong option.

The lesson is not "add a negation regex". The same scaffold can recognize awareness correctly and still fail the next step. The project's report describes this as a **negation/scope** problem, not a single bug with a single fix.

## 3. Failure mode B: awareness is not the same as accepting the new state

`bigtom-0006-aware-action` (Kofi) is a clean example. The character sees peanut butter replaced by tomato sauce. The scaffold correctly marks the character as AWARE, but its rule is essentially "act on the NEW state", so it chooses "continue cooking with tomato sauce". The gold answer keeps the original goal: add peanut butter back. The 2B direct answer was correct; the scaffold regressed it.

This is why "awareness classification accuracy" is not enough. A correct intermediate state can still produce a wrong action if the scaffold does not preserve the character's goal. The final report's earlier diagnostic found 54/60 correct awareness judgments but only 27/60 correct final choices on one 9B round; that is a local diagnostic, not a general component accuracy.

## 4. Failure mode C: a state update is not an identity change

`bigtom-0019-aware-belief` (Jia) involves an orchid whose petals are covered, making it look like a different species. The gold answer still allows the original species. A generic "informed belief reflects the NEW state" rule changes the answer to the other option. The 2B direct answer was correct.

The broader point: **belief updates are not always object re-identification**. A scaffold that compresses "new observation" into "replace the old object" will fail on appearance-vs-identity cases. This is a semantic design error, not an output-format error.

## 5. Failure mode D: Hi-ToM, common entrants, and answer-letter consistency

Hi-ToM is the hardest benchmark for the scaffolds, and it produces several distinct failures:

- **Loop / over-expansion.** 9B scaffold `hitom-0002`: the model writes the correct final location (`green_envelope`) during analysis, then repeats a trust-rule sentence 16 times and hits the 4,096 cap; the post-processed answer is wrong. This is a real repetition pattern, but it does not prove that every cap hit is a loop.
- **Task mismatch.** 27B scaffold `hitom-0027`: the question asks for Sophia's actual belief, but the scaffold expands to a Step-34 higher-order nesting and is truncated. The 2B direct answer was correct.
- **Letter inconsistency.** 9B scaffold `hitom-0019`: the analysis repeatedly says `blue_bathtub`, then returns `I`; the correct letter for that option is `A`. The model ended normally, not at the cap.
- **Missing co-entrants.** 27B scaffold `hitom-0020`: the observation table keeps only Owen and drops Avery and other co-entrants; the 5-token final answer is `K`, while 2B direct was correct with `O`.

These are different mechanisms. A single "more output budget" intervention would not fix the letter mismatch or the missing entrant. A single "shorter prompt" intervention might reduce truncation but could also remove the evidence needed for the answer. This is why the project does not claim that the 4K cap is the root cause.

## 6. What the 27B scaffold does well

- **MMToM-QA** gains +13.33 pp. The scaffold tends to enumerate the relevant containers/locations and the agents' access, then map the result to the option letter.
- **MuMA-ToM** gains +7.13 pp, especially on social-goal "least likely" items. The paired trace shows 32 regressions vs 93 rescues.
- **Unaware-action** (BigToM) is a strong subtype: 49 rescued, 2 regressed. When the scaffold correctly identifies that the character did not see the change, it often preserves the old belief.
- **Aware-goal** gains 47 vs 16. Seeing a change and updating the goal is often the right move; the failure is concentrated in cases where the goal should be preserved.

The pattern is consistent with a **task-family routing** story: the 27B code contains different branches, and the benefit depends on whether the branch's prior matches the item. The final test does not isolate the branch effect; that would require a controlled ablation.

## 7. DeepSeek: a program, not a Student

DeepSeek's 86.29% comes from a generated program that:

- tracks locations/observations,
- matches goals and options,
- computes many answers directly,
- falls back to the Student only when its rules do not match.

The evidence:

- 3,477/3,705 answers (93.8%) have no Student call.
- Hi-ToM is 100% program-direct (1,140/1,140).
- MMToM-QA is 88.1% program-direct; MuMA-ToM 95.8%; BigToM 89.1%.
- The Student-call subsets are smaller and not directly comparable; they are selected by rule mismatch.

Two concrete program errors:

- `bigtom-0000-aware-action` (Noor): the program changes the original correct `A` to `B` after a milk substitution.
- `bigtom-0006-aware-action` (Kofi): the same "new state" rule changes the correct `A` to `B`.

So even a strong program has the same semantic failure family as the 27B scaffold. The difference is scale: DeepSeek's rules cover more items, and the score is a system score.

## 8. Why the 9B scaffold's raw Student score is much lower than its final score

The 9B scaffold calls the Student on every item. Its **raw last-Student-call** Content macro is 41.71%, while its final returned-answer Content macro is 48.72% (+7.01 pp). The gap comes from reading the raw response, extracting/normalizing the answer, and sometimes overriding it with a deterministic rule. That is a real system contribution; it is not evidence that the Student's internal ToM improved. The report separates raw and final metrics for this reason.

## 9. Builder behavior and feedback access

The eight-condition screen recorded successful file reads:

| Builder | Read `feedback.json` | Read paired case files |
|---|---:|---:|
| 2B self | 8 | 0 |
| 9B | 4 | 6 |
| 27B | 5 | 15 |
| DeepSeek | 8 | 42 |

This is **access**, not understanding. A Builder can read a case and still write a bad rule. The project never treats "the model read the trace" as evidence that the trace caused an improvement.

Selection behavior:

- 9B selected round 3 (50.00) even though round 2 was 51.53; the operator preserved the model's choice and reports a 1.53 pp selection gap.
- 27B selected round 3, its best validated round (53.75).
- DeepSeek selected round 3, its best (92.78).
- 2B's raw selection was rejected; the run is failed, not silently converted to Vanilla.

## 10. Reproducibility boundary: set iteration order

One 27B candidate renders some prompts by iterating over Python sets (`join(opened_containers)`, `join(agents)`) and grouping actions. In a zero-model replay, 558/3,705 prompts differ **only** in the order of enumerated rows/groups; final answers and Student-call counts are identical. The original requests and scores were not changed.

This matters because a future re-run may see a different prompt order even with the same code. It is a reproducibility boundary, not a scoring bug. The report records it and does not "fix" the candidate after the fact.

## 11. What the qualitative evidence does and does not support

**Supports:**

- The 27B gain is real on the observed development set, but task-specific.
- BigToM unaware-goal and aware-action regressions are concrete and semantically interpretable.
- DeepSeek's score is mostly deterministic program behavior.
- The 4K cap is a real constraint for 9B/Hi-ToM and 27B/Hi-ToM.
- Output formatting is a large part of the 27B vs DeepSeek Strict difference.

**Does not support:**

- "The scaffold makes the Student a better ToM reasoner." The system, not the Student, is measured.
- "The gains are stable across Builders." One build per Builder.
- "The failures are caused by one bug." The cases span negation, goal preservation, object identity, entrant tracking, and letter mapping.
- "More tokens would fix it." The cap is a real constraint, but some failures end normally.
- "The 3705 test is blind." It was observed throughout.

The original report reads 11 complete non-truncated cases and the beginning/end of 2 truncated cases. It does not claim a full semantic audit of 3,705 items. Machine checks cover all items; human reading is a separate, smaller claim.
