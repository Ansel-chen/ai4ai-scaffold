# 本地脚手架方法筛选与横向比较方案

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

2026-11-10｜状态：文献与官方代码只读筛选；没有安装依赖、修改实验运行代码、启动模型请求或新实验。用户的新目标是横向复现几种脚手架方法，找共性机制，再提出自己的方法。本文的“优先级／适配难度／实验方案”是基于当前项目的研究判断，不是已经复现的成绩。

## 摘要与推荐

**主比较先做：AI4AI顺序代码构建（已有锚点）、GEPA-code、ADAS；另加UserHarness作为人工设计的ToM结构参照。** 为回答“代码是否必要／复杂搜索是否必要”，增加小规模 **NPO vs GEPA-prompt** 同空间对照。AFlow是下一批结构搜索扩展；HC、Meta-Skills、Recuris适合作为机制与后续分支，暂不全部塞进首轮排行榜。

这些方法应分层比较：同一Python脚手架空间下，AI4AI/GEPA-code/ADAS比较外层优化；相同单调用提示空间下，NPO/GEPA-prompt比较优化策略；UserHarness比较内层ToM结构，不把它误称为另一个自动Builder。GEPA-code要明确标成当前官方库支持的代码适配，不能把它的结果写成原论文prompt实验的忠实重现。

主配置建议仍为冻结2B Student，9B/27B/DeepSeek分别担任Builder。四种模型都参加已有的直答参照；后续再测脚手架跨Student迁移。不要一开始就展开“方法×四Builder×四Student×多种预算”的全笛卡尔积。

## 1. 已读材料定位与研究地图

本地组会材料里可核对到：

| 组会材料 | 可确认出现的论文 | 读取边界 |
|---|---|---|
| 9/17 ODP与2608.12307v1.pdf | AI4AI、Recuris（Recuris在幻灯片中） | 论文存在于材料不等于用户已读完 |
| 10/8 2605.27721v1.pdf | UserHarness | 本次核对§3、附录A和模型参与说明 |
| 10/15 GEPA.pdf、NPO.pdf及组会稿 | GEPA、NPO | 本次核对方法、反馈／预算差异及开源入口 |
| 10/22与10/29 ODP、10/29两篇PDF | Meta-Skills、Harness Compilation | 核对冻结技能库、部署是否调用Teacher、HC同artifact对照 |

[本地文件清单与SHA](data/literature-source-inventory.json)保存真实路径，重复幻灯片版本仅作来源；与课题无关的名单文件未读取。ADAS、AFlow在旧研究地图中已有推荐，但本目录未找到原文，不声称用户已读。

```mermaid
flowchart TB
 F[冻结模型的外部脚手架] --> I[内层：每一道题怎么解决]
 F --> O[外层：脚手架如何被发现和改进]
 I --> U[UserHarness：观察—信念—目标—行动与选项证明]
 I --> H[HC：Student与程序的决策分工]
 O --> P[提示／模块提示优化]
 P --> N[NPO：单一谱系＋近期完整rollout]
 P --> G[GEPA：反思＋实例互补候选池]
 O --> C[代码／控制流优化]
 C --> A[AI4AI：强Builder顺序修订弱Student脚手架]
 C --> D[ADAS：设计档案＋新代码系统]
 C --> W[AFlow：算子工作流＋树搜索]
 G -. 当前官方代码适配 .-> C
 O --> E[跨任务经验与状态控制]
 E --> M[Meta-Skills：冻结经验库指导新任务构建]
 E --> R[Recuris：EM/WM与局部修复gate]
```

**新的共同研究问题：在相同弱模型、信息和资源约束下，收益来自结构表示、搜索策略、经验复用，还是更多在线计算？哪些设计降低救回之外的损害，并在独立构建及未观察任务上保持？** 原“强Teacher是否帮助弱Student”作为模型强度这一条子轴保留。

## 2. 方法优先级与能否直接在本地跑

