/** prompt-compose: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { usePersistedState } from "../usePersistedState";
import { COGNITIVE_GAP_LABELS, type CognitiveGapQuadrant, type PromptCompose } from "@xiezuomanju/domain";
import { useMemo } from "react";
import { Button, CollapsibleSection, Panel, toast } from "@xiezuomanju/ui";
import { Select } from "@xiezuomanju/ui";
import { listEdit } from './list-edit';

/* ═══════════════ 6. 提示词规则+指令 ═══════════════ */

export function PromptComposeWorkbench({ projectId }: { projectId?: string }) {
  const [form, setForm] = usePersistedState<PromptCompose>(projectId, "prompt-compose", {
    cognitiveGap: "human_knows",
    rules: "",
    instruction: "",
    sevenW: { why: "", what: "", who: "", when: "", where: "", which: "", how: "" },
    examples: [],
    want: [],
    avoid: [],
    wrapSourceInBlockquote: true,
  });

  const composed = useMemo(() => {
    const parts: string[] = [];
    if (form.rules.trim()) parts.push(`# 规则\n${form.rules.trim()}`);
    if (form.instruction.trim()) parts.push(`# 指令\n${form.instruction.trim()}`);
    const w = form.sevenW;
    const sevenLines = Object.entries(w)
      .filter(([, v]) => v.trim())
      .map(([k, v]) => `- ${k}: ${v}`);
    if (sevenLines.length) parts.push(`# 7W 补全\n${sevenLines.join("\n")}`);
    if (form.want.length) parts.push(`# 要什么\n${form.want.map((x) => `- ${x}`).join("\n")}`);
    if (form.avoid.length)
      parts.push(`# 不要什么（双重限定）\n${form.avoid.map((x) => `- ${x}`).join("\n")}`);
    if (form.examples.length)
      parts.push(`# 示例（仿节奏/情绪）\n${form.examples.map((x, i) => `${i + 1}. ${x}`).join("\n")}`);
    if (form.sourceExcerpt?.trim()) {
      const body = form.wrapSourceInBlockquote
        ? form.sourceExcerpt
            .split("\n")
            .map((l) => `> ${l}`)
            .join("\n")
        : form.sourceExcerpt;
      parts.push(`# 原文\n${body}`);
    }
    return parts.join("\n\n");
  }, [form]);

  return (
    <CollapsibleSection
      title="提示词工作台（规则 + 指令 + 双重限定 + 认知差）"
      storageKey={projectId ? `nines2-${projectId}-prompt` : undefined}
      actions={
        <Button
          size="sm"
          onClick={() => {
            void navigator.clipboard.writeText(composed);
            toast.ok("已复制组合提示词");
          }}
        >
          复制组合结果
        </Button>
      }
    >
      <p className="muted" style={{ marginTop: 0, fontSize: 12 }}>
        提示词能力本质是行业知识总结。由人提意见让 AI 配合，不让 AI 乱选。简洁直接、给示例、分解任务、Markdown、双重限定。
      </p>
      <label className="field">
        <span>认知差四象限</span>
        <Select
          className="select"
          value={form.cognitiveGap}
          onChange={(e) =>
            setForm((s) => ({
              ...s,
              cognitiveGap: e.target.value as CognitiveGapQuadrant,
            }))
          }
        >
          {(Object.keys(COGNITIVE_GAP_LABELS) as CognitiveGapQuadrant[]).map((k) => (
            <option key={k} value={k}>
              {COGNITIVE_GAP_LABELS[k]}
            </option>
          ))}
        </Select>
      </label>
      <label className="field">
        <span>规则（角色提示词）</span>
        <textarea
          className="textarea"
          rows={3}
          value={form.rules}
          onChange={(e) => setForm((s) => ({ ...s, rules: e.target.value }))}
          placeholder="你是谁、按什么方式工作…"
        />
      </label>
      <label className="field">
        <span>指令（具体命令）</span>
        <textarea
          className="textarea"
          rows={2}
          value={form.instruction}
          onChange={(e) => setForm((s) => ({ ...s, instruction: e.target.value }))}
          placeholder="例：换成古代版本，给我出三个方案"
        />
      </label>
      <div className="field-grid">
        {(
          [
            ["why", "Why"],
            ["what", "What"],
            ["who", "Who"],
            ["when", "When"],
            ["where", "Where"],
            ["which", "Which"],
            ["how", "How"],
          ] as const
        ).map(([k, label]) => (
          <label key={k} className="field">
            <span>{label}</span>
            <input
              className="input"
              value={form.sevenW[k]}
              onChange={(e) =>
                setForm((s) => ({ ...s, sevenW: { ...s.sevenW, [k]: e.target.value } }))
              }
            />
          </label>
        ))}
      </div>
      <label className="field">
        <span>要什么（换行）</span>
        <textarea
          className="textarea"
          rows={2}
          value={form.want.join("\n")}
          onChange={(e) => setForm((s) => ({ ...s, want: listEdit(e.target.value, /\n/) }))}
        />
      </label>
      <label className="field">
        <span>不要什么（双重限定，换行）</span>
        <textarea
          className="textarea"
          rows={2}
          value={form.avoid.join("\n")}
          onChange={(e) => setForm((s) => ({ ...s, avoid: listEdit(e.target.value, /\n/) }))}
          placeholder="不要科幻"
        />
      </label>
      <label className="field">
        <span>示例（换行；须能代表你自己的想法）</span>
        <textarea
          className="textarea"
          rows={2}
          value={form.examples.join("\n")}
          onChange={(e) => setForm((s) => ({ ...s, examples: listEdit(e.target.value, /\n/) }))}
        />
      </label>
      <label className="field">
        <span>原文摘录</span>
        <textarea
          className="textarea"
          rows={3}
          value={form.sourceExcerpt ?? ""}
          onChange={(e) => setForm((s) => ({ ...s, sourceExcerpt: e.target.value }))}
        />
      </label>
      <label className="row" style={{ gap: 6 }}>
        <input
          type="checkbox"
          checked={form.wrapSourceInBlockquote}
          onChange={(e) => setForm((s) => ({ ...s, wrapSourceInBlockquote: e.target.checked }))}
        />
        <span style={{ fontSize: 12 }}>用 Markdown 引用符包裹原文</span>
      </label>
      <Panel title="组合预览">
        <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, margin: 0 }}>{composed || "（空）"}</pre>
      </Panel>
    </CollapsibleSection>
  );
}
