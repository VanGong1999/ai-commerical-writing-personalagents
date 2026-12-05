# job-worker

消费 Redis `jobs:queue`：`kb.ingest` / `kb.analyze` / 向量化 / 用量汇总等非 agent 任务。

`agent.*` 只由 Node `services/agent-worker` 消费（`jobs:agent`），本进程不处理 agent 任务。

Gate/Skill 真相源在 `packages/agent-runtime`。

```bash
cd services/job-worker && PYTHONPATH=../api:. uv run --project ../api python main.py
```

### 知识库来源写回边界

入库/拆书任务在开始时绑定文档 ID、任务所有者、原文 URI 和哈希。模型调用前后核对当前来源和任务状态；文档/报告/关系图/桥段/指纹写入时，在同一 SQLite 事务内以条件更新取得短期写权限。流水线全文索引也在自己的写事务内执行该校验。不会在等待模型时保持写锁，且流水线禁止隐式 ORM autoflush，以免只读刷新提前写入待处理文档。

模型已经返回的实际用量独立提交；随后发现原文删除、归属/绑定变化或任务取消时，仍记录调用开始时的归属与费用证据，拒绝迟到结果和后续模型调用。错误/取消恢复状态使用原始身份和来源绑定的条件 SQL，不将旧 ORM 对象重新添加到数据库。来源撤销在 Worker 中归为 cancelled，而非伪报已完成。

这些事务保证针对当前 SQLite 部署。通用重建索引路径、外部对象/向量的持久清理重试、跨进程任务抢占、跨重启的来源准入仍需后续统一；不能据此声称所有后台写入都已覆盖，或直接推广为 PostgreSQL 的并发取消保证。

### 重启与来源准入

新知识任务在API入队时写入有界sourceAdmission：文档/所有者、URI摘要和文档hash元数据，不复制inline正文。首次执行的旧任务可补一次持久绑定；已经执行过但缺少来源证明的旧重试必须重新创建任务。重启不会自动把旧任务改绑到新的URI/hash。

入库规范化产生的sourceCheckpoint与原文写入在同一受围栏事务提交，保留原始准入不变。因此先排队的分析任务可以验证“原始上传→规范原文”的合法转换。通用Job入口会覆盖客户端准入并剔除客户端checkpoint；无效docId类型在数据库查询前返回422。

KB任务只以queued→running条件更新领取，成功/运行中/失败等旧队列信封不触发handler。失败恢复必须经重试接口；来源绑定变化返回409而不重新排队。当前准入结合持久URI/hash与本地字节证明；bulk来源枚举/写入现已共用该围栏，外部对象变化仍需继续加固。

本地原文现在在一次文件读取中完成原始字节SHA、读前后身份校验和解析（DOCX/PDF从相同BytesIO解析）。已登记hash不符时停止推理；缺hash的旧任务首次读取保存有界sourceByteAdmission，重启后不能换字节。后续模型/写回事务只查文件身份、大小、mtime_ns和ctime_ns，不反复读取正文；未改变的规范原文不替换inode。字节失效后文档标failed，实际已发生用量保留。外部对象ETag和拥有主机特权者的篡改不在此保证范围。


### 批量重建索引

API以KbJobSource行保存所有者来源清单，Job载荷仅保留数量/版本。索引和完成receipt同事务提交，重试保留原清单并通过来源/文件状态/索引存在校验复用receipt。部分失败使任务失败；DB取消停止下一篇，任务页可查看来源记录、重试或继续重建。每次领取使用新kbExecutionId，不能用可重置的attempts单独判断执行权。

KB主页“更新知识搜索”调用/kb/reindex（上传资料）；/kb/knowledge/reindex仍是蒸馏方法库向量入口，不能混用。索引读新鲜度、检索噪声、外部清理和失联恢复没有因本批声明全部解决。


### 检索证据与位置版本

上传库要求完整查询词在同一来源切片/当前标题中有证据，元数据兜底使用同样的边界；feature-hash只重排证据候选，不代表语义embedding。候选先按文档限制切片，再施加总量上限。

