# RealWork Mirror 系统说明

本文档描述 n8n 工作流 `RealWork Mirror` 的系统思想、运行流程和维护边界。

- 工作流 URL: `http://10.126.56.7:5678/workflow/5BmcNk9UIf3CoMMB`
- 工作流 ID: `5BmcNk9UIf3CoMMB`
- n8n 工作流名称: `RealWork Mirror`
- 创建时间: `2026-05-16T15:55:07.934Z`
- 最近更新时间: `2026-05-17T13:07:32.739Z`
- 当前状态: inactive
- MCP 结构检查时间: `2026-05-21`

## 核心思想

`RealWork Mirror` 不是单轮问答工作流，而是一个受控的 agent runner。它把任务拆成计划、工具决策、工具审查、工具执行、状态推进和最终回答几个阶段，再用统一状态对象把每一轮串起来。

它的目标很明确：尽量约束模型在复杂任务里的随意发挥。LLM 不直接执行完整任务，也不直接跳到答案，而是在每个阶段只做一件事：

- `Planner Agent` 只负责拆解任务，不选工具、不填参数、不计算。
- `Planner Reflection Agent` 只负责审查计划质量，不改写完整计划、不直接执行任务。
- `Tool Agent` 只负责针对当前步骤提出一次工具调用，或者明确 blocked。
- `Tool Reflection Agent` 只负责审查这一次工具调用是否可执行、是否严格匹配当前步骤。
- `Answer Agent` 只在结束条件满足后整理最终回答，不补做计算、不脑补缺失结果。

这种拆法把“思考”“行动”“审查”“记忆”“收尾”分开了。LLM 负责判断，真正推进状态的是 Code 节点和 `n8n-runner-utils`，所以每一步都能被记录、校验和回路控制。

## 结构检查摘要

通过 n8n MCP 读取到的工作流结构如下：

- 节点总数: 44
- 连接数: 37
- 启用节点: 44 个节点在结构读取中均未禁用
- 主要节点类型:
  - Chat Trigger: 1
  - Code 节点: 15
  - IF 节点: 2
  - Switch 节点: 2
  - LangChain LLM Chain: 6
  - OpenAI Chat Model 节点: 6
  - Structured Output Parser: 6
  - Sticky Note: 6

MCP validation 返回 `valid: true`，没有 error，但有 41 个 warning。主要 warning 类型包括：

- 多数 Code 节点可能抛错，建议补充现代 n8n error handling。
- 多个 LLM model 节点没有 error handling。
- `Has Image ?` 表达式使用 optional chaining，MCP 提示 n8n expression 中可能不支持 `?.`。
- 多个 model/schema 辅助节点被标记为 “not reachable from any trigger node”，这是因为它们通过 `ai_languageModel` / `ai_outputParser` 连接到 LLM chain，不是主 `main` 数据线上的节点。
- MCP 认为工作流存在较长线性链路，建议后续考虑拆成子工作流。

这些 warning 不代表流程跑不起来，但已经说明这条工作流快到需要拆模块、补错误处理的程度了。

## 部署与运行环境

仓库中的 `docker-compose.yml` 显示当前部署方式是 n8n 2.16.0 加外部 task runner：

- n8n 服务镜像: `n8nio/n8n:2.16.0`
- 访问地址: `http://10.126.56.7:5678`
- 时区: `Asia/Shanghai`
- runner 模式: external
- JavaScript runner 最大并发: 1
- runner task timeout: 900 秒
- 数据保存: Docker volume `n8n_data`

`n8n-task-runners.json` 中允许 JavaScript Code 节点使用：

- built-in: `crypto`
- external: `axios`, `jimp`, `n8n-runner-utils`

其中 `n8n-runner-utils` 是本工作流的核心状态工具包，位于 `packages/n8n-runner-utils`。它提供统一状态模型、计划读写、工具选择、工具结果、trace、gate 和结果消费等 helper。

## 统一状态模型

这里没有把上下文散在各个节点的临时字段里，而是统一收进 state。`normalizeState` 之后的主结构是：

```text
request
  text
  image
    data_url
    name

agent
  step
  max_steps
  plan
    steps
    current
    completed
  results
    unconsumed
    final
  memory
    trace
    summary
    last_observation
    last_error
    failed_action_signatures
  flags
    needs_replan
    replan_count

runtime
  tool_selection
    candidate_names
    context
  decision
    type
    action
    action_input
    blocked_reason
  reflection
    note
  tool_run
    status
    output
    error
  gate
    status
    reason

catalog
  tools
```

