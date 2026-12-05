# 项目目录与模块职责

本项目保持现有 pnpm monorepo 与 Python API/Worker 架构。目录整理的目标是使每种能力有可定位的唯一实现，公共入口稳定，修改能由类型与回归证明。本轮整理覆盖主要入口与大型模块；剩余长文件通过精确上限清单继续管理。

## 顶层入口

| 目录 | 职责 |
| --- | --- |
| `apps/ai-writing` | 作者工作台与前端客户端 |
| `apps/knowledge-base` | 独立知识库界面 |
| `apps/desktop` | 桌面壳与启动集成 |
| `packages/domain` | 业务类型、Schema、纯规则和格式名称 |
| `packages/agent-runtime` | Agent目录、岗位合同、工具与完成门禁、上下文运行协议 |
| `packages/llm-gateway` | 模型请求、供应商适配、上下文与备用模型预算 |
| `packages/ontology` | 运营对象与关系定义及漂移检查 |
| `services/api` | HTTP准入、持久事实、版本、权限与事务 |
| `services/agent-worker` | Node模型/工具循环、委派及恢复 |
| `services/job-worker` | Python知识等后台任务与检索 |
| `services/scheduler`、`services/feishu` | 调度及渠道适配 |
| `scripts` | 按 acceptance、checks、dev、knowledge、maintenance 分组的唯一脚本入口 |
| `docs/engineering` | 随源码维护的目录说明与工程复盘 |

运行数据、凭据、资料库和原始验收材料不作为源码重排。目录名相近不意味着可以删除某份数据；任何保存位置变更都需要独立迁移和引用核对。

## 按修改任务定位代码

先定位实际能力实现，再核对调用入口与回归；不要直接在公开导出文件或页面中复制一份相同逻辑。

| 要修改的能力 | 实现位置 | 需要同时核对 |
| --- | --- | --- |
| 前端请求、响应与错误处理 | `apps/ai-writing/src/api/resources/`、`contracts/`、`types/` | 共用 `transport.ts`；`client.ts` 只保留公共组装 |
| 写作规则、Schema、默认值 | `packages/domain/src/nines-workflow/` | 同名公共导出与领域回归 |
| Worker 工具的实际行为 | `services/agent-worker/src/tools/` | `tools.js` 中的统一权限、预算和上下文包装 |
| Worker 的模型循环、委派与恢复 | `services/agent-worker/src/runSession.js` 及其引用的运行模块 | 工具收据、恢复合同和 Worker 回归；该主循环仍属于待拆长文件 |
| 个人助手工具定义与执行 | `services/api/app/personal_agent/catalog.py`、`registry.py` 与各能力模块 | `supervisor.py` 的循环及路由的所有权入口 |
| Bot 当前工具权限与确认绑定 | `services/api/app/personal_agent/confirmations/` | `bot_runtime.py` 与确认响应入口；共享当前权限、目标准入、执行收据及用户可选超时策略，外部渠道全矩阵另行验收 |
| 备份范围、校验与恢复 | `services/api/app/backups/` | `routers/backups.py` 与前端 `features/backups/` |
| Studio 基础课与交付面板 | `apps/ai-writing/src/features/studio/lesson2/`、`deliverables/` | 公共导出、草稿键、保存与采纳协议 |
| 真实模型或浏览器验收 | `scripts/acceptance/` | 同目录进程管理与环境校验；真实调用记录单独统计 |
| 目录结构及漂移约束 | `scripts/checks/check-project-layout.mjs` | CI、结构回归与历史长文件上限清单 |

薄导出文件、类型合同和执行实现承担不同职责，不属于重复功能；应避免的是多处独立维护同一业务规则或状态。跨 Python/Node 的接口合同通过回归核对，不以搬移文件代替兼容验证。 工具调用配对的 Python 实现在 `app/tool_call_causality.py`；前端与 Worker 共用 `@xiezuomanju/domain/tool-call-causality` 纯子路径，协议用例统一放在 `scripts/checks/fixtures/tool-call-causality.json`。

## 审批、派单与当前权限

`personal_agent/confirmations/` 沿用实际工具目录、`Message.actions` 和会话租约，按职责拆分，不能另建一套工具名称表或审批执行器：

