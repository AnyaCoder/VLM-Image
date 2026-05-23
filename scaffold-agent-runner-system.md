# Scaffold Agent Runner 系统流程说明

本文档说明 n8n 工作流 `Scaffold Agent Runner` 代表的整套系统是怎么运转的，重点放在状态流转、模型职责、工具调用约束，以及失败后的恢复路径。

相关对象如下：

- 工作流名称：`Scaffold Agent Runner`
- 工作流 ID：`a3whZVUFoCsyPfIY`
- 入口 webhook：`http://10.126.56.7:5678/webhook/9603fb68-94d1-4921-b076-1bfae2da87d8/chat`
- 显式工具召回服务：`http://10.126.62.90:8303/retrieve`
- 核心运行库：[packages/n8n-runner-utils](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils)
- LLM prompt 文件夹：[prompts/scaffold-agent-runner](/data/AnyaCoder/PythonProject/VLM-Image/prompts/scaffold-agent-runner)

## 这套系统在解决什么问题

这不是一个“把任务扔给模型，然后等它自己决定一切”的 agent。它更像一个受控的执行框架：模型负责提出下一步，Code 节点和 runner library 负责保存状态、校验输出、执行工具、推进流程。

这套设计的出发点很直接：小模型或者不稳定的模型，在多步任务里最容易犯的错不是“不会算”，而是流程不稳。常见问题有：

- 计划里漏掉中间步骤
- 直接跳到结论
- 明明缺输入，却硬猜
- 一步里塞多个动作
- 工具明明可用，却输出一个看起来像答案的文本
- 已有结果明明是结构化状态，却被模型当成模糊记忆

所以这里把 agent 拆成了几个很窄的角色：

- `Planner` 只拆步骤
- `Planner Reflection` 只审查计划结构
- `Tool Agent` 只为当前步骤提一次动作
- `Repair Agent` 只修正上一轮不合法的提案
- `Code + runner utils` 负责真正的状态推进和工具执行

这套设计不是去赌模型临场发挥，而是先把轨道铺好，再让模型在轨道里行动。

## 总体结构

从 n8n 结构上看，这条工作流可以分成五段：

1. 输入与初始化
2. 计划生成与计划审查
3. 当前步骤选择与工具候选召回
4. 单步动作提案、校验、修复、执行
5. 状态推进、gate 判断，以及继续 / 重规划 / 收尾

如果把主路径压成一行，流程大致是这样：

```text
Chat Trigger
  -> Init Scaffold State
  -> Planner Context
  -> Planner
  -> Planner Output
  -> Planner Reflection
  -> Planner Review
  -> Select Current Step
  -> Build Tool Recall Request
  -> Recall Tool Candidates
  -> Apply Tool Recall
  -> Has Active Image?
  -> Tool Agent
  -> Validate Agent Proposal
  -> Proposal Status
     -> accepted: Execute Decision -> Advance Success -> Gate
     -> repairable: Repair Agent -> Validate Repair Proposal -> Repair Status
     -> blocked: Advance Blocked -> Gate
  -> Gate Switch
     -> continue: Select Current Step
     -> replan: Planner Context
     -> ready: Final Answer
```

这条链路里有三个回路：

- 计划回路：计划不合格就回到 `Planner`
- 提案回路：当前动作不合格就进入 `Repair Agent`
- 执行回路：当前步骤完成后，`Gate` 决定是继续、重规划，还是结束

## 输入阶段

入口节点是 `When chat message received`。它接受两类输入：

- 文本任务，放到 `chatInput`
- 可选图片文件，供图像相关步骤使用

`Init Scaffold State` 会做三件事：

1. 读取用户输入文本
2. 如果有图片，把图片转成 data URL
3. 创建统一状态对象，并把工具目录写进去

初始化时会调用这几个 helper：

- `selectInputImage`
- `buildImageRequest`
- `createScaffoldState`
- `createToolCatalog`

初始化后的状态里，最重要的几块是：

