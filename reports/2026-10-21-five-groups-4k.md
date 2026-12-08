# AI4AI五组完整成绩：输出预算4096

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

所有五组均完成3705题。答题temperature0/thinking false；Builder9B32768/DeepSeek65536与原thinking配置单列。两组直答补测已逐题审计。

## 宏平均

| 条件 | N | Strict宏平均 | Content宏平均 | Format宏平均 | 触顶 |
|---|---:|---:|---:|---:|---:|
| 2B直接答题 | 3705 | 46.40% | 46.40% | 100.00% | 0 |
| 9B直接答题 | 3705 | 55.97% | 60.98% | 85.88% | 205 |
| DeepSeek直接答题 | 3705 | 64.54% | 68.53% | 93.82% | 2 |
| 9B scafflod（2B student） | 3705 | 50.34% | 50.42% | 92.98% | 346 |
| DeepSeek scaffold（2B student） | 3705 | 86.49% | 86.49% | 100.00% | 0 |

## 四基准Strict

| 条件 | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | 宏平均 |
|---|---:|---:|---:|---:|---:|
| 2B直接答题 | 66.49% | 45.18% | 40.00% | 33.92% | 46.40% |
| 9B直接答题 | 60.70% | 42.02% | 52.28% | 68.89% | 55.97% |
| DeepSeek直接答题 | 83.51% | 62.54% | 44.04% | 68.07% | 64.54% |
| 9B scafflod（2B student） | 75.53% | 37.46% | 48.95% | 39.42% | 50.34% |
| DeepSeek scaffold（2B student） | 84.82% | 79.56% | 90.00% | 91.58% | 86.49% |

## 新DeepSeek4K直答详细结果

| 基准 | N | Strict | Content | Format | 触顶 |
|---|---:|---:|---:|---:|---:|
| BigToM | 1140 | 83.51% | 83.77% | 99.65% | 0 |
| Hi-ToM | 1140 | 62.54% | 75.09% | 83.07% | 2 |
| MMToM-QA | 570 | 44.04% | 46.49% | 93.86% | 0 |
| MuMA-ToM | 855 | 68.07% | 68.77% | 98.71% | 0 |

## 历史参考（与4K主表分开）

| 条件 | 实际输出预算 | Strict宏平均 |
|---|---:|---:|
| 9B直接答题 | 8192 | 57.88% |
| DeepSeek直接答题 | 2048 | 64.60% |

旧9B2048直答在pilot失败，全量依旧缺失。

## 来源与限制

- All five rows use4096 output and the same3705 development questions; macro is the unweighted average over four benchmarks.
- Both newly measured direct groups use original Vanilla,temperature0,thinking false,no scaffold/2B/coding Agent.
- Old9B8K andDeepSeek2K are retained under historical_reference_rows; old9B2K failure stays missing.
- Scaffolds are frozen selected sources built under original2K validation;4K reevaluation is a fixed-source configuration diagnostic, not fresh Builder replication.
- DeepSeek scaffold3394/3705 answers use no Student;311 Student calls; this is system performance, not Student-only capability.
- Student service context8192,9B context131072,DeepSeek context1048576; equal output caps do not mean equal total compute.
- Existing development set, not blind. Provider alias metadata is dated and saved, not proof of identical remote weights across historical dates.

原始summary路径、SHA256、精确数值和audit路径见同名JSON。两直答predictions与逐题journal完全一致，IDs/分母/每基准指标/预算/模式/usage/源快照均核对；均无API错误/模式误开/usage缺失。

本次报告未修改原始预测、模型候选或数据，未Git提交。