| 模块 | 唯一职责 |
| --- | --- |
| `authority.py`、`catalog.py`、`normalization.py`、`discovery.py` | 当前能力、实际 Schema、默认岗位/兼容参数与可发现工具 |
| `contracts.py`、`proposal.py`、`bindings.py` | 创建时固定合同、原供应商调用 ID/原始工具名/具体工具消息、批准时复核及可编辑参数 |
| `targets.py`、`target_records.py`、`target_files.py`、`target_resources.py`、`target_roles.py` | 组合目标检查，以及记录、VFS/挂载、业务资源、被委派岗位的当前元数据 |
| `dispatch.py`、`execution.py`、`effects.py`、`receipts.py` | 普通/审批共享分发、执行声明、实际资源结果分类、持久收据和回放 |
| `control.py`、`subscriptions.py`、`inspections.py`、`consultations.py` | 快捷控制与订阅的当前准入、只读范围过滤、持久咨询请求；模型回答独立处理 |
| `continuation.py`、`knowledge.py` | 已完成动作后的模型续跑，以及独立的知识岗位自报告合同 |
| `policy.py`、`automatic.py` | 用户明确选择、可撤销 grant 与当前计时准入；扫描调度保留在 `confirm_autoresponder.py` |

正常执行同样需要检查当前目标，不能只保护审批入口。`run_agent` 的隐式目标在权限判断前确定，原生岗位默认派给本人；实际执行和确认必须使用同一规范参数。审批成功只说明该动作的实际结果，入队的子任务仍显示排队，不能提前宣称产出完成。

作者操作见下文“选择审批方式”；这里的模块划分用于维护同一套权限、派单与收据规则。

## 前端API：入口稳定，实现分资源

```text
apps/ai-writing/src/api/
  client.ts          公共入口，仅组装与导出
  assembly.ts        拒绝重复方法名，保留原函数身份
  transport.ts       唯一base URL、HTTP、请求头、错误及文字请求体序列化
  sse.ts             流协议，复用传输层地址
  types/             输入与响应DTO
  contracts/         每组资源的方法签名，index合成ApiClient
  resources/         与合同同名的实际请求方法
```

新增一个请求时，在对应`contracts/<resource>.ts`和`resources/<resource>.ts`配对添加；DTO归`types/`。不要在页面另建一套同名HTTP封装，也不要把实现堆回`client.ts`。资源内部共用请求应明确调用对应资源的方法，避免依赖整个客户端的隐式`this`。

`types/references.ts`是前端引用协议的唯一类型定义；页面的选择与编辑行为仍在`features/references`。浏览器选区的UTF-16单位保持原合同，不能因目录整理改成后端其它读取工具的码点单位。

## 领域模型：按主题保存唯一规则

`packages/domain/src/nines-workflow.ts`保留原公开类型和值的导出，实现位于同名目录。基础结构、期待/冲突、换元方法、情绪节奏、爽点、灵感成故事、选题、人设、漫剧、IP改编及长篇各有主题模块；较长主题再按其实际规则边界拆分。跨模块依赖显式导入，类型依赖使用`import type`，不通过公共导出层倒灌成循环。

Schema、默认值与完整性规则只定义一次。增加某种校验时先查主题模块；不要在页面或Agent工具中复制出第二套略有不同的业务判断。调用者可维持公共入口，内部主题间使用直接引用。格式名称的公共值归领域层，界面短名称差异保留为明确的显示规则。

## API备份：按事务职责聚合

```text
services/api/app/backups/
  archive.py         ZIP/JSON协议与资源/完整性校验
  policy.py          全模型字段清单、范围、依赖和指纹
  export.py          所有权过滤、一致读快照和实际来源字节
  validation.py      还原前的已知Schema及文件绑定校验
  inert.py           保留历史，撤掉旧执行与确认的当前效力
  assets.py          安全文件安装、同步与回滚
  planning.py        目标元数据、冲突、唯一键及预览指纹
  operations.py      持久记录、额度、预览/确认和幂等收据
  errors.py          无敏感数据的错误与规范指纹
```

HTTP适配仍在`app/routers/backups.py`。路由不复制领域算法；传输完整性不是所有权或当前审批，历史“通过”不是恢复后的行动许可。原平铺的`backup_archive.py`等已迁移，不再保留实现副本。

