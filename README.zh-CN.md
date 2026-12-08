# AI4AI 脚手架实验

**在 Theory of Mind 任务上研究测试时的“强到弱”能力迁移。**

一个较强的 Builder 模型为冻结的小模型 Student 编写 Python 脚手架。Student 权重始终不变；脚手架在 195 题验证集上迭代、由 Builder 自己选择并冻结，然后在四个 ToM 基准的 3,705 道开发测试题上与无脚手架基线配对评估。

这个仓库是公开的研究记录：可运行的主程序、协议、每次主要实验、机器可读的汇总结果、原始实验报告（中文），以及明确的限制说明。**不包含**原始逐题轨迹和完整的 3,705 题测试文件（报告中只有少量示例案例，不是标签表）。

> **如果你是 AI Agent，请先读 [`AGENTS.md`](AGENTS.md)。** 它说明哪些文件是权威来源、哪些结论不能推断，以及证据在哪里。

> English version: [`README.md`](README.md)

---

## 一句话结论

| 问题 | 证据 | 结论 |
|---|---|---|
| 27B Builder 能否提升冻结的 2B Student？ | 3,705 题配对 | **平均有提升，但范围很窄。** Content 宏平均 46.74% → 51.64%（+4.90 pp，探索性 95% 区间 [3.22, 6.64]）；救回 517 题、损害 390 题。 |
| 提升是均匀的吗？ | 分基准配对 | **不是。** MMToM-QA +13.33 pp、MuMA-ToM +7.13 pp；Hi-ToM 净 0；BigToM **−0.88 pp**（救回 122、损害 132）。 |
| 9B Builder 有帮助吗？ | 3,705 题配对 | **没有可靠证据。** 48.72%，+1.98 pp，区间 [−0.21, 4.15]；损害 633 题。 |
| DeepSeek 呢？ | 3,705 题 | **86.29% 是代码系统成绩，不是 Student 能力。** 3,477/3,705（93.8%）由生成程序直接作答，没有调用 Student。 |
| 哪个直答模型更强？ | 27B vs DeepSeek | **Content 基本打平**（68.51 vs 68.94；差 −0.43 pp，区间 [−2.08, 1.22]）；27B 只在 Strict 上高 +4.38 pp，主要是格式差异。 |
| 2B 能给自己写脚手架吗？ | 195 题筛查 | **没有成功。** 三轮候选都因 Qwen Code 工具调用保护失败；原始选择被宿主拒绝，实验保留 Vanilla。 |
| 显式输出分析有用吗？ | 2×2 提示消融 | **取决于提示。** 宏平均交互 −6.35 pp；旧统一步骤下 BigToM 受益，但固定 4K 下 Hi-ToM 明显受损。 |
| 结果在 Builder 之间稳定吗？ | 每个 Builder 只有一次独立构建 | **未知。** 三轮不是三次独立构建；这是最大的未解决问题。 |

规范结果：**冻结七组测试**，2026-11-10（北京时间）完成，每组 3,705 题，共 25,935 条评分预测。

![七组冻结测试结果](docs/assets/final-results.png)

| 条件 | 谁答题 | Content 宏平均 | Strict 宏平均 | 相对 2B 的 Content 差 | 救回 | 损害 | 未调用 Student |
|---|---|---:|---:|---:|---:|---:|---:|
| 2B 直答（Vanilla） | Qwen3.5-2B | 46.74% | 46.74% | — | — | — | 0.0% |
| 9B 直答 | Qwen3.5-9B-AWQ | 60.83% | 55.75% | +14.09 pp | — | — | 0.0% |
| 27B 直答 | qwen3.5-27b API | 68.51% | 68.46% | +21.77 pp | — | — | 0.0% |
| DeepSeek 直答 | deepseek-flash API | 68.94% | 64.09% | +22.20 pp | — | — | 0.0% |
| 9B 脚手架 → 2B | 生成代码 + 2B | 48.72% | 48.72% | +1.98 pp | 697 | 633 | 0.0% |
| 27B 脚手架 → 2B | 生成代码 + 2B | 51.64% | 51.62% | +4.90 pp | 517 | 390 | 6.2% |
| DeepSeek 脚手架系统 | 生成代码（可选 2B） | 86.29% | 86.29% | +39.55 pp | 1,584 | 201 | 93.8% |

