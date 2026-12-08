# System architecture

## The loop

```mermaid
flowchart TD
    A[STUB scaffold.py<br/>unimplemented answer()] --> B[Builder session<br/>Qwen Code + 6 file tools]
    V[validation.jsonl<br/>195 public inputs] --> B
    F[feedback.json<br/>latest status + paired cases + checkpoint scores] --> B
    B --> C[host source audit<br/>replay successful edits, hash source]
    C --> D[CPU preflight<br/>synthetic interface + all validation inputs]
    D --> E[validation run<br/>Student calls are real]
    E --> G[checkpoint<br/>source + predictions + summary + errors]
    G --> F
    G --> H{Builder selects a<br/>validated checkpoint}
    H -->|round > 0| I[freeze selected source]
    H -->|round 0| J[retain Vanilla]
    I --> K[paired evaluation<br/>selected scaffold vs Vanilla on 3,705 items]
    J --> K
    K --> L[Strict / Content / Format<br/>per-item predictions, calls, usage]
```

The Builder is not given a ToM solution algorithm. `TASK.md` states the goal, the interface, the allowed imports/builtins, the file tools, the validation feedback, and the selection rule. Everything else — prompt design, routing, deterministic computation, decomposition, Student delegation — is the Builder's choice.

## Components

### `run.py` — orchestration and provenance

The core entry point is `build()`. It:

1. loads `config.yaml` and checks the data version/manifest;
2. creates a run directory and snapshots the code/config/data hashes;
3. runs the fixed Vanilla baseline on the validation split;
4. starts a fresh Builder session for each of up to three rounds;
5. audits the Builder's edits against the recorded chat/tool calls;
6. runs a CPU preflight, then the validation evaluation;
7. writes a checkpoint (source, predictions, errors, summary) and a paired feedback file;
8. asks the Builder to select a validated checkpoint (or round 0 = Vanilla);
9. freezes the selected source and runs the paired evaluation.

Later functions add campaign orchestration and resume logic:

- `suite`, `scaffold_suite` — multi-condition campaigns;
- `prompt_ablation` — the human-controlled 2×2 prompt matrix;
- `frozen_test` — freeze a selected set of conditions and evaluate all 3,705 items;
- `validation_suite` — the 195-item eight-condition screen;
- `frozen_test_resume_admission` / `frozen_test_suite` — continue a paused or failed segment without re-running successful requests.

These later entry points are part of the historical record. A reader who only wants the core idea can stop after `build()` and `evaluate.py`.

### `evaluate.py` — the task and scoring contract

- `Example` — `dataset`, `context`, `question`, `choices`; the public input excludes item ID, source, and gold.
- `vanilla_prompt` — the fixed no-scaffold prompt; it explicitly asks for one final `ANSWER: <letter>` line.
- `student_call` — the only model access available to a scaffold. Fixed user-only request, temperature 0, thinking false, 8,192 context, 4,096 max output.
- `run_scaffold` — imports the candidate in an isolated namespace, exposes the allowed builtins/imports, calls `answer(example, student_call)`, records every Student call, exception, usage, and finish reason.
- `evaluate` / `evaluate_direct` — score a scaffold condition or a direct model condition; write predictions, errors, summary.
- Scoring:
  - **Strict** — the last non-empty line is `ANSWER: <letter>` and the letter matches gold.
  - **Content** — a conservative parser extracts the final explicit answer; it tolerates surrounding text and some markdown, but does not invent an answer.
  - **Format** — the final answer is parseable as a letter, regardless of correctness.
  - **macro** — unweighted mean of the four benchmark accuracies.
- `paired-validation-v1` feedback — pairs the fixed round-0 Vanilla with the current candidate by item ID and classifies `preserved_correct`, `rescued`, `regressed`, `both_wrong` under Strict, with a separate Content classification. Every case carries both final answers, all Student calls, source hashes, and the original prediction line.

