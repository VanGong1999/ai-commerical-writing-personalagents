/** cool-face-slap: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";


/* ───────────────────── 6.md：爽点 cool12 + 装逼打脸 + 代入感 ───────────────────── */

export const MaslowNeedLevelSchema = z.enum([
  "physiological",
  "safety",
  "belonging",
  "esteem",
  "self_actualization",
]);
export type MaslowNeedLevel = z.infer<typeof MaslowNeedLevelSchema>;

export const MASLOW_NEED_LABELS: Record<MaslowNeedLevel, string> = {
  physiological: "生理（生存类）",
  safety: "安全（死里逃生类）",
  belonging: "归属（社交类）",
  esteem: "尊重（碾压/扮猪/神技/报仇）",
  self_actualization: "自我实现（破规则/推倒/好为人师/KO boss）",
};

/** 十二套路（与 DeepMethod COOL12 对齐，正式 schema） */
export const Cool12TropeIdSchema = z.enum([
  "survival_hardship",
  "narrow_escape",
  "beauties_galore",
  "all_love_heroine",
  "crush_villain",
  "hide_strength",
  "get_artifact",
  "revenge",
  "defy_authority",
  "melt_iceberg",
  "mentor_flex",
  "defeat_boss",
]);
export type Cool12TropeId = z.infer<typeof Cool12TropeIdSchema>;

export const COOL12_TROPE_META: Record<
  Cool12TropeId,
  { label: string; need: MaslowNeedLevel; index: number }
> = {
  survival_hardship: { label: "生存困难", need: "physiological", index: 1 },
  narrow_escape: { label: "死里逃生", need: "safety", index: 2 },
  beauties_galore: { label: "美女/帅哥如云", need: "belonging", index: 3 },
  all_love_heroine: { label: "男主男配都喜欢女主", need: "belonging", index: 4 },
  crush_villain: { label: "主角碾压反派", need: "esteem", index: 5 },
  hide_strength: { label: "扮猪吃老虎", need: "esteem", index: 6 },
  get_artifact: { label: "获得法宝或神技", need: "esteem", index: 7 },
  revenge: { label: "报仇雪恨", need: "esteem", index: 8 },
  defy_authority: { label: "破坏规则挑战权威", need: "self_actualization", index: 9 },
  melt_iceberg: { label: "推倒冰山/倒追冷酷", need: "self_actualization", index: 10 },
  mentor_flex: { label: "好为人师/正人宝物", need: "self_actualization", index: 11 },
  defeat_boss: { label: "推翻大boss", need: "self_actualization", index: 12 },
};

export const COOL12_TROPE_IDS = Object.keys(COOL12_TROPE_META) as Cool12TropeId[];

/** 7.md：各套路写法细则卡（勾选，不另建工作流） */
export type Cool12RecipeItem = { id: string; label: string };

export const COOL12_TROPE_RECIPE: Record<Cool12TropeId, Cool12RecipeItem[]> = {
  survival_hardship: [
    { id: "sh1", label: "绝境：没吃/没喝/没资源" },
    { id: "sh2", label: "对比：别人都有、只有主角没有" },
    { id: "sh3", label: "尺度：吃喝住行，禁擦边开车" },
  ],
  narrow_escape: [
    { id: "ne1", label: "铺垫危险+存活率极低（九死一生）" },
    { id: "ne2", label: "环境对比写出绝处逢生氛围感" },
    { id: "ne3", label: "脱险后可加奖励二次升级" },
  ],
  beauties_galore: [
    { id: "bg1", label: "情根深重者逐一登场" },
    { id: "bg2", label: "女频尺度收敛；关系勿乱成几对几" },
  ],
  all_love_heroine: [
    { id: "al1", label: "多人倾慕但宜专一独宠主线" },
    { id: "al2", label: "至少一人对主角专情" },
  ],
  crush_villain: [
    { id: "cv1", label: "反派够卑鄙；打压→积蓄→反杀" },
    { id: "cv2", label: "打压可生理/心理PUA/利益层" },
  ],
  hide_strength: [
    { id: "hs1", label: "前期废柴铺垫必须足" },
    { id: "hs2", label: "装的方式：衣着/年龄/外形/能力" },
    { id: "hs3", label: "前后性格可有反差" },
  ],
  get_artifact: [
    { id: "ga1", label: "先惨后得（系统/传承）" },
    { id: "ga2", label: "爽点靠前后对比" },
  ],
  revenge: [
    { id: "rv1", label: "仇有因、约有期（如三年之约）" },
    { id: "rv2", label: "古言/权谋力度通常更大" },
  ],
  defy_authority: [
    { id: "da1", label: "破坏规则有代价（财富/名誉）" },
    { id: "da2", label: "读者支持反抗动机成立" },
  ],
  melt_iceberg: [
    { id: "mi1", label: "征服欲：得不到的永远在骚动" },
    { id: "mi2", label: "美人/帅哥不降智；白月光级塑造" },
  ],
  mentor_flex: [
    { id: "mf1", label: "日常被看轻→不经意指导" },
    { id: "mf2", label: "大赛/高潮俯首称臣" },
  ],
  defeat_boss: [
    { id: "db1", label: "层层危机1…n铺垫" },
    { id: "db2", label: "逐个解决增强实力再KO" },
  ],
};