这个状态模型体现了两个关键设计：

1. `agent` 保存跨步骤的长期状态，例如计划、结果、记忆和重规划标记。
2. `runtime` 保存当前轮的临时决策，例如候选工具、工具调用、工具执行结果和 gate 状态。

工具结果进入 `agent.results.unconsumed`。后续步骤如果消费了某些结果，`Observe + State Update` 会按 `consumes_step_ids` 移除旧结果，再把当前步骤的新结果压进去。这样中间值的流向是显式的，模型也没法把“上一步结果”“前两个结果”这类模糊说法随便映射到历史值上。

## 工具目录与实际工具

`Tools Statement` 声明了两个工具：

- `calculator`
- `crop_image`

`calculator` 的设计非常窄，只允许一次算术操作：

- unary: `identity`
- binary: `add`, `subtract`, `multiply`, `divide`

它明确禁止传入复合表达式，例如 `647 * 198`、`56 / 14`、`x + y` 或 `previous_result`。多步计算必须被 Planner 拆成多个 Step，再由 Tool Agent 分多轮调用工具。

`crop_image` 在工具目录中被声明为可用的图像裁剪工具，但 `Tools Definition` 中当前明确抛错：

```text
crop_image is declared but not implemented in the current runner helper flow
```

所以现在虽然有图像输入分支，也声明了图像工具，但真正能跑通的只有 `calculator`。任务一旦需要裁剪图像，流程就会走向失败、观察、重规划，或者最后直接 blocked。

## 总体流程

工作流主流程可以概括为：

```text
Chat Trigger
  -> Tools Statement
  -> Img2Base64
  -> Init Agent State
  -> Planner Context
  -> Planner
  -> Planner Output
  -> Planner Reflection
  -> Apply Reflected Plan
  -> Plan OK
  -> Pick Current Subtask
  -> Select Tool Context
  -> Has Image ?
  -> Tool Agent
  -> Tool Reflection Context
  -> Tool Reflection
  -> Validate Tool Reflection
  -> Route Tool Decision
  -> Tools Definition
  -> Observe + State Update
  -> Final Gate
  -> Switch
     -> ready: Answer Agent -> Answer Context -> Final Answer
     -> continue: Pick Current Subtask
     -> replan: Planner Context
```

从控制流上看，整条链路有三层闭环：

- 计划闭环: `Planner -> Planner Reflection -> Apply Reflected Plan -> Plan OK`
- 工具闭环: `Tool Agent -> Tool Reflection -> Validate Tool Reflection -> Tools Definition`
- 执行闭环: `Observe + State Update -> Final Gate -> Switch`

`Final Gate` 是总路由点。它根据计划是否完成、工具是否失败、是否达到最大步数、是否需要重规划来决定下一步。

## 阶段 1: 输入与初始化

入口节点是 `When chat message received`，允许上传文件，文件 MIME 类型为 `*`。

随后 `Tools Statement` 把工具目录写进当前 item。这个目录既给模型做选择，也给后面的 schema 校验使用。

`Img2Base64` 会读取 chat trigger 上的 `files`，寻找 `fileType === "image"` 的文件。找到图片后，它用 `$helpers.getBinaryDataBuffer` 读出 binary，再转成 `data:<mime>;base64,...` 写进 `imageDataUrl`。如果没有图片，则设置：

```text
hasImage: false
imageDataUrl: ""
```

`Init Agent State` 调用 `createInitialState` 创建统一 state：

- `request.text` 来自 `chatInput`
- `request.image.data_url` 来自 `imageDataUrl`
- `max_steps` 固定为 8
- `catalog.tools` 来自 `Tools Statement`

从这里开始，后面的节点基本都围绕这个 state 读写，不再直接碰原始输入。

## 阶段 2: 规划与重规划

`Planner Context` 会把当前 state 整理成 Planner 能直接使用的反馈：

- previous plan
- reflection note
- replan reason
- 是否存在反馈

`Planner` 负责把原始任务拆成完整、原子化、可执行的步骤列表。它的 prompt 限制很硬：

- 只能输出结构化 JSON。
- `proposed_plan` 必须覆盖整个任务。
- 每一步必须以 `Step N. ` 开头，编号从 1 连续递增。
- 每一步必须是单步、可验证、依赖清晰的子任务。
- 如果某一步依赖前面步骤，必须显式引用对应 Step 编号。
- 不能使用“上一步结果”“前两个结果”“该结果”等模糊指代。
- 不能为单个常量或单个指代量创建无意义步骤。
- 如果收到已有计划和反馈，应在 previous plan 上做最小必要修改，而不是完全重写。

