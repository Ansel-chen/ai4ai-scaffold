# Reproduction

This guide separates three levels:

1. **Read-only inspection** — no GPU, no API key.
2. **Data rebuild** — no model calls.
3. **A real Builder/evaluation run** — GPU, model weights, Qwen Code, and API keys.

The full 3,705-item test file is withheld (a few illustrative cases appear in the reports). You can regenerate the split from public upstream sources, but the exact published scores are a dated artifact of this model/service stack, not a guarantee.

## 1. Read-only inspection

```bash
python -m pip install pyyaml
python -m pytest -q tests
python scripts/build_results.py
python scripts/plot_results.py
```

`tests/test_public_smoke.py` checks the public contract, validation split, and result/provenance files; it does not call Qwen/DeepSeek or produce a research score. The original end-to-end synthetic suite is under `tests/legacy/` and is kept as a historical artifact (it predates later feedback/checkpoint changes and is not a gate). `build_results.py` regenerates `results/*.json` from the audited analyses in `reports/data/`; `plot_results.py` regenerates the figures.

To inspect the code path:

- `run.py::build()` — the Builder loop.
- `evaluate.py::evaluate()` / `evaluate_direct()` — execution and scoring.
- `evaluate.py::student_call()` — the only model access a scaffold gets.
- `run.py::feedback()` — the paired-validation projection.
- `run.py::audit()` — edit replay and source hash.

## 2. Data rebuild

```bash
python prepare_data.py --download --output data/rebuilt-v3
```

This downloads the pinned upstream files listed in [`../data/upstream/sources.json`](../data/upstream/sources.json), verifies SHA-256, runs the official BigToM generator unchanged, builds the four benchmarks, applies `random.Random(260812307).sample`, and writes a manifest.

Verify:

```bash
python - <<'PY'
import json
a=json.load(open('data/v3/manifest.json'))
b=json.load(open('data/rebuilt-v3/manifest.json'))
print(a['version'], b['version'])
print(a['splits'] == b['splits'])
PY
```

The exact field names may differ slightly by version; compare the version, split counts, and per-file SHA-256. If the hashes differ, **do not** point `config.yaml` at the rebuild and call it the same data. The project's frozen manifest is the reference.

The rebuild produces both `validation.jsonl` (195) and `hidden.jsonl` (3,705). The public repository ships only the validation file; the full test file is withheld so the repo does not become a public answer key. A few illustrative cases appear in the reports. If you rebuild locally, keep `hidden.jsonl` out of version control.

## 3. A real run

### Hardware/software used by the project

