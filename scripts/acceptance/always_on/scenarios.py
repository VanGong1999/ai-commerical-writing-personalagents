"""Scenario assertions are made against persisted state, SDK requests and actual receipts."""

import json
import sqlite3

import httpx
from transport import wait

REMINDER = "【测试】飞书定时提醒已触发，无需回复。"


def approval(stack, tool, key, before=None):
    from app.db import engine
    from session import find_pending_confirm
    from sqlmodel import Session

    def pending():
        with Session(engine) as db:
            m = find_pending_confirm(db, stack.cid)
            if not m:
                return None
            action = next(a for a in m.actions if a.get("type") == "confirm_required")
            assert action.get("tool") == tool, action.get("tool")
            return m.id

    mid = wait(pending, "awaiting " + tool, 180)

    def buttons():
        for request in stack.bridge.sent:
            if request.get("msg_type") != "interactive":
                continue
            for element in json.loads(request["content"])["elements"]:
                actions = element.get("actions", [])
                if actions and actions[0]["value"].get("message_id") == mid:
                    assert request["receive_id"] == "oc_fixture"
                    assert tool in request["content"]
                    return [button["value"] for button in actions]

    card, reject = wait(buttons, "interactive approval card")
    assert card == dict(action="confirm", approve=True, conversation_id=stack.cid, message_id=mid)
    assert reject == {**card, "approve": False}
    stack.bridge.emit("om_foreign_" + key, "", chat="oc_wrong", card=card)
    assert pending() == mid
    assert before is None or before()
    stack.bridge.emit(key, "", card=card)
    wait(
        lambda: stack.rows("SELECT id FROM agentevent WHERE dedupe_key=? AND status='done'", key),
        "approve " + tool,
        100,
    )
    stack.bridge.emit(key, "", card=card)
    assert not pending()


def timer(stack):
    b = stack.bridge
    stack.start("feishu")
    text = f"请在一分钟后提醒我一次，只提醒不要改稿。提醒正文请原样使用「{REMINDER}」。"
    b.emit("om_once", text)
    b.emit("om_once", text)
    stack.start("api")
    task = wait(
        lambda: stack.rows("SELECT * FROM scheduledtask WHERE owner_scope='assistant'"), "one timer", 55
    )
    assert len(task) == 1 and task[0]["enabled"]
    payload = json.loads(task[0]["payload_template"])
    assert payload["delivery"]["chat_id"] == "oc_fixture" and "飞书定时提醒" in payload["note"]
    print("timer saved", task[0]["cron_or_interval"], flush=True)
    wait(lambda: stack.rows("SELECT id FROM feishureplypart WHERE status='delivered'"), "initial receipt", 30)
    stack.start("scheduler")
    b.emit("om_list", "/timers")
    wait(lambda: any(task[0]["id"] in m["content"] for m in b.sent), "timer list")
    stack.stop("scheduler")
    stack.stop("api")
    stack.start("scheduler")
    events = wait(lambda: stack.rows("SELECT * FROM agentevent WHERE source='timer'"), "scheduler", 90)
    assert len(events) == 1 and events[0]["status"] == "pending"
    assert not stack.rows("SELECT * FROM scheduledtask WHERE enabled AND owner_scope='assistant'")
    b.drop_once = True
    stack.start("api")
    delivered = wait(
        lambda: stack.rows("SELECT * FROM feishureplypart WHERE status='delivered' AND total_attempts=2"),
        "retry after missing acknowledgment",
        60,
    )
    assert len(delivered) == 1
    part = delivered[0]
    attempts = [m for m in b.sent if m.get("uuid") == part["id"]]
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert part["remote_id"] == b.accepted[part["id"]]
    assert part["chat_id"] == "oc_fixture" and "飞书定时提醒" in part["body"]
    assert stack.rows("SELECT status FROM agentevent WHERE source='timer'") == [{"status": "done"}]
    assert len(stack.rows("SELECT id FROM scheduledtask WHERE owner_scope='assistant'")) == 1
    assert not stack.rows("SELECT 1 FROM agentevent WHERE source='routine'")
    print("PASS timer after API and scheduler restart, one UUID after lost acknowledgment", flush=True)


