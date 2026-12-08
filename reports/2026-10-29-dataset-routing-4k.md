# 数据集差异提示＋4K重新构建：三组实验完成报告

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

2026-10-29 · 原195题验证与3705题开发测试 · 三组顺序运行约1小时31分27秒（北京时间11:34—13:05）

## 结果摘要

9B 生成了按数据集分支的 scaffold，测试 Strict 宏平均47.07%，相对同批 Vanilla +0.64个百分点。DeepSeek 生成的代码系统为86.02%，相对同批 Vanilla +39.59个百分点，但90.31%的题没有调用 Student。2B 的三轮候选都被 CLI 工具保护终止，由真实2B选择固定 Vanilla；没有成功验证的2B自写 scaffold。来源：[1][2][3]。

本批没有复现历史9B scaffold在BigToM上的75.53%成绩，旧/新宏平均分别50.34%/47.07%。这批同时改变了路由提示和验证构建预算，且只有各一条构建学习史，不能把成绩变化单独归因于某个改动。来源：[1][4]。

## 测试 Strict 分数

四基准等权平均；各基准题数依次1140、1140、570、855。每组另跑同批 Vanilla 3705题；不是将旧直答成绩拼入新配对。Strict 指最终输出最后一条非空行为合法 ANSWER 字母且正确，前面可以有解释，不等同整条回复只有一行。来源：[1][2][3]。

| 条件 | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | 宏平均 | 对同批 Vanilla |
|---|---:|---:|---:|---:|---:|---:|
| 同批 2B Vanilla | 66.49% | 45.79% | 39.30% | 34.15% | 46.43% | — |
| 9B scaffold + 2B | 64.82% | 40.35% | 48.25% | 34.85% | 47.07% | +0.64 pp |
| DeepSeek scaffold 系统 | 83.25% | 81.49% | 91.05% | 88.30% | 86.02% | +39.59 pp |
| 2B self Builder（保留 Vanilla） | 67.46% | 45.09% | 40.00% | 34.04% | 46.64% | +0.21 pp（不归因自构建） |

三组同批 Vanilla 的宏平均恰为46.43%，逐项分数相同；原五组报告的历史2B直答是46.40%，保留原值。

## Content 与格式收益

Content 允许从明确答案表达中提取选项。与Strict采用同一完整分母；不能把对含糊输出的解析视为推理能力提高。来源：[1]。

| 条件 | BigToM Content | Hi-ToM Content | MMToM-QA Content | MuMA-ToM Content | Content 宏平均 | Content − Strict |
|---|---:|---:|---:|---:|---:|---:|
| 9B scaffold + 2B | 64.91% | 44.04% | 48.95% | 34.85% | 48.19% | 1.12 pp |
| DeepSeek scaffold 系统 | 83.25% | 81.49% | 91.05% | 88.30% | 86.02% | 0.00 pp |
| 2B self Builder（保留 Vanilla） | 67.46% | 45.09% | 40.00% | 34.04% | 46.64% | 0.00 pp |

9B最终输出仍有格式损失，尤其Hi-ToM：Strict40.35%，Content44.04%。9B原始Student回答的Strict宏平均10.62%，经scaffold处理为47.07%；原始与最终Content宏平均均48.19%，说明这一步主要规范化明确答案，不能当作内容增益。DeepSeek大量直接计算，原始Student子集分数不能与3705题系统分数直接比较。

## 验证集与测试集

表内为Builder实际选择的checkpoint；验证集各基准60、60、30、45题。全部测试在冻结选择后运行，没有测试反馈回流本次Builder。来源：[1][2][3]。

