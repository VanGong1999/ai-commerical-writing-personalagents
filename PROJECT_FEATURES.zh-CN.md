# 功能清单与代码入口

配套 [项目复核报告](PROJECT_REVIEW.zh-CN.md)，快照对应 `22089ac`。来源为运行时 `app.main.api.openapi()`、`scripts/acceptance/capability-inventory.mjs` 和仓库内岗位与技能目录。清单表示可发现的定义，不能当作逐项真实执行记录。

## 工作台路由

共 27 条。带参数的路由使用隔离项目、漫剧体裁和合成文档。另测独立知识库的根入口。

`/`、`/inspiration`、`/projects`、`/projects/new`、`/projects/$id`、`/studio/$format`、`/studio`、`/kb`、`/kb/docs/$id`、`/kb/graph/$id`、`/kb/tropes`、`/kb/hotspots`、`/kb/crawler`、`/prompts`、`/skills`、`/colleague`、`/bots`、`/bots/templates`、`/routines`、`/tokens`、`/memory`、`/settings`、`/jobs`、`/runs`、`/dashboard`、`/eval`、`/agent`

## HTTP 接口

下列路径统一加 `/api/v1`，共 285 条路径，338 个方法与路径组合。另有应用级 `GET /health` 和 `GET /ready`。按首个标签统计，未标注的就绪检查归入 diagnostics。

### acceptance · 1

- `GET /acceptance/environment`

### agents · 16

- `GET /agents/catalog`
- `POST /agents/done-check`
- `POST /agents/fleet`
- `GET /agents/fleet/{fleet_id}`
- `POST /agents/fleet/{fleet_id}/confirm-merge`
- `PATCH /agents/fleet/{fleet_id}/member`
- `GET /agents/fleets`
- `POST /agents/handoff`
- `GET /agents/harness/capabilities`
- `GET /agents/overview`
- `POST /agents/policy/resume`
- `GET /agents/skills`
- `GET /agents/skills/{skill_id}`
- `POST /agents/stage-lock`
- `GET /agents/stages`
- `GET /agents/stages/{fmt}`

### assistant · 7

- `GET /activity`
- `POST /assistant/chat`
- `GET /assistant/context`
- `POST /assistant/cowrite`
- `POST /assistant/llm-chat`
- `GET /projects/{project_id}/artifacts/{artifact_id}/versions`
- `POST /projects/{project_id}/artifacts/{artifact_id}/versions/{version_id}/rollback`

### autopilot · 1

- `POST /autopilot/start`

### backups · 9

- `GET /backups`
- `POST /backups/exports`
- `POST /backups/restores`
- `GET /backups/status`
- `GET / DELETE /backups/{identity}`
- `GET /backups/{identity}/download`
- `POST /backups/{identity}/preview`
- `POST /backups/{identity}/restore`

### bots · 24

- `GET / POST /bots`
- `POST /bots/coverage`
- `POST /bots/import`
- `GET /bots/interview/questions`
- `GET /bots/roster`
- `GET /bots/squads`
- `GET / POST /bots/teams`
- `GET / PATCH / DELETE /bots/teams/{team_id}`
- `GET /bots/templates`
- `GET / PATCH / DELETE /bots/{bot_id}`
- `GET /bots/{bot_id}/export`
- `POST /bots/{bot_id}/interview`
- `GET /bots/{bot_id}/memories`
- `POST /bots/{bot_id}/pin`
- `GET /bots/{bot_id}/routines`
- `GET / POST /bots/{bot_id}/skills`
- `GET /bots/{bot_id}/usage`

### context · 2

- `GET /context/artifacts/{artifact_id}/text`
- `POST /context/resolve`

### crawler · 8

- `GET / POST /crawler-sources`
- `GET /crawler-sources/reports/all`
- `GET /crawler-sources/reports/{report_id}`
- `PATCH / DELETE /crawler-sources/{source_id}`
- `GET /crawler-sources/{source_id}/reports`
- `POST /crawler-sources/{source_id}/run`

### diagnostics · 1

- `GET /diagnostics/readiness`

### eval · 38

- `GET /eval/agreement`
- `POST /eval/annotate`
- `GET /eval/annotate/queue`
- `POST /eval/best-of-n/pick`
- `POST /eval/best-of-n/rank`
- `GET /eval/case-pool`
- `POST /eval/case-pool/flag`
- `POST /eval/case-pool/{candidate_id}/attribute`
- `POST /eval/case-pool/{candidate_id}/triage`
- `POST /eval/cases/from-artifact`
- `GET / PUT /eval/config`
- `GET /eval/exemplars`
- `POST / GET /eval/feedback`
- `GET /eval/feedback/prompt-suggestions`
- `GET /eval/feedback/tags`
- `GET /eval/overview`
- `POST /eval/pairwise`
- `POST / GET /eval/preferences`
- `GET /eval/preferences/export`
- `GET /eval/rubrics`
- `PATCH /eval/rubrics/{key}`
- `GET /eval/rubrics/{key}/stats`
- `POST / GET /eval/runs`
- `GET /eval/runs/{run_id}`
- `GET /eval/runs/{run_id}/compare/{baseline_id}`
- `POST /eval/score-agent-run`
- `POST /eval/score-artifact`
- `POST /eval/seed`
- `GET / POST /eval/suites`
- `GET / POST /eval/suites/{suite_id}/cases`
- `GET /eval/trials/{trial_id}`
- `POST /eval/trials/{trial_id}/override`

### export · 2

- `POST /projects/{project_id}/artifacts/{artifact_id}/translate`
- `POST /projects/{project_id}/export`

### feedback-loop · 6

- `GET / PATCH /personalization/profile`
- `POST /personalization/profile/reset`
- `GET / POST /projects/{project_id}/feedback-loop`
- `GET /projects/{project_id}/personalization-context`

