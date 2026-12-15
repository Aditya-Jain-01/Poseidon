import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from app.config import settings
from app.models import ActorContext, ConversationKey, ToolExecutionContext, InboundEvent
from app.tools import composio_calendar as calendar
from app.tools.execution import ToolExecutionService
from app.tools.policy import ToolPolicyService
from app.tools.registry import BASE_TOOL_REGISTRY, get_tool
from app.security.secrets import redact

ARGS = {'time_min': '2026-12-14T00:00:00+05:30', 'time_max': '2026-12-15T00:00:00+05:30'}
CREATE_ARGS = {'title': 'Poseidon calendar test', 'starts_at': '2026-12-16T10:00:00+05:30', 'ends_at': '2026-12-16T10:15:00+05:30'}


def create_call():
    return {'id': 'create-calendar-call', 'name': 'google_calendar_create', 'arguments': dict(CREATE_ARGS)}


@pytest.mark.asyncio
async def test_create_requires_approval_and_disables_invitations(monkeypatch):
    request = mock_service(monkeypatch, result={'successful': True, 'data': {'response_data': {'id': 'event123'}}})
    with pytest.raises(PermissionError):
        await ToolExecutionService().execute(create_call(), context())
    with pytest.raises(PermissionError):
        await calendar.google_calendar_create(**CREATE_ARGS, execution_context=context())
    request.assert_not_awaited()
    result = await ToolExecutionService().execute(create_call(), context(), approval_granted=True)
    assert result['created'] and result['event_id'] == 'event123'
    sent = request.await_args.kwargs['payload']['arguments']
    assert sent['start_datetime'] == CREATE_ARGS['starts_at']
    assert sent['attendees'] == [] and sent['send_updates'] == 'none'
    assert sent['exclude_organizer'] is True and sent['create_meeting_room'] is False


@pytest.mark.asyncio
@pytest.mark.parametrize('changes', [{'title': ''}, {'starts_at': 'tomorrow'}, {'ends_at': '2026-12-16T09:00:00+05:30'}])
async def test_invalid_creation_never_contacts_provider(monkeypatch, changes):
    request = mock_service(monkeypatch)
    with pytest.raises(ValueError):
        await calendar.google_calendar_create(**{**CREATE_ARGS, **changes}, execution_context=context(), _operator_approved=True)
    request.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('decision', ['approved', 'denied'])
async def test_create_runtime_binds_approval_and_never_replays(monkeypatch, tmp_path, decision):
    from app.runtime.graph import HarnessRuntime, HarnessServices, run_agent, resume_approval
    from app.runtime.approval_store import ApprovalStore
    request = mock_service(monkeypatch, result={'successful': True, 'data': {'response_data': {'id': 'event123'}}})
    llm = AsyncMock(side_effect=[{'tool_calls': [create_call()]}, {'content': 'Finished.'}])
    runtime = HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(tmp_path / 'create.db'),
        llm_call=llm, tool_schemas=lambda _: [get_tool('google_calendar_create')['schema']]))
    ctx = context()
    event = InboundEvent(actor=ctx.actor, conversation_key=ctx.conversation_key, text='Create the test event.')
    first = await run_agent(event, 'create-run', runtime=runtime)
    approval = first['approval_request']
    assert approval['arguments'] == CREATE_ARGS
    request.assert_not_awaited()
    altered = create_call(); altered['arguments']['title'] = 'Changed after approval'
    row = runtime.services.approvals.get(approval['id'])
    with pytest.raises(ValueError, match='arguments'):
        runtime.services.approvals.validate(row, 'local_owner', altered, ctx.conversation_key.model_dump())
    await resume_approval(approval['id'], decision, runtime=runtime)
    assert request.await_count == (2 if decision == 'approved' else 0)
    with pytest.raises(ValueError):
        await resume_approval(approval['id'], decision, runtime=runtime)
    assert request.await_count == (2 if decision == 'approved' else 0)


@pytest.mark.asyncio
async def test_create_failure_is_uncertain_and_not_retried(monkeypatch, tmp_path):
    from app.runtime.graph import HarnessRuntime, HarnessServices, run_agent, resume_approval
    from app.runtime.approval_store import ApprovalStore
    request = mock_service(monkeypatch, result={'successful': False, 'error': 'timeout'})
    llm = AsyncMock(return_value={'tool_calls': [create_call()]})
    runtime = HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(tmp_path / 'uncertain.db'),
        llm_call=llm, tool_schemas=lambda _: [get_tool('google_calendar_create')['schema']]))
    ctx = context(); event = InboundEvent(actor=ctx.actor, conversation_key=ctx.conversation_key, text='Create event')
    first = await run_agent(event, 'uncertain-create', runtime=runtime)
    result = await resume_approval(first['approval_request']['id'], 'approved', runtime=runtime)
    assert 'uncertain' in result['reply'].lower()
    assert request.await_count == 2 and llm.await_count == 1


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setattr(settings, 'composio_api_key', 'private-composio-test-value')
    monkeypatch.setattr(settings, 'composio_google_calendar_account_id', 'ca_test')
    monkeypatch.setattr(settings, 'composio_user_id', 'local_owner')


