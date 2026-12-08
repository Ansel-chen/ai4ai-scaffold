# 冻结七组开发测试：27B脚手架有平均收益，但负迁移与执行路径限制了结论

> **Public-repository note.** This is an original lab report, kept for provenance. Numbers and claims are unchanged; only private filesystem paths were redacted. Paths beginning with `private://` or `~/` are not shipped. Raw run directories, per-item traces, test labels, model weights, and API keys are withheld; see `../provenance/withheld-artifacts.md`.

2026-11-10｜原3705题开发测试；最终段`frozen-test-resume-20261110-01`，北京时间01:17:31完成。

## 摘要

本轮支持“较强Teacher编写的代码可以改善较弱Student参与的系统”，但还不能支持“稳定提升Student自身能力”。27B脚手架把Content宏平均从2B直答46.74%提高到51.64%，差+4.90pp，探索性故事聚类95%区间[3.22, 6.64]；仍有390题原对→做错。9B脚手架48.72%，+1.98pp的区间跨0。每个Teacher只有一次独立构建，本轮没有估计Builder方差。[1]

27B直答68.51%与DeepSeek68.94%的Content基本接近；27B的Strict高4.38pp主要来自两者不同的格式损失。DeepSeek脚手架系统86.29%，但3477/3705题（93.85%）直接由程序返回；此项是代码系统成绩，不能称为2B自身能力达到86.29%。[1–2]

真正值得优先解决的损害已经可以定位：27B的BigToM不知情goal存在否定匹配冲突；其aware-action损害55题，单纯“按新状态行动”的提示不保证保留角色目标。9B在Hi-ToM会反复展开无关信任推理，另有正常结束却把正确位置配到错误字母的案例。以下保留完整救回与损害双向证据，不以未运行的修复冒充效果。[2–3]

## 1. 七组完整成绩

每组相同3705题；Big/Hi/MM/Mu分母为1140/1140/570/855。本交付按后续诊断要求优先展示原冻结Content解析器的正确率，macro为四个基准等权平均，不是3705题直接平均。最初[预声明](data/frozen-test-design.md)以Strict为主；Content优先展示是事后的分析组织选择，因此完整Strict并列表保留，评分器未改。Strict与Format保持原定义。[1]

| 条件 | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Content macro | Strict macro |
|---|---|---|---|---|---|---|
| 27B直答 | 91.58% | 68.25% | 53.51% | 60.70% | 68.51% | 68.46% |
| DeepSeek直答 | 83.68% | 76.23% | 45.79% | 70.06% | 68.94% | 64.09% |
| 9B直答 | 76.67% | 43.07% | 53.51% | 70.06% | 60.83% | 55.75% |
| 2B直答 | 66.93% | 45.53% | 40.35% | 34.15% | 46.74% | 46.74% |
| 9B脚手架→2B | 81.58% | 30.44% | 41.23% | 41.64% | 48.72% | 48.72% |
| 27B脚手架→2B | 66.05% | 45.53% | 53.68% | 41.29% | 51.64% | 51.62% |
| DeepSeek脚手架系统 | 87.37% | 84.56% | 89.12% | 84.09% | 86.29% | 86.29% |

2B自构建组在195验证筛查中没有交付可接受的候选，保留失败及选择记录，没有第八个开发测试分数，也没有代写、替选或重建。27B、DeepSeek等名称在scaffold行表示代码作者；下游模型仍是冻结2B，代码也可能直接返回。[4–5]

## 2. 到底救回多少、损害多少

每题与相同2B直答配对，按Content划分四类。题数求和与3705一致；macro差及区间按四基准等权计算，不能从总净题数除3705直接得到macro差。[1]

| 候选 | 原对仍对 | 原错救回 | 原对做错 | 都错 | macro差pp | 探索性95%区间pp |
|---|---|---|---|---|---|---|
| 9B脚手架→2B | 1171 | 697 | 633 | 1204 | +1.98 | [-0.21, 4.15] |
| 27B脚手架→2B | 1414 | 517 | 390 | 1384 | +4.90 | [3.22, 6.64] |
| DeepSeek脚手架系统 | 1603 | 1584 | 201 | 317 | +39.55 | [37.34, 41.76] |

### 27B：总体+4.90pp，BigToM却净损害10题