```text
request
  text
  image

agent
  step
  max_steps
  plan
  results
  memory
  flags

runtime
  image_context
  tool_selection
  action_grounding
  decision
  planning
  reflection
  tool_run
  gate

catalog
  tools

scaffold
  current
  proposal
  validation
  planner
```

这里的思路是把“长期状态”和“当前轮状态”分开：

- `agent` 下面放跨步骤累积的信息，比如计划、历史结果、trace、错误记忆
- `runtime` 下面放当前这一轮临时产生的信息，比如候选工具、当前动作、工具执行结果
- `scaffold` 下面放当前步骤的结构化语义、最近一次 proposal、proposal 校验结果

后面所有节点基本都围绕这个对象读写，不再各自拼装零散字段。

## 计划阶段

### Planner Context

`Planner Context` 负责把当前状态整理成 Planner 能直接使用的输入。它尤其会提供这些反馈：

- 当前原始任务
- 上一版计划
- 是否需要重规划
- 最近一次计划失败的原因
- 最近的执行轨迹

这样做的目的不是让 Planner 每次都从零开始，而是让它在已有计划大体正确时尽量做局部修正。

### Planner

`Planner` 的职责非常窄：把任务拆成一组按依赖排序的步骤。它不负责选工具，不负责填参数，也不负责直接算答案。

Planner prompt 对计划有几个硬性要求：

- `proposed_plan` 必须覆盖整个任务
- 不能包含“给出最终答案”这类收尾步骤
- 每一步都要产生新的可消费状态
- 一步只能做一个原子动作
- 后一步如果依赖前一步，必须显式写成 `Step N 的结果`
- 不允许用“上一步结果”“前两个结果”这种模糊指代

这里最关键的一条是：**计划的每一步都必须推进状态。** 计划里不能出现只是在重复常量、重复已有结果、或者单纯总结的步骤。

### Planner Output

`Planner Output` 不是简单把模型输出抄回状态，而是先用 `applyPlannerOutput` 做一层确定性检查。

它至少会检查：

- 步骤格式是否符合 `Step N. ...`
- 编号是否连续
- 步骤内容是否为空
- 如果是算术步骤，是否能解析成一个 grounded 的单步运算

如果这一步失败，不会立刻终止，而是把失败原因写回状态，供后续重规划使用。

### Planner Reflection

`Planner Reflection` 只做结构审查，不代替 Planner 重写计划。

它关心的是：

- 编号是否连续
- 每步是不是单步动作
- 依赖是否显式
- 有没有漏掉必要中间状态
- 有没有某一步根本不推进状态

它主要拦截那种“表面像计划，实际上没法执行”的输出。

### Planner Review

`Planner Review` 会把 reflection 结果再写回统一状态。

如果计划通过，系统进入执行阶段。
如果计划需要调整，系统保留重规划原因，再回到 `Planner Context`。
如果已经达到最大重规划次数，后续 `Gate` 会把状态切到 `ready`，最终返回无法继续。

## 当前步骤选择与语义解析

计划通过后，系统不会立刻让模型自由选工具，而是先把“当前步骤到底是什么”解析清楚。

这部分逻辑主要在：

- [current-step.js](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/current-step.js)
- [tool-registry.js](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/tool-registry.js)
- [step-language.js](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/step-language.js)

`Select Current Step` 会做这些事：

1. 找出尚未完成的第一个步骤
2. 解析这一步的语义
3. 识别这一步引用了哪些历史 step result
4. 解析这一步是否属于某个已知工具类型
5. 如果当前步骤和图片有关，解析当前可见图像上下文
6. 为这一步生成初始的候选工具和受限动作集合

解析后的结果会写进 `scaffold.current`。例如算术步骤里，系统不只知道原文是 `Step 1. 计算 33 * 45`，还会知道：

- 这一步是 `arithmetic`
- 左操作数是字面量 `33`
- 右操作数是字面量 `45`
- 运算符是 `*`
- 偏好的工具是 `calculator`