完整备份已接入项目列表、项目快照入口和设置页；普通JSON只导出当前项目/稿件，同库快照仍单独保留。后端任务和结果持久化，浏览器刷新、丢响应和冷重启可以按同一任务核对。

### 完整备份的使用与边界

1. 先保存正在编辑的正文；在项目列表点击“完整备份与恢复”，或到设置页同名区域查看作品库位置、容量和最近生成时间。
2. 点击“生成完整备份”，生成后点击“下载完整备份ZIP”，确认设备中确实保存了文件，并保留独立副本。服务器最近生成时间不代表下载已落到设备。
3. 在目标实例选择ZIP，先核对作品/版本范围、内容冲突、现有配置差异与缺失依赖。不同版本身份或内容冲突会阻止恢复，现有作品不会被覆盖。
4. 明确确认范围后恢复。中断或丢响应时先刷新任务核对结果；不要因没有看到响应就反复上传。已完成任务可查看原结果，原请求冷重启重试不会重复插入。
5. 核对恢复作品与原采纳/历史，再继续编辑和普通稿件导出。当前签阅重新核验；新增旧运行/确认/例程失效，目标已有例程保留目标配置。模型/渠道凭据单独配置，外部资料重新绑定，知识搜索索引在知识库明确重建，不自动重放旧索引作业。

当前为SQLite与writing-workbench-backup/v1逻辑格式，压缩包64MiB、展开256MiB、记录JSON64MiB、最多10000成员；超限明确失败，不截断。缓存有效期24小时、每用户128MiB/20项；结果收据保留，清理缓存不删除作品或已下载文件。包包含作者私密作品，SHA只校验完整性，不提供加密/认证。未保存的浏览器草稿、便签等请另行处理，本包覆盖服务端已持久化的作者作品库。跨操作系统全矩阵和更大规模流式备份未宣称完成。

初始化必须只补缺失的系统智能体/例程，不能在查看页面时重置用户信任与停用决定。需要升级默认配置时应定义显式迁移；这也保证只读刷新不会让恢复计划因无意义时间戳变化而失效。


## Worker工具：装配与能力分开

`services/agent-worker/src/tools.js`负责运行上下文、统一权限/角色/预算包装、发现索引和恢复钩子；具体工具定义只放在`src/tools/`中。产物、记忆、知识、委派、门禁、发现、文件系统、场景设计和文本检查按能力划分。共用的纯检查、CAS及写入收据助手位于`writingToolSupport.js`，没有旧实现副本。

工具模块接收明确的`toolContext`。普通配置传值，`pageCache`、工具自引用和提示词锁状态通过显式getter/setter保留原运行会话的同一状态。恢复后不能继续拿旧页缓存；多个能力不能各自维护一份预算、权限或成功证据。检查可启动性时直接构造实际工具目录，不再从旧大文件用正则猜工具名；构造不会执行工具或调用模型。语法检查递归覆盖能力子目录。执行合同指纹原本递归覆盖源码树，拆分后的文件仍在指纹范围内。

受管fork的协议传输与终止所有权分开：`nestedProcess.js`保留有界IPC/JSONL、错误和证明语义，`nestedProcessOwnership.js`只负责独立进程组、受管组信号和父IPC断开优先清理。入口在重执行导入前安装监听，不能在工具模块复制一套进程清理。进程内模式等待真实取消确认，不能用计时竞速制造已停止。验收中的进程身份与安全清理统一放在 `scripts/acceptance/real_acceptance_processes.py`，不用裸PID跨长场景追踪。

## 个人助手：HTTP、循环与能力分开

`app/routers/personal_agent.py`保留会话HTTP/SSE、确认与所有权入口。`app/personal_agent/`中的`catalog.py`是唯一工具Schema/提示词定义，`registry.py`是显式工具能力映射；`supervisor.py`负责模型/工具循环，`history.py`、`context.py`、`observability.py`分别负责历史、来源上下文和运行概览。九类能力处理实际工具操作。

