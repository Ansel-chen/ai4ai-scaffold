# AI4AI Scaffold Lab

**Test-time strong-to-weak capability transfer on Theory-of-Mind tasks.**

A stronger *Builder* model writes a Python scaffold for a frozen, much smaller *Student* model. The Student's weights never change. The scaffold is validated on a development split, selected by the Builder, frozen, and then evaluated against a paired no-scaffold baseline on 3,705 development-test items from four Theory-of-Mind benchmarks.

This repository is a public, self-contained research record: runnable harness code, the protocol, every major experiment, compact machine-readable results, the original lab reports, and an explicit list of limitations. Raw model traces and the full 3,705-item test file are intentionally **not** published. (A small number of illustrative cases appear in the reports; they are not a label table.)

> **If you are an AI agent, read [`AGENTS.md`](AGENTS.md) first.** It is a ten-minute map of what is authoritative, what not to infer, and where the evidence lives.

> 中文概览：[`README.zh-CN.md`](README.zh-CN.md)

---

## TL;DR

| Question | Evidence | Answer |
|---|---|---|
| Can a 27B Builder improve a frozen 2B Student? | 3,705 paired items | **Yes on average, but narrowly.** Content macro 46.74 → 51.64 (+4.90 pp, exploratory 95% CI [3.22, 6.64]), with 517 rescued and 390 regressed items. |
| Is the improvement uniform? | Per-benchmark paired counts | **No.** MMToM-QA +13.33 pp and MuMA-ToM +7.13 pp; Hi-ToM net 0; BigToM **−0.88 pp** (122 rescued, 132 regressed). |
| Does a 9B Builder help? | 3,705 paired items | **Not conclusively.** 48.72%, +1.98 pp, CI [−0.21, 4.15]; 633 regressions. |
| What about DeepSeek? | 3,705 items | **86.29% system score, not Student capability.** 3,477/3,705 answers (93.8%) were produced directly by the generated program without calling the Student. |
| Which direct model is best? | 27B vs DeepSeek | **They tie on Content** (68.51 vs 68.94; difference −0.43 pp, CI [−2.08, 1.22]); 27B looks better only on Strict (+4.38 pp), mostly a format effect. |
| Can the 2B model build for itself? | 195-item screen | **No successful run.** All three candidate rounds failed Qwen Code tool-call protection; the raw selection was rejected, and the experiment retained Vanilla. |
| Does explicit analysis output help? | 2×2 prompt ablation | **Only in interaction with the prompt.** Strong interaction (−6.35 pp macro); analysis helps the old unified prompt on BigToM but hurts Hi-ToM under the fixed 4K cap. |
| Is the result stable across Builders? | One independent build per Builder | **Unknown.** Three rounds are not three independent builds. This is the largest unresolved limitation. |

Canonical result: **frozen seven-condition test**, completed 2026-11-10 (Asia/Shanghai), 3,705 items per condition, 25,935 scored predictions.

![Seven-condition frozen test results](docs/assets/final-results.png)

| Condition | Who answers | Content macro | Strict macro | Δ Content vs 2B | Rescued | Regressed | No Student call |
|---|---|---:|---:|---:|---:|---:|---:|
| 2B direct (Vanilla) | Qwen3.5-2B | 46.74% | 46.74% | — | — | — | 0.0% |
| 9B direct | Qwen3.5-9B-AWQ | 60.83% | 55.75% | +14.09 pp | — | — | 0.0% |
| 27B direct | qwen3.5-27b API | 68.51% | 68.46% | +21.77 pp | — | — | 0.0% |
| DeepSeek direct | deepseek-flash API | 68.94% | 64.09% | +22.20 pp | — | — | 0.0% |
| 9B scaffold → 2B | generated code + 2B | 48.72% | 48.72% | +1.98 pp | 697 | 633 | 0.0% |
| 27B scaffold → 2B | generated code + 2B | 51.64% | 51.62% | +4.90 pp | 517 | 390 | 6.2% |
| DeepSeek scaffold system | generated code (+ optional 2B) | 86.29% | 86.29% | +39.55 pp | 1,584 | 201 | 93.8% |

