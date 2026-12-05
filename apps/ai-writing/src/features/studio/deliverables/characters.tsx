/** characters: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type Artifact } from "@xiezuomanju/domain";
import { Fragment, useLayoutEffect, useMemo, useState } from "react";
import { biographyFields, characterProfiles, updateBiographyProfile, type CharacterProfile } from "../characterProfiles";
import { Button, CollapsibleSection, MarkdownDocument, Panel } from "@xiezuomanju/ui";
import { SevenStepCharWorkbench } from "../DeepMethodPanels";
import { CharacterGraphPanel } from "../CharacterGraphPanel";
import { useQueryClient } from "@tanstack/react-query";
import { observeDraftSave, finishDraftSave, clearSavedDraft, readManuscriptDraft, writeManuscriptDraft } from "../manuscriptAccess";
import { api } from "../../../api/client";
import { runAgentFeedback } from "../runAgentFeedback";
import { ArtifactVersionHistory } from "../ArtifactVersionHistory";

export const characterStatus: Record<string, string> = {
  draft: "草稿", candidate: "候选", adopted: "已采纳", rejected: "已驳回", archived: "已归档",
};

export const scalarCharacterFields = [
  ["desire", "欲望"], ["fear", "恐惧"], ["secret", "秘密"], ["role", "功能位"],
] as const;

export function bioAgentFor(format?: string) {
  if (format === "duanju") return "char.mini_bio";
  if (format === "male_long" || format === "female_long") return "char.seven_step";
  if (format === "short_novel" || format === "ip_adapt") return "char.bible_big5";
  return "char.bio_manju";
}

export function CharacterBiblePanel({
  artifacts,
  projectId,
  format,
}: {
  artifacts: Artifact[];
  projectId?: string;
  format?: string;
}) {
  const characterArtifacts = useMemo(() => artifacts.filter((a) => a.type === "character"), [artifacts]);
  const profiles = useMemo(() => characterProfiles(characterArtifacts), [characterArtifacts]);
  const bioAgent = bioAgentFor(format);
  const [active, setActive] = useState(profiles[0]?.key);
  const current = profiles.find((profile) => profile.key === active) ?? profiles[0];
  return (
    <div className="stack">
      <CharacterEditor key={JSON.stringify([projectId, current?.key])}
        {...{ projectId, current, profiles, bioAgent, setActive }} />
      <CollapsibleSection title="七步人物设计（选填）" defaultOpen={false}>
        <SevenStepCharWorkbench projectId={projectId} artifacts={artifacts} />
      </CollapsibleSection>
      <CharacterGraphPanel
        key={projectId}
        projectId={projectId}
        profiles={profiles}
        characterArtifacts={characterArtifacts}
        manuscripts={artifacts.filter((a) => a.type === "manuscript")}
        graphArtifacts={artifacts.filter((a) => a.type === "character_graph")}
      />
    </div>
  );
}

export function CharacterEditor({ projectId, current, profiles, bioAgent, setActive }: {
  projectId?: string; current?: CharacterProfile; profiles: CharacterProfile[];
  bioAgent: string; setActive: (key: string) => void;
}) {
  const qc = useQueryClient();
  const artifact = current?.artifact;
  const bundled = current?.index !== undefined;
  const json = current?.fields ?? {};
  const role = json.role ?? json.function;
  const profileFields = biographyFields.filter(({ key }) => {
    const value = key === "role" ? role : json[key];
    return typeof value === "string" || typeof value === "number";
  });
  const original: Record<string, string> = bundled
    ? Object.fromEntries(profileFields.map(({ key }) => [key, String(key === "role" ? role : json[key])]))
    : {
        desire: String(json.desire ?? ""), fear: String(json.fear ?? ""),
        secret: String(json.secret ?? ""), role: String(role ?? "主角"),
        body: artifact?.bodyMarkdown ?? "",
      };
  type Draft = typeof original;
  const source = "character:" + current?.key;
  const [local, setLocal] = useState<{ fields: Draft; version: number } | null>(() => {
    if (!projectId) return null;
    const saved = readManuscriptDraft(localStorage, projectId, source);
    if (saved?.version === undefined) return null;
    try {
      const fields = JSON.parse(saved.text);
      if (fields && typeof fields === "object" && !Array.isArray(fields) &&
          Object.values(fields).every((value) => typeof value === "string") &&
          (bundled || Object.keys(original).every((key) => typeof fields[key] === "string")))
        return { fields, version: saved.version };
    } catch { /* fall back to the project copy */ }
    return null;
  });
  useLayoutEffect(() => {
    if (!projectId) return;
    return observeDraftSave(projectId, source, reconcile => {
      setLocal(latest => {
        if (!latest) return null;
        const previous = {text: JSON.stringify(latest.fields), version: latest.version};
        const next = reconcile(previous);
        if (next === previous) return latest;
        return next?.version === undefined ? null : {...latest, version:next.version};
      });
    });
  }, [projectId, source]);
  const draft = local?.fields ?? original;
  const changedKeys = Object.keys(original).filter((key) => draft[key] !== undefined && draft[key] !== original[key]);
  const stale = local !== null && artifact?.version !== local.version;
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [bioView, setBioView] = useState<"edit" | "preview">("edit");
  function setField(key: string, value: string) {
    if (!projectId || !artifact) return;
    const fields = { ...draft, [key]: value };
    const version = local?.version ?? artifact.version;
    writeManuscriptDraft(localStorage, projectId, source, {text:JSON.stringify(fields), version});
    setLocal({ fields, version });
    setSaveMsg(null);
  }

  const save = async () => {
    if (!projectId || !artifact || !current || stale) return;
    const version = local?.version ?? artifact.version;
    const edits = Object.fromEntries(changedKeys.map((key) => [key, draft[key]]));
    try {
      setSaving(true);
      const updated = await api.updateArtifact(projectId, artifact.id, bundled ? {
        expectedVersion: version,
        bodyJson: updateBiographyProfile(current, edits),
      } : {
        expectedVersion: version,
        bodyMarkdown: draft.body,
        bodyJson: {
          ...json,
          desire: draft.desire,
          fear: draft.fear,
          secret: draft.secret,
          role: draft.role,
        },
      });
      finishDraftSave(localStorage, projectId, source, {text: JSON.stringify(draft), version}, updated.version);
      qc.setQueryData<Artifact[]>(["artifacts", projectId], old => old?.map(item =>
        item.id === updated.id && item.version <= updated.version ? updated : item));
      void qc.invalidateQueries({queryKey:["artifacts", projectId]});
      void qc.invalidateQueries({queryKey:["artifact-versions", projectId, artifact.id]});
      setSaveMsg("本次提交已保存");
    } catch (e) {
      void qc.invalidateQueries({queryKey:["artifacts", projectId]});
      setSaveMsg("保存失败，本地修改已保留：" + (e instanceof Error ? e.message : String(e)));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <CollapsibleSection
        title="人物档案与关系"
        badge={artifact ? `${profiles.length} 个角色 · 第 ${artifact.version} 版 · ${(characterStatus[artifact.status] ?? "状态待确认")}` : "待生成"}
        storageKey={projectId ? `deliverable-${projectId}-character-files` : undefined}
      >
        <div className="split" style={{ height: "auto", minHeight: 320 }}>
          <Panel
            title="角色列表"
            actions={
              <Button disabled={!projectId}
                onClick={() => projectId && void runAgentFeedback(projectId, bioAgent, { label: bioAgent })}>
                生成小传候选
              </Button>
            }
          >
            {profiles.map((profile) => (
              <button key={profile.key} type="button" className="binder-item"
                data-active={profile.key === current?.key} onClick={() => setActive(profile.key)}>
                <span className="binder-item__check" data-done="true" />
                {profile.name}
              </button>
            ))}
            {!profiles.length && <div className="empty">暂无人设 — 大纲前必须先写小传</div>}
          </Panel>
          <Panel
            title={current ? `${current.name} · 人物小传` : "人物小传"}
            actions={
              <Button variant="primary" disabled={saving || !current || !projectId || stale || (bundled && !changedKeys.length)}
                onClick={() => void save()}>
                保存
              </Button>
            }
          >
            {current && artifact ? (
              <div className="stack">
                {stale && <div role="status">
                  本地修改基于第 {local.version} 版，作品已更新到第 {artifact.version} 版。
                  <details><summary>查看作品当前内容</summary>
                    {bundled ? (
                      <dl>{profileFields.map(({key, label}) => (
                        <Fragment key={key}><dt>{label}</dt><dd>{original[key]}</dd></Fragment>
                      ))}</dl>
                    ) : (
                      <>
                        <MarkdownDocument source={artifact.bodyMarkdown ?? ""} />
                        <p>欲望：{original.desire} · 恐惧：{original.fear} · 秘密：{original.secret} · 功能位：{original.role}</p>
                      </>
                    )}
                  </details>
                  <Button disabled={saving} onClick={() => {
                    if (!projectId) return;
                    clearSavedDraft(localStorage, projectId, source, JSON.stringify(local.fields));
                    setLocal(null);
                    setSaveMsg("已载入作品当前版本");
                  }}>放弃本地修改并载入当前版本</Button>
                </div>}
                <div className="field-grid">
                  {bundled ? profileFields.map((field) => (
                    <label className={"multiline" in field ? "field full" : "field"} key={field.key}>
                      <span>{field.label}</span>
                      {"multiline" in field ? (
                        <textarea className="textarea" rows={3} value={draft[field.key] ?? original[field.key] ?? ""}
                          onChange={(e) => setField(field.key, e.target.value)} />
                      ) : (
                        <input className="input" type={typeof json[field.key] === "number" ? "number" : "text"}
                          value={draft[field.key] ?? original[field.key] ?? ""} onChange={(e) => setField(field.key, e.target.value)} />
                      )}
                    </label>
                  )) : scalarCharacterFields.map(([key, label]) => (
                    <label className="field" key={key}>
                      <span>{label}</span>
                      <input className="input" aria-label={label} value={draft[key]} onChange={(e) => setField(key, e.target.value)} />
                    </label>
                  ))}
                </div>
                {bundled ? (
                  <details>
                    <summary>小传原文与共享设定</summary>
                    <p className="muted">这里保留产物原文，角色档案的字段可在上方编辑。</p>
                    <MarkdownDocument source={artifact.bodyMarkdown ?? ""} />
                  </details>
                ) : (
                  <label className="field full">
                    <span className="row" style={{ justifyContent: "space-between", gap: 6 }}>
                      <span style={{ fontSize: "var(--fs-xs)", color: "var(--ink-muted)", fontWeight: 600 }}>
                        小传正文（含 Big5 / 灵魂三问 / 欲惧秘）
                      </span>
                      <span className="row" style={{ gap: 4 }}>
                        <Button size="sm" variant={bioView === "edit" ? "primary" : "ghost"} onClick={() => setBioView("edit")}>
                          编辑
                        </Button>
                        <Button size="sm" variant={bioView === "preview" ? "primary" : "ghost"} onClick={() => setBioView("preview")}>
                          预览
                        </Button>
                      </span>
                    </span>
                    {bioView === "edit" ? (
                      <textarea className="textarea" rows={10} aria-label="小传正文" value={draft.body}
                        onChange={(e) => setField("body", e.target.value)} />
                    ) : (
                      <div style={{ border: "1px solid var(--border, #e5e5e5)", borderRadius: 8, padding: "8px 10px", maxHeight: 360, overflowY: "auto" }}>
                        <MarkdownDocument source={draft.body ?? ""} />
                      </div>
                    )}
                  </label>
                )}
                {saveMsg && <p className="muted" role="status">{saveMsg}</p>}
              </div>
            ) : (
              <div className="empty">选择或生成角色</div>
            )}
          </Panel>
        </div>
      </CollapsibleSection>
      {bundled && (
        <p className="muted">
          回滚会恢复整份合集，包括其中所有角色。角色字段与合集原文分别保存。版本对比和 Markdown 导出使用合集原文。
        </p>
      )}
      {artifact ? (
        <ArtifactVersionHistory
          projectId={projectId}
          artifactId={artifact.id}
          currentBody={bundled ? artifact.bodyMarkdown : draft.body}
          currentVersion={artifact.version}
          dirty={changedKeys.length > 0}
          storageKey={projectId ? `deliverable-${projectId}-character-version` : undefined}
        />
      ) : null}
    </>
  );
}
