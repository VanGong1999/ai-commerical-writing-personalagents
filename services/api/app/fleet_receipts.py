"""Resolve immutable member identities and the single human merge decision."""
from fastapi import HTTPException


def member_for_receipt(reports, patch):
    fields = {key: getattr(patch, key) for key in ("index", "name", "runId", "jobId")
              if getattr(patch, key) is not None}
    if not fields:
        raise HTTPException(400, "member not found in fleet")
    matches = [row for row in reports if all(row.get(k) == v for k, v in fields.items())]
    if len(matches) != 1:
        raise HTTPException(409 if len(fields) > 1 else 400, "fleet member identity mismatch")
    return matches[0]


def existing_merge_decision(state, accept):
    prior = state.get("humanMerge")
    if prior:
        if prior.get("accepted") != accept:
            raise HTTPException(409, "fleet merge already decided")
        return True
    if (state.get("mergePolicy") != "human" or not state.get("awaitingHumanMerge")
            or not state.get("reports") or any(r.get("status") != "done" for r in state["reports"])):
        raise HTTPException(400, "fleet is not awaiting human merge")
    return False
