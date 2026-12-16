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
UPDATE_TOOL_SLUG = "GOOGLECALENDAR_PATCH_EVENT"
DELETE_TOOL_SLUG = "GOOGLECALENDAR_DELETE_EVENT"
GET_TOOL_SLUG = "GOOGLECALENDAR_EVENTS_GET"
AVAILABILITY_TOOL_SLUG = "GOOGLECALENDAR_FREE_BUSY_QUERY"
MANAGEMENT_TOOL_SLUGS = [TOOL_SLUG, CREATE_TOOL_SLUG, UPDATE_TOOL_SLUG,
                         DELETE_TOOL_SLUG, GET_TOOL_SLUG, AVAILABILITY_TOOL_SLUG]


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
        raise RuntimeError("Composio timed out. The operation's outcome is unconfirmed; do not retry a calendar change without checking the calendar.") from None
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
        raise ValueError("Use RFC3339 date-times with an explicit timezone offset.")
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


def _require_operator(execution_context, approved):
    if not approved:
        raise PermissionError('Calendar operations require explicit operator approval.')
    if (execution_context.is_preview or execution_context.actor.owner_id != 'local_owner'
            or not execution_context.actor.is_operator):
        raise PermissionError('Only the local operator can use Calendar outside previews.')


async def _connected():
    state = await check_connection()
    if not state['connected']:
        raise ValueError(state['message'])


async def _execute(slug, arguments):
    result = await _request('POST', f'/tools/execute/{slug}', payload={
        'connected_account_id': settings.composio_google_calendar_account_id,
        'user_id': settings.composio_user_id,
        'version': settings.composio_google_calendar_version,
        'arguments': arguments,
    })
    if result.get('successful') is not True or result.get('error'):
        raise RuntimeError('Calendar operation was not confirmed. Check the calendar before retrying a change.')
    data = result.get('data')
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = None
    if not isinstance(data, dict):
        raise RuntimeError('Calendar returned an invalid response; the operation is unconfirmed.')
    return data


