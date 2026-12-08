"""Validated fields shared by the agent API and soul files."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

AgentId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ToolId = Annotated[str, StringConstraints(pattern=r"^(\*|[a-z][a-z0-9_]{0,63})$")]
SourceId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]


class BrainGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["none", "all_owned", "selected"] = "none"
    source_ids: list[SourceId] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        if self.mode != "selected" and self.source_ids:
            raise ValueError("Brain source IDs require selected access.")
        return self


class KnowledgeGrants(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brain: BrainGrant = Field(default_factory=BrainGrant)
    facts: StrictBool = False
    episodes: StrictBool = False


class AgentDefinition(BaseModel):
    id: AgentId
    display_name: DisplayName
    avatar: str = Field(max_length=1)
    color: str = Field(max_length=64)
    role: str = Field(max_length=100)
    description: str = Field(max_length=2000)
    personality: str = Field(max_length=32000)
    model_preset: str = Field(min_length=1, max_length=100)
    tools: list[ToolId]
    routing_signals: list[Annotated[str, StringConstraints(max_length=100)]]
    knowledge_grants: KnowledgeGrants = Field(default_factory=KnowledgeGrants)
    enabled: StrictBool = True
    delegatable: StrictBool = False
    is_prebuilt: StrictBool = False

    @model_validator(mode="after")
    def validate_availability(self) -> Self:
        if self.is_prebuilt and not self.enabled:
            raise ValueError("Only custom agents can be disabled.")
        if not self.enabled and self.delegatable:
            raise ValueError("A disabled agent cannot be delegatable.")
        return self
