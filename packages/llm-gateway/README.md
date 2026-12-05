# llm-gateway

自研 OpenAI-compatible LLM 网关（Python）。

```python
from llm_gateway import LLMGateway, ChatMessage
gw = LLMGateway()
result = await gw.chat([ChatMessage(role="user", content="hi")])
```

环境变量见仓库根目录 `.env.example`（默认 `MINIMAX_*`；DeepSeek 通过
`DEEPSEEK_*` 独立保留，`OPENAI_COMPAT_*` 可接其他兼容服务）。

### 完整请求上下文预算

每次发往 Provider 前（包括流式请求、摘要请求与每个备用模型），Gateway 对最终 payload 计入系统指令、全部消息、工具 Schema、推理回放及协议开销，预留输出与安全余量。未指定输出上限时，明确发送 `LLM_CONTEXT_OUTPUT_RESERVE_TOKENS`，避免只预留预算却允许服务端无限输出。

默认部署准入上限为 `LLM_CONTEXT_WINDOW_TOKENS=32768`，输出预留为 `8192`，安全余量为 `1024`。此值不是任何模型的官方容量。用 `LLM_MODEL_CONTEXT_WINDOWS` JSON 对象按**精确模型名**配置实际服务端窗口；本地服务器和备用模型也需核实后分别设置。API 的 `/api/v1/llm/providers` 返回当前模型的 `contextBudget` 供 Worker 每轮重新读取；切换后的请求仍由 Gateway 再次核验。

估算使用 UTF-8 字节数作为保守文本 token 上界（中文通常约三倍），不是模型 tokenizer，因此较长请求可能提前拒绝。Personal Agent 与 Worker 会先压缩历史，再核验最终系统内容和工具表；用户指令、最新工具轮次及版本化证据无法继续压缩时返回 `context_budget_exceeded`，保留原稿与引用，请用户拆分任务或减少引用。较小备用窗口无法承载请求时，在发送该备用请求前明确停止。


Embedding uses only its explicitly configured endpoint/model and dedicated optional key. An empty embedding key means anonymous access, never inheritance of a chat provider key. An unset embedding endpoint disables remote embedding calls. Empty input batches make no HTTP request; non-list inputs and incomplete, duplicate-index, nonfinite or mixed-dimension replies are rejected. HTTP200 business errors are not valid vectors. This contract is OpenAI-compatible embedding JSON; successful MiniMax chat does not imply that its endpoint/model accepts this embedding protocol.
