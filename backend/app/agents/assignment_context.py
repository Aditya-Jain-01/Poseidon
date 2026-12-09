"""Inputs admitted for one independent reviewer assignment."""

from dataclasses import dataclass

from app.brain.service import BrainService


@dataclass(frozen=True)
class AssignmentContext:
    request_id: str
    thread_id: str
    owner_id: str
    agent_id: str
    revision: str
    instructions: str
    question: str
    source_ids: tuple[str, ...]
    prior_questions: tuple[str, ...]


async def run_assignment(context: AssignmentContext, brain: BrainService) -> dict:
    return await brain.query(
        context.owner_id,
        context.question,
        source_ids=list(context.source_ids),
        agent_id=context.agent_id,
        instructions=context.instructions,
        history=[{"question": question} for question in context.prior_questions],
    )
