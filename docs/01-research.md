# Research question and scope

## The question

> **Can a stronger Teacher/Builder, by automatically writing and iterating a Python scaffold, reliably improve a weaker frozen Student on Theory-of-Mind tasks?**

The Student's weights never change. The Builder sees validation inputs and real execution feedback, writes code against a fixed `answer(example, student_call)` interface, and may call the Student zero or more times per item. The scaffold is validated, selected by the Builder, frozen, and evaluated once against a paired no-scaffold baseline.

"Reliably" is the hard word. A single high-scoring code artifact only shows that one build succeeded. A credible method claim needs:

- repeated independent builds (not candidate rounds within one build),
- mean paired gain and variance across builds,
- the number of runs that improve, the number that fail, and the number that retain Vanilla,
- per-benchmark and per-story transfer,
- actual Student calls, tokens, and output-limit hits,
- a new-story or otherwise unobserved confirmation set.

This repository mostly establishes the first part: a carefully audited single-build comparison across model strengths and scaffolds. It does **not** establish stability. That limitation is stated in every summary.

## Why Theory of Mind

The four benchmarks isolate a useful failure mode for weak models: the answer depends on what a particular agent **believes, wants, or has observed**, not just on the literal world state. A scaffold can help by:

- extracting the relevant events and observers,
- tracking which agent saw which change,
- distinguishing a state update from an object-identity change,
- enumerating options and checking answer-letter consistency,
- calling the Student only for the part it can do,
- or computing the answer directly when the task is rule-like.

These are also the places where a scaffold can hurt: a plausible rule ("act on the new state") is wrong for unaware agents; a negation regex can match both `notice` and `does not notice`; a set iteration can silently drop an entrant. The project therefore reports **paired rescues and regressions**, not just macro averages.

## Where the project sits

The work combines two lines:

### 1. Test-time AI4AI / harness construction

- **AI4AI at Test-Time: Strong-to-Weak Capability Transfer via Harnesses** (Qian et al., arXiv 2608.12307) is the direct conceptual ancestor: a strong model builds an execution environment for a weaker model, and the environment can include code, tools, and control flow.
- **Learning Meta-Skills for Agent Harness Design in Test-Time AI4AI** (Qian et al., arXiv 2609.38143) asks how a Builder can accumulate reusable design principles (when support is needed, what resources to provide) and compile them into harnesses for unseen tasks.
- **Harness Compilation: Which Decisions Should a Small Vision-Language Model Keep?** (Fan et al., arXiv 2610.11231) frames the allocation question: which decisions should be compiled into deterministic code and which should remain with the small model.
- **UserHarness: Harnessing User Minds for Stronger Agent Theory-of-Mind** (Qian et al., arXiv 2605.27721) is the closest ToM-specific reference for explicit perspective/state representations.

### 2. Outer-loop prompt/program optimization

- **GEPA** (Agrawal et al., arXiv 2507.19457, ICLR 2026) uses reflective mutation and instance-level Pareto parent selection.
- **NPO** (Chang & Chen, arXiv 2608.27266) is a deliberately simple single-lineage prompt-optimization baseline.
- **ADAS / Meta Agent Search** (Hu et al., arXiv 2408.08435) searches complete code designs with a design archive.
- **AFlow** (Zhang et al., arXiv 2410.10762) searches workflows over LLM operators.

The project's own Builder loop is an **AI4AI-style sequential code revision** baseline: up to three rounds, a fresh Qwen Code session each round, real validation feedback, and Builder-owned checkpoint selection. It is not GEPA, not ADAS, and not AFlow. The follow-up work starts to compare those loops, but it is documented separately and is not claimed as a new method.

## Hypotheses the project actually tests

| ID | Hypothesis | Where it is tested | Status |
|---|---|---|---|
| H1 | A stronger Builder produces a better scaffold system for a fixed weak Student. | Seven-condition frozen test | Supported on average for 27B; not for 9B; DeepSeek is a program-system result. |
| H2 | Gains are broad across benchmarks. | Per-benchmark paired counts | Rejected: BigToM is net negative for 27B; Hi-ToM is net zero; gains concentrate in MMToM-QA and MuMA-ToM. |
| H3 | A Builder can improve itself (2B self-build). | 195-item screen + 3,705 test attempt | Not supported: all three rounds failed tool-call protection; Vanilla retained. |
| H4 | More explicit analysis output helps a weak Student. | 2×2 prompt ablation | Not universally: strong interaction with the task description; hurts Hi-ToM under 4K. |
| H5 | Paired rescue/harm feedback improves the next build. | 2026-11-02 screen vs earlier builds | Not established: one build per model, and the final test does not show a stable gain over earlier candidates. |
| H6 | Instance-Pareto selection beats current_best at matched budget. | Follow-up GEPA selector ablation | Directionally negative in this sample (−0.56 pp mean, 1/3 seeds positive); too small to settle. |

## What would count as a successful next study

A follow-up that could support a method claim would need, at minimum:

1. **Repeated independent builds** per condition, with the number chosen before seeing results (the roadmap suggests five as an exploratory target, not a power calculation).
2. **A pre-declared primary metric and selection rule**, with the test set untouched until the final evaluation.
3. **A new-story confirmation set** that was not used for Builder feedback, checkpoint selection, or human case reading.
4. **A matched budget** across methods (Teacher requests/tokens, Student optimization calls, evaluation calls), not just "three rounds".
5. **Paired rescue/harm and worst-subgroup reporting**, not only macro averages.
6. **A negative-result budget**: failures, Vanilla retentions, and aborted runs counted in the denominator.

The current repository is the baseline and the measurement infrastructure for that study, not the study itself.

## Scope boundaries

- **Models:** Qwen3.5-2B BF16 Student; Qwen3.5-9B-AWQ, qwen3.5-27b, and deepseek-flash Builders/direct answerers. These are 2026 local/API snapshots, not permanent model identities.
- **Tasks:** four text ToM benchmarks, adapted into a common multiple-choice schema. MMToM-QA is used as text-only questions; this is not the original multimodal setting.
- **Data:** a local 195/3,705 split from pinned upstream sources. The exact author split/seed of the AI4AI paper is unknown.
- **Evaluation:** Strict/Content/Format on the final answer. The project does not score intermediate reasoning, and it does not claim that a correct final answer implies a faithful inference process.
- **Authorship:** all scaffolds are model-generated. The 2×2 ablation is explicitly human-controlled prompt recombination; it is labeled as such and is not attributed to a Builder.
- **Raw artifacts:** the public repository ships compact results and reports, not the 4.7 GB raw run store. See [`../provenance/withheld-artifacts.md`](../provenance/withheld-artifacts.md).

## Related reading

The full paper map, with links and "why it matters / what it does not prove", is in [`10-literature.md`](10-literature.md). The original internal literature review is [`../reports/2026-11-10-methods-and-literature-review.md`](../reports/2026-11-10-methods-and-literature-review.md).