| 基准 | 救回 | 损害 | 净正确数变化 | Content差pp | 95%区间pp |
|---|---|---|---|---|---|
| BigToM | 122 | 132 | -10 | -0.88 | [-3.10, 1.32] |
| Hi-ToM | 190 | 190 | 0 | +0.00 | [-3.96, 4.06] |
| MMToM-QA | 112 | 36 | 76 | +13.33 | [8.93, 18.01] |
| MuMA-ToM | 93 | 32 | 61 | +7.13 | [4.76, 9.55] |

MM和Mu贡献正向平均收益；Hi救回190、损害190，净效应为0。Big的753/1140（66.05%）低于Vanilla的763/1140（66.93%），不能用195验证中的70%代替这次完整测试。

### BigToM按题型拆开看

| 状态/题型 | N | 2B正确 | 27B脚手架正确 | 救回 | 损害 |
|---|---|---|---|---|---|
| aware_belief | 185 | 12 | 17 | 14 | 9 |
| aware_goal | 191 | 128 | 159 | 47 | 16 |
| aware_action | 193 | 157 | 105 | 3 | 55 |
| unaware_belief | 190 | 188 | 187 | 1 | 2 |
| unaware_goal | 192 | 162 | 122 | 8 | 48 |
| unaware_action | 189 | 116 | 163 | 49 | 2 |

aware-goal和unaware-action合计救回96题；aware-action与unaware-goal合计损害103题。aware-belief虽然从12/185变成17/185，仍然很低。由此不能把主要问题只概括成一个否定正则错误。

### 四个可以打开的具体例子

- **救回：Carlos，`bigtom-0002-aware-goal`。** 已看到田地被淹，2B原答开阀A；脚手架提示根据新情况更新目标后返回关阀B，与原gold一致。[双方完整Trace](test-cases/qwen27_scaffold__bigtom-0002-aware-goal.json)。
- **损害：Abhay，`bigtom-0009-unaware-goal`。** 没有注意陶罐漏水，Vanilla B正确；正向`notice`也匹配`does not notice`，脚手架明确写入AWARE并让目标按新现实更新，2B改答A。[双方Trace及实际错误提示](test-cases/qwen27_scaffold__bigtom-0009-unaware-goal.json)。该错误前提与损害共现，但修复后的净收益尚未测。
- **另一类损害：Kofi，`bigtom-0006-aware-action`。** 看到花生酱被换成番茄酱，Vanilla A“加回花生酱”正确；27B提示正确识别AWARE，却只强调按NEW state行动，2B选继续煮B。需要同时保留原目标，不能只把知情映射成接受新现实。[完整Trace](test-cases/qwen27_scaffold__bigtom-0006-aware-action.json)。这一例支持方法假设，不能直接从短终答确认Student内部原因。
- **状态更新不总等于改变对象身份：Jia，`bigtom-0019-aware-belief`。** 花瓣遮住兰花使其看似另一物种，gold仍允许原物种；Vanilla A正确，笼统“知情信念反映NEW state”的脚手架改答B。[完整Trace](test-cases/qwen27_scaffold__bigtom-0019-aware-belief.json)。

全部三候选×3705=11115条配对案例均附两份真实终答、全部实际Student提示/响应、调用记录SHA、源码SHA和准确原预测行号：[完整配对Trace](test-paired-traces.jsonl)。较小的[分类索引](test-paired-index.jsonl)便于先定位；没有把机器核对描述为逐字人工阅读。

## 3. 27B直答为什么看起来比DeepSeek高

- **Strict**：27B−DeepSeek为+4.38pp，95%区间[2.80, 5.97]pp。
- **Content**：27B−DeepSeek为-0.43pp，95%区间[-2.08, 1.22]pp。

DeepSeek有203题Content正确而Strict错误，27B只有2题；Deep的203题中174题来自Hi。两者Strict→Content差分别4.85pp和0.04pp，差额4.81pp足以解释Strict排序翻转。[1–2]

Content按基准看，27B比Deep高Big7.89pp、MM7.72pp，但Hi低7.98pp、Mu低9.36pp。Deep→27B配对中360题变对、397题变错，两者都对2286题、都错662题。这里是两种模型差异的配对统计，不称scaffold救回。

