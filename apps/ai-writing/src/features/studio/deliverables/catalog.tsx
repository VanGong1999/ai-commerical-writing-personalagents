/** catalog: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { EpisodeOutlineBodySchema, type Artifact, type ProjectFormat } from "@xiezuomanju/domain";
import { bodyUnitNo } from "../pendingUnits";

/** 九格投稿公文包：核心梗 + 人物小传 + 分集大纲 + 正文 */
export type DeliverableId =
  | "package"
  | "hook"
  | "synopsis"
  | "setting"
  | "characters"
  | "outline"
  | "emotion"
  | "manuscript"
  | "qc"
  | "foresight";

export const MANJU_DELIVERABLES: {
  id: DeliverableId;
  label: string;
  hint: string;
}[] = [
  { id: "package", label: "交稿包", hint: "3 集正文 + 10 集大纲 + 小传 + 核心梗" },
  { id: "hook", label: "核心梗", hint: "标题钩 / 动机 / 危机 / 开篇" },
  { id: "synopsis", label: "一句话梗概", hint: "身份 + 矛盾 + 转折 + 金手指" },
  { id: "setting", label: "设定包", hint: "五要素 · 金手指 · 世界观" },
  { id: "characters", label: "人物小传", hint: "外貌 / 动机 / 关系网" },
  { id: "outline", label: "分集大纲", hint: "表格 ↔ 文字双视图 · 爽点/卡点" },
  { id: "emotion", label: "情绪曲线", hint: "-10～+10 量化" },
  { id: "manuscript", label: "分集正文", hint: "分镜画面 + 台词" },
  { id: "foresight", label: "伏笔钩子", hint: "从结局倒推集尾" },
  { id: "qc", label: "质检门禁", hint: "五维精修 · 去 AI 味" },
];

export const FORMAT_DELIVERABLE_OVERRIDES: Record<
  Exclude<Parameters<typeof deliverablesForFormat>[0], "manju">,
  Partial<Record<DeliverableId, { label: string; hint: string }>>
> = {
  duanju: {
    package: { label: "投稿包", hint: "十集大纲 + 人物 + 分场剧本 + 质检" },
    synopsis: { label: "一句话卖点", hint: "身份 + 欲望 + 阻力 + 反转" },
    characters: { label: "人物小传", hint: "功能位 / 欲望 / 恐惧 / 关系" },
    outline: { label: "十集大纲", hint: "爽点 / 卡点 / 集尾钩" },
    manuscript: { label: "分场剧本", hint: "场景 / 动作 / 台词" },
    qc: { label: "短剧质检", hint: "节拍 / 卡点 / 付费点" },
  },
  short_novel: {
    package: { label: "短篇交稿包", hint: "拆书参数 + 换元 + 总纲 + 章纲细纲 + 成稿" },
    synopsis: { label: "总纲/故事梗概", hint: "大期待·小期待·因果；禁止跳过直接写细纲" },
    characters: { label: "框架·人设", hint: "短篇可省世界观/金手指；文风与角色通常必填" },
    outline: {
      label: "章纲·细纲·七步法",
      hint: "单元故事排列 → 情节点控长 → 目标阻碍行动结果意外转折结局",
    },
    manuscript: { label: "正文初稿", hint: "分段 2000～3000 字；用情节点个数控长" },
    qc: { label: "修改·质检", hint: "P1框架→P2情绪节奏→P3去AI味；写一章改一章" },
  },
  male_long: {
    package: { label: "男频样章包", hint: "人设 + 卷纲 + 样章 + 爽点报告" },
    synopsis: { label: "一句话梗概", hint: "身份 + 金手指 + 升级目标" },
    characters: { label: "人设卡", hint: "主性格稳定 / 能力成长" },
    outline: { label: "卷纲章纲", hint: "升级循环 / 爽点密度" },
    manuscript: { label: "样章正文", hint: "压抑 → 爆发 → 打脸 → 新目标" },
    qc: { label: "爽点雷区", hint: "金手指限制 / 爽点对比 / 风险" },
  },
  female_long: {
    package: { label: "女频样章包", hint: "人设 + 卷纲 + 样章 + 节奏报告" },
    synopsis: { label: "一句话梗概", hint: "关系张力 + 成长目标 + 反转" },
    characters: { label: "人设卡", hint: "动机 / 关系 / 成长弧" },
    outline: { label: "卷纲章纲", hint: "追妻火葬场 / 拉扯节奏" },
    manuscript: { label: "样章正文", hint: "情绪推进 / 关系变化" },
    qc: { label: "女频质检", hint: "雷区 / 付费点 / 留存" },
  },
  ip_adapt: {
    package: { label: "改编交稿包", hint: "锚定表 + 单元 + 情绪 + 剧本" },
    synopsis: { label: "改编梗概", hint: "主语 + 冲突 + 单元 + 压缩方向" },
    characters: { label: "人物锚定", hint: "原作保留 / 合并 / 删减" },
    outline: { label: "单元故事表", hint: "主线保留 / 支线合并" },
    manuscript: { label: "压缩剧本", hint: "单集节奏 / 付费卡点" },
    qc: { label: "改编质检", hint: "情绪量化 / 信息密度 / 风险" },
  },
};

