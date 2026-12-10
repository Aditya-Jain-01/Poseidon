import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph.message import add_messages

from app.models import InboundEvent
from app.runtime.approval_store import ApprovalStore
from app.runtime.graph import HarnessRuntime, HarnessServices
from tests.test_knowledge_worker import atlas, evidence_from


def partial():
    return {"content": json.dumps({"status": "partial", "summary": "No confirmed findings.",
                                  "gaps": ["More evidence is needed."]})}


@pytest.mark.asyncio
@pytest.mark.parametrize("revoke", [False, True])
async def test_persisted_checkpoint_resumes_with_same_task_and_budget(atlas, tmp_path, revoke):
    from app.orchestration.service import TeamService

    db, profile = atlas
    checkpoint = str(tmp_path / "checkpoint.sqlite")
    profile["revision"] = "admitted-revision"
    now = [100.0]
    event = InboundEvent(text="Review Atlas")
    interrupted = asyncio.Event()

    async def first_model(_, messages, *, tools):
        if not any(message.type == "tool" for message in messages):
            return {"tool_calls": [{"id": "read", "name": "search_brain", "arguments": {"query": "Atlas"}}]}
        interrupted.set()
        await asyncio.Future()

    async with AsyncSqliteSaver.from_conn_string(checkpoint) as saver:
        runtime = HarnessRuntime(saver, HarnessServices(approvals=ApprovalStore(db), llm_call=first_model))
        team = TeamService(db, runtime, clock=lambda: now[0])
        root = team.admit(event, request_id="request")
        child = team.queue(root, call_id="worker-1", goal="Check progress", source_ids=["atlas-progress"])
        job = asyncio.create_task(team.run(child))
        try:
            await asyncio.wait_for(interrupted.wait(), 5)
        finally:
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
        assert team.store.task(child)["model_calls"] == 2
        assert team.store.task(child)["tool_calls"] == 1

    now[0] += 100
    profile["personality"] = "Edited after interruption."
    if revoke:
        profile["knowledge_grants"]["brain"]["source_ids"].remove("atlas-progress")
    async with AsyncSqliteSaver.from_conn_string(checkpoint) as saver:
        model = AsyncMock(return_value=partial())
        runtime = HarnessRuntime(saver, HarnessServices(approvals=ApprovalStore(db), llm_call=model))
        team = TeamService(db, runtime, clock=lambda: now[0])
        same_root = team.admit(event, request_id="request")
        assert same_root == root
        assert team.queue(root, call_id="worker-1", goal="Check progress", source_ids=["atlas-progress"]) == child
        delivery = await team.run(child)
        replay = await team.run(child)
        assert delivery == replay
        assert delivery.message_id == f"team-result:{child}"
        assert len(add_messages([delivery.message()], [replay.message()])) == 1
        assert delivery.status == "partial"
        assert team.store.task(child)["checkpoint_id"] == child
        assert team.store.task(child)["model_calls"] == (2 if revoke else 3)
        assert team.store.task(child)["tool_calls"] == 1
        assert team.store.root(root)["model_calls"] == (2 if revoke else 3)
        if revoke:
            model.assert_not_awaited()
            assert delivery.result.gaps == ["The source is unavailable."]
            return
        model.assert_awaited_once()
        messages = model.await_args.args[1]
        assert "Review project evidence carefully." in messages[0].content
        assert any(message.type == "tool" for message in messages)


@pytest.mark.asyncio
async def test_cancel_wins_against_late_result(atlas, tmp_path):
    from app.orchestration.service import TeamService
    from app.orchestration.store import TaskConflict

    db, _ = atlas
    started, release = asyncio.Event(), asyncio.Event()

    async def model(*args, **kwargs):
        started.set()
        await release.wait()
        return partial()

    async with AsyncSqliteSaver.from_conn_string(str(tmp_path / "checkpoint.sqlite")) as saver:
        team = TeamService(db, HarnessRuntime(saver, HarnessServices(approvals=ApprovalStore(db), llm_call=model)))
        root = team.admit(InboundEvent(text="Review Atlas"), request_id="request")
        child = team.queue(root, call_id="worker-1", goal="Review", source_ids=[])
        queued = team.queue(root, call_id="worker-2", goal="Check", source_ids=[])
        job = asyncio.create_task(team.run(child))
        try:
            await asyncio.wait_for(started.wait(), 5)
            with pytest.raises(TaskConflict):
                await team.run(queued)
            assert team.cancel(root) == "cancel_requested"
            release.set()
            assert (await asyncio.wait_for(job, 5)).status == "cancelled"
            assert (await team.run(queued)).status == "cancelled"
            assert team.store.root(root)["status"] == "cancelled"
        finally:
            if not job.done():
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)


@pytest.mark.asyncio
async def test_saved_result_replay_checks_revoked_source(atlas, tmp_path):
    from app.orchestration.service import TeamService

    db, profile = atlas

    async def model(_, messages, *, tools):
        excerpts = evidence_from(messages)
        if not excerpts:
            return {"tool_calls": [{"id": "read", "name": "search_brain", "arguments": {"query": "Atlas"}}]}
        return {"content": json.dumps({"status": "completed", "summary": "Reviewed",
                                       "findings": [{"kind": "finding", "text": "See note",
                                                     "citations": [excerpts[0]["excerpt_id"]]}]})}

    async with AsyncSqliteSaver.from_conn_string(str(tmp_path / "checkpoint.sqlite")) as saver:
        team = TeamService(db, HarnessRuntime(saver, HarnessServices(approvals=ApprovalStore(db), llm_call=model)))
        root = team.admit(InboundEvent(text="Review Atlas"), request_id="request")
        child = team.queue(root, call_id="worker", goal="Review", source_ids=["atlas-progress"])
        first = await team.run(child)
        assert first.result.citations[0].source_id == "atlas-progress"
        profile["knowledge_grants"]["brain"]["source_ids"].remove("atlas-progress")
        replay = await team.run(child)
        assert replay.message_id == first.message_id
        assert replay.status == "partial"
        assert replay.result.citations == replay.result.findings == []
        assert team.store.task(child)["model_calls"] == 2
