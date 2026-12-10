import json

import pytest

from app.models import InboundEvent
from app.orchestration.service import TeamService
from app.orchestration.store import TaskConflict
from app.storage.connection import connection
from tests.test_knowledge_worker import atlas, evidence_from, runtime


@pytest.mark.asyncio
@pytest.mark.parametrize("conflict", [True, False])
async def test_planner_uses_same_root_knowledge_and_explains_conflict(atlas, conflict):
    db, profile = atlas
    calls = []

    async def model(agent_id, messages, *, tools):
        calls.append(agent_id)
        if agent_id == "knowledge":
            excerpts = evidence_from(messages)
            if not excerpts:
                return {"tool_calls": [{"id": "read", "name": "search_brain", "arguments": {"query": "Atlas"}}]}
            return {"content": json.dumps({"status": "completed", "summary": "Reviewed", "findings": [{
                "kind": "conflict" if conflict else "finding",
                "text": "Status notes disagree." if conflict else "Start the rollout.",
                "citations": [item["excerpt_id"] for item in excerpts],
            }]})}
        assert not tools
        supplied = json.loads(messages[-1].content)["knowledge_evidence"][0]
        return {"content": json.dumps({"status": "completed", "summary": "Plan", "steps": [{
            "text": "Verify status" if supplied["findings"][0]["kind"] == "conflict" else "Start rollout",
            "citations": supplied["findings"][0]["citations"],
        }]})}

    team = TeamService(db, runtime(db, model))
    root = team.admit(InboundEvent(text="Review Atlas"), request_id="root")
    sources = ["atlas-progress", "atlas-status-conflict"] if conflict else ["atlas-progress"]
    knowledge = team.queue(root, call_id="knowledge", goal="Check status", source_ids=sources)
    with pytest.raises(TaskConflict):
        team.queue(root, call_id="planner", goal="Plan", source_ids=[], target_agent_id="planner",
                   dependency_ids=[knowledge])
    reviewed = await team.run(knowledge)
    with pytest.raises(TaskConflict):
        team.queue(root, call_id="bad", goal="Plan", source_ids=[], target_agent_id="planner",
                   dependency_ids=["invented"])
    other = team.admit(InboundEvent(text="Other", channel_thread_id="other"), request_id="other")
    with pytest.raises(TaskConflict):
        team.queue(other, call_id="foreign", goal="Plan", source_ids=[], target_agent_id="planner",
                   dependency_ids=[knowledge])
    planner = team.queue(root, call_id="planner", goal="Plan", source_ids=[], target_agent_id="planner",
                         dependency_ids=[knowledge])
    planned = await team.run(planner)
    assert calls == ["knowledge", "knowledge", "planner"]
    assert planned.status == ("partial" if conflict else "completed")
    assert bool(planned.result.uncertainties) == conflict
    assert planned.result.steps[0].text == ("Verify status" if conflict else "Start rollout")
    assert planned.result.citations == reviewed.result.citations
    assert json.loads(team.store.task(planner)["dependencies_json"]) == [knowledge]
    with connection(db) as conn:
        assert conn.execute("SELECT count(*) FROM notes").fetchone()[0] == 0
    assert len(team.store.children(root)) == 2
    assert not team.store.children(other)
    profile["knowledge_grants"]["brain"]["source_ids"].remove("atlas-progress")
    assert (await team.run(planner)).result.steps == []
