import hashlib
import json
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api import assignments
from app.brain.retrieval import replace_source_chunks
from app.brain import service
from app.config import settings
from app.main import app
from app.storage.connection import connection
from app.storage.migrations import apply_migrations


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
