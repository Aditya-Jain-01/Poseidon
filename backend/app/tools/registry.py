"""Authoritative registry for reviewed built-in and deferred external tools.

All tools (native and MCP) share this unified interface and least-privilege boundary.
"""
from __future__ import annotations

import asyncio
import inspect
from typing import Any, Callable
from app.agents.profiles import soul_store
from app.models import RESERVED_ARGUMENTS
from app.security.sandbox import ExecutionGuard
from app.tools.builtins import calendar, crm, knowledge, notes_reminders, skill_manage
from app.tools.composio_calendar import (google_calendar_events, google_calendar_create,
    google_calendar_update, google_calendar_delete, google_calendar_availability)


def _schema(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
        },
    }


def _optional_query(description: str) -> dict[str, Any]:
    """JSON Schema for search text that providers may legitimately emit as null."""
    return {
        "anyOf": [{"type": "string"}, {"type": "null"}],
        "description": description,
        "default": "",
    }


# Tier meanings:
#   auto             — runs without user interaction
#   guarded_auto     — auto but NoteGuard may escalate to approval
#   approval_required — always pauses for operator confirmation
BASE_TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "crm_read": {"name": "crm_read", "description": "Search local CRM contacts.", "tier": "auto", "base_tier": "auto", "has_side_effects": False, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": crm.crm_read, "schema": _schema("crm_read", "Search local CRM contacts.", {"query": _optional_query("Case-insensitive search text. Use null or an empty string to return all contacts.")})},
    "crm_write": {"name": "crm_write", "description": "Create, update, or delete a local CRM contact.", "tier": "approval_required", "base_tier": "approval_required", "has_side_effects": True, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": crm.crm_write, "schema": _schema("crm_write", "Create, update, or delete a local CRM contact.", {"action": {"type": "string", "enum": ["create", "update", "delete"]}, "contact": {"type": "object"}, "contact_id": {"type": "string"}}, ["action"])},
    "notes_reminders_read": {"name": "notes_reminders_read", "description": "Read local notes and reminders.", "tier": "auto", "base_tier": "auto", "has_side_effects": False, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": notes_reminders.notes_reminders_read, "schema": _schema("notes_reminders_read", "Read local notes and reminders.", {"query": _optional_query("Case-insensitive search text. Use null or an empty string to return all notes and reminders.")})},
    "notes_reminders_create": {"name": "notes_reminders_create", "description": "Create a note or reminder.", "tier": "guarded_auto", "base_tier": "guarded_auto", "has_side_effects": True, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": notes_reminders.notes_reminders_create, "schema": _schema("notes_reminders_create", "Create a note or reminder.", {"kind": {"type": "string", "enum": ["note", "reminder"]}, "text": {"type": "string"}, "due_at": {"type": "string"}}, ["kind", "text"])},
    "notes_reminders_delete": {"name": "notes_reminders_delete", "description": "Delete a note or reminder.", "tier": "approval_required", "base_tier": "approval_required", "has_side_effects": True, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": notes_reminders.notes_reminders_delete, "schema": _schema("notes_reminders_delete", "Delete a note or reminder.", {"kind": {"type": "string", "enum": ["note", "reminder"]}, "item_id": {"type": "string"}}, ["kind", "item_id"])},
    "calendar_read": {"name": "calendar_read", "description": "Read local calendar events.", "tier": "auto", "base_tier": "auto", "has_side_effects": False, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": calendar.calendar_read, "schema": _schema("calendar_read", "Read local calendar events.", {"query": _optional_query("Case-insensitive search text. Use null or an empty string to return all local events.")})},
    "calendar_create": {"name": "calendar_create", "description": "Create a local calendar event.", "tier": "approval_required", "base_tier": "approval_required", "has_side_effects": True, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": calendar.calendar_create, "schema": _schema("calendar_create", "Create a local calendar event.", {"title": {"type": "string"}, "starts_at": {"type": "string"}, "ends_at": {"type": "string"}, "description": {"type": "string"}}, ["title", "starts_at"])},
    "skill_manage_read": {"name": "skill_manage_read", "description": "List procedural skills.", "tier": "auto", "base_tier": "auto", "has_side_effects": False, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": skill_manage.skill_manage_read, "schema": _schema("skill_manage_read", "List procedural skills.", {"query": _optional_query("Case-insensitive search text. Use null or an empty string to return all skills.")})},
    "skill_manage_write": {"name": "skill_manage_write", "description": "Create a procedural skill.", "tier": "approval_required", "base_tier": "approval_required", "has_side_effects": True, "timeout_seconds": 5, "trusted_provenance": "built_in", "allowed_agents": ["*"], "handler": skill_manage.skill_manage_write, "schema": _schema("skill_manage_write", "Create a procedural skill.", {"name": {"type": "string"}, "description": {"type": "string"}, "triggers": {"type": "array", "items": {"type": "string"}}, "content": {"type": "string"}}, ["name", "description", "triggers", "content"])},
}

for handler, description in (
    (knowledge.search_brain, "Search granted Brain passages."),
    (knowledge.search_facts, "Search granted saved facts."),
    (knowledge.search_episodes, "Search granted conversation episodes."),
):
    name = handler.__name__
    BASE_TOOL_REGISTRY[name] = {
        "name": name, "description": description, "tier": "auto", "base_tier": "auto",
        "has_side_effects": False, "timeout_seconds": 10, "trusted_provenance": "built_in",
        "allowed_agents": ["*"], "handler": handler,
        "schema": _schema(name, description, {
            "query": {"type": "string", "minLength": 1, "maxLength": 2000},
        }, ["query"]),
    }

BASE_TOOL_REGISTRY['google_calendar_events'] = {
    'name': 'google_calendar_events', 'description': 'Read events from your connected Google Calendar.',
    'tier': 'approval_required', 'base_tier': 'approval_required', 'has_side_effects': False,
    'timeout_seconds': 35, 'trusted_provenance': 'external', 'allowed_agents': ['*'],
    'handler': google_calendar_events,
    'schema': _schema('google_calendar_events',
        'Read up to 20 events from the connected primary Google Calendar. Requires approval. '
        'Use explicit date-times with timezone offsets; maximum window is 31 days. '
        'This reads Google Calendar, not local calendar records. Never invent events.',
        {'time_min': {'type': 'string', 'description': 'Start of window, e.g. 2026-12-14T00:00:00+05:30'},
         'time_max': {'type': 'string', 'description': 'Exclusive end of window with timezone offset'}},
        ['time_min', 'time_max']),
}


BASE_TOOL_REGISTRY['google_calendar_create'] = {
    'name': 'google_calendar_create', 'description': 'Create a Google Calendar event after approval.',
    'tier': 'approval_required', 'base_tier': 'approval_required', 'has_side_effects': True,
    'timeout_seconds': 35, 'trusted_provenance': 'external', 'allowed_agents': ['*'],
    'handler': google_calendar_create,
    'schema': _schema('google_calendar_create',
        'Create one timed event on the connected primary Google Calendar after approval. '
        'Use exact timezone-qualified start/end timestamps. No attendees, invitations, recurrence or Meet link. '
        'Never retry an uncertain creation without checking the calendar.',
        {'title': {'type': 'string'}, 'starts_at': {'type': 'string', 'description': 'RFC3339 with timezone offset'},
         'ends_at': {'type': 'string', 'description': 'RFC3339 with timezone offset'}},
        ['title', 'starts_at', 'ends_at']),
}


_EVENT_TARGET = {
    'event_id': {'type': 'string', 'description': 'Exact ID from google_calendar_events; never guess.'},
    'expected_title': {'type': 'string', 'description': 'Current title from the event lookup.'},
    'expected_starts_at': {'type': 'string', 'description': 'Current start dateTime from the lookup, with timezone.'},
    'expected_ends_at': {'type': 'string', 'description': 'Current end dateTime from the lookup, with timezone.'},
}
for handler, description, properties, required, side_effects in (
    (google_calendar_update,
     'Update the title or times of one Google Calendar event after approval. First look up its exact ID, '
     'current title and times. Supply both new times to reschedule. Only your own standalone timed '
     'events without guests; no recurring or all-day events. Never retry an uncertain change.',
     {**_EVENT_TARGET, 'title': {'type': 'string', 'description': 'Optional new title.'},
      'starts_at': {'type': 'string', 'description': 'New RFC3339 start with timezone; requires ends_at.'},
      'ends_at': {'type': 'string', 'description': 'New RFC3339 end with timezone; requires starts_at.'}},
     list(_EVENT_TARGET), True),
    (google_calendar_delete,
     'Delete one Google Calendar event after approval. First look up its exact ID, current title and times. '
     'Only your own standalone timed events without guests; no recurring or all-day events. '
     'Never retry an uncertain deletion.', _EVENT_TARGET, list(_EVENT_TARGET), True),
    (google_calendar_availability,
     'Check primary Google Calendar free/busy and find free intervals after approval. '
     'Use timezone-qualified time_min/time_max, window up to 31 days. duration_minutes defaults to 30. '
     'Other calendars are not checked; free intervals are not reservations. Use the requested working-hour window.',
     {'time_min': {'type': 'string'}, 'time_max': {'type': 'string'},
      'duration_minutes': {'type': 'integer', 'minimum': 1, 'maximum': 10080}},
     ['time_min', 'time_max'], False),
):
    BASE_TOOL_REGISTRY[handler.__name__] = {
        'name': handler.__name__, 'description': description, 'tier': 'approval_required',
        'base_tier': 'approval_required', 'has_side_effects': side_effects,
        'timeout_seconds': 55, 'trusted_provenance': 'external', 'allowed_agents': ['*'],
        'handler': handler, 'schema': _schema(handler.__name__, description, properties, required),
    }


def is_reviewed_calendar_bridge(tool):
    """Allow only this reviewed fixed HTTP handler, never arbitrary plugins."""
    expected = {'google_calendar_events': (google_calendar_events, False),
                'google_calendar_create': (google_calendar_create, True),
                'google_calendar_update': (google_calendar_update, True),
                'google_calendar_delete': (google_calendar_delete, True),
                'google_calendar_availability': (google_calendar_availability, False)}.get((tool or {}).get('name'))
    return bool(tool and expected and tool.get('handler') is expected[0]
                and tool.get('trusted_provenance') == 'external'
                and tool.get('base_tier') == 'approval_required'
                and tool.get('has_side_effects') is expected[1])


_REQUIRED_FIELDS = {"name", "description", "schema", "base_tier", "has_side_effects", "timeout_seconds", "trusted_provenance", "allowed_agents", "handler"}

# Presentation metadata is kept separate from executable tool definitions.
# These connector entries are informational only: no schema or handler exists.
_TOOL_LABELS = {
    "crm_read": "Search contacts",
    "crm_write": "Manage contacts",
    "notes_reminders_read": "Read notes and reminders",
    "notes_reminders_create": "Create note or reminder",
    "notes_reminders_delete": "Delete note or reminder",
    "calendar_read": "Read local calendar",
    "calendar_create": "Create local event",
    "google_calendar_events": "Read Google Calendar",
    "google_calendar_create": "Create Google Calendar event",
    "google_calendar_update": "Update Google Calendar event",
    "google_calendar_delete": "Delete Google Calendar event",
    "google_calendar_availability": "Check Google Calendar availability",
    "skill_manage_read": "List skills",
    "skill_manage_write": "Create skill",
}

_UNAVAILABLE_CONNECTORS = (
    {"id": "slack_messages", "label": "Slack", "description": "Slack connector is not installed.", "prerequisites": ["Implement and connect Slack"]},
)


def validate_registry(registry: dict[str, dict[str, Any]] | None = None) -> None:
    """Fail closed when a registry entry could expose trusted inputs to models."""
    for key, tool in (registry or BASE_TOOL_REGISTRY).items():
        missing = _REQUIRED_FIELDS - tool.keys()
        if missing or tool.get("name") != key:
            raise ValueError(f"Invalid tool registry entry {key}: missing {sorted(missing)}")
        if tool["trusted_provenance"] not in {"built_in", "mcp", "external"}:
            raise ValueError(f"Invalid tool provenance for {key}")
        if type(tool["has_side_effects"]) is not bool:
            raise ValueError(f"Tool {key} must explicitly classify side effects")
        properties = tool["schema"]["function"]["parameters"].get("properties", {})
        forbidden = RESERVED_ARGUMENTS.intersection(properties)
        if forbidden:
            raise ValueError(f"Tool {key} exposes trusted fields: {sorted(forbidden)}")


def get_all_tools() -> dict[str, dict[str, Any]]:
    """Expose reviewed built-ins and the fixed Calendar HTTP bridge."""
    tools = dict(BASE_TOOL_REGISTRY)
    validate_registry(tools)
    return tools


def tool_catalog() -> list[dict[str, Any]]:
    """Describe real tools and known missing connectors without granting them.

    Read-only means reviewed built-ins with no side effects and automatic tier,
    or the fixed Calendar lookup (which still requires operator approval).
    """
    catalog = []
    for name, tool in get_all_tools().items():
        available = (tool["trusted_provenance"] == "built_in" and callable(tool["handler"])) or is_reviewed_calendar_bridge(tool)
        read_only = available and tool["has_side_effects"] is False and (tool["base_tier"] == "auto" or is_reviewed_calendar_bridge(tool))
        catalog.append({
            "id": name,
            "label": _TOOL_LABELS.get(name, name.replace("_", " ").capitalize()),
            "description": tool["description"],
            "access": "read" if read_only else "write",
            "available": available,
            "prerequisites": [] if available else ["Install and review the connector handler"],
            "approval_tier": tool["base_tier"],
        })
    for connector in _UNAVAILABLE_CONNECTORS:
        catalog.append({
            **connector,
            "access": "write",  # Unknown external effects are never assumed safe.
            "available": False,
            "approval_tier": "approval_required",
        })
    return catalog


def validate_tool_grants(tool_ids: list[str], *, allow_wildcard: bool = False) -> None:
    """Reject unknown, unavailable, and wildcard grants for custom agents."""
    catalog = {item["id"]: item for item in tool_catalog()}
    for tool_id in tool_ids:
        if tool_id == "*" and allow_wildcard:
            continue
        item = catalog.get(tool_id)
        if item is None or not item["available"]:
            raise ValueError(f"Tool '{tool_id}' is unknown or unavailable.")


def get_tier(tool_name: str) -> str:
    """Look up a tool's security tier; unknown tools default to approval_required."""
    tool = get_all_tools().get(tool_name)
    return tool.get("tier", "approval_required") if tool else "approval_required"


def get_tool(tool_name: str) -> dict[str, Any] | None:
    return get_all_tools().get(tool_name)


def get_tools_for_agent(agent_id: str = "poseidon") -> list[dict[str, Any]]:
    """Return tool schemas available for the agent."""
    all_tools = get_all_tools()
    agent = soul_store.get_agent(agent_id)
    if agent:
        names = agent.get("tools", [])
        if '*' in names:
            return [t['schema'] for t in all_tools.values()]
        return [all_tools[name]["schema"] for name in names if name in all_tools]
    return []


async def execute_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Execute a reviewed built-in through the in-process validation guard."""
    tool = get_tool(tool_name)
    if not tool:
        raise ValueError(f"Unknown tool: {tool_name}")
    if tool['trusted_provenance'] != 'built_in':
        raise PermissionError('External handlers are disabled until isolated execution is available')
    if tool['base_tier'] != 'auto' or tool['has_side_effects']:
        raise PermissionError('This helper only executes read-only built-in tools')
    if 'execution_context' in inspect.signature(tool['handler']).parameters:
        raise PermissionError('This tool requires a trusted run context')

    from app.security.guardrails import guardrail_store
    guardrail_store.require_active()

    args = arguments or {}
    handler = tool["handler"]

    return await ExecutionGuard.execute(tool_name, handler, args, timeout_seconds=tool.get('timeout_seconds', 5))