| 条件 / 阶段 | BigToM Strict | Hi-ToM Strict | MMToM-QA Strict | MuMA-ToM Strict | 宏平均 |
|---|---:|---:|---:|---:|---:|
| 9B scaffold + 2B / 验证 | 60.00% | 41.67% | 40.00% | 42.22% | 45.97% |
| 9B scaffold + 2B / 测试 | 64.82% | 40.35% | 48.25% | 34.85% | 47.07% |
| DeepSeek scaffold 系统 / 验证 | 93.33% | 80.00% | 100.00% | 95.56% | 92.22% |
| DeepSeek scaffold 系统 / 测试 | 83.25% | 81.49% | 91.05% | 88.30% | 86.02% |
| 2B self Builder（保留 Vanilla） / 验证 | 56.67% | 35.00% | 33.33% | 35.56% | 40.14% |
| 2B self Builder（保留 Vanilla） / 测试 | 67.46% | 45.09% | 40.00% | 34.04% | 46.64% |

9B 验证45.97%→测试47.07%；DeepSeek 92.22%→86.02%，相差−6.20个百分点。该差距提示验证选择乐观或样本分布差异，不能单靠差值证明过拟合；验证样本较小，同故事跨划分，且开发测试集历史成绩已经被观察。2B保留Vanilla的40.14%→46.64%不涉及有效自写候选选择。

### 原始构建轨迹

| Builder | round0 | round1 | round2 | round3 | 模型实际选择 |
|---|---:|---:|---:|---:|---|
| 9B scaffold + 2B | 40.14% | 43.47% | 42.08% | 45.97% | round3 |
| DeepSeek scaffold 系统 | 40.14% | 81.39% | 92.22% | 92.08% | round2 |
| 2B self Builder（保留 Vanilla） | 40.14% | 失败，未完成验证 | 失败，未完成验证 | 失败，未完成验证 | round0 |

2B round1/3 是相同工具与参数重复保护，round2 是单轮工具调用上限保护；不是输出tokens触顶。没有由Codex修复候选、代写解法或替模型选择最高分。来源：[3]。

## Student调用、触顶和来源

| 条件 | Student调用数 | 未调用Student题数 | 未调用比例 | 测试输出触顶 | 选定代码来源 |
|---|---:|---:|---:|---:|---|
| 9B scaffold + 2B | 3705 | 0 | 0.00% | 2 | 真实Builder round3 |
| DeepSeek scaffold 系统 | 359 | 3346 | 90.31% | 0 | 真实Builder round2 |
| 2B self Builder（保留 Vanilla） | 3705 | 0 | 0.00% | 0 | 固定Vanilla demo |

9B round1验证曾发生36次4096输出触顶；round2、round3验证无触顶，最终测试2次，均在Hi-ToM。DeepSeek与2B没有输出触顶。触顶记录保存，不能由触顶数推断死循环。来源：[1]。

9B选定代码确实包含Hi-ToM、MuMA-ToM、MMToM-QA与BigToM默认分支；因此本批不能解释为“9B仍未想到路由”。但分支是模型自己提出的具体提示，路由存在不保证策略正确。其MMToM-QA的570题中565题最终预测A、5题无法严格解析，属于明显答案偏置的观察；未据测试结果修改候选。来源：[1][2]。

DeepSeek选定代码含分数据集解析/计算器和Student回退；Hi-ToM全部1140题由代码直接返回，其余三基准也大多不调用Student。86.02%是代码＋可选Student的系统成绩。来源：[1][2]。

## 2B保留Vanilla为什么不完全等分

离线逐项核对3705个prompt及请求构造，全部相同：相同权重、temp0、4096输出、8192上下文、thinking false。两次推理有50题答案不同：23题由错到对、17题由对到错，其余10题在错误选项之间变化；总正确数净增6，但四基准等权宏平均增加0.21个百分点。没有候选方法变化，不能称为自构建收益。数值/并发/批处理层面的具体原因尚未定位，本轮没有额外重跑。来源：[3]。

| 基准 | 两批答案不同 | 错→对 | 对→错 |
|---|---:|---:|---:|
| BigToM | 11 | 11 | 0 |
| Hi-ToM | 21 | 2 | 10 |
| MMToM-QA | 10 | 7 | 3 |
| MuMA-ToM | 8 | 3 | 4 |

## 与历史冻结4K成绩的描述性对比

