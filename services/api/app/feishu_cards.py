"""Interactive confirmations shared by the durable sender and Feishu adapter."""
from typing import Any


def confirm_card(
    *,
    conversation_id: str,
    message_id: str,
    title: str,
    detail: str = "",
) -> dict[str, Any]:
    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {"tag": "plain_text", "content": detail or title},
        },
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "批准"},
                    "type": "primary",
                    "value": {
                        "action": "confirm",
                        "approve": True,
                        "conversation_id": conversation_id,
                        "message_id": message_id,
                    },
                },
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "拒绝"},
                    "type": "danger",
                    "value": {
                        "action": "confirm",
                        "approve": False,
                        "conversation_id": conversation_id,
                        "message_id": message_id,
                    },
                },
            ],
        },
    ]
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": title or "需要确认"},
            "template": "orange",
        },
        "elements": elements,
    }


def confirmation_detail(message, action):
    # Never serialize the full approval contract, tool arguments or internal evidence.
    args = action.get("args") or {}
    lines = [message.content[:600], str(action.get("tool") or action.get("stageName") or "")]
    for key in ("goal", "mode", "action", "task_id", "cron", "cron_or_interval", "note"):
        if isinstance(args.get(key), str) and args[key]:
            lines.append(f"{key} = {args[key][:300]}")
    for member in (args.get("members") or [])[:12]:
        if isinstance(member, dict):
            lines.append(str(member.get("agent_id") or member.get("name") or "")[:100])
    return "\n".join(filter(None, lines))
