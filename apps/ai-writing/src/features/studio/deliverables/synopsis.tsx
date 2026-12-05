/** synopsis: canonical Studio implementation, public exports in ../deliverables.tsx. */
import { type ProjectFormat } from "@xiezuomanju/domain";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../../../api/client";
import { Badge, Button, Panel } from "@xiezuomanju/ui";

export type SynopsisParts = {
  identity: string;
  conflict: string;
  turn: string;
  finger: string;
  /** 13.md 导语五要素：力量悬殊（IP 轨） */
  powerGap?: string;
};

export const DEFAULT_SYNOPSIS_PARTS: SynopsisParts = {
  identity: "",
  conflict: "",
  turn: "",
  finger: "",
  powerGap: "",
};

export function composeSynopsis(parts: SynopsisParts) {
  const identity = parts.identity.trim();
  const conflict = parts.conflict.trim();
  const turn = parts.turn.trim();
  const finger = parts.finger.trim();
  const powerGap = (parts.powerGap ?? "").trim();
  if (!identity && !conflict && !turn && !finger && !powerGap) return "";
  const base = `${identity || "（身份）"}，面对${conflict || "（矛盾）"}，因${turn || "（转折）"}，靠${finger || "（金手指）"}破局。`;
  return powerGap ? `${base}力量悬殊：${powerGap}` : base;
}

export function loadSynopsisParts(projectId?: string): SynopsisParts {
  if (!projectId) return DEFAULT_SYNOPSIS_PARTS;
  try {
    const raw = localStorage.getItem(`synopsis-parts:${projectId}`);
    if (!raw) return DEFAULT_SYNOPSIS_PARTS;
    return { ...DEFAULT_SYNOPSIS_PARTS, ...(JSON.parse(raw) as SynopsisParts) };
  } catch {
    return DEFAULT_SYNOPSIS_PARTS;
  }
}

export function SynopsisPanel({
  value,
  onChange,
  projectId,
  format,
}: {
  value: string;
  onChange: (v: string) => void;
  projectId?: string;
  format?: ProjectFormat;
}) {
  const [parts, setParts] = useState<SynopsisParts>(() => loadSynopsisParts(projectId));
  const [persistMsg, setPersistMsg] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const setPart = (key: keyof SynopsisParts, v: string) => {
    const next = { ...parts, [key]: v };
    setParts(next);
    onChange(composeSynopsis(next));
    if (projectId) {
      try { localStorage.setItem(`synopsis-parts:${projectId}`, JSON.stringify(next)); } catch { /* storage unavailable */ }
    }
  };

  const persist = async () => {
    if (!projectId) {
      setPersistMsg("缺少项目，已仅写入本地");
      return;
    }
    try {
      localStorage.setItem(`synopsis-parts:${projectId}`, JSON.stringify(parts));
      localStorage.setItem(`synopsis:${projectId}`, value);
      await api.patchProject(projectId, {
        coverMeta: {
          logline: value.trim(),
        },
      });
      void queryClient.invalidateQueries({queryKey: ["project", projectId]});
      setPersistMsg("梗概已保存到作品，四要素已保存在此设备");
    } catch (e) {
      setPersistMsg(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <Panel
      title="一句话梗概"
      actions={
        <div className="row" style={{ gap: 8 }}>
          <Badge>
            {format === "ip_adapt"
              ? "四要素 + 双方实力差距"
              : "身份 + 矛盾 + 转折 + 金手指"}
          </Badge>
          <Button variant="primary" disabled={!projectId && !value} onClick={() => void persist()}>
            保存
          </Button>
        </div>
      }
    >
      <p className="muted" style={{ marginTop: 0 }}>
        可直接写梗概，也可选填下方要素来组合一句话：什么人 · 什么冲突/契约 · 转折契机 · 靠什么能力破局
        {format === "ip_adapt" ? "；IP 导语另加力量悬殊" : ""}
        。四要素保存在此设备，梗概可同步到当前作品。
      </p>
      <textarea
        className="textarea"
        rows={4}
        value={value}
        onChange={(e) => {

          onChange(e.target.value);
        }}
        style={{ fontFamily: "var(--font-display)", fontSize: 15, lineHeight: 1.6 }}
      />
      <div className="field-grid" style={{ marginTop: 12 }}>
        <div className="field">
          <label>身份</label>
          <input
            className="input"
            value={parts.identity}
            onChange={(e) => setPart("identity", e.target.value)}
            placeholder="例：重生回高考前夜的落魄子弟"
          />
        </div>
        <div className="field">
          <label>核心矛盾</label>
          <input
            className="input"
            value={parts.conflict}
            onChange={(e) => setPart("conflict", e.target.value)}
            placeholder="例：三年内阻止家族破产"
          />
        </div>
        <div className="field">
          <label>转折契机</label>
          <input
            className="input"
            value={parts.turn}
            onChange={(e) => setPart("turn", e.target.value)}
            placeholder="例：命运回放系统觉醒"
          />
        </div>
        <div className="field">
          <label>金手指</label>
          <input
            className="input"
            value={parts.finger}
            onChange={(e) => setPart("finger", e.target.value)}
            placeholder="例：可见十年后关键节点"
          />
        </div>
        {format === "ip_adapt" ? (
          <div className="field">
            <label>双方实力差距（选填）</label>
            <input
              className="input"
              value={parts.powerGap ?? ""}
              onChange={(e) => setPart("powerGap", e.target.value)}
              placeholder="例：宗门碾压凡人"
            />
          </div>
        ) : null}
      </div>
      {persistMsg ? (
        <p className="muted" style={{ fontSize: 12, marginBottom: 0 }}>
          {persistMsg}
        </p>
      ) : null}
    </Panel>
  );
}
