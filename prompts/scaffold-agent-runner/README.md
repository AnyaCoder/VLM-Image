# Scaffold Agent Runner Prompts

这些文件是工作流 `Scaffold Agent Runner` 里各个 LLM 节点的可读版本。

- 每个文件对应一个具体节点
- `Input Template` 对应节点里的 `text`
- `System Prompt` 对应节点里的 `messages.messageValues[0].message`
- 原始导出保留在 `workflow.export.json`

当前已整理的节点：

- `planner.md`
- `planner-reflection.md`
- `tool-agent-image.md`
- `tool-agent-no-image.md`
- `repair-agent-image.md`
- `repair-agent-no-image.md`
