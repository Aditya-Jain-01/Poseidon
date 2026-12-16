"""Connect Google Calendar or check it without printing credentials.

Run from the repo: .venv/Scripts/python.exe backend/scripts/composio_calendar_setup.py --connect
The operator opens the printed consent link. --status is read-only.
"""
import argparse
import asyncio
import os
from pathlib import Path
import re
import sys

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
load_dotenv(ROOT / '.env')

from app.config import settings
from app.tools.composio_calendar import _request, check_connection, TOOL_SLUG, CREATE_TOOL_SLUG, MANAGEMENT_TOOL_SLUGS


def save(values):
    path = ROOT / '.env'
    text = path.read_text(encoding='utf-8-sig') if path.exists() else ''
    for key, value in values.items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+', value):
            raise ValueError('Unexpected connection identifier')
        pattern = rf'(?m)^\s*{key}\s*=.*$'
        text = re.sub(pattern, lambda m: key + '=' + value, text) if re.search(pattern, text) else text.rstrip() + '\n' + key + '=' + value + '\n'
    path.write_text(text, encoding='utf-8')


async def main(connect, standard_scopes=False, enable_create=False, enable_management=False):
    if enable_create or enable_management:
        state = await check_connection()
        if not state['connected']:
            raise ValueError(state['message'])
        account = await _request('GET', '/connected_accounts/' + settings.composio_google_calendar_account_id)
        config_id = account['auth_config']['id']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', config_id):
            raise ValueError('Invalid auth config ID')
        allowed = MANAGEMENT_TOOL_SLUGS if enable_management else [TOOL_SLUG, CREATE_TOOL_SLUG]
        await _request('PATCH', '/auth_configs/' + config_id, payload={
            'type': 'default', 'restrict_to_following_tools': allowed})
        config = await _request('GET', '/auth_configs/' + config_id)
        if set(config.get('restrict_to_following_tools', [])) != set(allowed):
            raise RuntimeError('Composio tool permissions were not confirmed.')
        print('Composio Calendar permissions verified: ' + ', '.join(allowed))
        print('Poseidon requires approval for every Calendar tool call.')
        return
    if not connect:
        print(await check_connection())
        return
    values = dotenv_values(ROOT / '.env')
    config_key = ('COMPOSIO_GOOGLE_CALENDAR_STANDARD_AUTH_CONFIG_ID' if standard_scopes
                  else 'COMPOSIO_GOOGLE_CALENDAR_AUTH_CONFIG_ID')
    config_id = os.environ.get(config_key) or values.get(config_key)
    if not config_id:
        result = await _request('POST', '/auth_configs', payload={
            'toolkit': {'slug': 'googlecalendar'},
            'auth_config': {'type': 'use_composio_managed_auth',
                            'name': 'Poseidon Calendar standard consent' if standard_scopes else 'Poseidon Calendar read only',
                            'credentials': {} if standard_scopes else {'scopes': 'https://www.googleapis.com/auth/calendar.events.readonly'},
                            'restrict_to_following_tools': [TOOL_SLUG]},
        })
        config_id = result['auth_config']['id']
        save({config_key: config_id})
    if not re.fullmatch(r'[A-Za-z0-9_-]+', config_id):
        raise ValueError('Invalid auth config ID')
    link = await _request('POST', '/connected_accounts/link', payload={
        'auth_config_id': config_id, 'user_id': settings.composio_user_id,
    })
    save({'COMPOSIO_GOOGLE_CALENDAR_ACCOUNT_ID': link['connected_account_id'],
          'COMPOSIO_GOOGLE_CALENDAR_AUTH_CONFIG_ID': config_id,
          'COMPOSIO_USER_ID': settings.composio_user_id})
    print('Authorize your Google Calendar using this link, then restart Poseidon:')
    print(link['redirect_url'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--connect', action='store_true')
    action.add_argument('--status', action='store_true')
    action.add_argument('--enable-create', action='store_true', help='Restrict the existing connection to listing and creation.')
    action.add_argument('--enable-management', action='store_true', help='Enable listing, creation, update, deletion, event verification, and availability.')
    parser.add_argument('--standard-scopes', action='store_true',
                        help='Use standard Composio Google permissions; creation requires a separate --enable-create step.')
    args = parser.parse_args()
    if args.standard_scopes and not args.connect:
        parser.error('--standard-scopes requires --connect')
    try:
        asyncio.run(main(args.connect, args.standard_scopes, args.enable_create, args.enable_management))
    except Exception as exc:
        # Adapter exceptions contain fixed, safe diagnostics; no HTTP response dumps.
        from app.security.secrets import redact
        print(redact(str(exc)), file=sys.stderr)
        sys.exit(1)
