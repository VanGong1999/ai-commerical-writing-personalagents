"""Validate the full graph before any group, project, subscription or job is written."""
from graphlib import CycleError, TopologicalSorter

from fastapi import HTTPException

from .knowledge_colleague import owned_project
from .models import AgentRun, new_id


def resolve_dependencies(session, tasks, owner):
    if not isinstance(tasks, list) or not tasks:
        raise HTTPException(422, "任务组需要至少一个任务")
    ids = [new_id() for _ in tasks]
    edges = []
    graph = TopologicalSorter()
    for i, item in enumerate(tasks):
        if not isinstance(item, dict):
            raise HTTPException(422, f"任务 {i} 格式无效")
        project = item.get("project_id") or item.get("projectId")
        title = item.get("new_project_title") or item.get("newProjectTitle")
        if not project and not str(title or "").strip():
            raise HTTPException(422, f"任务 {i} 缺少项目或新项目名称")
        deps = item.get("depends_on", item.get("dependsOn", []))
        if not isinstance(deps, list):
            raise HTTPException(422, f"任务 {i} 的依赖必须是数组")
        resolved = {}
        for dep in deps:
            if isinstance(dep, str) and dep.isascii() and dep.isdecimal() and len(dep) < 16:
                dep = int(dep)
            if type(dep) is int and 0 <= dep < len(ids):
                resolved[ids[dep]] = None
            elif isinstance(dep, str) and dep and not dep.isdecimal():
                run = session.get(AgentRun, dep)
                if not run:
                    raise HTTPException(422, f"任务 {i} 的前置运行不存在")
                owned_project(session, run.project_id, owner)
                resolved[dep] = None
            else:
                raise HTTPException(422, f"任务 {i} 的依赖序号无效，从 0 开始")
        edges.append(list(resolved))
        graph.add(ids[i], *resolved)
    try:
        graph.prepare()
    except CycleError as exc:
        raise HTTPException(422, "任务组存在循环依赖，请检查 depends_on") from exc
    return ids, edges
