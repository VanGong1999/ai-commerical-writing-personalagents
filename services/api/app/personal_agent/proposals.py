"""proposals tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
from sqlmodel import select
from ..models import Project, TaskProposal
from .contracts import ToolServices

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "list_proposals":
        stmt = select(TaskProposal)
        if project_id:
            stmt = stmt.where(TaskProposal.project_id == project_id)
        proposals = list(session.exec(stmt).all())
        detail["proposals"] = [{"id": p.id, "message": p.message, "status": p.status, "priority": p.priority} for p in proposals]
        if not proposals:
            return "暂无提案。", detail
        return "提案：" + "；".join(f"{p.message}({p.status}) id={p.id}" for p in proposals[:10]), detail

    if name == "approve_proposal":
        prop = session.get(TaskProposal, args.get("proposal_id"))
        if not prop or (conv.project_id and prop.project_id != conv.project_id) or (project_id and prop.project_id != project_id):
            return "找不到该提案。", detail
        owner = session.get(Project, prop.project_id) if prop.project_id else None
        if owner and owner.user_id != conv.user_id:
            return "找不到该提案。", detail
        from ..routers.misc import approve_proposal
        receipt = approve_proposal(prop.id, session)
        detail.update(proposalId=prop.id, runId=receipt.run_id, jobId=receipt.job_id)
        services._log(session, actor="assistant", action="approve_proposal", summary=f"批准提案：{prop.message}", project_id=prop.project_id, conversation_id=conv.id, detail={"proposal_id": prop.id})
        session.commit()
        return f"已批准提案「{prop.message}」。", detail

    if name == "cowrite":
        text = str(args.get("text") or "")
        mode = str(args.get("mode") or "polish")
        from ..schemas import CowriteIn
        from ..routers.assistant import cowrite_impl
        body = CowriteIn(text=text, mode=mode if mode in ("continue", "polish", "deai", "expand") else "polish", project_id=project_id)
        out = await cowrite_impl(session, body, conversation_id=conv.id)
        detail["result"] = out.result
        if not out.result:
            return out.hint or "共写失败。", detail
        return out.result, detail