- [Carlos不知情行动](test-cases/qwen27_direct__bigtom-0002-unaware-action.json)：27B按原信念开阀A，Deep按现实关阀B。双方均短答，内部原因无法从终答确定。
- [Hi-ToM 0049](test-cases/deepseek_direct__hitom-0049.json)：Nathan先离开、Evelyn之后移动物体；27B显示的解释误称Nathan看到移动，Deep明确按退出顺序推断并返回G，原gold G。此例Deep输出`**ANSWER: G**`，Content对而Strict错。
- [MM 0001](test-cases/qwen27_direct__mmtom-qa-0001.json)：27B B、Deep A；按冻结gold B记分。只保留证据，不把该逆规划题的gold另行语义裁决。
- [Mu 1131](test-cases/deepseek_direct__muma-tom-1131-2.json)：问LEAST likely，27B C、Deep A，gold A；“移动至另一个地点以帮助原目标”与目标一致性需要同时处理。

## 4. 触顶是预算问题，还是输出退化

触顶首先是服务端finish_reason/usage在固定4096预算下的可观察事件；不会自动等同于错误，也不能据此断定增加上限会恢复多少题。下表为实际调用次数，不是凭阶段末alert文件是否存在推测。[1–2]

| 条件 | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | 总触顶/实际调用 |
|---|---|---|---|---|---|
| 27B直答 | 0 | 97 | 0 | 0 | 97/3705 |
| DeepSeek直答 | 0 | 0 | 0 | 0 | 0/3705 |
| 9B直答 | 0 | 175 | 11 | 31 | 217/3705 |
| 2B直答 | 0 | 0 | 0 | 0 | 0/3705 |
| 9B脚手架→2B | 21 | 378 | 168 | 261 | 828/3705 |
| 27B脚手架→2B | 0 | 84 | 0 | 0 | 84/3475 |
| DeepSeek脚手架系统 | 0 | 0 | 0 | 0 | 0/228 |

同样4096上限下，实际输出长度差别很大。下表按各模型自己的API token记账，不把跨tokenizer的token数直接当成相同计算量；没有调用Student的题不产生Student输出token。

| 条件 | 实际输出tokens合计 | 每调用平均输出tokens | 输出tokens中位数 |
|---|---|---|---|
| 27B直答 | 992210 | 267.80 | 5 |
| DeepSeek直答 | 601433 | 162.33 | 3 |
| 9B直答 | 1974341 | 532.89 | 57 |
| 2B直答 | 18525 | 5.00 | 5 |
| 9B脚手架→2B | 5816583 | 1569.93 | 851 |
| 27B脚手架→2B | 675653 | 194.43 | 5 |
| DeepSeek脚手架系统 | 1140 | 5.00 | 5.0 |

### 两个有不同可观察行为的Hi-ToM截断案例

- **9B脚手架 `hitom-0002`**：原2B F正确，原始分析已经写出物体最终在green_envelope；之后反复纠结“really”与信任规则。同一句“但是，规则 (3) 的存在强烈暗示我们需要应用信任规则。”出现16次，最后4096触顶；候选后处理返回O错误。这一例有明确重复扩展证据，不能只称上限太小，也不能由这一例推广所有触顶。[完整原始Trace](test-cases/qwen_scaffold__hitom-0002.json)。
- **27B脚手架 `hitom-0027`**：题目只问Sophia实际信念，生成结果却扩展到Step34的多代理高阶嵌套，再被截断。原2B J正确，候选未交付可解析终答。这是与题目需求不匹配的过度展开证据，尚未证明加长预算有用。[完整Trace](test-cases/qwen27_scaffold__hitom-0027.json)。

正常结束也会损害：9B的[hitom-0019](test-cases/qwen_scaffold__hitom-0019.json)用1239 tokens，分析多次写出blue_bathtub，却把它配成I；原选项A才是blue_bathtub。27B的[hitom-0020](test-cases/qwen27_scaffold__hitom-0020.json)只输出5 tokens的K，Vanilla O正确；提示中的观察表只剩Owen，遗漏Avery等共同进入者。两例均不是触顶错误。

| 候选Hi | 触顶题 | 触顶且Content正确 | 未触顶但错误 | 全部原对→做错 |
|---|---|---|---|---|
| 9B脚手架→2B | 378 | 23 | 438 | 313 |
| 27B脚手架→2B | 84 | 1 | 538 | 190 |

### “打印分析”与内部计算

