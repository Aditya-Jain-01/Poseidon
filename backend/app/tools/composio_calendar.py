"""Reviewed Calendar bridge; no model-selected URLs or accounts."""
from datetime import datetime, timedelta
import json
import re

import httpx

from app.config import settings
from app.models import ToolExecutionContext

BASE_URL = "https://backend.composio.dev/api/v3.1"
TOOL_SLUG = "GOOGLECALENDAR_EVENTS_LIST"
CREATE_TOOL_SLUG = "GOOGLECALENDAR_CREATE_EVENT"


def configured():
    return bool(settings.composio_api_key and settings.composio_google_calendar_account_id)


async def _request(method, path, *, payload=None):
    if not settings.composio_api_key:
        raise ValueError("Set COMPOSIO_API_KEY in .env and restart Poseidon.")
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as client:
            async with client.stream(method, BASE_URL + path,
                                     headers={"x-api-key": settings.composio_api_key}, json=payload) as response:
                if response.status_code >= 300:
                    raise RuntimeError(f"Composio request failed (HTTP {response.status_code}); check authorization and quota.")
                raw = bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 256_000:
                        raise RuntimeError("Composio response exceeded the size limit.")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise RuntimeError("Composio returned an invalid response.")
        return result
    except httpx.TimeoutException:
        raise RuntimeError("Composio timed out. The operation's outcome is unconfirmed; do not retry a creation without checking the calendar.") from None
    except httpx.HTTPError:
        raise RuntimeError("Cannot reach Composio. Check your internet connection.") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RuntimeError("Composio returned an invalid response.") from None


async def check_connection():
    if not configured():
        return {"configured": False, "connected": False,
                "message": "Set COMPOSIO_API_KEY and COMPOSIO_GOOGLE_CALENDAR_ACCOUNT_ID, then restart Poseidon."}
    account_id = settings.composio_google_calendar_account_id
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", account_id):
        raise ValueError("Invalid configured Google Calendar account ID.")
    account = await _request("GET", f"/connected_accounts/{account_id}")
    if (account.get("toolkit", {}).get("slug", "").lower() != "googlecalendar"
            or account.get("user_id") != settings.composio_user_id):
        raise PermissionError("Connected account does not match the configured Composio user and Google Calendar toolkit.")
    active = account.get("status") == "ACTIVE"
    pending = account.get("status") in {"INITIALIZING", "INITIATED"}
    return {"configured": True, "connected": active,
            "message": ("Google Calendar connected." if active else
                        "Google Calendar authorization is pending; complete the consent link." if pending else
                        "Google Calendar authorization is inactive; reconnect in Composio.")}


def _timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value):
        raise ValueError("Use RFC3339 date-times with a timezone offset for time_min and time_max.")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def google_calendar_events(time_min: str, time_max: str, *, execution_context: ToolExecutionContext):
    if execution_context.is_preview or execution_context.actor.owner_id != "local_owner" or not execution_context.actor.is_operator:
        raise PermissionError("Google Calendar is available only to the local operator outside previews.")
    start, end = _timestamp(time_min), _timestamp(time_max)
    if not timedelta(0) < end - start <= timedelta(days=31):
        raise ValueError("Choose a calendar window greater than zero and no longer than 31 days.")
    state = await check_connection()
    if not state["connected"]:
        raise ValueError(state["message"])
    result = await _request("POST", f"/tools/execute/{TOOL_SLUG}", payload={
        "connected_account_id": settings.composio_google_calendar_account_id,
        "user_id": settings.composio_user_id,
        "version": settings.composio_google_calendar_version,
        "arguments": {"calendarId": "primary", "timeMin": time_min, "timeMax": time_max,
                      "singleEvents": True, "orderBy": "startTime", "maxResults": 20,
                      "fields": "items(id,summary,start,end,status),nextPageToken"},
    })
    if result.get("successful") is not True or result.get("error"):
        raise RuntimeError("Google Calendar lookup failed. Check account authorization and calendar read permissions.")
    data = result.get("data")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise RuntimeError("Google Calendar returned an unexpected event format.")
    events = []
    for item in data["items"][:20]:
        if not isinstance(item, dict):
            raise RuntimeError("Google Calendar returned an invalid event.")
        def event_time(key):
            value = item.get(key, {})
            return {k: str(value[k])[:100] for k in ("date", "dateTime", "timeZone") if isinstance(value, dict) and k in value}
        events.append({"id": str(item.get("id", ""))[:1024],
                       "title": str(item.get("summary", "(untitled)"))[:500],
                       "start": event_time("start"), "end": event_time("end"),
                       "status": str(item.get("status", ""))[:40]})
    return {"source": "Google Calendar via Composio", "calendar": "primary",
            "time_min": time_min, "time_max": time_max, "events": events,
            "truncated": bool(data.get("nextPageToken")) or len(data["items"]) > 20}


async def google_calendar_create(title: str, starts_at: str, ends_at: str, *,
                                 execution_context: ToolExecutionContext, _operator_approved: bool = False):
    if not _operator_approved:
        raise PermissionError("Event creation requires explicit operator approval.")
    if execution_context.is_preview or execution_context.actor.owner_id != 'local_owner' or not execution_context.actor.is_operator:
        raise PermissionError("Only the local operator can create calendar events outside previews.")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("Event title must contain 1 to 200 characters.")
    start, end = _timestamp(starts_at), _timestamp(ends_at)
    if not timedelta(0) < end - start <= timedelta(days=7):
        raise ValueError("Event end must follow its start, with duration at most seven days.")
    state = await check_connection()
    if not state['connected']:
        raise ValueError(state['message'])
    # Exactly one POST. The runtime records an execution claim before this call
    # and treats a timeout/failure as uncertain, never automatically replaying it.
    result = await _request('POST', f'/tools/execute/{CREATE_TOOL_SLUG}', payload={
        'connected_account_id': settings.composio_google_calendar_account_id,
        'user_id': settings.composio_user_id,
        'version': settings.composio_google_calendar_version,
        'arguments': {'calendar_id': 'primary', 'summary': title,
                      'start_datetime': starts_at, 'end_datetime': ends_at,
                      'attendees': [], 'exclude_organizer': True, 'send_updates': 'none',
                      'create_meeting_room': False},
    })
    if result.get('successful') is not True or result.get('error'):
        raise RuntimeError('Calendar creation was not confirmed. Check the calendar before retrying.')
    data = result.get('data')
    if isinstance(data, str):
        data = json.loads(data)
    event = data.get('response_data', data) if isinstance(data, dict) else None
    if not isinstance(event, dict) or not event.get('id'):
        raise RuntimeError('Calendar returned no event ID. Check the calendar before retrying.')
    return {'created': True, 'source': 'Google Calendar via Composio', 'calendar': 'primary',
            'event_id': str(event['id'])[:1024], 'title': title,
            'starts_at': starts_at, 'ends_at': ends_at, 'attendees': [],
            'html_link': str(event.get('htmlLink', ''))[:2000]}
