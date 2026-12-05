/** dissection: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { DISSECT_PURPOSE_LABELS, UNIT_SEVEN_STEP_IDS, UNIT_SEVEN_STEP_LABELS, dissectParamsCompleteness, unitSevenStepsCompleteness, type DissectParamsBody, type DissectPurpose } from "@xiezuomanju/domain";
import type { Artifact } from "@xiezuomanju/domain";
import { usePersistedState } from "../usePersistedState";
import { useMemo, useState } from "react";
import { runAgentFeedback } from "../runAgentFeedback";
import { Badge, Button, CollapsibleSection, Tabs, toast } from "@xiezuomanju/ui";
import { Select } from "@xiezuomanju/ui";
import { DissectExpectationDesignInline } from "../NinesLesson4Panels";
import { listEdit } from './list-edit';
import { UnitStoriesEditor } from './unit-stories';

export const emptyDissect = (): DissectParamsBody => ({
  schemaVersion: "nines-2.md/1",
  purpose: "full_params",
  textCheck: {
    encoding: "unknown",
    lineEnding: "unknown",
    cleanedHierarchyNoise: false,
  },
  basic: { synopsis: "", genre: "", typeLabel: "" },
  expectations: { big: "", small: [] },
  setting: { background: "", protagonist: "", supporting: [] },
  storyline: {
    coreContent: "",
    note: "此处「核心内容」不是核心梗定义",
  },
  conflicts: [],
  conflictDesigns: [],
  emotionCurve: [],
  relationships: [],
  twists: [],
  qiChengZhuanHe: { qi: "", cheng: "", zhuan: "", he: "" },
  sevenSteps: {
    goal: "",
    obstacle: "",
    action: "",
    result: "",
    accident: "",
    twist: "",
    ending: "",
    reverseValidate: true,
  },
  rhythmStyle: { rhythm: "", style: "" },
  unitStories: [],
  extractedHooks: [],
  proofread: { comparedWithSource: false, rounds: 0, issues: [] },
  favoriteWorthDeep: [],
});

/* ═══════════════ 1. 拆书参数 11 项 ═══════════════ */

