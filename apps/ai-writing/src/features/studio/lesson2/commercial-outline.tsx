/** commercial-outline: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { usePersistedState } from "../usePersistedState";
import { COMMERCIAL_WORKFLOW_ORDER, OUTLINE_LEVEL_LABELS, SHORT_NOVEL_CHECKPOINTS, type FrameworkBody, MasterOutlineBodySchema, type MasterOutlineBody, type OutlineLevel } from "@xiezuomanju/domain";
import { CollapsibleSection } from "@xiezuomanju/ui";
import { listEdit } from './list-edit';
import { GenerationPolicyPanel } from './generation-policy';

/* ═══════════════ 3. 商业大纲层级工作台 ═══════════════ */

export function CommercialOutlineWorkbench({ projectId }: { projectId?: string }) {
  const [level, setLevel] = usePersistedState<OutlineLevel>(projectId, "outline-level", "master");
  const [master, setMaster] = usePersistedState<MasterOutlineBody>(
    projectId,
    "master-outline",
    MasterOutlineBodySchema.parse({ formatHint: "short_novel" }),
  );
  const [framework, setFramework] = usePersistedState<FrameworkBody>(projectId, "framework", {
    charactersBrief: "",
    worldview: "",
    powerSystem: "",
    factions: "",
    goldFinger: "",
    styleRules: "",
    omit: {
      omitWorldview: true,
      omitPowerSystem: true,
      omitFactions: true,
      omitGoldFinger: true,
      requireStyle: true,
      requireCharacters: true,
    },
  });
  const [checkpoints, setCheckpoints] = usePersistedState(
    projectId,
    "workflow-checkpoints",
    SHORT_NOVEL_CHECKPOINTS,
  );

  return (
    <div className="stack">
      <CollapsibleSection
        title="商业创作工作流（灵感→总纲→框架→章纲→细纲→初稿→修改）"
        storageKey={projectId ? `nines2-${projectId}-workflow` : undefined}
      >
        <p className="muted" style={{ marginTop: 0, fontSize: 12 }}>
          「大纲」歧义太重——请用总纲/框架/章纲/细纲/卷纲。前面每一步都是对 AI 的限制条件；跳过故事梗概直接写细纲是常见错误。
        </p>
        <div className="row" style={{ flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
          {COMMERCIAL_WORKFLOW_ORDER.map((lv) => (
            <button
              key={lv}
              type="button"
              className="badge"
              style={level === lv ? { borderColor: "var(--accent)" } : undefined}
              onClick={() => setLevel(lv)}
            >
              {OUTLINE_LEVEL_LABELS[lv]}
            </button>
          ))}
        </div>

        <div className="stack" style={{ gap: 6, marginBottom: 12 }}>
          <strong style={{ fontSize: 13 }}>检查点（用户操作）</strong>
          {checkpoints.map((cp, i) => (
            <label key={cp.id} className="row" style={{ gap: 8, alignItems: "flex-start" }}>
              <input
                type="checkbox"
                checked={cp.done}
                onChange={(e) => {
                  const next = [...checkpoints];
                  next[i] = { ...cp, done: e.target.checked };
                  setCheckpoints(next);
                }}
              />
              <span style={{ fontSize: 12 }}>
                <strong>{cp.label}</strong>
                <span className="muted">
                  {" "}
                  · 你：{cp.userAction} · AI：{cp.aiAction}
                </span>
                {cp.displayFields.length > 0 && (
                  <span className="muted"> · 展示：{cp.displayFields.join("、")}</span>
                )}
              </span>
            </label>
          ))}
        </div>

        {(level === "master" || level === "inspiration") && (
          <div className="field-grid">
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>总纲 / 故事梗概</span>
              <textarea
                className="textarea"
                rows={3}
                value={master.logline}
                onChange={(e) => setMaster((s) => ({ ...s, logline: e.target.value }))}
              />
            </label>
            <label className="field">
              <span>题材</span>
              <input
                className="input"
                value={master.genre}
                onChange={(e) => setMaster((s) => ({ ...s, genre: e.target.value }))}
              />
            </label>
            <label className="field">
              <span>核心冲突一句话</span>
              <input
                className="input"
                value={master.coreConflictOneLiner}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, coreConflictOneLiner: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>大期待</span>
              <input
                className="input"
                value={master.bigExpectation}
                onChange={(e) => setMaster((s) => ({ ...s, bigExpectation: e.target.value }))}
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>小期待（顿号分隔）</span>
              <input
                className="input"
                value={master.smallExpectations.join("、")}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, smallExpectations: listEdit(e.target.value) }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>配对摘要（4.md 回写）</span>
              <input
                className="input"
                value={master.pairingSummary ?? ""}
                onChange={(e) => setMaster((s) => ({ ...s, pairingSummary: e.target.value }))}
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>筛选分摘要（换元候选）</span>
              <input
                className="input"
                value={master.screenScoreSummary ?? ""}
                onChange={(e) => setMaster((s) => ({ ...s, screenScoreSummary: e.target.value }))}
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>情绪节奏摘要（5.md）</span>
              <input
                className="input"
                value={master.emotionRhythmSummary ?? ""}
                onChange={(e) => setMaster((s) => ({ ...s, emotionRhythmSummary: e.target.value }))}
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>爽点打脸摘要（6.md）</span>
              <input
                className="input"
                value={master.coolFaceSlapSummary ?? ""}
                onChange={(e) => setMaster((s) => ({ ...s, coolFaceSlapSummary: e.target.value }))}
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>灵感成故事摘要（8.md）</span>
              <input
                className="input"
                value={master.inspirationToStorySummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, inspirationToStorySummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>短篇选题摘要（9.md）</span>
              <input
                className="input"
                value={master.topicSelectionSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, topicSelectionSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>人设深度摘要（10.md）</span>
              <input
                className="input"
                value={master.characterDepthSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, characterDepthSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>漫剧管线摘要（11.md）</span>
              <input
                className="input"
                value={master.manjuPipelineSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuPipelineSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>漫剧题材轨摘要（12.md）</span>
              <input
                className="input"
                value={master.manjuGenreTrackSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuGenreTrackSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>IP 改编摘要（13.md）</span>
              <input
                className="input"
                value={master.ipAdaptSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, ipAdaptSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>女频长篇深度摘要（14.md）</span>
              <input
                className="input"
                value={master.femaleLongDepthSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, femaleLongDepthSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>女频节奏下半摘要（15.md）</span>
              <input
                className="input"
                value={master.femalePaceDepthSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, femalePaceDepthSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>考拉流水线摘要（16.md）</span>
              <input
                className="input"
                value={master.manjuKoalaSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuKoalaSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>漫剧进阶摘要（17.md）</span>
              <input
                className="input"
                value={master.manjuAdvancedSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuAdvancedSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>实操手册SOP摘要</span>
              <input
                className="input"
                value={master.manjuHandbookSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuHandbookSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>投稿三块摘要</span>
              <input
                className="input"
                value={master.manjuPitchPackSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, manjuPitchPackSummary: e.target.value }))
                }
              />
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>查理短剧摘要</span>
              <input
                className="input"
                value={master.duanjuCharlieSummary ?? ""}
                onChange={(e) =>
                  setMaster((s) => ({ ...s, duanjuCharlieSummary: e.target.value }))
                }
              />
            </label>
            <p className="muted" style={{ fontSize: 11, gridColumn: "1 / -1" }}>
              短篇见四–十；漫剧十一/十二/十六/十七+手册SOP；IP 十三；女频十四/十五；短剧查理 Ops。此处仅薄摘要。
            </p>
          </div>
        )}

        {level === "framework" && (
          <div className="stack" style={{ gap: 8 }}>
            <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
              {(
                [
                  ["omitWorldview", "省略世界观"],
                  ["omitPowerSystem", "省略力量体系"],
                  ["omitFactions", "省略势力组织"],
                  ["omitGoldFinger", "省略金手指"],
                  ["requireStyle", "需要文风"],
                  ["requireCharacters", "需要角色"],
                ] as const
              ).map(([k, label]) => (
                <label key={k} className="row" style={{ gap: 4 }}>
                  <input
                    type="checkbox"
                    checked={!!framework.omit[k]}
                    onChange={(e) =>
                      setFramework((s) => ({
                        ...s,
                        omit: { ...s.omit, [k]: e.target.checked },
                      }))
                    }
                  />
                  <span style={{ fontSize: 12 }}>{label}</span>
                </label>
              ))}
            </div>
            <label className="field">
              <span>角色简述</span>
              <textarea
                className="textarea"
                rows={2}
                value={framework.charactersBrief}
                onChange={(e) =>
                  setFramework((s) => ({ ...s, charactersBrief: e.target.value }))
                }
              />
            </label>
            <label className="field">
              <span>文风规则</span>
              <textarea
                className="textarea"
                rows={2}
                value={framework.styleRules}
                onChange={(e) => setFramework((s) => ({ ...s, styleRules: e.target.value }))}
              />
            </label>
            {!framework.omit.omitWorldview && (
              <label className="field">
                <span>世界观</span>
                <textarea
                  className="textarea"
                  rows={2}
                  value={framework.worldview}
                  onChange={(e) => setFramework((s) => ({ ...s, worldview: e.target.value }))}
                />
              </label>
            )}
            {!framework.omit.omitGoldFinger && (
              <label className="field">
                <span>金手指</span>
                <input
                  className="input"
                  value={framework.goldFinger}
                  onChange={(e) => setFramework((s) => ({ ...s, goldFinger: e.target.value }))}
                />
              </label>
            )}
          </div>
        )}

        {(level === "chapter" || level === "beat" || level === "draft") && (
          <GenerationPolicyPanel projectId={projectId} />
        )}
      </CollapsibleSection>
    </div>
  );
}
