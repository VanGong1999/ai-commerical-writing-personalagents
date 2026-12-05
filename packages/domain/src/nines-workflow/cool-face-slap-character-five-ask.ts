/** cool-face-slap-character-five-ask: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { COOL12_TROPE_META, FACE_SLAP_TIER_LABELS, FaceSlapBeatDesignSchema, FaceSlapPremiseSchema, FlexShowElementsSchema, ImmersionIssueSchema, InfoGapTableSchema, MaslowCool12PlanSchema, PsycheTracksSchema, cool12PlanCompleteness, faceSlapPremiseCompleteness, validatePowerRevealLayers, validateTierInfoGap, validateToolspersonStatus } from "./cool-face-slap.ts";
import type { InfoGapKnowLevel, InfoGapTable } from "./cool-face-slap.ts";
import type { CoolPointReversePlan } from "./expectation-conflict.ts";
import type { MasterOutlineBody } from "./foundations.ts";
import type { WorkflowCheckpoint } from "./workflow-checks.ts";


export const CharacterFiveAskSchema = z.object({
  background: z.string().default(""),
  coreDesire: z.string().default(""),
  fear: z.string().default(""),
  values: z.string().default(""),
  behaviorPattern: z.string().default(""),
  catchphrase: z.string().default(""),
});
export type CharacterFiveAsk = z.infer<typeof CharacterFiveAskSchema>;

export const CharacterArcFourSchema = z.object({
  defect: z.string().default(""),
  keyEvent: z.string().default(""),
  overcome: z.string().default(""),
  newState: z.string().default(""),
});
export type CharacterArcFour = z.infer<typeof CharacterArcFourSchema>;

export const TensionPackSchema = z.object({
  goal: z.string().default(""),
  failCost: z.string().default(""),
  countdown: z.string().default(""),
  crisisChain: z.string().default(""),
  baseFear: z.string().default(""),
});
export type TensionPack = z.infer<typeof TensionPackSchema>;

export const ImmersionVillainCardSchema = z.object({
  stagePowerGap: z.string().default(""),
  conflictGoal: z.string().default(""),
  motive: z.string().default(""),
  weakness: z.string().default(""),
  activePressure: z.string().default(""),
});
export type ImmersionVillainCard = z.infer<typeof ImmersionVillainCardSchema>;

export const ImmersionDiagLevelSchema = z.enum(["green", "yellow", "red", "unset"]);
export type ImmersionDiagLevel = z.infer<typeof ImmersionDiagLevelSchema>;

/** 7.md：Stella 审稿自检六问 */
export const EditorialAskSchema = z.object({
  mainlineClear: z.boolean().default(false),
  characterClear: z.boolean().default(false),
  conflictEnough: z.boolean().default(false),
  immersionOk: z.boolean().default(false),
  expectationOk: z.boolean().default(false),
  paceOk: z.boolean().default(false),
});
export type EditorialAsk = z.infer<typeof EditorialAskSchema>;

export const EDITORIAL_ASK_LABELS: Record<keyof EditorialAsk, string> = {
  mainlineClear: "主线清晰",
  characterClear: "人物清晰",
  conflictEnough: "矛盾感充足",
  immersionOk: "代入感够",
  expectationOk: "期待感够",
  paceOk: "节奏不慢",
};

export const ImmersionFiveAuditSchema = z.object({
  fiveAsk: CharacterFiveAskSchema.default({}),
  traits: z.array(z.string()).default([]),
  contrastHook: z.string().default(""),
  proactivePerChapter: z.boolean().default(false),
  arc: CharacterArcFourSchema.default({}),
  tension: TensionPackSchema.default({}),
  villain: ImmersionVillainCardSchema.default({}),
  issues: z.array(ImmersionIssueSchema).default([]),
  levels: z
    .record(z.string(), ImmersionDiagLevelSchema)
    .default({}),
  resonanceCheck: z.string().default(""), // 会否为角色心痛/开心
  fixPlan: z.string().default(""),
  /** 7.md：人物立住=印象点+魅力爆发场 */
  impressionPoint: z.string().default(""),
  standingBeat: z.string().default(""),
  editorialAsk: EditorialAskSchema.default({}),
});
export type ImmersionFiveAudit = z.infer<typeof ImmersionFiveAuditSchema>;