export const TropeRecipeCheckSchema = z.object({
  tropeId: Cool12TropeIdSchema,
  items: z
    .array(
      z.object({
        id: z.string(),
        label: z.string(),
        done: z.boolean().default(false),
      }),
    )
    .default([]),
});
export type TropeRecipeCheck = z.infer<typeof TropeRecipeCheckSchema>;

export function buildTropeRecipeChecks(tropeId: Cool12TropeId): TropeRecipeCheck {
  return {
    tropeId,
    items: (COOL12_TROPE_RECIPE[tropeId] ?? []).map((x) => ({
      ...x,
      done: false,
    })),
  };
}

export const MaslowCool12PlanSchema = z.object({
  primaryNeed: MaslowNeedLevelSchema.default("esteem"),
  secondaryNeed: MaslowNeedLevelSchema.optional(),
  tropeIds: z.array(Cool12TropeIdSchema).default([]),
  /** 核心套路（装逼打脸常为 hide_strength） */
  coreTropeId: Cool12TropeIdSchema.optional(),
  multiStackNote: z.string().default("多梗叠加，禁止单一套路；可循环叠加核心梗。"),
  chapterMapping: z
    .array(
      z.object({
        chapterNo: z.number().int(),
        tropeId: Cool12TropeIdSchema,
        note: z.string().default(""),
      }),
    )
    .default([]),
  /** 生理套路禁擦边开车 */
  eroticEdgeBlocked: z.boolean().default(true),
  /** 7.md：先缺口（虐/压抑）再满足（爽/释放） */
  needGap: z.string().default(""),
  satisfyBeat: z.string().default(""),
  /** 危机后再奖励（二次升级） */
  rewardUpgrade: z.string().default(""),
  /** 赛道提示：女频专一独宠等 */
  channelNote: z.string().default(""),
  tropeRecipeChecks: z.array(TropeRecipeCheckSchema).default([]),
});
export type MaslowCool12Plan = z.infer<typeof MaslowCool12PlanSchema>;

export function cool12PlanCompleteness(plan: MaslowCool12Plan): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  stackOk: boolean;
  gapSatisfyOk: boolean;
} {
  const missing: string[] = [];
  if (plan.tropeIds.length === 0) missing.push("至少选一个套路");
  const stackOk = plan.tropeIds.length >= 2;
  if (!stackOk) missing.push("多梗叠加≥2");
  if (plan.coreTropeId && !plan.tropeIds.includes(plan.coreTropeId)) {
    missing.push("核心套路须在已选列表中");
  }
  if (
    plan.tropeIds.includes("survival_hardship") &&
    !plan.eroticEdgeBlocked
  ) {
    missing.push("生存困难须勾禁擦边");
  }
  const gapSatisfyOk = Boolean(plan.needGap.trim() && plan.satisfyBeat.trim());
  if (!gapSatisfyOk) missing.push("缺口—满足");
  const total = 4;
  const filled = Math.max(0, total - missing.length);
  return {
    filled,
    total,
    missing,
    pct: Math.round((filled / total) * 100),
    stackOk,
    gapSatisfyOk,
  };
}

