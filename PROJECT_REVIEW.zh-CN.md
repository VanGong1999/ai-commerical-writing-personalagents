# AI 商业写作台与飞书个人助理复核报告

2026-12-29 · master · 远端基线 `57b109f` · 本轮代码和测试截至 `22089ac`

## 结论与发布判断

最影响使用的是生产包白屏、会话消息投错位置、周期提醒没有实际动作，以及多智能体依赖异常后留下半套任务。这四类问题已修复并有本地回归。API 全量测试 1,959 项通过。浏览器实际加载 27 条工作台路由与独立知识库入口，通过 28 项冒烟检查。DeepSeek 发起 8 次请求，按高峰未命中缓存价格估算 0.120048 元。

**可以进入隔离联调，尚未验证真实飞书常驻运行。** 旧项目 Worker 维持暂停。没有发布镜像、向真实聊天发送消息、恢复旧任务或改动其他服务。新代码和旧进程的版本校验不一致，后续上线需统一重启相关进程，旧审批应在当前版本下重新核对。

[功能清单与代码入口](PROJECT_FEATURES.zh-CN.md)逐项列出 285 条 API 路径、338 个方法与路径组合、工作台路由、148 个岗位、137 份技能、53 个总编工具、22 个 Bot 扩展工具和 82 个可调用的 Worker 工具。目录中没有执行定义的 bash 占位已排除。功能覆盖分为目录与源码核查、自动化回归、浏览器冒烟和合成数据上的模型实测。未逐个付费执行全部岗位或逐一点击所有写操作。

## 问题、修复与证据

P0 表示阻断主要使用路径或存在越权、错投风险。P1 表示常规工作中会丢进度、产生错误结果或无法恢复。P2 表示反馈不清或后续维护风险。

