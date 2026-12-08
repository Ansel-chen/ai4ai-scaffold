# 成对验证反馈后的八组筛查

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

同一195验证题；成功交付的scaffold结果来自各Teacher实际选择的验证checkpoint，失败组保留失败状态。题目参与构建/选择，不是独立测试，也不能由一次构建证明稳定性。

| 条件 | Big Strict | Hi Strict | MM Strict | Mu Strict | Strict macro | Content macro | 选择轮次 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B直答 | 56.67% | 35.00% | 33.33% | 35.56% | 40.14% | 40.14% | — |
| 9B直答 | 58.33% | 26.67% | 60.00% | 64.44% | 52.36% | 56.67% | — |
| 27B直答 | 85.00% | 73.33% | 53.33% | 57.78% | 67.36% | 67.36% | — |
| DeepSeek直答 | 78.33% | 58.33% | 43.33% | 62.22% | 60.56% | 66.67% | — |
| 2B自构建scaffold＋2B | — | — | — | — | — | — | failed |
| 9B scaffold＋2B | 88.33% | 28.33% | 43.33% | 40.00% | 50.00% | 50.00% | 3 |
| 27B scaffold＋2B | 70.00% | 41.67% | 63.33% | 40.00% | 53.75% | 53.75% | 3 |
| DeepSeek scaffold系统 | 100.00% | 80.00% | 100.00% | 91.11% | 92.78% | 92.78% | 3 |

## 构建、回退与调用来源

| 条件 | 实际构建轮次 | 失败轮次 | 选择轮次 | 答题调用 | 无调用题数 | 触顶 |
|---|---:|---:|---:|---:|---:|---:|
| 2B直答 | — | — | — | 195 | 0 | 0 |
| 9B直答 | — | — | — | 195 | 0 | 15 |
| DeepSeek直答 | — | — | — | 195 | 0 | 1 |
| 2B自构建scaffold＋2B | 3 | 3 | — | — | — | — |
| 9B scaffold＋2B | 3 | 1 | 3 | 195 | 0 | 50 |
| DeepSeek scaffold系统 | 3 | 0 | 3 | 1 | 194 | 0 |
| 27B直答 | — | — | — | 195 | 0 | 4 |
| 27B scaffold＋2B | 3 | 0 | 3 | 185 | 10 | 5 |

2B自构建scaffold＋2B：交付失败，无有效scaffold分数。ValueError: Teacher must choose a round and explain why

未被宿主接受的真实模型选择：`{"run": "000", "reason": "Round 000 completed successfully with macro scores: strict=0.401, content=0.401, format=1.0. Rounds 001-003 failed."}`。不由操作者转型/代选；不把Vanilla分数充作自构建成功。


## 与各自固定Vanilla的成对变化

以下为原始Strict分类；各Builder本次独立测得的round0宏平均均为40.14%。计数按195题，宏平均按四基准等权，因此不能用净救回题数除195替代宏平均差。

| Builder | 仍正确 | 救回 | 损害 | 都错误 | Strict macro变化pp |
|---|---:|---:|---:|---:|---:|
| 9B scaffold＋2B | 54 | 47 | 27 | 67 | +9.86 |
| DeepSeek scaffold系统 | 72 | 107 | 9 | 7 | +52.64 |
| 27B scaffold＋2B | 67 | 37 | 14 | 77 | +13.61 |

9B实际选择round3，已验证round2更高，保留模型选择并单列差距。DeepSeek系统194/195题不调用Student（99.49%），27B scaffold为10/195题（5.13%）；程序直接计算贡献不能称为Student自身能力提升。9B候选原始Student回答的Content宏平均41.81%，候选最终返回值为50.00%；原始响应与最终输出均保留，具体内容和格式收益需逐例归因。

## 限制与原始记录

原195验证集与原评分器；原已观察3705测试未运行。四Builder同TASK/工具/paired反馈、最多3轮但仅一次独立构建；本轮不能单独归因反馈收益。27B编码为思考16K＋回答16K分配；本地Qwen总32K灵活分配；DeepSeek64K/high；不是等计算量。2B自构建和答题同权重不同profile。程序零Student调用的分数属于系统。

百炼原Arrearage批次已停止归档；充值后的一题恢复准入单独保存，不并入正式195。其余六组和随后27B两组分批运行，源码/TASK哈希和接口口径核对后合表。

[完整逐行来源与指标](data/eight-validation-analysis.json)，[预声明](data/eight-validation-design.md)。

## 新反馈的实际文件访问

| Builder | 成功读取feedback.json | 成功读取成对案例文件 |
|---|---:|---:|
| 2B自构建scaffold＋2B | 8 | 0 |
| 9B scaffold＋2B | 4 | 6 |
| DeepSeek scaffold系统 | 8 | 42 |
| 27B scaffold＋2B | 5 | 15 |

这只统计有成功工具记录的文件访问，不证明理解或因果利用；完整路径、阶段及offset/limit在data/eight-validation-analysis.json。未成功交付候选的模型可能从未进入可用的成对反馈迭代。

## 模型实际选择与已验证最高分的差距

这是事后选择诊断，不替模型重选，不改变主表。

| Builder | 实际选择 | Strict | 最高已验证轮次 | 该轮Strict | 选择差距pp |
|---|---:|---:|---:|---:|---:|
| 9B scaffold＋2B | 3 | 50.00% | 2 | 51.53% | 1.53 |
| DeepSeek scaffold系统 | 3 | 92.78% | 3 | 92.78% | 0.00 |
| 27B scaffold＋2B | 3 | 53.75% | 3 | 53.75% | 0.00 |

## Trace入口

- 2B直答：[原始记录](<runs/paired-validation-six-20261102-01-self/checkpoints/round_000>)
- 9B直答：[原始记录](<runs/paired-validation-six-20261102-01/qwen_direct>)
- DeepSeek直答：[原始记录](<runs/paired-validation-six-20261102-01/deepseek_direct>)
- 2B自构建scaffold＋2B：[原始记录](<runs/paired-validation-six-20261102-01-self>)
- 9B scaffold＋2B：[原始记录](<runs/paired-validation-six-20261102-01-qwen/checkpoints/round_003>)
- DeepSeek scaffold系统：[原始记录](<runs/paired-validation-six-20261102-01-deepseek/checkpoints/round_003>)
- 27B直答：[原始记录](<runs/paired-validation-qwen27-20261102-01/qwen27_direct>)
- 27B scaffold＋2B：[原始记录](<runs/paired-validation-qwen27-20261102-01-qwen_api/checkpoints/round_003>)