`Planner Output` 从 LLM 输出中读取 `proposed_plan` 和 `planner_note`，并过滤掉 `最终结果`、`结束`、`给出答案` 这类不是实际执行步骤的项。

`Planner Reflection` 只审计划质量。它不执行任务、不输出答案、不重写完整计划，只输出：

- `reflection_note`
- `replan_reason`

如果计划可接受，`replan_reason` 必须为空字符串；否则就给出一句明确、能落地的重规划意见。

`Apply Reflected Plan` 根据 `replan_reason` 决定是否重规划。重规划最多 2 次：

- 有 `replan_reason` 且未达到上限: 设置 `needs_replan = true`，`replan_count + 1`，并把原因写入 `last_error`。
- 达到上限: 清除 `needs_replan`，继续使用当前计划，并在 reflection note 中记录达到上限。
- 无需重规划: 清除 `needs_replan` 和 `last_error`，接受当前计划。

`Plan OK` 根据 `agent.flags.needs_replan` 路由：

- false: 进入当前步骤选择。
- true: 回到 `Planner Context` 重新规划。

## 阶段 3: 当前步骤与工具选择

`Pick Current Subtask` 调用 `getRemainingSteps` 找出未完成的计划步骤。如果当前步骤还在 remaining 里，就继续沿用；否则取第一个未完成步骤。

`Select Tool Context` 组装工具选择上下文：

- 当前步骤
- 未消费结果
- 原始任务
- 是否有图片

它调用 `buildToolSelection` 从工具目录里选候选工具，最多 3 个。默认评分逻辑是：

- 如果上下文包含数字或算术词，`calculator` 得分较高。
- 只有存在图片且上下文包含图片、裁剪、区域、细节、放大、坐标等关键词时，`crop_image` 才可能进入候选。
- 如果没有图片或上下文不需要图像，`crop_image` 会被强烈降权。

`Has Image ?` 根据 `request.image.data_url` 是否为空，把流程分到图像 Tool Agent 或非图像 Tool Agent。

## 阶段 4: 工具决策与审查

系统里有两个 Tool Agent 分支：

- `Tool Agent (Image)`
- `Tool Agent  (No Image)`

两者做的是同一件事：只针对当前步骤生成一次合法工具调用，或者输出 blocked。

非图像分支更严格，重点卡这些事：

- 不能修改计划。
- 不能跳到未来步骤。
- 不能直接给最终答案。
- 不能脑补工具结果。
- 不能把多个动作合并成一次调用。
- number 参数必须是具体 JSON number，不能是表达式、公式、变量、自然语言或占位符。
- 除原始任务字面量外，任何中间值都必须来自 `未消费结果`。
- 如果当前步骤显式引用 Step X 的结果，则必须从 `unconsumed` 中找到 `step_id = X` 的项。

Tool Agent 输出结构由 `Tool Agent Schema` 限定：

```text
thought
decision: call_tool | blocked
next_action
  tool_name
  tool_args
consumes_step_ids
blocked_reason
```

`Tool Reflection Context` 把 Tool Agent 的输出写回 state：

- `runtime.decision.type`
- `runtime.decision.action`
- `runtime.decision.action_input`
- `runtime.decision.blocked_reason`
- `review.tool_agent_raw`
- `review.consumes_step_ids`

随后 `Tool Reflection` 审查这次工具调用是不是严格服务于当前步骤。它看的就是这些依据：

- 当前步骤文本是唯一目标。
- Step 编号和显式依赖是唯一可信结构。
- `unconsumed` 是唯一可信的中间结果来源。
- 原始任务字面量可以直接使用。
- 除原始任务字面量、未消费结果、当前图像可见信息之外，不允许凭空构造参数值。

`Validate Tool Reflection` 是硬校验层。它不会只听 LLM 的反思结论，而是拿工具目录里的 JSON schema 去校验最终 action：

- 工具名必须存在。
- 工具名必须在当前候选工具中。
- `tool_args` 必须是对象。
- 参数必须满足工具 schema。
- 如果工具 schema 不允许额外字段，则额外字段会被拒绝。
- number、integer、string、boolean、array、object 都会按类型检查。

最后，`Validate Tool Reflection` 会把决策收敛成两种结果：