显式输出会把已生成的步骤重新放进后续token的上下文，并增加实际生成计算；关闭thinking只表示本协议没有请求专用思考通道，不能据此断言直答内部执行了同一套多步算法。原固定2×2人工消融中，统一步骤+分析49.05%对仅答案47.57%；分支步骤+分析42.33%却低于仅答案47.20%，Hi分析条件触顶399/543题。显式分析收益依赖具体提示、任务和预算；它并非普遍有效，也不证明内部推理有害。[原消融报告](2026-11-02-prompt-ablation-2x2.md)。

## 5. DeepSeek高分主要由生成程序直接求解

| 基准 | 零Student调用题/总题 | 零调用正确率 | 调用Student题/总题 | 调用子集正确率 |
|---|---|---|---|---|
| BigToM | 1016/1140 | 88.19% | 124/1140 | 80.65% |
| Hi-ToM | 1140/1140 | 84.56% | 0/1140 | 无调用 |
| MMToM-QA | 502/570 | 93.63% | 68/570 | 55.88% |
| MuMA-ToM | 819/855 | 85.71% | 36/855 | 47.22% |

这两个子集由程序是否能匹配规则决定，难度不同，不能用子集正确率差估计“调用Student”的因果效果。系统代码包含位置/观察追踪、目标与选项匹配，匹配不到才退回Student。Noor的换奶题由程序直接把原错A救回B；Kofi换配料题也由程序直接把原对A损害成B。[Noor](test-cases/deepseek_scaffold__bigtom-0000-aware-action.json)、[Kofi](test-cases/deepseek_scaffold__bigtom-0006-aware-action.json)。

9B脚手架每题调用Student；其原始Student Content宏平均41.71%，最终返回48.72%，相差7.01pp，说明返回值读取和后处理对成绩有明显贡献，不能全算成Student推理提升。27B仅Hi有230题零调用。原始Student分数对于零调用题没有定义，不把其条件子集macro与完整3705最终分数当作同分母比较。

## 6. 与历史候选相比，没有证据表明新反馈已稳定提高构建效果

以下为同一3705题旧候选与当前候选的配对比较；不同日期、构建随机性、反馈及执行边界同时变化。[1]

| 旧组→当前 | 旧Content | 新Content | 原错救回 | 原对损害 | macro差pp | 95%区间pp |
|---|---|---|---|---|---|---|
| old9B | 48.19% | 48.72% | 779 | 730 | +0.53 | [-1.89, 2.92] |
| oldDeep | 86.02% | 86.29% | 215 | 180 | +0.26 | [-1.09, 1.59] |

20261029路由提示9B48.19%→当前48.72%，Deep86.02%→86.29%，两个区间均跨0。更早20261022的9B为50.42%，Deep为86.49%，也没有单调变好。后者仅作已有报告描述性对照，不冒充本轮新增配对区间。[历史验证与执行边界](report.md)。

Teacher方差问题仍然成立：本轮只得到每种Teacher一次构建的一条轨迹，不能把相同cap、temperature0或保存checkpoint当作稳定性证明。27B直答比2B高21.77pp、9B高14.09pp，但代码系统只转移其中一部分，而且不同题型出现正负迁移；“Teacher只强一点”不足以解释全部现象。

## 7. 复现、来源和检查范围

所有25935条预测全量核对了固定输入、唯一题号、原API请求、成功raw_response/usage、模式、journal、原评分及分母；成功response ID唯一；21个本地模型文件在最终审计中重新逐SHA核验。七条件完整、父进程实际退出、自有服务退出。没有新增Teacher生成或修复、没有新180调用诊断，没有运行合成单元测试。运行代码与候选在每个启动后冻结。[1,5]

### 零模型候选重放与集合顺序边界

- 9B脚手架→2B：重放3705题，原提示逐字相同3705题，仅集合枚举行/分组顺序不同0题，其他提示差异0题，终答/调用数差异0题。
- 27B脚手架→2B：重放3705题，原提示逐字相同3147题，仅集合枚举行/分组顺序不同558题，其他提示差异0题，终答/调用数差异0题。
- DeepSeek脚手架系统：重放3705题，原提示逐字相同3705题，仅集合枚举行/分组顺序不同0题，其他提示差异0题，终答/调用数差异0题。