从这里开始，后面的 LLM 已经不是面对一段原始自然语言，而是在面对一份被拆开的、带结构约束的“当前步骤说明”。

## 显式工具召回

当前步骤确定以后，系统会走一条显式的语义召回链路：

- `Build Tool Recall Request`
- `Recall Tool Candidates`
- `Apply Tool Recall`

这里的设计原则很明确：**召回是工作流里的可见步骤，不藏在 runner 内部。**

### Build Tool Recall Request

这个节点会构造一个 retrieval request，内容包括：

- 原始任务
- 当前步骤文本
- 当前步骤类型
- 当前可见图像来源
- 当前可用的未消费结果摘要

然后把工具文档一起打包进请求。当前工具文档在：

- [calculator.md](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/tool-docs/calculator.md)
- [crop_image.md](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/tool-docs/crop_image.md)

### Recall Tool Candidates

这个节点通过 HTTP 请求访问 embedding 服务。工作流里显式配置的是 `10.126.62.90:8303`。

召回结果是一个按语义相似度排序的 top-k 列表，比如：

- `calculator(0.6601)`
- `crop_image(0.3702)`

### Apply Tool Recall

这个节点不会直接相信召回分数，而是把召回结果写回状态里的 `runtime.tool_selection`。

它的作用是：

- 给模型一个更短的候选范围
- 保留一个文本化的候选工具上下文
- 继续和本地工具 grounding 结果合并

也就是说，这里的语义召回不是最终裁决，它只是给后面的 Tool Agent 减少搜索空间。

## 受限动作 grounding

语义召回只是候选工具筛选。真正把模型进一步约束住的是 `action_grounding`。

它来自工具 adapter 自己的 `buildGrounding`。当前最明显的是 `calculator`：

- 如果当前步骤能解析成单步算术
- 而且所需操作数都已经 grounded
- 系统会直接给出一个完整选项，例如：

```json
{
  "code": "CALL_CALCULATOR",
  "decision": "call_tool",
  "consumes_step_ids": [],
  "next_action": {
    "tool_name": "calculator",
    "tool_args": {
      "operation": "multiply",
      "a": 33,
      "b": 45
    }
  }
}
```

这意味着模型不需要再“猜应该怎么调用 calculator”，它只需要选择这个已经 grounded 的选项。

这一步的意思很明确：不是把所有控制权都交给模型，而是让模型在一组已经落地的动作里选当前最合适的一个。

## Tool Agent 阶段

在经过显式召回和 grounding 以后，系统才进入 `Tool Agent`。

这里有两条分支：

- `Tool Agent (No Image)`
- `Tool Agent (Image)`

两者的输入不同，核心规则类似。区别只在于 image 版本多了一个可信输入源：当前可见图像。

Tool Agent 的职责只有一个：**针对当前步骤提出一次且仅一次下一动作。**

它可以输出的结果本质上只有三类：

- `call_tool`
- `skip`
- `blocked`

其中约束最重要的几条是：

- 只处理当前步骤，不能跳到未来
- 如果缺必要输入，必须 `blocked`
- 如果当前步骤会生成新状态，必须 `call_tool`
- 只有当当前步骤只是报告现有 grounded 状态时，才允许 `skip`
- 如果 prompt 里已经给了受限动作选项，优先从选项里选

这样一来，模型仍然保留决策权，但已经不能随便发明中间值，也不能把多步推导塞进一次输出。

## Proposal 校验与 Repair 阶段

Tool Agent 输出以后，不会直接执行，而是先进 `Validate Agent Proposal`。

这一步由 `validateProposalFromPayload` 处理，主要做三类检查。

### 1. 受限动作选项是否被正确使用

如果当前步骤有 grounding 选项，而模型没有使用 `selected_option_code`，就会被判成 `repairable`。

这说明系统的态度很明确：既然已经有了确定的 grounded 选项，模型就不能绕开它自由发挥。

### 2. proposal 结构是否合法

例如：

