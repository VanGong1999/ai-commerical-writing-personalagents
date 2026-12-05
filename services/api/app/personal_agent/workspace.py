"""workspace tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
from datetime import datetime
from typing import Any
from ..scheduling import initial_run_at, validate_schedule, validate_schedule_job_type
from ..personal_vfs_discovery import discover
from ..personal_plan import plan_result
from ..models import new_id, utcnow
from .. import vfs as vfs_mod
from ..routers.assistant import _crawl, _search_distilled
from .catalog import CHIEF_ID
from .contracts import ToolServices

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "search_knowledge":
        q = str(args.get("query") or "").strip()
        hits = _search_distilled(q)
        services._log(session, actor="assistant", action="kb_search", summary=f"检索：{q[:60]}", conversation_id=conv.id, detail={"query": q})
        detail["hits"] = hits
        if hits:
            return (
                "命中：" + "；".join(f"{h.get('title','')}: {str(h.get('snippet') or h.get('summary') or '')[:100]}" for h in hits[:4]),
                detail,
            )
        return "知识库没有直接命中，换个关键词试试。", detail

    if name == "schedule_task":
        from ..models import ScheduledTask
        from datetime import datetime, timezone
        task_name = str(args.get("name") or "定时任务")
        try:
            cron = validate_schedule(str(args.get("cron") or "0 * * * *"))
        except ValueError as exc:
            detail.update({"error": "invalid_schedule", "message": str(exc)})
            return f"定时任务时间无效：{exc}", detail
        try:
            job_type = validate_schedule_job_type(args.get("job_type"))
        except ValueError as exc:
            detail.update({"error": "unsupported_job_type", "message": str(exc)})
            return str(exc), detail
        payload: dict[str, Any] = {"type": job_type, "conversation_id": conv.id}
        # 飞书会话：结果 announce 回 originating chat
        if conv.source == "feishu" and conv.external_chat_id:
            payload["delivery"] = {
                "channel": "feishu",
                "chat_id": conv.external_chat_id,
                "conversation_id": conv.id,
            }
        task = ScheduledTask(
            id=f"assistant-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{new_id()[:6]}",
            name=task_name,
            cron_or_interval=cron,
            next_run_at=initial_run_at(cron, utcnow()),
            enabled=True,
            owner_scope="assistant",
            description=task_name,
            payload_template=payload,
        )
        session.add(task)
        session.commit()
        session.refresh(task)
        services._log(session, actor="assistant", action="schedule_task", summary=f"创建定时任务：{task_name}", conversation_id=conv.id, detail={"task_id": task.id, "cron": cron, "job_type": job_type})
        detail.update({"task_id": task.id, "name": task.name, "cron": cron, "job_type": job_type, "delivery": payload.get("delivery")})
        return f"已创建定时任务「{task_name}」（{cron}）。", detail

    if name == "crawl_hotspots":
        crawl = await _crawl(session, "")
        detail.update(crawl)
        if crawl.get("status") == "noop":
            return str(crawl.get("hint")), detail
        return f"已处理 {len(crawl.get('results') or [])} 个数据源。", detail

    if name == "navigate":
        route = str(args.get("route") or "/")
        detail["route"] = route
        return f"已准备跳转到 {route}。", detail

    if name == "plan":
        from ..routers.agents_catalog import _load_stage_graphs
        return plan_result(args, _load_stage_graphs)

    if name in {"ls","grep","find"}:
        from ..personal_read_pages import encoded
        detail=discover(session,conv,name,args,services._shared_memory_eligible)
        return encoded(detail),detail

    if name == "read":
        from ..personal_read_pages import admit_vfs, vfs_page, encoded
        try:
            path = admit_vfs(session, str(args.get('path') or ''), conv, services._shared_memory_eligible)
            detail = vfs_page(session, path, args)
            return encoded(detail), detail
        except (vfs_mod.VfsError, ValueError) as exc:
            code = getattr(exc, 'code', str(exc))
            return f'read 失败：{str(code)[:80]}，请核对路径、来源版本与授权。', {'tool':name,'error':str(code)[:80]}
        except OSError:
            return 'read 失败：read_io_error，文件不可访问，请核对路径长度和来源。', {'tool':name,'error':'read_io_error'}

    if name == "write":
        path = str(args.get("path") or "")
        content = str(args.get("content") or "")
        try:
            data = vfs_mod.write(
                session, path, content, actor=f"agent:{CHIEF_ID}", allow_memories_only=True,
                expected_hash=args.get("expected_hash"), check_cas=args.get("expected_hash") is not None
            )
        except vfs_mod.VfsError as exc:
            detail['error']=exc.code
            return f"write 失败：{exc}", detail
        detail.update(data)
        return f"已写入 {path}（{data.get('bytes', 0)} 字节）。", detail

    if name == "edit":
        path = str(args.get("path") or "")
        try:
            data = vfs_mod.edit(
                session,
                path,
                str(args.get("old") or ""),
                str(args.get("new") or ""),
                replace_all=bool(args.get("replace_all")),
                actor=f"agent:{CHIEF_ID}",
                allow_memories_only=True,
                expected_hash=args.get("expected_hash"),
                check_cas=args.get("expected_hash") is not None,
            )
        except vfs_mod.VfsError as exc:
            detail['error']=exc.code
            return f"edit 失败：{exc}", detail
        detail.update(data)
        return f"已编辑 {path}。", detail


