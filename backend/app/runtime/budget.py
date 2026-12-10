"""Request-local execution reservations used by durable worker runs."""

from collections.abc import Callable
from contextvars import ContextVar


worker_reservation: ContextVar[Callable[[str], None] | None] = ContextVar(
    "worker_reservation", default=None,
)
team_delegation = ContextVar("team_delegation", default=None)

DELEGATE_SCHEMA = {"type": "function", "function": {
    "name": "delegate_task",
    "description": "Ask Knowledge for cited findings from the caller's approved Brain sources.",
    "parameters": {"type": "object", "additionalProperties": False,
                   "required": ["target_agent_id", "goal"], "properties": {
                       "target_agent_id": {"type": "string", "enum": ["knowledge"]},
                       "goal": {"type": "string", "maxLength": 2000},
                       "dependency_ids": {"type": "array", "maxItems": 0},
                   }},
}}


def reserve_worker_call(kind: str) -> None:
    reserve = worker_reservation.get()
    if reserve is not None:
        reserve(kind)