- Linux host with one NVIDIA GPU, 15.55 GiB total; the project ran Student and 9B sequentially, not concurrently.
- Python 3.11 (the project's `ai4ai2` environment), `vllm` with an OpenAI-compatible server, `PyYAML`, `pytest`.
- Node.js + Qwen Code CLI 0.24.0 for the Builder sessions; `bwrap` for the isolated workspace.
- Model weights:
  - `Qwen/Qwen3.5-2B` BF16 (Student; also the 2B self-builder profile).
  - `Qwen/Qwen3.5-9B-AWQ` (9B Builder/direct).
- API access for `qwen3.5-27b` (DashScope compatible endpoint) and `deepseek-flash`.
- The project's GPU reservation was 0.85–0.86 in the frozen config; the final Student service used 0.80 after an explicit memory-pressure authorization. On a smaller card, adjust only with a recorded protocol delta.

### Credentials

Create `.env` from `.env.example`:

```bash
cp .env.example .env
# Deepseek_api_key=...
# Qwen_api_key=...
```

`.env` is ignored by Git. The code reads the key by environment variable name from `config.yaml`; it does not `source` the file. Never commit the real key, put it in a command line, or include it in a run snapshot.

### Config

`config.yaml` contains:

- model names and local weight paths;
- ports (Student 8001, 9B 8000);
- context/output budgets and sampling;
- API base URLs/model IDs;
- `workers`, validation/build/selection timeouts;
- data directory/version and validation counts.

The public config uses repository-relative model paths (`models/student`, `models/teacher`) and `qwen` from `PATH`; edit them for your host. Keep the protocol fields unchanged if you want to compare with the published results.

### Core commands

```bash
# 1) 9B Builder: build + validate + select + evaluate 3,705 items
python run.py build --builder qwen --run-id qwen-01 --evaluate

# 2) DeepSeek Builder
python run.py build --builder deepseek --run-id deepseek-01 --evaluate

# 3) 2B self-builder (expected to be fragile; do not repair its candidate)
python run.py build --builder self --run-id self-01 --evaluate

# 4) Re-evaluate a frozen selected source, paired with Vanilla
python run.py evaluate --run qwen-01 --split hidden

# 5) Main table from completed runs
python run.py report --runs qwen-01 deepseek-01 --split hidden
```

`build` runs the Vanilla baseline, up to `builder_rounds` attempts, validation, Builder selection, then (with `--evaluate`) the paired 3,705-item evaluation. `--rounds`/`--seconds` override the config and are recorded in the run budget.

### Campaign-level commands (historical)

These are the entry points used for the published campaigns. They are more complex and assume the corresponding protocol sections:

```bash
# Five conditions at a uniform 4K budget
python run.py suite --run-id five-groups-01

# Three fresh Builders with the dataset-routing hint
python run.py scaffold-suite --run-id routing-01 --after-run self-scaffold-...

# Eight-condition 195-item validation screen
python run.py validation-suite --run-id validation-screen-01

# Frozen test of seven selected conditions on 3,705 items
python run.py frozen-test --run-id frozen-01

# Human-controlled 2x2 prompt ablation
python run.py prompt-ablation --run-id ablation-01
```

The frozen-test entry point expects a preparation/admission artifact and, for a resume, an explicit `--resume-from` plus a verified receipt. Do not start a new frozen test by copying a historical command without reading `docs/03-protocol.md` and the run's `manifest.json`.

### What to record

For every run, keep:

- `manifest.json` (protocol, code/data/model hashes, config);
- the effective service config (including any GPU reservation delta);
- per-round chat/tool logs, before/after source, and edit replay proofs;
- `checkpoints/round_XXX/{metadata,summary,predictions,errors}.json*`;
- `submission/selection.json` and the selected source hash;
- paired evaluation `comparison.json` and predictions;
- `status.json` with a real terminal status (not a cleaned-up "completed" if a phase failed).

The project's rule is: **a summary that cannot be reproduced from per-item records is not evidence**.

## 4. What may differ

- **Provider aliases.** `qwen3.5-27b` and `deepseek-flash` are date-stamped aliases; the provider's weight revision cannot be frozen. The reports record model IDs and usage, not a guarantee of identical weights.
- **Serving numerics.** vLLM version, GPU, KV capacity, batch size, and cross-day reloads can change outputs. The final lineage already spans multiple segments and a 0.85 → 0.80 GPU reservation change.
- **Set iteration order.** One 27B candidate renders some prompt rows in set order; 558/3,705 prompts differ only in order. A re-run may see a different order even with the same code.
- **The test labels.** Withheld. A local rebuild is possible, but it is a different act from evaluating the same frozen file; verify SHA-256.
- **Cost.** DeepSeek/Qwen API prices and availability change; the project recorded token usage and, where available, account balance deltas, not per-request bills.

## 5. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Model service fails to start with a memory error | GPU reservation too high for the card | Stop; record free/total memory; do not silently lower the reservation. A config change is a protocol delta. |
| Builder returns a bare letter / invalid `ANSWER:` | Candidate format error | Keep the prediction; Strict fails. Do not post-process the candidate in the host. |
| Account `Arrearage` / 400 | API billing/account | Stop the run, preserve attempts, do not count as model zero. Recover with a one-request admission only after the account is fixed. |
| `finish_reason=length` | Output cap | Record the cap; keep the item in the fixed denominator. Do not auto-retry. |
| Qwen Code compaction request | Auto-summary path | The gateway should reject it; record `compression_blocked` and stop the attempt. Do not resume from a summary. |
| Selected round is unvalidated | Builder error | Fail the run; do not re-select. |
| Test score differs from a report | Different model alias/data/service | Check hashes and dates; do not "fix" the report. |

## 6. Repository hygiene

- `.gitignore` excludes `runs/`, `.env`, weights, caches.
- Do not commit `data/v3/hidden.jsonl`, raw traces, or model files.
- Do not add a new dependency without checking that the core loop still runs on Python 3.11.
- Keep the historical reports unchanged except for path redaction; add a new report for a new experiment.
