/** chase-wife: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { usePersistedState } from "../usePersistedState";
import { CHASE_WIFE_PHASE_LABELS, type ChaseWifeTemplate } from "@xiezuomanju/domain";
import { Badge, Button, CollapsibleSection } from "@xiezuomanju/ui";
import { runAgentFeedback } from "../runAgentFeedback";
import { Select } from "@xiezuomanju/ui";

/* ═══════════════ 7. 追妻火葬场 ═══════════════ */

export function ChaseWifeWorkbench({ projectId }: { projectId?: string }) {
  const [tpl, setTpl] = usePersistedState<ChaseWifeTemplate>(projectId, "chase-wife", {
    hurtChain: ["受挫", "期待", "委屈", "积累失望", "决裂"],
    hurterChain: ["忽视/过错", "后知后觉", "幡然醒悟", "悔恨", "付出"],
    abuseRounds: [
      { round: 1, event: "", location: "", emotionHurt: "", emotionHurter: "" },
      { round: 2, event: "", location: "", emotionHurt: "", emotionHurter: "" },
      { round: 3, event: "", location: "", emotionHurt: "", emotionHurter: "" },
    ],
    destroyHow: "",
    chaseRounds: [
      { round: 1, event: "", location: "", emotionHurt: "", emotionHurter: "" },
      { round: 2, event: "", location: "", emotionHurt: "", emotionHurter: "" },
      { round: 3, event: "", location: "", emotionHurt: "", emotionHurter: "" },
    ],
    unionEnding: "HE",
    villainFate: "反派（含白月光）无好下场：被抓或死，无中间态",
    relatedTropes: ["破镜重圆（相近但有别）"],
  });
  const [chaseTab, setChaseTab] = usePersistedState(projectId, "chase-wife-view", "four");

  return (
    <CollapsibleSection
      title="追妻火葬场（虐→毁→追→合）"
      storageKey={projectId ? `nines2-${projectId}-chase` : undefined}
      actions={
        <Button
          variant="primary"
          disabled={!projectId}
          onClick={() =>
            projectId &&
            void runAgentFeedback(projectId, "struct.chase_wife", {
              label: "追妻五部曲展开",
              inputJson: tpl,
            })
          }
        >
          展开卷纲/章纲
        </Button>
      }
    >
      <div className="row" style={{ gap: 6, marginBottom: 8, flexWrap: "wrap" }}>
        <button
          type="button"
          className="btn btn-sm"
          style={{ outline: chaseTab === "four" ? "2px solid var(--accent, #126b5b)" : undefined }}
          onClick={() => setChaseTab("four")}
        >
          四段：虐毁追合
        </button>
        <button
          type="button"
          className="btn btn-sm"
          style={{ outline: chaseTab === "five" ? "2px solid var(--accent, #126b5b)" : undefined }}
          onClick={() => setChaseTab("five")}
        >
          五部曲映射（8课）
        </button>
      </div>
      {chaseTab === "five" && (
        <div className="stack" style={{ gap: 6, marginBottom: 10 }}>
          <p className="muted" style={{ fontSize: 12, margin: 0 }}>
            映射：决裂≈毁 · 转折+觉醒≈虐递进 · 追妻≈追 · 结局≈合。完备五部曲编辑在 Lesson8「灵感成故事」台；此处不删四段。
          </p>
          <Badge>决裂期 → destroyHow</Badge>
          <Badge>转折期 + 男主觉醒期 → abuseRounds</Badge>
          <Badge>追妻期 → chaseRounds</Badge>
          <Badge>结局 → unionEnding</Badge>
          <p className="muted" style={{ fontSize: 11, margin: 0 }}>
            闸门：禁过早原谅（决裂后须经转折/觉醒/追妻再合）。
          </p>
        </div>
      )}
      <p className="muted" style={{ fontSize: 12, marginTop: 0 }}>
        {Object.values(CHASE_WIFE_PHASE_LABELS).join(" · ")}
      </p>
      <div className="field-grid">
        <label className="field">
          <span>被伤害方情绪链</span>
          <input
            className="input"
            value={tpl.hurtChain.join(" → ")}
            onChange={(e) =>
              setTpl((s) => ({
                ...s,
                hurtChain: e.target.value.split(/→|->/).map((x) => x.trim()).filter(Boolean),
              }))
            }
          />
        </label>
        <label className="field">
          <span>伤害方情绪链</span>
          <input
            className="input"
            value={tpl.hurterChain.join(" → ")}
            onChange={(e) =>
              setTpl((s) => ({
                ...s,
                hurterChain: e.target.value.split(/→|->/).map((x) => x.trim()).filter(Boolean),
              }))
            }
          />
        </label>
      </div>
      <strong style={{ fontSize: 13 }}>虐 · 三轮递进</strong>
      {tpl.abuseRounds.map((r, i) => (
        <div key={`a${r.round}`} className="field-grid" style={{ marginTop: 6 }}>
          <Badge>第 {r.round} 轮虐</Badge>
          <label className="field">
            <span>事件</span>
            <input
              className="input"
              value={r.event}
              onChange={(e) => {
                const abuseRounds = [...tpl.abuseRounds];
                abuseRounds[i] = { ...r, event: e.target.value };
                setTpl((s) => ({ ...s, abuseRounds }));
              }}
            />
          </label>
          <label className="field">
            <span>地点</span>
            <input
              className="input"
              value={r.location}
              placeholder="医院/家里/监狱/酒吧/墓地"
              onChange={(e) => {
                const abuseRounds = [...tpl.abuseRounds];
                abuseRounds[i] = { ...r, location: e.target.value };
                setTpl((s) => ({ ...s, abuseRounds }));
              }}
            />
          </label>
        </div>
      ))}
      <label className="field">
        <span>毁 · 决裂方式</span>
        <textarea
          className="textarea"
          rows={2}
          value={tpl.destroyHow}
          onChange={(e) => setTpl((s) => ({ ...s, destroyHow: e.target.value }))}
        />
      </label>
      <strong style={{ fontSize: 13 }}>追 · 三轮</strong>
      {tpl.chaseRounds.map((r, i) => (
        <div key={`c${r.round}`} className="field-grid" style={{ marginTop: 6 }}>
          <Badge>第 {r.round} 轮追</Badge>
          <label className="field" style={{ gridColumn: "1 / -1" }}>
            <span>事件</span>
            <input
              className="input"
              value={r.event}
              onChange={(e) => {
                const chaseRounds = [...tpl.chaseRounds];
                chaseRounds[i] = { ...r, event: e.target.value };
                setTpl((s) => ({ ...s, chaseRounds }));
              }}
            />
          </label>
        </div>
      ))}
      <div className="field-grid">
        <label className="field">
          <span>合 · 结局</span>
          <Select
            className="select"
            value={tpl.unionEnding}
            onChange={(e) =>
              setTpl((s) => ({
                ...s,
                unionEnding: e.target.value as ChaseWifeTemplate["unionEnding"],
              }))
            }
          >
            <option value="HE">HE</option>
            <option value="BE">BE</option>
            <option value="open">开放</option>
          </Select>
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>反派下场</span>
          <input
            className="input"
            value={tpl.villainFate}
            onChange={(e) => setTpl((s) => ({ ...s, villainFate: e.target.value }))}
          />
        </label>
      </div>
    </CollapsibleSection>
  );
}
