"""LinkedIn API client: OAuth 2.0, Fernet token encryption, image upload, posting, escaping."""

import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Image, LinkedInAuth, Setting, utcnow_iso

logger = logging.getLogger(__name__)

LINKEDIN_AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_USERINFO_URL = "https://api.linkedin.com/v2/userinfo"
LINKEDIN_IMAGES_INIT_URL = "https://api.linkedin.com/rest/images?action=initializeUpload"
LINKEDIN_POSTS_URL = "https://api.linkedin.com/rest/posts"

# Reserved characters in LinkedIn Little Text format
_LITTLE_TEXT_RESERVED = set(r"\|{}@[]()<>#*~_")
_HASHTAG_RE = re.compile(r"(?<!\w)#([A-Za-z][A-Za-z0-9_]*)")


class LinkedInError(RuntimeError):
    """Structured error surfaced to the user for LinkedIn API failures."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def escape_commentary(text: str) -> str:
    """Backslash-escape LinkedIn Little Text reserved characters except intentional #hashtags."""
    if not text:
        return ""

    # Preserve all characters inside intentional hashtags (#word starting with a letter)
    hashtag_indices: set[int] = set()
    for match in _HASHTAG_RE.finditer(text):
        hashtag_indices.update(range(match.start(), match.end()))

    out: list[str] = []
    for idx, ch in enumerate(text):
        if idx in hashtag_indices:
            out.append(ch)
        elif ch in _LITTLE_TEXT_RESERVED:
            out.append(f"\\{ch}")
        else:
            out.append(ch)
    return "".join(out)