/** 装逼四要素（可不全齐） */
export const FlexShowElementsSchema = z.object({
  power: z.boolean().default(false),
  appropriate: z.boolean().default(false),
  competitiveEdge: z.boolean().default(false),
  psychologicalEdge: z.boolean().default(false),
  powerCarrier: z.string().default(""), // 武力/财富/地位/势力/知识
  triggerReason: z.string().default(""), // 被逼装/忍无可忍…
  appropriateDetail: z.string().default(""), // 学识炫耀须细节
  note: z.string().default("四要素不必全齐，具备其一亦可；网文装逼偏褒义（表面装、实际真牛）。"),
});
export type FlexShowElements = z.infer<typeof FlexShowElementsSchema>;

export const FaceSlapModeSchema = z.enum(["direct", "indirect"]);
export type FaceSlapMode = z.infer<typeof FaceSlapModeSchema>;

export const SlapVariantSchema = z.enum(["pure", "flex_slap"]);
export type SlapVariant = z.infer<typeof SlapVariantSchema>;

export const SLAP_VARIANT_LABELS: Record<SlapVariant, string> = {
  pure: "纯打脸（揭露虚假/直接反杀，人设已铺）",
  flex_slap: "装逼打脸（表面不厉害、实际碾压反差）",
};

export const FaceSlapPremiseSchema = z.object({
  slapper: z.string().default(""), // 谁打（主角）
  slapped: z.string().default(""), // 打谁（反派）
  purpose: z.string().default(""), // 为何打
  mode: FaceSlapModeSchema.default("direct"),
  /** 7.md：纯打脸 vs 装逼打脸 */
  slapVariant: SlapVariantSchema.default("flex_slap"),
  done: z.boolean().default(false),
});
export type FaceSlapPremise = z.infer<typeof FaceSlapPremiseSchema>;

export function faceSlapPremiseCompleteness(p: FaceSlapPremise): {
  complete: boolean;
  missing: string[];
} {
  const missing: string[] = [];
  if (!p.slapper.trim()) missing.push("打脸主角");
  if (!p.slapped.trim()) missing.push("挨打反派");
  if (!p.purpose.trim()) missing.push("打脸目的");
  if (!p.slapVariant) missing.push("纯打脸/装逼打脸版本");
  return { complete: missing.length === 0, missing };
}

export const FaceSlapTierSchema = z.enum([
  "active", // 初阶主动
  "semi_auto", // 中阶半自动
  "passive", // 高阶被动
  "villain_self", // 反派自打脸
]);
export type FaceSlapTier = z.infer<typeof FaceSlapTierSchema>;

export const FACE_SLAP_TIER_LABELS: Record<FaceSlapTier, string> = {
  active: "初阶·主动打脸（强度1）",
  semi_auto: "中阶·半自动打脸（强度5）",
  passive: "高阶·被动打脸（强度10）",
  villain_self: "高级·反派自打脸",
};

export function suggestEmotionIntensity(tier: FaceSlapTier): number {
  if (tier === "active") return 1;
  if (tier === "semi_auto") return 5;
  if (tier === "passive" || tier === "villain_self") return 10;
  return 1;
}

export const InfoGapKnowLevelSchema = z.enum([
  "unknown",
  "slight",
  "full",
  "reader_only",
]);
export type InfoGapKnowLevel = z.infer<typeof InfoGapKnowLevelSchema>;

export const InfoGapTableSchema = z.object({
  protagonist: InfoGapKnowLevelSchema.default("full"),
  reader: InfoGapKnowLevelSchema.default("full"),
  villain: InfoGapKnowLevelSchema.default("unknown"),
  atmosphere: InfoGapKnowLevelSchema.default("unknown"),
  insider: InfoGapKnowLevelSchema.default("unknown"), // 知情煽火
  toolsperson: InfoGapKnowLevelSchema.default("unknown"), // 工具人（高阶钩子）
  note: z.string().default("信息差是打脸爽感引擎：谁知道主角实力决定爽度。"),
});
export type InfoGapTable = z.infer<typeof InfoGapTableSchema>;

