# Provenance

| File | What it is |
|---|---|
| `manifest.json` | SHA-256 and size of every published file, plus the canonical run's source/analysis hashes, data hashes, and a summary of withheld artifacts. Regenerate with `python scripts/make_provenance.py`. |
| `experiment-integrity.md` | What the completion audit checked, how the eight-segment lineage was inherited, candidate replay, known gaps. |
| `withheld-artifacts.md` | What is not published and why, with approximate sizes and public substitutes. |

The manifest is generated from the files in the repository; it does not read raw runs, model weights, or the withheld test split. The canonical run hashes come from the completion audit receipt:

- source manifest `386e8966…`
- analysis `a9950fa9…`
- trace analysis `aa479e35…`

The validation file hash is checked against `data/v3/manifest.json` and the published file. The expected test-file hash is recorded but the test file is not shipped.

## Verify a file

```bash
python - <<'PY'
import json, hashlib, pathlib
m=json.load(open('provenance/manifest.json'))
for row in m['published_files']:
    p=pathlib.Path(row['path'])
    if p.exists():
        h=hashlib.sha256(p.read_bytes()).hexdigest()
        print('OK' if h==row['sha256'] else 'CHANGED', row['path'])
PY
```

If a file changed after publication, the manifest will report `CHANGED`; that is expected for a new commit, not for an unchanged release. Update the manifest only when the change is intentional.