新索引在kb_segment_positions中保存规范切片对应的原文Unicode码点起点及SHA256，和索引/receipt同事务提交。readHint携带实际正文query、offset和expectedHash，Worker须一并传给原文读取；重复词不能改从头搜索。receipt版本kb-fts-v3-source-binding，旧receipt/缺位置或来源证明时重建；已有历史索引需要作者执行“更新知识搜索”后获得准确位置，搜索本身不会重读全库原文。全文索引同时绑定owner、URI哈希、登记内容哈希及本地文件签名，查询在截断候选前拒绝失效片段；查询不重读源文件字节。旧索引缺证明时不返回正文，需作者执行“更新知识搜索”。同义词召回、其它派生索引和外部清理另行验收。


### 持久心跳与失联回收

所有Python后台类型统一以queued→running条件更新领取，事务内保存JobWorkerLease及唯一workerExecutionId；KB同时绑定kbExecutionId。默认JOB_WORKER_LEASE_SECONDS=90（5～3600秒），独立线程最多每10秒续约，等待模型或同步解析不会停掉心跳。SQLite执行SQL时核对数据库时钟，等待写锁跨过到期后不能续活；不要以等待前的Python时间判定执行权。

新Worker启动和空闲期间每10秒回收已过期执行；续期后的活执行、不同generation和无租约的历史running不会被启动操作直接判死。无证明的历史任务需要作者取消后重试。终态、ORM写入、KB来源/状态及bulk检查点须核对领取时的身份和原始任务用户；任务转移不能让旧执行采用新归属；旧PATCH状态回调不得替租约任务提交终态。失败后可从现有任务页重试，部分已提交来源/报告证据保留，实际模型用量独立留存。

Redis不可用或队列消息丢失时，从同一数据库选取已到期queued后台任务，仍以原子领取避免重复；不会领取agent.*或提前执行未来定时任务。单任务派发错误不会终止整个worker。取消仅限当前所有者的活任务，不得把已完成任务改成取消；来源状态恢复也核对当前归属、版本和其他活任务。

这些保证面向当前SQLite部署。非KB外部服务/直接SQL写手尚未全部围栏化；历史任务无执行者证明、桌面自启动/升级备份、跨进程SSE持久事件和长期锁争用负载仍需继续验收。

部署这套租约协议时需同步重启全部Python Worker。旧版本进程仍能直接写同一数据库，不能把新协议当成针对旧二进制或具有主机写权限者的数据库访问控制。


### Embedding配置与检索空间

Embedding只使用独立的EMBEDDING_BASE_URL/EMBEDDING_MODEL，以及可选EMBEDDING_API_KEY；空key表示匿名端点，绝不借用MiniMax/DeepSeek聊天密钥。未配置端点时直接使用标明semantic=false的词汇哈希，不发送embedding HTTP。HTTP200也必须通过业务错误、完整唯一index、数量、统一维度及有限数值校验；远端向量保留原维度并安全L2归一化，零方向向量降级，不能折叠到64维后与本地查询混用。请求按32项/32000字符有界批次发送；单项过大在网络前报告输入预算问题。

索引与查询共用embedding_space配方，spaceId含端点、模型、维度与算法版本。换模型/维度后不比较旧空间。上传向量额外带所有者/内容hash，embedding等待和写入前后检查来源；查询只返回当前归属/hash匹配的文档。真实上传搜索主路径仍是SQLite全文/feature-hash，语义chunk通道接入和质量评测另计。

方法库缺失00-meta/search-index.json时明确失败，不把未安装语料当成0条成功。默认knowledge/私有正文不随公开仓库分发；可用KNOWLEDGE_ROOT指定完整方法库目录（包含索引），相对路径以仓库根解析。API和Python Worker必须使用同一配置并同步重启；Node在线检索通过API访问该目录。受控验收语料不能当成已恢复私有生产语料。

方法库SQLite快照跨进程共享，绑定语料根目录和空间；重建在单事务替换并校验Worker执行权。Milvus用独立generation集合，写入完成后经CAS激活指针；失败/取消/旧generation不接管当前读路径，SQLite继续服务。集合失败不能遮蔽已提交SQLite数据。新旧语料目录不能复用同一缓存；历史无根绑定缓存需要重建。Milvus旧集合的持久清理与真实部署压测仍待完成。