Content is the primary metric: unweighted mean of the four benchmark accuracies. Strict requires the final non-empty line to be a correctly formatted `ANSWER: <letter>`. "Rescued"/"regressed" are paired against the same item's 2B direct answer. For the three scaffold rows the Δ and paired counts are from the frozen test; direct-model Δ values are descriptive macro differences. Intervals are item-clustered by `source.group_id`, 20,000 bootstrap draws, pointwise 95%, exploratory, not multiplicity-corrected. They describe item sampling, **not** Builder-to-Builder variance.

---

## What was the research question?

> **Can a stronger Teacher/Builder, by automatically writing and iterating a scaffold, reliably improve a weaker frozen Student on Theory-of-Mind tasks?**

The project sits between two literatures:

- **Test-time AI4AI / harness construction** — a strong model builds an execution environment for a weaker model (AI4AI, Meta-Skills, Harness Compilation).
- **Prompt/program optimization** — how the outer loop searches over candidate prompts or code (GEPA, NPO, ADAS, AFlow).

The unit of analysis is the **whole scaffold system**, not the Student alone. A scaffold may call the Student, compute an answer directly, or mix both. That is why every result reports the no-Student-call fraction: a high score produced mostly by deterministic program logic is a system score, not evidence that the small model became better at Theory of Mind.

### The four benchmarks

| Benchmark | Items | Validation | Development test | What it probes |
|---|---:|---:|---:|---|
| BigToM | 1,200 | 60 | 1,140 | belief / goal / action × aware / unaware |
| Hi-ToM | 1,200 | 60 | 1,140 | nested perspectives and trust |
| MMToM-QA | 600 | 30 | 570 | multimodal-source text questions |
| MuMA-ToM | 900 | 45 | 855 | multi-agent goals and actions |
| **Total** | **3,900** | **195** | **3,705** | four-benchmark equal-weight macro |

The split is fixed by `random.Random(260812307).sample`, 5% per benchmark. The same story may cross the validation/test boundary; this is documented and is **not** a new-story generalization claim. The 3,705 items have been observed throughout the project and are a **development test**, never a blind held-out set. See [`docs/08-data.md`](docs/08-data.md).

---

## What we found

### 1. A 27B Builder produces a small average gain, with real negative transfer

The 27B scaffold improves Content macro by **+4.90 pp**, with an exploratory item-cluster interval above zero. But the gain is not broad:

| Benchmark | 2B direct | 27B scaffold | Δ | Rescued | Regressed | Net correct |
|---|---:|---:|---:|---:|---:|---:|
| BigToM | 66.93% | 66.05% | −0.88 pp | 122 | 132 | −10 |
| Hi-ToM | 45.53% | 45.53% | 0.00 pp | 190 | 190 | 0 |
| MMToM-QA | 40.35% | 53.68% | +13.33 pp | 112 | 36 | +76 |
| MuMA-ToM | 34.15% | 41.29% | +7.13 pp | 93 | 32 | +61 |

The failure modes are concrete: negation/scope errors on unaware goals, over-applying "act on the new state" to aware actions, and losing object identity when a state update is not an identity change. The full report reads 11 complete non-truncated cases plus the beginning and end of 2 truncated cases; it does not claim a complete semantic audit. See [`docs/06-analysis.md`](docs/06-analysis.md).

### 2. The 9B Builder does not show a reliable gain

9B scaffold reaches 48.72% (+1.98 pp; CI crosses zero) with **633 regressions**, almost as many as its 697 rescues. It calls the Student on every item. The 9B output is also strongly affected by the 4K output cap: 828 output-limit hits, concentrated in Hi-ToM and MuMA-ToM.

### 3. DeepSeek's 86% is a program-system score

