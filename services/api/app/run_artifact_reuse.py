"""Bind explicit reuse to available project versions at submission time."""
from fastapi import HTTPException
from sqlmodel import Session, select
from .models import Artifact


def bind_reuse_versions(session: Session, project_id: str | None, input_json: dict) -> dict:
    if 'reuseArtifactIds' not in input_json and 'reuseArtifactVersions' not in input_json:
        return input_json
    ids = input_json.get('reuseArtifactIds', [])
    if (not isinstance(ids, list) or len(ids) > 100
            or any(not isinstance(i, str) or not i.strip() for i in ids)
            or len(set(ids)) != len(ids)):
        raise HTTPException(422, {'code': 'invalid_reuse_selection', 'message': '请选择最多100个不同的有效产物 ID'})
    expected = input_json.get('reuseArtifactVersions')
    if 'reuseArtifactVersions' in input_json and (
        not isinstance(expected, dict) or set(expected) != set(ids)
        or any(type(v) is not int or v < 1 for v in expected.values())
    ):
        raise HTTPException(422, {'code': 'invalid_reuse_selection', 'message': '产物 ID 与明确版本必须一一对应'})
    versions = {}
    if ids:
        rows = session.exec(select(Artifact).where(Artifact.project_id == project_id, Artifact.id.in_(ids))
                            .execution_options(populate_existing=True)).all()
        by_id = {row.id: row for row in rows}
        for identity in ids:
            row = by_id.get(identity)
            if (not row or row.deleted_at or row.status in {'archived', 'rejected'}
                    or expected is not None and row.version != expected[identity]):
                raise HTTPException(409, {'code': 'reuse_selection_changed', 'message': '所选产物不存在、不可用或版本已变化，请重新选择'})
            versions[identity] = row.version
    return {**input_json, 'reuseArtifactIds': list(ids), 'reuseArtifactVersions': versions}