export function deliverablesForFormat(format: ProjectFormat) {
  if (format === "manju") return MANJU_DELIVERABLES;
  // 非漫剧不挂「漫剧情绪曲线 / -10~+10」交付物：各格式的节奏/爽点/情绪轨迹
  // 已在各自面板（查理五爽点 / IP 情绪轨迹 / 女频节奏）内表达，不在左栏重复漫剧口径。
  const ids = [
    "package",
    "synopsis",
    "characters",
    "outline",
    "manuscript",
    "qc",
  ] as const;
  const overrides = FORMAT_DELIVERABLE_OVERRIDES[format];
  return ids.map((id) => ({
    ...MANJU_DELIVERABLES.find((item) => item.id === id)!,
    ...overrides[id],
  }));
}

export function artifactHasBody(artifact: Artifact): boolean {
  if (artifact.bodyMarkdown?.trim()) return true;
  const body = artifact.bodyJson;
  return Boolean(body && typeof body === "object" && Object.keys(body).length > 0);
}

export function outlineIsReady(artifact: Artifact, format: ProjectFormat): boolean {
  // 非分集格式的大纲产物类型不同：章纲/细纲/总纲/卷纲都算「大纲」交付。
  const chapterLike = new Set([
    "chapter_outline",
    "beat_sheet",
    "master_outline",
    "volume_outline",
  ]);
  if (chapterLike.has(artifact.type)) {
    return artifactHasBody(artifact);
  }
  if (artifact.type !== "episode_outline") return false;
  const body = artifact.bodyJson;
  const markdown = artifact.bodyMarkdown?.trim();
  if (format === "manju" || format === "duanju") {
    const parsed = EpisodeOutlineBodySchema.safeParse({
      ...body,
      summary: body?.summary === undefined ? markdown : body.summary,
    });
    if (!parsed.success) return false;
    const outline = parsed.data;
    const hasSummary = Boolean(outline.summary.trim() || markdown);
    const hasPaywall = Boolean(
      outline.paywallPoint?.trim() ||
        outline.paywallHint?.trim() ||
        outline.cliffType.trim() ||
        outline.cliffText.trim(),
    );
    return hasSummary && outline.beats.some((beat) => beat.trim()) && hasPaywall;
  }
  const summary = body?.summary as string | undefined;
  return Boolean(summary?.trim() || markdown);
}

export type DeliverableCompletion = {
  hasHook: boolean;
  hasSynopsis: boolean;
  hasCharacters: boolean;
  hasSetting: boolean;
  hasEmotion: boolean;
  hasForesight: boolean;
  hasQc: boolean;
  outlineReadyCount: number;
  outlineTarget: number;
  bodyReadyCount: number;
  bodyCount: number;
  bodyTarget: number;
  done: Partial<Record<DeliverableId, boolean>>;
};

