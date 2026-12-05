/** outline: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type Artifact } from "@xiezuomanju/domain";
import { api } from "../../../api/client";
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useEffect, useMemo, useState } from "react";
import { browserDraftStorage } from "../manuscriptAccess";
import { Badge, Button, CollapsibleSection, DiffCompare, Tabs } from "@xiezuomanju/ui";
import { Select } from "@xiezuomanju/ui";

export type OutlineTextEpisode = {
  title: string;
  summary: string;
  beats: string[];
  thrill: string;
  trap: string;
  block: string;
};

export const OUTLINE_LITERAL_PREFIX = "JSON ";

export function outlineLiteral(value: string | string[]): string {
  return OUTLINE_LITERAL_PREFIX + JSON.stringify(value)
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

export function outlineNeedsLiteral(value: string): boolean {
  return value.startsWith(OUTLINE_LITERAL_PREFIX) || /[\r\n\u2028\u2029]/.test(value) || value.trim() !== value;
}

export function outlineStringToken(value: unknown): string {
  const text = outlineField(value);
  return outlineNeedsLiteral(text) ? outlineLiteral(text) : text;
}

export function readOutlineLiteral(text: string): unknown {
  if (!text.startsWith(OUTLINE_LITERAL_PREFIX)) return undefined;
  try {
    return JSON.parse(text.slice(OUTLINE_LITERAL_PREFIX.length));
  } catch {
    return undefined;
  }
}

export function outlineStringValue(text: string): string {
  const value = readOutlineLiteral(text);
  return typeof value === "string" ? value : text;
}

export function parseOutlineText(text: string) {
  const matches = [...text.matchAll(/^第(\d+)集[ \t]*(.*)$/gm)];
  const parsed = new Map<number, OutlineTextEpisode>();
  for (const [index, match] of matches.entries()) {
    const start = match.index ?? 0;
    const end = matches[index + 1]?.index ?? text.length;
    const block = text.slice(start, end).trim();
    const line = (label: string) => {
      const found = block.match(new RegExp(`^${label}[：:][ \t]*(.*)$`, "m"));
      return found?.[1]?.trim() ?? "";
    };
    const episodeNo = Number(match[1]);
    if (parsed.has(episodeNo)) return null;
    const beatText = line("情节点");
    const beatLiteral = readOutlineLiteral(beatText);
    const beats = Array.isArray(beatLiteral) && beatLiteral.every((beat) => typeof beat === "string")
      ? beatLiteral
      : beatText.split(/[、,，]/).map((item) => item.trim()).filter(Boolean);
    parsed.set(episodeNo, {
      title: outlineStringValue(match[2]?.trim() ?? ""),
      summary: outlineStringValue(line("摘要")),
      beats,
      thrill: outlineStringValue(line("爽点")),
      trap: outlineStringValue(line("卡点")),
      block,
    });
  }
  return parsed;
}

export function outlineField(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function outlineEpisodeNo(artifact: Artifact): number {
  const value = artifact.bodyJson?.episodeNo;
  const number = typeof value === "string" && /^\d+$/.test(value.trim()) ? Number(value) : value;
  return typeof number === "number" && Number.isSafeInteger(number) && number > 0 ? number : 0;
}

export function outlineFallbackMarkdown(artifact: Artifact): string | undefined {
  const markdown = artifact.bodyMarkdown;
  return !outlineField(artifact.bodyJson?.summary).trim() && markdown?.trim() ? markdown : undefined;
}

export function composeEpisodeBlock(artifact: Artifact, episodeNo: number): string {
  const body = artifact.bodyJson ?? {};
  const beats = Array.isArray(body.beats) ? body.beats.filter((beat) => typeof beat === "string") : [];
  const beatText = beats.some((beat) => !beat || /[、,，]/.test(beat) || outlineNeedsLiteral(beat))
    ? outlineLiteral(beats)
    : beats.join("、");
  return [
    `第${episodeNo}集 ${outlineStringToken(body.title)}`,
    `摘要：${outlineStringToken(body.summary)}`,
    `情节点：${beatText}`,
    `爽点：${outlineStringToken(body.thrill)}`,
    `卡点：${outlineStringToken(body.trap)}`,
  ].join("\n");
}

export type OutlineTextRow = { artifact: Artifact; episodeNo: number; block: string };

export type OutlineTextDraft = { text: string; rows: OutlineTextRow[] };

export type OutlineStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

export const outlineDraftKey = (projectId: string) => JSON.stringify(["studio-outline", projectId]);

export function restoreOutlineDraft(storage: OutlineStorage, projectId: string): OutlineTextDraft | null {
  try {
    const raw = storage.getItem(outlineDraftKey(projectId));
    if (!raw) return null;
    const draft = JSON.parse(raw);
    if (typeof draft.text !== "string" || !Array.isArray(draft.rows)) return null;
    const valid = draft.rows.every((row: OutlineTextRow) =>
      typeof row.block === "string" && Number.isSafeInteger(row.episodeNo) &&
      row.artifact?.projectId === projectId && typeof row.artifact.id === "string" &&
      Number.isSafeInteger(row.artifact.version));
    return valid ? draft : null;
  } catch { return null; }
}

export function persistOutlineDraft(storage: OutlineStorage, projectId: string, draft: OutlineTextDraft | null, expectedText?: string): boolean {
  try {
    if (expectedText !== undefined && restoreOutlineDraft(storage, projectId)?.text !== expectedText) return false;
    if (draft) storage.setItem(outlineDraftKey(projectId), JSON.stringify(draft));
    else storage.removeItem(outlineDraftKey(projectId));
    return true;
  } catch { return false; }
}

export function ambiguousOutlineEpisodes(rows: OutlineTextRow[]): Set<number> {
  const seen = new Set<number>();
  const ambiguous = new Set<number>();
  for (const { episodeNo } of rows) {
    if (seen.has(episodeNo)) ambiguous.add(episodeNo);
    seen.add(episodeNo);
  }
  return ambiguous;
}

export function outlineDraftText(rows: OutlineTextRow[]): string {
  const ambiguous = ambiguousOutlineEpisodes(rows);
  return rows.filter((row) => !ambiguous.has(row.episodeNo)).map((row) => row.block).join("\n\n");
}

export function OutlineStoredVersion({ row }: { row?: OutlineTextRow }) {
  if (!row) return <pre className="prose-block">请选择集数</pre>;
  const markdown = row.artifact.bodyMarkdown;
  return (
    <div className="stack">
      <div>
        <strong>当前表格字段</strong>
        <pre className="prose-block">{row.block}</pre>
      </div>
      {markdown && markdown !== row.block ? (
        <div>
          <strong>原样存档 Markdown</strong>
          <pre className="prose-block">{markdown}</pre>
        </div>
      ) : null}
    </div>
  );
}

export function createOutlineTextDraft(artifacts: Artifact[]): OutlineTextDraft {
  const rows = artifacts.flatMap((artifact) => {
    const episodeNo = outlineEpisodeNo(artifact);
    return episodeNo ? [{ artifact, episodeNo, block: composeEpisodeBlock(artifact, episodeNo) }] : [];
  });
  return { rows, text: outlineDraftText(rows) };
}

export function outlineTextUpdates(draft: OutlineTextDraft) {
  const parsed = parseOutlineText(draft.text);
  const ambiguous = ambiguousOutlineEpisodes(draft.rows);
  if (!parsed?.size || [...ambiguous].some((episodeNo) => parsed.has(episodeNo))) return null;

  return draft.rows.flatMap(({ artifact, episodeNo, block }) => {
    const episode = parsed.get(episodeNo);
    if (!episode || episode.block === block) return [];
    const body = artifact.bodyJson ?? {};
    const fallbackMarkdown = outlineFallbackMarkdown(artifact);
    return [{
      artifactId: artifact.id,
      episodeNo,
      block: episode.block,
      patch: {
        expectedVersion: artifact.version,
        bodyJson: {
          ...body,
          title: episode.title || body.title,
          ...(episode.summary || (!fallbackMarkdown && body.summary !== undefined)
            ? { summary: episode.summary }
            : {}),
          beats: episode.beats,
          ...(episode.thrill || body.thrill !== undefined ? { thrill: episode.thrill } : {}),
          ...(episode.trap || body.trap !== undefined ? { trap: episode.trap } : {}),
          revisedAt: new Date().toISOString(),
        },
        bodyMarkdown: fallbackMarkdown ?? episode.block,
      },
    }];
  });
}

export function rebaseOutlineTextRow(draft: OutlineTextDraft, latest: OutlineTextRow): OutlineTextDraft {
  return {
    ...draft,
    rows: draft.rows.map((row) => row.artifact.id === latest.artifact.id ? latest : row),
  };
}

export async function saveOutlineTextDraft(
  draft: OutlineTextDraft,
  update: (artifactId: string, patch: Parameters<typeof api.updateArtifact>[2]) => Promise<Artifact>,
) {
  const updates = outlineTextUpdates(draft);
  if (!updates) return null;
  const results = await Promise.allSettled(updates.map(async ({ artifactId, patch }) => update(artifactId, patch)));
  const saved = new Map<string, OutlineTextRow>();
  const conflicts: number[] = [];
  const failed: number[] = [];
  results.forEach((result, index) => {
    const { artifactId, episodeNo, block } = updates[index];
    if (result.status === "fulfilled") {
      saved.set(artifactId, { artifact: result.value, episodeNo, block });
    } else if (result.reason instanceof Error && result.reason.message.includes('"version_conflict"')) {
      conflicts.push(episodeNo);
    } else {
      failed.push(episodeNo);
    }
  });
  return {
    draft: { ...draft, rows: draft.rows.map((row) => saved.get(row.artifact.id) ?? row) },
    saved,
    conflicts,
    failed,
  };
}

export function OutlineDualView({
  artifacts,
  projectId,
}: {
  artifacts: Artifact[];
  projectId?: string;
}) {
  const qc = useQueryClient();
  const [view, setView] = useState("table");
  const sorted = useMemo(
    () => artifacts.filter((a) => a.type === "episode_outline")
      .sort((a, b) => outlineEpisodeNo(a) - outlineEpisodeNo(b)),
    [artifacts],
  );
  const currentDraft = useMemo(() => createOutlineTextDraft(sorted), [sorted]);
  const [local, setLocal] = useState<{ projectId?: string; draft: OutlineTextDraft } | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [diffId, setDiffId] = useState("");
  const localDraft = local?.projectId === projectId ? local?.draft : undefined;
  const draft = localDraft ?? currentDraft;
  const ambiguous = ambiguousOutlineEpisodes(draft.rows);
  const currentRow = currentDraft.rows.find((row) => row.artifact.id === diffId) ?? currentDraft.rows[0];
  const baseline = currentRow && draft.rows.find((row) => row.artifact.id === currentRow.artifact.id);
  const newerVersion = baseline && currentRow.artifact.version > baseline.artifact.version;

  useLayoutEffect(() => {
    if (!projectId) { setLocal(null); return; }
    const restored = restoreOutlineDraft(browserDraftStorage(), projectId);
    setLocal(restored ? {projectId, draft: restored} : null);
  }, [projectId]);

  const editOutline = (next: OutlineTextDraft) => {
    setLocal({projectId, draft: next});
    if (projectId && !persistOutlineDraft(browserDraftStorage(), projectId, next)) {
      setSaveMsg("本地草稿保存失败，请立即保存到项目或复制文本备份");
    }
  };

  useEffect(() => {
    if (!localDraft) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [localDraft]);

  const saveText = async () => {
    if (!projectId || !draft.rows.length) {
      setSaveMsg("无可保存大纲");
      return;
    }
    if (!localDraft || saving) return;
    setSaving(true);
    try {
      const result = await saveOutlineTextDraft(localDraft, (artifactId, patch) =>
        api.updateArtifact(projectId, artifactId, patch),
      );
      if (!result) {
        setSaveMsg("请保留「第 N 集」标题。每个集号须对应一份大纲和一个文字段落。");
        return;
      }
      const { saved, conflicts, failed } = result;
      const savedEpisodes = [...saved.values()].map((row) => row.episodeNo);
      const episodes = (numbers: number[]) => numbers.map((n) => `第 ${n} 集`).join("、");
      const messages = [
        saved.size ? `已逐集回写 ${saved.size} 集大纲（${episodes(savedEpisodes)}）` : "",
        conflicts.length ? `${episodes(conflicts)}存档已更新，草稿已保留，请打开对照差异` : "",
        failed.length ? `${episodes(failed)}保存失败，草稿已保留` : "",
      ].filter(Boolean);
      setSaveMsg(messages.join("。") || "没有需要保存的修改");
      const queryKey = ["artifacts", projectId];
      if (saved.size) {
        qc.setQueryData<Artifact[]>(queryKey, (rows) => rows?.map((row) => {
          const updated = saved.get(row.id)?.artifact;
          return updated && updated.version > row.version ? updated : row;
        }));
      }
      const fullySaved = !conflicts.length && !failed.length &&
        result.draft.text.trim() === outlineDraftText(result.draft.rows);
      setLocal((previous) => {
        if (previous !== local) return previous;
        const next = fullySaved ? null : result.draft;
        persistOutlineDraft(browserDraftStorage(), projectId, next, localDraft.text);
        return next ? {projectId, draft: next} : null;
      });
      if (messages.length) await qc.invalidateQueries({ queryKey });
    } catch (e) {
      setSaveMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <CollapsibleSection
      title="分集大纲 · 双视图"
      badge={`${sorted.length} 集`}
      storageKey={projectId ? `deliverable-${projectId}-outline-view` : undefined}
    >
      <Tabs
        tabs={[
          { id: "table", label: "表格（爽点/卡点）" },
          { id: "text", label: "文字版校正" },
          { id: "diff", label: "对照差异" },
        ]}
        value={view}
        onChange={setView}
      />
      {view === "table" && (
        <table className="table">
          <thead>
            <tr>
              <th>集</th>
              <th>分集内容</th>
              <th>爽点</th>
              <th>卡点（笑点/危机）</th>
              <th>付费点</th>
              <th>情绪峰</th>
              <th>钩子</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((a) => {
              const b = a.bodyJson ?? {};
              return (
                <tr key={a.id}>
                  <td>{outlineEpisodeNo(a) || "—"}</td>
                  <td>{outlineField(b.summary) || a.bodyMarkdown || "—"}</td>
                  <td>{outlineField(b.thrill) || "—"}</td>
                  <td>{outlineField(b.trap) || "—"}</td>
                  <td>
                    {outlineField(b.paywallPoint) || outlineField(b.paywallHint) || (
                      <span className="muted">未标</span>
                    )}
                  </td>
                  <td>
                    {typeof b.emotionPeak === "number" ? (
                      <Badge tone={b.emotionPeak >= 6 ? "ok" : b.emotionPeak <= -3 ? "fail" : "warn"}>
                        {b.emotionPeak}
                      </Badge>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                  <td>
                    <Badge tone={b.hookAtEnd === true ? "ok" : "warn"}>
                      {b.hookAtEnd === true ? "有" : b.hookAtEnd === false ? "无" : "未标"}
                    </Badge>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {view === "text" && (
        <div className="stack">
          {ambiguous.size ? (
            <p className="muted">同一集有多份大纲时，可在表格和对照中查看各份存档。文字版只保存集号唯一的大纲。</p>
          ) : null}
          {draft.text.includes(`：${OUTLINE_LITERAL_PREFIX}`) || draft.text.includes(`集 ${OUTLINE_LITERAL_PREFIX}`) ? (
            <p className="muted">部分字段用 JSON 显示，以保留换行和标点。编辑这些字段时请保留引号和转义。</p>
          ) : null}
          <textarea
            className="textarea"
            rows={18}
            value={draft.text}
            disabled={saving}
            onChange={(e) => editOutline({ ...draft, text: e.target.value })}
          />
          {currentDraft.rows.map(({ artifact, episodeNo }) => {
            const markdown = outlineFallbackMarkdown(artifact);
            return markdown ? (
              <details key={artifact.id}>
                <summary>第 {episodeNo} 集原稿 Markdown（单独保留）</summary>
                <pre className="prose-block">{markdown}</pre>
              </details>
            ) : null;
          })}
          <div className="row">
            <Button variant="primary" disabled={!projectId || saving || !localDraft} onClick={() => void saveText()}>
              保存文字版
            </Button>
            {saveMsg ? <span className="muted" role="status">{saveMsg}</span> : null}
          </div>
        </div>
      )}
      {view === "diff" && (
        <div className="stack">
          <div className="row" style={{ alignItems: "center", gap: 8 }}>
            <label className="field" style={{ minWidth: 180 }}>
              <span style={{ fontSize: "var(--fs-xs)", color: "var(--ink-muted)" }}>
                逐集定位
              </span>
              <Select
                className="select"
                value={currentRow?.artifact.id ?? ""}
                onChange={(e) => setDiffId(e.target.value)}
              >
                {currentDraft.rows.map(({ artifact, episodeNo }) => (
                  <option key={artifact.id} value={artifact.id}>
                    第{episodeNo}集 {outlineField(artifact.bodyJson?.title)}
                  </option>
                ))}
              </Select>
            </label>
            <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
              表格侧（当前存档）↔ 文字版草稿，按集全文对照。
            </span>
          </div>
          <DiffCompare
            leftTitle={currentRow ? `当前存档 · 第 ${currentRow.artifact.version} 版` : "当前存档"}
            rightTitle="文字版（当前草稿）"
            left={<OutlineStoredVersion row={currentRow} />}
            right={<pre className="prose-block">{currentRow
              ? parseOutlineText(draft.text)?.get(currentRow.episodeNo)?.block ?? "（未找到唯一对应的文字版草稿）"
              : "请选择集数"}</pre>}
          />
          {newerVersion && (
            <div className="row">
              <span className="muted">存档已更新。请对照并合并修改后，再以当前版本继续编辑。</span>
              <Button
                disabled={saving}
                onClick={() => {
                  editOutline(rebaseOutlineTextRow(draft, currentRow));
                  setView("text");
                }}
              >
                以第 {currentRow.artifact.version} 版继续编辑
              </Button>
            </div>
          )}
        </div>
      )}
      <p className="muted" style={{ marginTop: 8 }}>
        课程要点：表格生产 → 转文字校正 → 改正文必须同步改纲。集尾钩子供参考，每集能否使用由作者决定。
      </p>
    </CollapsibleSection>
  );
}