Content 是主指标：四个基准正确率的等权平均。Strict 要求最后一条非空行是格式正确且答案正确的 `ANSWER: <letter>`。救回/损害是按题与 2B 直答配对的结果。三个脚手架行的差值与配对计数来自冻结测试；直答行的差值是两次运行的描述性宏平均差。区间按 `source.group_id` 题组配对重采样 20,000 次，逐项 95%，探索性，未做多重校正；它描述题目抽样不确定性，**不包含** Builder 之间的方差。

---

## 研究问题

> **一个较强的 Teacher/Builder 能否通过自动编写 scaffold，稳定提升较弱、冻结的 Student 在 ToM 任务上的表现？**

项目处在两条文献之间：

- **Test-time AI4AI / harness construction**：强模型为弱模型构建执行环境（AI4AI、Meta-Skills、Harness Compilation）。
- **Prompt/program optimization**：外层如何搜索候选提示或代码（GEPA、NPO、ADAS、AFlow）。

分析单位是**整个 scaffold 系统**，不是 Student 单独的能力。代码可以调用 Student、直接计算、或混合两者，因此所有结果都报告“未调用 Student 比例”：如果高分主要由确定性程序产生，那是系统成绩，不能写成“小模型自己达到了 86%”。

### 四个基准

| 基准 | 总题数 | 验证 | 开发测试 | 测什么 |
|---|---:|---:|---:|---|
| BigToM | 1,200 | 60 | 1,140 | belief / goal / action × aware / unaware |
| Hi-ToM | 1,200 | 60 | 1,140 | 嵌套视角与信任 |
| MMToM-QA | 600 | 30 | 570 | 多模态来源的文本问题 |
| MuMA-ToM | 900 | 45 | 855 | 多智能体目标与行动 |
| **合计** | **3,900** | **195** | **3,705** | 四基准等权宏平均 |

划分由 `random.Random(260812307).sample` 固定，每基准抽 5%。同故事可以跨验证/测试两边，这一点已记录；因此这不是“新故事泛化”。3,705 题在整个项目期间已被观察，是**开发测试**，不是盲测。详见 [`docs/08-data.md`](docs/08-data.md)。

---

## 主要发现

### 1. 27B Builder 平均 +4.90 pp，但存在真实负迁移

| 基准 | 2B 直答 | 27B 脚手架 | 差值 | 救回 | 损害 | 净正确 |
|---|---:|---:|---:|---:|---:|---:|
| BigToM | 66.93% | 66.05% | −0.88 pp | 122 | 132 | −10 |
| Hi-ToM | 45.53% | 45.53% | 0.00 pp | 190 | 190 | 0 |
| MMToM-QA | 40.35% | 53.68% | +13.33 pp | 112 | 36 | +76 |
| MuMA-ToM | 34.15% | 41.29% | +7.13 pp | 93 | 32 | +61 |

失败模式很具体：unaware goal 的否定/主体范围错误；aware action 被过度解释为“按新状态行动”；状态更新被误当成对象身份改变。完整报告实际阅读了 11 个未触顶案例，并查看了 2 个触顶案例的开头/结尾；没有声称完成全量语义审计。详见 [`docs/06-analysis.md`](docs/06-analysis.md)。

### 2. 9B Builder 没有可靠提升

9B 脚手架 48.72%（+1.98 pp，区间跨 0），损害 633 题，接近救回的 697 题。它每题都调用 Student。4K 输出上限对 9B 影响很大：828 次触顶，集中在 Hi-ToM 和 MuMA-ToM。

### 3. DeepSeek 的 86% 是程序系统成绩

