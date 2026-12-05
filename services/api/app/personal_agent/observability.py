"""observability functions; one implementation, router reexports the established helper contract."""
from __future__ import annotations
from typing import Any
from sqlalchemy import func
from sqlmodel import Session, select
from ..settings import get_settings
from ..models import AgentRun, Conversation, Job, Message, Project, RunStep, TaskProposal, utcnow

def _aware_dt(dt: Any) -> Any:
    if dt is None:
        return None
    if dt.tzinfo is None:
        from datetime import timezone as _tz

        return dt.replace(tzinfo=_tz.utc)
    return dt

def _title_maps(
    session: Session, project_ids: set[str], conversation_ids: set[str]
) -> tuple[dict[str, str], dict[str, str]]:
    projects: dict[str, str] = {}
    convs: dict[str, str] = {}
    pids = [p for p in project_ids if p]
    cids = [c for c in conversation_ids if c]
    if pids:
        for p in session.exec(select(Project).where(Project.id.in_(pids))):  # type: ignore[attr-defined]
            projects[p.id] = p.title
    if cids:
        for c in session.exec(select(Conversation).where(Conversation.id.in_(cids))):  # type: ignore[attr-defined]
            convs[c.id] = c.title
    return projects, convs

def _run_out(
    session: Session,
    r: AgentRun,
    projects: dict[str, str],
    convs: dict[str, str],
    stuck_minutes: int,
) -> dict[str, Any]:
    from datetime import timedelta

    job = session.exec(select(Job).where(Job.result_ref == r.id)).first()
    started = _aware_dt(r.created_at)
    flagged = any(
        isinstance(g, dict) and g.get("type") == "feishu_watchdog" for g in (r.gate_results or [])
    )
    stale = bool(started and started < utcnow() - timedelta(minutes=stuck_minutes))
    return {
        "runId": r.id,
        "jobId": job.id if job else None,
        "agentId": r.agent_id,
        "label": r.label,
        "status": r.status,
        "projectId": r.project_id,
        "projectTitle": projects.get(r.project_id or ""),
        "conversationId": r.conversation_id,
        "conversationTitle": convs.get(r.conversation_id or ""),
        "progressPct": r.progress_pct,
        "progressStage": r.progress_stage,
        "taskGroupId": r.task_group_id,
        "startedAt": r.created_at,
        "stuck": flagged or stale,
    }

def _sub_out(
    session: Session,
    s: Any,
    projects: dict[str, str],
    convs: dict[str, str],
) -> dict[str, Any]:
    run = session.get(AgentRun, s.run_id) if s.run_id else None
    return {
        "id": s.id,
        "threadKey": s.thread_key,
        "runId": s.run_id,
        "runStatus": run.status if run else None,
        "agentId": s.agent_id,
        "projectId": s.project_id,
        "projectTitle": projects.get(s.project_id or ""),
        "conversationId": s.conversation_id,
        "conversationTitle": convs.get(s.conversation_id or ""),
        "mode": s.mode,
        "status": s.status,
        "createdAt": s.created_at,
    }

def _timer_conversation_id(t: Any) -> str | None:
    tpl = t.payload_template or {}
    return tpl.get("conversation_id") or (tpl.get("delivery") or {}).get("conversation_id")

def _timer_out(t: Any, convs: dict[str, str]) -> dict[str, Any]:
    tpl = t.payload_template or {}
    cid = _timer_conversation_id(t)
    return {
        "id": t.id,
        "name": t.name,
        "cron": t.cron_or_interval,
        "nextRunAt": t.next_run_at,
        "lastRunAt": t.last_run_at,
        "note": tpl.get("note") or tpl.get("prompt") or t.description,
        "jobType": tpl.get("type"),
        "ownerScope": t.owner_scope,
        "conversationId": cid,
        "conversationTitle": convs.get(cid or ""),
    }

