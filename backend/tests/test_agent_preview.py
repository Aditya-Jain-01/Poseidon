import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.runtime.graph import get_runtime
from app.storage.connection import connection
from tests.test_knowledge_worker import atlas


DRAFT = {"display_name": "Study Coach", "personality": "Coach the learner using their notes.",
         "enabled": False, "tools": ["search_brain", "notes_reminders_create"],
         "knowledge_grants": {"brain": {"mode": "selected", "source_ids": ["atlas-progress", "private-unrelated"]}}}


@pytest.mark.parametrize("source_changes", [False, True])
def test_unsaved_agent_preview_reads_only_owned_evidence_and_denies_writes(atlas, monkeypatch, source_changes):
    db, profile = atlas
    with connection(db) as conn, conn:
        conn.execute("UPDATE brain_sources SET owner_id='foreign' WHERE id='private-unrelated'")
    directory = Path(profile["file_path"]).parent
    before = {file.name: file.read_bytes() for file in directory.glob("*.soul.md")}

    async def model(_, messages, *, tools):
        assert [tool["function"]["name"] for tool in tools] == ["search_brain"]
        assert "Coach the learner" in messages[0].content
        observations = [json.loads(message.content) for message in messages if message.type == "tool"]
        if not observations:
            return {"tool_calls": [
                {"id": "read", "name": "search_brain", "arguments": {"query": "Atlas"}},
                {"id": "write", "name": "notes_reminders_create",
                 "arguments": {"kind": "note", "text": "This must never be written"}},
            ]}
        assert {row["source_id"] for row in observations[0]["excerpts"]} == {"atlas-progress"}
        assert observations[1]["error"] == "denied"
        if source_changes:
            (settings.brain_vault_path / "atlas-progress.md").write_text("Updated.", encoding="utf-8")
        return {"content": "Review your progress notes."}

    monkeypatch.setattr(get_runtime().services, "llm_call", model)
    client = TestClient(app, client=("127.0.0.1", 50000))
    response = client.post("/agents/test", json={"draft": DRAFT, "question": "What should I review?"})
    assert response.status_code == (409 if source_changes else 200), response.text
    if not source_changes:
        data = response.json()
        assert data["answer"] == "Review your progress notes."
        assert [row["source_id"] for row in data["citations"]] == ["atlas-progress"]
        assert [row["status"] for row in data["tool_activity"]] == ["completed", "denied"]
        assert not data["validation_errors"]
    else:
        assert "Review your progress notes" not in response.text
    assert {file.name: file.read_bytes() for file in directory.glob("*.soul.md")} == before
    with connection(db) as conn:
        for table in ("notes", "completed_turns", "tool_executions"):
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_agent_preview_reports_invalid_draft_and_model_failure(monkeypatch):
    async def unavailable(*args, **kwargs):
        raise RuntimeError("provider offline")

    monkeypatch.setattr(get_runtime().services, "llm_call", unavailable)
    client = TestClient(app, client=("127.0.0.1", 50000))
    invalid = client.post("/agents/test", json={"draft": DRAFT | {"tools": ["invented"]}, "question": "Review"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["validation_errors"]
    offline = client.post("/agents/test", json={"draft": DRAFT, "question": "Review"})
    assert offline.status_code == 502
    assert "Settings" in offline.json()["detail"]
