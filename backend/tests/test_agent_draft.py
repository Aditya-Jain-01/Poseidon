import json
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.agents import qa_agent
from app.main import app
from tests.test_knowledge_worker import atlas


def test_agent_draft_has_no_grants_or_side_effects(atlas, monkeypatch):
    _, profile = atlas
    directory = Path(profile["file_path"]).parent
    before = {path: path.read_bytes() for path in directory.iterdir()}
    model = AsyncMock(return_value={"content": json.dumps({
        "display_name": "Study Coach", "description": "Help me study",
        "personality": "Coach the learner", "suggested_capabilities": ["invented_connector"],
    })})
    monkeypatch.setattr(qa_agent, "call", model)
    client = TestClient(app, client=("127.0.0.1", 50000))
    response = client.post("/agents/draft", json={"description": "Study Coach with invented connector"})
    assert response.status_code == 200
    draft = response.json()["draft"]
    assert draft["display_name"] == "Study Coach"
    assert draft["tools"] == []
    assert draft["knowledge_grants"] == {
        "brain": {"mode": "none", "source_ids": []}, "facts": False, "episodes": False,
    }
    assert draft["enabled"] is draft["delegatable"] is False
    assert response.json()["suggested_capabilities"] == []
    model.assert_awaited_once()
    assert model.call_args.kwargs["tools"] == []
    assert {path: path.read_bytes() for path in directory.iterdir()} == before

    model.return_value = {"content": "bad output"}
    assert client.post("/agents/draft", json={"description": "Study Coach"}).status_code == 502
    model.side_effect = RuntimeError("offline")
    assert client.post("/agents/draft", json={"description": "Study Coach"}).status_code == 503
    assert client.post("/agents/draft", json={"description": " "}).status_code == 422