### fs · 12

- `POST /fs/edit`
- `POST /fs/find`
- `POST /fs/grep`
- `GET /fs/ls`
- `GET / POST /fs/mounts`
- `DELETE /fs/mounts/{name}`
- `GET /fs/read`
- `POST /fs/restore`
- `GET /fs/versions`
- `GET /fs/versions/{version_id}`
- `PUT /fs/write`

### jobs · 29

- `POST / GET /jobs`
- `POST /jobs/claim`
- `GET /jobs/{job_id}`
- `GET /jobs/{job_id}/branch-retry-context`
- `POST /jobs/{job_id}/cancel`
- `GET /jobs/{job_id}/events`
- `GET /jobs/{job_id}/kb-sources`
- `POST /jobs/{job_id}/retry`
- `GET /jobs/{job_id}/retry-context`
- `PATCH /jobs/{job_id}/status`
- `POST /runs`
- `GET /runs/{run_id}`
- `GET /runs/{run_id}/artifact-metadata`
- `GET /runs/{run_id}/digest`
- `POST /runs/{run_id}/knowledge-citations`
- `GET /runs/{run_id}/knowledge-doc/{doc_id}`
- `GET /runs/{run_id}/knowledge-outputs`
- `PATCH /runs/{run_id}/knowledge-outputs/{artifact_id}`
- `GET /runs/{run_id}/knowledge-role`
- `GET /runs/{run_id}/knowledge-search`
- `GET /runs/{run_id}/replay`
- `POST /runs/{run_id}/security-ask`
- `GET /runs/{run_id}/security-ask/{ask_id}`
- `POST /runs/{run_id}/security-ask/{ask_id}/respond`
- `PATCH /runs/{run_id}/status`
- `POST / GET /runs/{run_id}/steer`
- `POST /runs/{run_id}/steps`

### kb · 33

- `GET / POST /kb/docs`
- `GET / DELETE /kb/docs/{doc_id}`
- `POST /kb/docs/{doc_id}/analyze`
- `GET /kb/docs/{doc_id}/bindings`
- `DELETE /kb/docs/{doc_id}/bindings/{binding_id}`
- `POST /kb/docs/{doc_id}/compose`
- `POST /kb/docs/{doc_id}/move`
- `POST /kb/docs/{doc_id}/push-to-project`
- `GET /kb/docs/{doc_id}/reports`
- `PATCH /kb/docs/{doc_id}/reports/{report_id}`
- `POST /kb/docs/{doc_id}/reports/{report_type}`
- `GET /kb/docs/{doc_id}/text`
- `GET /kb/document-options`
- `GET / POST /kb/folders`
- `GET /kb/graph/{doc_id}`
- `GET / POST /kb/hotspots`
- `PATCH / DELETE /kb/hotspots/{hotspot_id}`
- `POST /kb/hotspots/{hotspot_id}/bind`
- `GET /kb/knowledge/docs/{doc_id}`
- `POST /kb/knowledge/reindex`
- `GET /kb/knowledge/search`
- `POST /kb/reindex`
- `GET /kb/search`
- `GET /kb/search/tropes`
- `GET /kb/similar/{doc_id}`
- `GET /kb/tropes`
- `GET /kb/tropes/stats`
- `PATCH /kb/tropes/{trope_id}/favorite`

### llm · 4

- `POST /llm/agent-chat`
- `POST /llm/chat`
- `GET /llm/health`
- `GET /llm/providers`

### manuscript-imports · 9

- `GET / POST /manuscript-imports`
- `GET / DELETE /manuscript-imports/{identity}`
- `POST /manuscript-imports/{identity}/commit`
- `POST /manuscript-imports/{identity}/preview`
- `GET /manuscript-imports/{identity}/sections/{section_id}`
- `GET / DELETE /manuscript-imports/{identity}/source`

### memory-ext · 14

- `GET / POST /memory/dreams`
- `GET /memory/dreams/{dream_id}`
- `POST /memory/dreams/{dream_id}/accept-all`
- `PATCH /memory/dreams/{dream_id}/changes/{change_id}`
- `POST /memory/dreams/{dream_id}/merge`
- `POST /memory/dreams/{dream_id}/reject`
- `GET / POST /memory/mounts`
- `POST /memory/mounts/bootstrap`
- `GET / POST /memory/stores`
- `GET /memory/stores/{store_id}`
- `POST /memory/stores/{store_id}/retire`

### misc · 39

- `POST /colleague/scan`
- `GET /dashboard/summary`
- `GET /internal/llm-governor`
- `POST /internal/llm-governor/report`
- `POST /maintenance/recalc-token-usage`
- `GET / PUT / DELETE /memory/file`
- `POST /memory/freeze`
- `GET /memory/ledger-page`
- `GET /memory/page`
- `POST /memory/rollback`
- `POST /memory/search`
- `POST /memory/touch`
- `GET /memory/tree`
- `GET / POST /memory/versions`
- `POST /projects/{project_id}/runs/{run_id}/proposal-checklist`
- `GET /prompts`
- `GET /prompts/packs`
- `POST /prompts/validate`
- `GET / POST /scheduled-tasks`
- `DELETE / PATCH /scheduled-tasks/{task_id}`
- `GET / PATCH /settings/app`
- `GET / PATCH /settings/llm-traffic`
- `GET / POST /settings/providers`
- `POST /settings/providers/test`
- `DELETE /settings/providers/{provider_id}`
- `PATCH /settings/providers/{provider_id}/default`
- `GET /task-proposals`
- `POST /task-proposals/{proposal_id}/approve`
- `POST /task-proposals/{proposal_id}/dismiss`
- `GET /usage`
- `GET /usage/summary`

