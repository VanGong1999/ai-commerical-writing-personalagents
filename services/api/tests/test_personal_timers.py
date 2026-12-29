import asyncio
from datetime import timedelta

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import Conversation, ScheduledTask, AgentEvent, utcnow
from app.routers.personal_agent import _execute_supervisor_tool
from app.seed import DEMO_USER


@pytest.fixture
def timers(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "timers.db"))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        conv = Conversation(user_id=DEMO_USER, source="feishu", external_chat_id="chat-A")
        session.add(conv)
        session.commit()
        yield session, conv
    engine.dispose()


def call(session, conv, tool, **args):
    return asyncio.run(_execute_supervisor_tool(tool, args, session, conv))[1]


@pytest.mark.parametrize("when", ["+bad", "+0m", "+-3h", "2001-02-03T05:00:00", "+1e30h"])
def test_bad_alarm_does_not_create_task(timers, when):
    session, conv = timers
    assert call(session, conv, "follow_up", when=when, note="检查")["error"] == "invalid_schedule"
    assert not session.exec(select(ScheduledTask)).first()


def test_reminder_lifecycle_and_scope(timers):
    session, conv = timers
    assert call(session, conv, "schedule_task", name="检查")["error"] == "invalid_schedule"
    receipt = call(session, conv, "schedule_task", name="检查", cron="0 9 * * *", note="核对正文")
    task_id = receipt["task_id"]
    assert receipt["job_type"] == "assistant.follow_up"
    assert session.get(ScheduledTask, task_id).payload_template["note"] == "核对正文"
    other = Conversation(user_id=DEMO_USER, source="feishu", external_chat_id="chat-B")
    session.add(other)
    session.commit()
    assert call(session, other, "list_schedules")["schedules"] == []
    assert call(session, other, "manage_schedule", task_id=task_id, action="cancel")["error"]
    for action in ("pause", "reschedule", "resume", "cancel"):
        args = {"cron": "0 8 * * 1"} if action == "reschedule" else {}
        outcome = call(session, conv, "manage_schedule", task_id=task_id, action=action, **args)
        assert outcome["task_id"] == task_id
        rows = call(session, conv, "list_schedules")["schedules"]
        if action == "cancel":
            assert not rows
        else:
            assert rows[0]["enabled"] == (action == "resume")
            if action != "pause":
                assert rows[0]["cron"] == "0 8 * * 1"


def test_one_bad_schedule_and_reset_cannot_break_other_reminders(timers, monkeypatch):
    from test_scheduler_event_routines import _load_scheduler
    from app.agent_inbox import render_event
    import app.feishu_notify as notify
    scheduler = _load_scheduler()
    session, conv = timers
    monkeypatch.setattr(scheduler, "engine", session.bind)
    sends = []
    monkeypatch.setattr(notify, "announce_text", lambda *a, **kw: sends.append(kw))
    session.add(ScheduledTask(id="bad", name="坏记录", cron_or_interval="1h", enabled=True,
                              payload_template=["malformed"]))
    reset = Conversation(user_id=DEMO_USER, source="feishu", external_chat_id="old-chat")
    session.add(reset)
    session.commit()
    for target in (reset, conv):
        row = call(session, target, "schedule_task", name="核对", cron="1h", note="文" * 90 + "只汇报")
        timer = session.get(ScheduledTask, row["task_id"])
        timer.next_run_at = utcnow() - timedelta(minutes=1)
        session.commit()
    sends.clear()  # Creation audit notifications are separate from scheduler delivery.
    reset.external_chat_id = "archived:old-chat"
    session.commit()
    scheduler.tick()
    scheduler.tick()
    session.expire_all()
    events = session.exec(select(AgentEvent).where(AgentEvent.source == "timer")).all()
    assert len(events) == 1 and events[0].conversation_id == conv.id
    assert events[0].reply_delivery["chat"] == "chat-A"
    assert "只汇报" in render_event(events[0])
    assert not sends
