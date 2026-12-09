"""Read-only assignments against explicitly granted, indexed notes."""
import json
from asyncio import timeout
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.agents.assignment_context import AssignmentContext, run_assignment
from app.agents.definitions import AgentId, BrainGrant, SourceId
from app.agents.profiles import soul_store
from app.brain.service import BrainService, BrainUnavailable
from app.config import settings
from app.models import ActorContext
from app.security.identity import resolve_actor
from app.storage.connection import connection

router = APIRouter(prefix="/agents/{agent_id}/assignments", tags=["Assignments"])


class AssignmentRequest(BaseModel):
    id: UUID
    thread_id: UUID
    question: str = Field(min_length=3, max_length=2000)
    source_ids: list[SourceId] = Field(min_length=1, max_length=100)


def _agent(agent_id: str) -> dict:
    agent = soul_store.get_agent(agent_id)
    if not agent or not agent.get("enabled", True):
        raise HTTPException(404, "Agent is unavailable.")
    return agent


def _sources(conn, owner_id: str, agent: dict) -> dict:
    grant = BrainGrant.model_validate(agent.get("knowledge_grants", {}).get("brain", {}))
    if grant.mode == "none":
        return {}
    allowed = set(grant.source_ids)
    return {
        row["id"]: dict(row) for row in conn.execute(
            "SELECT id,path,content_hash FROM brain_sources WHERE owner_id=? ORDER BY path", (owner_id,)
        ) if grant.mode == "all_owned" or row["id"] in allowed
    }


def _public(row, sources: dict) -> dict:
    scope = json.loads(row["scope_json"])
    if any(source_id not in sources for source_id in scope):
        return {"id": row["id"], "thread_id": row["thread_id"], "status": "restricted"}
    result = json.loads(row["result_json"]) if row["result_json"] else None
    if result:
        for citation in result["sources"]:
            citation["changed"] = sources[citation["source_id"]]["content_hash"] != citation["content_hash"]
    return {key: row[key] for key in ("id", "thread_id", "question", "status", "created_at")} | {
        "source_ids": list(scope), "result": result,
    }


@router.get("/sources")
def assignment_sources(agent_id: AgentId, actor: ActorContext = Depends(resolve_actor)):
    with connection(settings.poseidon_db_path) as conn:
        return [{"id": item["id"], "path": item["path"]}
                for item in _sources(conn, actor.owner_id, _agent(agent_id)).values()]


@router.get("")
def assignments(agent_id: AgentId, thread_id: UUID | None = None,
                actor: ActorContext = Depends(resolve_actor)):
    agent = _agent(agent_id)
    with connection(settings.poseidon_db_path) as conn:
        sources = _sources(conn, actor.owner_id, agent)
        query = "SELECT * FROM agent_assignments WHERE owner_id=? AND agent_id=?"
        params = [actor.owner_id, agent_id]
        if thread_id:
            query += " AND thread_id=?"
            params.append(str(thread_id))
        return [_public(row, sources) for row in conn.execute(
            query + " ORDER BY rowid DESC LIMIT 50", params
        )]


@router.post("")
async def start_assignment(agent_id: AgentId, req: AssignmentRequest,
                           actor: ActorContext = Depends(resolve_actor)):
    agent = _agent(agent_id)
    request_id, thread_id = str(req.id), str(req.thread_id)
    question = req.question.strip()
    if len(question) < 3:
        raise HTTPException(422, "Enter a question with at least three characters.")
    with connection(settings.poseidon_db_path) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        sources = _sources(conn, actor.owner_id, agent)
        selected = set(req.source_ids)
        if not selected <= sources.keys():
            raise HTTPException(403, "One or more selected notes are unavailable.")
        previous = conn.execute("SELECT * FROM agent_assignments WHERE id=?", (request_id,)).fetchone()
        if previous:
            if (previous["owner_id"], previous["agent_id"], previous["thread_id"], previous["question"],
                    set(json.loads(previous["scope_json"]))) != (
                    actor.owner_id, agent_id, thread_id, question, selected):
                raise HTTPException(409, "That request ID is already in use.")
            return _public(previous, sources)
        history = tuple(row["question"] for row in reversed(conn.execute(
            "SELECT question,scope_json FROM agent_assignments WHERE owner_id=? AND agent_id=? AND thread_id=? "
            "AND status='completed' ORDER BY rowid DESC LIMIT 3", (actor.owner_id, agent_id, thread_id)
        ).fetchall()) if set(json.loads(row["scope_json"])) <= selected)
        context = AssignmentContext(
            request_id=request_id, thread_id=thread_id, owner_id=actor.owner_id, agent_id=agent_id,
            revision=agent.get("revision", ""), instructions=agent.get("personality", ""),
            question=question, source_ids=tuple(sorted(selected)), prior_questions=history,
        )
        conn.execute(
            "INSERT INTO agent_assignments(id,owner_id,agent_id,revision,thread_id,question,scope_json,status) "
            "VALUES (?,?,?,?,?,?,?,'running')",
            (context.request_id, context.owner_id, context.agent_id, context.revision, context.thread_id,
             context.question, json.dumps(context.source_ids)),
        )

    result, status = None, "failed"
    try:
        async with timeout(75):
            brain = BrainService(settings.brain_vault_path, settings.poseidon_db_path)
            result = await run_assignment(context, brain)
        status = "completed"
    except BrainUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "The review failed. Check the agent model and try again.") from exc
    finally:
        with connection(settings.poseidon_db_path) as conn, conn:
            conn.execute("UPDATE agent_assignments SET result_json=?,status=? WHERE id=?",
                         (json.dumps(result) if result else None, status, context.request_id))
    with connection(settings.poseidon_db_path) as conn:
        row = conn.execute("SELECT * FROM agent_assignments WHERE id=?", (context.request_id,)).fetchone()
        return _public(row, _sources(conn, actor.owner_id, _agent(agent_id)))
