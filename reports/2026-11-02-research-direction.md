# 研究主线：强 Teacher 能否通过自动编写 scaffold，稳定提升弱 Student？

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

2026-11-02｜用户已明确选定研究问题；以下改进与比较属于待验证方案。

## 已确定的问题与解释范围

**一个较强 Teacher 能否通过自动编写 scaffold，稳定地提升较弱 Student 的表现？**

冻结Student权重，Teacher在构建阶段写/修改程序，按开发反馈选择并冻结后评估。主要科学对象是整个自动构建流程的可重复收益；单份高分代码只说明一次成功。若代码零Student调用直接答题，分数属于程序系统；辅助Student轨与开放求解器轨分别报告，具体新实验合同需在开始前确定。本笔记不修改已完成实验的条件。

“稳定”至少包括：多个独立STUB构建的平均配对提升、跨构建SD/区间、优于Vanilla的运行数、失败/回退率、逐基准及逐故事迁移、实际调用和tokens。3轮迭代不是3次独立构建，固定代码上的题目cluster区间也不包含Teacher重构方差。

## 为什么日志驱动的路线合理

日志用于提出可检验改动，而非事后选高分版本。按相同题ID配对，分别记录：

| Vanilla | scaffold | 含义 |
|---|---|---|
| 正确 | 正确 | 保持 |
| 错误 | 正确 | 救回G |
| 正确 | 错误 | 损害L |
| 错误 | 错误 | 未解决 |

对同一数据集，净准确率差=(G−L)/N；四基准宏平均为各基准差等权平均，不用全体题目池化差替代。进一步区分内容、格式、事实/观察/信念错误、重复/预算、API/宿主故障、代码直接求解与Student决定。没有可观察中间状态时保留“无法判定”，最终答对不能当作解释忠实。

当前run.py feedback()已经投影历史分数、原错误与每数据集各一条正确/错误执行例；完整轨迹也已经保存。因此下一版重点应是**成对的行为变化、代表性样例覆盖、回归反馈和候选选择**，而非声称首次加入日志或首次提供正确例。

## 三个优先可检验改进

### A. 将反馈从当前候选错题扩展到成对救回/损害

保持构建流程、权限和预算，给Teacher原验证题上的Vanilla与候选对照、两份原回答、变化分类、来源路径及每基准G/L。Teacher自行诊断并写候选；宿主不代写ToM算法。测试集中已观察的失败案例仅供研究者定位机制，不直接充当Builder新验证反馈。

检验：相同平均调用/预算下是否减少L、提高G−L，是否在独立构建中降低退步概率。不能只报救回率。过度追求不回归会阻碍真正改进，不假定存在逐题永不退步的保证。

### B. 让候选修改和选择考虑回归及跨题型一致性

比较原单谱系迭代与保留多个互补候选、局部模块修改的搜索；候选选择只能看预声明的开发/选择数据。GEPA已使用实例表现的Pareto选择，相关机制本身不是新颖性。若新选择器由宿主完成，应明确与原Teacher自主选择的协议区别，不能归因给Teacher自主决策。

检验：固定优化对象和搜索预算，比较每次独立构建的最终收益、方差、失败率和候选多样性。保留失败运行，不能从多个独立运行中只取最好者。

### C. 控制执行结构与收敛，而非堆叠思考措辞

比较自由长分析与有清楚中间接口/有界步骤的程序结构；将取证、状态更新、选项比较和交付分开观察。必要时回退Vanilla，但额外调用及成本完整计入。具体模块/解题规则若人工指定，属于人控架构条件；真正Teacher候选仍由实际Builder写，来源分开。

检验：是否减少无依据事件、循环与未交付答案；同一cap不等实际计算量，需同时报tokens、延迟、Student调用数。结构化接口本身未证明有益，不先宣称新方法一定更好。

## 开源比较：按方法层次选择，不按软件框架名堆列表

领域：冻结模型的外部增强 → 两层：单题执行结构／构建与搜索。现有AI4AI闭环是基线；GEPA比较反馈与候选优化，ADAS比较完整代码搜索，AFlow比较工作流结构搜索。LangGraph等编排库并不自动构成一个可比较的研究优化算法。

### GEPA

