import hashlib
import json
import asyncio
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import assignments
from app.brain.retrieval import replace_source_chunks
from app.brain import service
from app.config import settings
from app.main import app
from app.storage.connection import connection
from app.storage.migrations import apply_migrations


def _setup_assignment_sources(tmp_path, monkeypatch, source_texts):
    db = tmp_path / "state.db"
    vault = tmp_path / "vault"
    monkeypatch.setattr(settings, "poseidon_db_path", db)
    monkeypatch.setattr(settings, "poseidon_brain_vault_path", vault)
    apply_migrations(db)
    vault.mkdir()
    embedder = SimpleNamespace(model_id="test", dimension=2, encode=lambda _: [[1, 0]])
    monkeypatch.setattr(service, "embedding_service", embedder)
    with connection(db) as conn, conn:
        for source_id, content in source_texts.items():
            path = vault / f"{source_id}.md"
            path.write_text(content, encoding="utf-8")
            conn.execute("INSERT INTO brain_sources(id,owner_id,path,content_hash) VALUES (?,?,?,?)",
                         (source_id, "local_owner", path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
            replace_source_chunks(conn, source_id, [content], [[1, 0]], embedder)
    agent = {"id": "reviewer", "revision": "first", "personality": "First style",
             "knowledge_grants": {"brain": {"mode": "all_owned"}}}
    monkeypatch.setattr(assignments.soul_store, "get_agent", lambda _: agent)
    return db, agent


def _answer(text):
    raw = json.dumps({"answer": text, "citations": [1], "abstained": False})
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=raw))])


@pytest.mark.asyncio
async def test_assignment_context_is_immutable_and_passes_snapshotted_inputs():
    from app.agents.assignment_context import AssignmentContext, run_assignment

    context = AssignmentContext(
        request_id="request", thread_id="thread", owner_id="local_owner", agent_id="reviewer",
        revision="first", instructions="First style", question="Review alpha",
        source_ids=("alpha",), prior_questions=("seed alpha",))
    with pytest.raises(FrozenInstanceError):
        context.instructions = "Changed style"

    class RecordingBrain:
        async def query(self, owner_id, question, **kwargs):
            assert owner_id == "local_owner"
            assert question == "Review alpha"
            assert kwargs == {"source_ids": ["alpha"], "agent_id": "reviewer",
                              "instructions": "First style",
                              "history": [{"question": "seed alpha"}]}
            return {"answer": "Reviewed"}

    assert await run_assignment(context, RecordingBrain()) == {"answer": "Reviewed"}


def test_assignment_service_construction_failure_is_saved(tmp_path, monkeypatch):
    _setup_assignment_sources(tmp_path, monkeypatch, {"alpha": "Atlas alpha review."})

    def unavailable(*args):
        raise RuntimeError("fixture setup failed")

    monkeypatch.setattr(assignments, "BrainService", unavailable)
    client = TestClient(app, client=("127.0.0.1", 50000), raise_server_exceptions=False)
    payload = {"id": str(uuid4()), "thread_id": str(uuid4()),
               "question": "Review Atlas alpha", "source_ids": ["alpha"]}
    response = client.post("/agents/reviewer/assignments", json=payload)
    assert response.status_code == 502
    rows = client.get("/agents/reviewer/assignments", params={"thread_id": payload["thread_id"]}).json()
    assert len(rows) == 1
    assert rows[0]["id"] == payload["id"]
    assert rows[0]["status"] == "failed"
    assert rows[0]["result"] is None


@pytest.mark.asyncio
async def test_overlapping_assignments_keep_context_and_deduplicate_replay(tmp_path, monkeypatch):
    db, agent = _setup_assignment_sources(tmp_path, monkeypatch, {
        "alpha": "Atlas alpha review.", "beta": "Atlas beta review."})
    arrivals = {"follow A": asyncio.Event(), "follow B": asyncio.Event()}
    releases = {"follow A": asyncio.Event(), "follow B": asyncio.Event()}
    captured = []

    async def complete(**kwargs):
        payload = json.loads(kwargs["messages"][-1]["content"])
        captured.append(payload)
        question = payload["question"]
        if question in arrivals:
            arrivals[question].set()
            await releases[question].wait()
        return _answer(f"Answer for {question}")

    model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))
    monkeypatch.setattr(service, "_brain_model", lambda agent_id: (model, "test"))
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
    path = "/agents/reviewer/assignments"
    thread_a, thread_b = str(uuid4()), str(uuid4())
    tasks = []
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        async def post(question, source_id, thread_id, request_id=None):
            payload = {"id": request_id or str(uuid4()), "thread_id": thread_id,
                       "question": question, "source_ids": [source_id]}
            return payload, await client.post(path, json=payload)

        _, seeded_a = await post("seed alpha", "alpha", thread_a)
        _, seeded_b = await post("seed beta", "beta", thread_b)
        assert seeded_a.status_code == seeded_b.status_code == 200
        payload_a = {"id": str(uuid4()), "thread_id": thread_a,
                     "question": "follow A", "source_ids": ["alpha"]}
        payload_b = {"id": str(uuid4()), "thread_id": thread_b,
                     "question": "follow B", "source_ids": ["beta"]}
        try:
            task_a = asyncio.create_task(client.post(path, json=payload_a))
            tasks.append(task_a)
            await asyncio.wait_for(arrivals["follow A"].wait(), 10)
            agent.update(revision="second", personality="Second style")
            task_b = asyncio.create_task(client.post(path, json=payload_b))
            tasks.append(task_b)
            await asyncio.wait_for(arrivals["follow B"].wait(), 10)
            replay = await client.post(path, json=payload_a)
            assert replay.status_code == 200
            assert replay.json()["id"] == payload_a["id"]
            assert replay.json()["status"] == "running"
            assert sum(item["question"] == "follow A" for item in captured) == 1
            conflict = await client.post(path, json=payload_a | {"question": "different question"})
            assert conflict.status_code == 409
            releases["follow B"].set()
            response_b = await asyncio.wait_for(task_b, 10)
            releases["follow A"].set()
            response_a = await asyncio.wait_for(task_a, 10)
            assert response_a.status_code == response_b.status_code == 200
            completed_replay = await client.post(path, json=payload_a)
            assert completed_replay.json() == response_a.json()
            assert sum(item["question"] == "follow A" for item in captured) == 1
            follow_a = next(item for item in captured if item["question"] == "follow A")
            follow_b = next(item for item in captured if item["question"] == "follow B")
            assert [item["source_id"] for item in follow_a["excerpts"]] == ["alpha"]
            assert [item["source_id"] for item in follow_b["excerpts"]] == ["beta"]
            assert follow_a["prior_questions"] == [{"question": "seed alpha"}]
            assert follow_b["prior_questions"] == [{"question": "seed beta"}]
            assert follow_a["review_style"] == "First style"
            assert follow_b["review_style"] == "Second style"
            for payload, expected_source in [(payload_a, "alpha"), (payload_b, "beta")]:
                rows = (await client.get(path, params={"thread_id": payload["thread_id"]})).json()
                row = next(item for item in rows if item["id"] == payload["id"])
                assert row["result"]["answer"] == f"Answer for {payload['question']}"
                assert row["result"]["sources"][0]["source_id"] == expected_source
            with connection(db) as conn:
                revisions = {row["id"]: row["revision"] for row in conn.execute(
                    "SELECT id,revision FROM agent_assignments WHERE id IN (?,?)",
                    (payload_a["id"], payload_b["id"]))}
            assert revisions == {payload_a["id"]: "first", payload_b["id"]: "second"}
        finally:
            for release in releases.values():
                release.set()
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


