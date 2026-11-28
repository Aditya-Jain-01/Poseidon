"""Validated, backward-compatible view of a saved agent persona.

This module describes configuration. Tool availability and runtime permissions
are enforced separately by the tool and orchestration modules.
"""

from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class KnowledgeGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brain: Literal["none", "all", "selected"] = "none"
    brain_source_ids: list[str] = Field(default_factory=list, max_length=100)
    facts: bool = False
    episodes: bool = False

    @field_validator("brain_source_ids")
    @classmethod
    def valid_source_ids(cls, values: list[str]) -> list[str]:
        if any(not value or len(value) > 128 for value in values):
            raise ValueError("Brain source IDs must be nonempty and at most 128 characters")
        if len(values) != len(set(values)):
            raise ValueError("Brain source IDs must be unique")
        return values

    @model_validator(mode="after")
    def selected_sources_only(self) -> "KnowledgeGrant":
        if self.brain == "selected" and not self.brain_source_ids:
            raise ValueError("Selected Brain access needs at least one source ID")
        if self.brain != "selected" and self.brain_source_ids:
            raise ValueError("Source IDs require selected Brain access")
        return self


class AgentDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    display_name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=500)
    instructions: str = Field(default="", max_length=20000)
    model_preset: Literal["env", "local", "cloud_free", "cloud_paid", "custom"] = "cloud_free"
    tools: list[str] = Field(default_factory=list, max_length=64)
    knowledge: KnowledgeGrant = Field(default_factory=KnowledgeGrant)
    enabled: bool = True
    delegatable: bool = False
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("tools")
    @classmethod
    def valid_tool_ids(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Tool IDs must be unique")
        if any(value != "*" and not re.fullmatch(r"[a-z][a-z0-9_]{0,127}", value) for value in values):
            raise ValueError("Tool IDs must use registered-name syntax")
        return values

    @model_validator(mode="after")
    def delegation_requires_enabled(self) -> "AgentDefinition":
        if self.delegatable and not self.enabled:
            raise ValueError("A disabled agent cannot be delegated to")
        return self


def definition_from_soul(agent_id: str, metadata: dict, body: str, raw: str) -> AgentDefinition:
    """Read legacy soul files without broadening their permissions.

    Old custom agents remain directly available and are never delegatable by
    default. Missing knowledge grants mean no implicit Brain/fact/episode access.
    The revision fingerprints the actual file bytes for future stale-edit checks.
    """
    return AgentDefinition.model_validate({
        "id": agent_id,
        "display_name": metadata.get("display_name", agent_id.capitalize()),
        "description": metadata.get("description", ""),
        "instructions": body,
        "model_preset": metadata.get("model_preset", "cloud_free"),
        "tools": metadata.get("tools", []),
        "knowledge": metadata.get("knowledge", {}),
        "enabled": metadata.get("enabled", True),
        "delegatable": metadata.get("delegatable", False),
        "revision": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    })