def _current_watchdog_steps(session: Session, limit: int, conversation_id: str | None = None):
    from sqlalchemy import func, literal_column
    from ..models import ThreadSubscription

    reason = RunStep.payload["reason"].as_string()
    sub_id = RunStep.payload["subId"].as_string()
    ordinary = func.coalesce(reason, "") != "subscription_unreleased"
    if session.get_bind().dialect.name == "sqlite":
        # Match the partial index predicates literally, including the JSON paths.
        ordinary = literal_column("kind='watchdog' AND coalesce(json_extract(payload,'$.reason'),'') != 'subscription_unreleased'")
        sub_id = literal_column("json_extract(payload,'$.subId')")
    order = RunStep.seq.desc() if conversation_id else RunStep.created_at.desc()
    others = select(RunStep).where(RunStep.kind == "watchdog", ordinary)
    unresolved = select(ThreadSubscription).join(AgentRun, AgentRun.id == ThreadSubscription.run_id).where(
        ThreadSubscription.status == "active", AgentRun.status.in_(["succeeded", "failed", "cancelled", "dead"])
    )
    if conversation_id:
        others = others.where(RunStep.conversation_id == conversation_id)
        unresolved = unresolved.where(ThreadSubscription.conversation_id == conversation_id)
    rows = list(session.exec(others.order_by(order).limit(limit)))
    for sub in session.exec(unresolved):
        last = session.exec(select(RunStep).where(
            RunStep.kind == "watchdog", RunStep.conversation_id == sub.conversation_id,
            RunStep.run_id == sub.run_id, sub_id == sub.id, reason == "subscription_unreleased"
        ).order_by(RunStep.seq.desc()).limit(1)).first()
        if last:
            rows.append(last)
    rows.sort(key=(lambda row: row.seq) if conversation_id else (lambda row: row.created_at), reverse=True)
    return rows[:limit]

def _dedupe_alerts(rows: list[RunStep], convs: dict[str, str], limit: int) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for a in rows:
        payload = a.payload or {}
        key = (str(payload.get("subId") or a.run_id or payload.get("eventId") or a.id), str(payload.get("reason") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "id": a.id,
                "seq": a.seq,
                "payload": payload,
                "runId": a.run_id,
                "conversationId": a.conversation_id,
                "conversationTitle": convs.get(a.conversation_id or ""),
                "createdAt": a.created_at,
            }
        )
        if len(out) >= limit:
            break
    return out

def _stuck_minutes() -> int:
    from ..settings import get_settings

    return max(5, int(get_settings().feishu_watchdog_stuck_minutes or 15))

def _runtime_snapshot(session: Session, conv: Conversation) -> dict[str, Any]:
    from ..models import AgentEvent, ScheduledTask, ThreadSubscription

    pending = list(
        session.exec(
            select(AgentEvent).where(
                AgentEvent.conversation_id == conv.id,
                AgentEvent.status == "pending",
            )
        )
    )
    processing = list(
        session.exec(
            select(AgentEvent).where(
                AgentEvent.conversation_id == conv.id,
                AgentEvent.status == "processing",
            )
        )
    )
    all_runs = list(
        session.exec(
            select(AgentRun)
            .where(AgentRun.conversation_id == conv.id)
            .order_by(AgentRun.created_at.desc())
            .limit(30)
        )
    )
    active_runs = [r for r in all_runs if r.status in {"queued", "running"}]

    subs = list(
        session.exec(
            select(ThreadSubscription).where(
                ThreadSubscription.conversation_id == conv.id,
                ThreadSubscription.status == "active",
            )
        )
    )
    timers = list(
        session.exec(
            select(ScheduledTask).where(
                ScheduledTask.enabled == True,  # noqa: E712
                ScheduledTask.owner_scope == "assistant",
            )
        )
    )
    my_timers = [t for t in timers if _timer_conversation_id(t) == conv.id]
    projects, convs = _title_maps(
        session,
        {r.project_id for r in active_runs if r.project_id} | {s.project_id for s in subs if s.project_id},
        {conv.id},
    )
    stuck_minutes = _stuck_minutes()
    run_jobs = [_run_out(session, r, projects, convs, stuck_minutes) for r in active_runs]

    # 待确认
    waiting_confirm = False
    rows = list(
        session.exec(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .limit(20)
        )
    )
    for m in rows:
        for act in m.actions or []:
            if act.get("type") == "confirm_required":
                waiting_confirm = True
                break
        if waiting_confirm:
            break

    alerts = _current_watchdog_steps(session, 30, conv.id)

    # 投机草稿：提案 actions 带 speculative，或 run.input_json.speculative
    spec_drafts = []
    if conv.project_id:
        props = list(
            session.exec(
                select(TaskProposal).where(
                    TaskProposal.project_id == conv.project_id,
                    TaskProposal.status == "pending",
                )
            )
        )
        for p in props:
            for act in p.actions or []:
                if act.get("speculative") or act.get("artifactId"):
                    spec_drafts.append(
                        {
                            "proposalId": p.id,
                            "message": p.message,
                            "artifactId": act.get("artifactId"),
                            "agentId": act.get("agentId"),
                        }
                    )
        recent = list(
            session.exec(
                select(AgentRun)
                .where(AgentRun.project_id == conv.project_id)
                .order_by(AgentRun.created_at.desc())
                .limit(15)
            )
        )
        for r in recent:
            if (r.input_json or {}).get("speculative"):
                spec_drafts.append(
                    {
                        "runId": r.id,
                        "agentId": r.agent_id,
                        "status": r.status,
                        "artifactIds": r.output_artifact_ids,
                    }
                )

    state = "idle"
    if waiting_confirm:
        state = "waiting_confirm"
    elif processing or active_runs:
        state = "thinking"

    return {
        "conversationId": conv.id,
        "state": state,
        "pending": len(pending),
        "processing": len(processing),
        "activeRuns": run_jobs,
        "subscriptions": [_sub_out(session, s, projects, convs) for s in subs],
        "timers": [_timer_out(t, convs) for t in my_timers],
        "specDrafts": spec_drafts,
        "alerts": _dedupe_alerts(alerts, convs, 10),
        "waitingConfirm": waiting_confirm,
    }

