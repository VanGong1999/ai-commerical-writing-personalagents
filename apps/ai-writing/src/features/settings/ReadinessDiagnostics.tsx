import { useQuery } from "@tanstack/react-query";
import { Button, Panel } from "@xiezuomanju/ui";

type DiagnosticCheck = { status: string; message: string };
type ReadinessReport = {
  status: "ready" | "not_ready";
  checks: Record<string, DiagnosticCheck>;
  capabilities: { localEditing: boolean; qualityChecks: boolean };
  checkedAt: string;
};

const CHECK_LABELS: Record<string, string> = {
  database: "数据连接", schema: "稿件存储", gateEngine: "质量检查", model: "AI 服务", worker: "任务执行器",
};
const STATUS_LABELS: Record<string, string> = {
  ready: "可用", unavailable: "不可用", configured: "已配置 · 连接未实测",
  missing: "未配置", unknown: "未确认", observed_recently: "近期有执行心跳",
};

async function loadDiagnostics(): Promise<ReadinessReport> {
  const base = (import.meta.env.VITE_API_BASE as string) || "";
  const response = await fetch(`${base}/api/v1/diagnostics/readiness`).catch(() => {
    throw new Error("无法连接本机 API 服务，请检查服务是否启动后重试。");
  });
  // 503 carries the actionable readiness report. Other failures are transport,
  // authentication, or unsupported API errors rather than component status.
  if (!response.ok && response.status !== 503) throw new Error("无法读取诊断，请检查本机 API 服务是否启动及访问设置。");
  const report = await response.json() as ReadinessReport;
  if (!report.checks || !report.capabilities || !["ready", "not_ready"].includes(report.status)) {
    throw new Error("服务未返回有效诊断，请确认 API 已升级。");
  }
  return report;
}

export function ReadinessDiagnostics() {
  const diagnostics = useQuery({ queryKey: ["readiness-diagnostics"], queryFn: loadDiagnostics, retry: false });
  return (
    <Panel title="运行诊断">
      <div className="stack">
        <p className="muted">检查稿件保存、质量检查和 AI 配置。此检查不会发送稿件或产生模型用量。</p>
        <div><Button variant="default" disabled={diagnostics.isFetching} onClick={() => void diagnostics.refetch()}>
          {diagnostics.isFetching ? "检查中…" : "重新检查"}
        </Button></div>
        {diagnostics.error && <p role="alert">{diagnostics.error.message}</p>}
        {diagnostics.data && !diagnostics.error && <>
          <p role="status">
            {diagnostics.data.capabilities.localEditing
              ? "手动编辑与保存可用。AI 服务配置与执行情况请分别查看下方。"
              : "稿件存储尚未就绪，请先修复下方数据问题后再保存。"}
          </p>
          <div className="stack">
            {Object.entries(CHECK_LABELS).map(([key, label]) => {
              const check = diagnostics.data.checks[key];
              return <div key={key}>
                <strong>{label}：{STATUS_LABELS[check?.status] || "未确认"}</strong>
                <div className="muted">{check?.message || "本次检查未取得结果。"}</div>
              </div>;
            })}
          </div>
          <p className="muted">已配置不代表供应商连接通过；任务心跳不代表执行器有空闲容量。AI 请求的实际结果仍以任务状态为准。</p>
          <small className="muted">检查时间：{new Date(diagnostics.data.checkedAt).toLocaleString("zh-CN")}</small>
        </>}
      </div>
    </Panel>
  );
}
