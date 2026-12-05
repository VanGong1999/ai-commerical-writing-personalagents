/** Card identity and durable execution state; approval alone is not completion. */
import type { ApprovalPolicy } from "../../api/types/settings.ts";
type Action = Record<string, unknown>;
export function parseApprovalEdit(draft: string): Record<string,unknown> {
  const parsed: unknown=JSON.parse(draft);
  if (!parsed || typeof parsed!=="object" || Array.isArray(parsed)) throw new Error("请输入合法的 JSON 参数对象。");
  return parsed as Record<string,unknown>;
}
export function markApprovalPendingRead<T extends {id:string}>(messages:T[], messageId:string) {
  return messages.map(message=>message.id===messageId ? {...message,approvalNeedsRead:true} : message);
}
export function approvalRequest(approve: boolean, editedArgs: Record<string, unknown> | undefined, messageId: string | undefined) {
  if (!messageId) throw new Error("确认卡缺少消息标识，请刷新后重试。");
  return { approve, editedArgs, messageId };
}

export function approvalToast(result: Record<string, unknown> | undefined, approve: boolean) {
  if (!result) return "会话已切换，请在原会话核对结果";
  if (result.status === "completed" && result.executed === true) return result.continuationFailed ? "操作已完成，后续回复未完成" : "操作已完成";
  if (result.status === "rejected") return "已拒绝";
  if (result.status === "uncertain") return "执行结果待核对，请勿重复发起";
  if (result.status === "failed" || result.status === "denied" || result.status === "stale") return "操作未完成，请查看确认卡结果";
  if (result.error === "conversation_busy") return "会话正在处理，请稍后核对结果";
  // The independently versioned pipeline stage gate retains its own response.
  return approve ? "已提交审批，请核对结果" : "已提交拒绝";
}

export function approvalNotice(actions: Action[], currentPolicy?: Pick<ApprovalPolicy,"mode"|"grantId">) {
  const action = actions.find(a => String(a.type).startsWith("confirm_"));
  if (!action) return null;
  const labels: Record<string,string> = {
    confirm_completed:"操作已完成",confirm_failed:"操作未完成",confirm_denied:"当前授权拒绝执行",
    confirm_stale:"提案已失效，请重新发起",confirm_uncertain:"执行结果待核对，请勿重复发起",
    confirm_rejected:"已拒绝",confirm_executing:"正在执行；中断后请先核对结果",
    confirm_expired:"历史确认记录，当前不能执行",
  };
  if (action.type === "confirm_required") {
    if (action.tool === "pipeline_stage_ack") return {label:"等待阶段签阅",text:""};
    const proof = action.confirmation as Action | undefined;
    if (!proof) return {label:"旧确认卡缺少当前合同，请重新发起",text:""};
    if (currentPolicy && ["timeout","veto"].includes(String(proof.decisionMode)) &&
        (currentPolicy.grantId !== (proof.approvalGrant as Action | undefined)?.grantId || currentPolicy.mode !== proof.decisionMode)) {
      return {label:"自动审批已停用，等待手动处理",text:"原自动审批设置已更改，这张卡不会按旧计时器执行。"};
    }
    if (proof.decisionMode === "timeout") return {label:`${proof.timeoutMinutes} 分钟后自动审批有效提案`,text:"等待期间可拒绝；执行前会复查当前权限和版本。"};
    if (proof.decisionMode === "veto") return {label:`否决窗口 ${proof.vetoWindowMinutes} 分钟`,text:"到期时仅放行仍有效且获准的提案。"};
    return {label:"等待手动审批",text:""};
  }
  const receipt = action.receipt as Action | undefined;
  return labels[String(action.type)] ? {label:labels[String(action.type)],text:String(receipt?.text || "")} : null;
}
