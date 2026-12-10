from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import InboundEvent
from app.orchestration.supervisor import TeamRunner
from app.storage.connection import connection
from app.tools.builtins.notes_reminders import notes_reminders_read
from tests.test_knowledge_worker import atlas, runtime


@pytest.mark.parametrize("decision", ["approved", "denied", "cancel", "revoked", "expired", "tampered"])
def test_team_action_survives_runner_reopen_and_is_applied_once(atlas, monkeypatch, decision):
    db, profile = atlas
    from app.storage.personal_data import personal_data
    monkeypatch.setattr(personal_data, "db_path", db)
    graph = runtime(db, AsyncMock())
    runner = TeamRunner(db, graph)
    event = InboundEvent(text="Record Atlas decision")
    root = runner.admit(event, request_id="root")
    knowledge = runner.queue(root, call_id="knowledge", goal="Review", source_ids=[])
    _, token = runner.store.claim(knowledge)
    from app.orchestration.contracts import WorkerResult
    runner.store.finish(knowledge, token, "completed", WorkerResult(
        status="completed", summary="Reviewed",
        citations=[{"kind": "brain", "source_id": "atlas-progress", "excerpt_id": "source",
                    "content_hash": "test"}],
    ).model_dump())
    monkeypatch.setattr("app.orchestration.service.brain_citation_current", lambda *args: True)
    planner = runner.queue(root, call_id="planner", goal="Plan", source_ids=[], target_agent_id="planner",
                           dependency_ids=[knowledge])
    _, token = runner.store.claim(planner)
    runner.store.finish(planner, token, "completed", WorkerResult(
        status="completed", summary="Plan",
        proposed_actions=[{"kind": "record_decision", "arguments": {"text": "Proceed with Atlas rollout"}}],
    ).model_dump())
    assert runner.actions.park(root, "Review complete", "completed")
    reopened = TeamRunner(db, graph)
    monkeypatch.setattr(app.state, "team_runner", reopened, raising=False)
    monkeypatch.setattr(settings, "poseidon_team_enabled", True)
    client = TestClient(app, client=("127.0.0.1", 50000))
    snapshot = client.get(f"/runs/{root}/team").json()
    assert snapshot["status"] == "awaiting_approval"
    request = {"approval_id": snapshot["approval"]["id"], "decision": decision}
    with connection(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
    if decision in {"cancel", "revoked", "expired", "tampered"}:
        if decision == "cancel":
            reopened.cancel(root)
        elif decision == "revoked":
            profile["tools"].remove("notes_reminders_create")
        else:
            column = "expires_at" if decision == "expired" else "arguments_hash"
            with connection(db) as conn, conn:
                conn.execute(f"UPDATE approvals SET {column}=? WHERE approval_id=?",
                             ("2000-01-01T00:00:00+00:00", request["approval_id"]))
        request["decision"] = "approved"
        assert client.post("/chat/approve", json=request).status_code == 422
    else:
        first = client.post("/chat/approve", json=request)
        assert first.status_code == 200, first.text
        assert client.post("/chat/approve", json=request).json() == first.json()
    notes = notes_reminders_read("Atlas rollout")["notes"]
    assert len(notes) == (1 if decision == "approved" else 0)