| Benchmark | Zero-Student-call items | Accuracy on those | Student-call items | Accuracy on those |
|---|---:|---:|---:|---:|
| BigToM | 1,016 / 1,140 | 88.19% | 124 | 80.65% |
| Hi-ToM | 1,140 / 1,140 | 84.56% | 0 | — |
| MMToM-QA | 502 / 570 | 93.63% | 68 | 55.88% |
| MuMA-ToM | 819 / 855 | 85.71% | 36 | 47.22% |

The two subsets are selected by whether the program's rules match, so their accuracy difference is **not** a causal estimate of calling the Student. The honest interpretation is: a strong Builder can write a strong deterministic solver for these benchmarks. That is a legitimate system result, but it is not "the 2B Student reached 86%".

### 4. 27B and DeepSeek direct are close on Content; Strict flips the ranking

27B direct has the higher Strict score (+4.38 pp), but its Content score is slightly lower (−0.43 pp). DeepSeek has 203 items that are Content-correct but Strict-wrong (174 of them Hi-ToM); 27B has only 2. The Strict gap is mostly formatting. This is why the project reports both metrics and treats Content as primary for semantic comparisons.

### 5. Explicit analysis output is not a free win

The 2×2 human-controlled ablation recombined two frozen prompt texts:

| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Content macro |
|---|---:|---:|---:|---:|---:|
| U-A: unified steps + analysis output | 76.58% | 31.67% | 47.72% | 40.23% | **49.05%** |
| U-D: unified steps + answer only | 68.33% | 44.65% | 42.11% | 35.20% | 47.57% |
| R-A: dataset-routed steps + analysis | 68.86% | 26.49% | 37.37% | 36.61% | 42.33% |
| R-D: dataset-routed steps + answer only | 67.46% | 42.81% | 42.63% | 35.91% | 47.20% |

The analysis-output effect depends on the task description: +8.25 pp on BigToM under the unified prompt, but −12.98 pp on Hi-ToM; the macro interaction is −6.35 pp [−8.44, −4.28]. Analysis groups hit the 4K cap on 570 and 882 of 3,705 items. This is an instruction intervention on observed development data, not a measurement of internal reasoning and not an independent Builder artifact.

![2×2 prompt ablation](docs/assets/prompt-ablation.png)

### 6. The 2B self-builder failed and was not repaired by the operator

All three 2B candidate rounds failed Qwen Code tool-call protection. The model's raw selection was `{"run": "000", ...}`, which the host rejected; the run is preserved as failed and is not counted as a successful self-build. The 195-item screen therefore has seven valid conditions, not eight. This negative result is part of the record.

### 7. Validation screening is not test evidence

The 195-item screen after paired feedback produced: 2B 40.14, 9B direct 52.36, 27B direct 67.36, DeepSeek direct 60.56, 9B scaffold 50.00, 27B scaffold 53.75, DeepSeek scaffold 92.78 (Strict macro). The 3,705-item frozen test gives different numbers (e.g., 9B scaffold 48.72, 27B scaffold 51.64). Validation is used for Builder feedback and checkpoint selection; it is not an independent test. See [`docs/05-results.md`](docs/05-results.md).

---

## What is in this repository?

