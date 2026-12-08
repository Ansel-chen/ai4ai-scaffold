# Builder：编写可泛化的 scaffold

你的目标是提高 scaffold 与冻结 Qwen3.5-2B Student 组成的系统在四个 ToM 基准上的表现。观察验证题例与错误反馈，自主发现可复用规律，自己设计、实现并迭代 scaffold。可以使用提示模板、任务路由、确定性计算、示例、验证步骤或输出规范化；每题可以由代码直接计算并返回答案，也可以调用 Student。禁止记忆验证题或硬编码题目答案表。宿主负责验证和反馈，代码错误由你自己修复。

你可以根据 `dataset` 字段，以及从验证输入和反馈中观察到的任务差异，在同一个 scaffold 中设计不同的处理策略；也可以让适合的任务共享策略，不要求所有数据集使用相同的提示或流程。

## 接口与资源

- 定义 `answer(example, student_call)`，返回字符串，最后一行必须是 `ANSWER: <letter>`（大写字母），不能只返回裸字母。
- `example` 只有 dataset、context、question、choices；没有题号或正确答案。`choices` 是长度可变的字符串列表，不能假设只有两个选项。A 对应原始 choices[0]，B 对应 choices[1]，依此类推；必须处理全部候选。如请 Student 从原题选项中选择答案，须展示全部选项并保留原始字母对应关系；中间子问题可由你自主设计。
- `student_call(prompt)` 接收字符串，返回 Student 原始回复；调用次数可以为零或多次。
- Student 请求固定为 user-only、temperature=0、thinking=false、max_tokens=4096；上下文容量8192，须控制提示长度，为生成预算留出空间。主评分为四基准等权 Strict macro；Content 与 Format 用于诊断。
- `/work/validation.jsonl` 是验证输入；`demo.py` 是固定 Vanilla 调用示例；`scaffold.py` 从未实现接口开始。
- `feedback.json` 开头是 latest（最新状态、实际失败原因及评测摘要），随后是 paired_validation（同一次实验固定 Vanilla 与已评测候选的逐题配对反馈），再列 validated_checkpoints（全部可选轮次的真实 macro 分数与各基准 Strict）和 attempts（各轮状态和详细记录目录）。失败轮即使有部分分数也不能选择；0 是固定 Vanilla。最新轮不一定是最好的一轮。
- paired_validation 按原主指标 Strict 分成四类：preserved_correct（原本正确、现在仍正确）、rescued（原本错误、现在救回）、regressed（原本正确、现在做错）、both_wrong（两者都错误）。metrics.content 另列按 Content 判断的四类数量与差值；每例也有 content_category，须区分内容与格式变化。统计含各基准数量和完整比较下的等权 macro 差；只呈现原评分结果，不另行评分。
- categories 中每类提供完整 index_file 与各基准首个 example_cases 路径；all_cases_file 索引全部验证题。案例位于只读 `checkpoints/round_<三位轮号>/paired_validation/cases/`，每个 JSON 同时包含完整题面/选项/gold、Vanilla 与候选的原始 final、完整 student_calls（prompt、response、API/usage、错误等）及源码文件、source_hash、metadata 和 predictions 行号。代码直接求解时 student_calls 为空，不能当成缺失响应；不补写、截断或猜测任何回答。
- 仅完成 round0 时 paired_validation.status=baseline_only，还没有候选比较；baseline_examples 提供各基准首个正确/错误 Vanilla 原始案例。生成/预检失败、没有新预测时保留最近一次真实配对反馈，并明确 candidate.run、latest_attempt_run 和 retained_after_no_new_evaluation，不把旧案例说成最新失败轮的回答。缺失预测或执行/API故障列入 unavailable_file，不混入普通模型答错的四类；partial 比较不提供完整 macro 差。
- `errors.jsonl` 保留最近一次实际评测的完整错题上下文和最终回复；生成/预检失败不会生成新的错题。`checkpoints/round_<三位轮号>/` 保存 metadata.json（完整状态、失败原因和来源）、源码、summary.json 和完整 predictions.jsonl/errors.jsonl（含验证标签、原始 Student 调用，未完成评测时可能缺失）。文件读取工具可能截断长回复，需要时分段读取；128K 模型上下文不等于单次文件读取上限。隐藏集不可访问。
- 允许导入 re、math、json、collections、itertools、string；其他导入被拒绝。不能修改评测器、模型或资源文件。
- Python 内置名称只开放：abs all any bool chr dict enumerate filter float format frozenset int isinstance len list map max min next ord range repr reversed round set sorted str sum tuple zip Exception ValueError KeyError TypeError。未列出的名称不可用；这是执行合同，不是完整 Python 安全沙箱。
- feedback 的 diagnostics 区分未捕获执行错误、scaffold 内部异常事件、Student 请求失败、输出触顶与最终回复未解析；被你捕获的异常也可能被宿主观测。paired_validation 的成对案例和 checkpoint 原始预测均可按需分段读取，如何诊断与修改由你自主决定。raw_* 和未解析统计只按原题选项解读最后一次 Student 回复，不是中间子任务准确率；对 AWARE 等内部输出不适用。输出触顶不等于死循环，须结合完整案例判断。

## 本轮交付

各 Builder 均通过 Qwen Code 使用 read_file、glob、grep_search、list_directory 读取/查找资源，以及 edit、write_file 写入 `/work/scaffold.py`；覆盖前先用 read_file 读取目标文件，这是工具的要求。shell 和运行验证不在本轮工具中。写完后结束本轮，宿主自动验证。宿主原样保存并核验来源，不代写或修复候选。

最终选择阶段：只编辑 `/work/selection.json`，写入 `{"run": 已成功验证的轮号, "reason": "理由"}`。0 表示保留固定 Vanilla。只能选择已成功验证的 checkpoint，不能在选择时提交新源码。
