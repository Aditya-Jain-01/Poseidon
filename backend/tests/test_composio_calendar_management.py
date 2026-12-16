from copy import deepcopy
from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.config import settings
from app.models import ActorContext, ConversationKey, ToolExecutionContext, InboundEvent
from app.tools import composio_calendar as calendar
from app.tools.execution import ToolExecutionService
from app.tools.policy import ToolPolicyService
from app.tools.registry import get_tool, tool_catalog

TARGET = {'event_id': 'event123', 'expected_title': 'Focus',
          'expected_starts_at': '2026-12-17T10:00:00+05:30',
          'expected_ends_at': '2026-12-17T10:30:00+05:30'}
WINDOW = {'time_min': '2026-12-17T09:00:00+05:30', 'time_max': '2026-12-17T12:00:00+05:30'}
EVENT = {'id': 'event123', 'summary': 'Focus', 'status': 'confirmed',
         'organizer': {'self': True}, 'start': {'dateTime': TARGET['expected_starts_at']},
         'end': {'dateTime': TARGET['expected_ends_at']}}
ACCOUNT = {'toolkit': {'slug': 'googlecalendar'}, 'user_id': 'local_owner', 'status': 'ACTIVE'}


def context(**kwargs):
    actor = ActorContext(owner_id='local_owner', is_operator=True)
    key = ConversationKey(owner_id='local_owner', channel='web', channel_account_id='local_browser', thread_id='management')
    return ToolExecutionContext(actor=actor, conversation_key=key, run_id='management', agent_id='poseidon', **kwargs)


def call(name):
    args = dict(WINDOW) if name == 'availability' else dict(TARGET)
    if name == 'update':
        args['title'] = 'Updated focus'
    return {'id': 'call-management', 'name': 'google_calendar_' + name, 'arguments': args}


def success(data):
    return {'successful': True, 'data': data}


def provider(monkeypatch, name, event=None, outcome=None):
    responses = [deepcopy(ACCOUNT)]
    if name != 'availability':
        responses.append(success(deepcopy(EVENT if event is None else event)))
    default = ({'response_data': {'status': 'success'}} if name == 'delete' else
               {'id': 'event123'} if name == 'update' else
               {'timeMin': WINDOW['time_min'], 'timeMax': WINDOW['time_max'], 'calendars': {'primary': {'busy': []}}})
    responses.append(success(default) if outcome is None else outcome)
    request = AsyncMock(side_effect=responses)
    monkeypatch.setattr(calendar, '_request', request)
    return request


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setattr(settings, 'composio_api_key', 'test-management-key')
    monkeypatch.setattr(settings, 'composio_google_calendar_account_id', 'ca_test')
    monkeypatch.setattr(settings, 'composio_user_id', 'local_owner')


@pytest.mark.asyncio
@pytest.mark.parametrize('name', ['update', 'delete', 'availability'])
async def test_all_new_tools_require_approval_and_reject_preview(monkeypatch, name):
    request = provider(monkeypatch, name)
    item = call(name)
    policy = ToolPolicyService().evaluate(item, context(), agent_allowed_tools=[item['name']], calls_used=0, max_calls=5)
    assert policy.decision == 'require_approval'
    with pytest.raises(PermissionError):
        await ToolExecutionService().execute(item, context())
    with pytest.raises(PermissionError):
        await get_tool(item['name'])['handler'](**item['arguments'], execution_context=context())
    with pytest.raises(PermissionError):
        await ToolExecutionService().execute(item, context(is_preview=True), approval_granted=True)
    request.assert_not_awaited()
    catalog = {tool['id']: tool for tool in tool_catalog()}
    assert catalog[item['name']]['available']