上述数量只描述本次离线进程。27B源码直接使用`join(opened_containers)`和`join(agents)`，还按集合遍历输出各角色的行动分组，顺序受进程hash状态影响。审计中的顺序归一只用于识别差异：原请求、原raw和分数完全不改，也未把候选改成排序版本。当前发现不能证明顺序变化影响多少分，但它是需要保留的可复现性边界。

### 哪些记录属于本段新增

当前段继承20284条完整预测，新增5651条；真正新增Student API调用2080次（27B1852，Deep228），其余新增题由原程序直接返回。全部逻辑预测25935条不能写成当前段新API次数。暂停前各段未完请求完整保留，不作为普通模型零分；9B原11条候选IndexError则有真实执行证据，按原固定分母零分保留。

八段来源依次为：
- `frozen-test-resume-20261110-01`：completed。
- `frozen-test-final-20261109-01`：interrupted_by_user。
- `frozen-test-memory-resume-20261109-01`：failed。
- `frozen-test-extension-20261109-01`：failed。
- `frozen-test-resume-20261109-01`：failed。
- `frozen-test-resume-20261103-02`：interrupted_by_user。
- `frozen-test-resume-20261103-01`：failed。
- `frozen-test-20261103-01`：failed。

跨日、服务重载及GPU预留0.85→经用户授权0.80可能改变KV容量、批处理和数值执行；全局冻结config0.85保留，实际服务配置与授权delta单列。先前39600秒预算耗尽，之后追加14400秒，再由用户明确撤销累计实验时限；不宣称全量结果来自最初预声明时间预算。每请求4096、BF16、上下文8192、temp0、thinkingfalse和4线程保持。相同输出cap不等实际token数或计算量。

历史DeepSeek有一次失败解析的HTTP body未保存，无法补回；明确保留此缺口，没有伪造响应。该失败attempt不进入模型分数，成功响应记录均已核验。开发测试此前已观察，验证参与搜索且同故事跨划分，Hi既有标签冲突未擅改；本报告以冻结gold计分，不声称裁决所有语义标签。

区间为20000次数据集内按`source.group_id`配对cluster bootstrap（Big200/Hi120/MM133/Mu225个组），四基准等权，seed311103、percentile95%，探索性pointwise，未多重校正；它不覆盖Builder生成方差、服务别名更新或候选选择偏差。

全量机器检查不等于全量人工语义阅读。本轮完整读了11个不触顶题的题面和双侧终答，另读2个触顶题题面及响应开头/结尾；没有逐字读完这些触顶响应的中段。此前195验证病例的阅读单列保留。[准确阅读范围](human-review.json)。

## 8. 下一步建议（仅方案，未执行）

1. 先让真实Teacher在独立新运行中看到这些验证侧缺陷：否定/主体范围、对象身份与状态、目标与行动约束、Hi共同进入人名丢失、终答字母一致性；由Teacher自己修复代码。不能把本开发测试私有错例反灌为未见验证，也不能由Codex代写候选。
2. 用固定冻结Student、相同反馈和预算做多次独立Builder构建，预先定义报告平均收益、损害率和失败率，直接估计用户担心的构建方差。
3. 对调用Student的提示增强与程序直接求解分别立项；对显式分析、后处理和确定性规则分别做控制实验，才可能识别收益来源。现有未批准的180调用诊断/Teacher修复仍未运行。

## 来源与复核入口

- **[1]** [全量成绩、配对区间与历史对照](test-analysis.json)，[独立终审](private://runs/frozen-test-resume-20261110-01/completion-audit.json)，[原始机器结果表](test-report.md)。
- **[2]** [token、cap、调用路径与零模型重放](test-trace-analysis.json)，[分析实现](analyze_test_traces.py)。
- **[3]** [具体双侧Trace目录](test-case-selection.json)，[11115条完整配对Trace](test-paired-traces.jsonl)，[实际阅读范围](human-review.json)。
- **[4]** [195验证筛查](2026-11-02-eight-condition-validation.md)，[验证Trace诊断及原历史记录](report.md)。
- **[5]** [最终manifest](private://runs/frozen-test-resume-20261110-01/manifest.json)，[启动receipt](private://runs/launch-frozen-test-resume-20261110-01.json)，[完整递归SHA归档receipt](private://runs/frozen-test-completion-backup-20261103-01.json)。归档含八段run、准备/恢复/guard、实际symlink目标和完整未完API/journals；不含env、密钥或权重。
