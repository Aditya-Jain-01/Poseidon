"""Store validated drop-in agent definitions in *.soul.md files."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import logging
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import RLock
from typing import Any
from uuid import uuid4

import yaml
from pydantic import TypeAdapter

from app.agents.definitions import AgentDefinition, AgentId, DisplayName
from app.config import settings
from app.agents.definitions import KnowledgeGrant

PREBUILT_IDS = ("poseidon", "nereus", "kraken")
_SOUL_SUFFIX = ".soul.md"
# Poseidon runs in one local process. Serialize mutations across store instances.
_STORE_LOCK = RLock()
_LOGGER = logging.getLogger(__name__)


class AgentConflictError(ValueError):
    """A duplicate ID or stale edit conflicts with the current store."""


def _get_agents_dir() -> Path:
    """Resolve the directory containing *.soul.md files."""
    return Path(settings.agents_dir) if settings.agents_dir else Path(settings.poseidon_db_path).parent / "agents"


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Read YAML metadata and the Markdown instructions."""
    match = re.match(r"^---[ \t]*\r?\n(.*?)^---[ \t]*(?:\r?\n|$)(.*)$", text, re.DOTALL | re.MULTILINE)
    if match is None:
        if re.match(r"^---[ \t]*(?:\r?\n|$)", text):
            raise ValueError("Soul file frontmatter is missing its closing delimiter.")
        return {}, text.strip()

    metadata = yaml.safe_load(match.group(1))
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValueError("Soul file frontmatter must be a mapping.")
    return metadata, match.group(2).strip()


def _dump_frontmatter(metadata: dict[str, Any], body: str) -> str:
    fm_yaml = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{fm_yaml}\n---\n\n{body}\n"


def _validate_definition(agent_id: str, metadata: dict[str, Any], personality: str) -> AgentDefinition:
    from app.agents.providers import llm_provider
    from app.tools.registry import validate_tool_grants

    if "knowledge" in metadata and "knowledge_grants" not in metadata:
        old = KnowledgeGrant.model_validate(metadata["knowledge"])
        metadata = {**metadata, "knowledge_grants": {
            "brain": {"mode": "all_owned" if old.brain == "all" else old.brain, "source_ids": old.brain_source_ids},
            "facts": old.facts, "episodes": old.episodes,
        }}
    definition = AgentDefinition.model_validate({
        "display_name": agent_id.capitalize(),
        "avatar": agent_id[:1].upper(),
        "color": {"poseidon": "#39ff14", "nereus": "#00bfff"}.get(agent_id, "#ff4500"),
        "role": "Specialized Agent",
        "description": "",
        "model_preset": "cloud_free",
        "tools": [],
        "routing_signals": [],
        **metadata,
        "id": agent_id,
        "personality": personality,
        "is_prebuilt": True if agent_id in PREBUILT_IDS else metadata.get("is_prebuilt", False),
    })
    llm_provider.validate_definition_model(agent_id, definition.model_preset)

    validate_tool_grants(definition.tools, allow_wildcard=definition.is_prebuilt)
    return definition


