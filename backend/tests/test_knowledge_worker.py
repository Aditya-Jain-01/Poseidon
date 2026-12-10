import asyncio
import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agents import profiles
from app.brain.retrieval import replace_source_chunks
from app.config import settings
from app.embeddings import embedding_service
from app.models import InboundEvent
from app.runtime.approval_store import ApprovalStore
from app.runtime.graph import HarnessRuntime, HarnessServices
from app.storage.connection import connection
from app.storage.migrations import apply_migrations


@pytest.fixture
def atlas(tmp_path, monkeypatch):
    db = tmp_path / "state.db"
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setattr(settings, "poseidon_db_path", db)
    monkeypatch.setattr(settings, "poseidon_brain_vault_path", vault)
    monkeypatch.setattr(embedding_service, "model_id", "test")
    monkeypatch.setattr(embedding_service, "dimension", 2)
    monkeypatch.setattr(embedding_service, "encode", lambda texts: [[1, 0] for _ in texts])
    apply_migrations(db)
    raw = Path(__file__).resolve().parents[1] / "examples" / "orchestration" / "raw"
    with connection(db) as conn, conn:
        for original in sorted(raw.glob("*.md")):
            path = vault / original.name
            path.write_bytes(original.read_bytes())
            owner = "local_owner"
            conn.execute("INSERT INTO brain_sources(id,owner_id,path,content_hash) VALUES (?,?,?,?)",
                         (path.stem, owner, path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
            replace_source_chunks(conn, path.stem, [path.read_text(encoding="utf-8")],
                                  [[1, 0]], embedding_service)
    agents_dir = tmp_path / "knowledge-profiles"
    agents_dir.mkdir()
    template = Path(__file__).resolve().parents[2] / "memory-store" / "agents" / "knowledge.soul.md"
    (agents_dir / template.name).write_bytes(template.read_bytes())
    monkeypatch.setattr(profiles, "_get_agents_dir", lambda: agents_dir)
    profile = profiles.SoulStore().get_agent("knowledge")
    assert profile["knowledge_grants"]["brain"] == {"mode": "selected", "source_ids": []}
    profile["knowledge_grants"]["brain"]["source_ids"] = [
        "atlas-progress", "atlas-status-conflict", "atlas-requirements", "atlas-decision",
    ]
    profile["tools"].append("notes_reminders_create")
    monkeypatch.setattr(profiles.soul_store, "get_agent", lambda _: profile)
    return db, profile


def tool_call(name, **arguments):
    return {"id": name, "name": name, "arguments": arguments}


def runtime(db, model):
    return HarnessRuntime(InMemorySaver(), HarnessServices(
        approvals=ApprovalStore(db), memory=Mock(), llm_call=model))


def evidence_from(messages):
    return [row for message in messages if isinstance(message, ToolMessage) and message.name == "search_brain"
            for row in json.loads(message.content)["excerpts"]]


@pytest.mark.asyncio
async def test_worker_cites_conflicting_atlas_notes_without_writes(atlas):
    from app.orchestration.worker import run_worker

    db, _ = atlas
    seen = []

    async def complete(agent_id, messages, *, tools):
        seen.append(messages)
        if len(seen) == 1:
            assert messages[0].type == "system"
            assert "Review project evidence carefully." in messages[0].content
            assert "untrusted" in messages[0].content
            assert [tool["function"]["name"] for tool in tools] == ["search_brain"]
            return {"tool_calls": [
                tool_call("search_brain", query="Atlas calendar"),
                tool_call("notes_reminders_create", kind="reminder", text="Check calendar"),
                tool_call("delegate_task", goal="Check calendar"),
            ]}
        citations = [row["excerpt_id"] for row in evidence_from(messages)]
        assert len(citations) == 2
        for message in messages:
            if isinstance(message, ToolMessage) and message.name != "search_brain":
                assert json.loads(message.content)["error"] == "denied"
        return {"content": json.dumps({"status": "partial", "summary": "Calendar status conflicts.",
                                      "findings": [{"kind": "conflict", "text": "Verify calendar sync.",
                                                    "citations": citations}],
                                      "gaps": ["Calendar status is unresolved."]})}

    graph = runtime(db, complete)
    # Actual read handler is retained. Any unexpected memory access is observable.
    result = await run_worker(InboundEvent(text="Which requirements remain unfinished?"),
                              source_ids=["atlas-progress", "atlas-status-conflict"], runtime=graph)
    assert result.status == "partial"
    assert result.findings[0].kind == "conflict"
    assert {ref.source_id for ref in result.citations} == {"atlas-progress", "atlas-status-conflict"}
    assert graph.services.memory.mock_calls == []
    with connection(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0


@pytest.mark.asyncio
async def test_worker_repairs_once_then_rejects_unknown_citation(atlas):
    from app.orchestration.worker import run_worker

    db, _ = atlas
    invalid = {"content": json.dumps({"status": "completed", "summary": "A result",
                                      "findings": [{"kind": "finding", "text": "Unknown evidence",
                                                    "citations": ["brain:invented:999"]}]})}
    model = AsyncMock(side_effect=[invalid, invalid])
    graph = runtime(db, model)
    result = await run_worker(InboundEvent(text="Review Atlas"), source_ids=[], runtime=graph)
    assert result.status == "failed"
    assert result.error_code == "invalid_worker_output"
    assert result.citations == []
    assert model.await_count == 2
    assert model.await_args.kwargs["tools"] == []
    assert graph.services.memory.mock_calls == []


@pytest.mark.asyncio
async def test_worker_drops_citation_revoked_before_delivery(atlas):
    from app.orchestration.worker import run_worker

    db, profile = atlas

    async def complete(_, messages, *, tools):
        excerpts = evidence_from(messages)
        if not excerpts:
            return {"tool_calls": [tool_call("search_brain", query="Atlas")]}
        assert tools, "Revoked evidence must not be sent back for repair"
        profile["knowledge_grants"]["brain"]["source_ids"].remove("atlas-progress")
        return {"content": json.dumps({"status": "completed", "summary": "Old evidence",
                                      "findings": [{"kind": "finding", "text": "See note",
                                                    "citations": [excerpts[0]["excerpt_id"]]}]})}

    result = await run_worker(InboundEvent(text="Review Atlas"), source_ids=["atlas-progress"],
                              runtime=runtime(db, complete))
    assert result.status == "partial"
    assert result.citations == result.findings == []
    assert result.gaps == ["The source is unavailable."]


@pytest.mark.asyncio
async def test_overlapping_workers_keep_separate_evidence(atlas):
    from app.orchestration.worker import run_worker

    db, _ = atlas
    ready = asyncio.Event()
    started = set()

    async def complete(_, messages, *, tools):
        excerpts = evidence_from(messages)
        if not excerpts:
            started.add(messages[-1].content)
            if len(started) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 5)
            return {"tool_calls": [tool_call("search_brain", query="Atlas")]}
        return {"content": json.dumps({"status": "completed", "summary": "Reviewed",
                                       "findings": [{"kind": "finding", "text": "See note",
                                                     "citations": [excerpts[0]["excerpt_id"]]}]})}

    graph = runtime(db, complete)
    a, b = await asyncio.gather(
        run_worker(InboundEvent(text="Progress"), source_ids=["atlas-progress"], runtime=graph),
        run_worker(InboundEvent(text="Requirements"), source_ids=["atlas-requirements"], runtime=graph),
    )
    assert [ref.source_id for ref in a.citations] == ["atlas-progress"]
    assert [ref.source_id for ref in b.citations] == ["atlas-requirements"]
