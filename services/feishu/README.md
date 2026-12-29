# 飞书通道（Personal Agent 手机入口）

本地写作工具的飞书 Bot：单聊 / 群聊指挥 Personal Agent，收进度、确认卡片与主动提案。

## 启动

```bash
# 根目录 .env 配置 FEISHU_APP_ID / FEISHU_APP_SECRET
pnpm dev:feishu
```

单独启动只负责接收消息。需要写作和提醒时，在未单独启动进程的环境里用以下命令同时启用 API、两类 Worker、飞书和调度器。

```text
pnpm xzm stack up --feishu --scheduler
```

`pnpm dev:stack` 会提示上述终端列表。

## 飞书开放平台

1. 创建企业自建应用，开启 **机器人** 能力。
2. 开通收发 IM / 发互动卡片等权限，并**发布应用版本**。
3. 事件订阅选 **长连接**（不要用公网 Webhook），订阅：
   - `im.message.receive_v1`
   - 卡片回调 `card.action.trigger`（互动确认）
4. 把 App ID / Secret 写入仓库根 `.env`（勿提交）。

主仓库总览与服务器步骤见根目录 [`README.zh-CN.md`](../../README.zh-CN.md)「飞书对话」。

## 环境变量

| 变量 | 说明 |
|------|------|
| `FEISHU_APP_ID` | 应用 ID |
| `FEISHU_APP_SECRET` | 应用密钥 |
| `FEISHU_BOT_OPEN_ID` | 机器人自身 open_id，用于区分群里 @ 的对象 |
| `FEISHU_ALLOWED_OPEN_IDS` | 允许访问本工作区的发送者 open_id，逗号分隔。开发模式留空允许所有有身份的发送者，共享整个工作区，只在可信环境使用 |
| `FEISHU_GROUP_POLICY` | `mention`（默认，控制命令需 @，写作触发词仍可唤起）或 `always` |
| `FEISHU_DEFAULT_CHAT_ID` | 仅供无会话来源的主动推送使用。留空不外发全局通知，绑定会话的消息只回原会话 |
| `FEISHU_WATCHDOG_STUCK_MINUTES` | AgentRun 卡住告警分钟（默认 15） |
| `FEISHU_PROGRESS_VERBOSE` | `false` 合并进度；`true` 逐条 tool |

## 服务器部署（飞书对话）

长连接由飞书进程主动建立，只需要出网。每个工作区只运行一个飞书监听器和一个调度器。Web 可选。常驻部署先设置上表的应用凭据、机器人和用户 open_id、模型凭据以及至少 32 字符的随机 `LOCAL_API_TOKEN`。不要将密钥写入命令行、日志或 Git。

以下方式在独立的 Docker 环境启用，端口 6379 和 8000 必须可用。Compose 使用自己的数据卷，**不会自动接管本地开发库**。已有部署先备份数据库、附件与会话，再按相同版本迁移。私有知识文件默认不打包，按需将目录只读挂载至各检索进程的 `/workspace/knowledge`。

```bash
docker compose -f docker-compose.yml -f docker-compose.always-on.yml --profile app config --quiet
docker compose -f docker-compose.yml -f docker-compose.always-on.yml --profile app up -d --build
docker compose -f docker-compose.yml -f docker-compose.always-on.yml --profile app ps
```

- 基础配置不启动飞书。叠加配置启用退出后重启，手动停止的进程保持停止。健康检查只控制启动顺序，不能检测长连接假死。
- 先在测试会话私聊 `/status`，再发「十分钟后提醒我检查校样」，用 `/timers` 核对。重启调度器后核对原会话只收到一次、其他会话无通知。暂停或取消前先核对任务和确认卡片。
- 查不到提醒时依次检查调度器心跳、任务的下次执行时间、会话是否已重置和发件箱错误。旧会话失效时在新会话重新创建。不要盲目重放未知结果的写操作。
- 更新代码要让 API、Worker、飞书和调度器使用同一版本。回滚先停止接收新任务，再恢复配套镜像和数据。用 `stop` 保留数据卷。

## 行为摘要

- **单聊**：任意文本 → Supervisor。
- **群聊**：默认需 @ Bot；或命中「帮我写 / 生成核心梗…」等写作触发词。
- **控制命令**：`/help` `/status` `/reset` `/project` `/followup` `/timers`
- **确认**：互动卡片批准/拒绝（也可用文字「批准」「拒绝」）；统一走 `respond_conversation_impl`。
- **主动**：scheduler `gap_scan` 提案 / 定时任务 / AgentRun 完成会 announce 到绑定 chat。
- **会话**：单用户 `demo_user`；按 `external_chat_id` 隔离；`/project` 绑定写作项目（跨 Web/飞书共享记忆）。
- **Markdown**：出站正文/报告用互动卡片 `lark_md` 渲染（纯 `text` 不渲染 MD）；短进度可仍为 text。`FEISHU_PROGRESS_VERBOSE` 控制是否逐条推 tool 进度。

## 模块

| 文件 | 职责 |
|------|------|
| `main.py` | WS 长连接入口 |
| `ingress.py` | 入站过滤与控制命令 |
| `session.py` | Conversation / FeishuIdentity |
| `delivery.py` | 文本/卡片/进度出站 |
| `cards.py` | 确认与提案卡片 |
| `handler.py` | 异步队列、Supervisor、Watchdog |

共享出站：`services/api/app/feishu_notify.py`（scheduler / jobs 也可调用）。