| Path | What it contains |
|---|---|
| [`run.py`](run.py) | Builder loop, validation/feedback, selection, evaluation orchestration, frozen-test and resume logic (~200 KB). Start with `build()`. |
| [`evaluate.py`](evaluate.py) | Example schema, Vanilla prompt, Student request, scaffold execution, Strict/Content/Format scoring. |
| [`models.py`](models.py) | Local vLLM service lifecycle and model switching. |
| [`prepare_data.py`](prepare_data.py) | Offline data construction from pinned upstream sources. |
| [`TASK.md`](TASK.md) | The exact task contract given to every Builder. |
| [`config.yaml`](config.yaml) | Paths, model names, budgets, sampling, worker count. |
| [`docs/`](docs/) | Research question, architecture, protocol, experiments, results, analysis, reproduction, data, limitations, literature, follow-ups. |
| [`experiments/registry.json`](experiments/registry.json) | Machine-readable index of every major experiment: date, N, conditions, status, headline, sources. |
| [`results/`](results/) | Compact JSON/CSV tables generated from the audited analyses; scripts to regenerate the figures. |
| [`reports/`](reports/) | Curated original lab reports (Chinese) with paths redacted; includes the full frozen-test report, ablation, validation screen, and follow-up reports. |
| [`data/v3/validation.jsonl`](data/v3/validation.jsonl) | The 195-item validation split (labels included; used for Builder feedback). |
| [`data/v3/manifest.json`](data/v3/manifest.json) | Upstream commits, SHA-256, split rule, counts. |
| [`tests/`](tests/) | Model-free smoke tests; the historical synthetic suite is under `tests/legacy/`. |
| [`provenance/`](provenance/) | What raw artifacts exist, what is withheld, and how the published numbers were audited. |
| [`AGENTS.md`](AGENTS.md) | Reading order and guardrails for AI agents. |

### What is intentionally not in the repository

- **The full 3,705-item development-test file** (`data/v3/hidden.jsonl`). It is withheld so the repository does not turn an already-used development test into a public answer key; a bounded set of illustrative cases appears in the reports. `prepare_data.py --download` can regenerate the split from pinned upstream sources for local verification; the manifest records the expected SHA-256. See [`docs/08-data.md`](docs/08-data.md).
- **Raw run directories** (`runs/`, 4.7 GB): per-item prompts, raw Student responses, API usage, journals, checkpoints, and full 11,115 paired traces. The original audits and SHA-256 receipts are summarized in [`provenance/`](provenance/).
- **Model weights** (~13 GB), API keys (`.env`), and local absolute paths.
- **Internal group-meeting slides and paper PDFs**, which are not redistributed; the literature map links to the public papers instead.

---

## The seven-condition experiment at a glance

| Item | Value |
|---|---|
| Run | `frozen-test-resume-20261110-01` (final segment of an eight-segment lineage) |
| Dates | 2026-11-03 to 2026-11-10 (Asia/Shanghai); completed 2026-11-10 01:17 |
| Conditions | 4 direct (2B, 9B, 27B, DeepSeek) + 3 scaffolds (9B, 27B, DeepSeek) |
| Items | 3,705 per condition; 25,935 scored predictions |
| Student | Qwen3.5-2B BF16, frozen, temp 0, thinking false, 8,192 context, 4,096 max output |
| Builders | Qwen3.5-9B-AWQ (local), qwen3.5-27b (API), deepseek-flash (API) |
| Builder budget | up to 3 rounds, 1,800 s/round, 14,400 s total in the main protocol; 32K / 32K / 64K output respectively |
| Selection | Builder chooses a validated checkpoint; host does not re-select the highest score |
| Scoring | Strict, Content, Format; four-benchmark equal-weight macro |
| Statistics | paired item counts; 20,000 `source.group_id` cluster bootstrap, pointwise 95%, exploratory |
| Raw records | 21 model files hashed; 25,935 predictions audited; parent and owned services exited |

The seven conditions were selected in the 2026-11-02 195-item screen, frozen, and then evaluated once on the 3,705 items. No test feedback was returned to any Builder. The 2B self-builder had no valid candidate, so there is no eighth row.

---

## Earlier campaigns (why the final protocol looks like this)