| 优先级 | 原有现象及影响 | 处理与验收依据 |
|---|---|---|
| P0 | 开发和类型检查通过，生产构建的 27 个工作台入口却全部白屏，浏览器报告给未初始化对象设置 Activity | `e606793` 移除按包名片段强制分块，工作区直接引用所需模块，循环分块升级为构建失败。[浏览器回归](scripts/acceptance/browser-production.py)验证各路由渲染和 JS 异常 |
| P0 | 互动卡片可能由不同会话或不匹配的身份触发，字符串形式的布尔值可能被误读 | `89489d0` 校验操作者、原 chat、会话、待确认消息与布尔类型。全局提案另核对配置目标和项目归属。[飞书发件箱测试](services/api/tests/test_feishu_outbox.py)覆盖错误目标和重复回执 |
| P0 | 绑定失效时，通知可能回落到不相关的最近会话 | 仅按原会话投递，来源不明的全局通知只有显式配置默认 chat 才能发出。重置、失去归属或项目删除时停用相关提醒。安全失败时可能需要用户在新会话重建 |
| P1 | 飞书群内 @ 他人、未指向机器人的控制命令可能触发操作，忙时追问易丢 | 配置机器人 open_id 精确匹配，增加发送者白名单。忙时 /followup 写持久收件箱，卡片处理限制同步等待时间。[通道回归](services/api/tests/test_feishu_channel.py) |
| P1 | 正在写作时提出提醒，可能被当成给作者改稿的补充指示 | `d11644c` 对常见中英文提醒语句优先进入总编路由，保留引用台词的写作语境。[路由回归](services/api/tests/test_thread_router.py) |
| P1 | 周期提醒默认生成空维护任务，用户看到成功却没有跟进 | `225c79f` 默认创建 assistant.follow_up，写入提醒原文、项目和会话。调度器把每次到期事件写入总编收件箱，由最终回复统一投递。原有空维护任务不自动转成提醒 |
| P1 | 过去日期、负数、极大数、小于一分钟的相对时间可能产生无效任务 | 新增未来时间和范围检查，Cron 使用上海时区，持久化时间统一为 UTC，回执给北京时间。提醒正文上限 2,000 字。[定时回归](services/api/tests/test_personal_timers.py) |
| P1 | 提醒难以查看或改期，旧审批可能碰到已经发生变化的任务 | 增加 list_schedules 和 manage_schedule，按原会话分页，支持暂停、改期、恢复、取消。审批锁定动作、任务与相关状态，执行比较当前状态，过时请求要求重新查询。[目标回归](services/api/tests/test_confirmation_resource_targets.py) |
| P1 | 单个损坏的定时记录会影响同轮其他任务，重复扫描可能重复提醒 | 每条记录独立处理。用观察到的到期时间抢占，把时间推进与收件箱记录放进同一事务，以任务编号和本次时间去重。两次 tick、损坏记录和归档会话同时存在时只产生一个有效事件 |
| P1 | 任务图非法、前向引用或成环可能留下部分新项目和订阅 | [依赖检查](services/api/app/task_graph.py)先解析所有本地编号及外部运行归属，再验证无环和事务写入。[任务守护回归](services/api/tests/test_task_daemon.py)确认失败不留部分工作 |
| P1 | 上游失败后下游继续等待，或整个编组被错误阻塞 | 失败、拒绝等终态阻断依赖分支，独立分支继续，组可返回 partial_failed。通过条件更新防止并发重复解锁，只推进当前编组。守护执行保留实际体裁和第 0 章语义 |
| P1 | 工具数量增加后，总编在默认上下文里可能还没发起审批就超预算 | `18d2a58` 对大菜单优先开放最多 21 个常用项，后续按实际授权加载。用真实系统提示、工具定义和 8,192 输出预留测试 32,768 窗口，扣除安全余量后另留至少 4,096 输入空间。[预算与发现测试](services/api/tests/test_personal_discovery.py) |
| P1 | 多个页面同时读取记忆会竞争初始化默认存储，触发唯一键异常和 500 | `5c064f4` 初始化遇冲突保留已有行，不覆盖已有私密配置。[并发测试](services/api/tests/test_memory_cas_interleaving.py)与浏览器 10 次并发读取均通过 |
| P1 | 私有索引未安装时把诊断当作命中，文件替换后仍可能读到旧缓存 | 两套助手使用配置根目录，区分不可用、零结果与命中。缓存结合文件标识、大小和纳秒修改时间并隔离调用方修改。[索引回归](packages/kb-core/tests/test_knowledge_index.py)保留真实语料的可选检查 |
| P1 | 工作流拆分后注册表扫描只找到 59 个导出，旧注册内容有丢失风险 | `7cd1043` 扫描拆分模块和短剧定义，保留原 329 项并补入 14 项，排除嵌套枚举误识别。注册表、六种体裁阶段图、循环流程图一致性检查通过 |
| P1 | 镜像路径不满足仓库相对引用，调度器和飞书缺少统一常驻入口 | `fc97047` 保留仓库布局，锁定 Python 依赖，共享数据库、附件卷并持久化 Agent 会话。API 健康后再启动依赖服务。可选[常驻配置](docker-compose.always-on.yml)要求飞书身份和授权用户，已验证配置解析、依赖导入和门禁调用，未在共享主机启动容器 |
| P2 | 技能同名、斜杠别名冲突、步骤读取被当成执行完成 | `83978dd` 校验名称、保留字、作用域和修订版本，补充使用场景。明确 skill_run 仅加载步骤，外部动作仍需匹配权限和执行回执 |
| P2 | 文档没有图谱时只看到空白 | 显示图谱尚未产生的说明与重试入口，浏览器刻意请求无图谱样本，仅允许该接口的预期 404 |
| P2 | 结构限制与工具验收清单漂移 | 拆出委派引用和核心梗归一化，移动维护脚本，补充提醒查询与暂停的中文样例。原测试检测到 53 与 51 不符，修复后相关 Node 检查 52 项通过 |

## 各功能域的复核范围