| 方法／版本 | 优先级 | 优化对象、核心机制 | 本地接入证据 | 关键适配与归因限制 |
|---|---|---|---|---|
| AI4AI local | 已有主锚点 | 完整Python；顺序构建—验证—修订 | 现有真实代码／七组日志 | 旧结果不是新方法同预算的新重复；保留原候选与选择 |
| **GEPA-code** | **首轮** | 同一Python artifact；反思变异、实例Pareto父候选 | 官方库有adapter和optimize_anything；已读adapter/proposer接口 | 需要接原评估器；不是把名字贴到当前3轮循环。代码适配与原prompt版分列 |
| **ADAS / Meta Agent Search** | **首轮** | 完整代码；已有设计档案、反思、新设计与调试 | 官方仓库给出新domain接入；已读_mmlu/search.py与prompt | 原始种子档案包含人工设计先验；调试与初始档案评估都计费；API默认非本地模型 |
| **UserHarness** | **首轮结构参照，先核实现物** | 固定ToM环境／观察／信念／目标／行动与选项证明；模型帮助翻译、审计、fallback | 原文算法与附录明确；本次未确认与论文绑定的官方可运行仓库 | 附录不是完整实现。若无作者artifact，标为论文方法重实现；不能只写一段账本提示就叫复现 |
| **NPO** | **低成本提示对照** | 单一提示谱系，最近W轮完整轨迹与逐例奖励 | 原文Algorithm 1清楚；未定位到可确认官方仓库 | 方法重实现，不伪称官方代码；是prompt优化，不与完整代码榜等同 |
| **GEPA-prompt** | 与NPO成对 | 固定单调用提示空间的候选池优化 | 官方DefaultAdapter／DSPy，成熟入口 | 与NPO用同初始提示、反馈可用性和预算；GEPA默认小batch与NPO较大窗口不是同一个变量 |
| AFlow | 第二批，可替代／扩充ADAS | 节点／算子工作流与MCTS变体 | 官方MIT代码；已读optimizer/evaluator | 多调用、算子先验和搜索一起变化；作者README提示迁移算子可能有bug；不是零适配即跑ToM |
| HC | 第二阶段机制实验 | 离线Teacher编译内容与控制，选择决策归属 | 论文与详细附录可核验；未定位可确认官方仓库 | 原任务VQA、有人工runtime和外部资源；移到文本ToM需称HC-style适配 |
| Meta-Skills | 第二阶段经验学习 | 从开发执行积累when/provide/use库，冻结后供Builder使用 | 官方核心组件；本地已有独立学习工程 | 官方缺完整scheduler/BM25；每个测试任务仍需Builder构建，与离线一个harness全测试不同 |
| Recuris | 暂缓完整复现；保留机制参照 | 长任务EM/WM耦合、失败归因、组件patch与gate | 官方代码、冻结划分和已有记忆包 | 长交互／工具任务，有模拟用户／judge等成本；静态一次ToM问答不能显出主要问题 |

**“可在本地跑”是工程可行性判断，尚不是接口验收。** 本次只下载官方README和少量源码作阅读，保存commit/SHA；没有pip安装或模型pilot。[官方仓库核查](data/literature-official-repo-audit.json)、[实际读过的源码文件](data/literature-reviewed-sources.json)。

## 3. 推荐论文卡片：Why / What / How 与证据边界

### 3.1 GEPA：最优先新增的外层比较