export function validateTierInfoGap(
  tier: FaceSlapTier,
  gap: InfoGapTable,
): { ok: boolean; warnings: string[] } {
  const warnings: string[] = [];
  if (tier === "active") {
    if (gap.insider !== "unknown" && gap.insider !== "slight") {
      warnings.push("初阶通常仅主/读知情；知情者过强偏中阶");
    }
  }
  if (tier === "semi_auto" && gap.insider === "unknown") {
    warnings.push("中阶须有知情煽火者（配角稍知）");
  }
  if (tier === "passive" && gap.toolsperson === "unknown") {
    warnings.push("高阶建议工具人知情并毕恭毕敬造钩子");
  }
  if (tier === "villain_self" && gap.insider !== "full") {
    warnings.push("反派自打脸：配角宜完全知道且崇拜主角");
  }
  return { ok: warnings.length === 0, warnings };
}

export const FaceSlapBeatStepSchema = z.object({
  id: z.string(),
  label: z.string(),
  done: z.boolean().default(false),
  note: z.string().default(""),
});
export type FaceSlapBeatStep = z.infer<typeof FaceSlapBeatStepSchema>;

export const DEFAULT_ACTIVE_BEATS: FaceSlapBeatStep[] = [
  { id: "a1", label: "告诉读者真实实力+装逼计划", done: false, note: "" },
  { id: "a2", label: "加强反派塑造", done: false, note: "" },
  { id: "a3", label: "主角出手打脸", done: false, note: "" },
  { id: "a4", label: "气氛组震惊", done: false, note: "" },
  { id: "a5", label: "反派追悔讨好", done: false, note: "" },
  { id: "a6", label: "支持者捧高踩低", done: false, note: "" },
];

export const DEFAULT_SEMI_BEATS: FaceSlapBeatStep[] = [
  { id: "s1", label: "配角稍知但不点破", done: false, note: "" },
  { id: "s2", label: "气氛组先踩主捧反", done: false, note: "" },
  { id: "s3", label: "知情者刺激反派+鼓吹迎战", done: false, note: "" },
  { id: "s4", label: "反派口出狂言", done: false, note: "" },
  { id: "s5", label: "主角出手碾压", done: false, note: "" },
  { id: "s6", label: "态度反转+气氛组回踩", done: false, note: "" },
  { id: "s7", label: "主角嗤之以鼻", done: false, note: "" },
];

export const DEFAULT_PASSIVE_BEATS: FaceSlapBeatStep[] = [
  { id: "p1", label: "层层拱火（不可压缩）", done: false, note: "" },
  { id: "p2", label: "有身份工具人毕恭毕敬造钩子", done: false, note: "" },
  { id: "p3", label: "实力露约30%", done: false, note: "" },
  { id: "p4", label: "实力露100% KO", done: false, note: "" },
  { id: "p5", label: "反派追悔莫及", done: false, note: "" },
];

export const DEFAULT_SELF_BEATS: FaceSlapBeatStep[] = [
  { id: "v1", label: "配角全知且崇拜", done: false, note: "" },
  { id: "v2", label: "主角坦荡暴露", done: false, note: "" },
  { id: "v3", label: "反派/气氛组不信", done: false, note: "" },
  { id: "v4", label: "撩拨循环（可N轮）", done: false, note: "" },
  { id: "v5", label: "反派自打脸", done: false, note: "" },
];

export function defaultBeatsForTier(tier: FaceSlapTier): FaceSlapBeatStep[] {
  if (tier === "semi_auto") return DEFAULT_SEMI_BEATS.map((x) => ({ ...x }));
  if (tier === "passive") return DEFAULT_PASSIVE_BEATS.map((x) => ({ ...x }));
  if (tier === "villain_self") return DEFAULT_SELF_BEATS.map((x) => ({ ...x }));
  return DEFAULT_ACTIVE_BEATS.map((x) => ({ ...x }));
}

export const VillainPsycheSchema = z.enum([
  "得意忘形",
  "诚惶诚恐",
  "追悔莫及",
  "讨好",
  "未开始",
]);
export type VillainPsyche = z.infer<typeof VillainPsycheSchema>;

export const HeroPsycheSchema = z.enum([
  "胜券在握",
  "志得意满",
  "嗤之以鼻",
  "未开始",
]);
export type HeroPsyche = z.infer<typeof HeroPsycheSchema>;