| 基准 | 零 Student 调用题 | 该子集正确率 | 调用 Student 题 | 该子集正确率 |
|---|---:|---:|---:|---:|
| BigToM | 1,016 / 1,140 | 88.19% | 124 | 80.65% |
| Hi-ToM | 1,140 / 1,140 | 84.56% | 0 | — |
| MMToM-QA | 502 / 570 | 93.63% | 68 | 55.88% |
| MuMA-ToM | 819 / 855 | 85.71% | 36 | 47.22% |

两个子集由程序规则是否匹配决定，难度不同，不能把正确率差当成“调用 Student”的因果效应。诚实的解释是：强 Builder 可以为这些基准写出很强的确定性求解器；这是合法的系统结果，但不是“2B Student 达到 86%”。

### 4. 27B 与 DeepSeek 直答在 Content 上接近，Strict 会翻转排序

27B 的 Strict 高 +4.38 pp，但 Content 略低 −0.43 pp。DeepSeek 有 203 题 Content 正确但 Strict 错误（174 题来自 Hi-ToM）；27B 只有 2 题。Strict 差主要是格式。项目因此同时报告两个指标，并在语义比较中以 Content 为主。

### 5. 显式输出分析不是免费收益

| 条件 | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Content 宏平均 |
|---|---:|---:|---:|---:|---:|
| U-A：统一步骤 + 输出分析 | 76.58% | 31.67% | 47.72% | 40.23% | **49.05%** |
| U-D：统一步骤 + 仅答案 | 68.33% | 44.65% | 42.11% | 35.20% | 47.57% |
| R-A：分数据集步骤 + 输出分析 | 68.86% | 26.49% | 37.37% | 36.61% | 42.33% |
| R-D：分数据集步骤 + 仅答案 | 67.46% | 42.81% | 42.63% | 35.91% | 47.20% |

分析输出的作用依赖任务说明：统一步骤下 BigToM +8.25 pp，但 Hi-ToM −12.98 pp；宏平均交互 −6.35 pp [−8.44, −4.28]。分析组在 3,705 题中分别有 570 和 882 题触顶。这是对已观察开发数据的人工提示干预，不是内部推理测量，也不是 Builder 独立产物。

![2×2 提示消融](docs/assets/prompt-ablation.png)

### 6. 2B 自构建失败，宿主没有代选或代修

2B 的三轮候选都因 Qwen Code 工具调用保护失败。模型原始选择是 `{"run": "000", ...}`，宿主拒绝；该 run 保留为失败，不计为成功自构建。因此 195 题筛查只有七个有效条件，不是八个。这个负结果保留在记录中。

### 7. 验证集筛查不等于测试证据

成对反馈后的 195 题筛查：2B 40.14、9B 直答 52.36、27B 直答 67.36、DeepSeek 直答 60.56、9B 脚手架 50.00、27B 脚手架 53.75、DeepSeek 脚手架 92.78（Strict 宏平均）。3,705 题冻结测试给出不同数字（例如 9B 脚手架 48.72、27B 脚手架 51.64）。验证集用于 Builder 反馈和 checkpoint 选择，不是独立测试。详见 [`docs/05-results.md`](docs/05-results.md)。

---

## 仓库结构