- `skip` 但没有 `skip_result.answer`
- `call_tool` 但没写工具名
- decision 本身不完整

这类情况不会直接终止，而是进入修复。

### 3. 工具是否真实可执行

系统会检查：

- 工具名是否在当前目录里
- 工具名是否在候选目录中
- 这个工具是否真的有 adapter

如果不成立，也会变成 `repairable`。

### Repair Agent

当提案可修复时，流程进入：

- `Repair Agent (No Image)` 或
- `Repair Agent (Image)`

Repair Agent 的角色也很窄：只修当前步骤上一轮输出，不改计划，不做额外推导。

它优先根据：

- `validation.reason`
- `validation.repair_hint`
- 当前已有的 grounded 输入

来产出一个合法的单步动作。如果还修不好，流程会进入 blocked 分支。

## 执行阶段

通过校验后，系统才会进入 `Execute Decision`。

这一层有两种执行方式：

### skip

如果 decision 是 `skip`，系统不会调用外部工具，只会把 `skip_result.answer` 包成一个伪工具输出，写进 `runtime.tool_run`。

### call_tool

如果 decision 是 `call_tool`，系统会按 `decision.action` 找到对应 adapter，再调用它的 `execute`。

当前工具实现有两个：

- [calculator.js](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/tools/calculator.js)
- [crop-image.js](/data/AnyaCoder/PythonProject/VLM-Image/packages/n8n-runner-utils/tools/crop-image.js)

其中：

- `calculator` 只做一次算术操作
- `crop_image` 只做一次矩形裁剪

工具执行如果报错，错误不会直接把整个工作流炸掉，而是被写入 `runtime.tool_run.error`，留给后面的状态推进和 gate 处理。

## 状态推进

执行结束后，会进入两个可能的节点：

- `Advance Success`
- `Advance Blocked`

### Advance Success

成功分支会做几件事：

1. 当前 step 计数加一
2. 把当前步骤加入 `plan.completed`
3. 把被消费的旧结果从 `unconsumed` 中移走
4. 把这一步的新结果压回 `unconsumed`
5. 更新 `summary`、`last_observation`、`trace`

这里有个关键点：**结果不是简单追加，而是显式消费再写入。** 后续步骤看到的是“当前仍可用的状态集合”，不是一串越来越长的历史日志。

### Advance Blocked

blocked 分支不会伪装成成功。它会明确记录：

- 卡在第几步
- 当前 blocked 原因
- `needs_replan = true`
- `replan_count + 1`

同时把这次失败写进 `trace` 和 `last_observation`。

失败不会被吞掉，而是会变成后续 replan 的输入。

## Gate：整个流程的总路由器

`Gate` 是整个执行阶段的收口点。它的职责不是做智能判断，而是根据当前状态做非常直接的流程分流。

它会检查以下情况：

1. Planner 已经 blocked
2. 当前 decision 是 blocked
3. 已达到 `max_steps`
4. 当前状态要求 replan
5. 已经没有剩余步骤
6. 否则继续执行下一个步骤

最终会产出三种状态：

- `ready`
- `replan`
- `continue`

然后由 `Gate Switch` 决定走向：

- `ready` -> `Final Answer`
- `replan` -> 回到 `Planner Context`
- `continue` -> 回到 `Select Current Step`

这就是这条 workflow 的主循环。

## Final Answer 如何生成

`Final Answer` 的逻辑很保守。

如果当前状态已经明确 blocked，它直接返回：

```text
无法继续：<原因>
```

如果 Planner 已经被判定无法继续，也直接返回同样结构的错误。

否则它会从 `agent.results.unconsumed` 里取结果：

- 优先取最后一个数值结果
- 否则取最后一个文本结果

它不会在最后再让模型补做推理，也不会让模型“顺手整理一下最终答案”。最终回答直接来自真实状态，不来自收尾阶段的自由发挥。

## 工具、模型和确定性逻辑各自负责什么

