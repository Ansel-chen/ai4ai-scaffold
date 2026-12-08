# AGENTS.md — reading guide for AI agents

This repository is the public research record of the **AI4AI Scaffold Lab**. It is not a live benchmark, not a leaderboard submission, and not a promise that the published numbers will reproduce on a different model serving stack. Your job is usually to understand, explain, audit, or extend the work — not to invent a stronger claim.

## Read this first (10 minutes)

1. **This file** — scope and guardrails.
2. [`README.md`](README.md) — one-page overview, canonical table, repository map.
3. [`docs/04-experiments.md`](docs/04-experiments.md) — every major experiment in order.
4. [`experiments/registry.json`](experiments/registry.json) — machine-readable index (date, N, conditions, status, headline, sources).
5. [`docs/05-results.md`](docs/05-results.md) — canonical results and paired changes.
6. [`docs/09-limitations.md`](docs/09-limitations.md) — what you must not claim.

Then open the specific report under [`reports/`](reports/) for the experiment you care about. The reports are the original lab notes (Chinese), lightly edited only to redact private paths; the numbers are unchanged.

## The one-paragraph version

A stronger Builder (Qwen3.5-9B, qwen3.5-27b, or deepseek-flash) writes a Python scaffold for a frozen Qwen3.5-2B Student. The Builder sees a 195-item validation split and paired feedback, iterates up to three rounds, selects a validated checkpoint, and the host freezes it. The final test evaluates 3,705 development items from BigToM, Hi-ToM, MMToM-QA, and MuMA-ToM. Content macro (four-benchmark equal weight) is primary; Strict and Format are diagnostic. The 27B scaffold gains +4.90 pp over 2B direct (95% item-cluster CI [3.22, 6.64]) but regresses 390 items and loses 10 net items on BigToM. 9B's gain is not conclusive. DeepSeek's 86.29% is mostly a deterministic program: 93.8% of answers never call the Student. The 2B self-builder failed and retained Vanilla.

## Source hierarchy

If two files disagree, use this order and **say that you did**:

1. `reports/data/*.json` — audited machine-readable analyses.
2. `results/*.json` — compact tables derived from (1); verify against (1) if precision matters.
3. The original report markdown under `reports/`.
4. `docs/*.md` — synthesis written for this public repository.
5. `README.md` — the shortest summary; most likely to round numbers.

Never silently "fix" a number in a report or result table. If you find a real inconsistency, document it in an issue/PR with the exact file, line, and source record.

## What is authoritative for what

| Question | Authoritative file |
|---|---|
| What experiments exist, when, with what N and status? | `experiments/registry.json` |
| Canonical seven-condition scores and paired counts | `results/final-seven-conditions.json`; `reports/data/final-seven-analysis.json` |
| 2×2 prompt ablation | `results/prompt-ablation-2x2.json`; `reports/data/prompt-ablation-analysis.json` |
| 195-item validation screen | `results/eight-condition-validation.json`; `reports/data/eight-validation-analysis.json` |
| Earlier 4K five-group campaign | `results/earlier-4k-five-groups.json`; `reports/2026-10-21-five-groups-4k.md` |
| GEPA/NPO/selector/GEPA-code follow-ups | `results/followups-gepa-npo.json`; `reports/2026-11-30-*.md`, `reports/2026-12-03-*.md` |
| Protocol and budgets | `docs/03-protocol.md`; `config.yaml`; `TASK.md` |
| Data construction and split | `data/QUALITY.md`; `data/v3/manifest.json`; `prepare_data.py` |
| Raw artifact inventory / why withheld | `provenance/withheld-artifacts.md` |
| Audit and integrity summary | `provenance/experiment-integrity.md` |

## Non-negotiable guardrails