@pytest.mark.asyncio
@pytest.mark.parametrize('name', ['update', 'delete'])
async def test_fixed_account_and_write_fields(monkeypatch, name):
    request = provider(monkeypatch, name)
    result = await ToolExecutionService().execute(call(name), context(), approval_granted=True)
    assert result['event_id'] == TARGET['event_id']
    assert request.await_count == 3
    sent = request.await_args.kwargs['payload']
    assert sent['connected_account_id'] == 'ca_test' and sent['user_id'] == 'local_owner'
    assert sent['version'] == '20261207_00'
    expected = {'calendar_id': 'primary', 'event_id': 'event123', 'send_updates': 'none'}
    if name == 'update':
        expected['summary'] = 'Updated focus'
    assert sent['arguments'] == expected  # no attendee/description/recurrence replacement


@pytest.mark.asyncio
async def test_reschedule_uses_both_times_and_preserves_title(monkeypatch):
    request = provider(monkeypatch, 'update')
    item = call('update'); item['arguments'].pop('title')
    item['arguments'].update(starts_at='2026-12-17T11:00:00+05:30', ends_at='2026-12-17T11:45:00+05:30')
    result = await ToolExecutionService().execute(item, context(), approval_granted=True)
    sent = request.await_args.kwargs['payload']['arguments']
    assert 'summary' not in sent and sent['start_time'] == item['arguments']['starts_at']
    assert sent['end_time'] == item['arguments']['ends_at'] and result['title'] == 'Focus'


@pytest.mark.asyncio
@pytest.mark.parametrize('change', [
    {'summary': 'Changed'}, {'start': {'dateTime': '2026-12-17T11:00:00+05:30'}},
    {'recurrence': ['RRULE:FREQ=DAILY']}, {'recurringEventId': 'series'},
    {'attendees': [{'email': 'guest@example.com'}]}, {'attendeesOmitted': True},
    {'organizer': {'self': False}}, {'start': {'date': '2026-12-17'}},
    {'status': 'cancelled'}, {'eventType': 'outOfOffice'}, {'locked': True}, {'id': 'wrong-id'},
])
@pytest.mark.parametrize('name', ['update', 'delete'])
async def test_stale_or_unsupported_target_never_mutates(monkeypatch, name, change):
    request = provider(monkeypatch, name, event={**EVENT, **change})
    with pytest.raises((ValueError, RuntimeError)):
        await ToolExecutionService().execute(call(name), context(), approval_granted=True)
    assert request.await_count == 2
    assert request.await_args.args[1].endswith(calendar.GET_TOOL_SLUG)


@pytest.mark.asyncio
@pytest.mark.parametrize('change', [{'event_id': '../other'}, {'title': ''}, {'starts_at': 'tomorrow'},
                                    {'starts_at': '2026-12-17T11:00:00+05:30'},
                                    {'expected_ends_at': '2026-12-17T09:00:00+05:30'}])
async def test_invalid_update_never_contacts_provider(monkeypatch, change):
    request = provider(monkeypatch, 'update')
    item = call('update'); item['arguments'].update(change)
    with pytest.raises(ValueError):
        await ToolExecutionService().execute(item, context(), approval_granted=True)
    request.assert_not_awaited()


@pytest.mark.asyncio
async def test_availability_merges_clips_and_filters_gaps(monkeypatch):
    def interval(start, end):
        return {'start': f'2026-12-17T{start}:00+05:30', 'end': f'2026-12-17T{end}:00+05:30'}
    busy = [interval('10:15', '10:45'), interval('08:00', '09:15'),
            interval('10:00', '10:30'), interval('11:30', '13:00')]
    request = provider(monkeypatch, 'availability', outcome=success({
        'timeMin': WINDOW['time_min'], 'timeMax': WINDOW['time_max'],
        'calendars': {'resolved-id': {'busy': busy}}}))
    result = await ToolExecutionService().execute(call('availability'), context(), approval_granted=True)
    assert result['free_slots'] == [interval('09:15', '10:00'), interval('10:45', '11:30')]
    assert len(result['busy']) == 3 and not result['truncated']
    assert request.await_args.kwargs['payload']['arguments']['items'] == [{'id': 'primary'}]


