"""Thread 订阅与直通。"""

from __future__ import annotations

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.agent_inbox import claim_pending, steer_mailbox
from app.models import AgentRun, Conversation,Project,Bot
from app.seed import DEMO_USER
from app.thread_router import (
    project_thread_key,
    route_job_done,
    route_user_message,
    upsert_subscription,
)

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
SQLModel.metadata.create_all(engine)


def test_steer_when_run_active():
    with Session(engine) as session:
        actor=Bot(owner_user_id=DEMO_USER,name="订阅同事",trust_level=2)
        if not session.get(Project,"p1"):session.add(Project(id="p1",user_id=DEMO_USER,title="订阅作品",format="manju",stage="S0_SETUP"))
        session.add(actor)
        conv = Conversation(user_id=DEMO_USER, source="assistant", title="t",bot_id=actor.id,project_id="p1")
        session.add(conv)
        session.commit()
        session.refresh(conv)
        run = AgentRun(
            agent_id="topic.core_hook_batch",
            status="running",
            conversation_id=conv.id,
            project_id="p1",
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        upsert_subscription(
            session,
            thread_key=project_thread_key("p1"),
            conversation_id=conv.id,
            run_id=run.id,
            agent_id=run.agent_id,
            project_id="p1",
        )
        route = route_user_message(
            session,
            conversation_id=conv.id,
            message="改得更狠一点",
            project_id="p1",
        )
        assert route["action"] == "steer"
        assert route["run_id"] == run.id
        steered = claim_pending(session, steer_mailbox(run.id))
        assert len(steered) == 1
        assert "狠" in (steered[0].payload or {}).get("message", "")

        # 元操作不得被活跃订阅劫持 → 总编 wake_chief
        meta = route_user_message(
            session,
            conversation_id=conv.id,
            message="请 schedule_task：name=巡检，cron=0 9 * * *",
            project_id="p1",
        )
        assert meta["action"] == "wake_chief"
        assert meta.get("meta") is True


def test_job_done_observe_vs_wake():
    with Session(engine) as session:
        conv = Conversation(user_id=DEMO_USER, source="assistant", title="t2")
        session.add(conv)
        session.commit()
        session.refresh(conv)
        run = AgentRun(
            agent_id="char.bio_manju",
            status="succeeded",
            conversation_id=conv.id,
            project_id="p2",
            output_artifact_ids=["a1"],
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        upsert_subscription(
            session,
            thread_key=project_thread_key("p2"),
            conversation_id=conv.id,
            run_id=run.id,
            agent_id=run.agent_id,
            project_id="p2",
            mode="observe",
        )
        r = route_job_done(session, conversation_id=conv.id, run=run, status="succeeded")
        assert r["action"] == "observe_only"

        run2 = AgentRun(
            agent_id="char.bio_manju",
            status="failed",
            conversation_id=conv.id,
            project_id="p2",
        )
        session.add(run2)
        session.commit()
        session.refresh(run2)
        upsert_subscription(
            session,
            thread_key=project_thread_key("p2"),
            conversation_id=conv.id,
            run_id=run2.id,
            agent_id=run2.agent_id,
            project_id="p2",
            mode="observe",
        )
        r2 = route_job_done(session, conversation_id=conv.id, run=run2, status="failed")
        assert r2["action"] == "wake_chief"


def test_reminders_escape_worker_without_stealing_dialogue():
    from app.thread_router import is_meta_control_message
    for message in ("每天早上八点提醒我检查稿件", "十分钟后告诉我进度", "请暂停我的提醒",
                    "有哪些提醒？", "帮我每周一汇报写作进度", "remind me in 20 minutes"):
        assert is_meta_control_message(message), message
    for message in ("把台词改成“每天早上八点提醒我”", "写他十分钟后的表情", "每天早上他都醒得很早"):
        assert not is_meta_control_message(message), message
