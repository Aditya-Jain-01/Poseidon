import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.profiles import soul_store
from app.brain.retrieval import replace_source_chunks
from app.config import settings
from app.embeddings import embedding_service
from app.memory.episodic_store import EpisodicStore
from app.memory.semantic_store import SemanticStore
from app.models import InboundEvent
from app.runtime.approval_store import ApprovalStore
from app.runtime.graph import HarnessRuntime, HarnessServices
from app.storage.connection import connection
from app.storage.migrations import apply_migrations


@pytest.fixture
def evidence(tmp_path, monkeypatch):
    db = tmp_path / "state.db"
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setattr(settings, "poseidon_db_path", db)
    monkeypatch.setattr(settings, "poseidon_brain_vault_path", vault)
    dimension = settings.poseidon_embedding_dim

    def vector(text):
        return ([1, 0] if "Atlas" in text else [0, 1]) + [0] * (dimension - 2)

    embedder = SimpleNamespace(model_id="test", dimension=dimension,
                               encode=lambda texts: [vector(text) for text in texts], embed_text=vector)
    for attr in ("model_id", "dimension", "encode", "embed_text"):
        monkeypatch.setattr(embedding_service, attr, getattr(embedder, attr))
    apply_migrations(db, dimension)
    with connection(db) as conn, conn:
        for name, owner in [("allowed", "local_owner"), ("private", "local_owner"),
                            ("foreign", "other"), ("deleted", "local_owner"), ("unindexed", "local_owner")]:
            path = vault / f"{name}.md"
            content = f"Atlas {name}"
            path.write_text(content, encoding="utf-8")
            conn.execute("INSERT INTO brain_sources(id,owner_id,path,content_hash) VALUES (?,?,?,?)",
                         (name, owner, path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
            if name != "unindexed":
                replace_source_chunks(conn, name, [content], [vector(content)], embedder)
    (vault / "deleted.md").unlink()
    facts = SemanticStore(db)
    episodes = EpisodicStore(db, embed_svc=embedder)
    facts.add_fact("local_owner", "Atlas prefers short briefs.")
    facts.add_fact("other", "Atlas foreign fact.")
    own_episode = episodes.log_event("local_owner", "user", "Local planning episode")
    for _ in range(21):
        episodes.log_event("other", "user", "Atlas foreign episode")
    with connection(db, vectors=True) as conn:
        assert conn.execute("SELECT COUNT(*) FROM vec_episodes").fetchone()[0] == 22
    profile = {"enabled": True, "personality": "Review Atlas", "tools": [
        "search_brain", "search_facts", "search_episodes"], "knowledge_grants": {
        "brain": {"mode": "selected", "source_ids": ["allowed", "foreign", "deleted"]}}}
    monkeypatch.setattr(soul_store, "get_agent", lambda _: profile)
    return db, profile, own_episode


async def search(runtime, run_id, *, selection=None, after_snapshot=None):
    from app.runtime.graph import _initial_state

    state = _initial_state(InboundEvent(text="Review Atlas"), run_id, "reviewer", runtime.services,
                           mode="worker", brain_source_ids=selection)
    if after_snapshot:
        after_snapshot()
    result = await runtime.graph.ainvoke(state, runtime.config(run_id))
    return {m.name: json.loads(m.content) for m in result["messages"] if isinstance(m, ToolMessage)}


def make_runtime(db, *tools):
    calls = [{"id": f"call-{tool}", "name": tool, "arguments": {"query": "Atlas"}} for tool in tools]
    model = AsyncMock(side_effect=[{"tool_calls": calls}, {"content": "Reviewed"}])
    return HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(db), llm_call=model))


@pytest.mark.asyncio
async def test_worker_searches_only_authorized_evidence(evidence):
    db, profile, own_episode = evidence
    runtime = make_runtime(db, "search_brain", "search_facts", "search_episodes")
    results = await search(runtime, "brain-only")
    assert [(item["source_id"], item["excerpt"]) for item in results["search_brain"]["excerpts"]] == [
        ("allowed", "Atlas allowed")]
    assert results["search_facts"] == results["search_episodes"] == {"excerpts": []}

    profile["knowledge_grants"].update(facts=True, episodes=True)
    runtime = make_runtime(db, "search_facts", "search_episodes")
    results = await search(runtime, "memory")
    assert [item["excerpt"] for item in results["search_facts"]["excerpts"]] == ["Atlas prefers short briefs."]
    assert [item["source_id"] for item in results["search_episodes"]["excerpts"]] == [str(own_episode)]


@pytest.mark.asyncio
async def test_brain_search_honors_task_scope_revocation_and_missing_index(evidence):
    db, profile, _ = evidence
    profile["knowledge_grants"]["brain"] = {"mode": "all_owned"}
    narrowed = await search(make_runtime(db, "search_brain"), "narrow",
                            selection=["deleted", "foreign"])
    assert narrowed["search_brain"] == {"excerpts": []}
    unavailable = await search(make_runtime(db, "search_brain"), "unindexed", selection=["unindexed"])
    assert unavailable["search_brain"]["error"] == "retrieval_unavailable"
    revoked = await search(make_runtime(db, "search_brain"), "revoked",
                           after_snapshot=lambda: profile["knowledge_grants"].update(brain={"mode": "none"}))
    assert revoked["search_brain"] == {"excerpts": []}