def context(**updates):
    actor = ActorContext(owner_id='local_owner', is_operator=True)
    key = ConversationKey(owner_id=actor.owner_id, channel='web', channel_account_id='local_browser', thread_id='calendar-test')
    return ToolExecutionContext(actor=actor, conversation_key=key, run_id='calendar-run', agent_id='poseidon', **updates)


def call(**args):
    return {'id': 'calendar-call', 'name': 'google_calendar_events', 'arguments': args or ARGS}


def mock_service(monkeypatch, account=None, result=None):
    request = AsyncMock(side_effect=[account or {'toolkit': {'slug': 'googlecalendar'}, 'user_id': 'local_owner', 'status': 'ACTIVE'},
        result or {'successful': True, 'data': {'items': []}, 'error': None}])
    monkeypatch.setattr(calendar, '_request', request)
    return request


@pytest.mark.asyncio
async def test_approval_and_account_binding(monkeypatch):
    request = mock_service(monkeypatch)
    decision = ToolPolicyService().evaluate(call(), context(), agent_allowed_tools=['google_calendar_events'], calls_used=0, max_calls=5)
    assert decision.decision == 'require_approval'
    executor = ToolExecutionService()
    with pytest.raises(PermissionError, match='approved'):
        await executor.execute(call(), context())
    request.assert_not_awaited()
    result = await executor.execute(call(), context(), approval_granted=True)
    assert result['events'] == []
    sent = request.await_args.kwargs['payload']
    assert sent['connected_account_id'] == 'ca_test'
    assert sent['arguments']['calendarId'] == 'primary'
    assert sent['version'] == '20261207_00'
    assert sent['arguments']['timeMin'] == ARGS['time_min']


@pytest.mark.asyncio
@pytest.mark.parametrize('account', [
    {'toolkit': {'slug': 'gmail'}, 'user_id': 'local_owner', 'status': 'ACTIVE'},
    {'toolkit': {'slug': 'googlecalendar'}, 'user_id': 'other-owner', 'status': 'ACTIVE'},
    {'toolkit': {'slug': 'googlecalendar'}, 'user_id': 'local_owner', 'status': 'EXPIRED'},
])
async def test_wrong_or_inactive_account_never_executes(monkeypatch, account):
    request = mock_service(monkeypatch, account=account)
    with pytest.raises((PermissionError, ValueError)):
        await calendar.google_calendar_events(**ARGS, execution_context=context())
    assert request.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('start,end', [('tomorrow', ARGS['time_max']), ('2026-12-14T00:00:00', ARGS['time_max']),
    (ARGS['time_max'], ARGS['time_min']), (ARGS['time_min'], '2027-12-15T00:00:00+05:30')])
async def test_invalid_windows_never_contact_composio(monkeypatch, start, end):
    request = mock_service(monkeypatch)
    with pytest.raises(ValueError):
        await calendar.google_calendar_events(start, end, execution_context=context())
    request.assert_not_awaited()


@pytest.mark.asyncio
async def test_preview_and_account_argument_are_rejected(monkeypatch):
    request = mock_service(monkeypatch)
    with pytest.raises(PermissionError):
        await calendar.google_calendar_events(**ARGS, execution_context=context(is_preview=True))
    decision = ToolPolicyService().evaluate(call(**ARGS, connected_account_id='ca_other'), context(),
        agent_allowed_tools=['google_calendar_events'], calls_used=0, max_calls=5)
    assert decision.decision == 'deny'
    request.assert_not_awaited()


@pytest.mark.asyncio
async def test_results_are_bounded_and_only_event_fields_returned(monkeypatch):
    event = {'id': 'one', 'summary': 'Meeting', 'start': {'date': '2026-12-14'}, 'end': {'date': '2026-12-15'},
             'description': 'private body', 'attendees': [{'email': 'private@example.com'}]}
    mock_service(monkeypatch, result={'successful': True, 'data': {'items': [event] * 21, 'nextPageToken': 'opaque'}})
    result = await calendar.google_calendar_events(**ARGS, execution_context=context())
    assert len(result['events']) == 20 and result['truncated'] is True
    assert result['events'][0]['start'] == {'date': '2026-12-14'}
    assert 'private' not in json.dumps(result)