| 路径 | 内容 |
|---|---|
| [`run.py`](run.py) | Builder 闭环、验证/反馈、选择、评估编排、冻结测试与接续逻辑（约 200 KB）。从 `build()` 开始读。 |
| [`evaluate.py`](evaluate.py) | 输入 schema、Vanilla 提示、Student 请求、scaffold 执行、Strict/Content/Format 评分。 |
| [`models.py`](models.py) | 本地 vLLM 服务生命周期与模型切换。 |
| [`prepare_data.py`](prepare_data.py) | 从固定上游版本离线构建数据。 |
| [`TASK.md`](TASK.md) | 每个 Builder 都收到的原任务合同。 |
| [`config.yaml`](config.yaml) | 路径、模型名、预算、采样、并发。 |
| [`docs/`](docs/) | 研究问题、架构、协议、实验、结果、分析、复现、数据、限制、文献、后续工作。 |
| [`experiments/registry.json`](experiments/registry.json) | 机器可读的实验索引：日期、N、条件、状态、结论、来源。 |
| [`results/`](results/) | 由审计分析生成的紧凑 JSON/CSV 表，以及重画图的脚本。 |
| [`reports/`](reports/) | 精选原始实验报告（中文，路径已脱敏），含冻结测试、消融、验证筛查、后续方法报告。 |
| [`data/v3/validation.jsonl`](data/v3/validation.jsonl) | 195 题验证集（含标签；用于 Builder 反馈）。 |
| [`data/v3/manifest.json`](data/v3/manifest.json) | 上游 commit、SHA-256、划分规则、数量。 |
| [`tests/`](tests/) | 无模型调用的冒烟测试；历史合成测试在 `tests/legacy/`。 |
| [`provenance/`](provenance/) | 原始工件清单、哪些被保留、发布数字如何审计。 |
| [`AGENTS.md`](AGENTS.md) | 给 AI Agent 的阅读顺序与边界。 |

### 有意不包含的内容

- **完整的 3,705 题开发测试文件**（`data/v3/hidden.jsonl`）。不把已经用过的开发测试变成公开答案表；报告中只有有限数量的示例案例；`prepare_data.py --download` 可从固定上游重新生成，manifest 记录期望 SHA-256。详见 [`docs/08-data.md`](docs/08-data.md)。
- **原始 run 目录**（`runs/`，4.7 GB）：逐题 prompt、原始 Student 回复、API usage、journal、checkpoint、11,115 条完整配对 trace。审计摘要与 SHA-256 收据在 [`provenance/`](provenance/)。
- **模型权重**（约 13 GB）、API key（`.env`）、本地绝对路径。
- **内部组会 slides 与论文 PDF**：不重新分发；文献地图链接公开论文。

---

## 七组冻结实验一览

| 项目 | 值 |
|---|---|
| Run | `frozen-test-resume-20261110-01`（八段接续链的最后一段） |
| 日期 | 2026-11-03 至 2026-11-10（北京时间）；2026-11-10 01:17 完成 |
| 条件 | 4 个直答（2B、9B、27B、DeepSeek）+ 3 个脚手架（9B、27B、DeepSeek） |
| 题数 | 每条件 3,705；共 25,935 条评分预测 |
| Student | Qwen3.5-2B BF16，冻结，temp 0，thinking false，8,192 上下文，4,096 最大输出 |
| Builder | Qwen3.5-9B-AWQ（本地）、qwen3.5-27b（API）、deepseek-flash（API） |
| 构建预算 | 最多 3 轮，每轮 1,800 秒，主协议总 14,400 秒；输出上限分别 32K / 32K / 64K |
| 选择 | Builder 选择已验证 checkpoint；宿主不重新挑最高分 |
| 评分 | Strict、Content、Format；四基准等权宏平均 |
| 统计 | 配对题数；20,000 次 `source.group_id` 题组 bootstrap，逐项 95%，探索性 |
| 原始记录 | 21 个模型文件哈希；25,935 条预测审计；父进程与自有服务退出 |

七个条件在 2026-11-02 的 195 题筛查中选定、冻结，然后在 3,705 题上只评估一次。测试反馈没有回流给任何 Builder。2B 自构建没有有效候选，因此没有第八行。

---

## 早期实验：为什么最终协议是这样

