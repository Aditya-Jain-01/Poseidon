"""Agent Management & LLM Settings REST API.

Provides endpoints for:
- Agent CRUD (list, get, create, update, delete, reload)
- LLM provider configuration per agent (get, update, health-check)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict, StrictBool

from app.agents.definitions import AgentId, DisplayName, KnowledgeGrants
from app.agents.profiles import AgentConflictError, soul_store
from app.agents.providers import llm_provider
from app.tools.access import ToolAccess


class CreateAgentRequest(BaseModel):
    """Payload for creating a new custom agent."""
    id: AgentId | None = None
    display_name: DisplayName
    avatar: str = Field(default="A", max_length=1)
    color: str = Field(default="#a855f7")
    role: str = Field(default="Specialized Agent")
    description: str = Field(default="")
    personality: str = Field(default="")
    model_preset: str = Field(default="local")
    tools: list[str] = Field(default_factory=list)
    routing_signals: list[str] = Field(default_factory=list)
    knowledge_grants: KnowledgeGrants = Field(default_factory=KnowledgeGrants)
    enabled: StrictBool = True
    delegatable: StrictBool = False


class UpdateAgentRequest(BaseModel):
    """Payload for updating an existing agent (partial updates supported)."""
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    display_name: str | None = None
    avatar: str | None = None
    color: str | None = None
    role: str | None = None
    description: str | None = None
    personality: str | None = None
    model_preset: str | None = None
    tools: list[str] | None = None
    routing_signals: list[str] | None = None
    knowledge_grants: KnowledgeGrants | None = None
    enabled: StrictBool | None = None
    delegatable: StrictBool | None = None


class UpdateLLMRequest(BaseModel):
    """Payload for updating an agent's LLM provider assignment."""
    preset: str | None = None
    base_url: str | None = None
    model_config = ConfigDict(extra="forbid")
    api_key_env: str | None = None
    model: str | None = None


router = APIRouter(tags=["Agents & Settings"])


@router.get("/agents/tools")
async def list_agent_tools() -> list[dict[str, Any]]:
    """Authenticated catalog for the Agent Builder's tool picker."""
    return ToolAccess().catalog()

@router.get("/agents")
async def list_agents() -> list[dict[str, Any]]:
    """List all agents (prebuilt + custom) with their full config."""
    return soul_store.load_all_agents()


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str) -> dict[str, Any]:
    """Get a single agent's full configuration."""
    agent = soul_store.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found.")
    return agent


@router.post("/agents", status_code=201)
async def create_agent(req: CreateAgentRequest) -> dict[str, Any]:
    """Create a custom agent within the configured limit."""
    try:
        config = req.model_dump()
        created = soul_store.create_agent(config)
        return created
    except AgentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.put("/agents/{agent_id}")
async def update_agent(agent_id: str, req: UpdateAgentRequest) -> dict[str, Any]:
    """Update an existing agent's personality, tools, routing signals, or model preset."""
    updates = req.model_dump(exclude={"revision"}, exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No update fields provided.")
    try:
        if updates.get("enabled") is True:
            soul_store.load_all_agents(force_reload=True)
            existing = soul_store.get_agent(agent_id)
            if existing is None:
                raise KeyError(f"Agent '{agent_id}' not found.")
            if existing["revision"] != req.revision:
                raise AgentConflictError(f"Agent '{agent_id}' has changed. Reload and retry the edit.")
            if not existing["enabled"]:
                preset = updates.get("model_preset", existing["model_preset"])
                llm_provider.validate_definition_model(agent_id, preset)
                health = await llm_provider.check_availability(agent_id, definition_preset=preset)
                if not health["available"]:
                    raise HTTPException(409, "The selected model is unavailable. Check the model settings and try enabling the draft again.")
        updated = soul_store.update_agent(agent_id, updates, revision=req.revision)
        return updated
    except AgentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str) -> dict[str, str]:
    """Delete a custom agent. Prebuilt agents cannot be deleted."""
    try:
        soul_store.delete_agent(agent_id)
        return {"status": "deleted", "agent_id": agent_id}
    except AgentConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/agents/reload")
async def reload_agents() -> dict[str, Any]:
    """Force re-scan of the agents directory for new/changed soul files."""
    agents = soul_store.reload()
    return {"status": "reloaded", "count": len(agents), "agents": [a["id"] for a in agents]}


@router.get("/settings/llm")
async def get_llm_settings() -> dict[str, Any]:
    """Get current LLM provider configuration for all agents."""
    return llm_provider.get_all_configs()


@router.put("/settings/llm/{agent_id}")
async def update_llm_settings(agent_id: str, req: UpdateLLMRequest) -> dict[str, Any]:
    """Update an agent's LLM provider (switch between local/cloud/custom)."""
    agent = soul_store.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found.")

    try:
        result = llm_provider.update_provider(
            agent_id=agent_id,
            preset=req.preset,
            base_url=req.base_url,
            api_key_env=req.api_key_env,
            model=req.model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return result


@router.get("/settings/llm/check/{agent_id}")
async def check_llm_health(agent_id: str) -> dict[str, Any]:
    """Check whether an agent's configured LLM endpoint is reachable."""
    agent = soul_store.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found.")

    return await llm_provider.check_availability(agent_id)
