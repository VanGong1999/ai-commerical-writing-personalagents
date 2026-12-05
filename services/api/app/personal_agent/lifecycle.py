"""lifecycle tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
from datetime import datetime
from typing import Any
from sqlmodel import select
from ..scheduling import initial_run_at, validate_schedule
from ..models import AgentRun, Job, new_id, utcnow
from .contracts import ToolServices


def halt_pipeline(session,conv,args):
    """Stop through the existing lease lifecycle, preserving its cancellation fence."""
    from .. import run_lease
    from ..task_daemon import cancel_group
    detail={'tool':'halt_pipeline'}
    run_id=args.get('run_id');group_id=args.get('task_group_id')
    if not run_id and not group_id:
        return '未指定要拉停的运行或任务组；请提供明确目标。',{**detail,'error':'halt_target_required','halt':False}
    if run_id:
        receipt=run_lease.stop(session,run_id)
        if not receipt.get('ok') and receipt.get('reason')!='terminal':
            return '未能确认目标已停止，请核对当前运行状态。',{**detail,'error':'halt_run_not_stopped','halt':False}
        detail.update(run_id=run_id,status=receipt.get('status'),alreadyTerminal=receipt.get('reason')=='terminal')
    if group_id:
        group=cancel_group(session,group_id)
        if not group:return '未找到任务组。',{**detail,'error':'halt_group_not_found','halt':False}
        detail.update(task_group_id=group.id,groupStatus=group.status)
    detail.update(halt=True,reason=str(args.get('reason')or''))
    return '目标已停止或已处于终态，请核对结果后决定下一步。',detail

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "follow_up":
        from datetime import datetime, timezone
        from ..models import ScheduledTask

        when = str(args.get("when") or "").strip()
        note = str(args.get("note") or "跟进").strip()
        if not when:
            return "需要 when（ISO 时间或相对如 +2h / +30m）。", detail
        # 相对时间 → ISO
        now = datetime.now(timezone.utc)
        due_iso = when
        if when.startswith("+"):
            amount = when[1:]
            minutes = 0
            if amount.endswith("h"):
                minutes = int(float(amount[:-1]) * 60)
            elif amount.endswith("m"):
                minutes = int(float(amount[:-1]))
            elif amount.endswith("d"):
                minutes = int(float(amount[:-1]) * 1440)
            else:
                minutes = int(float(amount))
            from datetime import timedelta

            due_iso = (now + timedelta(minutes=max(1, minutes))).isoformat()
        try:
            cron = validate_schedule(f"once:{due_iso}")
        except ValueError as exc:
            detail.update({"error": "invalid_schedule", "message": str(exc)})
            return f"跟进时间无效：{exc}", detail
        payload: dict[str, Any] = {
            "type": "assistant.follow_up",
            "conversation_id": conv.id,
            "note": note,
        }
        if conv.source == "feishu" and conv.external_chat_id:
            payload["delivery"] = {
                "channel": "feishu",
                "chat_id": conv.external_chat_id,
                "conversation_id": conv.id,
            }
        task = ScheduledTask(
            id=f"followup-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{new_id()[:6]}",
            name=f"跟进：{note[:40]}",
            cron_or_interval=cron,
            enabled=True,
            owner_scope="assistant",
            description=note,
            payload_template=payload,
            next_run_at=initial_run_at(cron, utcnow()),
        )
        session.add(task)
        session.commit()
        detail.update({"task_id": task.id, "when": due_iso, "note": note})
        return f"已设置跟进闹钟：{due_iso}（{note}）。", detail

    if name == "agent_status":
        run_id = str(args.get("run_id") or "").strip()
        if run_id:
            run = session.get(AgentRun, run_id)
            if not run:
                return f"找不到 run {run_id}。", detail
            job = session.exec(select(Job).where(Job.result_ref == run_id)).first()
            detail.update(
                {
                    "run_id": run.id,
                    "agent_id": run.agent_id,
                    "status": run.status,
                    "job_id": job.id if job else None,
                    "job_status": job.status if job else None,
                    "artifacts": run.output_artifact_ids,
                }
            )
            return (
                f"{run.agent_id} status={run.status}"
                + (f" job={job.status}" if job else "")
                + f"（产物 {len(run.output_artifact_ids or [])}）",
                detail,
            )
        runs = list(
            session.exec(
                select(AgentRun)
                .where(AgentRun.conversation_id == conv.id)
                .order_by(AgentRun.created_at.desc())
                .limit(8)
            )
        )
        active = [r for r in runs if r.status in {"queued", "running"}]
        from .confirmations.inspections import may_inspect
        runs=[r for r in runs if may_inspect(session,conv,run_id=r.id)]
        active=[r for r in active if r in runs]
        detail["runs"] = [
            {"run_id": r.id, "agent_id": r.agent_id, "status": r.status} for r in runs
        ]
        if not runs:
            return "本会话暂无子任务。", detail
        lines = [f"{r.agent_id}={r.status} ({r.id[:8]}…)" for r in runs]
        prefix = f"活跃 {len(active)} / 最近 {len(runs)}：" if active else f"最近 {len(runs)}："
        return prefix + "；".join(lines), detail

    if name in {"agent_ps", "stop_agent", "agent_pause", "agent_resume", "agent_inspect"}:
        return services._lifecycle_tool(name, args, session, conv)

    if name == "steer_agent":
        from ..agent_inbox import steer_mailbox, submit_event
        from ..thread_router import release_subscription

        run_id = str(args.get("run_id") or "").strip()
        message = str(args.get("message") or "").strip()
        release = bool(args.get("release"))
        run = session.get(AgentRun, run_id)
        if not run:
            return f"找不到 run {run_id}。", detail
        if release:
            from ..models import ThreadSubscription

            subs = list(
                session.exec(
                    select(ThreadSubscription).where(
                        ThreadSubscription.run_id == run_id,
                        ThreadSubscription.status == "active",
                    )
                )
            )
            for s in subs:
                release_subscription(session, s.id)
            detail.update({"run_id": run_id, "released": True, "count": len(subs)})
            return f"已取消对 run={run_id} 的订阅，交回总编。", detail
        if not message:
            return "steer_agent 需要 message，或设 release=true。", detail
        if run.status not in {"queued", "running"}:
            return f"run 已结束（{run.status}），无法直通；可 run_agent 续跑。", detail
        submit_event(
            session,
            conversation_id=steer_mailbox(run_id),
            source="steer",
            payload={"message": message, "from_conversation": conv.id},
        )
        detail.update({"run_id": run_id, "steered": True})
        return f"已向 {run.agent_id} 追加指令。", detail


