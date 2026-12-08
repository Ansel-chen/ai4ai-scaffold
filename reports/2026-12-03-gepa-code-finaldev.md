# GEPA-code final-development 评测结果

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

- Run：`gepa-code-qwen27-s261201-finaldev-resume4-20261203`（状态 `completed`）
- 候选源码 SHA-256：`f59bb28a065287cc56613313953676f839ad68efb7de14987b6720496329fe59`
- 数据范围：固定 final-development pool，共 3705 题；这是已知开发集，不是盲测集。
- 学生模型：`Qwen/Qwen3.5-2B`；每题一次调用，温度 0、max_tokens 4096；无 Reflector 调用。

## 核心结果

| 数据集 | n | Content 正确 | Strict 正确 | 格式合规 | 答案可追溯 | 输出截断 |
|---|---:|---:|---:|---:|---:|---:|
| BigToM | 1140 | 785 (68.86%) | 785 (68.86%) | 1131 (99.21%) | 1132 (99.30%) | 7 (0.61%) |
| Hi-ToM | 1140 | 398 (34.91%) | 394 (34.56%) | 749 (65.70%) | 761 (66.75%) | 352 (30.88%) |
| MMToM-QA | 570 | 246 (43.16%) | 246 (43.16%) | 522 (91.58%) | 523 (91.75%) | 49 (8.60%) |
| MuMA-ToM | 855 | 331 (38.71%) | 326 (38.13%) | 590 (69.01%) | 613 (71.70%) | 262 (30.64%) |

- 四数据集宏平均 Content：**46.41%**；Strict：**46.18%**；格式合规：**81.37%**；答案可追溯：**82.38%**。
- 按全部题目加权的 Content 正确率：**47.50%**（1760/3705）；Strict：**47.26%**（1751/3705）。
- Student 请求 3705 次：3702 条完整响应，3 条中断请求保留为 0 分；每题均记录一次请求，无额外调用。输出达到/触发 4096 token 上限的响应共 670 条（18.08%）。

## 结果解读

- Content 比 Strict 多 9 个正确样本（1760 对 1751，约 +0.24% 的题目级加成），格式归一化带来的净提升较小。
- 输出截断样本中 Content 正确为 9/670（1.34%）；未截断的完整响应为 1751/3032（57.75%）。这是强关联的描述性结果，不能单独解释为截断的因果效应；截断高度集中在 Hi-ToM 与 MuMA-ToM。
- 本轮测的是一个 GEPA-code 选择出的候选，没有同一 3705 题上的 Vanilla 配对基线，因此不能据此声称相对 Vanilla 的提升。候选在 48 题验证集上被选出；这里是开发集结果，不能当作独立泛化估计。
- 当前可检验的优化假设：在 Student、调用次数和数据完全固定的条件下，缩短推理提示并要求尽早输出明确选项，可能降低截断率；应先在固定验证集做配对比较，再用新的盲测集做最终报告。该假设需要后续实验检验。

## 恢复链与审计

| Run | 状态 | 本 run Student 记录数 |
|---|---|---:|
| `gepa-code-qwen27-s261201-finaldev-resume4-20261203` | `completed` | 420 |
| `gepa-code-qwen27-s261201-finaldev-resume3-20261202` | `interrupted_by_user` | 262 |
| `gepa-code-qwen27-s261201-finaldev-resume2-20261202` | `interrupted_by_runtime` | 1176 |
| `gepa-code-qwen27-s261201-finaldev-20261201` | `interrupted_by_user` | 1847 |

- 最终账本含 3705 个唯一题目，题目集合与冻结 final-development 数据逐项一致；预测文件有 3705 条且题目顺序一致。
- 3702 条已完成调用的原始 Student 回答都能与原始 API 调用记录逐条对应；全部 3705 个调用记录路径存在。
- 3 条失败调用分别来自首轮用户暂停、resume2 运行时中断、resume3 用户暂停，均按 0 分保留且未重试。注意：sequence 3023 的合成零分行说明文字写“用户暂停”，但来源 run-level 状态是 `interrupted_by_runtime`；本报告按 run-level 状态说明来源。
- 宏平均和逐数据集指标已用冻结评分器重新计算，与 `summary.json` 一致；候选源码 SHA-256 与记录哈希一致。

详细机器可读审计：`finaldev-chain-audit.json`。原始 `evaluation.journal.jsonl`、预测文件、调用记录均保留。
