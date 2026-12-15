"""Agent Builder only offers reviewed, executable tool grants."""

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.tools.registry import tool_catalog, validate_registry, validate_tool_grants


def test_catalog_classifies_real_tools_and_marks_connectors_unavailable():
    catalog = {tool["id"]: tool for tool in tool_catalog()}
    assert catalog["calendar_read"]["access"] == "read"
    assert catalog["calendar_read"]["available"] is True
    assert catalog["calendar_create"]["access"] == "write"
    assert catalog["calendar_create"]["available"] is True
    assert catalog["google_calendar_events"]["available"] is True
    assert catalog["google_calendar_events"]["access"] == 'read'
    assert catalog["google_calendar_events"]["approval_tier"] == 'approval_required'
    assert catalog["slack_messages"]["available"] is False


@pytest.mark.parametrize("tool_id", ["invented_tool", "slack_messages", "*"])
def test_unknown_unavailable_or_wildcard_grant_is_rejected(tool_id):
    with pytest.raises(ValueError, match="unknown or unavailable"):
        validate_tool_grants([tool_id])


def test_missing_side_effect_classification_is_not_accepted():
    from app.tools.registry import BASE_TOOL_REGISTRY

    entry = {**BASE_TOOL_REGISTRY["calendar_read"], "has_side_effects": None}
    with pytest.raises(ValueError, match="classify side effects"):
        validate_registry({"calendar_read": entry})


def test_tool_catalog_endpoint_and_agent_write_validation(tmp_path, monkeypatch):
    from app.agents import profiles
    from app.api import agents as agents_api

    store = profiles.SoulStore()
    monkeypatch.setattr(profiles, "_get_agents_dir", lambda: tmp_path)
    monkeypatch.setattr(agents_api, "soul_store", store)
    client = TestClient(app, client=("127.0.0.1", 50000))

    response = client.get("/agents/tools")
    assert response.status_code == 200
    assert any(tool["id"] == "calendar_create" for tool in response.json())

    rejected = client.post("/agents", json={"display_name": "Coach", "tools": ["invented_tool"]})
    assert rejected.status_code == 400
    assert list(tmp_path.glob("*.soul.md")) == []

    created = client.post("/agents", json={"display_name": "Coach", "tools": ["calendar_read"]})
    assert created.status_code == 201
    rejected_update = client.put("/agents/coach", json={"revision": created.json()["revision"], "tools": ["slack_messages"]})
    assert rejected_update.status_code == 400
    assert store.get_agent("coach")["tools"] == ["calendar_read"]


def test_manually_added_persona_cannot_grant_an_unavailable_connector(tmp_path, monkeypatch):
    from app.agents import profiles

    monkeypatch.setattr(profiles, "_get_agents_dir", lambda: tmp_path)
    (tmp_path / "unsafe.soul.md").write_text(
        "---\ndisplay_name: Unsafe\ntools: [slack_messages]\n---\nPersona\n",
        encoding="utf-8",
    )
    assert profiles.SoulStore().get_agent("unsafe") is None
