"""projects tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
import json
from sqlalchemy import func
from sqlmodel import select
from ..agent_colleagues import FORMAT_LABEL
from ..models import Artifact, Project, utcnow
from .contracts import ToolServices


def creation_target(session,conv,args):
    from typing import get_args
    from ..schemas import CreateProjectIn
    title=str(args.get('title')or'').strip()
    fmt=str(args.get('format')or'manju')
    if fmt not in get_args(CreateProjectIn.model_fields['format'].annotation):fmt='manju'
    existing=session.exec(select(Project).where(Project.user_id==conv.user_id,Project.deleted_at.is_(None),
        Project.title==title,Project.format==fmt).order_by(Project.created_at,Project.id)).first()
    return title,fmt,existing

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "list_projects":
        project_format = str(args.get("format") or "").strip()
        filters = [Project.user_id == conv.user_id, Project.status != "eval_sandbox"]
        if project_format:
            filters.append(Project.format == project_format)
        projects = []
        count_only = args.get("count_only") is True
        if count_only:
            total = session.exec(select(func.count()).select_from(Project).where(*filters)).one()
        else:
            # The window count and the preview come from the same snapshot.
            rows = session.exec(
                select(Project.id, Project.title, Project.format, Project.stage, Project.status, func.count().over())
                .where(*filters)
                .order_by(Project.last_opened_at.desc(), Project.id)
                .limit(10)
            ).all()
            total = rows[0][-1] if rows else 0
            projects = [
                {"id": pid, "title": title[:120] + ("…" if len(title) > 120 else ""),
                 "format": fmt, "stage": stage, "status": status}
                for pid, title, fmt, stage, status, _ in rows
            ]
        truncated = not count_only and total > len(projects)
        detail.update(total=total, projects=projects, truncated=truncated, format=project_format or None)
        label = FORMAT_LABEL.get(project_format, project_format)
        text = f"本轮查询结果：当前共有 {total} 个{label}项目。"
        if projects:
            if truncated:
                text += f"以下仅列最近打开的 {len(projects)} 项，完整清单见项目页 /projects。"
            text += "\n" + "\n".join(f"- {p['title']}({p['format']},{p['stage']}) id={p['id']}" for p in projects)
        return text, detail

    if name == "get_project":
        project = session.get(Project, project_id) if project_id else None
        if not project or project.user_id != conv.user_id:
            return "找不到该项目。", detail
        detail["project"] = {"id": project.id, "title": project.title, "format": project.format, "stage": project.stage, "coverMeta": project.cover_meta}
        approvals = (project.progress or {}).get("pipelineQaApprovals") or {}
        if not isinstance(approvals, dict):
            approvals = {}
        qa_ids = [key for key, value in approvals.items() if isinstance(value, dict)
                  and value.get("projectId") == project.id and value.get("runId") == key][-8:]
        detail["project"]["qaRunIds"] = qa_ids
        text = f"项目「{project.title}」：格式 {project.format}，阶段 {project.stage}。"
        qa_id = args.get("qa_run_id")
        if not qa_id:
            return text + "\n最近已存 QA 编号：" + json.dumps(qa_ids, ensure_ascii=False), detail
        record = approvals.get(qa_id) if isinstance(qa_id, str) else None
        if (not isinstance(record, dict) or record.get("projectId") != project.id or record.get("runId") != qa_id
                or not isinstance(record.get("sources"), dict) or not isinstance(record.get("reports"), dict)):
            record = None
        refs = {**record["sources"], **record["reports"]} if record else {}
        current = {key: None for key in refs}
        statuses = {key: None for key in refs}
        if refs:
            for artifact in session.exec(select(Artifact).where(Artifact.project_id == project.id, Artifact.id.in_(list(refs)))):
                current[artifact.id] = artifact.version
                statuses[artifact.id] = artifact.status
        evidence = {"qaRunId": qa_id, "recordedApproval": record, "currentVersions": current, "currentStatuses": statuses,
                    "note": "仅为这次已存签阅与当前版本的只读对照；缺记录、版本变化或来源失效不能当作当前已签阅，也不代表发布授权。"}
        detail["approvalEvidence"] = evidence
        return text + "\n" + json.dumps(evidence, ensure_ascii=False), detail

    if name == "create_project":
        from ..schemas import CreateProjectIn
        from ..routers.projects import create_project_impl
        title,fmt,existing=creation_target(session,conv,args)
        if not title:
            return "需要 title 才能新建项目。", detail
        # 同名复用：避免 always-on 误触重复建项（九格工作台「一项目一稿」）
        if existing:
            conv.project_id = existing.id
            conv.updated_at = utcnow()
            session.add(conv)
            session.commit()
            detail["project"] = {
                "id": existing.id,
                "title": existing.title,
                "format": existing.format,
                "stage": existing.stage,
            }
            detail["reused"] = True
            return (
                f"已有同名项目「{existing.title}」(id={existing.id}，阶段 {existing.stage})，已复用未重复创建。",
                detail,
            )
        body = CreateProjectIn(title=title, format=fmt)
        project = create_project_impl(session, body)
        conv.project_id = project.id
        conv.updated_at = utcnow()
        session.add(conv)
        session.commit()
        services._log(session, actor="assistant", action="create_project", summary=f"新建项目：{project.title}", project_id=project.id, conversation_id=conv.id)
        detail["project"] = {"id": project.id, "title": project.title, "format": project.format, "stage": project.stage}
        return f"已新建项目「{project.title}」(id={project.id}，阶段 {project.stage})。", detail