def _get_fernet() -> Fernet:
    """Return Fernet cipher configured from APP_SECRET_KEY."""
    key = get_settings().APP_SECRET_KEY.strip()
    if not key:
        raise LinkedInError(
            "APP_SECRET_KEY is not configured in .env. Generate one with: "
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise LinkedInError("APP_SECRET_KEY is not a valid Fernet key.") from exc


def encrypt_token(token: str) -> bytes:
    """Encrypt an OAuth token for at-rest storage."""
    return _get_fernet().encrypt(token.encode("utf-8"))


def decrypt_token(token_enc: bytes) -> str:
    """Decrypt a stored OAuth token."""
    try:
        return _get_fernet().decrypt(token_enc).decode("utf-8")
    except InvalidToken as exc:
        raise LinkedInError(
            "Stored LinkedIn token could not be decrypted. Please reconnect LinkedIn."
        ) from exc


def _rest_headers(access_token: str) -> dict[str, str]:
    """Build standard LinkedIn versioned REST API headers."""
    api_version = get_settings().LINKEDIN_API_VERSION.strip()
    if not api_version:
        raise LinkedInError(
            "LINKEDIN_API_VERSION is not set in .env (e.g. YYYYMM from Microsoft Learn LinkedIn docs)."
        )
    return {
        "Authorization": f"Bearer {access_token}",
        "LinkedIn-Version": api_version,
        "X-Restli-Protocol-Version": "2.0.0",
        "Content-Type": "application/json",
    }


def build_oauth_authorize_url(db: Session) -> str:
    """Generate CSRF state, persist it briefly in settings, and return LinkedIn OAuth URL."""
    settings = get_settings()
    if not settings.LINKEDIN_CLIENT_ID or not settings.LINKEDIN_CLIENT_SECRET:
        raise LinkedInError(
            "LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET must be set in .env."
        )

    state = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    row = db.get(Setting, "_oauth:linkedin_state")
    val = f"{state}|{expires}"
    if row is None:
        db.add(Setting(key="_oauth:linkedin_state", value=val))
    else:
        row.value = val
    db.commit()

    params = urlencode(
        {
            "response_type": "code",
            "client_id": settings.LINKEDIN_CLIENT_ID,
            "redirect_uri": settings.LINKEDIN_REDIRECT_URI,
            "state": state,
            "scope": "openid profile w_member_social",
        }
    )
    return f"{LINKEDIN_AUTH_URL}?{params}"


def verify_and_consume_oauth_state(db: Session, state: str) -> None:
    """Verify OAuth CSRF state parameter and consume it (one-time use)."""
    row = db.get(Setting, "_oauth:linkedin_state")
    if row is None or not row.value:
        raise LinkedInError("Missing or expired OAuth state. Please try connecting again.")

    stored_val = row.value
    db.delete(row)
    db.commit()

    parts = stored_val.split("|", 1)
    if len(parts) != 2:
        raise LinkedInError("Invalid OAuth state.")
    expected_state, expires_iso = parts
    if not secrets.compare_digest(expected_state, state):
        raise LinkedInError("OAuth state mismatch (CSRF check failed).")
    if datetime.fromisoformat(expires_iso) < datetime.now(timezone.utc):
        raise LinkedInError("OAuth login expired. Please try connecting again.")


async def exchange_code_and_store_auth(
    db: Session, *, code: str, state: str
) -> LinkedInAuth:
    """Verify state, exchange authorization code for token, fetch profile URN, and encrypt at rest."""
    verify_and_consume_oauth_state(db, state)
    settings = get_settings()

    async with httpx.AsyncClient(timeout=20.0) as client:
        token_res = await client.post(
            LINKEDIN_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.LINKEDIN_REDIRECT_URI,
                "client_id": settings.LINKEDIN_CLIENT_ID,
                "client_secret": settings.LINKEDIN_CLIENT_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_res.status_code >= 400:
            raise LinkedInError(
                f"LinkedIn token exchange failed ({token_res.status_code}).",
                status_code=token_res.status_code,
            )
        token_data = token_res.json()
        access_token = str(token_data.get("access_token") or "")
        if not access_token:
            raise LinkedInError("LinkedIn token response did not contain an access_token.")

        expires_in = int(token_data.get("expires_in") or 5184000)
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        ).isoformat()
        scopes = str(token_data.get("scope") or "openid profile w_member_social")

        info_res = await client.get(
            LINKEDIN_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if info_res.status_code >= 400:
            raise LinkedInError(
                f"Failed to fetch LinkedIn user profile ({info_res.status_code}).",
                status_code=info_res.status_code,
            )
        info = info_res.json()

    sub = str(info.get("sub") or "").strip()
    if not sub:
        raise LinkedInError("LinkedIn userinfo response missing 'sub' member ID.")
    person_urn = f"urn:li:person:{sub}"
    name = str(info.get("name") or info.get("given_name") or "LinkedIn Member").strip()

    now = utcnow_iso()
    auth_row = db.get(LinkedInAuth, 1)
    if auth_row is None:
        auth_row = LinkedInAuth(
            id=1,
            person_urn=person_urn,
            name=name,
            access_token_enc=encrypt_token(access_token),
            refresh_token_enc=None,
            expires_at=expires_at,
            scopes=scopes,
            updated_at=now,
        )
        db.add(auth_row)
    else:
        auth_row.person_urn = person_urn
        auth_row.name = name
        auth_row.access_token_enc = encrypt_token(access_token)
        auth_row.refresh_token_enc = None
        auth_row.expires_at = expires_at
        auth_row.scopes = scopes
        auth_row.updated_at = now
    db.commit()
    db.refresh(auth_row)
    return auth_row


def get_linkedin_status(db: Session) -> dict[str, Any]:
    """Return sanitized LinkedIn connection status (never exposing tokens)."""
    row = db.get(LinkedInAuth, 1)
    if row is None or not row.access_token_enc or not row.person_urn:
        return {
            "connected": False,
            "name": None,
            "person_urn": None,
            "expires_at": None,
            "days_until_expiry": None,
            "expiring_soon": False,
            "scopes": None,
        }

    days_left: int | None = None
    expiring_soon = False
    is_expired = False
    if row.expires_at:
        try:
            exp_dt = datetime.fromisoformat(row.expires_at)
            delta = exp_dt - datetime.now(timezone.utc)
            days_left = max(0, int(delta.total_seconds() // 86400))
            is_expired = delta.total_seconds() <= 0
            expiring_soon = days_left < 7
        except ValueError:
            pass

    return {
        "connected": not is_expired,
        "name": row.name,
        "person_urn": row.person_urn,
        "expires_at": row.expires_at,
        "days_until_expiry": days_left,
        "expiring_soon": expiring_soon,
        "scopes": row.scopes,
    }


def disconnect_linkedin(db: Session) -> None:
    """Clear stored LinkedIn credentials."""
    row = db.get(LinkedInAuth, 1)
    if row is not None:
        db.delete(row)
        db.commit()


def _handle_linkedin_http_error(
    db: Session, response: httpx.Response, *, context: str
) -> LinkedInError:
    """Map LinkedIn HTTP status codes to clear actionable messages without leaking tokens."""
    req_id = response.headers.get("x-linkedin-id") or response.headers.get("x-restli-id") or ""
    if req_id:
        logger.warning("LinkedIn %s failed (%s) request_id=%s", context, response.status_code, req_id)

    status_code = response.status_code
    if status_code == 401:
        disconnect_linkedin(db)
        return LinkedInError(
            "LinkedIn token is invalid or expired. Your account has been disconnected; please reconnect.",
            status_code=401,
        )
    if status_code == 403:
        return LinkedInError(
            "LinkedIn rejected permissions (403). Ensure 'Share on LinkedIn' and "
            "'Sign In with LinkedIn using OpenID Connect' are enabled in your LinkedIn Developer App.",
            status_code=403,
        )
    if status_code == 429:
        return LinkedInError(
            "LinkedIn rate limit reached (429). Please wait before retrying manually.",
            status_code=429,
        )
    if status_code >= 500:
        return LinkedInError(
            f"LinkedIn server error ({status_code}). Check your LinkedIn profile to confirm whether "
            "the post appeared before manually retrying to avoid duplicates.",
            status_code=status_code,
        )

    # 400 / 422 sanitized detail
    detail = ""
    try:
        body = response.json()
        detail = str(body.get("message") or body.get("error_description") or "")[:300]
    except Exception:
        detail = response.text[:300]
    return LinkedInError(
        f"LinkedIn {context} rejected ({status_code}): {detail or 'Validation error'}",
        status_code=status_code,
    )


async def upload_image_to_linkedin(
    db: Session,
    *,
    client: httpx.AsyncClient,
    access_token: str,
    person_urn: str,
    image: Image,
) -> str:
    """Initialize upload and PUT binary image bytes to LinkedIn, storing linkedin_image_urn."""
    if image.linkedin_image_urn:
        return image.linkedin_image_urn

    headers = _rest_headers(access_token)
    init_res = await client.post(
        LINKEDIN_IMAGES_INIT_URL,
        headers=headers,
        json={"initializeUploadRequest": {"owner": person_urn}},
    )
    if init_res.status_code >= 400:
        raise _handle_linkedin_http_error(db, init_res, context="image initializeUpload")

    init_json = init_res.json().get("value") or {}
    upload_url = str(init_json.get("uploadUrl") or "")
    image_urn = str(init_json.get("image") or "")
    if not upload_url or not image_urn:
        raise LinkedInError("LinkedIn initializeUpload response missing uploadUrl or image URN.")

    file_bytes = Path(image.path).read_bytes()
    put_res = await client.put(
        upload_url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": image.mime_type,
        },
        content=file_bytes,
    )
    if put_res.status_code >= 400:
        raise _handle_linkedin_http_error(db, put_res, context="image binary upload")

    image.linkedin_image_urn = image_urn
    db.commit()
    return image_urn


async def publish_post_to_linkedin(
    db: Session,
    *,
    text: str,
    images: list[Image],
) -> tuple[str, str]:
    """Upload attached images (if any) and publish a post to the user's LinkedIn profile."""
    if len(text) > 3000:
        raise LinkedInError(f"Post exceeds LinkedIn's 3,000-character limit ({len(text)} chars).")

    auth_row = db.get(LinkedInAuth, 1)
    if auth_row is None or not auth_row.access_token_enc or not auth_row.person_urn:
        raise LinkedInError("LinkedIn is not connected. Connect your account in Settings first.")

    status_info = get_linkedin_status(db)
    if not status_info["connected"]:
        disconnect_linkedin(db)
        raise LinkedInError("LinkedIn access token has expired. Please reconnect in Settings.")

    access_token = decrypt_token(auth_row.access_token_enc)
    person_urn = auth_row.person_urn
    headers = _rest_headers(access_token)

    async with httpx.AsyncClient(timeout=30.0) as client:
        uploaded_items: list[dict[str, str]] = []
        for img in images:
            img_urn = await upload_image_to_linkedin(
                db,
                client=client,
                access_token=access_token,
                person_urn=person_urn,
                image=img,
            )
            entry: dict[str, str] = {"id": img_urn}
            if img.alt_text:
                entry["altText"] = img.alt_text
            uploaded_items.append(entry)

        payload: dict[str, Any] = {
            "author": person_urn,
            "commentary": escape_commentary(text),
            "visibility": "PUBLIC",
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        if len(uploaded_items) == 1:
            payload["content"] = {"media": uploaded_items[0]}
        elif len(uploaded_items) >= 2:
            payload["content"] = {"multiImage": {"images": uploaded_items}}

        try:
            post_res = await client.post(LINKEDIN_POSTS_URL, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise LinkedInError(
                "LinkedIn request timed out. Check your LinkedIn profile before retrying to avoid duplicates."
            ) from exc

        if post_res.status_code >= 400:
            raise _handle_linkedin_http_error(db, post_res, context="post creation")

        urn = str(post_res.headers.get("x-restli-id") or "").strip()
        if not urn:
            raise LinkedInError("LinkedIn returned 201 Created without an x-restli-id header.")

        url = f"https://www.linkedin.com/feed/update/{urn}/"
        return urn, url