export function DissectParamsWorkbench({
  projectId,
  artifacts,
}: {
  projectId?: string;
  artifacts?: Artifact[];
}) {
  const fromArt = artifacts?.find((a) => a.type === "dissect_params");
  const seedDissect: DissectParamsBody = (() => {
    const j = fromArt?.bodyJson as DissectParamsBody | undefined;
    return j?.schemaVersion ? { ...emptyDissect(), ...j } : emptyDissect();
  })();
  const [body, setBody] = usePersistedState<DissectParamsBody>(
    projectId,
    "dissect-params-v1",
    seedDissect,
  );
  const [tab, setTab] = useState("basic");
  const [busy, setBusy] = useState(false);
  const completeness = useMemo(() => dissectParamsCompleteness(body), [body]);
  const seven = useMemo(
    () => unitSevenStepsCompleteness(body.sevenSteps),
    [body.sevenSteps],
  );

  const runDissect = async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      await runAgentFeedback(projectId, "kb.report_pipeline", {
        label: "拆书参数（11 项）",
        inputJson: {
          purpose: body.purpose,
          sourceTitle: body.sourceTitle,
          textCheck: body.textCheck,
          preferDeepUnits: body.favoriteWorthDeep,
        },
      });
      toast.info("已入队拆书分析，完成后可回写参数表");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stack">
      <CollapsibleSection
        title="拆书参数模板（2.md · 11 项）"
        storageKey={projectId ? `nines2-${projectId}-dissect` : undefined}
        actions={
          <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
            <Badge tone={completeness.pct >= 80 ? "ok" : "warn"}>
              {completeness.filled}/{completeness.total} · {completeness.pct}%
            </Badge>
            <Badge tone={body.proofread.comparedWithSource ? "ok" : "fail"}>
              {body.proofread.comparedWithSource
                ? `已校对 ${body.proofread.rounds} 轮`
                : "未与原文校对"}
            </Badge>
            <Button variant="primary" disabled={!projectId || busy} onClick={() => void runDissect()}>
              {busy ? "分析中…" : "跑拆书流水线"}
            </Button>
          </div>
        }
      >
        <p className="muted" style={{ marginTop: 0, fontSize: 12 }}>
          拆书积累是创作第一关键点。先明确目的 → 按单元故事拆 → 重点拆写得好的部分 →
          七步法反向验证 → 提取核心梗。禁止「把 100 万字全拆完」。文件须 TXT + UTF-8（Windows）。
        </p>

        <div className="field-grid" style={{ marginBottom: 10 }}>
          <label className="field">
            <span>拆书目的</span>
            <Select
              className="select"
              value={body.purpose}
              onChange={(e) =>
                setBody((s) => ({ ...s, purpose: e.target.value as DissectPurpose }))
              }
            >
              {(Object.keys(DISSECT_PURPOSE_LABELS) as DissectPurpose[]).map((k) => (
                <option key={k} value={k}>
                  {DISSECT_PURPOSE_LABELS[k]}
                </option>
              ))}
            </Select>
          </label>
          <label className="field">
            <span>对标作品名</span>
            <input
              className="input"
              value={body.sourceTitle ?? ""}
              onChange={(e) => setBody((s) => ({ ...s, sourceTitle: e.target.value }))}
              placeholder="如《大奉打更人》碎银案单元"
            />
          </label>
          <label className="field">
            <span>文本编码</span>
            <Select
              className="select"
              value={body.textCheck.encoding}
              onChange={(e) =>
                setBody((s) => ({
                  ...s,
                  textCheck: {
                    ...s.textCheck,
                    encoding: e.target.value as DissectParamsBody["textCheck"]["encoding"],
                  },
                }))
              }
            >
              <option value="utf8_windows">UTF-8 Windows（推荐）</option>
              <option value="utf8_unix">UTF-8 Unix LF（易出问题）</option>
              <option value="other">其他</option>
              <option value="unknown">未检查</option>
            </Select>
          </label>
          <label className="field">
            <span>行尾</span>
            <Select
              className="select"
              value={body.textCheck.lineEnding}
              onChange={(e) =>
                setBody((s) => ({
                  ...s,
                  textCheck: {
                    ...s.textCheck,
                    lineEnding: e.target.value as DissectParamsBody["textCheck"]["lineEnding"],
                  },
                }))
              }
            >
              <option value="crlf">CRLF</option>
              <option value="lf">LF</option>
              <option value="mixed">混合</option>
              <option value="unknown">未知</option>
            </Select>
          </label>
        </div>
        <label className="row" style={{ gap: 8, marginBottom: 10 }}>
          <input
            type="checkbox"
            checked={body.textCheck.cleanedHierarchyNoise}
            onChange={(e) =>
              setBody((s) => ({
                ...s,
                textCheck: { ...s.textCheck, cleanedHierarchyNoise: e.target.checked },
              }))
            }
          />
          <span style={{ fontSize: 12 }}>已清理多余层级数字，保留「第一集、第二集」结构</span>
        </label>

        {completeness.missing.length > 0 && (
          <p className="muted" style={{ fontSize: 12 }}>
            未填项：{completeness.missing.join("、")}
          </p>
        )}

        <Tabs
          tabs={[
            { id: "basic", label: "1 基本信息" },
            { id: "expect", label: "2 期待感" },
            { id: "setting", label: "3 设定" },
            { id: "storyline", label: "4 脉络" },
            { id: "conflict", label: "5 冲突" },
            { id: "emotion", label: "6 情绪" },
            { id: "relation", label: "7 关系" },
            { id: "twist", label: "8 反转" },
            { id: "qczh", label: "9 起承转合" },
            { id: "seven", label: "10 七步法" },
            { id: "rhythm", label: "11 节奏" },
            { id: "units", label: "单元故事" },
            { id: "proof", label: "校对" },
          ]}
          value={tab}
          onChange={setTab}
        />

        {tab === "basic" && (
          <div className="field-grid" style={{ marginTop: 10 }}>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>故事梗概（什么样的故事）</span>
              <textarea
                className="textarea"
                rows={3}
                value={body.basic.synopsis}
                onChange={(e) =>
                  setBody((s) => ({ ...s, basic: { ...s.basic, synopsis: e.target.value } }))
                }
              />
            </label>
            <label className="field">
              <span>题材</span>
              <input
                className="input"
                value={body.basic.genre}
                onChange={(e) =>
                  setBody((s) => ({ ...s, basic: { ...s.basic, genre: e.target.value } }))
                }
              />
            </label>
            <label className="field">
              <span>类型</span>
              <input
                className="input"
                value={body.basic.typeLabel}
                onChange={(e) =>
                  setBody((s) => ({ ...s, basic: { ...s.basic, typeLabel: e.target.value } }))
                }
                placeholder="短篇 / 长篇 / 短剧 / 漫剧"
              />
            </label>
            <label className="field">
              <span>大致字数</span>
              <input
                className="input"
                type="number"
                value={body.basic.approxWords ?? ""}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    basic: {
                      ...s.basic,
                      approxWords: e.target.value ? Number(e.target.value) : undefined,
                    },
                  }))
                }
              />
            </label>
          </div>
        )}

        {tab === "expect" && (
          <div className="stack" style={{ marginTop: 10, gap: 8 }}>
            <DissectExpectationDesignInline
              big={body.expectations.big}
              small={body.expectations.small}
              design={body.expectations.design}
              onThinChange={(big, small) =>
                setBody((s) => ({
                  ...s,
                  expectations: { ...s.expectations, big, small },
                }))
              }
              onChange={(design) =>
                setBody((s) => ({
                  ...s,
                  expectations: {
                    ...s.expectations,
                    design,
                    big: design.core.content || s.expectations.big,
                    small: design.small.map((x) => x.content).filter(Boolean),
                  },
                }))
              }
            />
          </div>
        )}

        {tab === "setting" && (
          <div className="field-grid" style={{ marginTop: 10 }}>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>背景</span>
              <textarea
                className="textarea"
                rows={2}
                value={body.setting.background}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    setting: { ...s.setting, background: e.target.value },
                  }))
                }
              />
            </label>
            <label className="field">
              <span>主角</span>
              <input
                className="input"
                value={body.setting.protagonist}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    setting: { ...s.setting, protagonist: e.target.value },
                  }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>配角（顿号分隔）</span>
              <input
                className="input"
                value={body.setting.supporting.join("、")}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    setting: { ...s.setting, supporting: listEdit(e.target.value) },
                  }))
                }
              />
            </label>
          </div>
        )}

        {tab === "storyline" && (
          <div className="stack" style={{ marginTop: 10 }}>
            <Badge tone="warn">注意：此处「核心内容」≠ 核心梗定义</Badge>
            <label className="field">
              <span>故事脉络 / 核心内容</span>
              <textarea
                className="textarea"
                rows={4}
                value={body.storyline.coreContent}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    storyline: { ...s.storyline, coreContent: e.target.value },
                  }))
                }
              />
            </label>
          </div>
        )}

        {tab === "conflict" && (
          <div className="stack" style={{ marginTop: 10, gap: 8 }}>
            <label className="field">
              <span>核心冲突（薄字段，可多个，换行）</span>
              <textarea
                className="textarea"
                rows={3}
                value={body.conflicts.join("\n")}
                onChange={(e) => setBody((s) => ({ ...s, conflicts: listEdit(e.target.value, /\n/) }))}
                placeholder={"例：\n主角与老员工抢项目\n真相与谎言"}
              />
            </label>
            <p className="muted" style={{ fontSize: 12, margin: 0 }}>
              六要素 / 升级路径设计态见 SYNOPSIS 阶段「期待感 + 矛盾」九步台；此处仍属拆书 11 项第 5 项，不新增第 12 项。
            </p>
            <label className="field">
              <span>冲突设计态摘要（oneLiner，换行；写入 conflictDesigns）</span>
              <textarea
                className="textarea"
                rows={3}
                value={(body.conflictDesigns ?? []).map((c) => c.oneLiner).join("\n")}
                onChange={(e) => {
                  const lines = listEdit(e.target.value, /\n/);
                  setBody((s) => ({
                    ...s,
                    conflictDesigns: lines.map((oneLiner, i) => ({
                      ...(s.conflictDesigns?.[i] ?? {
                        id: `cd-${i}`,
                        kind: "hostile" as const,
                        locus: "external" as const,
                        targetPriority: "protagonist" as const,
                        opponentStrong: false,
                        consequenceSevere: false,
                        goalStrong: false,
                        upgradeMode: "singleEvent" as const,
                        upgradeSteps: [],
                        chainUnbroken: true,
                        antiDeusEx: false,
                        resolutionStyle: "",
                        villainEnding: "undecided" as const,
                        noWinWin: true,
                        passiveHive: true,
                        six: { items: [] },
                        linkedExpectationId: "",
                      }),
                      oneLiner,
                      id: s.conflictDesigns?.[i]?.id || `cd-${i}`,
                    })),
                    conflicts: lines.length ? lines : s.conflicts,
                  }));
                }}
              />
            </label>
          </div>
        )}

        {tab === "emotion" && (
          <div className="stack" style={{ marginTop: 10, gap: 8 }}>
            <p className="muted" style={{ fontSize: 12, margin: 0 }}>
              仿写仿的核心就是节奏和情绪。例：紧张→迷茫→绝望→伤感→微光希望→有点希望。
            </p>
            <label className="field">
              <span>情绪点（格式：标签|分值|备注，一行一个，分值 -10～+10）</span>
              <textarea
                className="textarea"
                rows={5}
                value={body.emotionCurve
                  .map((p) => `${p.beatLabel}|${p.value}|${p.note ?? ""}`)
                  .join("\n")}
                onChange={(e) => {
                  const emotionCurve = e.target.value
                    .split("\n")
                    .map((line) => line.trim())
                    .filter(Boolean)
                    .map((line) => {
                      const [beatLabel = "", valueRaw = "0", note = ""] = line.split("|");
                      const value = Math.max(-10, Math.min(10, Number(valueRaw) || 0));
                      return { beatLabel, value, note: note || undefined };
                    });
                  setBody((s) => ({ ...s, emotionCurve }));
                }}
              />
            </label>
            {body.emotionCurve.length > 0 && (
              <div className="row" style={{ flexWrap: "wrap", gap: 4 }}>
                {body.emotionCurve.map((p, i) => (
                  <Badge key={i} tone={p.value >= 0 ? "ok" : "warn"}>
                    {p.beatLabel || `#${i + 1}`} {p.value > 0 ? `+${p.value}` : p.value}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "relation" && (
          <label className="field" style={{ marginTop: 10 }}>
            <span>人物关系（格式：甲→乙：纽带，一行一个）</span>
            <textarea
              className="textarea"
              rows={4}
              value={body.relationships
                .map((r) => `${r.from}→${r.to}：${r.bond}`)
                .join("\n")}
              onChange={(e) => {
                const relationships = e.target.value
                  .split("\n")
                  .map((line) => line.trim())
                  .filter(Boolean)
                  .map((line) => {
                    const m = line.match(/^(.+?)→(.+?)[：:](.+)$/);
                    if (!m) return { from: line, to: "", bond: "" };
                    return { from: m[1].trim(), to: m[2].trim(), bond: m[3].trim() };
                  });
                setBody((s) => ({ ...s, relationships }));
              }}
            />
          </label>
        )}

        {tab === "twist" && (
          <label className="field" style={{ marginTop: 10 }}>
            <span>故事反转（可二次/多次，换行）</span>
            <textarea
              className="textarea"
              rows={3}
              value={body.twists.join("\n")}
              onChange={(e) => setBody((s) => ({ ...s, twists: listEdit(e.target.value, /\n/) }))}
            />
          </label>
        )}

        {tab === "qczh" && (
          <div className="field-grid" style={{ marginTop: 10 }}>
            {(
              [
                ["qi", "起"],
                ["cheng", "承"],
                ["zhuan", "转"],
                ["he", "合"],
              ] as const
            ).map(([k, label]) => (
              <label key={k} className="field" style={{ gridColumn: "1 / -1" }}>
                <span>{label}</span>
                <textarea
                  className="textarea"
                  rows={2}
                  value={body.qiChengZhuanHe[k]}
                  onChange={(e) =>
                    setBody((s) => ({
                      ...s,
                      qiChengZhuanHe: { ...s.qiChengZhuanHe, [k]: e.target.value },
                    }))
                  }
                />
              </label>
            ))}
            <label className="field">
              <span>对应章节范围</span>
              <input
                className="input"
                value={body.qiChengZhuanHe.chapterRange ?? ""}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    qiChengZhuanHe: { ...s.qiChengZhuanHe, chapterRange: e.target.value },
                  }))
                }
                placeholder="如 1～5 章"
              />
            </label>
          </div>
        )}

        {tab === "seven" && (
          <div className="stack" style={{ marginTop: 10, gap: 8 }}>
            <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
              <Badge tone={seven.filled === 7 ? "ok" : "warn"}>
                {seven.filled}/7 步
              </Badge>
              {seven.earlySuccessRisk && (
                <Badge tone="fail">风险：结果过早成功，缺意外→爽点不足</Badge>
              )}
              <label className="row" style={{ gap: 6 }}>
                <input
                  type="checkbox"
                  checked={body.sevenSteps.reverseValidate}
                  onChange={(e) =>
                    setBody((s) => ({
                      ...s,
                      sevenSteps: { ...s.sevenSteps, reverseValidate: e.target.checked },
                    }))
                  }
                />
                <span style={{ fontSize: 12 }}>反向拆书验证模式</span>
              </label>
            </div>
            {UNIT_SEVEN_STEP_IDS.map((id) => (
              <label key={id} className="field">
                <span>
                  {UNIT_SEVEN_STEP_LABELS[id]}
                  {!body.sevenSteps[id].trim() && <Badge tone="fail">缺</Badge>}
                </span>
                <textarea
                  className="textarea"
                  rows={2}
                  value={body.sevenSteps[id]}
                  onChange={(e) =>
                    setBody((s) => ({
                      ...s,
                      sevenSteps: { ...s.sevenSteps, [id]: e.target.value },
                    }))
                  }
                />
              </label>
            ))}
          </div>
        )}

        {tab === "rhythm" && (
          <div className="field-grid" style={{ marginTop: 10 }}>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>整体节奏</span>
              <textarea
                className="textarea"
                rows={2}
                value={body.rhythmStyle.rhythm}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    rhythmStyle: { ...s.rhythmStyle, rhythm: e.target.value },
                  }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>风格</span>
              <textarea
                className="textarea"
                rows={2}
                value={body.rhythmStyle.style}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    rhythmStyle: { ...s.rhythmStyle, style: e.target.value },
                  }))
                }
                placeholder="如写实风格"
              />
            </label>
          </div>
        )}

        {tab === "units" && (
          <UnitStoriesEditor
            units={body.unitStories}
            favorite={body.favoriteWorthDeep}
            onChange={(unitStories, favoriteWorthDeep) =>
              setBody((s) => ({ ...s, unitStories, favoriteWorthDeep }))
            }
          />
        )}

        {tab === "proof" && (
          <div className="stack" style={{ marginTop: 10, gap: 8 }}>
            <label className="row" style={{ gap: 8 }}>
              <input
                type="checkbox"
                checked={body.proofread.comparedWithSource}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    proofread: { ...s.proofread, comparedWithSource: e.target.checked },
                  }))
                }
              />
              <span>已与原剧/原文对比校对</span>
            </label>
            <label className="field">
              <span>校对轮次</span>
              <input
                className="input"
                type="number"
                min={0}
                value={body.proofread.rounds}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    proofread: { ...s.proofread, rounds: Number(e.target.value) || 0 },
                  }))
                }
              />
            </label>
            <label className="field">
              <span>发现问题（换行）</span>
              <textarea
                className="textarea"
                rows={3}
                value={body.proofread.issues.join("\n")}
                onChange={(e) =>
                  setBody((s) => ({
                    ...s,
                    proofread: {
                      ...s.proofread,
                      issues: listEdit(e.target.value, /\n/),
                    },
                  }))
                }
              />
            </label>
          </div>
        )}
      </CollapsibleSection>
    </div>
  );
}
