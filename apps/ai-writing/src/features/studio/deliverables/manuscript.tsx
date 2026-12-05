/** manuscript: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type Artifact, type ProjectFormat, type StoryAnchor } from "@xiezuomanju/domain";
import { useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { firstManuscriptKey, reconcileFirstManuscript, clearSavedDraft, manuscriptSourceId, readManuscriptDraft, writeManuscriptDraft } from "../manuscriptAccess";
import { loadWordTarget, persistWordTarget, type WordTarget } from "../wordTarget";
import { downloadExport, englishOf, type ExportFormat } from "../exportUtils";
import { api } from "../../../api/client";
import { runAgentFeedback } from "../runAgentFeedback";
import { Badge, Button, CollapsibleSection, ProgressBar, toast } from "@xiezuomanju/ui";
import { registerDraftTarget, textHash } from "../../references/draftTargets";
import { applySelectionEdit, type ContextRef } from "../../references/selection";
import { bodyUnitNo } from "../pendingUnits";
import { SelectionActions } from "../../references/SelectionActions";
import { ManuscriptAnnotatedView } from "../ManuscriptAnnotatedView";
import { DialogueTripleWorkbench } from "../DeepMethodPanels";
import { CowritePanel } from "../../cowrite/CowritePanel";
import { ArtifactVersionHistory } from "../ArtifactVersionHistory";
import { ArtifactEvalPanel } from "../../eval/ArtifactEvalPanel";
import { BestOfNPanel } from "../BestOfNPanel";

export function ManuscriptStudio({
  artifacts,
  projectId,
  activeId,
  format = "manju",
}: {
  artifacts: Artifact[];
  projectId?: string;
  activeId?: string;
  format?: ProjectFormat;
}) {
  const qc = useQueryClient();
  // duanju 场级正文落库为 `scene`，其余格式为 `manuscript`。
  const list = artifacts.filter((a) =>
    format === "duanju" ? a.type === "scene" : a.type === "manuscript",
  );
  const effectiveId = activeId ?? list[0]?.id;
  const cur = list.find((m) => m.id === effectiveId) ?? list[0];
  const isScene = format === "duanju";
  const isScript = format === "manju" || format === "duanju" || format === "ip_adapt";
  const body = cur?.bodyJson as
    | {
        episodeNo: number;
        wordCount: number;
        queueStatus: string;
        anchors?: StoryAnchor[];
        gates?: unknown;
        scene_header?: string;
        script_body?: string;
      }
    | undefined;
  /** 场级正文（duanju）正文在 script_body；小说/漫剧正文在 bodyMarkdown。 */
  const bodyText = (m: typeof cur) =>
    m?.type === "scene"
      ? ((m.bodyJson as { script_body?: string } | undefined)?.script_body ?? "")
      : (m?.bodyMarkdown ?? "");
  const [draft, setDraft] = useState(bodyText(cur));
  const liveDraft = useRef(draft);
  liveDraft.current = draft;
  const sourceId = manuscriptSourceId(projectId, cur?.id);
  const liveSourceId = useRef<string | null>(sourceId);
  liveSourceId.current = sourceId;
  useEffect(() => {
    liveSourceId.current = sourceId;
    return () => { liveSourceId.current = null; };
  }, [sourceId]);
  const loadedDraft = useRef({id:cur?.id,text:bodyText(cur)});
  const draftBaseVersion = useRef<number | undefined>(cur?.version);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [cowriteSeed, setCowriteSeed] = useState("");
  const [selectionRange, setSelectionRange] = useState<{start:number;end:number} | null>(null);
  const [cowriteBase, setCowriteBase] = useState<{sourceId:string;text:string} | null>(null);
  const [cowriteSeedKey, setCowriteSeedKey] = useState(0);
  const [selRange, setSelRange] = useState<{ start: number; end: number } | null>(null);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [view, setView] = useState<"edit" | "annotate" | "en">("edit");
  const [editing, setEditing] = useState(false);
  const [englishDraft, setEnglishDraft] = useState("");
  const [translating, setTranslating] = useState(false);
  const [enMsg, setEnMsg] = useState<string | null>(null);
  const [wordTarget, setWordTarget] = useState<WordTarget>(() =>
    loadWordTarget(projectId, format),
  );

  const wordCount = draft.replace(/\s/g, "").length;
  const inRange = wordCount >= wordTarget.min && wordCount <= wordTarget.max;

  const outlineLatest = useMemo(() => {
    const ts = artifacts
      .filter((a) => a.type === "episode_outline")
      .map((a) => new Date(a.updatedAt).getTime());
    return ts.length ? Math.max(...ts) : 0;
  }, [artifacts]);
  // 仅当用户对正文有未保存改动时提示“改正文须同步改纲”，
  // 避免“正文生成时间必然晚于大纲”造成的误报。
  const needsOutlineSync =
    outlineLatest > 0 &&
    Boolean(cur) &&
    draft.trim() !== bodyText(cur).trim();

  useEffect(() => {
    if (loadedDraft.current.id === cur?.id && liveDraft.current !== loadedDraft.current.text) {
      if (bodyText(cur) !== liveDraft.current) setSaveMsg("来源已更新，未覆盖本地编辑；保存时会检查版本");
      loadedDraft.current = {id:cur?.id,text:bodyText(cur)};
      return;
    }
    loadedDraft.current = {id:cur?.id,text:bodyText(cur)};
    const restored = projectId ? readManuscriptDraft(localStorage, projectId, sourceId) : null;
    draftBaseVersion.current = restored ? restored.version : cur?.version;
    setDraft(restored?.text ?? bodyText(cur));
    setEnglishDraft(cur ? englishOf(cur) : "");
    setCowriteSeed(bodyText(cur));
    setSelRange(null);
    setSelectionRange(null);
    setCowriteBase({sourceId,text:bodyText(cur)});
    setSaveMsg(null);
    setEnMsg(null);
    setEditing(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, cur?.id, cur?.updatedAt]);

  useEffect(() => {
    setWordTarget(loadWordTarget(projectId, format));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, format]);

  const applyWordTarget = (next: WordTarget) => {
    setWordTarget(next);
    persistWordTarget(projectId, next);
  };

  const editDraft = (text: string) => {
    liveDraft.current = text;
    setDraft(text);
    if (projectId) writeManuscriptDraft(localStorage, projectId, sourceId, {text, version:draftBaseVersion.current});
  };

  const saving = useRef(false);
  const createKey = firstManuscriptKey(projectId, sourceId);
  const creating = useIsMutating({mutationKey:createKey, exact:true}) > 0;
  const createPending = () => {
    if (qc.isMutating({mutationKey:createKey, exact:true}) > 0) return true;
    // The cache can receive the created artifact before React replaces the empty editor.
    return !cur && Boolean(qc.getQueryData<Artifact[]>(["artifacts", projectId])
      ?.some(a => a.type === (isScene ? "scene" : "manuscript")));
  };
  const createFirst = useMutation({
    mutationKey: createKey,
    mutationFn: async ({project, temporarySource, submitted, input}: {
      project:string; temporarySource:string; submitted:string; input:Parameters<typeof api.createArtifact>[1];
    }) => {
      const created = await api.createArtifact(project, input);
      const queryKey = ["artifacts", project];
      await qc.cancelQueries({queryKey, exact:true});
      reconcileFirstManuscript(localStorage, project, temporarySource, submitted, created.id, created.version);
      qc.setQueryData<Artifact[]>(queryKey, old => [created, ...(old ?? []).filter(a => a.id !== created.id)]);
      return created;
    },
  });
  const save = async () => {
    if (!projectId || saving.current || createPending() || (!cur && !draft.trim())) return null;
    saving.current = true;
    const wordCount = draft.replace(/\s/g, "").length;
    try {
      const unit = isScript ? {episodeNo: 1} : {chapterNo: 1};
      const patch = isScene
        ? { bodyJson: { ...(cur ? body : {...unit, scene_header: "1-1"}), script_body: draft, wordCount } }
        : { bodyJson: { ...(cur ? body : unit), wordCount, format: isScript ? "manju_script" : "novel_chapter", wordTarget }, bodyMarkdown: draft };
      const updated = cur
        ? await api.updateArtifact(projectId, cur.id, {...patch, expectedVersion:draftBaseVersion.current})
        : await createFirst.mutateAsync({project:projectId, temporarySource:sourceId, submitted:draft, input:{
            ...patch, type: isScene ? "scene" : "manuscript", status: "draft",
            title: isScene ? "场 1-1" : isScript ? "第1集" : "第1章",
          }});
      if (cur) clearSavedDraft(localStorage, projectId, sourceId, draft);
      if (liveSourceId.current !== sourceId) {
        void qc.invalidateQueries({queryKey:["artifacts",projectId]});
        return null;
      }
      draftBaseVersion.current = updated.version;
      if (liveDraft.current !== draft) {
        writeManuscriptDraft(localStorage, projectId, updated.id, {text:liveDraft.current, version:updated.version});
      }
      if (cur) qc.setQueryData<Artifact[]>(["artifacts",projectId], old => old?.map(a => a.id === updated.id ? updated : a));
      await qc.invalidateQueries({queryKey:["artifacts",projectId]});
      await qc.invalidateQueries({queryKey:["artifact-versions",projectId,updated.id]});
      setSaveMsg("已保存");
      return updated;
    } catch (e) {
      setSaveMsg(e instanceof Error ? e.message : String(e));
      return null;
    } finally {
      saving.current = false;
    }
  };

  const storyboard = async () => {
    if (!projectId || !draft.trim()) return;
    await runAgentFeedback(projectId, "prose.storyboard", {
      label: "prose.storyboard",
      inputJson: { text: draft },
    });
    toast.ok("已入队分镜化（去小说化），结果写进产物列表");
  };

  const adopt = async () => {
    if (!projectId || !cur) return;
    try {
      const target = draft === bodyText(cur) ? cur : await save();
      if (!target) return;
      await api.adoptArtifact(projectId, cur.id, "strong", target.version);
      await qc.invalidateQueries({ queryKey: ["artifacts", projectId] });
      setSaveMsg("本集已采纳，可计入交稿包");
    } catch (e) {
      setSaveMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const rewriteSelection = () => {
    const el = textareaRef.current;
    if (!el || el.selectionStart === el.selectionEnd) {
      toast.info("先在正文里选中要改写的一段");
      return;
    }
    const start = el.selectionStart;
    const end = el.selectionEnd;
    setSelRange({ start, end });
    setCowriteBase({sourceId,text:draft});
    setCowriteSeed(draft.slice(start, end));
    setCowriteSeedKey((k) => k + 1);
  };

  useEffect(() => {
    return registerDraftTarget(sourceId, async (ref: ContextRef, next: string, insert: boolean) => {
      if (saving.current || createPending() || ref.projectId !== projectId) throw new Error("原稿正在保存或项目已切换");
      if (cur?.version !== draftBaseVersion.current || (ref.version !== undefined && ref.version !== draftBaseVersion.current)) throw new Error("来源版本已变化，请重新引用");
      const baseline = liveDraft.current;
      if (ref.contentHash && await textHash(baseline) !== ref.contentHash) throw new Error("原稿已修改，请比较差异后重新引用");
      if (saving.current || createPending() || liveSourceId.current !== ref.sourceId || liveDraft.current !== baseline) throw new Error("原稿已修改或切换，请重新引用");
      const replacement = insert ? `${ref.quote}\n${next}` : next;
      const updated = applySelectionEdit(sourceId,baseline,ref,replacement);
      editDraft(updated);
      setSelectionRange(null);
      setEditing(true);
    });
  }, [sourceId,projectId,cur?.version]);

  const applyCowrite = (next: string) => {
    if (saving.current || createPending() || !cowriteBase || cowriteBase.sourceId !== sourceId || cowriteBase.text !== draft) {
      toast.info("原稿已修改或切换，请重新选中段落后改写");
      return;
    }
    editDraft(selRange ? applySelectionEdit(sourceId,draft,{kind:cur ? "artifact" : "draft",sourceId,start:selRange.start,end:selRange.end,quote:cowriteBase.text.slice(selRange.start,selRange.end),draftText:cowriteBase.text},next) : next);
    setSelRange(null);
    setCowriteBase(null);
  };

  const translateToEnglish = async () => {
    if (!projectId || !cur) return;
    if (!draft.trim()) {
      toast.info("先写正文再翻译");
      return;
    }
    setTranslating(true);
    setEnMsg(null);
    try {
      const saved = await save();
      if (!saved) { setEnMsg("原稿保存失败，未开始翻译"); return; }
      const updated = await api.translateArtifact(projectId, cur.id, { text: draft, expectedVersion:saved.version });
      setEnglishDraft(englishOf(updated));
      setView("en");
      await qc.invalidateQueries({ queryKey: ["artifacts", projectId] });
      toast.ok("翻译完成：原文与译文都已保存");
    } catch (e) {
      setEnMsg(e instanceof Error ? e.message : "翻译失败");
      toast.fail("翻译失败，请稍后重试");
    } finally {
      setTranslating(false);
    }
  };

  const saveEnglish = async () => {
    if (!projectId || !cur) return;
    try {
      await api.updateArtifact(projectId, cur.id, {
        expectedVersion:cur.version,
        bodyJson: {
          ...((cur.bodyJson as Record<string, unknown> | null) ?? {}),
          english: englishDraft,
          englishAt: new Date().toISOString(),
        },
      });
      await qc.invalidateQueries({ queryKey: ["artifacts", projectId] });
      setEnMsg("译文已保存");
    } catch (e) {
      setEnMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const copyEnglish = async () => {
    try {
      await navigator.clipboard.writeText(englishDraft);
      toast.ok("译文已复制");
    } catch {
      toast.fail("复制失败");
    }
  };

  const exportCurrent = async (fmt: ExportFormat) => {
    if (!projectId) {
      toast.info("缺少项目，无法导出");
      return;
    }
    const name = cur?.title ?? `${curUnitLabel}正文`;
    const sections = [
      { heading: `${titleLabel} · ${curUnitLabel} ${cur?.title ?? ""}`, body: draft },
    ];
    const en = englishDraft.trim();
    if (en) {
      sections.push({ heading: `English · ${curUnitLabel} ${cur?.title ?? ""}`, body: en });
    }
    try {
      const filename = await downloadExport(projectId, name, sections, fmt);
      toast.ok(`已导出 ${filename}`);
    } catch (e) {
      toast.fail(e instanceof Error ? e.message : "导出失败");
    }
  };

  const unitWord = isScript ? "集" : "章";
  const curUnitLabel = isScene
    ? (body?.scene_header ? `场 ${body.scene_header}` : (cur?.title || "场"))
    : `第${cur ? bodyUnitNo(cur) || "?" : 1}${unitWord}`;
  const titleLabel = isScene ? "分场正文" : isScript ? "分集正文" : "分章正文";
  const formatHint = isScene
    ? "场三件套格式：场头「场号|场景|内外|天时」+ 环境·动作·对白；每场信息 / 推进 / 变化三件事都要落地，不写机位配乐。"
    : isScript
      ? "剧本格式：场 X-Y 场头 + △ 动作 + 角色台词 + OS 内心 / VO 旁白 + 结尾卡点；每集 800–1200 字、场景 ≤3。"
      : "小说章节格式（番茄/晋江）：分段叙述、主视角推进、章末留读者预知；每章约 2000–3000 字。";
  const placeholder = isScene
    ? "场头示例：1|客厅|内|日\n\n△ 环境一句话带过\n角色名：（态度）台词\n\n【三件套】信息 / 推进 / 变化"
    : isScript
      ? "第1集：标题\n场1-1：场景【时间：日】【内外：外】【地点：…】【人物：…】\n△动作描写\n角色名：（神态）台词\nVO（居中，标红）：旁白\n【结尾卡点：危机降临，……】"
      : "第1章：标题\n\n（主视角：所见→五感→思考→金手指问题→行动）\n\n……\n\n章末留一句读者预知：他还没意识到，接下来会发生什么。";

  return (
    <div className="stack">
      {needsOutlineSync ? (
        <div className="help-callout help-callout--warn" style={{ margin: 0 }}>
          <div className="help-callout__title">正文已改，请同步改纲</div>
          <div className="help-callout__body">
            如果修改涉及情节或集尾，请同步核对大纲。
          </div>
        </div>
      ) : null}
      <CollapsibleSection
        title={titleLabel}
        badge={`${list.length} ${isScene ? "场" : unitWord}`}
        summary={cur ? `${curUnitLabel} · ${wordCount}/${wordTarget.target} 字` : "暂无正文"}
        storageKey={projectId ? `deliverable-${projectId}-manuscript` : undefined}
        actions={
          <div className="row" style={{ gap: 6 }}>
            <Button size="sm" variant={view === "edit" ? "primary" : "ghost"} onClick={() => setView("edit")}>
              编辑
            </Button>
            <Button size="sm" variant={view === "annotate" ? "primary" : "ghost"} onClick={() => setView("annotate")}>
              标注
            </Button>
            <Button size="sm" variant={view === "en" ? "primary" : "ghost"} onClick={() => setView("en")}>
              英文
            </Button>
          </div>
        }
      >
        <div className="stack">
          <div className="muted" style={{ fontSize: "var(--fs-xs)", lineHeight: 1.6 }}>
            {formatHint}
          </div>
          <div className="field-grid">
            <label className="field">
              <span>目标字数</span>
              <input
                className="input"
                type="number"
                value={wordTarget.target}
                onChange={(e) => applyWordTarget({ ...wordTarget, target: Number(e.target.value) || 0 })}
              />
            </label>
            <label className="field">
              <span>最少</span>
              <input
                className="input"
                type="number"
                value={wordTarget.min}
                onChange={(e) => applyWordTarget({ ...wordTarget, min: Number(e.target.value) || 0 })}
              />
            </label>
            <label className="field">
              <span>最多</span>
              <input
                className="input"
                type="number"
                value={wordTarget.max}
                onChange={(e) => applyWordTarget({ ...wordTarget, max: Number(e.target.value) || 0 })}
              />
            </label>
          </div>
          {view === "edit" ? (
            <>
              <textarea ref={textareaRef} className="textarea manuscript-editor" rows={24} value={draft}
                readOnly={creating || (Boolean(cur) && !editing)} onChange={e => {if (createPending()) return; editDraft(e.target.value);setSelectionRange(null);}}
                onSelect={e => setSelectionRange({start:e.currentTarget.selectionStart,end:e.currentTarget.selectionEnd})}
                placeholder={placeholder} aria-label="正文，支持选中文本引用给助手"
                style={{minHeight:460,fontFamily:"var(--font-display)",lineHeight:1.8}} />
              <SelectionActions source={{kind:cur && draft === bodyText(cur) ? "artifact" : "draft",sourceId,projectId,version:draftBaseVersion.current,title:cur?.title}} text={draft} range={selectionRange} />
              <Button size="sm" variant="ghost" onClick={() => setEditing(v => !v)}>{editing ? "完成编辑" : "编辑正文"}</Button>
            </>
          ) : view === "annotate" ? (
            <ManuscriptAnnotatedView
              text={draft}
              format={format}
              anchors={body?.anchors ?? []}
              artifactId={cur?.id}
              projectId={projectId}
              artifactVersion={cur?.version}
              referenceSource={{kind:cur && draft === bodyText(cur) ? "artifact" : "draft",sourceId,projectId,version:draftBaseVersion.current,title:cur?.title}}
            />
          ) : (
            <div className="stack">
              <textarea
                className="textarea"
                rows={20}
                value={englishDraft}
                onChange={(e) => setEnglishDraft(e.target.value)}
                placeholder="点击「译成英语」生成译文；译文可手动修改，保存后写入本集产物。"
                style={{ minHeight: 420, fontFamily: "var(--font-display)", lineHeight: 1.8 }}
              />
              <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
                <Button
                  size="sm"
                  variant="primary"
                  disabled={!projectId || !cur || !englishDraft.trim()}
                  onClick={() => void saveEnglish()}
                >
                  保存译文
                </Button>
                <Button size="sm" disabled={!englishDraft.trim()} onClick={() => void copyEnglish()}>
                  复制译文
                </Button>
                <Button
                  size="sm"
                  disabled={!draft.trim() || translating}
                  onClick={() => void translateToEnglish()}
                >
                  {translating ? "翻译中…" : "重新翻译"}
                </Button>
                {enMsg ? <span className="muted">{enMsg}</span> : null}
              </div>
            </div>
          )}
          <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
            <Badge tone={!cur ? "default" : inRange ? "ok" : "warn"}>
              {`${wordCount} 字`}
              {cur && !inRange
                ? wordCount < wordTarget.min
                  ? ` · 不足 ${wordTarget.min}`
                  : ` · 超 ${wordTarget.max}`
                : ""}
            </Badge>
            <ProgressBar
              value={Math.min(100, Math.round((wordCount / Math.max(1, wordTarget.target)) * 100))}
              style={{ flex: 1, minWidth: 80 }}
            />
            <Button variant="primary" disabled={creating || !projectId || (!cur && !draft.trim())} onClick={() => void save()}>
              保存
            </Button>
            <Button
              disabled={!projectId || !cur || !draft.trim() || translating}
              onClick={() => void translateToEnglish()}
            >
              {translating ? "翻译中…" : "译成英语"}
            </Button>
            <Button
              disabled={!projectId || !cur || cur?.status === "adopted"}
              onClick={() => void adopt()}
            >
              {cur?.status === "adopted" ? "已采纳" : "采纳本集"}
            </Button>
            {format === "manju" && (
              <Button disabled={!draft.trim()} onClick={() => void storyboard()}>
                分镜化（去小说化）
              </Button>
            )}
            <Button
              variant="ghost"
              size="sm"
              disabled={!draft.trim()}
              onClick={rewriteSelection}
            >
              改写选中
            </Button>
            {saveMsg ? <span className="muted">{saveMsg}</span> : null}
          </div>
          <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
            <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
              导出本集（正文自动去掉 #、* 等 Markdown 符号）：
            </span>
            <Button size="sm" variant="ghost" disabled={!draft.trim()} onClick={() => void exportCurrent("txt")}>
              TXT
            </Button>
            <Button size="sm" variant="ghost" disabled={!draft.trim()} onClick={() => void exportCurrent("docx")}>
              DOCX
            </Button>
            <Button size="sm" variant="ghost" disabled={!draft.trim()} onClick={() => void exportCurrent("pdf")}>
              PDF
            </Button>
          </div>
        </div>
      </CollapsibleSection>
      {isScript && <DialogueTripleWorkbench projectId={projectId} artifacts={artifacts} />}
      {cur ? (
        <CollapsibleSection
          title="共写 / 定向改写本集"
          summary="选中一段续写、润色、去 AI 味，或按卡点/爽点/20拍定向改"
          storageKey={projectId ? `deliverable-${projectId}-manuscript-cowrite` : undefined}
          defaultOpen={false}
        >
          <CowritePanel
            key={`${cur.id}-${cowriteSeedKey}`}
            projectId={projectId}
            initialText={cowriteSeed || draft}
            compact
            onReplace={applyCowrite}
          />
        </CollapsibleSection>
      ) : null}
      {cur ? (
        <ArtifactVersionHistory
          projectId={projectId}
          artifactId={cur.id}
          currentBody={bodyText(cur)}
          currentVersion={cur.version}
          dirty={draft !== bodyText(cur) || englishDraft !== englishOf(cur)}
          format={format}
          storageKey={projectId ? `deliverable-${projectId}-manuscript-version` : undefined}
        />
      ) : null}
      {cur ? (
        <ArtifactEvalPanel
          artifactId={cur.id}
          projectId={projectId}
          format={format}
          artifactType={cur.type}
          text={draft || bodyText(cur)}
        />
      ) : null}
      {cur ? (
        <BestOfNPanel projectId={projectId} artifactId={cur.id} format={format} />
      ) : null}
    </div>
  );
}
