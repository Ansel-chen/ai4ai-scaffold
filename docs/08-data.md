# Data

The project uses a local four-benchmark multiple-choice dataset called **`tom-data-v3-ai4ai-1200`**. It is built from public upstream sources at pinned commits, with the official BigToM generator executed unchanged and a fixed local 5% validation split.

This is a local adaptation for the AI4AI-style experiment. It is **not** the authors' exact data file, option set, or seed.

## Counts

| Benchmark | Total | Validation | Development test | Source |
|---|---:|---:|---:|---|
| BigToM | 1,200 | 60 | 1,140 | `cicl-stanford/procedural-evals-tom` @ `5ed88e3` |
| Hi-ToM | 1,200 | 60 | 1,140 | `ying-hui-he/Hi-ToM_dataset` @ `4279d3f` |
| MMToM-QA | 600 | 30 | 570 | `chuanyangjin/MMToM-QA` @ `9db1ffd` |
| MuMA-ToM | 900 | 45 | 855 | `SCAI-JHU/MuMA-ToM` @ `a62569a` |
| **Total** | **3,900** | **195** | **3,705** | |

The exact commits, URLs, and SHA-256 are in [`../data/upstream/sources.json`](../data/upstream/sources.json) and [`../data/v3/manifest.json`](../data/v3/manifest.json).

## How the split works

`random.Random(260812307).sample` within each benchmark, 5% per benchmark, sorted output. Validation and test item IDs do not overlap, and no exact normalized input appears on both sides. The same **story/source group** can cross the split; the counts are:

| Benchmark | Cross-split source groups |
|---|---:|
| BigToM | 52 |
| Hi-ToM | 52 |
| MMToM-QA | 26 |
| MuMA-ToM | 40 |

This is why the project does not call the test set "new-story generalization". A test item can share a story template with a validation item. The split is fixed for comparability, not for independence.

## Construction choices

### BigToM

- The official generator is run unchanged; four forward CSVs are used: belief/action × true/false belief.
- 800 belief/action items come directly from those CSVs.
- 400 goal items use the original Desire Question and the aware/unaware label. The official generator does not emit goal items. Three cases:
  - 107 stories have two different official answers → use them directly (214 items).
  - 61 stories have equal answers but the question asks X-or-Y → extract the two original text candidates (122 items).
  - 32 stories have equal answers and a yes/no question → Yes/No (64 items).
- `bigtom_goal_review.jsonl` records the per-story candidates and mappings; `source.original_gold_text` preserves the pre-conversion official answer.
- The initial belief sentence is preserved. The author's exact implementation of this choice is unknown.
- Options are permuted with a fixed seed and the gold index is updated. No model generates stories or labels.
- The earlier v2 bug that produced 186/1,200 single-option items was fixed; v3 has zero single-option BigToM items.

### Hi-ToM

- The official Note (observation, communication, trust assumptions) is restored.
- The official CoT prompt is replaced by the project's single-answer contract; this is a deliberate adaptation, not a replication of both official prompting conditions.
- Known label conflicts in the source are preserved (not silently edited); the frozen gold is used for scoring. This is a data limitation, not a claim that the labels are all correct.

### MMToM-QA

- The text questions and labels are used as text-only items. This is **not** the original multimodal setting; images are not used.
- One normalized duplicate input remains, with no label conflict. It is retained rather than silently deduplicated.

### MuMA-ToM

- Questions/labels are associated with their episode texts strictly; no cross-episode text mixing.
- The project uses the released question/label fields, not a newly generated label.

## What is published, what is withheld

**Published:**

- `data/v3/validation.jsonl` — 195 items with labels. These are the items Builders see and use for selection.
- `data/v3/manifest.json` — version, sources, split rule, counts, file hashes (including the test file hash).
- `data/v3/bigtom_goal_review.jsonl` — goal construction provenance.
- `data/QUALITY.md` — the original data audit note.
- `data/upstream/sources.json` — pinned URLs, commits, SHA-256.
- `data/upstream/bigtom/LICENSE` — the upstream BigToM MIT license.

**Withheld:**

- `data/v3/hidden.jsonl` — the 3,705 development-test labels. Withholding prevents the public repository from becoming an answer key for an already-used development test. The manifest still records the expected SHA-256, and `prepare_data.py --download` can rebuild it locally.
- Raw per-item predictions/traces — in the private run store; summarized in `provenance/`.

If you rebuild the data, compare the manifest and per-file hashes before using it. Do not commit your rebuilt `hidden.jsonl`.

## Reproducing the data

```bash
python prepare_data.py --download --output data/rebuilt-v3
```

The script:

1. downloads only missing files from the pinned URLs;
2. verifies SHA-256 for every source;
3. runs the official BigToM `generate_conditions.py`;
4. builds goal items with the recorded text alignment;
5. builds the four benchmark files;
6. applies the fixed validation sample;
7. writes `manifest.json` and checks counts, option cardinality, duplicate/empty options, ID uniqueness, label/source consistency, six BigToM classes × 200, and split overlap;
8. refuses to overwrite an existing output directory.

It does not call a model, change `config.yaml`, or start a service. The expected result is byte-identical to `data/v3` if the same inputs and code are used. Any difference is a data-version change, not a silent refresh.

## Licensing and attribution

The upstream benchmarks have their own licenses/terms. The repository includes the BigToM MIT license file and links the other sources; it does not redistribute their full corpora beyond the 195 validation items and derived metadata. If you reuse the data, cite the original benchmark papers and follow their terms. The AI4AI paper and the local adaptation are separate: this repository is not an official release of the benchmark authors.

## Known limitations

- The author's exact option representation, initial-belief setting, seed, and whether their reported results include the validation items are unknown.
- BigToM goal candidates are a local adaptation; the text alignment is checked but is not a general semantic proof.
- Hi-ToM labels have known conflicts; the project uses the frozen gold and does not adjudicate them.
- MMToM-QA is text-only here, not multimodal.
- The test set is an observed development set, not a blind held-out set.
- The 195 validation items are used for Builder feedback and checkpoint selection; they are not an independent test either.

See [`../data/QUALITY.md`](../data/QUALITY.md) for the original audit tables and [`09-limitations.md`](09-limitations.md) for how these limitations affect claims.
