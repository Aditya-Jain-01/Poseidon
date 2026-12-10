"""Structured results shared by specialist tasks."""

from typing import Any, Literal

from pydantic import AwareDatetime, Field, StringConstraints, model_validator
from typing import Annotated

from app.models import DomainModel, Identifier


class EvidenceReference(DomainModel):
    kind: Literal["brain", "fact", "episode"]
    source_id: Identifier
    excerpt_id: str
    content_hash: str | None = None


class Finding(DomainModel):
    kind: Literal["finding", "conflict"]
    text: str = Field(min_length=1, max_length=2000)
    citations: list[str] = Field(min_length=1, max_length=12)


class _DecisionArguments(DomainModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class _ReminderArguments(_DecisionArguments):
    due_at: AwareDatetime


class ProposedAction(DomainModel):
    kind: Literal["record_decision", "create_reminder"]
    arguments: dict[str, Any]

    @model_validator(mode="after")
    def validate_arguments(self):
        schema = _DecisionArguments if self.kind == "record_decision" else _ReminderArguments
        self.arguments = schema.model_validate(self.arguments).model_dump(mode="json")
        return self


class PlanStep(DomainModel):
    text: str = Field(min_length=1, max_length=2000)
    citations: list[str] = Field(min_length=1, max_length=12)


class PlannerDraft(DomainModel):
    status: Literal["completed", "partial"]
    summary: str = Field(min_length=1, max_length=2000)
    steps: list[PlanStep] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=12)
    gaps: list[str] = Field(default_factory=list, max_length=12)
    proposed_actions: list[ProposedAction] = Field(default_factory=list, max_length=8)


class WorkerResult(DomainModel):
    status: Literal["completed", "partial", "failed"]
    summary: str = Field(min_length=1, max_length=2000)
    findings: list[Finding] = Field(default_factory=list)
    citations: list[EvidenceReference] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    proposed_actions: list[ProposedAction] = Field(default_factory=list)
    error_code: str | None = None
    steps: list[PlanStep] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
