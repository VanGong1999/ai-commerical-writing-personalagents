# 工作流领域模块

公开入口是上一级 `nines-workflow.ts`；主题模块保存唯一的Schema、默认值与纯规则。内部直接导入主题依赖，公共入口只导出，不再存放实现。

## 业务背景

九格基础课（2.md + 3.md + 4.md + 5.md + 6.md + 8.md + 9.md + 10.md）业务逻辑领域模型。
2.md：提示词规则+指令、商业工作流术语、拆书 11 项、单元故事、核心梗 vs 情节卡、
七步法、追妻、生成控长 GenerationPolicy。
3.md：方法谱系、洗稿定基调、六大元素、一度/二度换元七步、节奏量化 RhythmQuant、
情绪上下行对照、人物三位一体、质检优先级（与 GenerationPolicy / 11 项并存，不替换）。
4.md：期待感 1+3、冲突六要素、配对、爽点四步+三类情绪链（非 5.md）、AI 筛选分。
5.md：情绪锚定/以事见人/三轮拉扯/节奏四维/导语四轴（深化薄字段，不替换 2–4）。
6.md：Maslow+cool12、装逼打脸三阶/信息差、代入感五维、文字表现力（不重建四步/三轮）。
7.md：与 6.md 同堂复用校验；深化缺口—满足/写法卡/四线心理/审稿六问（不另建 Lesson7Workflow）。
8.md：结构四层级判层→路径 A/B/C→人设/关系网/核心事件→章纲/细纲四描写→汇入短篇→AI 抽卡
（InspirationToStoryWorkflow；不重建 short_novel Stage）。
9.md：受众/扒榜/选题公式/反差缝合/导语200/全书11–13情节/处刑QC轻台（TopicSelectionWorkflow）。
10.md：Big5/欲惧秘/差异化CP/清单七栏/灵魂三问/短篇手搓12（CharacterDepthWorkflow；≠漫剧十二检）。
11.md：漫剧粗纲/集纲节奏/拒稿三检/投稿伦理/100字社交确认（ManjuPipelineWorkflow；不重建 Stage）。
12.md：三大题材轨+不推荐表+收藏>5万+提炼内核（ManjuGenreTrackWorkflow；深化设定包）。
13.md：IP 选书/锚定/单元/情绪/重构/视听/AdaptPitchPack（IpAdaptWorkflow；不重建 Stage）。
14.md：女频选题/人设/架构/八报告/留存（FemaleLongDepthWorkflow；嵌 FemaleLongWorkbench）。
15.md：女频节奏下半 paceDepth（嵌 Depth；复用 female.pace）。
16.md：考拉十二步深化（ManjuPipeline 增字段；≠ male_long）。
17.md：四步法/百集四幕/钩子（ManjuAdvancedWorkflow；不塞 Beat20）。
实操手册 SOP：COOL18/Kartian + ManjuPipeline.handbookOps（不另建 HandbookWorkflow）。
狂更猫：MaleLongEngineWorkflow（顺序闸/五段简介/主线≠核心/不卡文/循环倒推/搭台子/里程碑）；
女频四换三挂 FemaleLongDepth.fourSwapThree（链 swap，不另起换元）。
不可简化——前端工作台 / Agent 入参 / 知识库报告 bodyJson 共用此结构。

## 模块索引

- [adaptation-methods-swap-imitate-workflow.ts](adaptation-methods-swap-imitate-workflow.ts)
- [adaptation-methods.ts](adaptation-methods.ts)
- [character-depth.ts](character-depth.ts)
- [cool-face-slap-character-five-ask.ts](cool-face-slap-character-five-ask.ts)
- [cool-face-slap.ts](cool-face-slap.ts)
- [emotion-rhythm-emotion-case-skeleton.ts](emotion-rhythm-emotion-case-skeleton.ts)
- [emotion-rhythm.ts](emotion-rhythm.ts)
- [expectation-conflict.ts](expectation-conflict.ts)
- [female-long-validate-topic-six-hazards.ts](female-long-validate-topic-six-hazards.ts)
- [female-long.ts](female-long.ts)
- [foundations.ts](foundations.ts)
- [handbook-checks.ts](handbook-checks.ts)
- [inspiration-story-scene-four-completeness.ts](inspiration-story-scene-four-completeness.ts)
- [inspiration-story.ts](inspiration-story.ts)
- [ip-adaptation.ts](ip-adaptation.ts)
- [male-long.ts](male-long.ts)
- [manju-advanced.ts](manju-advanced.ts)
- [manju-genres.ts](manju-genres.ts)
- [manju-pipeline-validate-logline-social.ts](manju-pipeline-validate-logline-social.ts)
- [manju-pipeline.ts](manju-pipeline.ts)
- [topic-selection.ts](topic-selection.ts)
- [workflow-checks-conflict-six-completeness.ts](workflow-checks-conflict-six-completeness.ts)
- [workflow-checks.ts](workflow-checks.ts)

验证：`pnpm --filter @xiezuomanju/domain test` 与 `pnpm --filter @xiezuomanju/domain typecheck`。代码移动前后公开运行时501个名字保持一致，类型导出也保留；修改业务规则仍需相应业务回归。
