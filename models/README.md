# Models

Model weights are **not** included (about 13 GB). Put the local weights here or change `config.yaml` to point at an existing cache:

```
models/
  student/    # Qwen/Qwen3.5-2B BF16
  teacher/    # Qwen/Qwen3.5-9B-AWQ
```

`config.yaml` in the public repo uses these relative paths. The project reused weights from a shared local cache; it did not copy them into the run directory.

The 27B and DeepSeek conditions use API endpoints, not local weights. API keys come from `.env` or the environment; never commit them.

The model service is started by `models.py` through `python -m vllm.entrypoints.openai.api_server`. Check the `vllm` version and the model ID before trusting a reused service. The project's final test used a 15.55 GiB GPU and a 0.80 Student reservation after an explicit memory-pressure decision; the frozen config kept 0.85. See [`../docs/03-protocol.md`](../docs/03-protocol.md) and [`../docs/07-reproduction.md`](../docs/07-reproduction.md).