### `models.py` — local serving

- Starts a vLLM OpenAI-compatible server as a subprocess, one role at a time (Student on port 8001, 9B Teacher/Builder on port 8000).
- Checks the model ID and `max_model_len` before reuse; stops owned processes on exit.
- Writes the effective service config and hash into the run snapshot.
- GPU reservation is a config value. The final test used 0.80 after an explicit 0.85 → 0.80 memory-pressure decision; the frozen `config.yaml` kept 0.85 and the delta is recorded in the run manifest.

### `prepare_data.py` — offline data construction

Not imported by the experiment loop. It downloads pinned upstream files, verifies SHA-256, builds BigToM/Hi-ToM/MMToM-QA/MuMA-ToM, applies the fixed 5% validation split, and writes `manifest.json`. It refuses to overwrite an existing output directory. See [`08-data.md`](08-data.md).

### `TASK.md` — the Builder contract

The exact task text is part of the scientific condition. It specifies:

- `answer(example, student_call)` and the final `ANSWER: <letter>` line;
- variable-length choices; A/B/… map to original `choices[0..]`;
- allowed imports (`re`, `math`, `json`, `collections`, `itertools`, `string`) and a restricted builtins list;
- file tools: `read_file`, `glob`, `grep_search`, `list_directory`, `edit`, `write_file`; no shell;
- `validation.jsonl`, `demo.py`, `scaffold.py`, `feedback.json`, read-only `checkpoints/`;
- the selection rule (`{"run": <validated round>, "reason": "..."}`; 0 = Vanilla);
- the prohibition on memorizing validation answers or hard-coding a table.

`TASK.md` is snapshotted in every run. Do not edit it to "improve" a historical result; a new TASK is a new condition.

## What a run directory contains

```
runs/<run_id>/
  manifest.json          protocol, config, code/data/model hashes
  snapshots/             config.yaml, run.py, evaluate.py, models.py, TASK.md,
                         validation/hidden hashes, effective service config
  workspace/             scaffold.py, demo.py, validation.jsonl, feedback.json,
                         errors.jsonl, read-only checkpoints/
  teacher/               per-round chat.jsonl, settings, source before/after,
                         audit/replay proofs, session IDs
  checkpoints/           round_000 (Vanilla) and round_001..003:
                         metadata.json, scaffold.py, summary.json,
                         predictions.jsonl, errors.jsonl, paired_validation/
  submission/            selected source + selection.json + audit
  history.json           per-round status/scores
  evaluation/            paired evaluation: comparison.json, predictions
  status.json            submitted/incomplete/failed/interrupted
  services/              logs and effective config for owned model processes
```

Raw runs are **not** in this repository. The public compact results are in `results/`; the original reports are in `reports/`.

## Authoring and provenance

The project separates **who wrote the code** from **who selected it**:

- The Builder writes `scaffold.py` through file tools. The host does not write, fix, or re-select the candidate.
- Every successful edit is replayed from the Qwen Code chat/tool log and hashed; a file that merely exists is not accepted as provenance.
- The host rejects a selection that points to an unvalidated round, or a raw `{"run": "000"}` that is not a valid integer. The 2B self-builder failure is exactly this case.
- The 2×2 ablation is the exception: it is a human-controlled recombination of frozen prompt texts, explicitly not a Builder artifact.
- A direct-answer model is not a scaffold; its `model_calls` are recorded separately from `student_calls`.

## Why the architecture is deliberately small

The project avoids a general agent framework. The main path is a sequential loop; infrastructure only executes, verifies, stores, and feeds back. This makes it possible to audit:

- the exact prompt and response for every Student call,
- the exact source that produced every prediction,
- the exact feedback the Builder saw,
- the exact model/API metadata and usage,
- the exact discrepancy between a summary and its per-item records.

That auditability is the main contribution of the harness. The follow-up GEPA/ADAS work adds search strategies on top; it does not change this measurement discipline.