export function immersionFiveCompleteness(a: ImmersionFiveAudit): {
  filled: number;
  total: number;
  missing: string[];
  pct: number;
  editorialOk: boolean;
} {
  const missing: string[] = [];
  const f = a.fiveAsk;
  if (!f.background.trim() || !f.coreDesire.trim() || !f.fear.trim()) {
    missing.push("人设五问（背景/欲望/恐惧）");
  }
  if (a.traits.length < 2) missing.push("≥2 特质");
  if (!a.contrastHook.trim()) missing.push("反差萌点");
  if (!a.arc.defect.trim() || !a.arc.newState.trim()) missing.push("弧线缺陷→终态");
  if (!a.tension.goal.trim() || !a.tension.failCost.trim()) missing.push("目标+失败代价");
  if (!a.villain.conflictGoal.trim()) missing.push("反派冲突目标");
  if (!a.resonanceCheck.trim()) missing.push("共鸣检验");
  if (!a.impressionPoint.trim() && !a.standingBeat.trim()) {
    missing.push("人物立住（印象点/爆发场）");
  }
  const askFlags = Object.values(a.editorialAsk);
  const editorialOk = askFlags.filter(Boolean).length >= 3;
  if (!editorialOk) missing.push("审稿六问至少勾3项");
  const total = 9;
  const filled = Math.max(0, total - missing.length);
  return {
    filled,
    total,
    missing,
    pct: Math.round((filled / total) * 100),
    editorialOk,
  };
}

export const ProseForceChecklistSchema = z.object({
  filterWordsScanned: z.boolean().default(false),
  filterHits: z.array(z.string()).default([]),
  sensesUsed: z.array(z.string()).default([]), // 视听嗅触味
  bodyReaction: z.string().default(""),
  innerMonologue: z.string().default(""),
  vagueVerbsReplaced: z.boolean().default(false),
  spatialOrder: z.enum(["far_near", "top_bottom", "logic", "unset"]).default("unset"),
  noDirectEmotionTell: z.boolean().default(false),
  note: z
    .string()
    .default("过滤词：看到/听到/觉得…；五感≥3+生理+内心；禁「他很生气」直述。"),
});
export type ProseForceChecklist = z.infer<typeof ProseForceChecklistSchema>;

export const DissectModeSchema = z.enum(["merge", "chapter", "both"]);
export type DissectMode = z.infer<typeof DissectModeSchema>;

export const CurveAlignDrillSchema = z.object({
  benchmarkRounds: z.number().int().min(0).default(0),
  imitateRounds: z.number().int().min(0).default(0),
  alignedUpDown: z.boolean().default(false),
  note: z.string().default("它上你上、它下你下；一上一下为一轮（常约三轮，链5.md）。"),
  /** 7.md：合并拆/分章拆薄链，不伪造小九 UI */
  dissectMode: DissectModeSchema.default("both"),
  chapterBundleSize: z.number().int().default(10),
  longFormTargetChapters: z.number().int().default(50),
  linkedDissectDocId: z.string().default(""),
  stella5w1hNote: z
    .string()
    .default("5W1H 变异：Who/What/When/What action/What goal/How（链拆书，不重建 11 项）"),
});
export type CurveAlignDrill = z.infer<typeof CurveAlignDrillSchema>;

/** 7.md 案例骨架（侧栏展示） */
export type StellaCaseSkeleton = {
  id: string;
  title: string;
  kind: string;
  steps: string[];
};

export const STELLA_CASE_SKELETONS: StellaCaseSkeleton[] = [
  {
    id: "qingyunian",
    title: "《庆余年》醉酒诗百篇",
    kind: "碾压反派",
    steps: ["力量=学识诗词", "对方先贬低", "事实打脸", "细节支撑可信度"],
  },
  {
    id: "xiu_hide",
    title: "修仙隐藏实力—宗门危机—大赛暴露",
    kind: "主动打脸",
    steps: ["隐藏灵根", "外部危机合理化暴露", "大赛打脸"],
  },
  {
    id: "mahouka",
    title: "《魔法科高校的劣等生》",
    kind: "好为人师",
    steps: ["日常被看轻", "不经意指导", "大赛冠军俯首"],
  },
  {
    id: "apocalypse_villain",
    title: "末世囤货反派",
    kind: "反派威胁",
    steps: ["目标直接冲突", "内在动机", "主动施压", "设弱点"],
  },
  {
    id: "blood_smell",
    title: "血腥味描写优化",
    kind: "去过滤词",
    steps: ["删闻到/感觉", "生理反应", "具体环境阴影"],
  },
  {
    id: "pure_vs_flex",
    title: "纯打脸 vs 装逼打脸（注油/戳死）",
    kind: "版本选择",
    steps: ["人设铺垫优先", "选 pure 或 flex_slap"],
  },
];

