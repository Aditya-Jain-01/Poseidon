"""Admit, execute, and replay a durable Knowledge child for a team run."""

from dataclasses import dataclass
import json
import time

from langchain_core.messages import ToolMessage
from pydantic import Field, validate_call

from app.agents.profiles import _STORE_LOCK, soul_store
from app.agents.definitions import SourceId
from app.models import Identifier, InboundEvent, ToolExecutionContext
from app.orchestration.contracts import WorkerResult
from app.orchestration.store import TERMINAL, TaskConflict, TaskStopped, TeamStore
from app.orchestration.worker import knowledge_scope, run_checkpointed_worker, worker_eligible
from app.runtime.budget import worker_reservation
from app.runtime.graph import HarnessRuntime
from app.tools.builtins.knowledge import brain_citation_current, memory_citation_current


@dataclass(frozen=True)
class TaskDelivery:
    task_id: str
    status: str
    result: WorkerResult | None
    call_id: str

    @property
    def message_id(self) -> str:
        return f"team-result:{self.task_id}"

    def message(self) -> ToolMessage:
        content = {"task_id": self.task_id, "status": self.status,
                   "result": self.result.model_dump() if self.result else None}
        return ToolMessage(content=json.dumps(content), tool_call_id=self.call_id, id=self.message_id)


class TeamService:
    def __init__(self, db_path, runtime: HarnessRuntime, *, clock=time.time):
        self.store = TeamStore(db_path, clock=clock)
        self.runtime = runtime

    @validate_call
    def admit(self, event: InboundEvent, *, request_id: Identifier) -> str:
        return self.store.admit(event, request_id)

    @validate_call
    def queue(self, root_id: Identifier, *, call_id: Identifier, goal: str,
              source_ids: list[SourceId], target_agent_id: str = "knowledge",
              dependency_ids: list[Identifier] | None = None) -> str:
        goal = goal.strip()
        if not 1 <= len(goal) <= 2000 or len(source_ids) > 100:
            raise ValueError("Expected a goal of 1–2000 characters and at most 100 sources.")
        request = {"goal": goal, "source_ids": sorted(set(source_ids))}
        dependency_ids = list(dict.fromkeys(dependency_ids or []))
        if target_agent_id != "planner" and dependency_ids:
            raise TaskConflict("Invalid worker or dependencies.")
        if target_agent_id != "knowledge":
            request.update(target_agent_id=target_agent_id, dependency_ids=dependency_ids)
        # Use the same lock as profile updates and deletion while recording the reference.
        with _STORE_LOCK:
            profile = soul_store.get_agent(target_agent_id)
            scope = knowledge_scope(self.runtime, target_agent_id) if worker_eligible(target_agent_id, profile) else None
            return self.store.queue(root_id, call_id, request, scope)

    def cancel(self, root_id: str) -> str:
        return self.store.cancel(root_id)

    def _delivery(self, task) -> TaskDelivery:
        if task["status"] not in TERMINAL:
            raise TaskConflict("The worker is still active.")
        result = WorkerResult.model_validate_json(task["result_json"]) if task["result_json"] else None
        if result and task["agent_id"] == "planner":
            if self._planner_evidence(task) is None:
                result = self._missing_dependency()
                return TaskDelivery(task["id"], result.status, result, task["call_id"])
            return TaskDelivery(task["id"], task["status"], result, task["call_id"])
        if result and result.citations:
            event = InboundEvent.model_validate_json(self.store.root(task["root_id"])["event_json"])
            context = ToolExecutionContext(
                actor=event.actor, conversation_key=event.conversation_key, run_id=task["checkpoint_id"],
                agent_id=task["agent_id"], knowledge_grants=json.loads(task["scope_json"])["knowledge_grants"],
                brain_source_ids=json.loads(task["request_json"])["source_ids"],
            )
            if not all((ref.content_hash and brain_citation_current(context, ref.source_id, ref.content_hash))
                       if ref.kind == "brain" else memory_citation_current(context, ref.kind, ref.source_id)
                       for ref in result.citations):
                result = WorkerResult(status="partial", summary="The saved evidence is no longer accessible.",
                                      gaps=["A cited source changed or is no longer granted."])
                return TaskDelivery(task["id"], result.status, result, task["call_id"])
        return TaskDelivery(task["id"], task["status"], result, task["call_id"])

    @staticmethod
    def _missing_dependency():
        return WorkerResult(status="partial", summary="Required Knowledge evidence is unavailable.",
                            uncertainties=["The plan cannot be grounded in the current evidence."])

    def _planner_evidence(self, task):
        results = []
        for dependency_id in json.loads(task["dependencies_json"]):
            dependency = self.store.task(dependency_id)
            delivery = self._delivery(dependency)
            if delivery.status != "completed" or not delivery.result or not delivery.result.citations:
                return None
            results.append(delivery.result)
        return results or None

    async def run(self, task_id: str) -> TaskDelivery:
        task, token = self.store.claim(task_id)
        if token is None:
            return self._delivery(task)
        root = self.store.root(task["root_id"])
        request = json.loads(task["request_json"])
        event = InboundEvent.model_validate_json(root["event_json"]).model_copy(update={"text": request["goal"]})
        reservation = worker_reservation.set(lambda kind: self.store.reserve(task_id, token, kind))
        try:
            dependencies = self._planner_evidence(task) if task["agent_id"] == "planner" else None
            if task["agent_id"] == "planner" and dependencies is None:
                result = self._missing_dependency()
            else:
                result = await run_checkpointed_worker(
                    event, source_ids=request["source_ids"], runtime=self.runtime,
                    run_id=task["checkpoint_id"], scope=json.loads(task["scope_json"]),
                    timeout_seconds=min(75, max(0, root["deadline"] - self.store.clock())),
                    dependencies=dependencies,
                )
                if dependencies is not None and self._planner_evidence(task) is None:
                    result = self._missing_dependency()
            status = "timed_out" if result.error_code == "worker_timeout" else result.status
        except TaskStopped as stop:
            status = stop.status
            result = (WorkerResult(status="failed", summary="Knowledge reached its execution limit.",
                                   error_code=stop.code) if status == "failed" else None)
        finally:
            worker_reservation.reset(reservation)
        return self._delivery(self.store.finish(
            task_id, token, status, result.model_dump(mode="json") if result is not None else None,
        ))