| 领域 | 现有功能和核查重点 | 仍需注意 |
|---|---|---|
| 项目和写作 | 灵感、项目创建、章节、稿件版本、采用、回滚、六类体裁、批处理和无人值守推进。核查项目归属、上下游依赖、门禁与人工确认 | 浏览器打开的实际体裁为漫剧。其他五种体裁做阶段图和逻辑测试，未生成六套完整成稿 |
| 导入与交付 | 原稿解析、导入状态、翻译导出、备份、恢复、重新验收。参考 test_manuscript_imports、test_backup_restore、test_export_translate、test_revalidations | 未在真实工作库执行恢复、覆盖稿件或对外发送文件 |
| 知识与采集 | 知识检索、上传、解析、图谱、桥段、热点、采集源、索引缓存和访问边界。检查 test_kb_retrieval、test_crawler_guard 和知识库独立入口 | 未抓取外站，未接入真实 MinIO、Milvus 或私有方法论正文 |
| 个人助理和助手 | 多轮会话、草稿协写、任务进度、审批、文件挂载、项目记忆、偏好与反馈。核查读取范围、工具发现和写入凭据 | 权限仍以单用户工作区为基础。允许访问的多位发送者共享同一账号，不能当成多租户隔离 |
| 岗位与同事 | 岗位目录、Bot 模板、技能、交接、提案、巡检和例行任务。目录中 148 个岗位都能解析技能、工具和门禁，注册门禁 95 个 | 配置可解析不能证明岗位的创作质量。重点改写 4 份技能，其他技能保留原有内容 |
| 运行基础设施 | 作业认领、心跳、租约、队列恢复、任务依赖、暂停和续跑。覆盖独立 Redis 测试、Worker 运行时和本地进程验收 | 未做跨主机网络分区或长时间负载实验。真实运行前要核查未完成任务和旧租约 |
| 成本、质量与设置 | Token 统计、流量限制、供应商配置、审批策略、质量检测、偏好、评估器和反馈回路。检查 test_analytics_and_budget、test_eval_trustworthiness、test_feedback_loop | 仅本次 DeepSeek 验收脚本有 8 次上限。日常模型调用和后续常驻费用需单独配置 |
| Web、CLI 与桌面 | 工作台和独立知识库完成构建、浏览器加载。CLI 构建和离线测试通过，核对桌面打包配置 | 桌面环境缺少 WebKitGTK 4.1，配置引用的 icons/icon.png 也缺失。未验证原生安装包。部分 Web 图表代码块超过 500 kB |

## 飞书个人助理怎样代办

总编先判断用户要查询、拟方案还是实际执行。先从当前会话和只读工具核对目标，只有歧义会影响结果时再追问。执行时保留用户、项目、会话与版本信息。待确认、已入队、执行中、已完成和失败要分别汇报。批准一张卡片不会授权其他工具或其他项目。

| 用户操作 | 预期路径 | 完成标准 |
|---|---|---|
| 查这本稿子写到哪了 | get_project 或读取当前任务 | 引用项目与已保存的阶段，不写稿 |
| 十分钟后提醒我校稿 | follow_up | 返回任务编号和未来时间，绑定当前会话 |
| 每天早上八点提醒我检查稿件 | schedule_task | 保留原文，规则为 `0 8 * * *`，按北京时间 |
| 暂停每天检查稿件的提醒 | list_schedules 找唯一目标，再 manage_schedule | 有歧义先确认对象。按策略核对批准，回执显示已暂停 |
| 用 /proof 给我交稿检查步骤 | skill_list 或 skill_run | 助手返回适用步骤，不把加载步骤描述为改稿或发稿成功 |
| 同一本书分别出选题和检查缺口 | search_agents 核对岗位，再 create_fleet | 相互独立用 union，前后交接用 ordered。拿到成员运行编号只能证明已创建 |
| 多书多章持续推进 | plan 和 start_async_task | 依赖图有效，需确认的节点等待批准，按组检查失败分支和独立分支 |
| 找回稿件旧版、检查知识、查看记忆 | 按需发现稿件版本、知识、记忆和挂载目录工具 | 读取保持授权范围。写入、回滚、交付等动作核对实际对象及对应审批 |