### ontology · 11

- `POST /ontology/actions/submit`
- `GET /ontology/cutover/artifact-types`
- `GET /ontology/formats/{fmt}/bindings`
- `GET /ontology/objects/{rid}`
- `GET /ontology/projects/{project_id}/actions`
- `POST /ontology/projects/{project_id}/import-kb-graph/{doc_id}`
- `GET /ontology/projects/{project_id}/links`
- `GET /ontology/projects/{project_id}/objects`
- `GET /ontology/projects/{project_id}/scenarios`
- `POST /ontology/query`
- `GET /ontology/registry`

### personal-agent · 16

- `GET / POST /conversations`
- `GET /conversations/_backend/overview`
- `GET /conversations/{conversation_id}`
- `POST /conversations/{conversation_id}/chat`
- `GET /conversations/{conversation_id}/inbox`
- `GET /conversations/{conversation_id}/messages`
- `GET /conversations/{conversation_id}/messages/{message_id}/feishu-delivery`
- `POST /conversations/{conversation_id}/messages/{message_id}/feishu-retry`
- `POST /conversations/{conversation_id}/respond`
- `GET /conversations/{conversation_id}/runtime`
- `GET /conversations/{conversation_id}/steps`
- `GET /conversations/{conversation_id}/stream`
- `GET /conversations/{conversation_id}/subscriptions`
- `POST /conversations/{conversation_id}/subscriptions/{sub_id}`
- `GET /conversations/{conversation_id}/timeline`

### projects · 21

- `GET / POST /projects`
- `GET / PATCH / DELETE /projects/{project_id}`
- `GET /projects/{project_id}/analytics-charts`
- `GET / POST /projects/{project_id}/artifacts`
- `PATCH / DELETE /projects/{project_id}/artifacts/{artifact_id}`
- `POST /projects/{project_id}/artifacts/{artifact_id}/adopt`
- `DELETE /projects/{project_id}/artifacts/{artifact_id}/purge`
- `POST /projects/{project_id}/artifacts/{artifact_id}/restore`
- `POST /projects/{project_id}/duplicate`
- `POST /projects/{project_id}/logic-ack`
- `DELETE /projects/{project_id}/purge`
- `GET /projects/{project_id}/replay`
- `POST /projects/{project_id}/restore`
- `GET / POST /projects/{project_id}/snapshots`
- `POST /projects/{project_id}/snapshots/{snapshot_id}/restore`

### quality · 1

- `POST /quality/deai-detect`

### revalidations · 3

- `GET /runs/{run_id}/revalidation-admission`
- `GET /runs/{run_id}/revalidation-context`
- `POST /runs/{run_id}/revalidations`

### settings · 2

- `GET / PATCH /settings/approval-policy`

### tasks · 21

- `GET /tasks/audit`
- `GET / POST /tasks/groups`
- `GET / PATCH /tasks/groups/{group_id}`
- `POST /tasks/groups/{group_id}/cancel`
- `GET /tasks/instances`
- `GET /tasks/instances/{run_id}`
- `GET /tasks/metrics`
- `POST /tasks/runs/{run_id}/approve`
- `POST /tasks/runs/{run_id}/cancel`
- `PATCH /tasks/runs/{run_id}/heartbeat`
- `POST /tasks/runs/{run_id}/lease`
- `POST /tasks/runs/{run_id}/pause`
- `PATCH /tasks/runs/{run_id}/progress`
- `POST /tasks/runs/{run_id}/release`
- `POST /tasks/runs/{run_id}/resume`
- `POST /tasks/runs/{run_id}/stop`
- `POST /tasks/runs/{run_id}/update`
- `GET /tasks/stream`
- `GET /tasks/summary`

### workbench · 8

- `GET / POST /analytics/projects/{project_id}`
- `GET / POST /inspirations`
- `GET /inspirations/{inspiration_id}`
- `POST /inspirations/{inspiration_id}/expand`
- `GET / POST /swap-plans`

## 工具

### 总编 · 53

- `tool_search`、`tool_invoke`、`search_tools`、`invoke_tool`、`search_agents`、`search_knowledge`、`list_projects`
- `get_project`、`list_artifacts`、`record_writing_feedback`、`adopt_artifact`、`run_agent`、`create_fleet`、`subagent_spawn`
- `list_agents`、`get_stage_graph`、`list_proposals`、`approve_proposal`、`cowrite`、`read_memory`、`write_memory`
- `scratchpad`、`create_project`、`list_schedules`、`manage_schedule`、`schedule_task`、`crawl_hotspots`、`navigate`
- `plan`、`ls`、`read`、`write`、`edit`、`grep`、`find`
- `follow_up`、`agent_status`、`stop_agent`、`agent_ps`、`agent_inspect`、`agent_pause`、`agent_resume`
- `steer_agent`、`start_async_task`、`check_async_task`、`update_async_task`、`cancel_async_task`、`list_async_tasks`、`read_artifact`
- `save_artifact`、`list_artifact_versions`、`rollback_artifact`、`start_studio_batch`

### Agent Worker · 82

