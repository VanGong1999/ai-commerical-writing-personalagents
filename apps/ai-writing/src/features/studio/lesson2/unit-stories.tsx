/** unit-stories: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { STORY_SCALE_LABELS, UNIT_SEVEN_STEP_IDS, UNIT_SEVEN_STEP_LABELS, unitSevenStepsCompleteness, type UnitSevenSteps, type UnitStoryBody } from "@xiezuomanju/domain";
import { Badge, Button, CollapsibleSection, Panel } from "@xiezuomanju/ui";
import { Select } from "@xiezuomanju/ui";
import { usePersistedState } from "../usePersistedState";
import { runAgentFeedback } from "../runAgentFeedback";

export function UnitStoriesEditor({
  units,
  favorite,
  onChange,
}: {
  units: UnitStoryBody[];
  favorite: string[];
  onChange: (units: UnitStoryBody[], favorite: string[]) => void;
}) {
  const add = () => {
    const id = `u${units.length + 1}`;
    onChange(
      [
        ...units,
        {
          id,
          title: "",
          scale: "unit",
          chapterRange: "",
          purpose: "",
          worthDeepDissect: false,
          summary: "",
        },
      ],
      favorite,
    );
  };
  return (
    <div className="stack" style={{ marginTop: 10, gap: 10 }}>
      <p className="muted" style={{ fontSize: 12, margin: 0 }}>
        大=全篇 · 中=一卷 · 小=单元（约 1 万字）。长篇=N 个单元；剧本≈5～8 个单元。例：大奉 1～5
        碎银案 / 6～9 家庭 / 10～15 杀人案 / 16～17 勾栏听曲——重点拆碎银案。
      </p>
      {units.map((u, idx) => (
        <Panel key={u.id || idx} title={`单元 ${idx + 1}${u.title ? ` · ${u.title}` : ""}`}>
          <div className="field-grid">
            <label className="field">
              <span>标题</span>
              <input
                className="input"
                value={u.title}
                onChange={(e) => {
                  const next = [...units];
                  next[idx] = { ...u, title: e.target.value };
                  onChange(next, favorite);
                }}
              />
            </label>
            <label className="field">
              <span>层级</span>
              <Select
                className="select"
                value={u.scale}
                onChange={(e) => {
                  const next = [...units];
                  next[idx] = {
                    ...u,
                    scale: e.target.value as UnitStoryBody["scale"],
                  };
                  onChange(next, favorite);
                }}
              >
                {(Object.keys(STORY_SCALE_LABELS) as UnitStoryBody["scale"][]).map((k) => (
                  <option key={k} value={k}>
                    {STORY_SCALE_LABELS[k].label}（{STORY_SCALE_LABELS[k].scale}）
                  </option>
                ))}
              </Select>
            </label>
            <label className="field">
              <span>章节范围</span>
              <input
                className="input"
                value={u.chapterRange}
                onChange={(e) => {
                  const next = [...units];
                  next[idx] = { ...u, chapterRange: e.target.value };
                  onChange(next, favorite);
                }}
                placeholder="1～5 章"
              />
            </label>
            <label className="row" style={{ gap: 6, alignItems: "center" }}>
              <input
                type="checkbox"
                checked={u.worthDeepDissect}
                onChange={(e) => {
                  const next = [...units];
                  next[idx] = { ...u, worthDeepDissect: e.target.checked };
                  const fav = e.target.checked
                    ? [...new Set([...favorite, u.id || u.title])]
                    : favorite.filter((x) => x !== u.id && x !== u.title);
                  onChange(next, fav);
                }}
              />
              <span style={{ fontSize: 12 }}>值得深拆细纲</span>
            </label>
            <label className="field" style={{ gridColumn: "1 / -1" }}>
              <span>摘要</span>
              <textarea
                className="textarea"
                rows={2}
                value={u.summary}
                onChange={(e) => {
                  const next = [...units];
                  next[idx] = { ...u, summary: e.target.value };
                  onChange(next, favorite);
                }}
              />
            </label>
          </div>
        </Panel>
      ))}
      <Button size="sm" onClick={add}>
        + 添加单元故事
      </Button>
    </div>
  );
}

/* ═══════════════ 2. 单元故事七步法 ═══════════════ */

export function UnitSevenStepWorkbench({ projectId }: { projectId?: string }) {
  const [steps, setSteps] = usePersistedState<UnitSevenSteps>(projectId, "unit-seven", {
    goal: "",
    obstacle: "",
    action: "",
    result: "",
    accident: "",
    twist: "",
    ending: "",
    reverseValidate: false,
    nestedUnder: "",
    notes: "",
  });
  const c = unitSevenStepsCompleteness(steps);

  return (
    <CollapsibleSection
      title="单元故事七步法（目标→阻碍→行动→结果→意外→转折→结局）"
      storageKey={projectId ? `nines2-${projectId}-unit7` : undefined}
      actions={
        <div className="row" style={{ gap: 6 }}>
          <Badge tone={c.filled === 7 ? "ok" : "warn"}>
            {c.filled}/7
          </Badge>
          {c.earlySuccessRisk && <Badge tone="fail">过早成功风险</Badge>}
          <Button
            variant="primary"
            disabled={!projectId || c.filled < 4}
            onClick={() =>
              projectId &&
              void runAgentFeedback(projectId, "struct.beat_sheet", {
                label: "按七步法展开细纲",
                inputJson: { sevenSteps: steps },
              })
            }
          >
            按七步展开细纲
          </Button>
        </div>
      }
    >
      <p className="muted" style={{ marginTop: 0, fontSize: 12 }}>
        与「人设七步」不同：这是故事推进公式。前四步通常失败——一下成功就没有爽点；可嵌套进大/中/小层级；拆书时反向提问验证 AI。
      </p>
      {UNIT_SEVEN_STEP_IDS.map((id) => (
        <label key={id} className="field" style={{ marginBottom: 8 }}>
          <span>{UNIT_SEVEN_STEP_LABELS[id]}</span>
          <textarea
            className="textarea"
            rows={2}
            value={steps[id]}
            onChange={(e) => setSteps((s) => ({ ...s, [id]: e.target.value }))}
          />
        </label>
      ))}
      <label className="field">
        <span>嵌套于（更大故事目标）</span>
        <input
          className="input"
          value={steps.nestedUnder ?? ""}
          onChange={(e) => setSteps((s) => ({ ...s, nestedUnder: e.target.value }))}
        />
      </label>
    </CollapsibleSection>
  );
}