- `call_tool`: 合法工具调用
- `blocked`: 无法安全执行

`Route Tool Decision` 再根据 `runtime.decision.type` 路由：

- `call_tool`: 进入 `Tools Definition` 执行工具。
- `blocked`: 直接进入 `Final Answer` 输出无法继续原因。

## 阶段 5: 工具执行与状态推进

`Tools Definition` 是真正执行工具的地方。它读取 `runtime.decision`：

- 如果不是 `call_tool`，设置 `tool_run.status = skipped`。
- 如果是 `calculator`，执行一次算术。
- 如果是 `crop_image`，当前直接抛错，因为未实现。
- 如果是未知工具，抛出 unsupported action。

`calculator` 的错误会被捕获并写入 `runtime.tool_run`，不会直接把整个工作流打断：

```text
status: success | error | skipped
output
error
```

`Observe + State Update` 会根据 `tool_run.status` 推进状态。

成功时，它会完成这些更新：

- 从 `unconsumed` 中移除本次 `consumes_step_ids` 指定的旧结果。
- 把当前步骤结果写进 `unconsumed`。
- 把当前步骤加入 `agent.plan.completed`。
- `agent.step + 1`。
- 更新 `memory.summary`、`last_observation`、`last_error`。
- 追加一条 trace，记录工具、Step、输入和输出。

失败时，它会：

- `agent.step + 1`。
- 更新 `last_observation` 和 `last_error`。
- 记录 failed action signature。
- 追加失败 trace。
- 清空 current step，让后续 gate 触发重规划路径。

这一步是整套流程里最关键的状态推进点。LLM 只是提出动作、审查动作，真正决定哪些步骤完成、哪些结果还能继续用、是否需要重规划的，是这里。

## 阶段 6: Gate、继续、重规划与收尾

`Final Gate` 根据当前 state 计算 `runtime.gate.status`：

- `ready`: 可以收尾。
- `continue`: 继续执行下一个未完成步骤。
- `replan`: 回到规划阶段。

判断逻辑如下：

- 如果达到 `max_steps`，进入 `ready`，原因是 reached max steps。
- 如果最近工具调用失败，进入 `replan`。
- 如果没有计划或 `needs_replan = true`，进入 `replan`。
- 如果所有计划步骤完成，进入 `ready`。
- 否则进入 `continue`。

它还会把整体进度写进 `memory.summary`，包括：

- 原始任务
- 已执行步数
- 已完成计划步数
- 剩余步骤数量
- 最近错误

`Switch` 根据 gate status 路由：

- `ready`: 进入 `Answer Agent`。
- `continue`: 回到 `Pick Current Subtask`。
- `replan`: 回到 `Planner Context`。

`Answer Agent` 只在结束条件满足时，基于已有状态生成最终回答。它明确不能做这些事：

- 再调用工具。
- 补做中间计算。
- 脑补未出现的工具结果。
- 在缺少关键结果时强行收尾。

`Answer Context` 把 `Answer Agent` 的输出写回 state：

- 如果有 `final_answer`，写入 `agent.results.final` 并清空 decision。
- 如果有 `blocked_reason`，写入 blocked decision。
- 如果有 `answer_note`，写入 `memory.summary`。

最后 `Final Answer` 生成聊天界面的最终输出。优先级如下：

1. 如果 `agent.results.final` 有值，返回 final。
2. 如果所有步骤完成但 final 为空，并且只有一个 unconsumed 结果，返回这个结果。
3. 如果有多个 unconsumed 结果，返回最后一个可用结果。
4. 如果存在 blocked reason，返回 `无法继续：...`。
5. 如果达到最大步数，返回最大步数提示和当前进度。
6. 如果计划完成但没有最终答案，返回 summary 或默认提示。
7. 否则返回任务未完成提示。

## Agent 职责边界

维护这套流程时，最重要的一条就是别让任何一个 Agent 变成多职责节点。

`Planner Agent` 只产出计划。它不应该知道具体工具参数，也不应该直接做计算。如果未来增加更多工具，Planner 仍然只负责“任务应该分成哪些可验证步骤”。

`Tool Agent` 只做当前步骤的一次动作选择。它不能替 Planner 修改计划，也不能把多个步骤合并成一个工具调用。它必须遵守候选工具目录和当前步骤依赖。

`Tool Reflection Agent` 是 LLM 层的审查者，但不是最后拍板的人。它可以批准、拒绝或给出替代 action，但最后还是要过 `Validate Tool Reflection` 的 schema 和候选工具校验。

