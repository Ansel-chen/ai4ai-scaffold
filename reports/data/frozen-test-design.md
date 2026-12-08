# 2026-11-03 冻结候选测试与逐题诊断预声明

用户授权分析27B/DeepSeek直答差异、27B scaffold BigToM和救回/损害案例，与历史比较并Git提交，允许原开发测试集评估，12小时后验收。

## 固定评估

唯一新run frozen-test-20261103-01。原3705题hidden文件（已观察开发测试，不宣称新盲测），七个有效条件全部评估：2B/9B/27B/DeepSeek直答；20261102验证筛查实际选中的9B/27B/DeepSeek round3。2B自构建交付失败，无测试候选，不代选或重新构建。实际候选SHA在run manifest钉住；不按测试分数替换9B round3为round2。

原Vanilla/完整选项、原Strict主指标与Content/Format诊断、4096输出/temp0/thinkingfalse、4线程；2B BF16/8192上下文。没有Teacher生成/修改/选择调用。代码直接求解和Student调用如实记录，原始回答和最终输出分开。与历史只比较相同题目/预算/评分的记录，配置/反馈/构建和执行边界都披露，不能因历史分差单独归因反馈。

总活跃上限39600秒（11小时），各阶段受同一deadline控制；API/模式/usage故障完整保存并停止，不重试/换模型，不把故障计0。每请求前置payload、完整raw response/usage及逐题fsync journal。已完验证不重跑。启动前核验源manifest/真实选择来源/冻结源码/数据与运行合同AST，运行后根运行文件冻结。

## 离线分析

先核对全部195验证行，拆分27B与DeepSeek内容差和格式差，所有分歧案例建立完整双侧Trace索引。对27B BigToM的60题按belief/goal/action、aware/unaware分层并检查全部救回/损害、代码分支和原始Student响应。对新旧候选同一验证题做成对比较；历史3705与本次3705另表，不与195混算。完整记录模式/触顶/调用次数、原返回与原评分，数据标签冲突只记录、不改标签。冻结测试期间的观察不反馈Teacher、不改候选。

成对差异以四基准等权宏平均为主，题目计数单列。测试完成后可做20000次按source.group_id的配对cluster bootstrap，探索性pointwise95%区间，不多重校正；单次Builder构建不支持稳定性结论。全量机器核验与人工实际阅读范围分别披露，不声称逐字人工审阅全部长回答。
