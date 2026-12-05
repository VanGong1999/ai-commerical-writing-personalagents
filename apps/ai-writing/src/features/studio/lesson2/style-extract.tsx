/** style-extract: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { usePersistedState } from "../usePersistedState";
import { type StyleExtractWorkflow } from "@xiezuomanju/domain";
import { Button, CollapsibleSection } from "@xiezuomanju/ui";
import { runAgentFeedback } from "../runAgentFeedback";
import { Select } from "@xiezuomanju/ui";

/* ═══════════════ 8. 文风提取 ═══════════════ */

export function StyleExtractWorkbench({ projectId }: { projectId?: string }) {
  const [wf, setWf] = usePersistedState<StyleExtractWorkflow>(projectId, "style-extract", {
    sourceExcerpt: "",
    aiExtract: {
      atmosphere: "",
      narrativeStructure: "",
      languageStyle: "",
      tone: "",
      lengthComplexity: "",
      pacing: "",
      characterization: "",
      detail: "",
      dialogue: "",
      emotionExpression: "",
    },
    humanAgreesWithAi: null,
    disagreementNotes: "",
    styleRulesPrompt: "",
    purpose: "style_only",
  });

  const fields = [
    ["atmosphere", "氛围"],
    ["narrativeStructure", "叙事结构"],
    ["languageStyle", "语言风格"],
    ["tone", "语气"],
    ["lengthComplexity", "长度/复杂度"],
    ["pacing", "节奏"],
    ["characterization", "人物塑造"],
    ["detail", "细节"],
    ["dialogue", "对话"],
    ["emotionExpression", "情感表达"],
  ] as const;

  return (
    <CollapsibleSection
      title="文风提取工作流（抽要素→对齐理解→整理规则）"
      storageKey={projectId ? `nines2-${projectId}-style` : undefined}
      actions={
        <Button
          disabled={!projectId || !wf.sourceExcerpt.trim()}
          onClick={() =>
            projectId &&
            void runAgentFeedback(projectId, "kb.style_extract", {
              label: "抽取文风要素",
              inputJson: { excerpt: wf.sourceExcerpt, purpose: wf.purpose },
            })
          }
        >
          AI 抽取文风
        </Button>
      }
    >
      <p className="muted" style={{ fontSize: 12, marginTop: 0 }}>
        一般不直接丢原文写（易过像），除非目的就是洗稿。先抽要素，判断「你理解的文风」与「AI
        理解」是否一致，再整理成规则。
      </p>
      <label className="field">
        <span>目的</span>
        <Select
          className="select"
          value={wf.purpose}
          onChange={(e) =>
            setWf((s) => ({
              ...s,
              purpose: e.target.value as StyleExtractWorkflow["purpose"],
            }))
          }
        >
          <option value="style_only">只要文风相似</option>
          <option value="imitate_piece">仿写这一篇</option>
          <option value="wash">洗稿模式</option>
        </Select>
      </label>
      <label className="field">
        <span>原文</span>
        <textarea
          className="textarea"
          rows={4}
          value={wf.sourceExcerpt}
          onChange={(e) => setWf((s) => ({ ...s, sourceExcerpt: e.target.value }))}
        />
      </label>
      <div className="field-grid">
        {fields.map(([k, label]) => (
          <label key={k} className="field">
            <span>{label}</span>
            <input
              className="input"
              value={wf.aiExtract[k]}
              onChange={(e) =>
                setWf((s) => ({
                  ...s,
                  aiExtract: { ...s.aiExtract, [k]: e.target.value },
                }))
              }
            />
          </label>
        ))}
      </div>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <span style={{ fontSize: 12 }}>你与 AI 理解是否一致：</span>
        {(
          [
            [true, "一致"],
            [false, "不一致"],
            [null, "未判断"],
          ] as const
        ).map(([v, label]) => (
          <button
            key={String(v)}
            type="button"
            className="badge"
            style={wf.humanAgreesWithAi === v ? { borderColor: "var(--accent)" } : undefined}
            onClick={() => setWf((s) => ({ ...s, humanAgreesWithAi: v }))}
          >
            {label}
          </button>
        ))}
      </div>
      {wf.humanAgreesWithAi === false && (
        <label className="field">
          <span>分歧说明</span>
          <textarea
            className="textarea"
            rows={2}
            value={wf.disagreementNotes}
            onChange={(e) => setWf((s) => ({ ...s, disagreementNotes: e.target.value }))}
          />
        </label>
      )}
      <label className="field">
        <span>整理后的文风规则提示词</span>
        <textarea
          className="textarea"
          rows={3}
          value={wf.styleRulesPrompt}
          onChange={(e) => setWf((s) => ({ ...s, styleRulesPrompt: e.target.value }))}
        />
      </label>
    </CollapsibleSection>
  );
}
