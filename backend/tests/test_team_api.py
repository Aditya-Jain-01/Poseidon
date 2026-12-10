from unittest.mock import Mock
import asyncio
from threading import Event
import time
import pytest

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.orchestration.store import TeamStore
from app.models import ActorContext, ConversationKey, InboundEvent
from app.security.identity import resolve_actor
from tests.test_knowledge_worker import atlas


def test_team_admission_is_owner_scoped_and_idempotent(monkeypatch):
    monkeypatch.setattr(settings, "poseidon_team_enabled", True)
    runner = Mock()
    runner.store = TeamStore(settings.poseidon_db_path)
    runner.snapshot_children.return_value = []
    monkeypatch.setattr(app.state, "team_runner", runner, raising=False)
    client = TestClient(app, client=("127.0.0.1", 50000))
    request = {"request_id": "one", "thread_id": "thread", "text": "Review Atlas",
               "source_ids": ["alpha"]}
    response = client.post("/runs/team", json=request)
    assert response.status_code == 202
    run_id = response.json()["run_id"]
    assert client.post("/runs/team", json=request).json()["run_id"] == run_id
    assert client.post("/runs/team", json=request | {"source_ids": ["beta"]}).status_code == 409
    assert client.post("/runs/team", json=request | {"request_id": "two"}).status_code == 409
    assert client.post("/runs/team", json=request | {"text": "  "}).status_code == 422
    assert client.get(f"/runs/{run_id}/team").json()["run_id"] == run_id
    app.dependency_overrides[resolve_actor] = lambda: ActorContext(owner_id="other", is_operator=True)
    try:
        assert client.get(f"/runs/{run_id}/team").status_code == 404
    finally:
        app.dependency_overrides.pop(resolve_actor)
    assert client.get("/runs/missing/team").status_code == 404
    monkeypatch.setattr(settings, "poseidon_team_enabled", False)
    assert client.get(f"/runs/{run_id}/team").status_code == 404


def test_team_runner_recovers_and_delegates_through_http(atlas, monkeypatch):
    db, profile = atlas
    monkeypatch.setattr(settings, "poseidon_team_enabled", True)
    from app.agents import qa_agent
    from app.memory.memory_engine import memory_engine
    import json
    entered, release = Event(), Event()

    async def model(agent_id, messages, *, tools, **kwargs):
        results = [json.loads(message.content) for message in messages if message.type == "tool"]
        if agent_id == "knowledge":
            if not results:
                return {"tool_calls": [{"id": "lookup", "name": "search_brain", "arguments": {"query": "Atlas"}}]}
            ref = results[-1]["excerpts"][0]["excerpt_id"]
            return {"content": json.dumps({"status": "completed", "summary": "Reviewed",
                "findings": [{"kind": "finding", "text": "See progress", "citations": [ref]}]})}
        if results:
            if results[-1]["status"] == "rejected":
                return {"content": "Could not delegate."}
            citation = results[-1]["result"]["citations"][0]["source_id"]
            return {"content": f"See {citation}."}
        if any(message.content == "Hold" for message in messages):
            entered.set()
            await asyncio.to_thread(release.wait, 5)
            return {"content": "Released."}
        if any(message.content == "Hello" for message in messages):
            return {"content": "Hello!"}
        target = "invented" if any(message.content == "Unknown" for message in messages) else "knowledge"
        return {"tool_calls": [{"id": "delegate", "name": "delegate_task",
                               "arguments": {"target_agent_id": target, "goal": "Review"}}]}

    monkeypatch.setattr(qa_agent, "call", model)
    record_turn = Mock()
    monkeypatch.setattr(memory_engine, "record_turn", record_turn)
    event = InboundEvent(text="Review Atlas", actor=ActorContext(is_operator=True),
        conversation_key=ConversationKey(owner_id="local_owner", channel="web",
                                         channel_account_id="local_browser", thread_id="atlas"))
    queued = TeamStore(db).admit(event, "before-restart", source_ids=["atlas-progress"])

    def wait(client, run_id):
        for _ in range(100):
            snapshot = client.get(f"/runs/{run_id}/team").json()
            if snapshot["status"] not in {"queued", "running"}:
                return snapshot
            time.sleep(0.05)
        pytest.fail("Team run did not finish")

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        snapshot = wait(client, queued)
        assert snapshot["status"] == "completed", snapshot
        assert snapshot["reply"] == "See atlas-progress."
        assert len(snapshot["children"]) == 1
        record_turn.assert_called_once()
        response = client.post("/runs/team", json={"request_id": "hello", "thread_id": "hello", "text": "Hello"})
        assert response.status_code == 202
        greeting = wait(client, response.json()["run_id"])
        assert greeting["reply"] == "Hello!"
        assert greeting["children"] == []
        assert record_turn.call_count == 2
        try:
            response = client.post("/runs/team", json={"request_id": "hold", "thread_id": "hold", "text": "Hold"})
            assert response.status_code == 202
            assert entered.wait(2)
            held_id = response.json()["run_id"]
            assert client.get(f"/runs/{held_id}/team").json()["status"] == "running"
        finally:
            release.set()
        second = TestClient(app, client=("127.0.0.1", 50001))
        try:
            assert wait(second, held_id)["reply"] == "Released."
        finally:
            second.close()
        for text, enabled in [("Unknown", True), ("Disabled", False)]:
            profile["enabled"] = enabled
            response = client.post("/runs/team", json={"request_id": text, "thread_id": text, "text": text})
            rejected = wait(client, response.json()["run_id"])
            assert rejected["reply"] == "Could not delegate."
            assert rejected["children"] == []
