# AI4AI六组描述性结果：4096答题预算

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

新增2B self Builder：3轮候选均因CLI工具调用保护失败，由2B真实选择round0固定Vanilla。没有通过验证的自写scaffold。不得归因为自构建成功。

| 条件 | Strict宏平均 |
|---|---:|
| 2B直接答题 | 46.40% |
| 9B直接答题 | 55.97% |
| DeepSeek直接答题 | 64.54% |
| 9B scafflod（2B student） | 50.34% |
| DeepSeek scaffold（2B student） | 86.49% |
| 2B self Builder（保留Vanilla） | 46.43% |

新组同批Vanilla与保留的Vanilla均46.43%，差值0。新组两条件各3705题/3705次Student调用，触顶0，API/mode/usage与来源已逐题核对，模型服务退出。
旧2B主表46.40%与新组46.43%为不同批次实测，旧结果不覆盖。新组4K验证构建，与旧2K选代码后4K重评的流程差异保留。原Hi-ToM标签问题未改变。
完成审计：runs/self-scaffold-20261029-01/completion-audit.json；原始评估：runs/self-scaffold-20261029-01/evaluation/hidden-20261029T030359067387Z
