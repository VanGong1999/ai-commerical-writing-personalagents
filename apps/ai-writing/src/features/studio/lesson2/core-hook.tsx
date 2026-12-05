/** core-hook: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */
import type { Artifact } from "@xiezuomanju/domain";
import { CORE_HOOK_CATEGORY_LABELS, CORE_HOOK_KIND_HINTS, CORE_HOOK_SIZE_LABELS, type CoreHookCategory, type CoreHookFullBody, type CoreHookKind, type CoreHookSize } from "@xiezuomanju/domain";
import { usePersistedState } from "../usePersistedState";
import { Button, CollapsibleSection } from "@xiezuomanju/ui";
import { runAgentFeedback } from "../runAgentFeedback";
import { Select } from "@xiezuomanju/ui";
import { listEdit } from './list-edit';

/* ═══════════════ 5. 核心梗详情（vs 情节卡） ═══════════════ */

export function CoreHookDetailWorkbench({
  projectId,
  artifacts,
}: {
  projectId?: string;
  artifacts?: Artifact[];
}) {
  const adopted = artifacts?.find((a) => a.type === "core_hook" && a.status === "adopted");
  const seedHook: CoreHookFullBody = (() => {
    const j = adopted?.bodyJson as Partial<CoreHookFullBody> | undefined;
    return {
      kind: "core_hook",
      size: "unit",
      titleHook: j?.titleHook ?? adopted?.title ?? "",
      coreHook: j?.coreHook ?? "",
      emotionChain: j?.emotionChain ?? [],
      tags: j?.tags ?? [],
      motivation: j?.motivation ?? "",
      crisis: j?.crisis ?? "",
      openingStructure: j?.openingStructure ?? "",
      openingBeats: j?.openingBeats ?? [],
      abstractions: j?.abstractions ?? [],
      conflicts: j?.conflicts ?? [],
      favorited: false,
      riskFlags: j?.riskFlags ?? [],
      plotCardSteps: [],
      category: j?.category,
    };
  })();
  const [hook, setHook] = usePersistedState<CoreHookFullBody>(
    projectId,
    "core-hook-full",
    seedHook,
  );

  return (
    <CollapsibleSection
      title="核心梗详情（梗 vs 情节卡 · 情绪链条 · 大小层级）"
      storageKey={projectId ? `nines2-${projectId}-hook` : undefined}
      actions={
        <Button
          variant="primary"
          disabled={!projectId}
          onClick={() =>
            projectId &&
            void runAgentFeedback(projectId, "topic.core_hook_batch", {
              label: "核心梗批量（含类型/情绪链）",
              inputJson: {
                count: 10,
                category: hook.category,
                kind: hook.kind,
                seed: hook.coreHook,
              },
            })
          }
        >
          批量生成候选
        </Button>
      }
    >
      <div className="field-grid">
        <label className="field">
          <span>类型判定</span>
          <Select
            className="select"
            value={hook.kind}
            onChange={(e) => setHook((s) => ({ ...s, kind: e.target.value as CoreHookKind }))}
          >
            <option value="core_hook">核心梗</option>
            <option value="plot_card">情节卡</option>
          </Select>
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span className="muted" style={{ fontSize: 12 }}>
            {CORE_HOOK_KIND_HINTS[hook.kind]}
          </span>
        </label>
        <label className="field">
          <span>分类</span>
          <Select
            className="select"
            value={hook.category ?? ""}
            onChange={(e) =>
              setHook((s) => ({
                ...s,
                category: (e.target.value || undefined) as CoreHookCategory | undefined,
              }))
            }
          >
            <option value="">未选</option>
            {(Object.keys(CORE_HOOK_CATEGORY_LABELS) as CoreHookCategory[]).map((k) => (
              <option key={k} value={k}>
                {CORE_HOOK_CATEGORY_LABELS[k]}
              </option>
            ))}
          </Select>
        </label>
        <label className="field">
          <span>大小层级</span>
          <Select
            className="select"
            value={hook.size}
            onChange={(e) => setHook((s) => ({ ...s, size: e.target.value as CoreHookSize }))}
          >
            {(Object.keys(CORE_HOOK_SIZE_LABELS) as CoreHookSize[]).map((k) => (
              <option key={k} value={k}>
                {CORE_HOOK_SIZE_LABELS[k]}
              </option>
            ))}
          </Select>
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>标题钩</span>
          <input
            className="input"
            value={hook.titleHook}
            onChange={(e) => setHook((s) => ({ ...s, titleHook: e.target.value }))}
          />
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>核心梗（情绪过程，不锁步骤/人物/场景）</span>
          <textarea
            className="textarea"
            rows={3}
            value={hook.coreHook}
            onChange={(e) => setHook((s) => ({ ...s, coreHook: e.target.value }))}
          />
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>情绪链条（格式：侧|标签|强度，一行一个；侧=hurt/hurter/shared/reader）</span>
          <textarea
            className="textarea"
            rows={4}
            value={hook.emotionChain
              .map((n) => `${n.side}|${n.label}|${n.intensity ?? ""}`)
              .join("\n")}
            onChange={(e) => {
              const emotionChain = e.target.value
                .split("\n")
                .map((l) => l.trim())
                .filter(Boolean)
                .map((l) => {
                  const [sideRaw, label = "", intensityRaw = ""] = l.split("|");
                  const side = (["hurt", "hurter", "shared", "reader"].includes(sideRaw)
                    ? sideRaw
                    : "shared") as CoreHookFullBody["emotionChain"][number]["side"];
                  return {
                    side,
                    label: label || sideRaw,
                    intensity: intensityRaw ? Number(intensityRaw) : undefined,
                  };
                });
              setHook((s) => ({ ...s, emotionChain }));
            }}
            placeholder={"hurt|受挫|-4\nhurt|期待|-2\nhurter|幡然醒悟|3"}
          />
        </label>
        <label className="field" style={{ gridColumn: "1 / -1" }}>
          <span>抽象化（具体→通用，格式：客栈→公共空间）</span>
          <textarea
            className="textarea"
            rows={2}
            value={hook.abstractions.map((a) => `${a.concrete}→${a.abstract}`).join("\n")}
            onChange={(e) => {
              const abstractions = e.target.value
                .split("\n")
                .map((l) => l.trim())
                .filter(Boolean)
                .map((l) => {
                  const [concrete = "", abstract = ""] = l.split(/→|->/);
                  return { concrete: concrete.trim(), abstract: abstract.trim() };
                });
              setHook((s) => ({ ...s, abstractions }));
            }}
          />
        </label>
        {hook.kind === "plot_card" && (
          <label className="field" style={{ gridColumn: "1 / -1" }}>
            <span>情节卡固定步骤（换行）</span>
            <textarea
              className="textarea"
              rows={3}
              value={hook.plotCardSteps.join("\n")}
              onChange={(e) =>
                setHook((s) => ({ ...s, plotCardSteps: listEdit(e.target.value, /\n/) }))
              }
            />
          </label>
        )}
      </div>
    </CollapsibleSection>
  );
}
