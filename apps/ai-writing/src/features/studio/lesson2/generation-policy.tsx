/** generation-policy: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import { usePersistedState } from "../usePersistedState";
import { DEFAULT_GENERATION_POLICY, type GenerationPolicy } from "@xiezuomanju/domain";
import { Panel } from "@xiezuomanju/ui";
import { Select } from "@xiezuomanju/ui";

/* ═══════════════ 4. 生成控长 ═══════════════ */

export function GenerationPolicyPanel({ projectId }: { projectId?: string }) {
  const [policy, setPolicy] = usePersistedState<GenerationPolicy>(
    projectId,
    "gen-policy",
    DEFAULT_GENERATION_POLICY,
  );
  return (
    <Panel title="生成控长策略（情节点个数，非精确字数）">
      <p className="muted" style={{ fontSize: 12, marginTop: 0 }}>
        AI 单次优质输出约 2000～3000 汉字；理解「写 521 字」但执行不准。用情节点个数控长；禁止一次全书。
      </p>
      <div className="field-grid">
        <label className="field">
          <span>情节点个数</span>
          <input
            className="input"
            type="number"
            min={1}
            max={12}
            value={policy.plotPointCount}
            onChange={(e) =>
              setPolicy((s) => ({ ...s, plotPointCount: Number(e.target.value) || 3 }))
            }
          />
        </label>
        <label className="field">
          <span>汉字下限</span>
          <input
            className="input"
            type="number"
            value={policy.minChars}
            onChange={(e) =>
              setPolicy((s) => ({ ...s, minChars: Number(e.target.value) || 2000 }))
            }
          />
        </label>
        <label className="field">
          <span>汉字上限</span>
          <input
            className="input"
            type="number"
            value={policy.maxChars}
            onChange={(e) =>
              setPolicy((s) => ({ ...s, maxChars: Number(e.target.value) || 3000 }))
            }
          />
        </label>
        <label className="field">
          <span>分段模式</span>
          <Select
            className="select"
            value={policy.chunkMode}
            onChange={(e) =>
              setPolicy((s) => ({
                ...s,
                chunkMode: e.target.value as GenerationPolicy["chunkMode"],
              }))
            }
          >
            <option value="beat_batch">按情节点批次</option>
            <option value="chapter">按章</option>
            <option value="episode">按集</option>
          </Select>
        </label>
        <label className="field">
          <span>窗口策略</span>
          <Select
            className="select"
            value={policy.windowPolicy}
            onChange={(e) =>
              setPolicy((s) => ({
                ...s,
                windowPolicy: e.target.value as GenerationPolicy["windowPolicy"],
              }))
            }
          >
            <option value="one_topic_per_window">一类问题一个窗口（推荐）</option>
            <option value="carry_full_context">摘取前文全量续写</option>
          </Select>
        </label>
        <label className="row" style={{ gap: 6 }}>
          <input
            type="checkbox"
            checked={policy.forbidWholeBook}
            onChange={(e) => setPolicy((s) => ({ ...s, forbidWholeBook: e.target.checked }))}
          />
          <span style={{ fontSize: 12 }}>禁止一次性全书 / 万字整篇</span>
        </label>
      </div>
    </Panel>
  );
}