/** 各格式共用同一套「真实完成」判定，避免非漫剧误用漫剧四件套。 */
export function deliverableCompletion(
  format: ProjectFormat,
  artifacts: Artifact[],
  synopsis = "",
): DeliverableCompletion {
  const hasHook = artifacts.some(
    (artifact) => artifact.type === "core_hook" && artifact.status === "adopted",
  );
  const hasLogline = artifacts.some(
    (artifact) => artifact.type === "logline" && artifactHasBody(artifact),
  );
  const hasSynopsis = synopsis.trim().length >= 8 || hasLogline;
  const hasCharacters = artifacts.some(
    (artifact) => artifact.type === "character" && artifactHasBody(artifact),
  );
  const hasSetting = artifacts.some(
    (artifact) =>
      (artifact.type === "world" || artifact.type === "world_setting") &&
      artifactHasBody(artifact),
  );
  const hasEmotion = artifacts.some(
    (artifact) => artifact.type === "emotion_curve" && artifactHasBody(artifact),
  );
  const hasForesight = artifacts.some(
    (artifact) =>
      artifact.type === "foreshadow_ledger" ||
      (artifact.type === "other" && artifact.bodyJson?.kind === "foreshadow_ledger"),
  );
  const hasQc = artifacts.some(
    (artifact) => artifact.type === "qc_report" && artifact.status === "adopted",
  );
  const countUnits = (rows: Artifact[]) =>
    new Set(rows.map(row => bodyUnitNo(row) || row.id)).size;
  const outlineReadyCount = countUnits(artifacts.filter(artifact => outlineIsReady(artifact, format)));
  const manuscripts = artifacts.filter(
    (artifact) => artifact.type === (format === "duanju" ? "scene" : "manuscript"),
  );
  const bodyReadyCount = countUnits(manuscripts.filter(artifact => artifact.status === "adopted"));
  const outlineTarget = format === "manju" || format === "duanju" ? 10 : 1;
  const bodyTarget = format === "manju" ? 3 : format === "duanju" ? 10 : 1;
  const firstItemReady = format === "manju" ? hasHook : hasSynopsis;
  /** IP：AdaptPitchPack＝锚定(人设)＋单元＋情绪＋剧本；≠ 漫剧 10+3 */
  const packageDone =
    format === "ip_adapt"
      ? hasCharacters &&
        outlineReadyCount >= 1 &&
        hasEmotion &&
        bodyReadyCount >= 1
      : (format !== "duanju" || hasQc) && firstItemReady &&
        hasCharacters &&
        outlineReadyCount >= outlineTarget &&
        bodyReadyCount >= bodyTarget;

  return {
    hasHook,
    hasSynopsis,
    hasCharacters,
    hasSetting,
    hasEmotion,
    hasForesight,
    hasQc,
    outlineReadyCount,
    outlineTarget,
    bodyReadyCount,
    bodyCount: manuscripts.length,
    bodyTarget,
    done: {
      package: packageDone,
      hook: hasHook,
      synopsis: hasSynopsis,
      setting: hasSetting,
      characters: hasCharacters,
      outline: outlineReadyCount >= outlineTarget,
      emotion: hasEmotion,
      manuscript: bodyReadyCount >= bodyTarget,
      foresight: hasForesight,
      qc: hasQc,
    },
  };
}

/** 正文产物类型：duanju 场级正文落库为 scene，其余格式为 manuscript。 */
export function bodyTypesFor(format: ProjectFormat): string[] {
  return format === "duanju" ? ["scene"] : ["manuscript"];
}

/** 正文序号：manuscript 用 episodeNo/chapterNo；scene 用 scene_header 首位数字。 */
/** 正文文本：manuscript 取 bodyMarkdown；scene 取 script_body。 */
export function bodyTextOf(artifact: Artifact): string {
  if (artifact.type === "scene") {
    return ((artifact.bodyJson as { script_body?: string } | null)?.script_body ?? "");
  }
  return artifact.bodyMarkdown ?? "";
}
