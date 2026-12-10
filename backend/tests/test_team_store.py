from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.profiles import AgentConflictError, SoulStore
from app.models import InboundEvent
from app.orchestration.service import TeamService
from app.orchestration.store import TaskConflict
from app.runtime.approval_store import ApprovalStore
from app.runtime.graph import HarnessRuntime, HarnessServices
from tests.test_knowledge_worker import atlas


def service(db, llm, **kwargs):
    return TeamService(db, HarnessRuntime(
        InMemorySaver(), HarnessServices(approvals=ApprovalStore(db), llm_call=llm),
    ), **kwargs)


@pytest.mark.asyncio
async def test_queued_identity_conflicts_and_deadline_survive_reopen(atlas):
    db, _ = atlas
    now = [100.0]
    model = AsyncMock()
    team = service(db, model, clock=lambda: now[0])
    root = team.admit(InboundEvent(text="Review Atlas"), request_id="request")
    first = team.queue(root, call_id="first", goal="Check progress", source_ids=["atlas-progress"])
    reopened = service(db, model, clock=lambda: now[0])
    assert reopened.queue(root, call_id="first", goal="Check progress",
                          source_ids=["atlas-progress", "atlas-progress"]) == first
    with pytest.raises(TaskConflict):
        reopened.admit(InboundEvent(text="Different input"), request_id="request")
    with pytest.raises(TaskConflict):
        reopened.queue(root, call_id="first", goal="Different goal", source_ids=[])
    for n in range(3):
        reopened.queue(root, call_id=str(n), goal="Check notes", source_ids=[])
    with pytest.raises(TaskConflict, match="delegation limit"):
        reopened.queue(root, call_id="fifth", goal="Check notes", source_ids=[])
    now[0] += 301
    assert (await reopened.run(first)).status == "timed_out"
    assert reopened.store.root(root)["status"] == "timed_out"
    model.assert_not_awaited()


@pytest.mark.asyncio
async def test_root_and_child_model_budgets_are_hard_caps(atlas):
    db, _ = atlas
    calls = 0

    async def model(*args, **kwargs):
        nonlocal calls
        calls += 1
        return {"tool_calls": [{"id": f"read-{calls}", "name": "search_brain",
                                "arguments": {"query": "Atlas"}}]}

    team = service(db, model)
    root = team.admit(InboundEvent(text="Review Atlas"), request_id="request")
    for n in range(4):
        child = team.queue(root, call_id=str(n), goal="Check notes", source_ids=[])
        result = await team.run(child)
        assert result.status == "failed"
        assert result.result.error_code == "worker_limit"
        assert team.store.task(child)["model_calls"] == (4 if n < 3 else 0)
    assert calls == team.store.root(root)["model_calls"] == 12
    assert team.store.finish_root(root, "partial", {"reply": "Budget exhausted"})["status"] == "partial"


def test_active_task_protects_profile_from_deletion(atlas):
    db, profile = atlas
    path = Path(profile["file_path"])
    path.write_text(path.read_text(encoding="utf-8").replace("is_prebuilt: true", "is_prebuilt: false"),
                    encoding="utf-8")
    team = service(db, AsyncMock())
    root = team.admit(InboundEvent(text="Review Atlas"), request_id="request")
    child = team.queue(root, call_id="worker", goal="Check notes", source_ids=[])
    profiles = SoulStore()
    with pytest.raises(AgentConflictError, match="active task"):
        profiles.delete_agent("knowledge")
    assert team.cancel(root) == "cancelled"
    assert profiles.delete_agent("knowledge")
    assert team.store.task(child)["agent_id"] == "knowledge"
