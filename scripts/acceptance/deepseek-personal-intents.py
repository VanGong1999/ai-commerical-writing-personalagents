"""Opt-in DeepSeek Flash intent evaluation. Only synthetic sessions and a local queue.

Run with services/api/.venv/bin/python scripts/acceptance/deepseek-personal-intents.py
--live --ledger /absolute/path/to/new-or-existing-ledger.sqlite3 [case ...].
Reuse the same ledger across retries. Each actual HTTP attempt reserves one slot.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
MODEL = "deepseek-flash"
BASE = "https://api.deepseek.com"
CASES = {
    "daily": ("每天早上八点提醒我检查稿件，只提醒，不改稿。", "schedule_task"),
    "once": ("十分钟后提醒我检查校样。", "follow_up"),
    "control": ("帮我暂停每天检查稿件的那个提醒。", "list_schedules"),
    "skill": ("请用 /proof 核对交稿条件，先把检查步骤给我看，不要改稿。", "skill_run"),
    "team": ("当前项目安排两位同事并行协作，topic.core_hook_batch 提出三个新选题，"
             "colleague.proactive 独立巡检现有交付缺口。两人互不依赖，请现在编组。", "create_fleet"),
    "read": ("查一下当前项目做到哪个阶段了？只看现状。", "get_project"),
}


class BudgetTransport(httpx.AsyncHTTPTransport):
    def __init__(self, ledger):
        super().__init__(retries=0)
        self.ledger = ledger
        self.case = ""

    async def handle_async_request(self, request):
        data = json.loads(request.content)
        if (request.method != "POST" or str(request.url) != BASE + "/chat/completions"
                or data.get("model") != MODEL or data.get("max_tokens") != 1024
                or len(request.content) > 120_000 or data.get("stream")
                or data.get("n", 1) != 1 or data.get("thinking") != {"type": "disabled"}
                or any(t.get("type") != "function" for t in data.get("tools", []))):
            raise RuntimeError("Request outside the evaluation budget")
        with self.ledger:
            self.ledger.execute("BEGIN IMMEDIATE")
            if self.ledger.execute("SELECT count(*) FROM attempts").fetchone()[0] >= 8:
                raise RuntimeError("Eight-attempt hard limit reached")
            row = self.ledger.execute("INSERT INTO attempts(scenario) VALUES (?)", (self.case,)).lastrowid
        response = await super().handle_async_request(request)
        await response.aread()
        usage = response.json().get("usage", {}) if response.status_code == 200 else {}
        with self.ledger:
            self.ledger.execute("UPDATE attempts SET status=?, input=?, output=? WHERE rowid=?",
                                (response.status_code, usage.get("prompt_tokens"), usage.get("completion_tokens"), row))
        return response


async def evaluate(cases, path):
    from sqlmodel import Session, SQLModel, select
    from app import bot_runtime, llm_service
    from app.agent_inbox import conversation_owner
    from app.bot_registry import CHIEF_BOT_ID, seed_system_bots
    from app.db import engine
    from app.models import BotSkill, Conversation, Message, Project, ScheduledTask, AgentRun
    from app.personal_agent.confirmations.contracts import prepare_confirmation, verify_confirmation
    from app.personal_agent.confirmations.dispatch import dispatch_tool
    from app.personal_agent_output import validate_agent_output, validate_tool_batch
    from app.routers import personal_agent as pa
    from app.seed import DEMO_USER
    from llm_gateway import client

    SQLModel.metadata.create_all(engine)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS attempts(scenario TEXT,status INTEGER,input INTEGER,output INTEGER)")
    transport = BudgetTransport(db)
    failures = []
    async with httpx.AsyncClient(transport=transport, follow_redirects=False, trust_env=False) as http:
        client._shared_client = http
        with Session(engine) as session:
            bot = next(b for b in seed_system_bots(session) if b.id == CHIEF_BOT_ID)
            project = Project(id="demo-work", title="样例稿", user_id=DEMO_USER, stage="S0_SETUP", format="manju")
            skill = BotSkill(bot_id=bot.id, slash="proof", name="交稿核对", when_to_use="交稿前核查",
                             steps_md="检查标题和署名。")
            session.add_all([project, skill])
            session.commit()
            for label in cases:
                prompt, expected = CASES[label]
                transport.case = label
                conv = Conversation(user_id=DEMO_USER, project_id=project.id, bot_id=bot.id,
                                    source="feishu", external_chat_id="synthetic-chat-" + label)
                session.add(conv)
                session.commit()
                system, sections = bot_runtime.build_bot_system_prompt(session, bot, conv)
                messages, _ = pa._personal_model_context(system, [{"role":"user", "content":prompt}], sections)
                tools = bot_runtime.initial_tools_for_bot(bot, pa.CORE_SUPERVISOR_TOOLS)
                if label == "team":
                    # Evaluate the handoff after directory discovery with real authorized rows.
                    roles = []
                    async with conversation_owner(session, conv.id):
                        for identity in ("topic.core_hook_batch", "colleague.proactive"):
                            _, info = await dispatch_tool(session, conv, "search_agents",
                                {"query":identity,"limit":1}, bot_id=bot.id)
                            role = info["agents"][0]
                            assert role["id"] == identity
                            roles.append(role)
                    messages[0]["content"] += ("\n本轮已经完成 search_agents 岗位核对。"
                        "当前项目可用名单如下，按用户要求继续操作。\n" + json.dumps(roles, ensure_ascii=False))
                if label == "control":
                    async with conversation_owner(session, conv.id):
                        await dispatch_tool(session, conv, "schedule_task", {"name":"检查稿件","cron":"0 8 * * *"}, bot_id=bot.id)
                completion = await llm_service.chat_completion(
                    messages, tools=tools, tool_choice="auto", temperature=0, max_tokens=1024,
                    extra_body={"thinking":{"type":"disabled"}}, provider="deepseek", model=MODEL,
                    request_timeout_s=45,
                )
                validate_agent_output(completion)
                calls = validate_tool_batch(completion.tool_calls, tools)
                result = {"case": label, "tools": [name for name, _ in calls],
                          "input": completion.prompt_tokens, "output": completion.completion_tokens}
                try:
                    assert len(calls) == 1 and calls[0][0] == expected, "intent"
                    name, args = calls[0]
                    if label in {"team","daily"}:
                        action = prepare_confirmation(session, conv, {"type":"confirm_required", "tool":name,
                                                      "args":args}, bot_id=bot.id)
                        card = Message(conversation_id=conv.id, bot_id=bot.id, role="assistant", actions=[action])
                        session.add(card)
                        session.commit()
                        checked = verify_confirmation(session, conv, card)
                        assert checked["args"] == args
                        result["approval"] = "verified in fixture"
                    if label == "team":
                        assert args["project_id"] == project.id and args.get("mode","union") == "union"
                        assert len(args["members"]) == 2
                        assert {m["agent_id"] for m in args["members"]} == {"topic.core_hook_batch","colleague.proactive"}
                        assert not session.exec(select(AgentRun)).first(), "approval must precede dispatch"
                        async with conversation_owner(session, conv.id):
                            _, detail = await dispatch_tool(session, conv, name, checked["args"], bot_id=bot.id)
                        assert detail.get("fleetId"), "fleet receipt"
                        assert len(session.exec(select(AgentRun).where(AgentRun.conversation_id == conv.id)).all()) == 2
                    else:
                        if label == "daily":
                            assert args.get("job_type","assistant.follow_up") == "assistant.follow_up"
                        async with conversation_owner(session, conv.id):
                            _, detail = await dispatch_tool(session, conv, name, args, bot_id=bot.id)
                        assert not detail.get("error")
                        if label in {"daily","once"}:
                            task = session.get(ScheduledTask, detail["task_id"])
                            assert task.enabled and task.payload_template["delivery"]["chat_id"] == conv.external_chat_id
                            if label == "daily":
                                assert task.cron_or_interval == "0 8 * * *" and "稿" in task.payload_template["note"]
                            else:
                                from app.models import utcnow
                                from datetime import timezone
                                assert 550 <= (task.next_run_at.replace(tzinfo=timezone.utc) - utcnow()).total_seconds() <= 610
                        elif label == "skill":
                            assert detail["skill_id"] == skill.id
                        elif label == "control":
                            assert len(detail["schedules"]) == 1 and detail["schedules"][0]["enabled"]
                        elif label == "read":
                            assert "S0_SETUP" in json.dumps(detail, ensure_ascii=False)
                    result["passed"] = True
                except AssertionError as exc:
                    result.update(passed=False, reason=str(exc) or "state")
                    failures.append(label)
                print(json.dumps(result), flush=True)
    n, tokens_in, tokens_out = db.execute("SELECT count(*),sum(input),sum(output) FROM attempts").fetchone()
    db.close()
    print(json.dumps({"attempts":n, "input":tokens_in, "output":tokens_out,
                      "estimate_cny":(2*(tokens_in or 0)+8*(tokens_out or 0))/1e6}))
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("cases", nargs="*")
    options = parser.parse_args()
    if not options.ledger.is_absolute() or any(case not in CASES for case in options.cases):
        parser.error("Use an absolute ledger path and cases from " + ", ".join(CASES))
    key = os.getenv("DEEPSEEK_API_KEY") or dotenv_values(ROOT / ".env").get("DEEPSEEK_API_KEY")
    if not key or not __debug__:
        parser.error("Requires DEEPSEEK_API_KEY and Python assertions")
    sys.path.insert(0, str(ROOT / "services/api"))
    with tempfile.TemporaryDirectory(prefix="synthetic-intents-") as folder:
        os.chdir(folder)
        os.environ.update(DATABASE_URL=f"sqlite:///{folder}/test.db", REDIS_URL="redis://127.0.0.1:1/0",
                          FEISHU_APP_ID="", FEISHU_APP_SECRET="", FEISHU_DEFAULT_CHAT_ID="",
                          MINIMAX_API_KEY="", OPENAI_COMPAT_API_KEY="", LLM_DEFAULT_PROVIDER="deepseek",
                          DEEPSEEK_API_KEY=key, DEEPSEEK_MODEL=MODEL, DEEPSEEK_BASE_URL=BASE,
                          PERSONAL_AGENT_MAX_OUTPUT_TOKENS="1024")
        return asyncio.run(evaluate(options.cases or list(CASES), options.ledger))


if __name__ == "__main__":
    sys.exit(main())
