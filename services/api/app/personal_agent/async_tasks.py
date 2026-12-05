"""async_tasks tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
from ..models import AgentRun, Project
from ..seed import DEMO_USER
from .contracts import ToolServices

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "start_async_task":
        from ..task_daemon import create_task_group

        goal = str(args.get("goal") or args.get("instruction") or "")
        title = str(args.get("title") or "") or (goal[:40] if goal else "后台任务组")
        kind = str(args.get("kind") or "multi_agent")
        approval_mode = str(args.get("approval_mode") or args.get("approvalMode") or "auto_pilot")
        max_c = int(args.get("max_concurrency") or args.get("maxConcurrency") or 4)
        tasks = list(args.get("tasks") or [])
        if not tasks:
            # 单任务快捷：复用 run_agent 语义，但走守护组
            agent_id = str(args.get("agent_id") or "")
            instruction = str(args.get("instruction") or goal)
            project = session.get(Project, project_id) if project_id else None
            if not agent_id and instruction:
                detected = services._detect_agent(instruction)
                agent_id = detected[0] if detected else "orch.writing"
            if not project:
                return "start_async_task 需要 project_id 或已有项目，或在 tasks 里带 new_project_title。", detail
            if not agent_id:
                return "请提供 agent_id 或可识别的 instruction / tasks。", detail
            tasks = [
                {
                    "project_id": project.id,
                    "agent_id": agent_id,
                    "instruction": instruction or goal,
                    "label": agent_id,
                    "checkpoint": False,
                }
            ]
            kind = "multi_agent"
        result = create_task_group(
            session,
            user_id=DEMO_USER,
            conversation_id=conv.id,
            title=title,
            goal=goal or title,
            kind=kind,
            approval_mode=approval_mode,
            max_concurrency=max_c,
            tasks=tasks,
        )
        detail.update(result)
        services._log(
            session,
            actor="assistant",
            action="start_async_task",
            summary=f"启动任务组 {result.get('task_group_id')}（{len(result.get('run_ids') or [])} 项）",
            project_id=project_id,
            conversation_id=conv.id,
            detail=result,
        )
        n = len(result.get("run_ids") or [])
        return (
            f"已启动后台任务组「{title}」（{result.get('task_group_id')}，"
            f"{n} 项，mode={approval_mode}）。可用 check_async_task / list_async_tasks 查看进度。",
            detail,
        )

    if name == "check_async_task":
        from ..models import AsyncTaskGroup
        from ..task_daemon import serialize_group

        run_id = str(args.get("run_id") or "").strip()
        group_id = str(args.get("task_group_id") or args.get("taskGroupId") or "").strip()
        if group_id:
            group = session.get(AsyncTaskGroup, group_id)
            if not group:
                return f"找不到任务组 {group_id}。", detail
            snap = serialize_group(session, group)
            detail["group"] = snap
            prog = snap.get("progress") or {}
            return (
                f"任务组「{group.title}」status={group.status} "
                f"progress={prog.get('pct', 0)}% "
                f"running={prog.get('running', 0)} waiting={prog.get('waiting', 0)} "
                f"done={prog.get('done', 0)}/{prog.get('total', 0)}。",
                detail,
            )
        if run_id:
            run = session.get(AgentRun, run_id)
            if not run:
                return f"找不到 run {run_id}。", detail
            detail.update(
                {
                    "run_id": run.id,
                    "agent_id": run.agent_id,
                    "status": run.status,
                    "progress_pct": run.progress_pct,
                    "progress_stage": run.progress_stage,
                    "approval_state": run.approval_state,
                    "artifacts": run.output_artifact_ids,
                    "task_group_id": run.task_group_id,
                }
            )
            return (
                f"{run.agent_id} status={run.status} "
                f"progress={run.progress_pct or 0}% {run.progress_stage or ''} "
                f"approval={run.approval_state}。",
                detail,
            )
        return "请提供 run_id 或 task_group_id。", detail

    if name == "update_async_task":
        from ..agent_inbox import steer_mailbox, submit_event
        from ..queue import request_interrupt

        run_id = str(args.get("run_id") or "").strip()
        message = str(args.get("message") or "").strip()
        strategy = str(args.get("update_strategy") or args.get("updateStrategy") or "enqueue")
        run = session.get(AgentRun, run_id)
        if not run:
            return f"找不到 run {run_id}。", detail
        if not message:
            return "update_async_task 需要 message。", detail
        if run.status not in {"queued", "running", "pending_deps"}:
            return f"run 已结束（{run.status}），无法更新。", detail
        submit_event(
            session,
            conversation_id=steer_mailbox(run_id),
            source="steer",
            payload={"message": message, "strategy": strategy, "from_conversation": conv.id},
        )
        if strategy == "interrupt":
            request_interrupt(run_id)
        detail.update({"run_id": run_id, "strategy": strategy})
        return f"已向 {run.agent_id} {('硬中断重跑' if strategy == 'interrupt' else '追加')}指令。", detail

    if name == "cancel_async_task":
        from ..models import AsyncTaskGroup
        from ..queue import request_cancel
        from ..task_daemon import cancel_group

        run_id = str(args.get("run_id") or "").strip()
        group_id = str(args.get("task_group_id") or args.get("taskGroupId") or "").strip()
        if group_id:
            group = cancel_group(session, group_id)
            if not group:
                return f"找不到任务组 {group_id}。", detail
            detail["task_group_id"] = group_id
            detail['status']=group.status
            return f"已取消任务组「{group.title}」。", detail
        if run_id:
            from .. import run_lease

            run = session.get(AgentRun, run_id)
            if not run:
                return f"找不到 run {run_id}。", detail
            receipt=run_lease.stop(session, run_id)
            if not receipt.get('ok') and receipt.get('reason')!='terminal':
                return '无法确认运行已取消，请核对当前状态。',{**detail,'error':'cancel_run_conflict'}
            detail["run_id"] = run_id
            detail['status']=receipt.get('status')
            return f"已取消 {run.agent_id}（run={run_id}）。", detail
        return "请提供 run_id 或 task_group_id。", detail

    if name == "list_async_tasks":
        from .confirmations.inspections import scoped_groups

        scope = str(args.get("scope") or "conversation")
        cid = None if scope == "global" else conv.id
        groups = scoped_groups(session,conv,cid,limit=20)
        active = [g for g in groups if g.get("status") in {"running", "waiting_approval", "paused"}]
        detail["groups"] = active or groups[:8]
        detail["scope"] = scope
        if not groups:
            return "暂无后台任务组。", detail
        lines = []
        for g in (active or groups)[:8]:
            prog = g.get("progress") or {}
            lines.append(
                f"{g.get('title')} [{g.get('status')}] {prog.get('pct', 0)}% "
                f"({prog.get('done', 0)}/{prog.get('total', 0)})"
            )
        return f"任务组 {len(groups)} 个（活跃 {len(active)}）：" + "；".join(lines), detail