class SoulStore:
    """Manage the current agent definitions, with explicit reloads for disk edits."""

    def __init__(self) -> None:
        self._cache: dict[str, dict[str, Any]] = {}
        self._loaded = False

    def load_all_agents(self, force_reload: bool = False) -> list[dict[str, Any]]:
        with _STORE_LOCK:
            if self._loaded and not force_reload:
                return deepcopy(list(self._cache.values()))

            discovered: dict[str, dict[str, Any]] = {}
            for path in sorted(_get_agents_dir().glob(f"*{_SOUL_SUFFIX}")):
                agent_id = path.name.removesuffix(_SOUL_SUFFIX).lower()
                try:
                    if agent_id in discovered:
                        raise ValueError(f"Duplicate agent ID '{agent_id}'.")
                    raw = path.read_bytes()
                    metadata, body = _parse_frontmatter(raw.decode("utf-8"))
                    definition = _validate_definition(agent_id, metadata, body)
                    discovered[agent_id] = {
                        **definition.model_dump(),
                        "revision": sha256(raw).hexdigest(),
                        "file_path": str(path),
                    }
                except (OSError, ValueError, yaml.YAMLError) as exc:
                    _LOGGER.warning("Unable to load soul file %s: %s", path.name, exc)

            ordered = {agent_id: discovered.pop(agent_id) for agent_id in PREBUILT_IDS if agent_id in discovered}
            ordered.update(sorted(discovered.items()))
            self._cache = ordered
            self._loaded = True
            return deepcopy(list(ordered.values()))

    def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        with _STORE_LOCK:
            if not self._loaded:
                self.load_all_agents()
            return deepcopy(self._cache.get(agent_id.lower()))

    def get_custom_count(self) -> int:
        return sum(not agent["is_prebuilt"] for agent in self.load_all_agents())

    def create_agent(self, config: dict[str, Any]) -> dict[str, Any]:
        """Validate and atomically save a new custom agent."""
        raw_id = config.get("id")
        name = TypeAdapter(DisplayName).validate_python(config.get("display_name", raw_id))
        agent_id = (
            TypeAdapter(AgentId).validate_python(raw_id)
            if raw_id is not None
            else re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_")[:64] or "agent_custom"
        )
        if agent_id in PREBUILT_IDS or Path(agent_id).is_reserved():
            raise ValueError(f"Agent ID '{agent_id}' is reserved.")

        with _STORE_LOCK:
            agents_dir = _get_agents_dir()
            saved_paths = list(agents_dir.glob(f"*{_SOUL_SUFFIX}"))
            if any(path.name.lower() == f"{agent_id}{_SOUL_SUFFIX}" for path in saved_paths):
                raise AgentConflictError(f"Agent with ID '{agent_id}' already exists.")
            self.load_all_agents(force_reload=True)
            prebuilt_paths = {Path(agent["file_path"]) for agent in self._cache.values() if agent["is_prebuilt"]}
            custom_count = sum(path not in prebuilt_paths for path in saved_paths)
            limit = settings.poseidon_max_custom_agents
            if custom_count >= limit:
                raise ValueError(f"Maximum limit of {limit} custom agents reached.")

            definition = _validate_definition(
                agent_id,
                {
                    "avatar": agent_id[0].upper(),
                    "color": "#a855f7",
                    "model_preset": "local",
                    "routing_signals": [agent_id],
                    **config,
                    "display_name": name,
                    "is_prebuilt": False,
                },
                config.get("personality", f"# {name}\n\nYou are a specialized agent."),
            )
            return self._save(agents_dir / f"{agent_id}{_SOUL_SUFFIX}", definition)

    def update_agent(self, agent_id: str, updates: dict[str, Any], *, revision: str) -> dict[str, Any]:
        """Apply a partial update only to the revision the caller read."""
        with _STORE_LOCK:
            self.load_all_agents(force_reload=True)
            existing = self.get_agent(agent_id)
            if not existing:
                raise KeyError(f"Agent '{agent_id}' not found.")
            if revision != existing["revision"]:
                raise AgentConflictError(f"Agent '{agent_id}' has changed. Reload and retry the edit.")

            changes = {field: value for field, value in updates.items()
                       if field in AgentDefinition.model_fields and field not in {"id", "is_prebuilt"}}
            # Disabling also clears delegation eligibility unless explicitly supplied.
            if changes.get("enabled") is False:
                changes.setdefault("delegatable", False)
            candidate = {**existing, **changes}
            definition = _validate_definition(existing["id"], candidate, candidate["personality"])
            return self._save(Path(existing["file_path"]), definition)

    def _save(self, path: Path, definition: AgentDefinition) -> dict[str, Any]:
        metadata = definition.model_dump(exclude={"id", "personality"})
        # Include a distinct generation even when an edit restores earlier content.
        metadata["_generation"] = uuid4().hex
        personality = definition.personality.strip()
        content = _dump_frontmatter(metadata, personality).encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

        saved = {
            **definition.model_dump(),
            "personality": personality,
            "revision": sha256(content).hexdigest(),
            "file_path": str(path),
        }
        self._cache[definition.id] = saved
        return deepcopy(saved)

    def delete_agent(self, agent_id: str) -> bool:
        """Delete a custom agent."""
        with _STORE_LOCK:
            self.load_all_agents(force_reload=True)
            existing = self.get_agent(agent_id)
            if not existing:
                raise KeyError(f"Agent '{agent_id}' not found.")
            if existing["is_prebuilt"]:
                raise ValueError(f"Cannot delete prebuilt agent '{agent_id}'. You may edit it instead.")
            from app.orchestration.store import agent_has_active_tasks

            if agent_has_active_tasks(Path(settings.poseidon_db_path), existing["id"]):
                raise AgentConflictError("An active task references this agent. Disable it instead.")
            Path(existing["file_path"]).unlink()
            del self._cache[existing["id"]]
            return True

    def build_system_prompt(self, agent_id: str) -> str:
        agent = self.get_agent(agent_id) or self.get_agent("poseidon")
        if not agent:
            return "You are Poseidon, a personal AI assistant. Be concise and direct."
        return agent["personality"]

    def get_routing_signals(self) -> dict[str, str]:
        signals: dict[str, str] = {}
        for agent in self.load_all_agents():
            if agent["enabled"]:
                for signal in agent["routing_signals"]:
                    cleaned = signal.strip().lower()
                    if cleaned:
                        signals[cleaned] = agent["id"]
        return signals

    def reload(self) -> list[dict[str, Any]]:
        return self.load_all_agents(force_reload=True)


soul_store = SoulStore()