@pytest.mark.asyncio
async def test_empty_busy_is_free_but_duration_can_exceed_window(monkeypatch):
    provider(monkeypatch, 'availability')
    result = await ToolExecutionService().execute(call('availability'), context(), approval_granted=True)
    assert result['free_slots'] == [{'start': WINDOW['time_min'], 'end': WINDOW['time_max']}]
    provider(monkeypatch, 'availability')
    item = call('availability'); item['arguments']['duration_minutes'] = 181
    result = await ToolExecutionService().execute(item, context(), approval_granted=True)
    assert result['free_slots'] == []


@pytest.mark.asyncio
@pytest.mark.parametrize('data', [{}, {'calendars': {}},
    {'calendars': {'primary': {'errors': [{'reason': 'notFound'}], 'busy': []}}},
    {'calendars': {'primary': {'busy': [{'start': 'bad', 'end': 'bad'}]}}},
    {'calendars': {'primary': {}}}, {'calendars': {'primary': {'busy': []}}, 'timeMax': '2026-12-17T10:00:00+05:30'}])
async def test_invalid_availability_is_not_reported_as_free(monkeypatch, data):
    provider(monkeypatch, 'availability', outcome=success({'timeMin': WINDOW['time_min'], 'timeMax': WINDOW['time_max'], **data}))
    with pytest.raises(RuntimeError, match='Availability'):
        await ToolExecutionService().execute(call('availability'), context(), approval_granted=True)


@pytest.mark.asyncio
@pytest.mark.parametrize('name', ['update', 'delete', 'availability'])
@pytest.mark.parametrize('decision', ['approved', 'denied'])
async def test_runtime_binds_arguments_denies_and_prevents_replay(monkeypatch, tmp_path, name, decision):
    from app.runtime.graph import HarnessRuntime, HarnessServices, run_agent, resume_approval
    from app.runtime.approval_store import ApprovalStore
    request = provider(monkeypatch, name)
    item = call(name)
    llm = AsyncMock(side_effect=[{'tool_calls': [item]}, {'content': 'Finished.'}])
    runtime = HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(tmp_path / 'management.db'),
        llm_call=llm, tool_schemas=lambda _: [get_tool(item['name'])['schema']]))
    ctx = context()
    first = await run_agent(InboundEvent(actor=ctx.actor, conversation_key=ctx.conversation_key, text='Calendar operation'),
                            'management', runtime=runtime)
    approval = first['approval_request']
    assert approval['arguments'] == item['arguments']
    request.assert_not_awaited()
    altered = deepcopy(item)
    altered['arguments']['time_max' if name == 'availability' else 'event_id'] = 'different'
    with pytest.raises(ValueError, match='arguments'):
        runtime.services.approvals.validate(runtime.services.approvals.get(approval['id']), 'local_owner',
                                            altered, ctx.conversation_key.model_dump())
    await resume_approval(approval['id'], decision, runtime=runtime)
    expected = (2 if name == 'availability' else 3) if decision == 'approved' else 0
    assert request.await_count == expected
    with pytest.raises(ValueError):
        await resume_approval(approval['id'], decision, runtime=runtime)
    assert request.await_count == expected


@pytest.mark.asyncio
@pytest.mark.parametrize('name', ['update', 'delete'])
@pytest.mark.parametrize('outcome', [{'successful': False, 'error': 'private failure'}, success('bad json'), success({})])
async def test_uncertain_writes_stop_without_retry(monkeypatch, tmp_path, name, outcome):
    from app.runtime.graph import HarnessRuntime, HarnessServices, run_agent, resume_approval
    from app.runtime.approval_store import ApprovalStore
    request = provider(monkeypatch, name, outcome=outcome)
    item = call(name)
    llm = AsyncMock(return_value={'tool_calls': [item]})
    runtime = HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(tmp_path / 'uncertain.db'),
        llm_call=llm, tool_schemas=lambda _: [get_tool(item['name'])['schema']]))
    ctx = context()
    first = await run_agent(InboundEvent(actor=ctx.actor, conversation_key=ctx.conversation_key, text='Change Calendar'),
                            'uncertain', runtime=runtime)
    result = await resume_approval(first['approval_request']['id'], 'approved', runtime=runtime)
    assert 'uncertain' in result['reply'].lower()
    assert request.await_count == 3 and llm.await_count == 1
