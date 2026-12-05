import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Panel, toast } from "@xiezuomanju/ui";
import { api } from "../../api/client";
import type { ApprovalPolicy } from "../../api/types/settings";

export function ApprovalPolicyPanel() {
  const qc = useQueryClient();
  const queryKey = ["approval-policy"];
  const { data, isPending, error } = useQuery({ queryKey, queryFn: () => api.getApprovalPolicy() });
  const [draft, setDraft] = useState<{ mode: ApprovalPolicy["mode"]; minutes: string } | null>(null);
  const mode = draft?.mode ?? data?.mode ?? "manual";
  const minutes = draft?.minutes ?? String(data?.timeoutMinutes ?? 10);
  const delay = Number(minutes);
  const valid = minutes.trim() !== "" && Number.isInteger(delay) && delay >= 1 && delay <= 1440;
  const save = useMutation({
    mutationFn: () => api.patchApprovalPolicy({ mode, timeoutMinutes: mode === "timeout" ? delay : data?.timeoutMinutes ?? 10 }),
    onSuccess: (policy) => { qc.setQueryData(queryKey, policy); setDraft(null); toast.ok("审批方式已保存"); },
    onError: (e: Error) => toast.fail(e.message),
  });
  return (
    <Panel title="Agent 审批方式" style={{ marginTop: 12 }}>
      {error ? <p role="alert">审批设置读取失败：{error.message}</p> : null}
      <div className="row" style={{ gap: 12, flexWrap: "wrap", alignItems: "end" }}>
        <label className="field">
          <span>审批方式</span>
          <select className="input" aria-label="审批方式" value={mode} disabled={isPending || !!error || save.isPending}
            onChange={(e) => setDraft({ mode: e.target.value as ApprovalPolicy["mode"], minutes })}>
            <option value="manual">手动审批</option>
            <option value="veto">仅自动通过授权的否决窗口</option>
            <option value="timeout">超时自动审批</option>
          </select>
        </label>
        {mode === "timeout" ? <label className="field">
          <span>等待时长（分钟）</span>
          <input className="input" aria-label="自动审批等待分钟数" type="number" min={1} max={1440} step={1}
            value={minutes} disabled={save.isPending} onChange={(e) => setDraft({ mode, minutes: e.target.value })} />
          {!valid ? <span role="alert">请输入 1–1440 的整数分钟。</span> : null}
        </label> : null}
        <Button disabled={!data || !!error || save.isPending || (mode === "timeout" && !valid)} onClick={() => save.mutate()}>
          {save.isPending ? "保存中…" : "保存审批方式"}
        </Button>
      </div>
      <p className="muted">适用于当前用户的新确认卡。选择超时自动审批后，等待期间未拒绝的有效提案将自动获批；切回手动会立即停用旧卡的自动审批。</p>
      <p className="muted">否决窗口只适用于已授权的信任等级 3 同事，时长由该同事的窗口设置决定。权限、项目或稿件版本变化时，旧提案会失效并要求重新发起。</p>
      <p className="muted">流水线阶段签阅继续使用阶段自身的确认流程。</p>
    </Panel>
  );
}
