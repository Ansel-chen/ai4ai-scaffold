# Literature map

This page explains why each paper is in the project's reading list and how it relates to the experiments. It is a research map, not a claim that every paper was fully read or reproduced. The original internal review is [`../reports/2026-11-10-methods-and-literature-review.md`](../reports/2026-11-10-methods-and-literature-review.md).

## Two axes

The project separates two questions that are often mixed:

1. **Inner loop — how should a single item be solved?** Prompting, explicit state, perspective-taking, code, deterministic rules, Student delegation.
2. **Outer loop — who writes and improves the harness?** Sequential code revision, reflective prompt search, candidate pools, design archives, workflow search.

The main seven-condition experiment is an **AI4AI-style sequential code revision** baseline. The follow-ups add **GEPA/NPO prompt optimization** and **GEPA-code**, but they are documented separately and are not part of the canonical table.

```mermaid
flowchart TB
    F[Frozen strong model builds for a frozen weak model] --> I[Inner loop: per-item structure]
    F --> O[Outer loop: how the harness is found]
    I --> U[UserHarness: user perspective / state]
    I --> H[Harness Compilation: which decisions to keep]
    I --> AI[AI4AI: Builder writes code]
    O --> P[Prompt optimization]
    P --> N[NPO: single lineage]
    P --> G[GEPA: reflection + instance Pareto]
    O --> C[Code / workflow search]
    C --> AI
    C --> D[ADAS: design archive]
    C --> W[AFlow: operator workflow search]
    O --> M[Meta-Skills: reusable design experience]
```

## Core references

### AI4AI at Test-Time: Strong-to-Weak Capability Transfer via Harnesses

- **Authors / date:** Cheng Qian, Wenting Zhao, Liangwei Yang, Heng Wang, Jielin Qiu, Heng Ji, Silvio Savarese, Huan Wang, Shelby Heinecke; arXiv 2608.12307, 2026-08-12. Salesforce AI Research / UIUC.
- **Why it matters:** the direct conceptual ancestor. A strong model builds a test-time execution environment (harness) for a weaker model; the weak model's weights are fixed. This project asks a narrower question: can a Builder write a *code* scaffold for a 2B Student on four ToM benchmarks, and when does it help or hurt?
- **What it does not prove here:** the paper's tasks, models, and data are not this local setup. The project is a local adaptation, not a replication.
- **Link:** <https://arxiv.org/abs/2608.12307>

### Learning Meta-Skills for Agent Harness Design in Test-Time AI4AI

- **Authors / date:** Cheng Qian, Kunlun Zhu, Beibin Li, Zhenhailong Wang, Heng Ji; arXiv 2609.38143 v2, 2026-10-01. UIUC.
- **Why it matters:** asks how a Builder can accumulate reusable design principles (when support is needed, what resources to provide) and use a frozen skill bank for unseen tasks. It motivates the project's longer-term interest in feedback reuse and design experience, not just one-off code.
- **What it does not prove here:** the project does not implement a meta-skill bank; the final test is a single build per model.
- **Link:** <https://arxiv.org/abs/2609.38143>

### UserHarness: Harnessing User Minds for Stronger Agent Theory-of-Mind

- **Authors / date:** Cheng Qian, Jiayu Liu, Heng Ji; arXiv 2605.27721. The project's local copy is labeled EMNLP 2026 Findings; verify the venue on the official page.
- **Why it matters:** the closest ToM-specific reference for explicit perspective/state representation: observation, belief, goal, action, and option proof. It informs the failure analysis (who observed what, which state is updated, which option letter follows).
- **What it does not prove here:** the project does not reproduce the UserHarness pipeline; it uses the four benchmarks and a simpler code-scaffold interface.
- **Link:** <https://arxiv.org/abs/2605.27721>

### Harness Compilation: Which Decisions Should a Small Vision-Language Model Keep?

- **Authors / date:** Minhao Fan, Yinyi Liu, Jiayu Zhao, Zihan Teng, Song Chen, Weichen Liu; arXiv 2610.11231, 2026-10-08. NTU / USTC.
- **Why it matters:** frames the decision-allocation question — compile some decisions into deterministic code, leave others to the small model. The project's DeepSeek program (93.8% no Student call) is an extreme version of this trade-off; the 9B scaffold (100% Student call) is the other end.
- **What it does not prove here:** the paper's VLM decision taxonomy is not directly applied; the project's analysis is post hoc.
- **Link:** <https://arxiv.org/abs/2610.11231>

### GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning

- **Authors / date:** Lakshya A. Agrawal, Shangyin Tan, Dilara Soylu, et al.; arXiv 2507.19457; ICLR 2026 Oral.
- **Why it matters:** the main outer-loop comparison. GEPA reflects on execution traces and maintains instance-level complementary parents. The project's follow-up uses the official library and a Pareto/current_best selector ablation.
- **What it does not prove here:** the paper's tasks are not these four ToM benchmarks, and the project's GEPA results are development evidence with three seeds. The selector ablation is a small descriptive sample.
- **Links:** <https://arxiv.org/abs/2507.19457> · <https://github.com/gepa-ai/gepa>

### NPO: Naive Prompt Optimization — Rethinking the Need for Complex Prompt Search

- **Authors / date:** Yuan Chang, Xiaoqi Chen; arXiv 2608.27266, 2026-08-27. Purdue University.
- **Why it matters:** a deliberately simple single-lineage prompt-optimization baseline. It asks whether complex candidate search is necessary when the Teacher can read full trajectories and per-item rewards. The project's NPO control reaches 48.00 mean Content, slightly above GEPA Pareto's 47.45, but at higher token cost.
- **What it does not prove here:** the project reimplements Algorithm 1 locally; it is not an official-code reproduction, and the budget is not equal.
- **Link:** <https://arxiv.org/abs/2608.27266>

### ADAS / Meta Agent Search

- **Authors / date:** Shengran Hu, Cong Lu, Jeff Clune; arXiv 2408.08435; ICLR 2025.
- **Why it matters:** searches complete code designs with a design archive, reflection, and debugging. It is the next natural code-space baseline after AI4AI's sequential revision.
- **What it does not prove here:** not yet run in this repository; the roadmap lists it as a next step.
- **Links:** <https://arxiv.org/abs/2408.08435> · <https://github.com/ShengranHu/ADAS>

### AFlow

- **Authors / date:** Jiayi Zhang, Jinyu Xiang, et al.; arXiv 2410.10762; ICLR 2025 Oral.
- **Why it matters:** searches workflows over LLM operators with a tree-search variant. It is relevant only if the research question becomes "does workflow structure matter beyond code/prompt search?"
- **What it does not prove here:** not run; its multi-call advantage would need to be budget-matched.
- **Links:** <https://arxiv.org/abs/2410.10762> · <https://github.com/FoundationAgents/AFlow>

### Recuris (related, not used)

The internal review also examined the Recuris long-horizon agent system and the Meta-Skills official components. They informed the design map but were not part of the seven-condition experiment. Do not cite them as baselines that were run here.

## How the project differs from each

| Reference | What this project borrows | What it does not do |
|---|---|---|
| AI4AI | Strong Builder writes code for a frozen weak Student; validation feedback loop | Not the paper's exact data/models/tasks; no author scaffold |
| Meta-Skills | Motivation for reusable design experience | No skill bank, no cross-task transfer experiment |
| UserHarness | Perspective/state vocabulary for error analysis | No full UserHarness implementation; text-only tasks |
| Harness Compilation | Decision-allocation framing (program vs Student) | No controlled decision-allocation ablation |
| GEPA | Official library, reflection + candidate pool, selector ablation | Not a faithful prompt-space reproduction; small seed sample |
| NPO | Single-lineage prompt-optimization control | Local reimplementation, not equal cost |
| ADAS | Planned code-search baseline | Not run in this repository |
| AFlow | Planned workflow-search extension | Not run |

## What the internal reading list contained

The project's group-meeting materials (2026-09-17, 10-08, 10-15, 10-22/29) covered AI4AI, UserHarness, GEPA, NPO, Meta-Skills, Harness Compilation, and Recuris. The original review records which PDFs/slides were present. **Presence in a slide deck is not proof that the paper was fully read**, and the project does not claim a complete literature review. The map above is the set of ideas that actually influenced the experiments.

## Citation hygiene

- Dates: use the arXiv first-submission date and the venue separately; a revision date is not a first publication.
- Venues: GEPA is ICLR 2026 Oral; ADAS is ICLR 2025; AFlow is ICLR 2025 Oral. UserHarness and NPO venue labels should be verified on the official pages before formal citation.
- Claims: a paper's result on its own tasks does not transfer to these four ToM benchmarks. Every transfer is an adaptation and must be labeled as such.
- Code: GEPA follow-ups use the official library at a pinned commit; NPO is a local paper implementation. Keep that distinction in any write-up.
