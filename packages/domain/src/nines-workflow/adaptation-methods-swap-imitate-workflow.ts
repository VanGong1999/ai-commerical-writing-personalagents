/** adaptation-methods-swap-imitate-workflow: authoritative workflow definitions; public API is ../nines-workflow.ts. */
import { z } from "zod";
import { BeatSwapBatchItemSchema, CharacterSanzijingSchema, CharacterTrinitySchema, DissectFourLayersSchema, EmotionSlopeCompareSchema, MethodSpectrumStateSchema, QcPriorityChecklistSchema, RhythmQuantSchema, SixElementsMappingSchema, SwapCandidateSchema, WashSegmentWorkflowSchema } from "./adaptation-methods.ts";


export const SwapImitateWorkflowSchema = z.object({
  /** —— 兼容 2.md 薄字段 —— */
  sourceSynopsis: z.string().default(""),
  swapCandidates: z.array(SwapCandidateSchema).default([]),
  selectedSwapId: z.string().nullable().optional(),
  newSynopsis: z.string().default(""),
  chapterOutlineReady: z.boolean().default(false),
  beatSwapProgress: z.array(BeatSwapBatchItemSchema).default([]),

  /** —— 3.md 七步深化 —— */
  method: MethodSpectrumStateSchema.default({}),
  sixElements: SixElementsMappingSchema.default({}),
  fourLayers: DissectFourLayersSchema.default({}),
  wash: WashSegmentWorkflowSchema.optional(),
  rhythmQuant: RhythmQuantSchema.default({}),
  emotionSlope: EmotionSlopeCompareSchema.default({}),
  /** 细纲每批章数：3～5，禁止一次全书 */
  beatBatchSize: z.number().int().min(1).max(5).default(3),
  currentBeatBatch: z.number().int().min(0).default(0),
  /** 填细节：格式锁 + 角色数 */
  formatLock: z
    .enum(["short_novel", "long_novel", "duanju", "manju"])
    .default("short_novel"),
  castCount: z.number().int().min(1).max(12).default(3),
  castMin: z.number().int().default(2),
  castMax: z.number().int().default(6),
  characters: z.array(CharacterTrinitySchema).default([]),
  sanzijing: CharacterSanzijingSchema.default({}),
  /** 写一章改好一章 */
  chapterReviseBeforeNext: z.boolean().default(true),
  chaptersRevised: z
    .array(
      z.object({
        chapterNo: z.number().int(),
        generated: z.boolean().default(false),
        polished: z.boolean().default(false),
        humanRevised: z.boolean().default(false),
      }),
    )
    .default([]),
  qc: QcPriorityChecklistSchema.default({}),
  /** 当前七步进度 1～7 */
  currentStep: z.number().int().min(1).max(7).default(1),
  notes: z.string().default(""),
});
export type SwapImitateWorkflow = z.infer<typeof SwapImitateWorkflowSchema>;