1. **Do not call the 3,705-item split a blind test.** It was observed throughout the project. The 195 validation items were used for Builder feedback and selection. Story groups cross the split. Say "development test" (the code calls it `hidden`).
2. **Do not treat validation as test evidence.** The 195-item screen exists to choose checkpoints; its numbers are not comparable to the 3,705-item frozen test.
3. **Do not attribute a system score to the Student.** Always report the no-Student-call fraction. DeepSeek scaffold 86.29% is a program-system score; 9B scaffold calls the Student on every item; 27B scaffold skips it on 230/3,705.
4. **Do not compare across protocol batches without saying so.** 2K vs 4K, old vs new TASK, old vs new feedback, and different service reloads are different conditions. The final seven-condition table is canonical; earlier tables are history.
5. **Do not treat three candidate rounds as three independent builds.** Each Builder produced one build trajectory. There is no Builder-variance estimate. Do not compute a "stability" claim from candidate rounds.
6. **Do not publish or infer the withheld test labels.** `data/v3/hidden.jsonl`, raw `runs/`, and the 11,115 paired traces are not in the repository. `prepare_data.py` can regenerate the split locally from public upstream sources; that is for verification, not for turning the repo into an answer key.
7. **No secrets.** Do not add `.env`, API keys, tokens, model weights, or private absolute paths. `.gitignore` covers the common cases.
8. **Do not repair a model's candidate for it.** A core project rule: the operator does not write, fix, or re-select a Builder's scaffold. The 2B self-builder failure is preserved, not patched.
9. **Do not claim the 2×2 ablation is a Builder result.** It is a human-controlled recombination of frozen prompt texts. It measures prompt-level effects on observed data, not Teacher quality or internal reasoning.
10. **Do not claim SOTA or a new method.** The repository documents a harness and its development evidence. The follow-up methods are comparisons; GEPA-code has no paired Vanilla baseline.

## Repository map for code reading

```
run.py                 # orchestration: build(), validation, feedback, selection, evaluate
evaluate.py            # Example schema, vanilla_prompt, student_call, scoring, evaluate_direct
models.py              # vLLM service lifecycle; start/stop/switch local models
prepare_data.py        # offline data construction; not imported by the experiment loop
TASK.md                # exact Builder contract (interface, tools, budgets, selection)
config.yaml            # paths, model names, budgets, sampling
tests/test_public_smoke.py  # model-free public checks
tests/legacy/         # original synthetic loop; historical, not a gate
scripts/build_results.py  # regenerate results/*.json from reports/data
scripts/plot_results.py   # regenerate docs/assets figures
```

Start with `run.py::build()` for the core loop and `evaluate.py::evaluate()` for the scoring path. `run.py` also contains later campaign orchestration (`scaffold_suite`, `prompt_ablation`, `frozen_test`, resume/admission helpers); those are historical entry points, not all needed to understand the core loop.

## If you are asked to reproduce something

- **Smoke tests:** `python -m pytest -q tests` (no GPU, no key).
- **Result tables/figures:** `python scripts/build_results.py && python scripts/plot_results.py`.
- **Data:** `python prepare_data.py --download --output data/rebuilt-v3`; compare `manifest.json` hashes before pointing `config.yaml` at it.
- **A real Builder run:** requires a Linux/NVIDIA host, `vllm`, Qwen Code CLI, `bwrap`, model weights, and API keys. Follow `docs/07-reproduction.md`; do not silently change model paths, budgets, prompts, or scoring.
- **The exact 3,705-item scores:** the test labels are withheld. Regenerating the split is possible, but results may differ because model service aliases and execution stacks are date-stamped. State this before claiming a reproduction.

## If you are asked to add an experiment

1. Read `docs/03-protocol.md` and the existing `run.py` orchestration.
2. Write down the question, conditions, N, model/budget, data split, selection rule, and stopping rule **before** running.
3. Do not reuse a previous run ID; do not overwrite raw artifacts.
4. Preserve failures, in-flight requests, output-limit hits, and the fixed denominator.
5. Add an entry to `experiments/registry.json` and a report under `reports/`; update `results/` only from audited records.
6. If the experiment uses test items, do not feed them back to a Builder; if it uses validation items for selection, say so.

## Style for contributions

- Keep claims proportional to evidence. "Observed on the development test" is not "generalizes".
- Report paired rescued/regressed counts, not only macro deltas.
- Report no-Student-call fractions and output-limit hits.
- Distinguish Content from Strict and explain format effects.
- Give intervals as exploratory item-cluster intervals, not Builder-variance intervals.
- Prefer a negative result with provenance over a cleaned-up positive story.
