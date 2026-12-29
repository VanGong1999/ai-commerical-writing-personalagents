import asyncio
from collections import Counter

import pytest
from sqlmodel import Session, SQLModel, create_engine

from app.bot_registry import slash_to_skill
from app.bot_runtime import execute_bot_tool, tools_for_bot, build_bot_system_prompt
from app.models import Bot, BotSkill, Conversation
from app.routers.personal_agent import _execute_supervisor_tool, SUPERVISOR_TOOLS_ALL
from app.seed import DEMO_USER


@pytest.fixture
def space():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        bot = Bot(owner_user_id=DEMO_USER, name="校对", trust_level=2)
        conv = Conversation(user_id=DEMO_USER, bot_id=bot.id)
        session.add_all([bot, conv])
        session.commit()
        yield session, conv, bot
    engine.dispose()


def test_skill_round_trip_names_scope_and_revision(space):
    session, conv, bot = space

    def tool(operation, **args):
        return asyncio.run(execute_bot_tool(operation, args, session, conv, bot))

    assert slash_to_skill(session, "/", bot_id=bot.id) is None
    session.add(BotSkill(bot_id="other", name="秘密", slash="other"))
    _, saved = tool("skill_save", name="交稿 核对", slash="/Check-稿件", steps_md="逐项核对",
                    when_to_use="交稿前检查", confirm_when="提交前", evidence_required=True)
    assert saved["slash"] == "check-稿件"
    assert tool("skill_save", name="重复", slash="check-稿件", steps_md="步骤")[1]["error"]
    assert tool("skill_save", name="冲突", slash="reset", steps_md="步骤")[1]["error"]
    text, listing = tool("skill_list", query="交稿")
    assert "秘密" not in text and "逐项核对" not in text and len(listing["skills"]) == 1
    prompt, _ = build_bot_system_prompt(session, bot, conv)
    assert "交稿前检查" in prompt and "逐项核对" not in prompt
    text, details = tool("skill_run", name="交稿 核对")
    assert details["skill_id"] == saved["skill_id"] and "提交前" in text and "逐项核对" in text
    assert "尚未执行" in text
    tool("skill_update", slash="/Check-稿件", steps_md="替换后的步骤")
    assert session.get(BotSkill, saved["skill_id"]).version == 2


def test_names_and_schema_discovery(space):
    session, conv, bot = space
    names = Counter(t["function"]["name"] for t in tools_for_bot(bot, SUPERVISOR_TOOLS_ALL))
    assert max(names.values()) == 1 and names["skill_list"] == 1
    for query, expected in (("查看我的闹钟", "list_schedules"), ("取消每天的定时提醒", "manage_schedule"),
                            ("把稿件退回上个版本", "rollback_artifact"), ("schedule_task", "schedule_task")):
        _, info = asyncio.run(_execute_supervisor_tool("tool_search", {"query": query}, session, conv))
        assert info["load"][0] == expected


def test_first_request_fits_default_window_and_restores_deferred_bot_tools(space):
    from app.bot_runtime import initial_tools_for_bot
    from app.personal_agent.catalog import CORE_SUPERVISOR_TOOLS
    from app.personal_agent.confirmations.discovery import append_discovered
    from llm_gateway.budget import request_tokens

    session, conv, bot = space
    bot.id = "chief"
    bot.is_system = True
    conv.source = "feishu"
    prompt, _ = build_bot_system_prompt(session, bot, conv)
    base = initial_tools_for_bot(bot, CORE_SUPERVISOR_TOOLS)
    data = {"model":"deepseek-flash", "tools":base, "messages":[{"role":"system","content":prompt},
            {"role":"user","content":"请安排下周的工作"}], "max_tokens":8192}
    assert request_tokens(data) + 4096 < 32768 - 8192 - 1024
    assert "skill_save" not in [item["function"]["name"] for item in base]
    expanded = append_discovered(bot, base, tools_for_bot(bot, SUPERVISOR_TOOLS_ALL),
                                 {"skill_save","read","bot_create"}, [])
    assert expanded[:len(base)] == base
    assert {item["function"]["name"] for item in expanded[len(base):]} == {"skill_save", "read"}


def test_knowledge_root_and_unavailable_index_are_distinct_from_hits(space, tmp_path, monkeypatch):
    import json
    from app.settings import get_settings
    from app.routers.assistant import _execute_tool, _summarize_tools

    session, conv, _ = space
    monkeypatch.setattr(get_settings(), "knowledge_root", str(tmp_path))
    args = {"query": "复核大纲"}
    text, detail = asyncio.run(_execute_supervisor_tool("search_knowledge", args, session, conv))
    assert detail["error"] == "knowledge_unavailable" and detail["hits"] == []
    assert "命中" not in text and str(tmp_path) not in text
    text, _, tools, _ = asyncio.run(_execute_tool("search_knowledge", args, session, None))
    assert "命中" not in _summarize_tools(tools) and "命中" not in text
    index = tmp_path / "00-meta" / "search-index.json"
    index.parent.mkdir()
    index.write_text(json.dumps([{"title": "复核大纲", "path":"guide.md","id":"guide"}]))
    text, detail = asyncio.run(_execute_supervisor_tool("search_knowledge", args, session, conv))
    assert detail["hits"][0]["id"] == "guide"


def test_routine_create_update_and_resume_choose_future_occurrence(space):
    from app.models import ScheduledTask, utcnow
    from datetime import timezone
    session, conv, bot = space

    def tool(operation, **args):
        return asyncio.run(execute_bot_tool(operation, args, session, conv, bot))[1]

    assert tool("routine_create", cron="*/5 * * * *")["error"] == "high_frequency_requires_confirmation"
    assert tool("routine_create", cron="invalid")["error"] == "invalid_schedule"
    rid = tool("routine_create", cron="1h")["routine_id"]
    row = session.get(ScheduledTask, rid)
    assert row.next_run_at.replace(tzinfo=timezone.utc) > utcnow()
    prior = row.next_run_at
    assert tool("routine_update", routine_id=rid, cron="10m")["error"] == "high_frequency_requires_confirmation"
    assert tool("routine_update", routine_id=rid, cron="bad", enabled=False)["error"] == "invalid_schedule"
    assert row.enabled and row.next_run_at == prior
    tool("routine_update", routine_id=rid, cron="2h", enabled=False)
    assert not row.enabled
    tool("routine_update", routine_id=rid, enabled=True)
    assert row.enabled and (row.next_run_at.replace(tzinfo=timezone.utc)-utcnow()).total_seconds() > 7100