@pytest.mark.asyncio
@pytest.mark.parametrize('result', [{'successful': False, 'error': 'secret response'}, {'successful': True, 'data': {}},
                                   {'successful': True, 'data': 'not-json'}])
async def test_failed_or_malformed_response_not_reported_as_empty(monkeypatch, result):
    mock_service(monkeypatch, result=result)
    with pytest.raises(RuntimeError) as error:
        await calendar.google_calendar_events(**ARGS, execution_context=context())
    assert 'secret response' not in str(error.value)


@pytest.mark.asyncio
async def test_unreviewed_external_handler_stays_blocked(monkeypatch):
    entry = {**get_tool('google_calendar_events'), 'handler': AsyncMock()}
    monkeypatch.setitem(BASE_TOOL_REGISTRY, 'google_calendar_events', entry)
    with pytest.raises(PermissionError, match='External handlers'):
        await ToolExecutionService().execute(call(), context(), approval_granted=True)
    entry['handler'].assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('status', [401, 429, 500])
async def test_http_errors_do_not_expose_upstream_body(monkeypatch, status):
    factory = httpx.AsyncClient
    transport = httpx.MockTransport(lambda req: httpx.Response(status, text='private-composio-test-value private-event'))
    monkeypatch.setattr(calendar.httpx, 'AsyncClient', lambda **kw: factory(transport=transport, **kw))
    with pytest.raises(RuntimeError) as error:
        await calendar.check_connection()
    assert str(status) in str(error.value) and 'private' not in str(error.value)
    assert redact(settings.composio_api_key) == '[REDACTED_SECRET]'


@pytest.mark.asyncio
async def test_runtime_approval_resume_and_external_taint(monkeypatch, tmp_path):
    from app.runtime.graph import HarnessRuntime, HarnessServices, run_agent, resume_approval
    from app.runtime.approval_store import ApprovalStore
    request = mock_service(monkeypatch)
    llm = AsyncMock(side_effect=[{'tool_calls': [call()]}, {'content': 'Your calendar has no events in that window.'}])
    runtime = HarnessRuntime(InMemorySaver(), HarnessServices(approvals=ApprovalStore(tmp_path / 'run.db'),
        llm_call=llm, tool_schemas=lambda _: [get_tool('google_calendar_events')['schema']]))
    ctx = context()
    event = InboundEvent(actor=ctx.actor, conversation_key=ctx.conversation_key, text='Read my Google Calendar.')
    first = await run_agent(event, 'calendar-run', runtime=runtime)
    assert first['approval_request']['tool_name'] == 'google_calendar_events'
    request.assert_not_awaited()
    result = await resume_approval(first['approval_request']['id'], 'approved', runtime=runtime)
    assert 'no events' in result['reply'] and request.await_count == 2
    state = await runtime.graph.aget_state(runtime.config('calendar-run'))
    assert state.values['is_tainted'] and 'google_calendar_events' in state.values['taint_sources']


def test_status_endpoint_requires_operator_and_omits_secrets(monkeypatch):
    from app.main import app
    from app.api import integrations
    monkeypatch.setattr(integrations, 'check_connection', AsyncMock(return_value={'configured': True, 'connected': True}))
    local = TestClient(app, client=('127.0.0.1', 50000))
    assert local.get('/settings/integrations/google-calendar').json() == {'configured': True, 'connected': True}
    remote = TestClient(app, client=('203.0.113.7', 50000))
    assert remote.get('/settings/integrations/google-calendar').status_code == 401


@pytest.mark.asyncio
async def test_missing_credentials_never_contact_provider(monkeypatch):
    monkeypatch.setattr(settings, 'composio_api_key', '')
    request = mock_service(monkeypatch)
    state = await calendar.check_connection()
    assert not state['configured'] and not state['connected']
    request.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['oversized', 'timeout', 'redirect'])
async def test_transport_limits(monkeypatch, mode):
    factory = httpx.AsyncClient
    seen = []
    def respond(request):
        seen.append(request)
        assert request.url.host == 'backend.composio.dev'
        if mode == 'timeout':
            raise httpx.ReadTimeout('private diagnostic', request=request)
        if mode == 'redirect':
            return httpx.Response(302, headers={'Location': 'https://example.com/secret'})
        return httpx.Response(200, content=b'x' * 256_001)
    monkeypatch.setattr(calendar.httpx, 'AsyncClient', lambda **kw: factory(transport=httpx.MockTransport(respond), **kw))
    with pytest.raises(RuntimeError) as error:
        await calendar.check_connection()
    assert len(seen) == 1 and 'private diagnostic' not in str(error.value)