- **日期与发表：** arXiv首次2025-07-25，v2修订2026-02-14；ICLR 2026，作者arXiv记录标注Oral。预印本日期不是会议日期。
- **团队/机构：** Lakshya A. Agrawal、Shangyin Tan等；UC Berkeley、Stanford、University of Notre Dame、Databricks、BespokeLabs.ai、MIT。
- **Why：** 最贴近“执行日志→反思修改→减少不必要回退”的外层比较。
- **What：** 反思式提示演化和按实例表现保留互补候选；当前官方实现也支持代码等对象，不能把“能优化代码”当作我们的独特贡献。
- **How：** 候选执行→收集轨迹/反馈→反思变异→评估→实例Pareto候选选择；模块与搜索预算要与本方法对齐。
- **证据/限制：** 原论文通用任务结果不验证本项目四套ToM/2B；移植是适配比较，必须披露算子和评分差异。
- 主源：[论文](https://arxiv.org/abs/2507.19457)、[机构与方法原文](https://arxiv.org/html/2507.19457v2)、[官方实现](https://github.com/gepa-ai/gepa)。

### ADAS / Meta Agent Search

- **日期与发表：** arXiv首次2024-08-15，v2修订2025-03-02；ICLR 2025。
- **团队/机构：** Shengran Hu、Cong Lu、Jeff Clune；University of British Columbia、Vector Institute，Clune另列Canada CIFAR AI Chair。
- **Why：** 检查完整代码搜索是否比我们当前少量顺序改写更可靠。
- **What：** 用代码表达智能体，由meta-agent结合已有设计档案提出新程序。
- **How：** 生成→评估→反思→加入档案→继续构建；不把单次最优候选当作独立运行均值。
- **证据/限制：** 原论文多域/跨模型转移不等于本地ToM复现，原初始化和预算不能悄悄替换成STUB后称逐字复现。
- 主源：[论文](https://arxiv.org/abs/2408.08435)、[机构与方法原文](https://arxiv.org/html/2408.08435v2)、[官方实现](https://github.com/ShengranHu/ADAS)。

### AFlow

- **日期与发表：** arXiv首次2024-10-14，v4修订2025-04-15；ICLR 2025 Oral（官方仓库、会议论文）。
- **团队/机构：** Jiayi Zhang、Jinyu Xiang等；DeepWisdom、HKUST(Guangzhou)、HKUST、Renmin University of China、Nanjing University、Fudan University、KAUST、Université de Montréal & Mila。
- **Why：** 直接研究执行架构是否需要不同的节点、审查、修订和组合，而非只改提示。
- **What：** 用代码表示由LLM节点/算子组成的工作流，搜索控制流结构。
- **How：** 用MCTS变体选择、扩展、执行和更新候选工作流；其多调用优势必须计入预算。
- **证据/限制：** 原工作六个编码/数学/QA基准并非本项目ToM；官方仓库也提示部分算子迁移可能存在问题，接入先做真实接口准入，不直接把不能运行的移植当模型能力低。
- 主源：[论文](https://arxiv.org/abs/2410.10762)、[机构与方法原文](https://arxiv.org/html/2410.10762v4)、[会议论文](https://openreview.net/pdf?id=z5uVAKwmjf)、[官方实现](https://github.com/FoundationAgents/AFlow)。

这些是方法层次清晰的候选，不表示已全部读完/实现/运行，也不宣称当前想法具有文献新颖性。

## 比较顺序与公平性

1. 当前顺序闭环固定版本：先建立多次独立构建基线，探索性目标5次；该数量不是功效分析结论。
2. 优先GEPA适配；比较相同优化对象（先prompt或同一代码权限），然后才扩展ADAS/AFlow。
3. 加入A反馈、B搜索、C执行约束，每次单独消融；所有Teacher/Student请求和完整轨迹保存。
4. 固定Student、数据输入/标签、原始Content/Strict解析；构建token/验证调用预算与部署Student调用预算分别对齐，并报真实成本。不同算法轮数并不等于相同预算。
5. 开发反馈与候选选择按故事分组分离；所有已观察3705题保留为开发证据。确认结果需另有未观察故事/数据；若暂时无法获得，应明确结果只支持开发集改进，不称新盲测或SOTA。
6. 每个独立构建是主要重复单位；同时报告运行间不确定性与故事间不确定性。不可只用题目bootstrap给Teacher方法的稳定性结论。

## 研究产出可以是什么

若某个组件稳定提高平均配对收益、减少损害并保留成本优势，形成方法+机制+公平比较。若效果不稳，也可形成有证据的诊断：何时发生负迁移、Teacher/Student差距与程序替代的边界、反馈/预算如何影响稳定性。仅总结想法不足以支持“超过别人”；不能通过反复查看同一测试集挑版本来建立泛化结论。

## Qwen API实际准入

见[准入记录](2026-11-02-qwen-api-admission.md)。本轮只使用通用连通性输入，未提供ToM题、私有标签或Teacher候选；未接入正式构建配置或启动新完整实验。key不写入记录或版本控制。

下一项最有价值的实施对象是：**成对救回/损害反馈＋独立构建重复基线**，然后与GEPA做固定权限和预算的比较。具体架构改动、数据分组和正式预算在对应实验开始前另行冻结。

## 本轮完成的实际动作

- 研究问题已写入AGENTS.md、Obsidian Field Map/Canvas与研究笔记。
- 逐条对照已完成新4K批次9B/DeepSeek各3705对预测，生成[配对变化表](research-direction-20261102/paired-transitions.md)及来源SHA。9B Big救回76/损害94，Hi救回140/损害160，MM救回139/损害84，Mu救回39/损害33；主指标Content。其既有开发测试身份不变。
- 实测Qwen key：184个目录ID；三个Qwen3.5中间档通用非思考请求成功，27B另通过思考/流式/函数调用小请求。共4次448tokens，完整记录见[API报告](2026-11-02-qwen-api-admission.md)。
- run.py/evaluate.py/models.py/config.yaml/TASK.md与此前完成消融的冻结版本一致；未接入新Builder、未改候选/数据/评分、无单元测试或Git提交。