跨层协作者由不可变`ToolServices`、`SupervisorServices`在当前调用中注入；能力模块不导入路由模块形成运行时循环。持久事实仍通过原服务写入，统一入口仍检查会话所有权。HTTP入口保留既有助手的薄导出，供现有内部调用者迁移；没有第二份执行代码。工具名称与Schema保持现有合同，不能仅因拆目录就改名。

### 选择审批方式

设置页的“Agent审批方式”可选择手动审批、仅自动通过授权的否决窗口、超时自动审批。超时模式可设置1–1440整数分钟，点击“保存审批方式”后在服务端持久保存，刷新和重启继续生效。默认手动；否决窗口只适用于当前信任3授权，同事窗口时长单独设置。流水线阶段签阅沿用阶段自己的流程。

新确认卡记录生成时的选择。开启自动审批不会把已经存在的手动卡变成自动；切回手动立即停止旧卡的自动执行，重新开启不恢复旧授权。超时到达时仍检查当前权限、项目、来源与已绑定的稿件版本；旧提案失效时重新发起。切换策略后，旧自动卡会显示“自动审批已停用”，仍可由用户手动决定。 若审批请求丢响应且暂时读不到结果，被点击卡会保持“结果待核对”；点击“重新核对结果”读取服务端状态，读取成功后才恢复可操作状态。

卡片的“批准”和“操作已完成”分别记录：实际工具完成才显示完成；失败显示未完成，中断且结果不明显示待核对。丢响应时先刷新卡片核对，重复提交同一决定读取原收据；工具已经完成后，模型后续回复失败不会使它重新执行。当前更广的工具目标/岗位与外部渠道审计仍在继续。

## Studio：工作台保持公开入口

`NinesLesson2Panels.tsx`是课程工作台薄导出；`lesson2/`按拆书、单元故事、商业大纲、控长、核心梗、提示词、追妻和文风划分。`deliverables.tsx`是交付薄导出；`deliverables/`按目录/完成状态、简介、角色、双视图大纲、正文、打包、里程碑和审校划分。草稿键、保存协议、选区、版本和作者决定保持不变；大纲双视图及正文状态不能各写一套。

## 脚本、历史证据与回归

| 目录 | 内容 |
| --- | --- |
| `scripts/acceptance` | 真实模型/HTTP/浏览器验收及同组帮助函数、离线协议回归 |
| `scripts/checks` | 结构、合同、技能、链接、基线检查 |
| `scripts/dev` | 本地访问约束与Worker启动/监督 |
| `scripts/knowledge` | 小说导入、知识索引与LLM Wiki来源包 |
| `scripts/maintenance` | 待办记录与工具指标 |

原根目录91个脚本、测试及声明文件已迁移，旧到新路径唯一清单是[`script-migrations.json`](../../scripts/script-migrations.json)。调用方式见根`package.json`，历史验收正文保留当时的路径/hash；链接检查通过迁移清单解析旧位置，不把历史证据伪装成新代码已验收。

能力验收默认从当前Worker注册和Python个人助手目录读取Schema，不再依赖忽略目录中的私人清单。`CAP_INVENTORY`只用于明确指定历史材料，正常运行不需要它。真实验收需要已安装API依赖、Node22，以及对应脚本使用的requests/python-dotenv/psutil/playwright和浏览器；API虚拟环境本身不包含Playwright。验收可能产生实际模型费用，CI中的确定性回归不应冒称真实供应商验证。

```sh
pnpm check:structure
node --test scripts/checks/check-project-layout.test.mjs
pnpm check:agents-launchable
pnpm --filter @xiezuomanju/agent-worker check:syntax
pnpm test:domain
pnpm typecheck
pnpm --filter @xiezuomanju/agent-worker test
pnpm --filter @xiezuomanju/ai-writing test:references
node scripts/checks/check-public-doc-links.mjs
```

## 防漂移与剩余长文件

[`check-project-layout.mjs`](../../scripts/checks/check-project-layout.mjs)进入CI：新增源码超过1000行、完整源码重复、API反向依赖页面、旧脚本副本、迁移目标缺失和根包脚本入口失效会失败。已有28个长文件逐项登记在[`project-layout-limits.json`](../../scripts/checks/project-layout-limits.json)，以整理时的实际行数为上限；不能通过新增宽松例外代替拆分，降至1000行以内应删除例外。