飞书控制入口包括 `/status`、`/timers`、`/followup`、`/project`、`/reset`。常驻运行依赖飞书监听器、API 收件箱处理、调度器、两类 Worker 和 Redis。重启策略只能处理进程退出。若进程仍存活但连接停滞，需独立监控消息滞留、积压和最后成功投递时间。调度器默认轮询周期 60 秒，提醒还受模型响应和飞书网络延迟影响。

### 如何应用外部工程实践

- [Anthropic 常驻 Agent 架构](https://claude.com/resources/articles/building-always-on-agents)强调在事件之间保存状态并限制授权。这里让忙时消息和定时唤醒进入持久收件箱，保留原会话，最终回复由发件箱管理。未知投递结果需核查回执，不能无条件重放。
- [Anthropic 长任务执行环境](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)和[记忆组件](https://www.anthropic.com/research/components-of-agent-memory)提供了拆分进度与长期知识的依据。结合前序提交 `2fa5165` 到 `54a0953` 的租约、章节续写、引用版本和日志恢复，本轮补齐任务依赖与并发记忆初始化。
- [Anthropic 工具设计](https://www.anthropic.com/engineering/writing-tools-for-agents)和[技能按需加载](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)用于缩小首轮菜单并保留清晰的功能名称。保留兼容的内部 ID，改善中文职责、触发条件和停止条件，避免重复工具定义。重点改写[写作编排](packages/agent-runtime/skills/orchestrator/writing/SKILL.md)、[批量写作](packages/agent-runtime/skills/orchestrator/batch/SKILL.md)、[飞书工具](packages/agent-runtime/skills/feishu/toolkit/SKILL.md)和[主动巡检](packages/agent-runtime/skills/colleague/proactive/SKILL.md)。
- [Anthropic 多智能体研究系统](https://www.anthropic.com/engineering/multi-agent-research-system)用于区分独立并行任务和依赖任务。本项目通过有序编组与任务图控制交接，单项查询直接用工具，避免无谓增加模型调用。
- [Anthropic 智能体评估](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)和[OpenAI 工程实践](https://openai.com/index/harness-engineering/)用于设计可自动检查的结果。模型说“完成”不能代替数据库记录、执行回执或页面渲染。首次编组评估也说明，合理的先查目录动作可能被单步断言误判。

## 验证记录与费用

### 真实 DeepSeek 请求

[验收脚本](scripts/acceptance/deepseek-personal-intents.py)只使用合成会话、合成项目、隔离 SQLite 与函数工具。未提供飞书凭据，禁用真实任务队列。测试使用 deepseek-flash，关闭思考，单次输出最多 1,024 tokens。请求前在同一个 SQLite 台账中预占名额，超时也占一次，累计 8 次后拒绝更多请求。更换台账会重新计数，因此不应通过新台账继续本轮测试。

| 序号 | 场景 | 输入 / 输出 tokens | 观察 |
|---|---|---|---|
| 1 | 每日提醒 | 7,531 / 125 | schedule_task，合成审批校验通过，核对规则和原会话 |
| 2 | 十分钟后提醒 | 7,525 / 67 | 模型返回 follow_up，本地断言混用了有时区和无时区时间，未计作完整通过 |
| 3 | 一次提醒重测 | 7,525 / 67 | 统一为 UTC 后，触发时间和目标核对通过 |
| 4 | 暂停提醒 | 7,526 / 22 | 先 list_schedules 找到唯一目标。暂停写入另由本地用例验证 |
| 5 | 读取 /proof | 7,537 / 38 | skill_run 命中样例技能 ID |
| 6 | 两人编组 | 7,558 / 75 | 模型先调用两次 search_agents，未满足旧的单步建组断言 |
| 7 | 查询项目 | 7,529 / 39 | get_project 返回样本阶段 S0_SETUP |
| 8 | 已核对岗位后的编组 | 4,693 / 217 | 脚本从真实目录查询并注入两个岗位，模型调用 create_fleet，通过合成审批，创建两条 AgentRun |

8 次 HTTP 200 合计输入 57,424、输出 650 tokens。按 [DeepSeek 官方定价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)的高峰未命中缓存单价，估算为 `(57424 × 2 + 650 × 8) / 1000000 = 0.120048` 元，低于 20 元预算。实际扣款以服务商账单为准。六类场景跨修订验证，未在最终版重跑全部付费请求。最后一次仅证明岗位已知后能建组，未验证模型自主连续多轮调度、子任务完成或真实飞书送达。

### 本地自动化

| 运行范围 | 结果 |
|---|---|
| API 完整 pytest | 1,959 通过，6 条警告，涉及测试依赖和旧查询接口 |
| LLM 网关、知识核心 | 65 通过，知识核心另 4 通过、1 跳过。缺少私有 `knowledge/00-meta/search-index.json` |
| Agent Worker、Agent Runtime | 602、193 通过 |
| 工作台、领域逻辑、知识导出 | 133、11、3 通过 |
| CLI、提示词、注册表、开发与验收脚本的合并 Node 测试 | 52 通过，包含新增两个提醒工具的中文意图 |
| 进程验收脚本、离线预算保护 | 4、2 通过。后者用模拟传输检查超时、拒绝超限参数和第九次请求 |
| 结构、类型、阶段图、循环图、注册表、技能门禁、岗位可启动性 | 全部通过。桌面 typecheck 仅检查配置文件存在 |
| 浏览器与打包 | 两个 Vite 生产包和 CLI 构建通过。Chromium 28 个入口通过，包括预期图谱 404，记忆并发请求 10 次均为 200 |
| 部署预检 | 两套 Compose 配置解析、Python 离线锁检查、飞书依赖导入、空授权列表拒绝和 Node 门禁调用通过。未进行 Docker 镜像构建及容器内联调 |

### 复现关键检查

在独立测试环境使用 Node 22、pnpm、Python 3.12、可用的 redis-server 与 Playwright Chromium。使用测试数据库并清空外部凭据。以下命令不发起付费验收。网页构建输出到临时目录，避免改动运行中的资源。

```bash
pnpm typecheck
pnpm check:structure
pnpm check:ontology-registry
pnpm check:loop-graphs
pnpm check:stage-graphs
pnpm check:skill-gates
pnpm check:agents-launchable
(cd services/api && PYTHONPATH=.:../job-worker .venv/bin/python -m pytest -q)
services/api/.venv/bin/python scripts/acceptance/test_deepseek_intent_budget.py
build_dir=$(mktemp -d)
(cd apps/ai-writing && pnpm exec tsc -b && pnpm exec vite build --outDir "$build_dir/studio")
(cd apps/knowledge-base && pnpm exec vite build --outDir "$build_dir/kb")
python3 scripts/acceptance/browser-production.py "$build_dir/studio" "$build_dir/kb"
```

## 上线前的验收与回滚

1. **先保护原数据。** 记录待审批、未完成任务、队列、旧租约与投递状态，备份数据库、附件和会话。保留旧版本和对应数据的恢复点。不要用新建 Docker 数据卷替代既有数据库。
2. **限制入口。** 按[飞书部署说明](services/feishu/README.md)配置用户、机器人、应用和 API 令牌。开发环境的空白名单允许有身份的发送者进入共享工作区。默认全局推送目标只指向可信会话，留空即停发无来源的通知。
3. **在测试租户联调。** 同一工作区只启动一个监听器和一个调度器，用两个聊天分别验证提醒、暂停、改期、重启、过期审批和跨会话拒绝。检查每次到期对应的事件、最终回执和实际消息数。模拟上游失败，确认独立成员继续执行。
4. **验证恢复。** 调度器或监听器退出应自动重启。出现处理中断且外部效果未知的动作时，先比对消息回执与业务记录，再决定是否人工补做。建议持续观察 24 小时的遗漏、重复、延迟和费用。本轮没有执行这项长测。
5. **按版本切换。** 通过上述验收后统一切换服务，先小范围接入。若出现错投、重复写入或审批不一致，停止新任务入口和调度，保留日志与数据卷，恢复配套版本和必要数据，核实外部动作后再开放。不要直接恢复旧进程继续处理新版本任务。
