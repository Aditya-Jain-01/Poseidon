"""Read evidence through both the run's grant and the current profile."""

import sqlite3

from app.agents.definitions import KnowledgeGrants
from app.agents.profiles import soul_store
from app.brain.retrieval import read_current_source, search_passages
from app.config import settings
from app.embeddings import EmbeddingUnavailable, embedding_service
from app.memory.episodic_store import EpisodicStore
from app.memory.semantic_store import SemanticStore
from app.models import ToolExecutionContext
from app.storage.connection import connection


LIMIT = 5
EXCERPT_CHARS = 1600


def _grants(context: ToolExecutionContext) -> tuple[KnowledgeGrants, KnowledgeGrants]:
    snapshot = KnowledgeGrants.model_validate(context.knowledge_grants)
    if context.is_preview:
        return snapshot, snapshot
    profile = soul_store.get_agent(context.agent_id)
    current = profile.get("knowledge_grants", {}) if profile and profile.get("enabled", True) else {}
    return snapshot, KnowledgeGrants.model_validate(current)


def _excerpt(kind, source_id, excerpt, *, part=None, **freshness):
    ref = f"{kind}:{source_id}" if part is None else f"{kind}:{source_id}:{part}"
    return {"kind": kind, "source_id": str(source_id), "excerpt_id": ref,
            "excerpt": excerpt[:EXCERPT_CHARS], **freshness}


def _unavailable():
    return {"excerpts": [], "error": "retrieval_unavailable"}


def _brain_selection(context: ToolExecutionContext) -> set[str] | None:
    snapshot, current = _grants(context)
    if "none" in (snapshot.brain.mode, current.brain.mode):
        return set()
    filters = [set(grant.source_ids) for grant in (snapshot.brain, current.brain)
               if grant.mode == "selected"]
    if context.brain_source_ids is not None:
        filters.append(set(context.brain_source_ids))
    return set.intersection(*filters) if filters else None


def brain_citation_current(context: ToolExecutionContext, source_id: str, content_hash: str) -> bool:
    selection = _brain_selection(context)
    if selection is not None and source_id not in selection:
        return False
    with connection(settings.poseidon_db_path) as conn:
        row = conn.execute("SELECT path FROM brain_sources WHERE id=? AND owner_id=? AND content_hash=?",
                           (source_id, context.actor.owner_id, content_hash)).fetchone()
    return bool(row and read_current_source(settings.brain_vault_path, row["path"], content_hash) is not None)


def memory_citation_current(context: ToolExecutionContext, kind: str, source_id: str) -> bool:
    snapshot, current = _grants(context)
    if kind == "fact" and snapshot.facts and current.facts:
        query = "SELECT 1 FROM semantic_facts WHERE id=? AND user_id=? AND active=1"
    elif kind == "episode" and snapshot.episodes and current.episodes:
        query = "SELECT 1 FROM episodic_events WHERE id=? AND user_id=?"
    else:
        return False
    with connection(settings.poseidon_db_path) as conn:
        return conn.execute(query, (source_id, context.actor.owner_id)).fetchone() is not None


def search_brain(query: str, *, execution_context: ToolExecutionContext) -> dict:
    selection = _brain_selection(execution_context)
    if selection == set():
        return {"excerpts": []}
    owner = execution_context.actor.owner_id
    try:
        with connection(settings.poseidon_db_path) as conn:
            owned = {row["id"] for row in conn.execute(
                "SELECT id FROM brain_sources WHERE owner_id=?", (owner,))}
        selected = sorted(owned if selection is None else owned & selection)
        # None is the equivalent unrestricted-within-owner scope, and avoids
        # binding the entire vault's source inventory as SQL parameters.
        rows = search_passages(settings.poseidon_db_path, settings.brain_vault_path, owner, query,
                               embedding_service, source_ids=selected if selection is not None or not owned else None,
                               require_index=True)
    except (EmbeddingUnavailable, sqlite3.Error, OSError):
        return _unavailable()
    return {"excerpts": [
        _excerpt("brain", row["source_id"], row["evidence"], part=row["chunk_id"],
                 content_hash=row["content_hash"])
        for row in rows[:LIMIT]
    ]}


def search_facts(query: str, *, execution_context: ToolExecutionContext) -> dict:
    snapshot, current = _grants(execution_context)
    if not (snapshot.facts and current.facts):
        return {"excerpts": []}
    try:
        rows = SemanticStore().retrieve(execution_context.actor.owner_id, query, limit=LIMIT)
    except sqlite3.Error:
        return _unavailable()
    return {"excerpts": [
        _excerpt("fact", row["id"], row["fact"], updated_at=row["updated_at"]) for row in rows
    ]}


def search_episodes(query: str, *, execution_context: ToolExecutionContext) -> dict:
    snapshot, current = _grants(execution_context)
    if not (snapshot.episodes and current.episodes):
        return {"excerpts": []}
    try:
        rows = EpisodicStore(embed_svc=embedding_service).search_relevant(
            execution_context.actor.owner_id, query, limit=LIMIT)
    except (EmbeddingUnavailable, sqlite3.Error):
        return _unavailable()
    return {"excerpts": [
        _excerpt("episode", row["id"], row["content"], created_at=row["created_at"]) for row in rows
    ]}