| Date | Campaign | N | What changed / what was learned | Report |
|---|---|---|---:|---|
| 2026-10-09/10 | Data v3 + reproduction audit | 3,900 | Fixed 195/3,705 split; BigToM single-option conversion bug found and fixed; Hi-ToM Note restored. | [`data/QUALITY.md`](data/QUALITY.md) |
| 2026-10-10–15 | First five-condition loop | 3,705 | 2B/9B/DeepSeek direct + 9B/DeepSeek scaffolds; 768–2,048 output budgets; 9B gains did not hold up. | [`reports/2026-11-10-methods-and-literature-review.md`](reports/2026-11-10-methods-and-literature-review.md) |
| 2026-10-19 | Uniform 2,048-budget five groups | 3,705 | Established the paired scaffold-vs-Vanilla protocol and the no-Student-call accounting. | [`reports/2026-10-21-five-groups-4k.md`](reports/2026-10-21-five-groups-4k.md) |
| 2026-10-21/22 | Uniform 4K five groups | 3,705 | 2B 46.40, 9B 55.97, DeepSeek 64.54, 9B scaffold 50.34, DeepSeek scaffold 86.49 (Strict). Scaffolds were built under 2K and re-evaluated at 4K. | [`reports/2026-10-21-five-groups-4k.md`](reports/2026-10-21-five-groups-4k.md) |
| 2026-10-29 | 2B self-builder | 3,705 | All three rounds failed tool-call protection; Vanilla retained. | [`reports/2026-10-29-six-groups-4k.md`](reports/2026-10-29-six-groups-4k.md) |
| 2026-10-29 | Dataset-routing 4K rebuild | 3,705 | 9B 47.07, DeepSeek 86.02; 9B did not reproduce 50.34. Routing hint + 4K build changed two factors. | [`reports/2026-10-29-dataset-routing-4k.md`](reports/2026-10-29-dataset-routing-4k.md) |
| 2026-10-29–11-02 | 2×2 prompt ablation | 3,705 × 4 | Human-controlled recombination of frozen prompt texts; 15,795 calls. | [`reports/2026-11-02-prompt-ablation-2x2.md`](reports/2026-11-02-prompt-ablation-2x2.md) |
| 2026-11-02 | Eight-condition 195-item screen | 195 | Added 27B and paired rescue/harm feedback; seven valid rows, 2B self failed. | [`reports/2026-11-02-eight-condition-validation.md`](reports/2026-11-02-eight-condition-validation.md) |
| 2026-11-03–11-10 | **Frozen seven-condition test** | 3,705 × 7 | Canonical result; eight-segment resume lineage, 25,935 predictions. | [`reports/2026-11-10-frozen-seven-condition-test.md`](reports/2026-11-10-frozen-seven-condition-test.md) |

The full experiment index, including status and sources, is in [`experiments/registry.json`](experiments/registry.json).

---

## Follow-up work (documented, not shipped as code)

After the seven-condition test, the project moved to explicit method comparisons in a separate local GEPA working tree:

| Stage | Method | Data | Result | Caveat |
|---|---|---|---|---|
| Prompt space | GEPA official (3 seeds) | 146 train / 48 val / 3,705 dev | Pareto mean 47.45% | Seed baseline 46.75%; observed dev set |
| Prompt space | NPO control (3 seeds) | same | 48.00% | More Teacher/Student tokens; not equal-cost |
| Selection | GEPA instance-Pareto vs current_best | same | Pareto 47.45 vs current_best 46.89; −0.56 pp, positive 1/3 seeds | Descriptive, 3 seeds |
| Code space | GEPA-code (official library, one selected candidate) | 3,705 dev | 46.41% Content, 46.18% Strict | **No paired Vanilla baseline**; 670/3,705 output-limit hits; not an improvement claim |

This is why the repository stops before claiming a new method. The next step is not another leaderboard row: it is repeated independent Builder builds with a pre-declared variance estimate, then a new-story held-out set. See [`docs/11-followups.md`](docs/11-followups.md) and [`reports/2026-11-30-followup-roadmap.md`](reports/2026-11-30-followup-roadmap.md).

---

## Quickstart

### 1. Read-only inspection (no GPU, no API key)

```bash
python -m pip install pyyaml
python scripts/build_results.py      # regenerate compact result tables
python scripts/plot_results.py       # regenerate figures
python -m pytest -q tests            # model-free smoke tests
```

### 2. Rebuild the data