@pytest.mark.asyncio
async def test_follow_up_excludes_prior_question_with_broader_scope(tmp_path, monkeypatch):
    _setup_assignment_sources(tmp_path, monkeypatch, {
        "alpha": "Atlas alpha review.", "beta": "Atlas beta review."})
    captured = []

    async def complete(**kwargs):
        payload = json.loads(kwargs["messages"][-1]["content"])
        captured.append(payload)
        return _answer("Reviewed")

    model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))
    monkeypatch.setattr(service, "_brain_model", lambda agent_id: (model, "test"))
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        thread_id = str(uuid4())
        path = "/agents/reviewer/assignments"
        broad = {"id": str(uuid4()), "thread_id": thread_id,
                 "question": "review both notes", "source_ids": ["alpha", "beta"]}
        narrow = {"id": str(uuid4()), "thread_id": thread_id,
                  "question": "review alpha only", "source_ids": ["alpha"]}
        assert (await client.post(path, json=broad)).status_code == 200
        assert (await client.post(path, json=narrow)).status_code == 200
    assert captured[-1]["prior_questions"] == []
    assert [item["source_id"] for item in captured[-1]["excerpts"]] == ["alpha"]


def test_assignment_scopes_evidence_persists_and_rechecks_grants(tmp_path, monkeypatch):
    db = tmp_path / "state.db"
    vault = tmp_path / "vault"
    monkeypatch.setattr(settings, "poseidon_db_path", db)
    monkeypatch.setattr(settings, "poseidon_brain_vault_path", vault)
    apply_migrations(db)
    vault.mkdir()
    embedder = SimpleNamespace(model_id="test", dimension=2, encode=lambda _: [[1, 0]])
    monkeypatch.setattr(service, "embedding_service", embedder)
    with connection(db) as conn, conn:
        for source_id, owner, content in [
            ("public", "local_owner", "Atlas needs a final review."),
            ("private", "local_owner", "Atlas PRIVATE-MARKER."),
            ("foreign", "someone_else", "Atlas FOREIGN-MARKER."),
        ]:
            path = vault / f"{source_id}.md"
            path.write_text(content, encoding="utf-8")
            conn.execute("INSERT INTO brain_sources(id,owner_id,path,content_hash) VALUES (?,?,?,?)",
                         (source_id, owner, path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
            replace_source_chunks(conn, source_id, [content], [[1, 0]], embedder)

    agent = {"id": "reviewer", "knowledge_grants": {"brain": {"mode": "all_owned"}}}
    monkeypatch.setattr(assignments.soul_store, "get_agent", lambda _: agent)
    calls = []

    async def complete(**kwargs):
        payload = json.loads(kwargs["messages"][-1]["content"])
        calls.append(payload)
        assert [item["source_id"] for item in payload["excerpts"]] == ["public"]
        raw = json.dumps({"answer": "Atlas needs a final review.", "citations": [1], "abstained": False})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=raw))])

    model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))
    monkeypatch.setattr(service, "_brain_model", lambda agent_id: (model, "test"))
    client = TestClient(app, client=("127.0.0.1", 50000))
    path = "/agents/reviewer/assignments"
    payload = {"id": str(uuid4()), "thread_id": str(uuid4()), "question": "What is left on Atlas?",
               "source_ids": ["public"]}

    assert client.post(path, json=payload | {"source_ids": ["foreign"]}).status_code == 403
    response = client.post(path, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "completed"
    assert client.post(path, json=payload).json() == response.json()
    assert len(calls) == 1
    assert client.get(path, params={"thread_id": payload["thread_id"]}).json() == [response.json()]

    agent["knowledge_grants"]["brain"] = {"mode": "none"}
    restricted = client.get(path).json()[0]
    assert restricted["status"] == "restricted"
    assert "result" not in restricted