| 条件 | 历史：2K验证选代码后4K重评 | 本次：新提示＋4K构建 | 宏平均差 |
|---|---:|---:|---:|
| 9B scaffold + 2B | 50.34% | 47.07% | -3.27 pp |
| DeepSeek scaffold 系统 | 86.49% | 86.02% | -0.47 pp |

这两组都没有超过自身旧版本。它说明这次重新构建没有带来稳定可见的整体提升，不能推出“路由提示无效”、更不能推出“4K构建有害”。单次采样、选择轨迹、提示与预算变化都未拆开控制。旧五组/六组原文件保留。来源：[4]。

## 执行、用量与审计范围

三组各完成一次独立构建、模型选择和两组完整3705题配对评估，共22230条测试预测记录；9B/DeepSeek各有round0—3四个195题验证checkpoint，2B只有round0完成验证，失败轮次未伪造为195题零分。按原预算保存失败、触顶与所有实际轨迹。来源：[1]。

DeepSeek构建前只读余额¥17.24，完成后¥15.59，观测下降¥1.65。该值是账户余额差，不是供应商逐请求结算账单；本地模型不产生DeepSeek调用费用。

| Builder | CLI回报输入tokens（含缓存） | 输出tokens | thoughts字段tokens |
|---|---:|---:|---:|
| 9B scaffold + 2B | 544,124 | 6,678 | 577 |
| DeepSeek scaffold 系统 | 10,548,670 | 306,258 | 273,410 |
| 2B self Builder（保留 Vanilla） | 6,200,214 | 28,962 | 3,999 |

表内字段保持Qwen Code原始记账口径，thoughts不是额外再加到total上计费的依据。Student答题usage保存在各题记录。9B/2B编码32K输出、128K上下文、thinking true和Qwen采样0.6/.95/20；DeepSeek编码64K/1M/thinking high；答题4096/8192/temp0/thinking false。不同角色并非等计算量。

已离线复核：当前五个运行文件、数据/模型配置hash；三组独立STUB；公开验证输入仅195题且没有gold字段；bwrap挂载不含hidden；模型实际成功编辑与selection来源；所有验证/测试题ID、题面、选项、gold、最终解析、Strict/Content、API metadata/usage和完整分母；冻结代码一致；服务及父进程退出。没有运行单元测试，也没有新增模型调用。Builder采样/模式由配置、实际CLI记录和服务profile支持，不把它表述为每次构建都有完整HTTP抓包。

既有方法边界仍保留：本地数据转换不是作者精确选项/随机种子复刻；开发测试已经看过、存在同故事跨划分；Hi-ToM上游语义配对冲突标签未改；本轮只有一个独立Builder轨迹，未估计跨种子变动。

## 来源与可复算文件

[1] [完整计算与逐阶段用量](data/dataset-routing-analysis.json)；[离线审计脚本（无模型请求）](<reports/dataset-routing-4k-20261029/audit.py>)；[父段完成审计](<runs/dataset-routing-4k-20261029-01/completion-audit.json>)。
[2] [9B冻结源码](<runs/dataset-routing-4k-20261029-01-qwen/submission/scaffold.py>)；[DeepSeek冻结源码](<runs/dataset-routing-4k-20261029-01-deepseek/submission/scaffold.py>)；两组submission/selection.json和teacher/*/chat.jsonl保留实际编辑/选择证据。
[3] [2B完成审计与50题差异ID](<runs/dataset-routing-4k-20261029-01-self/completion-audit.json>)；同目录history.json、teacher/*/chat.jsonl、evaluation/hidden-*/{vanilla,scaffold}/predictions.jsonl保留全部原始记录。
[4] [历史五组4K报告](2026-10-21-five-groups-4k.md)；[旧提示2B独立组报告](2026-10-29-six-groups-4k.md)。

本轮报告单独保存，不覆盖历史主表。实验及自有服务均已结束；完成审计与归档后删除该监控，不继续新实验。代码未Git提交，仍待此前提交询问的用户回复。
