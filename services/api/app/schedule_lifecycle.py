"""Resolve project ownership of schedule, event, trust, and follow-up routines."""
from __future__ import annotations

from sqlmodel import Session
from .models import Conversation, ScheduledTask
from .project_lifecycle import guard_project_write


def schedule_project_scopes(session: Session, task: ScheduledTask) -> set[str]:
    scopes: set[str] = set()

    def inspect(value):
        if isinstance(value, list):
            for item in value:
                inspect(item)
        elif isinstance(value, dict):
            for key, item in value.items():
                if key in {'project_id', 'projectId'} and isinstance(item, str) and item:
                    scopes.add(item)
                elif key in {'project_ids', 'projectIds'} and isinstance(item, list):
                    scopes.update(x for x in item if isinstance(x, str) and x)
                elif key in {'conversation_id', 'conversationId'} and isinstance(item, str):
                    if item.startswith('project:'):
                        scopes.add(item.removeprefix('project:'))
                    else:
                        conversation = session.get(Conversation, item)
                        if conversation and conversation.project_id:
                            scopes.add(conversation.project_id)
                inspect(item)

    inspect(task.payload_template or {})
    inspect(task.event_filter or {})
    if task.owner_scope.startswith(('project:', 'project.')):
        scopes.add(task.owner_scope[8:])
    return scopes


def guard_schedule_activation(session: Session, task: ScheduledTask) -> None:
    for project_id in sorted(schedule_project_scopes(session, task)):
        guard_project_write(session, project_id, allow_missing=True)