def _validate_target(event_id, expected_title, expected_starts_at, expected_ends_at):
    if not isinstance(event_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{5,1024}', event_id):
        raise ValueError('Use an exact event ID returned by a Google Calendar lookup.')
    if not isinstance(expected_title, str) or len(expected_title) > 500:
        raise ValueError('Provide the current event title from the lookup.')
    start, end = _timestamp(expected_starts_at), _timestamp(expected_ends_at)
    if end <= start:
        raise ValueError('Expected event end must follow its start.')
    return start, end


async def _checked_event(event_id, expected_title, start, end):
    await _connected()
    data = await _execute(GET_TOOL_SLUG, {'calendar_id': 'primary', 'event_id': event_id})
    event = data.get('response_data', data)
    if not isinstance(event, dict) or event.get('id') != event_id:
        raise RuntimeError('Calendar did not return the requested event.')
    if (event.get('status') not in {'confirmed', 'tentative'}
            or event.get('recurrence') or event.get('recurringEventId')
            or event.get('eventType', 'default') != 'default'
            or event.get('attendees') or event.get('attendeesOmitted')
            or event.get('organizer', {}).get('self') is not True
            or event.get('locked')):
        raise ValueError('Only your own standalone timed events without guests can be changed here.')
    try:
        actual_start = _timestamp(event.get('start', {}).get('dateTime'))
        actual_end = _timestamp(event.get('end', {}).get('dateTime'))
    except (ValueError, TypeError, AttributeError):
        raise ValueError('Only timed events can be changed here; all-day events are unsupported.') from None
    if (str(event.get('summary', '(untitled)'))[:500] != expected_title
            or actual_start != start or actual_end != end):
        raise ValueError('Event details changed or do not match the approval. Look it up again and request a new approval.')
    return event


async def google_calendar_update(event_id: str, expected_title: str, expected_starts_at: str,
                                 expected_ends_at: str, title: str = None, starts_at: str = None,
                                 ends_at: str = None, *, execution_context: ToolExecutionContext,
                                 _operator_approved: bool = False):
    _require_operator(execution_context, _operator_approved)
    start, end = _validate_target(event_id, expected_title, expected_starts_at, expected_ends_at)
    if title is None and starts_at is None and ends_at is None:
        raise ValueError('Provide a new title or both new start and end times.')
    patch = {'calendar_id': 'primary', 'event_id': event_id, 'send_updates': 'none'}
    if title is not None:
        if not isinstance(title, str) or not title.strip() or len(title) > 200:
            raise ValueError('Event title must contain 1 to 200 characters.')
        patch['summary'] = title
    if starts_at is not None or ends_at is not None:
        new_start, new_end = _timestamp(starts_at), _timestamp(ends_at)
        if not timedelta(0) < new_end - new_start <= timedelta(days=7):
            raise ValueError('Event end must follow its start, with duration at most seven days.')
        patch.update(start_time=starts_at, end_time=ends_at)
    await _checked_event(event_id, expected_title, start, end)
    # PATCH preserves fields not selected by this approval. Never retry the write.
    data = await _execute(UPDATE_TOOL_SLUG, patch)
    event = data.get('response_data', data)
    if not isinstance(event, dict) or event.get('id') != event_id:
        raise RuntimeError('Calendar update was not confirmed. Check the event before retrying.')
    return {'updated': True, 'calendar': 'primary', 'event_id': event_id,
            'title': title if title is not None else expected_title,
            'starts_at': starts_at or expected_starts_at, 'ends_at': ends_at or expected_ends_at}


async def google_calendar_delete(event_id: str, expected_title: str, expected_starts_at: str,
                                 expected_ends_at: str, *, execution_context: ToolExecutionContext,
                                 _operator_approved: bool = False):
    _require_operator(execution_context, _operator_approved)
    start, end = _validate_target(event_id, expected_title, expected_starts_at, expected_ends_at)
    await _checked_event(event_id, expected_title, start, end)
    data = await _execute(DELETE_TOOL_SLUG, {'calendar_id': 'primary', 'event_id': event_id,
                                          'send_updates': 'none'})
    outcome = data.get('response_data', data)
    if not isinstance(outcome, dict) or outcome.get('status') != 'success':
        raise RuntimeError('Calendar deletion was not confirmed. Check the event before retrying.')
    return {'deleted': True, 'calendar': 'primary', 'event_id': event_id,
            'title': expected_title, 'starts_at': expected_starts_at, 'ends_at': expected_ends_at}


async def google_calendar_availability(time_min: str, time_max: str, duration_minutes: int = 30, *,
                                       execution_context: ToolExecutionContext, _operator_approved: bool = False):
    _require_operator(execution_context, _operator_approved)
    start, end = _timestamp(time_min), _timestamp(time_max)
    if not timedelta(0) < end - start <= timedelta(days=31):
        raise ValueError('Choose a window greater than zero and no longer than 31 days.')
    if type(duration_minutes) is not int or not 1 <= duration_minutes <= 10080:
        raise ValueError('Duration must be a whole number from 1 to 10080 minutes.')
    await _connected()
    data = await _execute(AVAILABILITY_TOOL_SLUG, {'timeMin': time_min, 'timeMax': time_max,
                         'items': [{'id': 'primary'}], 'timeZone': 'UTC'})
    try:
        calendars = data['calendars']
        # Only one calendar was requested. Google may resolve 'primary' to its ID.
        if not isinstance(calendars, dict) or len(calendars) != 1:
            raise ValueError()
        calendar = next(iter(calendars.values()))
        if (data.get('groups') or calendar.get('errors')
                or _timestamp(data['timeMin']) != start or _timestamp(data['timeMax']) != end
                or not isinstance(calendar['busy'], list)):
            raise ValueError()
        busy = []
        for item in calendar['busy']:
            left, right = _timestamp(item['start']), _timestamp(item['end'])
            if right <= left:
                raise ValueError()
            left, right = max(left, start), min(right, end)
            if left < right:
                busy.append((left, right))
    except (KeyError, TypeError, ValueError, AttributeError, StopIteration):
        raise RuntimeError('Availability could not be confirmed; missing or invalid free/busy data.') from None
    merged = []
    for left, right in sorted(busy):
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    free = []
    cursor = start
    for left, right in merged + [(end, end)]:
        if left - cursor >= timedelta(minutes=duration_minutes):
            free.append((cursor, left))
        cursor = max(cursor, right)
    def intervals(values):
        return [{'start': left.astimezone(start.tzinfo).isoformat(),
                 'end': right.astimezone(start.tzinfo).isoformat()} for left, right in values[:100]]
    return {'calendar': 'primary', 'time_min': time_min, 'time_max': time_max,
            'duration_minutes': duration_minutes, 'busy': intervals(merged), 'free_slots': intervals(free),
            'truncated': len(merged) > 100 or len(free) > 100,
            'scope': 'Primary calendar only; free slots are intervals, not reservations or working-hour guarantees.'}
