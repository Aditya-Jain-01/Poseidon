"""Operator-only connection diagnostics; credentials are never returned."""
from fastapi import APIRouter, Depends, HTTPException
from app.security.identity import resolve_actor
from app.tools.composio_calendar import check_connection

router = APIRouter(prefix='/settings/integrations', dependencies=[Depends(resolve_actor)])


@router.get('/google-calendar')
async def google_calendar_status():
    try:
        return await check_connection()
    except (ValueError, PermissionError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
