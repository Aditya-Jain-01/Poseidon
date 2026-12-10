"""Request-local execution reservations used by durable worker runs."""

from collections.abc import Callable
from contextvars import ContextVar


worker_reservation: ContextVar[Callable[[str], None] | None] = ContextVar(
    "worker_reservation", default=None,
)
team_delegation = ContextVar("team_delegation", default=None)
team_targets = ContextVar("team_targets", default=())

DELEGATE_SCHEMA = {"type": "function", "function": {
    "name": "delegate_task",
    "description": "Ask Knowledge for cited findings, or ask Planner for next steps using completed Knowledge task IDs.",
    "parameters": {"type": "object", "additionalProperties": False,
                   "required": ["target_agent_id", "goal"], "properties": {
                       "target_agent_id": {"type": "string"},
                       "goal": {"type": "string", "maxLength": 2000},
                       "dependency_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                   }},
}}


def reserve_worker_call(kind: str) -> None:
    reserve = worker_reservation.get()
    if reserve is not None:
        reserve(kind)