| 日期 | 实验 | N | 变化 / 学到什么 | 报告 |
|---|---|---|---:|---|
| 2026-10-09/10 | v3 数据 + 复现审计 | 3,900 | 固定 195/3,705 划分；修复 BigToM 单选项转换；恢复 Hi-ToM Note。 | [`data/QUALITY.md`](data/QUALITY.md) |
| 2026-10-10–15 | 第一轮五条件 | 3,705 | 2B/9B/DeepSeek 直答 + 9B/DeepSeek 脚手架；768–2,048 输出；9B 提升未保持。 | [`reports/2026-11-10-methods-and-literature-review.md`](reports/2026-11-10-methods-and-literature-review.md) |
| 2026-10-19 | 统一 2,048 预算五组 | 3,705 | 建立配对 scaffold-vs-Vanilla 协议与未调用 Student 记账。 | [`reports/2026-10-21-five-groups-4k.md`](reports/2026-10-21-five-groups-4k.md) |
| 2026-10-21/22 | 统一 4K 五组 | 3,705 | 2B 46.40、9B 55.97、DeepSeek 64.54、9B 脚手架 50.34、DeepSeek 脚手架 86.49（Strict）。脚手架是 2K 验证选的源码，在 4K 下重评。 | [`reports/2026-10-21-five-groups-4k.md`](reports/2026-10-21-five-groups-4k.md) |
| 2026-10-29 | 2B 自构建 | 3,705 | 三轮均因工具调用保护失败；保留 Vanilla。 | [`reports/2026-10-29-six-groups-4k.md`](reports/2026-10-29-six-groups-4k.md) |
| 2026-10-29 | 数据集路由 4K 重建 | 3,705 | 9B 47.07、DeepSeek 86.02；9B 没复现 50.34。路由提示与 4K 构建同时改变。 | [`reports/2026-10-29-dataset-routing-4k.md`](reports/2026-10-29-dataset-routing-4k.md) |
| 2026-10-29–11-02 | 2×2 提示消融 | 3,705 × 4 | 人工重组冻结提示文本；15,795 次调用。 | [`reports/2026-11-02-prompt-ablation-2x2.md`](reports/2026-11-02-prompt-ablation-2x2.md) |
| 2026-11-02 | 八条件 195 题筛查 | 195 | 加入 27B 与成对救回/损害反馈；七个有效行，2B 自构建失败。 | [`reports/2026-11-02-eight-condition-validation.md`](reports/2026-11-02-eight-condition-validation.md) |
| 2026-11-03–11-10 | **七组冻结测试** | 3,705 × 7 | 规范结果；八段接续，25,935 条预测。 | [`reports/2026-11-10-frozen-seven-condition-test.md`](reports/2026-11-10-frozen-seven-condition-test.md) |

完整实验索引（含状态与来源）见 [`experiments/registry.json`](experiments/registry.json)。

---

## 后续方法比较（有文档，不在本仓库代码中）

七组测试之后，项目在独立的本地 GEPA 工作树中做方法比较：

| 阶段 | 方法 | 数据 | 结果 | 限制 |
|---|---|---|---|---|
| 提示空间 | 官方 GEPA（3 seeds） | 146 train / 48 val / 3,705 dev | Pareto 均值 47.45% | seed 基线 46.75%；开发集已观察 |
| 提示空间 | NPO 对照（3 seeds） | 同上 | 48.00% | Teacher/Student token 更多；不是等成本 |
| 选择 | GEPA 实例 Pareto vs current_best | 同上 | Pareto 47.45 vs current_best 46.89；−0.56 pp，1/3 seed 为正 | 描述性，3 seeds |
| 代码空间 | GEPA-code（官方库，单个候选） | 3,705 dev | Content 46.41%，Strict 46.18% | **没有同题 Vanilla 配对基线**；670/3,705 触顶；不能声称相对提升 |

这也是仓库停在“没有新方法结论”的原因。下一步不是再加一行排行榜，而是用预先声明的方差估计做多次独立 Builder 构建，再建立新故事留出集。详见 [`docs/11-followups.md`](docs/11-followups.md) 与 [`reports/2026-11-30-followup-roadmap.md`](reports/2026-11-30-followup-roadmap.md)。

---

## 快速开始

### 1. 只读检查（不需要 GPU / API key）

```bash
python -m pip install pyyaml
python scripts/build_results.py      # 重新生成紧凑结果表
python scripts/plot_results.py       # 重新画图
python -m pytest -q tests            # 无模型调用的冒烟测试
```