`Observe + State Update` 是状态事实来源。只有它负责把工具执行结果变成完成步骤、未消费结果和 trace。维护时不要在其他节点直接改 `agent.plan.completed` 或 `agent.results.unconsumed`。

`Final Gate` 是循环控制的事实来源。继续、重规划还是收尾，都应该由 gate 统一决定，不要分散到 Tool Agent 或 Answer Agent 里。

## 为什么要有 Reflection

系统中有两个 reflection：

- Planner Reflection: 审计划。
- Tool Reflection: 审工具调用。

两者解决的不是一个问题。

Planner Reflection 防止计划层出错，例如步骤编号不连续、依赖关系模糊、漏掉必要中间步骤、过早结束。

Tool Reflection 防止执行层出错，例如 Tool Agent 跳步、参数不是具体值、把自然语言描述当成数值、把某个历史结果错误映射成当前步骤依赖。

这两个 reflection 组成了一道防线：`LLM 输出 -> LLM 自查 -> Code 硬校验 -> 状态推进`。目的不是把流程做复杂，而是把容易出错的自由文本推理，压成可验证的结构化决策。

## 当前能力边界

现在已经具备这些能力：

- 聊天输入。
- 文件上传入口。
- 图片转 base64 并注入图像模型上下文。
- 结构化计划生成。
- 计划反思与最多 2 次重规划。
- 当前步骤选择。
- 候选工具筛选。
- 图像 / 非图像 Tool Agent 分支。
- 工具调用反思。
- 工具 schema 校验。
- 单步 calculator 工具执行。
- 工具结果观察、trace、unconsumed 结果管理。
- gate 控制继续、重规划和收尾。
- 最终回答生成。

还没做完或需要特别留意的部分有这些：

- `crop_image` 只声明，未实现。当前调用会失败。
- n8n MCP validation 提示 `Has Image ?` 表达式中的 optional chaining 可能不被 n8n expression 支持。
- 多数 Code 节点和 LLM model 节点没有显式 n8n `onError` 配置。
- 工作流当前 inactive。
- 工作流设置 `availableInMCP: false`，说明它不是作为 MCP tool 暴露给其他工作流调用。
- 当前最大执行步数固定为 8，复杂任务可能提前进入 ready 路径并返回“达到最大步数”类结果。
- 当前工具目录非常小，系统更像一个受控 agent runner 原型，而不是完整通用工具执行平台。

## 维护建议

后续维护最好先守住现在的边界，不要继续把逻辑塞进单个 prompt。

优先级更高的改进项是：

- 实现或移除 `crop_image`。如果保留声明，就应在 `Tools Definition` 中真正执行裁剪，并把裁剪后的图片或区域信息写回状态。
- 修复 `Has Image ?` 的 optional chaining 表达式，避免 n8n expression 兼容性问题。
- 给 LLM model 节点和关键 Code 节点补充明确 error handling。
- 把长主链拆成子工作流，例如 planning、tool-decision、tool-execution、answering。
- 把工具定义从 Code 节点迁移到更容易版本管理的配置或包内模块，减少 n8n 画布内大段 JS。
- 为 `n8n-runner-utils` 增加轻量 smoke/integration 测试，重点覆盖 state normalize、结果消费、gate 判断和 schema 校验。

改工具时，建议遵守这些原则：

- 工具 schema 必须严格，参数类型要具体。
- 工具执行只返回事实结果，不返回解释性推理。
- 多步动作不要做成一个工具调用，除非这个工具本身就是一个稳定外部系统接口。
- Tool Agent prompt 只该看到候选工具，不该看到一整套无关工具。
- 新工具必须同步更新声明、执行、校验和候选选择逻辑。

改 prompt 时，建议遵守这些原则：

- 不要扩大单个 Agent 的职责。
- 保留结构化输出 schema。
- 保留 Step 编号和显式依赖约束。
- 保留 blocked 路径，不要强迫模型在信息不足时继续。
- 保留 Code 层硬校验，不要只依赖 LLM 自我声明。

## 一句话总结

`RealWork Mirror` 的思路，是把一个多步 VLM/LLM 任务执行过程拆成可审查、可回滚、可重规划的状态机：LLM 负责窄职责判断，Code 节点负责推进事实状态，`Final Gate` 负责循环控制，最后由 Answer Agent 在状态足够时收尾。
