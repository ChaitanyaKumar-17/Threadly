"""LinkedIn OAuth 2.0 flow, connection status, and disconnect endpoints."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import LinkedInStatusOut
from app.services.linkedin import (
    LinkedInError,
    build_oauth_authorize_url,
    disconnect_linkedin,
    exchange_code_and_store_auth,
    get_linkedin_status,
)

router = APIRouter(prefix="/linkedin", tags=["linkedin"])


@router.get("/status", response_model=LinkedInStatusOut)
def linkedin_status(db: Session = Depends(get_db)) -> LinkedInStatusOut:
    """Return current LinkedIn connection state and token expiry."""
    return LinkedInStatusOut(**get_linkedin_status(db))


@router.get("/login")
def linkedin_login(db: Session = Depends(get_db)) -> RedirectResponse:
    """Redirect the user to LinkedIn's OAuth 2.0 consent page."""
    try:
        auth_url = build_oauth_authorize_url(db)
    except LinkedInError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def linkedin_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Handle LinkedIn OAuth 2.0 callback, store encrypted token, and redirect to UI."""
    frontend = get_settings().FRONTEND_ORIGIN.rstrip("/")
    if error:
        msg = quote(error_description or error)
        return RedirectResponse(url=f"{frontend}/?linkedin_error={msg}", status_code=302)

    if not code or not state:
        msg = quote("Missing OAuth code or state parameter.")
        return RedirectResponse(url=f"{frontend}/?linkedin_error={msg}", status_code=302)

    try:
        await exchange_code_and_store_auth(db, code=code, state=state)
    except LinkedInError as exc:
        return RedirectResponse(
            url=f"{frontend}/?linkedin_error={quote(str(exc))}", status_code=302
        )

    return RedirectResponse(url=f"{frontend}/?linkedin=connected", status_code=302)


@router.post("/disconnect", response_model=LinkedInStatusOut)
def linkedin_disconnect(db: Session = Depends(get_db)) -> LinkedInStatusOut:
    """Delete stored LinkedIn OAuth token."""
    disconnect_linkedin(db)
    return LinkedInStatusOut(**get_linkedin_status(db))
