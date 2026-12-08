# Data

This directory contains the **validation split** and provenance, not the full 3,705-item test labels.

## What is here

| Path | Contents |
|---|---|
| `v3/validation.jsonl` | 195 validation items with labels. Builders see these inputs and real feedback; the split is used for checkpoint selection. |
| `v3/bigtom_goal_review.jsonl` | Provenance for the 400 BigToM goal items: per-story candidates and aware/unaware mappings. |
| `v3/manifest.json` | Version, upstream commits, split rule, counts, file hashes (including the withheld test file hash). |
| `upstream/sources.json` | Pinned source URLs/commits/SHA-256. |
| `upstream/bigtom/LICENSE` | BigToM MIT license. |
| `QUALITY.md` | The original data audit note (Chinese). |

## What is not here

`v3/hidden.jsonl` — the full 3,705-item development test. It is intentionally withheld so this public repository is not an answer key for an already-used development test. The manifest stores its expected SHA-256. A small number of illustrative cases appear in the reports; they are not the full label set.

## Rebuild

```bash
python prepare_data.py --download --output data/rebuilt-v3
```

The script downloads the pinned sources, verifies hashes, builds the four benchmarks, applies the fixed 5% split, and writes a manifest. Compare with `v3/manifest.json` before using a rebuild as the same data. Do not commit the rebuilt test file.

## Split

`random.Random(260812307).sample`, 5% per benchmark, sorted. Validation/test IDs do not overlap; exact normalized inputs do not overlap. Same-story source groups do cross the split (BigToM 52, Hi-ToM 52, MMToM-QA 26, MuMA-ToM 40). The test is an observed development set, not a new-story held-out set.

See [`../docs/08-data.md`](../docs/08-data.md) for construction choices, label caveats, and licensing.