/** 7.md：气氛组心理线 */
export const AtmospherePsycheSchema = z.enum(["捧高", "震惊", "回踩", "未开始"]);
export type AtmospherePsyche = z.infer<typeof AtmospherePsycheSchema>;

/** 7.md：知情配角心理线 */
export const InsiderPsycheSchema = z.enum([
  "煽火",
  "幸灾乐祸",
  "崇拜坐等",
  "未开始",
]);
export type InsiderPsyche = z.infer<typeof InsiderPsycheSchema>;

export const PsycheTracksSchema = z.object({
  villain: VillainPsycheSchema.default("未开始"),
  hero: HeroPsycheSchema.default("未开始"),
  atmosphere: AtmospherePsycheSchema.default("未开始"),
  insider: InsiderPsycheSchema.default("未开始"),
  note: z.string().default("7.md：反派/主角/气氛组/知情配角四线心理变化"),
});
export type PsycheTracks = z.infer<typeof PsycheTracksSchema>;

/** 7.md：初阶主动打脸三子模式 */
export const ActiveSubModeSchema = z.enum([
  "hide_plan",
  "villain_provoke",
  "atmosphere_shock",
]);
export type ActiveSubMode = z.infer<typeof ActiveSubModeSchema>;

export const ACTIVE_SUB_MODE_LABELS: Record<ActiveSubMode, string> = {
  hide_plan: "低调有计划主动暴露",
  villain_provoke: "反派高调撩拨",
  atmosphere_shock: "气氛组捧高踩低到震惊",
};

export const FaceSlapBeatDesignSchema = z.object({
  tier: FaceSlapTierSchema.default("active"),
  emotionIntensity: z.number().int().min(1).max(10).default(1),
  beats: z.array(FaceSlapBeatStepSchema).default(DEFAULT_ACTIVE_BEATS),
  /** 仅 tier=active 时必选 */
  activeSubMode: ActiveSubModeSchema.optional(),
  /** 高阶工具人 */
  toolspersonName: z.string().default(""),
  toolspersonHasStatus: z.boolean().default(false),
  powerRevealPct: z.number().int().min(0).max(100).default(0),
  powerRevealSecondPct: z.number().int().min(0).max(100).default(100),
  sceneLabel: z.string().default(""),
  slapperTag: z.string().default(""), // 分场标注装逼方
  slappedTag: z.string().default(""),
});
export type FaceSlapBeatDesign = z.infer<typeof FaceSlapBeatDesignSchema>;

export function validateToolspersonStatus(beat: FaceSlapBeatDesign): {
  ok: boolean;
  warning: string;
} {
  if (beat.tier === "passive" && beat.toolspersonName.trim() && !beat.toolspersonHasStatus) {
    return { ok: false, warning: "高阶工具人必须有身份地位名声，否则钩子无效" };
  }
  return { ok: true, warning: "" };
}

export function validatePowerRevealLayers(beat: FaceSlapBeatDesign): {
  ok: boolean;
  warning: string;
} {
  if (beat.tier !== "passive") return { ok: true, warning: "" };
  if (beat.powerRevealPct >= 100 && beat.powerRevealSecondPct >= 100) {
    return { ok: false, warning: "高阶禁止一次全露；先约30%再100%" };
  }
  if (beat.powerRevealPct > 0 && beat.powerRevealPct >= beat.powerRevealSecondPct) {
    return { ok: false, warning: "第一次释放应小于第二次（分次展露）" };
  }
  return { ok: true, warning: "" };
}

/** 代入感五维 */
export const ImmersionIssueSchema = z.enum([
  "character_unreal",
  "character_flat",
  "arc_broken",
  "tension_weak",
  "villain_weak",
]);
export type ImmersionIssue = z.infer<typeof ImmersionIssueSchema>;

export const IMMERSION_ISSUE_LABELS: Record<ImmersionIssue, string> = {
  character_unreal: "人物失真",
  character_flat: "人物扁平",
  arc_broken: "人物弧线断裂",
  tension_weak: "叙事缺乏紧迫感与悬念",
  villain_weak: "反派威胁不足",
};
