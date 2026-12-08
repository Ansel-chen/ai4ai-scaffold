# 八组195题验证筛查预声明

2026-11-02，用户明确授权五项补测，随后确认补齐9B/DeepSeek直答195题。唯一父run paired-validation-20261102-01。

## 范围

原195验证题（Big60/Hi60/MM30/Mu45）；不运行3705题测试。四Builder各从STUB，原同一TASK/六文件工具/paired-validation-v1；最多3轮、总构建14400秒、单轮1800秒、最终选择300秒。各自模型自主选择已验证checkpoint，直接使用该checkpoint的原验证成绩，不重复答195题来挑更高分。2B直接组复用本次self Builder真实round0作为来源，四Builder仍各自重新测自己的round0。

这是反馈迭代和选择数据上的快速筛查，不是独立测试、反馈因果消融或多次独立Builder稳定性实验。旧2K构建/旧反馈和已观察测试日志不继承、不进入Teacher输入。原候选不改，Codex只维护编排/接口。

## 模式与预算

直答4模型及scaffold使用的2B：原Vanilla/4096输出/temp0/thinkingfalse。2B Student8192上下文，9B直答服务131072，27B API客户端131072，DeepSeek1048576，模型上下文/总计算并不相同。

2B/9B编码：32768输出/131072上下文/thinkingtrue/原Qwen编码采样0.6,.95,20,min_p0,presence0,repetition1。27B API同采样请求，thinking_budget16384＋max_tokens16384，总分配32768，上下文客户端131072（API文档容量更大），分配方式不同于本地灵活总cap。DeepSeek编码65536/1048576/thinkingtrue/high。CLI重复工具保护、禁止自动摘要和新会话策略保留。

## 顺序、停止和日志

先27B直答→9B直答→DeepSeek直答，再2B self→9B→27B→DeepSeek Builder。DeepSeek推理前只读余额gate，不充值。每个API请求前保存payload，完整response/stream/usage保存；每题追加并fsync journal。直接组journal是原answer_one行，最终predictions将student_*字段规范化为model_*，两者按相同id/真实API核对。

API/模式/usage等宿主故障保存attempt并停止，不吞普通0，不自动重新付费尝试或换模型。普通候选/CLI工具保护失败按原轮数保存，模型仍可选round0；回退必须明确。触顶按真实length/usage记录，不称死循环。只启动一个父段，不重复已完成子组。

## 报告与审计

各基准Strict/Content与等权macro，候选实际轮次/失败/selection来源、相对同run round0配对差、真实Student调用与无调用比例、API预算/触顶、冻结源码/数据/TASK/模型配置hash。确认父进程和自有服务退出再完成审计。无单元测试、无Git提交，旧脏文件备份位于runs/paired-validation-preparation-20261102-01。用户暂停/重启时按PID+start_ticks停止、保留完整及未完请求/streams/journals再逐SHA归档，不能自动重启。

## 准入

AST及195真实验证输入请求投影核对通过；原prompt/评分/执行函数AST与修改前相同。27B经真实Qwen Code完成通用文件工具交付，3个真实API请求、HTTP成功、思考/stream/usage完整，成功编辑可重放；这是接口准入，不是scaffold候选或正式得分。记录在准备目录qwen27-cli-admission。

## 账户阻断与用户新范围

原八组父段首批27B请求4次均HTTP400 Arrearage，0成功完成，已停止并逐SHA归档。用户明确改为先独立跑其余六组；当前父段为paired-validation-six-20261102-01，27B两项deferred、不发百炼生成请求。统计只取本轮六组，随后若用户恢复账户，只新增27B两项，不重复已完成组。
