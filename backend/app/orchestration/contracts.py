"""Structured results shared by specialist tasks."""

from typing import Any, Literal

from pydantic import Field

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


class ProposedAction(DomainModel):
    kind: Identifier
    arguments: dict[str, Any]


class WorkerResult(DomainModel):
    status: Literal["completed", "partial", "failed"]
    summary: str = Field(min_length=1, max_length=2000)
    findings: list[Finding] = Field(default_factory=list)
    citations: list[EvidenceReference] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    proposed_actions: list[ProposedAction] = Field(default_factory=list)
    error_code: str | None = None
