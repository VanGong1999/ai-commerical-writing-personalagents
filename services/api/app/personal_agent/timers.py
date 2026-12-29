"""Personal timers share the scheduler clock, conversation binding and approval policy."""
from datetime import timedelta, timezone
import json
import re

from sqlalchemy import delete, update
from sqlmodel import select

from ..models import ScheduledTask, new_id, utcnow
from ..project_lifecycle import guard_project_write
from ..scheduling import SCHEDULE_TIMEZONE, initial_run_at, matches_schedule_time, validate_schedule_job_type

FOLLOW_UP = "assistant.follow_up"


def matches_conversation(task, conv):
    tpl = task.payload_template
    if (not conv or task.owner_scope != "assistant" or task.bot_id or task.trigger_type != "schedule"
            or not isinstance(tpl, dict) or tpl.get("conversation_id") != conv.id
            or tpl.get("project_id", conv.project_id) != conv.project_id
            or tpl.get("owner_id", conv.user_id) != conv.user_id):
        return False
    if conv.source != "feishu":
        return not tpl.get("delivery")
    chat = conv.external_chat_id
    return bool(chat and not chat.startswith("archived:") and tpl.get("delivery") == {
        "channel": "feishu", "chat_id": chat, "conversation_id": conv.id,
    })


def _next(spec, now):
    due = initial_run_at(spec, now)
    if not due or due <= now:
        raise ValueError("时间必须在未来，请核对日期和时区")
    return due


def _once(when, now):
    if not when.startswith("+"):
        return "once:" + when
    match = re.fullmatch(r"\+(\d+(?:\.\d+)?)([mhd]?)", when)
    if not match:
        raise ValueError("相对时间请用 +30m、+2h 或 +1d")
    minutes = float(match[1]) * {"": 1, "m": 1, "h": 60, "d": 1440}[match[2]]
    if minutes < 1:
        raise ValueError("相对时间至少一分钟")
    return "once:" + (now + timedelta(minutes=minutes)).isoformat()


def _local(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(SCHEDULE_TIMEZONE).isoformat(timespec="seconds")


def _summary(task):
    return {"task_id": task.id, "name": task.name[:100], "cron": task.cron_or_interval,
            "job_type": task.payload_template.get("type"), "enabled": task.enabled,
            "next_run": _local(task.next_run_at) if task.enabled else None,
            "last_run": _local(task.last_run_at)}


def list_schedules(session, conv, offset=0):
    query = select(ScheduledTask).where(
        ScheduledTask.owner_scope == "assistant",
        ScheduledTask.payload_template["conversation_id"].as_string() == conv.id,
    ).order_by(ScheduledTask.enabled.desc(), ScheduledTask.id)
    tasks = session.exec(query.offset(offset).limit(21)).all()
    return {"schedules": [_summary(t) for t in tasks[:20] if matches_conversation(t, conv)],
            "next_offset": offset + 20 if len(tasks) > 20 else None}


def _manage(session, conv, args, now):
    task = session.get(ScheduledTask, args.get("task_id"), populate_existing=True)
    if not task or not matches_conversation(task, conv):
        raise ValueError("当前会话没有此任务，请重新查询")
    action = args.get("action")
    condition = (ScheduledTask.id == task.id, ScheduledTask.owner_scope == task.owner_scope,
                 ScheduledTask.enabled == task.enabled,
                 matches_schedule_time(session, ScheduledTask.last_run_at, task.last_run_at),
                 matches_schedule_time(session, ScheduledTask.next_run_at, task.next_run_at),
                 ScheduledTask.cron_or_interval == task.cron_or_interval,
                 ScheduledTask.payload_template == task.payload_template)
    changes = {}
    if action == "pause":
        changes.update(enabled=False)
    elif action == "resume":
        if task.enabled:
            raise ValueError("任务已经启用")
        changes.update(enabled=True, next_run_at=_next(task.cron_or_interval, now))
    elif action == "reschedule":
        spec = str(args.get("cron") or "").strip()
        changes.update(cron_or_interval=spec, next_run_at=_next(spec, now))
    elif action != "cancel":
        raise ValueError("未知操作")
    if changes:
        statement = update(ScheduledTask).values(**changes)
    else:
        statement = delete(ScheduledTask)
    result = session.execute(statement.where(*condition).execution_options(synchronize_session="fetch"))
    if result.rowcount != 1:
        session.rollback()
        raise ValueError("任务状态已变，请重新查询")
    session.commit()
    return {**(_summary(task) if changes else {"task_id": args["task_id"]}), "action": action}


async def execute(name, args, session, conv, *, project_id, detail, services):
    if name == "list_schedules":
        page = list_schedules(session, conv, max(0, int(args.get("offset", 0))))
        return json.dumps(page, ensure_ascii=False), {**detail, **page}
    now = utcnow()
    guard_project_write(session, conv.project_id)
    try:
        if name == "manage_schedule":
            receipt = _manage(session, conv, args, now)
        else:
            once = name == "follow_up"
            spec = (_once(str(args.get("when") or "").strip(), now) if once
                    else str(args.get("cron") or "").strip())
            due = _next(spec, now)
            try:
                kind = FOLLOW_UP if once else validate_schedule_job_type(args.get("job_type", FOLLOW_UP))
            except ValueError as exc:
                return str(exc), {**detail, "error": "unsupported_job_type", "message": str(exc)}
            note = str(args.get("note") or args.get("name") or "").strip()
            if not note or len(note) > 2000:
                raise ValueError("提醒内容需为 1 到 2000 字")
            payload = {"type": kind, "conversation_id": conv.id, "project_id": conv.project_id,
                       "owner_id": conv.user_id, "note": note}
            if conv.source == "feishu":
                payload["delivery"] = {"channel": "feishu", "chat_id": conv.external_chat_id,
                                       "conversation_id": conv.id}
            task = ScheduledTask(id=("followup-" if once else "assistant-") + new_id(),
                                 name=f"跟进：{note[:40]}" if once else str(args.get("name") or note)[:100],
                                 cron_or_interval=spec, next_run_at=due, enabled=True,
                                 owner_scope="assistant", description=note, payload_template=payload)
            if not matches_conversation(task, conv):
                raise ValueError("原会话已失效")
            session.add(task)
            session.commit()
            receipt = {**_summary(task), "delivery": payload.get("delivery"), "note": note,
                       "when": _local(due)}
    except (ValueError, OverflowError) as exc:
        return f"定时任务无效：{exc}", {**detail, "error": "invalid_schedule", "message": str(exc)}
    services._log(session, actor="assistant", action=name, summary=f"定时任务 {receipt.get('action','创建')} {receipt['task_id']}",
                  conversation_id=conv.id, detail=receipt)
    return "定时任务已处理 " + json.dumps(receipt, ensure_ascii=False), {**detail, **receipt}
