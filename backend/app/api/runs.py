"""Trajectory and Audit/Gateway REST API adapter.

Exposes execution telemetry recorded by TrajectoryStore and durable ledger events.
"""

from __future__ import annotations

from typing import Any
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated
from app.agents.definitions import SourceId
from app.config import settings
from app.models import ConversationKey, Identifier, InboundEvent
from app.orchestration.store import TaskConflict
from app.runtime.trajectory import trajectory_store
from app.security.audit import audit_service
from app.models import ActorContext
from app.security.identity import resolve_actor

router = APIRouter(tags=["Trajectory", "Audit", "Gateway"])


class TeamRequest(BaseModel):
    request_id: Identifier
    thread_id: Identifier
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    source_ids: list[SourceId] | None = Field(default=None, max_length=100)


def _team_runner(request: Request):
    if not settings.poseidon_team_enabled:
        raise HTTPException(404, "Team mode is unavailable.")
    runner = getattr(request.app.state, "team_runner", None)
    if runner is None:
        raise HTTPException(503, "Team runtime is unavailable.")
    return runner


@router.post("/runs/team", status_code=202)
async def start_team_run(req: TeamRequest, request: Request, actor: ActorContext = Depends(resolve_actor)):
    runner = _team_runner(request)
    event = InboundEvent(actor=actor, conversation_key=ConversationKey(
        owner_id=actor.owner_id, channel="web", channel_account_id="local_browser", thread_id=req.thread_id,
    ), text=req.text)
    try:
        run_id = runner.store.admit(event, req.request_id, source_ids=req.source_ids)
    except TaskConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    runner.schedule(run_id)
    return {"run_id": run_id, "status": runner.store.root(run_id)["status"]}


def _owned_team_run(run_id, request, actor):
    runner = _team_runner(request)
    try:
        root = runner.store.root(run_id)
    except KeyError as exc:
        raise HTTPException(404, "Team run not found.") from exc
    if root["owner_id"] != actor.owner_id:
        raise HTTPException(404, "Team run not found.")
    return runner, root


@router.get("/runs/{run_id}/team")
async def get_team_run(run_id: Identifier, request: Request, actor: ActorContext = Depends(resolve_actor)):
    runner, root = _owned_team_run(run_id, request, actor)
    approval = None
    if root["status"] == "awaiting_approval":
        root, approval, _ = runner.actions.snapshot(run_id)
    result = json.loads(root["result_json"]) if root["result_json"] else {}
    changed = bool(result.get("reply") and runner.evidence_changed(run_id))
    status = "partial" if changed and root["status"] in {"completed", "partial"} else root["status"]
    return {"run_id": run_id, "status": status,
            "reply": "Previously cited evidence is unavailable." if changed else result.get("reply"),
            "error": result.get("error"), "children": runner.snapshot_children(run_id),
            "approval": approval, "receipts": list(result.get("receipts", {}).values())}


@router.post("/runs/{run_id}/cancel")
async def cancel_team_run(run_id: Identifier, request: Request, actor: ActorContext = Depends(resolve_actor)):
    runner, _ = _owned_team_run(run_id, request, actor)
    runner.cancel(run_id)
    return await get_team_run(run_id, request, actor)


@router.get("/runs/{run_id}/trajectory")
async def get_run_trajectory(run_id: str) -> dict[str, Any]:
    """Retrieve granular recorded execution steps for a specific run_id."""
    steps = trajectory_store.get(run_id)
    return {
        "run_id": run_id,
        "count": len(steps),
        "steps": steps,
    }


@router.get("/gateway/events")
@router.get("/audit/events")
async def get_gateway_events(
    channel: str | None = Query(None),
    run_id: str | None = Query(None),
    direction: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    """Retrieve durable gateway/audit events from the SQLite ledger."""
    events = audit_service.query_events(
        owner_id=actor.owner_id,
        channel=channel,
        run_id=run_id,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    return {
        "count": len(events),
        "events": events,
    }


@router.delete("/audit/events")
async def delete_audit_events(
    actor: ActorContext = Depends(resolve_actor),
) -> dict[str, Any]:
    """Owner-initiated audit event deletion."""
    deleted_count = audit_service.delete_events(actor.owner_id)
    return {
        "status": "deleted",
        "count": deleted_count,
    }
