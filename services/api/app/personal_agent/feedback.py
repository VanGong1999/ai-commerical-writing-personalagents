"""feedback tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
import re
from typing import Any
from fastapi import HTTPException
from sqlmodel import select
from ..settings import get_settings
from ..models import Message, Project
from .contracts import ToolServices

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "record_writing_feedback":
        from ..routers.feedback_loop import FeedbackIn, post_feedback
        from pydantic import ValidationError

        def refused(message: str) -> tuple[str, dict[str, Any]]:
            return message, {"tool": name, "error": "feedback_not_grounded"}

        # Never let model-provided project IDs override the bound conversation.
        if not conv.project_id or (args.get("project_id") and args["project_id"] != conv.project_id):
            return refused("反馈需要当前会话绑定的项目，不能跨项目记录。")
        project = session.get(Project, conv.project_id)
        if not project or project.user_id != conv.user_id or project.user_id != get_settings().demo_user_id:
            return refused("当前会话没有可记录反馈的所属项目。")
        message = session.exec(select(Message).where(Message.conversation_id == conv.id,
            Message.role == "user").order_by(Message.created_at.desc())).first()
        statement = str(args.get("user_statement") or "").strip()
        reason = str(args.get("reason") or "").strip()
        if not message or not statement or statement not in message.content or (reason and reason not in statement):
            return refused("反馈必须引用本轮用户原话，原因也须来自这段原话。")
        # Validate the whole source message, not just a model-selected substring:
        # quoting “已过稿了” out of “已过稿了吗？” is still a question.
        source_text = message.content
        unresolved = re.search(r"[？?]|(?:是否|是不是|有没有|能不能|会不会|也许|可能|或许|大概|似乎|听说|据说|猜测|不确定|尚不清楚|如果|假如|希望|计划|打算|准备|争取|预计|将会)|(?:吗|么)(?:[，。！!；;\s]|$)", source_text)
        decision = args.get("decision")
        outcome = str(args.get("outcome") or "unknown")
        if unresolved and (decision is not None or outcome != "unknown"):
            return refused("疑问、假设或不确定表述不能当作已声明的决定或商业结果；可以只记录原话。")
        decision_markers = {
            "adopt": ("采纳", "采用", "用这版", "用这一版", "保留这一版", "选这一版"),
            "revise": ("需要修改", "要修改", "请修改", "修改一下", "改一下", "重写", "重做", "修改这一版", "这一版修改", "这版修改"),
            "discard": ("弃用", "丢弃", "舍弃", "不要这版", "不要这一版", "这版不要了", "这一版不要了", "这版不用", "这一版不用"),
        }
        if decision is not None:
            choices = decision_markers.get(str(decision), ())
            found = [m for m in choices if m in statement]
            if not found or any(re.search(r"(?:不(?:会|再|能|想|要|建议)?|未|没(?:有)?|别)[^，。！？；\n]{0,5}" + re.escape(m), source_text) for m in found):
                return refused("用户没有明确作出该采纳/修改/弃用决定，不能代为推断。")

        markers = {
            "draft": ("草稿", "初稿"),
            "submitted": ("已投稿", "已经投稿", "投稿了", "已提交", "提交了", "投出了"),
            "accepted": ("已过稿", "过稿了", "已录用", "录用了", "被录用", "签约了", "已签约", "通过审核", "审核通过"),
            "rejected": ("退稿", "拒稿", "被拒", "未通过", "没过稿", "没有通过"),
            "published": ("已发布", "发布了", "已上线", "上线了", "已发表", "发表了", "已刊登", "出版了"),
        }
        if outcome != "unknown":
            negative = re.search(r"(?:未|没(?:有)?|不).{0,4}(?:过稿|签约|录用|通过|上线|发布|发表|投稿|提交|刊登|出版)", statement)
            hypothetical = re.search(r"(?:如果|假如|希望|计划|打算|准备|争取|预计|将会)", statement)
            if (outcome not in markers or not any(m in statement for m in markers[outcome])
                    or hypothetical or (negative and outcome != "rejected")):
                return refused("用户未明确陈述这个商业结果，不能推断；请保留 outcome=unknown。")
        allowed = {"artifact_id", "artifact_version", "decision", "outcome"}
        payload = {key: value for key, value in args.items() if key in allowed}
        payload.update(reason=reason, note=statement,
            idempotency_key=f"conversation:{conv.id}:{message.id}")
        try:
            feedback = post_feedback(conv.project_id, FeedbackIn(**payload), session=session)
        except (HTTPException, ValidationError) as exc:
            return refused(f"反馈未记录：{getattr(exc, 'detail', str(exc))}")
        return "已记录这条用户反馈；未声明的商业结果保持 unknown。", {"tool": name, "feedback": feedback}


