# agent-runtime

Agent 注册表、Stage 图、Gate、Skills（`skills/**/SKILL.md`），以及生产级 **Harness** 内核：

| 模块 | 文件 | 作用 |
|------|------|------|
| Done Contract | `doneContract.ts` | 确定性完成门；失败踢回循环 |
| Receipt | `receipt.ts` | 收据 + attestation + narrative |
| Context | `context.ts` | 上下文压缩 / 工具结果微压缩 |
| Security | `security.ts` | readonly / safe / yolo + 路径沙箱 |
| Session | `session.ts` | JSONL 事件日志与崩溃边界 |
| Subagents | `subagents.ts` | scout/planner/worker/reviewer 合同 |
| Policy | `policy.ts` | in-doubt resume/refuse |
| Harness | `harness.ts` | 默认组装配置 |

Agent loop 在 `services/agent-worker`（自研 OpenAI-compatible tool loop）；Python `job-worker` 消费知识库、导出等后台任务。写作岗位通过 Node Worker 执行。

能力清单 API：`GET /api/v1/agents/harness/capabilities`  
方法论对照见 [公开工作流与门禁](../../docs-public/agents/01-workflows-and-gates.md)。

子智能体默认在进程内执行。启用 `AGENT_SUBAGENT_FORK=true` 后，父进程以 IPC 发送最多 4 MiB 的序列化委派包，避免环境变量长度限制；旧启动器的 `NESTED_AGENT_SPEC` 仍可读取并受相同限制。输出 JSONL 每帧最多 16 MiB，超限会终止子进程。较大资料应通过限定版本的引用传递。

两种模式默认超时 600000 毫秒，可用 `AGENT_SUBAGENT_TIMEOUT_MS` 配置。取消先经控制通道传递，未退出时升级为 SIGTERM/SIGKILL。输入无效、输入过大、输出过大、启动失败、进程退出、结果缺失、执行失败、取消与超时都有错误码，并随子 Run 和终态证据返回。已持久化终态优先于传输失败，失败不会自动转进程内重跑。未知写入与账本确认失败优先于普通超时，继续触发核验屏障。进程内超时使用协作取消，并在准入前后核对取消信号；执行体结束后才确认终态。忽略取消信号的第三方调用无法在同一进程内强杀，需要硬终止边界时使用 fork。

子执行器从 `controlRunId` 的 RunStep 账本读取自身与准入后代，通过输入哈希和上级授权版本隔离回放；子 Run 不要求独立 AgentRun 行。新准入与完整子结果收据不可改绑，恢复交还前核对全部输出版本及创建者或原生写回证据。收据已确认而终态标记缺失时先补齐标记，不再次调用模型。缺输入绑定的旧准入或缺恢复收据的已关闭子任务停止自动执行，保留原账本供核验。API 和 Worker 应一起升级；定向重试入口仍在后续工作中。