### 2. 重建数据

```bash
python prepare_data.py --download --output data/rebuilt-v3
# 用 data/rebuilt-v3/manifest.json 与 data/v3/manifest.json 对比；
# 哈希一致后才把 config.yaml 指向新目录。
```

脚本下载固定 commit 并校验 SHA-256，拒绝覆盖已有输出目录。

### 3. 跑 Builder 实验（GPU + 权重 + API key）

```bash
cp .env.example .env    # 按需填 Deepseek_api_key / Qwen_api_key
# 编辑 config.yaml：模型路径、qwen_code 路径、端口、显存预留。
python run.py build --builder qwen --run-id qwen-01
python run.py evaluate --run qwen-01 --split hidden
python run.py report --runs qwen-01 --split hidden
```

项目实际使用的完整命令在 [`docs/07-reproduction.md`](docs/07-reproduction.md)。运行需要 Linux + NVIDIA GPU（项目用 15.55 GiB 卡，vLLM 预留 0.80–0.86）、`vllm`、Qwen Code CLI、`bwrap` 和模型权重；27B/DeepSeek 条件还需要 API。

**不要期待开箱复现 3,705 题测试分数：** 完整测试文件未发布，模型服务是带日期的 alias。验证集和冒烟测试可以直接跑；完整测试需要本地重建划分。

---

## 这个仓库不声称什么

- **不是盲测。** 3,705 题在开发期间已观察；195 题验证集用于 Builder 反馈和选择；故事组跨划分重叠。
- **不是稳定性估计。** 每个 Builder 只有一条独立构建轨迹；三轮候选不是三次独立构建；没有 Builder 方差区间。
- **不是纯 Student 能力结果。** 脚手架可以直接作答；每个表都报告未调用 Student 比例；DeepSeek 的 86.29% 主要是程序逻辑。
- **2026-10-29 重建不是单因素因果。** 路由提示和 4K 构建预算同时改变。
- **不是 AI4AI 论文的忠实复现。** 数据是本地改编，作者精确选项/种子未知，模型和工具栈不同。
- **不是完成的方法论文。** 后续 GEPA/NPO/GEPA-code 是单候选或三种子的开发证据，不是新方法声明。

完整列表见 [`docs/09-limitations.md`](docs/09-limitations.md)。

---

## 来源与完整性

最终测试是八段接续链。前七段失败、被用户暂停或触到预算/服务边界；最后一段只继承已核验的完整预测，并补了缺失的 5,651 条。报告保留失败段、4 条在途请求、1 次 DeepSeek 响应 body 未落盘、以及 11 条候选 `IndexError` 在固定分母下计 0 的记录。没有把失败请求静默重试成模型 0 分。

所有发布数字都逐条核对原始记录：25,935 条预测、唯一 response ID、固定分母、原始 prompt、raw response/usage、journal、原评分、21 个本地模型文件哈希。审计摘要见 [`provenance/experiment-integrity.md`](provenance/experiment-integrity.md)。原始 run 不发布，但本地路径与大小列在 [`provenance/withheld-artifacts.md`](provenance/withheld-artifacts.md)。

---

## 引用

```bibtex
@misc{chen2026ai4aiscaffold,
  title  = {AI4AI Scaffold Lab: Test-Time Strong-to-Weak Capability Transfer on Theory-of-Mind Tasks},
  author = {Chen, Yihan},
  year   = {2026},
  url    = {https://github.com/Ansel-chen/ai4ai-scaffold}
}
```

机器可读版本见 [`CITATION.cff`](CITATION.cff)。

## 联系

Yihan Chen（GitHub `Ansel-chen`），中山大学。关于协议或某个数字的来源，请开 issue。

## License

尚未声明许可证。代码与报告公开供检查和研究讨论；复用前请联系作者。第三方基准数据遵循各自上游许可证，见 [`data/upstream/sources.json`](data/upstream/sources.json)。