本轮主要入口变化如下。行数用于定位维护压力，不用于证明功能质量或Token节省：

| 原入口 | 整理前行数 | 本轮结果 |
| --- | ---: | --- |
| 领域工作流 | 8640 | 257行公开导出及23个主题模块 |
| Worker工具 | 4229 | 586行统一装配及24个能力模块 |
| 个人助手路由 | 4035 | 1733行HTTP/所有权入口及独立循环、上下文与能力模块 |
| 前端API | 2948 | 47行公开组装及类型/合同/资源/传输 |
| 基础课工作台 | 2138 | 10行公开导出及10个工作台/帮助模块 |
| Studio交付 | 1879 | 14行公开导出及9个面板/状态模块 |

剩余清单包含Worker会话主循环、岗位目录、其它课程面板、API作业路由及大型回归等；仍应按具体需求继续拆，不能宣称全仓文件都已变小。结构检查只能发现上述可判定的漂移，不能自动识别所有语义相近的代码，也不能代替业务回归、真实模型与作者操作验收。跨语言字符单位、不同权限和生命周期的代码不能因外形相似强行合并。


本轮验证结果：API 1787通过/6跳过，Worker576、Agent Runtime190、前端120、领域11、脚本与结构36、进程清理3项通过；148个Agent实际目录检查、全仓类型检查、前端构建及18份公共文档链接检查通过。构建仍提示已有大vendor chunk，不将源码拆分宣称为打包性能优化。真实MiniMax个人助手定位/续读/重启复用/越权拒绝及浏览器刷新通过（16条实际用量记录），Worker五轮新范围读取与重复/空检索诊断通过（17条实际用量记录）。两套隔离验收均清理完毕；离线测试数与真实用量记录分别统计。

目录整理早期复核（2026-12-05，后续审批接线见后续验收）：结构检查覆盖1021个源码文件、91个脚本迁移和29个历史长文件例外；结构回归3项、公共文档链接18份、Worker576项、前端124项、领域11项、个人助手历史/当前工具权限/确认绑定/初始化配置相关API49项通过，全仓类型检查、78个Worker文件语法检查和前端生产构建通过。这次复核未重新运行全量API或调用真实模型，不替代上文原始验收；前端大vendor chunk警告仍在。审批目录中的纯绑定与权限助手已有回归，完整审批执行接线尚未完成，不能据此宣称审批工程问题全部解决。

审批接线最终复核（2026-12-05）：共享能力、快捷控制/订阅、只读范围、来源/父任务/版本合同、收据和用户可选超时均已完成本批补修。API1901/6跳过，前端130/Worker576/runtime190/类型/构建/结构通过；最终真实MiniMax20次9阶段、完整源码指纹一致、隔离进程已清理。目录守卫1052源文件/91脚本/28历史上限；工作台因共用审批反馈降至999行，删除旧豁免。一次独立审查的10项发现已用回归验证补修，历史卡按钮一项暂缓；不外推为全产品发布通过。

调用因果接线复核（2026-12-06）：Python历史/读取复用共用轮次匹配，UI/Native正文与进展恢复共用Domain纯子路径；12类跨语言协议用例覆盖actor与同轮歧义。完整API1927/6跳过、前端133、Worker578、共享Node32/专项API110、类型/构建/结构1058/91/28通过；最终真实MiniMax31次11阶段、461源码指纹一致、隔离进程清理。一次审查5项重要问题经一轮补修；历史损坏重复key界面小项暂缓，不将本批等同原50项全部完成。




进程所有权复核（2026-12-06）：Worker587/API1927通过6跳过、专项Node28/工具Python4、类型/构建/结构1063/91/28通过；当前真实MiniMax63次7类一次完整验证、306源码指纹一致、隔离进程清理，预览刷新0额外调用。一次审查2重要补修及ready小项完成，无二次审查。POSIX生命周期所有权与Windows/阻塞JS的独立监督边界见工程经验附录G，不外推为全产品完成。

用户单窗口收口（2026-12-06）：本轮未新增或重构业务模块。九组现有功能经实际浏览器、持久写入/下载及MiniMax验证通过；目录与未来增强边界见工程经验附录H，不再为全平台/极端并发追加默认改动。
