"""delegation tool capability. Turn ownership and dispatch stay centralized."""
from __future__ import annotations
from fastapi import HTTPException
from ..agent_colleagues import FORMAT_LABEL
from ..memory_service import _cjk_bigrams
from ..models import Project
from .catalog import _SUBAGENT_ROLE_AGENT
from .contracts import ToolServices

async def execute(name,args,session,conv,*,project_id,detail,services: ToolServices):
    if name == "run_agent":
        instruction = str(args.get("instruction") or "")
        project = session.get(Project, project_id) if project_id else None
        if not project:
            return "需要先有项目才能运行 Agent。", detail
        agent_id = str(args.get("agent_id") or "")
        detected = services._detect_agent(instruction)
        resolved = agent_id or (detected[0] if detected else "")
        if not resolved:
            return "没有识别到要运行哪个创作 Agent，请说清楚（核心梗/大纲/人设/正文/去AI味）。", detail
        label = detected[1] if detected and detected[0] == resolved else resolved
        persona = label
        try:
            from ..routers.agents_catalog import _load_agent_catalog

            for a in _load_agent_catalog():
                if a.get("id") == resolved:
                    persona = a.get("persona") or a.get("name") or label
                    label = f"{persona} · {a.get('name') or resolved}"
                    break
        except Exception:  # noqa: BLE001
            pass
        info = services._trigger_agent(session, project, resolved, label, instruction, conversation_id=conv.id,parent_run_id=args.get('parent_run_id'))
        services._log(session, actor="assistant", action="run_agent", summary=f"在「{project.title}」运行 {label}", project_id=project.id, conversation_id=conv.id, detail=info)
        detail.update(info)
        detail["project"] = project.title
        detail["persona"] = persona
        detail["label"] = label
        detail["agent_id"] = resolved
        return f"已安排「{persona}」在《{project.title}》工作（run_id={info['run_id']}）。", detail

    if name == "create_fleet":
        goal = str(args.get("goal") or "")
        raw_members = args.get("members") or []
        if not project_id:
            return "需要 project_id 才能创建 fleet。", detail
        from ..routers.agents_catalog import MAX_FLEET_MEMBERS, FleetCreateIn, FleetMemberIn, create_fleet_impl
        if not isinstance(raw_members, list) or not raw_members:
            return "需要 members（成员姓名、agent_id、task 列表）才能创建 fleet。", detail
        if len(raw_members) > MAX_FLEET_MEMBERS:
            return f"fleet 最多 {MAX_FLEET_MEMBERS} 名成员，请拆分任务；没有创建任何成员。", detail
        members = []
        for index, member in enumerate(raw_members):
            if isinstance(member, str):
                # Existing conversations may still send the old string[] schema.
                members.append(FleetMemberIn(name=f"{member} · {index + 1}", task=goal, agentId=member))
            elif isinstance(member, dict) and all(str(member.get(k) or "").strip() for k in ("name", "task")) and (member.get("agent_id") or member.get("agentId")):
                members.append(FleetMemberIn(name=member["name"], task=member["task"],
                    agentId=member.get("agent_id") or member.get("agentId"), workdir=member.get("workdir")))
            else:
                return f"第 {index + 1} 名成员需要 name、agent_id 和 task；没有创建任何成员。", detail
        mode = args.get("mode") or "union"
        if mode not in {"union", "ordered", "synthesis"}:
            return "mode 必须为 union、ordered 或 synthesis。", detail
        body = FleetCreateIn(project_id=project_id, mode=mode, mergePolicy="human", members=members)
        try:
            res = create_fleet_impl(session, body, conversation_id=conv.id)
        except HTTPException as exc:
            return f"无法创建 fleet：{exc.detail}", detail
        services._log(session, actor="assistant", action="create_fleet", summary=f"创建 fleet：{goal}", project_id=project_id, conversation_id=conv.id, detail={"fleet_id": res.get("fleetId")})
        detail.update(res)
        return f"已创建 fleet（{res.get('fleetId')}，{len(members)} 名成员）。", detail

    if name == "subagent_spawn":
        role = str(args.get("role") or "worker")
        task = str(args.get("task") or "")
        project = session.get(Project, project_id) if project_id else None
        if not project:
            return "需要项目才能起子智能体。", detail
        agent_id = _SUBAGENT_ROLE_AGENT.get(role, "orch.batch_writer")
        info = services._trigger_agent(session, project, agent_id, f"子智能体·{role}", task, conversation_id=conv.id)
        services._log(session, actor="assistant", action="run_agent", summary=f"起子智能体 {role}：{task[:40]}", project_id=project.id, conversation_id=conv.id, detail=info)
        detail.update(info)
        detail["role"] = role
        return f"已委托 worker 起子智能体（{role}→{agent_id}）。", detail

    if name in {"list_agents", "search_agents"}:
        from ..routers.agents_catalog import _load_agent_catalog
        from ..knowledge_colleague import catalog as role_catalog
        catalog = role_catalog(session, project_id, conv.user_id)
        from .confirmations.dispatch import current_scope
        from .confirmations.authority import agent_id_allowed
        scope = current_scope()
        if scope and scope['actor'] is not None:
            catalog = [entry for entry in catalog
                       if agent_id_allowed(entry.get('id',''), scope['actor'].allowed_agent_ids)]
        query = str(args.get("query") or "").strip().lower()
        limit = int(args.get("limit") or 15)
        limit = max(1, min(40, limit))
        scored = []
        for a in catalog:
            hay = f"{a.get('id','')} {a.get('name','')} {a.get('summary','')} {' '.join(a.get('formats') or [])}".lower()
            hay += " " + " ".join(FORMAT_LABEL.get(code, "") for code in a.get("formats") or [])
            if query:
                words = [w for w in query.split() if w]
                terms = set(words + _cjk_bigrams(words))
                team = str(a.get("team") or "").lower()
                score = sum(4 * (term in hay) + (term in team) for term in terms)
                score += 1000 * (query == str(a.get("id")).lower())
                score += 100 * (query == str(a.get("name")).lower())
                if score <= 0:
                    continue
            else:
                score = 1
            scored.append((score, a))
        scored.sort(key=lambda x: -x[0])
        picked = [a for _, a in scored[:limit]]
        detail["agents"] = [
            {"id": a.get("id"), "name": a.get("name"), "formats": a.get("formats"), "summary": a.get("summary")}
            for a in picked
        ]
        if not picked:
            return f"没有匹配「{query}」的 Agent。下一步：换关键词，或直接 run_agent 用自然语言指令。", detail
        lines = [f"{a.get('id')}（{a.get('name') or ''}） 适用 {','.join(a.get('formats') or ['*'])}：{str(a.get('summary') or '')[:40]}" for a in picked]
        return f"Agent 命中 {len(picked)}/{len(catalog)}：" + "；".join(lines), detail

    if name == "get_stage_graph":
        from ..routers.agents_catalog import _load_stage_graphs
        value = str(args.get("format") or "").strip()
        labels = {label: code for code, label in FORMAT_LABEL.items() if code != "*"}
        fmt = labels.get(value, value)
        if fmt not in labels.values():
            return f"未知体裁，可选：{', '.join(labels.values())}", {**detail, "error": "unknown_format", "choices": list(labels.values())}
        graphs = _load_stage_graphs()
        graph = graphs.get(fmt) or []
        detail["stages"] = graph
        steps = " → ".join(s.get("id", "") for s in graph)
        return f"{fmt} 阶段图：{steps}", detail