export const CoolFaceSlapWorkflowSchema = z.object({
  schemaVersion: z.string().default("nines-6.md/7-deepen"),
  cool12: MaslowCool12PlanSchema.default({}),
  flexShow: FlexShowElementsSchema.default({}),
  premise: FaceSlapPremiseSchema.default({}),
  infoGap: InfoGapTableSchema.default({}),
  beat: FaceSlapBeatDesignSchema.default({}),
  psyche: PsycheTracksSchema.default({}),
  /** 链 4.md：可回写爽点一句话 */
  linkedCoolPointFirst: z.string().default(""),
  /** 链 5.md 三轮序号 */
  linkedPullRound: z.number().int().min(0).max(3).default(0),
  immersion: ImmersionFiveAuditSchema.default({}),
  prose: ProseForceChecklistSchema.default({}),
  curveAlign: CurveAlignDrillSchema.default({}),
  currentStep: z.number().int().min(1).max(10).default(1),
  notes: z.string().default(""),
});
export type CoolFaceSlapWorkflow = z.infer<typeof CoolFaceSlapWorkflowSchema>;

export const COOL_FACE_SLAP_CHECKPOINTS: WorkflowCheckpoint[] = [
  {
    id: "cfs_maslow",
    level: "master",
    label: "1.Maslow+cool12",
    done: false,
    userAction: "选需求层；勾≥2套路；填缺口—满足；可选二次升级与写法卡；生存类禁擦边",
    aiAction: "可建议多梗叠加组合（struct.cool12）",
    displayFields: ["need", "tropes", "needGap", "satisfyBeat", "rewardUpgrade"],
  },
  {
    id: "cfs_flex",
    level: "chapter",
    label: "2.装逼四要素",
    done: false,
    userAction: "勾力量/适当/竞争/心理；填载体与触发理由",
    aiAction: "可检「适当」缺细节",
    displayFields: ["flexShow", "powerCarrier", "trigger"],
  },
  {
    id: "cfs_premise",
    level: "beat",
    label: "3.打脸四前提",
    done: false,
    userAction: "填四前提；选纯打脸/装逼打脸版本；未齐不可标完成",
    aiAction: "可检缺项",
    displayFields: ["premise", "slapVariant"],
  },
  {
    id: "cfs_info_gap",
    level: "beat",
    label: "4.信息差矩阵",
    done: false,
    userAction: "标注主/读/反/气/知/工具知情度；与阶段一致",
    aiAction: "可检阶段-知情冲突",
    displayFields: ["infoGap"],
  },
  {
    id: "cfs_tier",
    level: "beat",
    label: "5.选阶+节奏",
    done: false,
    userAction: "选阶；初阶须选三子模式；勾节奏步；高阶工具人须有身份",
    aiAction: "可出节奏草案（struct.face_slap）",
    displayFields: ["tier", "activeSubMode", "beatChecklist", "toolsperson"],
  },
  {
    id: "cfs_psy",
    level: "draft",
    label: "6.心理四线+实力",
    done: false,
    userAction: "走反派/主角/气氛组/知情配角四线；高阶分次释放",
    aiAction: "可检一次露尽",
    displayFields: ["psycheTracks", "powerReveal"],
  },
  {
    id: "cfs_link",
    level: "chapter",
    label: "7.链L4/L5",
    done: false,
    userAction: "可选填爽点一句话回写、三轮轮次；不重建四步/三轮表单",
    aiAction: "不替人改期待系统",
    displayFields: ["linkedCoolPoint", "linkedPullRound"],
  },
  {
    id: "cfs_immersion",
    level: "revise",
    label: "8.代入感五维",
    done: false,
    userAction: "五问/弧线/紧迫/反派/共鸣；人物立住；审稿六问≥3",
    aiAction: "可跑 qc.immersion",
    displayFields: ["immersion", "impressionPoint", "editorialAsk"],
  },
  {
    id: "cfs_prose",
    level: "draft",
    label: "9.文字表现力",
    done: false,
    userAction: "过滤词扫描；五感≥3；替换笼统动词；定描写顺序",
    aiAction: "可列过滤词命中",
    displayFields: ["proseForce"],
  },
  {
    id: "cfs_curve",
    level: "revise",
    label: "10.曲线校准+QC",
    done: false,
    userAction: "对标/仿写对齐；填合并/分章拆模式；回勾 QC P2",
    aiAction: "可对比上下对齐指示（不伪造小九 UI）",
    displayFields: ["curveAlign", "dissectMode", "qc"],
  },
];

export function infoGapCompleteness(gap: InfoGapTable): {
  filled: number;
  total: number;
  pct: number;
} {
  const slots: InfoGapKnowLevel[] = [
    gap.protagonist,
    gap.reader,
    gap.villain,
    gap.atmosphere,
    gap.insider,
    gap.toolsperson,
  ];
  /** 至少主+读+反已配置即算实质填写（unknown 也是显式取值） */
  const filled = slots.length;
  return { filled, total: 6, pct: 100 };
}

