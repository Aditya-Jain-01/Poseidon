"""Agent configuration should be safe to load before building orchestration."""

import pytest
from pydantic import ValidationError

from app.agents.definitions import LegacyAgentDefinition as AgentDefinition, KnowledgeGrant, definition_from_soul
from app.agents.profiles import SoulStore


def test_legacy_custom_agent_keeps_direct_use_without_new_access(tmp_path, monkeypatch):
    from app.agents import profiles

    monkeypatch.setattr(profiles, "_get_agents_dir", lambda: tmp_path)
    (tmp_path / "coach.soul.md").write_text(
        "---\ndisplay_name: Coach\ntools:\n  - notes_reminders_read\n---\nBe concise.\n",
        encoding="utf-8",
    )
    agent = SoulStore().get_agent("coach")
    assert agent["enabled"] is True
    assert agent["delegatable"] is False
    assert agent["knowledge_grants"] == {"brain": {"mode": "none", "source_ids": []}, "facts": False, "episodes": False}
    assert agent["tools"] == ["notes_reminders_read"]
    assert len(agent["revision"]) == 64


def test_definition_revision_changes_with_file_content():
    before = definition_from_soul("coach", {}, "First instruction", "first")
    after = definition_from_soul("coach", {}, "Second instruction", "second")
    assert before.revision != after.revision


@pytest.mark.parametrize("grant", [
    {"brain": "selected"},
    {"brain": "none", "brain_source_ids": ["source-1"]},
    {"brain": "selected", "brain_source_ids": ["source-1", "source-1"]},
])
def test_invalid_brain_grants_fail_closed(grant):
    with pytest.raises(ValidationError):
        KnowledgeGrant.model_validate(grant)


def test_disabled_definition_cannot_be_delegated():
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({"id": "coach", "display_name": "Coach", "revision": "a" * 64,
                                        "enabled": False, "delegatable": True})


def test_unknown_definition_fields_and_invalid_tool_ids_are_rejected():
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({"id": "coach", "display_name": "Coach", "revision": "a" * 64,
                                        "tools": ["../../../shell"]})
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({"id": "coach", "display_name": "Coach", "revision": "a" * 64,
                                        "approval_authority": True})
    with pytest.raises(ValidationError):
        AgentDefinition.model_validate({"id": "coach", "display_name": "Coach", "revision": "a" * 64,
                                        "model_preset": "unconfigured_provider"})


def test_legacy_update_preserves_new_access_fields(tmp_path, monkeypatch):
    from app.agents import profiles

    monkeypatch.setattr(profiles, "_get_agents_dir", lambda: tmp_path)
    (tmp_path / "coach.soul.md").write_text(
        "---\ndisplay_name: Coach\nknowledge:\n  brain: selected\n  brain_source_ids: [source-1]\n"
        "enabled: true\ndelegatable: true\n---\nCoach persona.\n", encoding="utf-8",
    )
    store = SoulStore()
    updated = store.update_agent("coach", {"description": "Updated"}, revision=store.get_agent("coach")["revision"])
    assert updated["knowledge_grants"]["brain"]["source_ids"] == ["source-1"]
    assert updated["delegatable"] is True
