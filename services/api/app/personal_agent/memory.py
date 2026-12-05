"""memory tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
import json
from sqlmodel import select
from ..memory_service import MemoryConflictError, MemoryFrozenError, cas_write_memory
from ..models import MemoryFile, Project
from .contracts import ToolServices

def project_memory_path(project_id,name):
    return f"/memories/projects/{project_id}/{str(name or 'note').strip().replace('/', '_')}.md"


async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "read_memory":
        if not conv.project_id or (args.get("project_id") and args["project_id"] != conv.project_id):
            return "只能读取会话显式绑定项目的共享记忆。", {**detail, "error": "memory_scope_denied"}
        project = session.get(Project, conv.project_id)
        if not project or project.user_id != conv.user_id or project.deleted_at is not None:
            return "项目不存在或不属于当前用户。", {**detail, "error": "memory_scope_denied"}
        path = str(args.get("path") or "")
        if path:
            row = session.get(MemoryFile, path, populate_existing=True)
            if row is None:
                return "记忆文件不存在。", {**detail, "error": "memory_not_found"}
            if not services._shared_memory_eligible(row, conv):
                return "此路径不属于当前项目可读取的共享记忆。", {**detail, "error": "memory_scope_denied"}
            try:
                offset = int(args.get("offset", 0))
                limit = int(args.get("limit", 2000))
                if offset < 0 or not 1 <= limit <= 4000:
                    raise ValueError()
            except (ValueError, TypeError, OverflowError):
                return "offset 须为非负字符位置，limit 须为1至4000。", {**detail, "error": "invalid_memory_page"}
            from ..personal_read_pages import memory_page
            try:
                detail = memory_page(row, args, services._memory_metadata(row))
            except ValueError as exc:
                code = ('memory_version_changed' if str(exc) == 'memory_version_changed' else
                        'invalid_memory_page' if str(exc) == 'invalid_read_page' else 'memory_budget_exceeded')
                return '记忆版本已变化或页面超出预算，请重新核对来源。', {'tool':name,'error':code}
        else:
            rows = list(session.exec(select(MemoryFile).where(
                MemoryFile.path.startswith(f"/memories/projects/{conv.project_id}/"))))
            rows = [row for row in rows if services._shared_memory_eligible(row, conv)]
            rows.sort(key=lambda row: (row.updated_at, row.path), reverse=True)
            from ..personal_read_pages import memory_listing
            try:
                detail = memory_listing(rows, args, services._memory_metadata)
            except ValueError:
                return '记忆列表参数或单项元数据超出预算，请核对路径。', {'tool':name,'error':'invalid_memory_listing'}
        text = json.dumps(detail, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > 6000:
            return "记忆元数据超出返回预算；请缩小页面或检查来源元数据。", {"tool": name, "error": "memory_budget_exceeded"}
        return text, detail

    if name == "write_memory":
        if not project_id:
            return "需要 project_id 才能写记忆。", detail
        mem_name = str(args.get("name") or "note").strip().replace("/", "_")
        content = str(args.get("content") or "").strip()
        if not content:
            return "需要 content 才能写记忆。", detail
        path = project_memory_path(project_id,args.get('name'))
        expected = args.get("expected_hash")
        check_cas = expected is not None or bool(args.get("check_cas"))
        # 读写分离：覆盖「已存在且内容不同」的共享记忆必须带 expected_hash（先 read_memory 取 hash）
        existing = session.get(MemoryFile, path)
        if existing and expected is None and (existing.content or "") != content:
            detail["needs_hash"] = True
            return (
                f"记忆「{mem_name}」已存在且内容不同。为避免覆盖其他 Agent 的写入，"
                f"请带 expected_hash={existing.hash} 重试（当前预览：{(existing.content or '')[:200]}）。",
                detail,
            )
        try:
            result = cas_write_memory(
                session,
                path=path,
                content=content,
                project_id=project_id,
                expected_hash=str(expected) if expected is not None else None,
                check_cas=bool(check_cas),
                actor="assistant",
                source_conversation_id=conv.id,
                change_summary=f"personal_agent write_memory:{mem_name}",
            )
        except MemoryFrozenError:
            return f"记忆「{mem_name}」已锁定，无法写入。", detail
        except MemoryConflictError as exc:
            detail["conflict"] = exc.as_detail()
            return (
                f"记忆并发冲突：{mem_name}。请基于 current_hash={exc.as_detail().get('current_hash')} 重试。"
                f" 当前预览：{(exc.as_detail().get('current_content') or '')[:400]}",
                detail,
            )
        services._log(
            session,
            actor="assistant",
            action="write_memory",
            summary=f"写记忆：{mem_name}",
            project_id=project_id,
            conversation_id=conv.id,
            detail={"path": path, "hash": result.row.hash},
        )
        detail["path"] = path
        detail["hash"] = result.row.hash
        return f"已写入记忆「{mem_name}」（hash={str(result.row.hash or '')[:8]}）。", detail