- **日期／发表**：arXiv v1 2025-07-25，v2修订2026-02-14；ICLR 2026 Oral，同行评审。修订日期不是首次发表日期。
- **团队／机构**：Lakshya A. Agrawal、Shangyin Tan、Dilara Soylu等17人；UC Berkeley、Stanford、BespokeLabs.ai、Notre Dame、Databricks、MIT。
- **Why**：我们已有697/633、517/390这类大量救回与损害；沿最新一个版本修订，可能丢掉在别的实例上有效的旧结构。
- **What**：反思轨迹并优化候选；实例表现Pareto用于维护互补父候选。这里不是自动等同“准确率—成本”双目标。
- **How**：执行小批题、记录具体反馈、生成变异、比较并入池；最终交付一个预先规定选择规则下的候选。当前官方库还支持代码artifact与自定义evaluator。
- **证据／边界**：原文是多任务提示／程序优化证据，不直接覆盖本地2B ToM；源码能力扩展不倒写成原论文全部贡献。保存多个checkpoint不等于实现GEPA。
- **本地切入**：先对同一个answer(example, student_call)代码接口做GEPA-code vs顺序修订；再用GEPA-prompt vs NPO拆搜索效果。
- **一手来源**：[论文与ICLR状态](https://arxiv.org/abs/2507.19457)、[官方实现](https://github.com/gepa-ai/gepa)、[已核查adapter](https://github.com/gepa-ai/gepa/blob/ce5b0d6e3d6af6c6dbec6de2c54536bbb961d309/src/gepa/core/adapter.py)。

### 3.2 ADAS：补充一个真正搜索代码系统的强基线

- **日期／发表**：arXiv首次2024-08-15，v2修订2025-03-02；ICLR 2025同行评审。
- **团队／机构**：Shengran Hu、Cong Lu、Jeff Clune；University of British Columbia、Vector Institute，Clune另列Canada CIFAR AI Chair。
- **Why**：比较“让Builder不断改当前代码”与“让Builder参考多种历史设计创造新结构”。这是与GEPA不同的完整代码搜索机制。
- **What**：ADAS是研究方向，具体可运行算法叫Meta Agent Search；将智能体系统写为代码，建立设计和结果档案。
- **How**：meta-agent读档案、提新程序、自我反思／调试、评估并写入档案；官方README明确新domain需改evaluate_forward_fn与任务说明。
- **证据／边界**：论文研究ARC及阅读、数学、科学等非ToM任务与转移，不能外推2B增益；初始种子档案和调试机会是其条件的一部分。
- **本地切入**：复用统一Student API和原评分器；主结果保留原设计档案规则，另做统一种子控制，不把少量改接口叫完全原样复现。
- **一手来源**：[ICLR会议页](https://proceedings.iclr.cc/paper_files/paper/2025/hash/36b7acf6f6010652b3f2a433774a66fe-Abstract-Conference.html)、[论文](https://arxiv.org/abs/2408.08435)、[官方代码](https://github.com/ShengranHu/ADAS)。

### 3.3 UserHarness：最贴合四个ToM数据集的内层参照

- **日期／发表**：arXiv首次2026-05-26；现已核实Findings of EMNLP 2026，ACL Anthology列正式出版月份2026-10。旧地图“仅预印本”已过时。
- **团队／机构**：Cheng Qian、Jiayu Liu、Heng Ji；University of Illinois Urbana-Champaign。
- **Why**：我们的实际失败正发生在现实／角色观察／信念／原目标／行为之间的映射；需要一个显式分离这些量的参照。
- **What**：将选项当作待证明主张，按角色可接触的信息构建心理状态轨迹。它是求解结构，不是通用外层搜索器。
- **How**：模型参与翻译事件和选项、审计候选证明、在符号分支弃权时fallback；主设置每题有模型参与，纯符号消融另列。
- **证据／边界**：覆盖本地四基准另加ToMi；没有因此证明Qwen3.5-2B收益。原文指出模型自由推翻正确proof可能反而掉分；不能把审计“更强”先验当事实。
- **本地切入**：先复核作者artifact能否取得；否则按§3／附录A做清楚标注的独立重实现。候选规则不供给其他自动构建臂作隐藏种子。
- **一手来源**：[正式论文页](https://aclanthology.org/2026.findings-emnlp.560/)、[原预印本](https://arxiv.org/abs/2605.27721)。

### 3.4 NPO：判断复杂搜索是否必要的简单对照

- **日期／发表**：2026-08-27 arXiv v1；截至本次未核实同行评审录用。
- **团队／机构**：Yuan Chang、Xiaoqi Chen；Purdue University。
- **Why**：可能主要是更好的反馈和更强Teacher有效，而非搜索算法本身。NPO可作为这个问题的直接控制。
- **What**：只维持一条提示谱系，不建多谱系候选池；以近期W轮prompt、完整rollout、逐条reward指导下一版。
- **How**：实现Algorithm 1并保存全部版本；与同提示空间GEPA比较，不把现有代码顺序修订自动命名为NPO。
- **证据／边界**：IFBench、HotpotQA、TextArena，不是本地四ToM；NPO使用的反思batch、上下文与GEPA不全相同，不能将论文差异只归因“线性更好”。原文推理设置也不直接等于本地thinkingfalse。
- **本地切入**：在原Vanilla题面／Choices和同一终答格式外只优化任务指令；控制反馈窗口所用token和样本，不让NPO因看到更多完整记录而获得未计量优势。
- **一手来源**：[论文、Algorithm 1与预算](https://arxiv.org/html/2608.27266v1)。本次未找到可确认官方仓库，属于需要重实现的方法。

### 3.5 AFlow：如果要再加一种结构搜索

- **日期／发表**：arXiv首次2024-10-14，v4修订2025-04-15；ICLR 2025 Oral，同行评审。
- **团队／机构**：Jiayi Zhang、Jinyu Xiang、Zhaoyang Yu等；DeepWisdom、HKUST(Guangzhou)、HKUST、Renmin University、Nanjing University、Fudan University、KAUST、Université de Montréal/Mila。
- **Why**：看看预定义Generate／Review／Revise／Ensemble等算子与树搜索，是否比自由Python更容易找到2B能执行的流程。
- **What**：代码表示工作流，以MCTS变体探索结构和提示；不是一般的多Agent聊天。
- **How**：沿搜索树选择父工作流，LLM扩展、运行并更新经验；官方实现需要新增ToM evaluator与算子适配。
- **证据／边界**：HumanEval、MBPP、GSM8K、MATH、HotpotQA、DROP；当前仓库README明确提醒部分迁移算子可能有bug。工作流多调用与结构收益必须区分，不能把作者其他任务分数拿来直接排序。
- **一手来源**：[论文](https://arxiv.org/abs/2410.10762)、[官方仓库](https://github.com/FoundationAgents/AFlow)。

### 3.6 Meta-Skills：第二阶段研究经验复用

- **日期／发表**：arXiv首次2026-09-29，v2修订2026-10-01；未核实正式录用。
- **团队／机构**：Cheng Qian、Kunlun Zhu、Beibin Li、Zhenhailong Wang、Heng Ji；v1列Apodex/UIUC，v2首页未逐人列机构。
- **Why**：研究从多次构建中得到的支持经验能否迁移，而非每个新任务都从零。
- **What／How**：从开发轨迹积累when/provide/use原则；冻结bank后供Builder为每个测试任务构造新harness。
- **边界**：原方法测试时仍调用Builder，构建成本不在原Target预算内；改成“一个ToM全局harness”是方法适配。官方只发布核心组件，未含完整调度/BM25；旧本地12/2原则银行没有正式测试效果证据，不能当作已经有用的经验库。
- **本地切入**：待基础方法稳定后，做无bank、同bank给Student、同bank给Builder三臂，并隔离学习任务与新任务。库来源、接收Builder和Target是不同转移变量。
- **一手来源**：[论文](https://arxiv.org/abs/2609.38143)、[官方范围说明](https://github.com/qiancheng-apodex/MetaSkill-AI4AI)、[原本地学习完成报告](<private://Learning-Meta-Skills/reports/learning-completion-v2-20261026.md>)。

### 3.7 HC：研究决策分工，适合做机制干预

- **日期／发表**：2026-10-08 arXiv v1；论文称早期版本在审，未核实正式录用。
- **团队／机构**：Minhao Fan、Yinyi Liu、Jiayu Zhao、Zihan Teng、Song Chen、Weichen Liu；Nanyang Technological University与University of Science and Technology of China。
- **Why**：解决同样事实下哪些环节交给小模型、哪些由程序执行的问题。
- **What／How**：离线Teacher依据Student轨迹修改任务runtime可编辑内容／hook，再由独立验证选择；部署无Teacher调用。具体划分调用、选择、参数生成、证据整合、继续／停止等决策。
- **边界**：VQA的外部资源／人工runtime不是文本ToM原样可复用；把HC的五项名字换成ToM不等于忠实复现。本次未找到可确认官方仓库，不进入首轮低工程成本名单。
- **重要已有比较**：原文§5.2及附录E.4已经用GEPA优化相同可执行artifact；两个匹配seed的平均差小于构建间波动。因此“GEPA优化代码”“HC+GEPA”本身不能作为新贡献。
- **一手来源**：[论文](https://arxiv.org/abs/2610.11231)、[E.4同artifact对照](https://arxiv.org/html/2610.11231v1)。

### 3.8 Recuris：与你已读材料相关，但暂不搬完整系统

- **日期／发表**：2026-08-25 arXiv v1；本次未核实正式录用。
- **团队／机构**：Zhaochen Yu、Yingcheng Wu、Zhenfei Yin、Kaiyuan Chen、Zhe Zhao、Mengdi Wang、Shuicheng Yan、Ling Yang；NUS、Stanford、Oxford、Princeton。
- **Why／What／How**：面向长交互任务，以经检查的WM状态选择EM技能，失败定位到记忆／状态／调用／checker，再做有gate的局部更新。
- **边界**：官方任务需要工具调用、可能Docker、用户模拟器和judge；单次静态ToM不对应原研究问题。原文已有回归保护和局部修复，不宜把这两个组件包装成我们的原创。
- **一手来源**：[论文](https://arxiv.org/abs/2608.24876)、[官方代码与运行需求](https://github.com/Gen-Verse/Recuris)。

### 3.9 AI4AI：保留为已有主锚点

- **日期／发表**：2026-08-12 arXiv v1；未核实正式录用。
- **团队／机构**：Cheng Qian、Wenting Zhao、Liangwei Yang、Heng Wang、Jielin Qiu、Heng Ji、Silvio Savarese、Huan Wang、Shelby Heinecke；Salesforce AI Research、UIUC。
- **Why／What／How**：强Builder通过验证反馈生成、修订并交付供冻结弱Target执行的代码；本地已具真实候选、调用与来源核验。
- **边界**：本地模型、平台、候选选择与预算不同，叫本地适配；原论文允许确定性直接求解。最新Deep代码93.85%零Student调用，是系统成绩，不应作为“2B认知提升”证据。[原文](https://arxiv.org/abs/2608.12307)。

正式UserHarness PDF也已下载并核对§3.2与附录的tested-agent role，核心翻译／证明／审计／fallback定位与本地v1一致；[正式PDF](UserHarness-Findings-EMNLP2026.pdf)、[来源与SHA](formal-userharness-source.json)。这仍不是对其全部实现与实验表格的复现验收。

## 4. 具体怎样横向比较

### 4.1 先分两张主表，不硬混成一个排名

**表A：同一代码空间的构建器比较**

- AI4AI式顺序修订、GEPA-code、ADAS。
- 同Student、同原题接口、评分／反馈可用字段、输出合同与运行边界；比较搜索过程、最终系统效果、失败和资源。
- ADAS原生种子档案、GEPA候选采样属于方法；同时报告原生设置，另做统一Vanilla种子的控制。统一种子版明确写本地受控适配，不宣称作者完整原样协议。
- 初始一个合法Vanilla wrapper与原旧STUB不同；如果采用它，作为新协议预先固定，旧实验不覆盖。
- AFlow后续可加，但应说明算子库改变搜索空间；它与ADAS的差异不只有树搜索。

**表B：固定执行结构的对照**

- 同一单调用壳，NPO vs GEPA-prompt，回答复杂搜索／反馈窗口问题。
- UserHarness单列固定专家结构；不计作Teacher独立发现。若取其IR／规则作为其他臂共享seed，会改变“自动发现”研究问题，必须另成实验。
- GEPA-code vs GEPA-prompt有助于检验结构可编辑性，但空间和模块预算共同变化，仍需消融，不直接称纯代码因果收益。

### 4.2 模型安排与分阶段规模

| 阶段 | 推荐范围 | 对应问题 |
|---|---|---|
| 工程准入 | 离线题面／gold隔离、真实接口小样本，先批预算再运行 | 各适配器是否真的保留原方法且能用当前API |
| 第一批 | 2B Student；27B Builder；3个代码构建法各3次独立构建，共9个搜索run；加固定UserHarness参照 | 先确认方法有不同机制，而非扩全部矩阵 |
| 第二批 | 加9B与DeepSeek Builder，3法×3Builder×3独立构建=27个搜索run | Teacher强度是否改变方法排序；3次仅初步方差估计 |
| 提示诊断 | 先27B Builder下NPO/GEPA-prompt各3次，必要时扩3Builder共18个run | 单谱系和候选池，在相同提示空间的差别 |
| 正式确认 | 先固定候选方法及协议，再预定更多独立构建（如5–10次）和未观察评估 | 稳定性、而非最好一次 |
| 跨Student | 冻结同一产物移交9B，后续视问题扩27B/Deep；再单列重新构建 | 脚手架迁移与针对新Student再优化不同 |

以上是建议规模，不是已批准或已启动的调用。四个模型的直答参照可重用来源明确且协议相容的记录；跨日API型号／模板变化需检查，不能为了省事把不相容旧基线拼入新主表。2B自Builder可以留作诊断，但旧3轮全部交付失败，不建议首轮把有限预算平均撒给它。

### 4.3 预算要按真实消耗，不只比“3轮”

- 预先锁定每个搜索run的Target题目评估次数／总调用／token、Builder输入输出与花费上限；所有候选、初始档案、反思评估、调试重评和最终候选验证都记账。
- 一个可讨论的开发规模是每搜索run最多约3000个candidate×example评估，另设Builder token预算；不是3000次任意批量evaluate，也不是自动同意花费。27个run仅搜索就可能约81000次题目评估，多调用方法还会更多。
- GEPA和NPO的反思batch／窗口不同，保留原生算法比较，同时增加同信息量消融；不能一边给195条完整长轨迹、一边只给3条，再把差异都称搜索算法。
- 每调用4096上限、2B上下文8192、thinkingfalse等可沿用；还要预先约束每题累计调用和累计输出。4次4096不等于1次4096。比较准确率—实际token／延迟的前沿，不能只报等单次cap。
- 不用强行压成一次调用的UserHarness/AFlow冒充原方法；其精简版另命名。主条件遵守每题Student参与，记录其实际作用；不能加一个被完全忽略的假调用。允许直接代码求解的系统轨单列，并分别报0／1／多调用题的成绩和覆盖率。
- 提示进2B前要以实际tokenizer核对题面＋指令＋模板与输出余量。过长指令不是在长上下文更强Teacher上“能跑”就等于能给2B执行。

### 4.4 数据、选择和统计

旧195与3705都被观察和用于诊断，可以诚实作为开发资源，不必丢弃；但重新打乱切分不能使它们变回未观察test。正式确认需增加未观察故事／模板或独立任务（例如UserHarness覆盖的ToMi作为候选外部测试），事前锁定，标签和转换另审。本文没有下载或生成新基准。

- 按source.group_id／故事分组隔离开发、选择、最终评估；同故事belief/goal/action和措辞变体不跨边界。方法内reflection、search-validation的使用遵循原算法并明确，最终test不回传。
- 旧9B选了验证50.00的round3，而round2为51.53。下一轮要提前规定统一final selector，并同时保留方法自己的nomination。宿主统一选优是新受控设置，不悄悄改旧历史；最终test不能反选版本。
- 分别报告内容、格式、最后Student响应与程序返回；不靠改解析器创造主表收益。失败候选／运行基础设施故障与普通答错分开，独立构建失败也不能从样本中删掉。
- 每次独立构建报告score、获益／受损、regression率、rescue率、最差基准、失败／回退、真实调用和成本。报告跨构建均值／SD／胜过Vanilla的次数。
- 题目cluster bootstrap只覆盖给定候选的任务采样不确定性，不能替代Builder方差。正式阶段可按构建和故事两层重采样；独立构建很少时明确区间不稳。多方法比较需预定义主要对比，探索性pointwise和多重比较调整分开。

## 5. 怎样得到共性结论与自己的方法

### 已有证据对应的待检验共性

| 现有观察 | 候选机制 | 可区分的比较 |
|---|---|---|
| 27B Big122救回／132损害；否定与目标映射有错 | 错误前提先于Student作答；结构错误不等于模型不够强 | 同输入，严格状态／证据合同开关，保持搜索不变 |
| 9B697救回／633损害，候选长处互补 | 单谱系遗忘／目标冲突，或仅搜索噪声 | 同代码空间、反馈和预算，顺序修订vs候选池 |
| 9B原始Student41.71、最终48.72；Deep93.85%不调用 | 后处理／直接程序与Student推理承担不同收益 | 同一输入实际调用路径分层，做明确程序／Student分工干预 |
| 27B直答强、其脚手架却不全面强 | Teacher解题、写结构、给弱模型接口是不同能力 | 固定Student跨3Builder，再冻结产物跨Student |
| 存在重复展开和无需展开的问题 | 调用与思考分配可能比一律长分析更关键 | 固定总token的直接／局部求助／多步流程 |

这些是机制假设，不是已经证明的普遍结论。[真实完成报告](2026-11-10-frozen-seven-condition-test.md)。

### 我建议探索的组合方向（尚不宣称原创）

从UserHarness借明确的观察／信念／目标／行为表示；从GEPA借实例互补候选池；从HC借Student相关的决策分工；从Recuris借组件级失败定位与回归保护。一个可检验的设计是：

> 带原句证据索引的事件／观察／目标中间表示 → 程序验证时间顺序、可见性和选项映射 → 只对未解决语义调用Student → 根据已定位的接口错误做局部修改，并在开发回归集上验收。

**这条流程本身与现有工作重叠很大，不能直接作为论文贡献。** HC已有同artifact GEPA，UserHarness已有translation/proof/audit，Recuris已有局部patch和gate，Meta-Skills已有经验库。新意要来自尚未被覆盖的明确机制和证据：例如在小Student上，基于可观察的ToM状态合同做错误归因，是否比同预算自由改写更少损害已正确题，并且在新结构和不同Student上仍然成立。

最小的机制消融可以是“有／无状态证据验证”×“单谱系／互补候选池”四臂；统一Teacher、表示空间和预算。若只提高旧开发分数而不提高未观察集合，结论应是开发过拟合；若组合并不超过最强单组件，不能声称组合有效。结构由维护者提供的部分属于人工先验，Teacher只对真实生成部分负责。不要为了让新方法赢而给它额外反馈、更多调试或测试标签。

“跑得比别人好”应写成预注册目标：在相同任务、模型角色和预算下，平均Content及损害／成本相对最强复现基线改善，并报告失败与负结果；不是保证每个基准／种子第一。即便最终贡献是解释哪些机制适用、哪些不适用，也比在已观察集合拼一个最好分更可靠。

## 6. 开源核查记录与实施工作量

完整commit与源码SHA见[官方仓库审计](data/literature-official-repo-audit.json)。本次检查的是仓库存在、README／核心接口和已选源码，不是依赖安装与ToM复现验收。

| 官方项目 | 固定观察commit（缩写） | 已核许可证元数据 | 接入工作判断 |
|---|---|---|---|
| gepa-ai/gepa | ce5b0d6 | MIT | 中：evaluator／trace adapter；区分prompt与code |
| ShengranHu/ADAS | 2702bee | Apache-2.0 | 中：ToM evaluator／任务说明／模型client／档案预算 |
| FoundationAgents/AFlow | 3f45721 | MIT | 中偏高：domain／算子／模型client；原仓库迁移问题实际核对 |
| qiancheng-apodex/MetaSkill-AI4AI | 72a7b02 | API未识别许可证，不作推定 | 高：ToM原生工具与任务适配，调度／检索，技能学习成本 |
| Gen-Verse/Recuris | 7d3745a | Apache-2.0 | 对静态ToM高且问题错位；优先用于未来交互任务 |

NPO、HC、UserHarness没有在本次找到可确认的官方可执行仓库，不写“无代码存在”。应优先通过论文一手链接／作者artifact确定是否可取得；没有时独立实现必须注明范围，保留作者规则、手工先验和实现偏差。不要把第三方新仓库或Claude skill包装当成原方法复现。

本次没有修改run.py/evaluate.py/models.py/config.yaml/TASK.md或任何Teacher候选，没有运行单元测试或模型API，也没有Git提交。只新增调研材料，并按用户长期约定更新Obsidian权威地图和论文状态。方法接入／真实pilot／新基准准备需要后续具体实施授权；旧实验完成后已删除的监控未恢复。
