# GEPA 选择策略对照：Pareto 与 current_best

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

状态：261201、261202、261203 三个配对种子已完成。全部结果来自已观察开发数据；新故事留出尚未建立。

## 主结果

主要结果为每种子四基准等权 Content macro。故事组配对区间反映固定提示候选对开发故事的抽样不确定性，不包括独立搜索波动；三种子统计单独报告。

| Seed | Seed baseline Content | Pareto Content | current_best Content | current_best Strict | current_best Format | current_best - Pareto | 故事组配对 95% 区间 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 261201 | 46.747% | 45.665% | 46.827% | 46.827% | 100.000% | +1.16 pp | -0.42 to +2.78 pp |
| 261202 | 46.747% | 48.282% | 46.338% | 46.338% | 100.000% | -1.94 pp | -3.32 to -0.52 pp |
| 261203 | 46.747% | 48.399% | 47.493% | 47.493% | 99.934% | -0.91 pp | -2.26 to +0.43 pp |

| Seed | 与 Pareto 比较：救回 | 损害 | 净增正确 |
|---:|---:|---:|---:|
| 261201 | 311 | 267 | 44 |
| 261202 | 228 | 324 | -96 |
| 261203 | 231 | 248 | -17 |

三种子 Pareto 平均 Content 为 47.449%（范围 45.665–48.399%）；current_best 平均为 46.886%（范围 46.338–47.493%）。current_best 相对 Pareto 的平均配对差为 -0.56 个百分点（种子范围 -1.94 到 +1.16）；正向种子 1/3。这个小样本只用于描述方向和搜索波动。

## 固定 300 次优化评分点

| Seed | Selector | 候选 idx | 完整验证完成时评分数 | Validation Content |
|---:|---|---:|---:|---:|
| 261201 | Pareto | 1 | 102 | 45.833% |
| 261201 | current_best | 2 | 174 | 56.250% |
| 261202 | Pareto | 2 | 186 | 45.833% |
| 261202 | current_best | 1 | 117 | 52.083% |
| 261203 | Pareto | 1 | 108 | 52.083% |
| 261203 | current_best | 3 | 231 | 52.083% |

规则：在累计优化评分数不超过 300、且完成 48 题验证的候选中，选 Content 最高者，并列取较早候选。该 checkpoint 的验证分数用于成本曲线，不作为独立留出结果。

## 每基准 Content

| Seed | 基准 | Seed baseline | Pareto | current_best |
|---:|---|---:|---:|---:|
| 261201 | BigToM | 67.281% | 66.053% | 67.281% |
| 261201 | Hi-ToM | 45.088% | 38.596% | 41.491% |
| 261201 | MMToM-QA | 39.298% | 35.439% | 38.070% |
| 261201 | MuMA-ToM | 35.322% | 42.573% | 40.468% |
| 261202 | BigToM | 67.281% | 68.333% | 65.000% |
| 261202 | Hi-ToM | 45.088% | 43.860% | 38.421% |
| 261202 | MMToM-QA | 39.298% | 37.193% | 38.772% |
| 261202 | MuMA-ToM | 35.322% | 43.743% | 43.158% |
| 261203 | BigToM | 67.281% | 65.702% | 70.526% |
| 261203 | Hi-ToM | 45.088% | 41.754% | 37.456% |
| 261203 | MMToM-QA | 39.298% | 43.333% | 38.947% |
| 261203 | MuMA-ToM | 35.322% | 42.807% | 43.041% |

## 实际搜索开销

| Seed | Selector | Student 优化评分 | Student tokens | Student 触顶 | Teacher 请求 | Teacher tokens | Teacher 触顶 |
|---:|---|---:|---:|---:|---:|---:|---:|
| 261201 | Pareto | 540 | 576,462 | 5 | 16 | 109,949 | 0 |
| 261201 | current_best | 402 | 433,183 | 2 | 18 | 117,683 | 0 |
| 261202 | Pareto | 456 | 400,853 | 1 | 20 | 119,530 | 0 |
| 261202 | current_best | 498 | 659,146 | 0 | 18 | 139,528 | 0 |
| 261203 | Pareto | 354 | 325,714 | 2 | 18 | 112,071 | 0 |
| 261203 | current_best | 447 | 431,312 | 0 | 17 | 109,780 | 0 |

## 解释边界

- 三种子使用同一冻结数据、评分器、Qwen3.5-2B Student、返回 model ID 为 qwen3.5-27b 的 Teacher profile、起始提示、反馈批大小、接受规则和预算；实际用量按各 run 原样报告。
- Strict macro 与 Content macro 在所有条件中相同；current_best Format macro 按种子为 261201: 100.000%, 261202: 100.000%, 261203: 99.934%。Format 差异没有形成额外 Content 收益。
- Student 输出上限为每次 4096 tokens；表中触顶请求仍保留在固定分母，逐题原始响应可查。Teacher 输出触顶次数均为零。
- Pareto runs 在 2026-11-12 与 2026-11-26 完成，current_best runs 在 2026-11-30 完成。远端返回 model ID 相同，但服务端权重修订号无法冻结，时间差仍是比较限制。
- 3705 开发题和 195 原验证池都已被项目观察，不能称盲测，也不能据此做新故事泛化声明。
- Content 结果按原始模型回复复算；格式统计单独报告，没有将格式收益计入推理提升。

原始调用审计见 offline-audit.json；每个 run 的 manifest、raw request/response、usage、候选与逐题记录保留在对应 runs 目录。此报告的逐种子完整数字与区间见本文件旁的 JSON。
