"""Bootstrap must preserve author choices and not invalidate idle restore previews."""
from sqlmodel import Session, SQLModel, create_engine
from app.bot_registry import CHIEF_BOT_ID, seed_system_bots, patch_bot
from app.models import ScheduledTask


def test_repeat_bootstrap_preserves_author_bot_and_routine_configuration(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'bootstrap.db'))
    SQLModel.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            bots = seed_system_bots(session)
            chief = next(bot for bot in bots if bot.id == CHIEF_BOT_ID)
            patch_bot(session, chief, {'trust_level': 0, 'tone': '作者自选语气', 'restate_before_act': True})
            routine = session.get(ScheduledTask, 'eggbot.daily_audit')
            routine.enabled = False
            routine.cron_or_interval = '0 12 * * 1'
            routine.prompt = '作者自选审计范围'
            session.add(routine)
            session.commit()
            stamp = chief.updated_at
            seed_system_bots(session)
            session.refresh(chief)
            session.refresh(routine)
            assert chief.trust_level == 0 and chief.tone == '作者自选语气' and chief.restate_before_act is True
            assert chief.updated_at == stamp
            assert routine.enabled is False and routine.cron_or_interval == '0 12 * * 1'
            assert routine.prompt == '作者自选审计范围'
    finally:
        engine.dispose()


def test_seeded_audits_wait_for_their_first_calendar_occurrence(tmp_path):
    from datetime import timezone
    from app.models import utcnow
    from app.scheduling import next_cron
    from sqlmodel import select
    engine = create_engine('sqlite:///' + str(tmp_path / 'fresh.db'))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_system_bots(session)
        rows = session.exec(select(ScheduledTask).where(ScheduledTask.enabled == True)).all()
        assert len(rows) == 3
        for task in rows:
            assert task.next_run_at and task.next_run_at.replace(tzinfo=timezone.utc) == next_cron(
                task.cron_or_interval, utcnow())
    engine.dispose()