def _backend_overview(session: Session) -> dict[str, Any]:
    """跨会话后台全景：所有活跃 run / 订阅 / 闹钟 / watchdog 告警 / 卡住的收件箱事件。"""
    from ..models import AgentEvent, ScheduledTask, ThreadSubscription

    runs = list(
        session.exec(
            select(AgentRun)
            .where(AgentRun.status.in_(["queued", "running"]))  # type: ignore[attr-defined]
            .order_by(AgentRun.created_at.desc())
            .limit(50)
        )
    )
    subs = list(
        session.exec(
            select(ThreadSubscription)
            .where(ThreadSubscription.status == "active")
            .order_by(ThreadSubscription.created_at.desc())
            .limit(50)
        )
    )
    timers = list(
        session.exec(
            select(ScheduledTask).where(ScheduledTask.enabled == True)  # noqa: E712
        )
    )
    alert_rows = _current_watchdog_steps(session, 80)
    inflight = list(
        session.exec(
            select(AgentEvent)
            .where(AgentEvent.status.in_(["pending", "processing"]))  # type: ignore[attr-defined]
            .order_by(AgentEvent.created_at)
            .limit(50)
        )
    )

    project_ids = {r.project_id for r in runs if r.project_id} | {s.project_id for s in subs if s.project_id}
    conv_ids = (
        {r.conversation_id for r in runs if r.conversation_id}
        | {s.conversation_id for s in subs}
        | {c for c in (_timer_conversation_id(t) for t in timers) if c}
        | {a.conversation_id for a in alert_rows if a.conversation_id}
        | {e.conversation_id for e in inflight if e.conversation_id}
    )
    projects, convs = _title_maps(session, project_ids, conv_ids)
    stuck_minutes = _stuck_minutes()
    now = utcnow()

    return {
        "stuckMinutes": stuck_minutes,
        "activeRuns": [_run_out(session, r, projects, convs, stuck_minutes) for r in runs],
        "subscriptions": [_sub_out(session, s, projects, convs) for s in subs],
        "timers": [_timer_out(t, convs) for t in timers],
        "alerts": _dedupe_alerts(alert_rows, convs, 20),
        "inflightEvents": [
            {
                "id": e.id,
                "source": e.source,
                "status": e.status,
                "conversationId": e.conversation_id,
                "conversationTitle": convs.get(e.conversation_id or ""),
                "createdAt": e.created_at,
                "waitMs": int((now - _aware_dt(e.created_at)).total_seconds() * 1000)
                if e.created_at
                else None,
            }
            for e in inflight
        ],
    }