```bash
python prepare_data.py --download --output data/rebuilt-v3
# Compare data/rebuilt-v3/manifest.json with data/v3/manifest.json,
# then point config.yaml at the rebuilt directory only if the hashes match.
```

The script downloads pinned commits and verifies SHA-256. It refuses to overwrite an existing output directory.

### 3. Run a Builder experiment (GPU + model weights + API key)

```bash
cp .env.example .env    # add Deepseek_api_key / Qwen_api_key as needed
# Edit config.yaml: model paths, qwen_code path, ports, GPU reservation.
python run.py build --builder qwen --run-id qwen-01
python run.py evaluate --run qwen-01 --split hidden
python run.py report --runs qwen-01 --split hidden
```

The exact commands used by the project are in [`docs/07-reproduction.md`](docs/07-reproduction.md). A run needs a Linux host with an NVIDIA GPU (the project used a 15.55 GiB card and a 0.80–0.86 vLLM reservation), `vllm`, the Qwen Code CLI, `bwrap`, and the model weights. The 27B/DeepSeek conditions also need API access.

**Do not expect the public repository to reproduce the 3,705-item test scores out of the box:** the test labels are withheld, and the model service versions are date-stamped aliases. The validation split and the synthetic tests are runnable; the full test requires regenerating the split locally.

---

## What this repository does **not** claim

- **Not a blind test.** The 3,705 items were observed during development; the 195 validation items were used for Builder feedback and selection. Story groups overlap across the split.
- **Not a stability estimate.** Each Builder produced one independent build trajectory. Three candidate rounds are not three independent builds. There is no Builder-variance confidence interval.
- **Not a pure Student-capability result.** Scaffolds may answer directly. Every table reports the no-Student-call fraction; DeepSeek's 86.29% is mostly program logic.
- **Not a single-factor causal story** for the 2026-10-29 rebuild: the routing hint and the 4K build budget changed together.
- **Not a faithful reproduction of the AI4AI paper.** The data is a local adaptation, the author's exact options/seed are unknown, and the model/tool stack differs.
- **Not a completed method paper.** The follow-up GEPA/NPO/GEPA-code results are development evidence with single-candidate or three-seed scope, not a new-method claim.

The complete list is in [`docs/09-limitations.md`](docs/09-limitations.md).

---

## Provenance and integrity

The final test is an eight-segment lineage. Seven earlier segments failed, were interrupted by the user, or hit a budget/service boundary; the final segment inherited only verified complete predictions and added the missing 5,651. The report preserves the failed segments, the four in-flight requests, the one DeepSeek response body that was never saved, and the 11 candidate `IndexError` rows that were scored zero under the fixed denominator. No failed request was silently retried as a model zero.

Every published number was checked against the original per-item records: 25,935 predictions, unique response IDs, fixed denominators, original prompts, raw responses/usage, journals, original scores, and 21 local model-file hashes. The audit is summarized in [`provenance/experiment-integrity.md`](provenance/experiment-integrity.md). Raw runs are withheld but their local paths and sizes are listed in [`provenance/withheld-artifacts.md`](provenance/withheld-artifacts.md).

---

## Citation

If you use this repository, cite it as:

```bibtex
@misc{chen2026ai4aiscaffold,
  title  = {AI4AI Scaffold Lab: Test-Time Strong-to-Weak Capability Transfer on Theory-of-Mind Tasks},
  author = {Chen, Yihan},
  year   = {2026},
  url    = {https://github.com/Ansel-chen/ai4ai-scaffold}
}
```

See [`CITATION.cff`](CITATION.cff) for the machine-readable version.

## Contact

Yihan Chen (`Ansel-chen`), Sun Yat-sen University. Open an issue for questions about the protocol or the provenance of a number.

## License

No license has been declared yet. The code and reports are public for inspection and research discussion; please contact the author before reusing them. Third-party benchmark data remains under its upstream licenses; see [`data/upstream/sources.json`](data/upstream/sources.json).