这套系统之所以稳定，不是靠某一个节点特别强，而是因为三种机制分工很清楚。

### 1. LLM 负责提出候选动作

LLM 主要负责：

- 规划步骤
- 审查计划
- 针对当前步骤提一次动作
- 在规则允许的范围内修复 proposal

### 2. 工具 adapter 负责提供结构化能力

工具 adapter 负责：

- 描述工具定义
- 判断某一步是否可能匹配这个工具
- 把某一步的自然语言语义转成 grounded 选项
- 真正执行工具
- 从工具输出里提取可回写状态的 value

### 3. Code 节点和 runner utils 负责确定性控制

这部分负责：

- 状态标准化
- proposal 校验
- 结果消费与写回
- gate 分流
- replan 触发
- 最终答案拼接

把这三者拆开之后，模型就不再是唯一控制器。它是流程中的一个参与者，但不是流程本身。

## 为什么这里既用了 prompt，也用了硬约束

如果只靠 prompt 堆约束，模型一旦偏一下，就很难保证后续都不出问题。

如果完全靠确定性编译式流程，又会把 agent 变成非常窄的脚本，迁移性太差。

这条 workflow 选的是中间路线：

- 用 prompt 指导模型理解当前阶段的任务
- 用结构化 schema 限制输出形状
- 用 grounded option 限制动作空间
- 用统一状态对象限制可读取信息
- 用校验与 repair 回路做恢复

这样还保留了一定的泛化能力，但把最容易失控的部分收住了。

## 现阶段的扩展方式

如果要给这套系统加新工具，正确切入点不是在 workflow 里继续堆条件，而是补齐下面几层：

1. 在 `packages/n8n-runner-utils/tools/` 下增加新的 adapter
2. 给这个工具补一份 `tool-docs/*.md`
3. 在 adapter 里实现：
   - `definition`
   - `matchesStep`
   - 可选的 `enrichSemantics`
   - 可选的 `buildGrounding`
   - `execute`
   - 可选的 `extractValue`
4. 让 n8n workflow 继续通过已有的召回链路和 proposal 校验链路消费它

如果新工具能提供明确的 grounded option，这套系统就会稳定很多。因为那意味着模型不是在“猜怎么调用工具”，而是在已有动作中做选择。

## 一个具体例子：算术任务是怎么跑完的

以输入 `计算 33 * 45 + 39 * 87 + 52` 为例，系统内部大致会走成这样：

1. Planner 生成四步计划
   - `Step 1. 计算 33 * 45`
   - `Step 2. 计算 39 * 87`
   - `Step 3. 计算 Step 1 的结果 + Step 2 的结果`
   - `Step 4. 计算 Step 3 的结果 + 52`
2. `Select Current Step` 选中 `Step 1`
3. `calculator` adapter 把它 grounding 成一个现成选项
4. 语义召回把 `calculator` 排在前面
5. Tool Agent 选择 `CALL_CALCULATOR`
6. proposal 校验通过
7. `Execute Decision` 调用 calculator，得到 `1485`
8. `Advance Success` 把 `1485` 写成 `Step 1` 的结果
9. `Gate` 判断还有剩余步骤，于是进入下一轮
10. 重复以上过程，直到最后得到 `4930`
11. `Final Answer` 返回 `4930`

这整个过程里，模型并没有直接输出 `4930`。答案是通过多轮状态推进得到的。

## 总结

`Scaffold Agent Runner` 本质上是一个把 agent 行为拆细、压窄、再串起来的工作流。它默认模型会在长链任务里犯错，所以把关键约束前置了：

- 计划必须显式依赖
- 当前步骤必须先结构化
- 工具要先召回，再 grounding
- proposal 必须校验
- 校验不过先修复
- 执行结果必须进入状态
- 是否继续由 gate 决定

这样一来，系统每一轮都只问一个问题：**当前步骤，在当前可见状态下，下一步到底是什么。**

这个问题一旦被压到足够小，模型就更容易稳定，工作流也更容易维护。