- `tool_search`、`tool_schema_get`、`tool_invoke`、`skill_list`、`skill_read`、`done_check`、`gate_run`
- `artifact_create`、`artifact_list`、`bible_read`、`memory_search`、`artifact_update`、`project_get`、`diff_artifacts`
- `export_doc`、`usage_log`、`job_enqueue`、`job_cancel`、`subagent_spawn`、`stage_lock`、`table_write`
- `ontology_action`、`ontology_query`、`bible_write`、`memory_get`、`memory_list`、`memory_write`、`lesson_note`
- `memory_merge`、`memory_grep`、`memory_freeze`、`kb_search`、`kb_read`、`kb_write_report`、`web_search`
- `checklist_open`、`want_how_concretize`、`cool_stack_score`、`trope_coverage`、`option_enumerate`、`spec_pitch_validate`、`clip_candidate_extract`
- `witness_suggest`、`voice_diversity_score`、`info_asymmetry_tag`、`ner_realworld`、`beat20_scaffold`、`midpoint_locator`、`paywall_slots`
- `payoff_ledger_read`、`payoff_ledger`、`suspense_budget_check`、`outline_table`、`exchange_chain_step`、`one_plus_one_suggest`、`hook_100word_check`
- `scene_triple_validate`、`format_scene_header`、`same_loc_task_change_check`、`location_merge_suggest`、`speak_aloud_lint`、`speak_aloud_hint`、`line_split_attitude_info_subtext`
- `ab_pingpong_detect`、`finger_simplify`、`prompt_render`、`prompt_validate_lock`、`prompt_4part_build`、`lapi_checklist`、`scan_banned_phrases`
- `scan_length`、`scan_hook_present`、`regex_redline`、`decay_detect`、`duration_risk_flag`、`similarity_heuristic`、`fs_ls`
- `fs_read`、`fs_write`、`fs_edit`、`fs_grep`、`fs_find`

Worker 目录额外保留 `bash` 占位，无可执行 Schema，上述统计已排除。

### Bot 扩展 · 22

由 [bot_runtime.py](services/api/app/bot_runtime.py) 按身份选择性开放，计数独立于总编目录。

- `ask_bot`、`bot_create`、`bot_inspect`、`bot_list`、`bot_update`、`catch_up`、`chat_audit`
- `delegate_to_bot`、`deliver_result`、`halt_pipeline`、`learn_correction`、`report_to`、`restate_intent`
- `routine_audit`、`routine_create`、`routine_list`、`routine_update`、`show_memories`
- `skill_list`、`skill_run`、`skill_save`、`skill_update`

## 岗位和技能

148 个岗位分布在 17 个团队，直接引用 134 个不同的技能文件。点击技能路径可查看触发条件、步骤、门禁和交付说明。