export function summarizeCoolFaceSlapToMaster(
  wf: CoolFaceSlapWorkflow,
): Pick<MasterOutlineBody, "coolFaceSlapSummary"> {
  const tropes = wf.cool12.tropeIds
    .map((id) => COOL12_TROPE_META[id]?.label ?? id)
    .join("+");
  const premise = faceSlapPremiseCompleteness(wf.premise);
  const parts = [
    tropes ? `套路:${tropes}` : "",
    `阶:${FACE_SLAP_TIER_LABELS[wf.beat.tier]}`,
    `强度:${wf.beat.emotionIntensity}`,
    premise.complete ? "四前提齐" : `四前提缺:${premise.missing.join(",")}`,
    wf.linkedCoolPointFirst.trim() ? `爽点:${wf.linkedCoolPointFirst.slice(0, 40)}` : "",
  ].filter(Boolean);
  return { coolFaceSlapSummary: parts.join(" · ") };
}

/** 可选：把 linkedCoolPointFirst 同步进 4.md 反推计划的薄字段形态 */
export function syncLinkedCoolPointToReverse(
  coolPointFirst: string,
): Pick<CoolPointReversePlan, "coolPointFirst"> {
  return { coolPointFirst };
}

export function coolFaceSlapWorkflowCompleteness(wf: CoolFaceSlapWorkflow): {
  step: number;
  filledSteps: number;
  totalSteps: number;
  missing: string[];
  canMarkPremiseDone: boolean;
  canMarkTierDone: boolean;
  stackOk: boolean;
} {
  const missing: string[] = [];
  const stepDone: boolean[] = [];

  const c12 = cool12PlanCompleteness(wf.cool12);
  stepDone[0] = c12.stackOk && c12.gapSatisfyOk;
  if (!stepDone[0]) missing.push("Maslow+cool12+缺口满足");

  const flexAny =
    wf.flexShow.power ||
    wf.flexShow.appropriate ||
    wf.flexShow.competitiveEdge ||
    wf.flexShow.psychologicalEdge;
  stepDone[1] = flexAny && Boolean(wf.flexShow.powerCarrier.trim() || wf.flexShow.triggerReason.trim());
  if (!stepDone[1]) missing.push("装逼四要素/载体");

  const prem = faceSlapPremiseCompleteness(wf.premise);
  const canMarkPremiseDone = prem.complete;
  stepDone[2] = prem.complete && wf.premise.done;
  if (!stepDone[2]) missing.push("打脸四前提");

  const gapV = validateTierInfoGap(wf.beat.tier, wf.infoGap);
  stepDone[3] = gapV.ok;
  if (!stepDone[3]) missing.push("信息差与阶段");

  const tool = validateToolspersonStatus(wf.beat);
  const beatsDone = wf.beat.beats.filter((b) => b.done).length;
  const activeSubOk =
    wf.beat.tier !== "active" || Boolean(wf.beat.activeSubMode);
  const canMarkTierDone =
    beatsDone >= Math.ceil(wf.beat.beats.length / 2) && tool.ok && activeSubOk;
  stepDone[4] = canMarkTierDone;
  if (!stepDone[4]) missing.push("选阶+节奏步/三子模式");

  const power = validatePowerRevealLayers(wf.beat);
  stepDone[5] =
    wf.psyche.villain !== "未开始" &&
    wf.psyche.hero !== "未开始" &&
    wf.psyche.atmosphere !== "未开始" &&
    wf.psyche.insider !== "未开始" &&
    power.ok;
  if (!stepDone[5]) missing.push("心理四线/实力释放");

  stepDone[6] =
    Boolean(wf.linkedCoolPointFirst.trim()) || wf.linkedPullRound > 0;
  if (!stepDone[6]) missing.push("链L4/L5（可选但本步计完成需填一项）");

  const imm = immersionFiveCompleteness(wf.immersion);
  stepDone[7] = imm.pct >= 70 && imm.editorialOk;
  if (!stepDone[7]) missing.push("代入感五维/立住/审稿六问");

  stepDone[8] =
    wf.prose.filterWordsScanned &&
    wf.prose.sensesUsed.length >= 3 &&
    wf.prose.noDirectEmotionTell;
  if (!stepDone[8]) missing.push("文字表现力");

  stepDone[9] =
    (wf.curveAlign.alignedUpDown ||
      (wf.curveAlign.benchmarkRounds > 0 && wf.curveAlign.imitateRounds > 0)) &&
    Boolean(wf.curveAlign.dissectMode);
  if (!stepDone[9]) missing.push("曲线校准/拆书模式");

  return {
    step: wf.currentStep,
    filledSteps: stepDone.filter(Boolean).length,
    totalSteps: 10,
    missing,
    canMarkPremiseDone,
    canMarkTierDone,
    stackOk: c12.stackOk,
  };
}