def team(stack):
    b = stack.bridge
    stack.start("feishu")
    stack.start("worker")
    b.emit(
        "om_team",
        "请立即为当前项目创建并行编组（union），两位成员独立工作，目标为灯塔来信。"
        "灵感升维师 inspiration.expand 把‘停电夜灯塔收到未来来信’扩成创意，写入一份 other 产物；"
        "人设七步匠 char.seven_step 为守塔人林乔设计七步人设，写入一份 character 产物。每位只需一份，"
        "按已采纳的核心钩子《停电夜灯塔收到未来来信》工作。禁止联网，成员任务中请明确使用 artifact_create 存稿并检查完成条件。不创建新项目。",
    )
    stack.start("api")
    approval(stack, "create_fleet", "om_approve_fleet")
    runs = wait(lambda: stack.rows("SELECT * FROM agentrun WHERE project_id='studio-e2e'"), "two jobs")
    assert {r["agent_id"] for r in runs} == {"inspiration.expand", "char.seven_step"}

    def finished():
        rows = stack.rows("SELECT agent_id,status,id FROM agentrun WHERE project_id='studio-e2e'")
        return (
            rows
            if len(rows) == 2
            and all(r["status"] in ("succeeded", "dead", "cancelled", "failed") for r in rows)
            else None
        )

    results = wait(finished, "member completion", 300)
    print("runs", [(r["agent_id"], r["status"]) for r in results], flush=True)
    assert all(r["status"] == "succeeded" for r in results)
    outputs = stack.rows("SELECT type,created_by_run_id FROM artifact WHERE created_by_run_id is not null")
    assert {o["created_by_run_id"] for o in outputs} >= {r["id"] for r in results}
    wait(
        lambda: len(stack.rows("SELECT 1 FROM agentevent WHERE source='job_done' AND status='done'")) == 2,
        "chief consumed both receipts",
        130,
    )
    jobs = stack.rows("SELECT payload FROM job WHERE type='agent.run'")
    assert len(jobs) == 2
    (fleet_id,) = {json.loads(r["payload"])["fleetId"] for r in jobs}
    path = stack.api + "/api/v1/agents/fleet/" + fleet_id
    with httpx.Client(trust_env=False, timeout=15) as client:
        state = client.get(path).raise_for_status().json()
        assert state["awaitingHumanMerge"] and len(state["reports"]) == 2
        assert {r["runId"] for r in state["reports"]} == {r["id"] for r in results}
        assert all(r["status"] == "done" and r["summary"] for r in state["reports"])
        merge = path + "/confirm-merge"
        first = client.post(merge, json={"accept": True}).raise_for_status().json()
        again = client.post(merge, json={"accept": True}).raise_for_status().json()
        assert first["mergedArtifactId"] == again["mergedArtifactId"]
        assert client.post(merge, json={"accept": False}).status_code == 409
    (output,) = stack.rows("SELECT id, body_markdown FROM artifact WHERE title=?", "fleet-merge-" + fleet_id)
    assert output["id"] == first["mergedArtifactId"]
    assert all(r["summary"] in output["body_markdown"] for r in state["reports"])
    for step in stack.rows("SELECT kind,payload FROM runstep WHERE kind IN ('compaction','handoff')"):
        data = json.loads(step["payload"])
        print(step["kind"], data["before"], data["after"], flush=True)
        assert data["workingContextRef"] and data["after"] < data["before"]
    print("PASS SDK approval, real delegated writes, both receipts and idempotent merge", flush=True)


def recurring(stack):
    b = stack.bridge
    stack.start("feishu")
    stack.start("api")

    def timers():
        return stack.rows("SELECT * FROM scheduledtask WHERE owner_scope='assistant'")

    def manage(action, command):
        before = timers()
        b.emit(
            "om_" + action,
            "请先用 list_schedules 查询唯一的「灯塔校样」周期提醒，再用 manage_schedule " + command,
        )
        approval(stack, "manage_schedule", "om_ok_" + action, before=lambda: timers() == before)

    b.emit(
        "om_repeat",
        "请用 schedule_task 创建一个每天北京时间早上九点十五分的周期提醒，"
        "名为「灯塔校样」，提醒正文为「灯塔校样，请复核」，只提醒不要改稿。",
    )
    approval(stack, "schedule_task", "om_ok_schedule", before=lambda: not timers())
    (task,) = timers()
    assert task["enabled"] and task["cron_or_interval"] == "15 9 * * *"
    manage("pause", "暂停这条提醒。")
    assert not timers()[0]["enabled"]
    manage("reschedule", "把这条提醒改期为每天北京时间上午十点二十五分，保持暂停。")
    (task,) = timers()
    assert not task["enabled"] and task["cron_or_interval"] == "25 10 * * *"
    manage("resume", "恢复这条提醒。")
    assert timers()[0]["enabled"]
    stack.start("scheduler")
    stack.start("scheduler2")
    wait(
        lambda: not stack.rows("SELECT id FROM feishureplypart WHERE status != 'delivered'"),
        "all previous replies delivered",
    )
    baseline = len(b.sent)
    # Advance only one fixture occurrence. Never touch the machine clock.
    with sqlite3.connect(stack.db) as db:
        db.execute(
            "UPDATE scheduledtask SET next_run_at=datetime('now','-1 minute') WHERE id=?", (task["id"],)
        )
    wait(lambda: stack.rows("SELECT id FROM agentevent WHERE source='timer' AND status='done'"), "timer", 100)
    wait(
        lambda: any(
            "灯塔校样" in m["content"] and m["receive_id"] == "oc_fixture" for m in b.sent[baseline:]
        ),
        "timer delivery",
    )
    assert len(stack.rows("SELECT id FROM agentevent WHERE source='timer'")) == 1
    (task,) = timers()
    assert task["enabled"] and task["last_run_at"] and task["next_run_at"] > task["last_run_at"]
    assert "02:25:00" in task["next_run_at"]
    assert all(stack.processes[name].poll() is None for name in ("scheduler", "scheduler2"))
    assert (
        sum(
            (stack.home / (name + ".log")).read_text().count("scheduler enqueue from " + task["id"])
            for name in ("scheduler", "scheduler2")
        )
        == 1
    )
    manage("cancel", "永久取消这条提醒。")
    assert not timers()
    print("PASS recurring create, pause, reschedule, resume, dual scheduler, delivery and cancel", flush=True)


def run(stack, case):
    {"team": team, "timer": timer, "recurring": recurring}[case](stack)