| 团队 | 岗位 | ID | 技能 |
|---|---|---|---|
| IP | 情绪量化 | `ip.emotion_quant` | [ip/emotion-quant](packages/agent-runtime/skills/ip/emotion-quant/SKILL.md) |
| IP | 搭积木重构 | `ip.rebuild` | [ip/rebuild-blocks](packages/agent-runtime/skills/ip/rebuild-blocks/SKILL.md) |
| IP | 选书四指标 | `ip.select_score` | [ip/select-score](packages/agent-runtime/skills/ip/select-score/SKILL.md) |
| IP | 单元减法 | `ip.unit_cut` | [ip/unit-cut](packages/agent-runtime/skills/ip/unit-cut/SKILL.md) |
| 交付 | 接活注意备忘 | `deliver.contract_notes` | [duanju/deliver/contract-notes](packages/agent-runtime/skills/duanju/deliver/contract-notes/SKILL.md) |
| 交付 | 导语交付（别名） | `deliver.logline` | [deliver/logline](packages/agent-runtime/skills/deliver/logline/SKILL.md) |
| 交付 | 投稿打包 | `deliver.pitch_pack` | [manju/pitch-pack](packages/agent-runtime/skills/manju/pitch-pack/SKILL.md) |
| 交付 | 八类制作规格 | `deliver.spec8` | [duanju/deliver/spec-8](packages/agent-runtime/skills/duanju/deliver/spec-8/SKILL.md) |
| 交付 | 短剧投稿包 | `deliver.submission_pack` | [duanju/deliver/pitch-pack](packages/agent-runtime/skills/duanju/deliver/pitch-pack/SKILL.md) |
| 人设 | 对手阶梯 | `char.antagonist_ladder` | [duanju/character/antag-ladder](packages/agent-runtime/skills/duanju/character/antag-ladder/SKILL.md) |
| 人设 | Big5人设卡 | `char.bible_big5` | [character/big5-desire-fear](packages/agent-runtime/skills/character/big5-desire-fear/SKILL.md) |
| 人设 | 人物小传 | `char.bio_manju` | [manju/bio](packages/agent-runtime/skills/manju/bio/SKILL.md) |
| 人设 | 共情三要素 | `char.empathy_3` | [duanju/character/empathy-3](packages/agent-runtime/skills/duanju/character/empathy-3/SKILL.md) |
| 人设 | 感情线八步精简 | `char.love_8step` | [duanju/character/love-8-lite](packages/agent-runtime/skills/duanju/character/love-8-lite/SKILL.md) |
| 人设 | 短剧小传五维 | `char.mini_bio` | [duanju/character/bio-5](packages/agent-runtime/skills/duanju/character/bio-5/SKILL.md) |
| 人设 | 命名规范 | `char.naming` | [duanju/character/naming-duanju](packages/agent-runtime/skills/duanju/character/naming-duanju/SKILL.md) |
| 人设 | 人物关系网 | `char.relation_net` | [kb/graph-build](packages/agent-runtime/skills/kb/graph-build/SKILL.md) |
| 人设 | 人设七步法 | `char.seven_step` | [character/seven-step](packages/agent-runtime/skills/character/seven-step/SKILL.md) |
| 人设 | 灵魂拷问 | `char.soul_check` | [character/soul-check](packages/agent-runtime/skills/character/soul-check/SKILL.md) |
| 人设 | 声口档案 | `char.voice_profile` | [character/voice-profile](packages/agent-runtime/skills/character/voice-profile/SKILL.md) |
| 其他 | 交换法01 | `ai.exchange` | [duanju/ai_collab/exchange-01](packages/agent-runtime/skills/duanju/ai_collab/exchange-01/SKILL.md) |
| 其他 | 数据复盘建议 | `analytics.review` | [analytics/review](packages/agent-runtime/skills/analytics/review/SKILL.md) |
| 其他 | 提示词四段式 | `prompt.four_part` | [ai-collab/prompt-4part](packages/agent-runtime/skills/ai-collab/prompt-4part/SKILL.md) |
| 场景 | 喜剧元素嵌入 | `scene.comedy` | [duanju/genre_ext/comedy-elements](packages/agent-runtime/skills/duanju/genre_ext/comedy-elements/SKILL.md) |
| 场景 | 扩写阶梯 | `scene.expand_ladder` | [duanju/scene/expand-ladder](packages/agent-runtime/skills/duanju/scene/expand-ladder/SKILL.md) |
| 场景 | 地点预算 | `scene.location_budget` | [duanju/scene/location-budget](packages/agent-runtime/skills/duanju/scene/location-budget/SKILL.md) |
| 场景 | 开篇七招（规范名） | `scene.opening7` | [duanju/scene/opening-7](packages/agent-runtime/skills/duanju/scene/opening-7/SKILL.md) |
| 场景 | 开场七法 | `scene.opening8` | [duanju/scene/opening-7](packages/agent-runtime/skills/duanju/scene/opening-7/SKILL.md) |
| 场景 | 解决方案多开 | `scene.solution_fanout` | [duanju/scene/solution-fanout](packages/agent-runtime/skills/duanju/scene/solution-fanout/SKILL.md) |
| 场景 | 三角情节 | `scene.triangle` | [duanju/scene/triangle-plot](packages/agent-runtime/skills/duanju/scene/triangle-plot/SKILL.md) |
| 场景 | 场三件事 | `scene.triple` | [duanju/scene/scene-triple](packages/agent-runtime/skills/duanju/scene/scene-triple/SKILL.md) |
| 场景 | 视觉化场面 | `scene.visualize` | [duanju/scene/visualize-space](packages/agent-runtime/skills/duanju/scene/visualize-space/SKILL.md) |
| 女频 | 女频变现适配 | `female.monetize` | [female_long/monetize](packages/agent-runtime/skills/female_long/monetize/SKILL.md) |
| 女频 | 女频节奏配比 | `female.pace` | [female_long/pace-ratio](packages/agent-runtime/skills/female_long/pace-ratio/SKILL.md) |
| 女频 | 女频雷区 | `female.risk` | [female_long/risk-list](packages/agent-runtime/skills/female_long/risk-list/SKILL.md) |
| 女频 | 感情张力拉扯 | `female.tension` | [female_long/tension-pull](packages/agent-runtime/skills/female_long/tension-pull/SKILL.md) |
| 女频 | 女频信息差流水线 | `struct.female_omni` | [duanju/topic/female-omni](packages/agent-runtime/skills/duanju/topic/female-omni/SKILL.md) |
| 审校 | 洗稿边界体检 | `imitate.wash` | [imitate/wash-boundary](packages/agent-runtime/skills/imitate/wash-boundary/SKILL.md) |
| 审校 | AI 味检测提示 | `qc.ai_detect_hint` | [qc/ai-detect-hint](packages/agent-runtime/skills/qc/ai-detect-hint/SKILL.md) |
| 审校 | AI质检反问 | `qc.ai_question` | [qc/ai-self-question](packages/agent-runtime/skills/qc/ai-self-question/SKILL.md) |
| 审校 | 圣经注入守卫 | `qc.bible_guard` | [quality/bible-guard](packages/agent-runtime/skills/quality/bible-guard/SKILL.md) |
| 审校 | 去 AI 味 | `qc.de_ai` | [quality/de-ai-v3.8](packages/agent-runtime/skills/quality/de-ai-v3.8/SKILL.md) |
| 审校 | 男女频路径 | `qc.gender_path` | [duanju/character/gender-path](packages/agent-runtime/skills/duanju/character/gender-path/SKILL.md) |
| 审校 | 人工校稿清单 | `qc.human_checklist` | [gates/logic-ack](packages/agent-runtime/skills/gates/logic-ack/SKILL.md) |
| 审校 | 短剧人工校稿 | `qc.human_qc_duanju` | [duanju/qc/human-qc-duanju](packages/agent-runtime/skills/duanju/qc/human-qc-duanju/SKILL.md) |
| 审校 | 代入感审计 | `qc.immersion` | [quality/immersion-audit](packages/agent-runtime/skills/quality/immersion-audit/SKILL.md) |
| 审校 | 逻辑启发式扫描 | `qc.logic_heuristic` | [qc/logic-heuristic](packages/agent-runtime/skills/qc/logic-heuristic/SKILL.md) |
| 审校 | 短剧红线 | `qc.redline` | [duanju/compliance/redline-duanju](packages/agent-runtime/skills/duanju/compliance/redline-duanju/SKILL.md) |
| 审校 | 修改20条 | `qc.revise20` | [duanju/revise/revise-20](packages/agent-runtime/skills/duanju/revise/revise-20/SKILL.md) |
| 审校 | 展示非告知 | `qc.show_dont_tell` | [quality/show-dont-tell](packages/agent-runtime/skills/quality/show-dont-tell/SKILL.md) |
| 审校 | 相似度边界 | `qc.similarity` | [quality/similarity-boundary](packages/agent-runtime/skills/quality/similarity-boundary/SKILL.md) |
| 拆书 | 拆书情绪曲线 | `dissect.emotion_curve` | [kb/dissect-emotion-curve](packages/agent-runtime/skills/kb/dissect-emotion-curve/SKILL.md) |
| 拆书 | 猜书对标 | `dissect.guess` | [kb/dissect-guess](packages/agent-runtime/skills/kb/dissect-guess/SKILL.md) |
| 拆书 | 拆书参数（别名） | `dissect.param` | [kb/dissect-params](packages/agent-runtime/skills/kb/dissect-params/SKILL.md) |
| 拆书 | 拆书参数 | `dissect.params` | [kb/dissect-params](packages/agent-runtime/skills/kb/dissect-params/SKILL.md) |
| 拆书 | 女频拉片诊断 | `dissect.pull_female` | [duanju/dissect/pull-female](packages/agent-runtime/skills/duanju/dissect/pull-female/SKILL.md) |
| 拆书 | 男频拉片诊断 | `dissect.pull_male` | [duanju/dissect/pull-male](packages/agent-runtime/skills/duanju/dissect/pull-male/SKILL.md) |
| 拆书 | 拆书七步法 | `dissect.seven_steps` | [kb/dissect-seven-steps](packages/agent-runtime/skills/kb/dissect-seven-steps/SKILL.md) |
| 拆书 | 文风抽取 | `dissect.style_extract` | [kb/dissect-style-extract](packages/agent-runtime/skills/kb/dissect-style-extract/SKILL.md) |
| 拆书 | 桥段挖掘 | `dissect.trope_mine` | [kb/dissect-trope-mine](packages/agent-runtime/skills/kb/dissect-trope-mine/SKILL.md) |
| 拆书 | 单元故事拆解 | `dissect.unit_story` | [kb/dissect-unit-story](packages/agent-runtime/skills/kb/dissect-unit-story/SKILL.md) |
| 拆书 | 拆书报告流水线 | `kb.report_pipeline` | [kb/report-pipeline](packages/agent-runtime/skills/kb/report-pipeline/SKILL.md) |
| 换元 | 换元改纲 | `swap.apply_outline` | [swap/apply-outline](packages/agent-runtime/skills/swap/apply-outline/SKILL.md) |
| 换元 | 换元诊断 | `swap.diagnose` | [swap/master](packages/agent-runtime/skills/swap/master/SKILL.md) |
| 换元 | 换元生成（别名） | `swap.generate` | [swap/master](packages/agent-runtime/skills/swap/master/SKILL.md) |
| 换元 | 换元规划 | `swap.master` | [swap/master](packages/agent-runtime/skills/swap/master/SKILL.md) |
| 换元 | 换元计划（别名） | `swap.plan` | [swap/master](packages/agent-runtime/skills/swap/master/SKILL.md) |
| 正文 | 仿节奏 | `imitate.rhythm` | [imitate/rhythm](packages/agent-runtime/skills/imitate/rhythm/SKILL.md) |
| 正文 | 台词三层 | `prose.dialogue_formula` | [duanju/dialogue/attitude-info-subtext](packages/agent-runtime/skills/duanju/dialogue/attitude-info-subtext/SKILL.md) |
| 正文 | 台词加压 | `prose.dialogue_pressure` | [manju/dialogue-pressure](packages/agent-runtime/skills/manju/dialogue-pressure/SKILL.md) |
| 正文 | 台词个性化 | `prose.dialogue_voice` | [manju/dialogue-voice](packages/agent-runtime/skills/manju/dialogue-voice/SKILL.md) |
| 正文 | 单集 enrichment | `prose.enrich_ep` | [short_novel/enrich-ep](packages/agent-runtime/skills/short_novel/enrich-ep/SKILL.md) |
| 正文 | 分集正文 | `prose.episode_body` | [manju/episode-body](packages/agent-runtime/skills/manju/episode-body/SKILL.md) |
| 正文 | 字数衰减校正 | `prose.length_decay_fix` | [manju/length-decay-fix](packages/agent-runtime/skills/manju/length-decay-fix/SKILL.md) |
| 正文 | 小说分章正文 | `prose.novel_body` | [short_novel/chapter-body](packages/agent-runtime/skills/short_novel/chapter-body/SKILL.md) |
| 正文 | 分集规格校正 | `prose.qa_correct` | [manju/qa-correct](packages/agent-runtime/skills/manju/qa-correct/SKILL.md) |
| 正文 | 短篇开篇吸引 | `prose.short_opening` | [short_novel/opening-attract](packages/agent-runtime/skills/short_novel/opening-attract/SKILL.md) |
| 正文 | 去小说化分镜 | `prose.storyboard` | [manju/storyboard](packages/agent-runtime/skills/manju/storyboard/SKILL.md) |
| 男频 | 男频爽点密度 | `male.cool_density` | [male_long/cool-density](packages/agent-runtime/skills/male_long/cool-density/SKILL.md) |
| 男频 | 男频金手指 | `male.gold_finger` | [male_long/gold-finger-cap](packages/agent-runtime/skills/male_long/gold-finger-cap/SKILL.md) |
| 男频 | 不卡文神器+搭台子 | `male.no_stuck` | [male_long/no-stuck](packages/agent-runtime/skills/male_long/no-stuck/SKILL.md) |
| 男频 | 男频开篇钩 | `male.opening` | [male_long/opening-hook](packages/agent-runtime/skills/male_long/opening-hook/SKILL.md) |
| 男频 | 男频雷区 | `male.risk` | [male_long/risk-list](packages/agent-runtime/skills/male_long/risk-list/SKILL.md) |
| 男频 | 男频升级循环 | `male.upgrade_loop` | [male_long/upgrade-loop](packages/agent-runtime/skills/male_long/upgrade-loop/SKILL.md) |
| 男频 | 金手指设定（别名） | `world.gold_finger` | [male_long/gold-finger-cap](packages/agent-runtime/skills/male_long/gold-finger-cap/SKILL.md) |
| 知识 | 关系图谱（别名） | `graph.build` | [kb/graph-build](packages/agent-runtime/skills/kb/graph-build/SKILL.md) |
| 知识 | 知识库自动打标 | `kb.auto_tag` | [kb/auto-tag](packages/agent-runtime/skills/kb/auto-tag/SKILL.md) |
| 知识 | 知识图谱构建 | `kb.graph_build` | [kb/graph-build](packages/agent-runtime/skills/kb/graph-build/SKILL.md) |
| 知识 | 世界观 Bible（别名） | `world.bible` | [topic/world-setting](packages/agent-runtime/skills/topic/world-setting/SKILL.md) |
| 知识 | 设定收敛 | `world.setting_cap` | [structure/setting-cap](packages/agent-runtime/skills/structure/setting-cap/SKILL.md) |
| 结构 | 100集四幕 | `struct.act100_manju` | [structure/act100-four-acts](packages/agent-runtime/skills/structure/act100-four-acts/SKILL.md) |
| 结构 | 二十节拍 | `struct.beat20` | [duanju/structure/beat-20](packages/agent-runtime/skills/duanju/structure/beat-20/SKILL.md) |
| 结构 | 细纲情节点 | `struct.beat_sheet` | [structure/beat-sheet](packages/agent-runtime/skills/structure/beat-sheet/SKILL.md) |
| 结构 | 八桥段落场 | `struct.bridge8` | [duanju/tropes/eight-tropes](packages/agent-runtime/skills/duanju/tropes/eight-tropes/SKILL.md) |
| 结构 | 章纲控长 | `struct.chapter_cap` | [short_novel/chapter-outline-cap](packages/agent-runtime/skills/short_novel/chapter-outline-cap/SKILL.md) |
| 结构 | 章纲 | `struct.chapter_outline` | [structure/chapter-outline](packages/agent-runtime/skills/structure/chapter-outline/SKILL.md) |
| 结构 | 追妻五部曲 | `struct.chase_wife` | [structure/chase-wife-pentalogy](packages/agent-runtime/skills/structure/chase-wife-pentalogy/SKILL.md) |
| 结构 | 矛盾六要素 | `struct.conflict` | [structure/conflict-six](packages/agent-runtime/skills/structure/conflict-six/SKILL.md) |
| 结构 | 十二爽点套路 | `struct.cool12` | [structure/cool12-maslow](packages/agent-runtime/skills/structure/cool12-maslow/SKILL.md) |
| 结构 | 18爽点选型 | `struct.cool18` | [structure/cool-18-models](packages/agent-runtime/skills/structure/cool-18-models/SKILL.md) |
| 结构 | 爽虐大事件池 | `struct.cool_expand` | [structure/cool-plot-expand](packages/agent-runtime/skills/structure/cool-plot-expand/SKILL.md) |
| 结构 | 短剧十集大纲 | `struct.ep_outline_duanju` | [duanju/structure/ep-outline-cool](packages/agent-runtime/skills/duanju/structure/ep-outline-cool/SKILL.md) |
| 结构 | 分集连续性图 | `struct.episode_graph` | [structure/episode-graph](packages/agent-runtime/skills/structure/episode-graph/SKILL.md) |
| 结构 | 前十集大纲 | `struct.episode_outline` | [manju/episode-outline](packages/agent-runtime/skills/manju/episode-outline/SKILL.md) |
| 结构 | 期待感与冲突 | `struct.expectation` | [structure/expect-conflict](packages/agent-runtime/skills/structure/expect-conflict/SKILL.md) |
| 结构 | EP11+扩展大纲 | `struct.extend_outline` | [manju/extend-outline](packages/agent-runtime/skills/manju/extend-outline/SKILL.md) |
| 结构 | 打脸三阶 | `struct.face_slap` | [structure/face-slap-tiers](packages/agent-runtime/skills/structure/face-slap-tiers/SKILL.md) |
| 结构 | 女频节奏（别名） | `struct.female_pace` | [female_long/pace-ratio](packages/agent-runtime/skills/female_long/pace-ratio/SKILL.md) |
| 结构 | 单集卡点库 | `struct.kartian` | [structure/kartian-catalog](packages/agent-runtime/skills/structure/kartian-catalog/SKILL.md) |
| 结构 | 网文总纲 | `struct.master_outline` | [structure/master-outline](packages/agent-runtime/skills/structure/master-outline/SKILL.md) |
| 结构 | 中点五型 | `struct.midpoint` | [duanju/structure/midpoint-5types](packages/agent-runtime/skills/duanju/structure/midpoint-5types/SKILL.md) |
| 结构 | 付费点十集图 | `struct.paywall` | [duanju/structure/paywall-10ep](packages/agent-runtime/skills/duanju/structure/paywall-10ep/SKILL.md) |
| 结构 | 全剧连续性图 | `struct.story_graph` | [structure/story-graph](packages/agent-runtime/skills/structure/story-graph/SKILL.md) |
| 结构 | 单元喜剧立项 | `struct.unit_arc` | [duanju/genre_ext/unit-sitcom](packages/agent-runtime/skills/duanju/genre_ext/unit-sitcom/SKILL.md) |
| 结构 | 章回体单元剧/探案规划 | `struct.unit_sitcom` | [duanju/structure/unit-sitcom](packages/agent-runtime/skills/duanju/structure/unit-sitcom/SKILL.md) |
| 结构 | 两性见证放大器 | `struct.witness_amp` | [duanju/tropes/gender-witness](packages/agent-runtime/skills/duanju/tropes/gender-witness/SKILL.md) |
| 编排 | 项目缺口巡检 | `colleague.proactive` | [colleague/proactive](packages/agent-runtime/skills/colleague/proactive/SKILL.md) |
| 编排 | 质检批判 | `harness.check_critic` | [harness/check-critic](packages/agent-runtime/skills/harness/check-critic/SKILL.md) |
| 编排 | 轨迹精炼 | `harness.refine` | [harness/refine](packages/agent-runtime/skills/harness/refine/SKILL.md) |
| 编排 | 批量正文督导 | `orch.batch_writer` | [orchestrator/batch](packages/agent-runtime/skills/orchestrator/batch/SKILL.md) |
| 编排 | 写作编排器 | `orch.writing` | [orchestrator/writing](packages/agent-runtime/skills/orchestrator/writing/SKILL.md) |
| 记忆 | 章集摘要 | `mem.chapter_summary` | [memory/chapter-summary](packages/agent-runtime/skills/memory/chapter-summary/SKILL.md) |
| 记忆 | 今日目标策展 | `mem.curator` | [memory/curator](packages/agent-runtime/skills/memory/curator/SKILL.md) |
| 记忆 | 记忆梦境巩固 | `mem.dreams` | [memory/dreams](packages/agent-runtime/skills/memory/dreams/SKILL.md) |
| 选题 | 短剧产品锁 | `biz.product_align` | [duanju/product/product-priority](packages/agent-runtime/skills/duanju/product/product-priority/SKILL.md) |
| 选题 | 灵感升级 | `inspiration.expand` | [inspiration/expand](packages/agent-runtime/skills/inspiration/expand/SKILL.md) |
| 选题 | 满级号/小号策略 | `topic.account_tier` | [duanju/topic/male-max-or-newbie](packages/agent-runtime/skills/duanju/topic/male-max-or-newbie/SKILL.md) |
| 选题 | 书名+简介+开书验证 | `topic.book_pack` | [topic/book-pack](packages/agent-runtime/skills/topic/book-pack/SKILL.md) |
| 选题 | 五大爽点 | `topic.cool_point_5` | [duanju/topic/five-cool-points](packages/agent-runtime/skills/duanju/topic/five-cool-points/SKILL.md) |
| 选题 | 核心梗批量 | `topic.core_hook_batch` | [manju/core-hook](packages/agent-runtime/skills/manju/core-hook/SKILL.md) |
| 选题 | 核心梗评审 | `topic.core_hook_critic` | [manju/core-hook-critic](packages/agent-runtime/skills/manju/core-hook-critic/SKILL.md) |
| 选题 | 选题公式 / 商品思维 | `topic.formula` | [duanju/topic/four-shells](packages/agent-runtime/skills/duanju/topic/four-shells/SKILL.md) |
| 选题 | 题材红黑榜 | `topic.genre_trim` | [topic/genre-redblack](packages/agent-runtime/skills/topic/genre-redblack/SKILL.md) |
| 选题 | 核心梗评审（别名） | `topic.hook_critic` | [manju/core-hook-critic](packages/agent-runtime/skills/manju/core-hook-critic/SKILL.md) |
| 选题 | 热点选题转化 | `topic.hotspot` | [topic/hotspot](packages/agent-runtime/skills/topic/hotspot/SKILL.md) |
| 选题 | 片名与一句话 | `topic.logline_title` | [deliver/logline](packages/agent-runtime/skills/deliver/logline/SKILL.md) |
| 选题 | 市场与投稿规格 | `topic.market_brief` | [product/manju-market-notes](packages/agent-runtime/skills/product/manju-market-notes/SKILL.md) |
| 选题 | 提案三件套 | `topic.pitch_deck` | [duanju/topic/pitch-deck](packages/agent-runtime/skills/duanju/topic/pitch-deck/SKILL.md) |
| 选题 | YY 困境映射 | `topic.resonance_yy` | [duanju/topic/yy-dilemma-map](packages/agent-runtime/skills/duanju/topic/yy-dilemma-map/SKILL.md) |
| 选题 | 选题评分 | `topic.score` | [topic/hotspot](packages/agent-runtime/skills/topic/hotspot/SKILL.md) |
| 选题 | 故事壳选型 | `topic.story_shell` | [duanju/topic/four-shells](packages/agent-runtime/skills/duanju/topic/four-shells/SKILL.md) |
| 选题 | 想看-怎么看-靠什么 | `topic.want_how` | [duanju/topic/want-how-via-what](packages/agent-runtime/skills/duanju/topic/want-how-via-what/SKILL.md) |
| 选题 | 设定包·金手指世界观 | `topic.world_setting` | [topic/world-setting](packages/agent-runtime/skills/topic/world-setting/SKILL.md) |
| 钩子 | 集尾钩多备选 | `hook.episode_alts` | [structure/episode-hook-alts](packages/agent-runtime/skills/structure/episode-hook-alts/SKILL.md) |
| 钩子 | 伏笔台账 | `hook.foreshadow_ledger` | [structure/foreshadow-ledger](packages/agent-runtime/skills/structure/foreshadow-ledger/SKILL.md) |
| 钩子 | 从爽点反推钩 | `hook.from_cool_reverse` | [duanju/expectation/from-cool-reverse](packages/agent-runtime/skills/duanju/expectation/from-cool-reverse/SKILL.md) |
| 钩子 | 一加一兑现 | `hook.one_plus_one` | [duanju/expectation/one-plus-one](packages/agent-runtime/skills/duanju/expectation/one-plus-one/SKILL.md) |
| 钩子 | 悬念四属性 | `hook.suspense_design` | [duanju/expectation/suspense-4attr](packages/agent-runtime/skills/duanju/expectation/suspense-4attr/SKILL.md) |

其余技能未直接作为岗位主技能，保留按需加载。

- [_meta](packages/agent-runtime/skills/_meta/SKILL.md)
- [feishu/im-file-send](packages/agent-runtime/skills/feishu/im-file-send/SKILL.md)
- [feishu/toolkit](packages/agent-runtime/skills/feishu/toolkit/SKILL.md)
