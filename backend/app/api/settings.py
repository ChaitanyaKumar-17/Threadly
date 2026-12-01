"""Global settings read and update endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import LinkedInAuth, Setting
from app.schemas import SettingsOut, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULT_SETTING_VALUES: dict[str, str] = {
    "default_tone": "Clear, insightful, practitioner-focused",
    "default_style_guide": (
        "Strong hook under 12 words. Short 1-2 sentence paragraphs. "
        "One clear idea with a concrete example. 900-1500 characters, plain text only."
    ),
    "default_hashtags": "3-5 relevant hashtags at the end",
    "emoji_policy": "none",
    "series_marker_format": "Day {day}/{total}",
}


def _load_db_settings(db: Session) -> dict[str, str]:
    """Load persisted key-value settings from SQLite."""
    rows = db.scalars(select(Setting)).all()
    return {row.key: (row.value or "") for row in rows}


def _build_settings_out(db: Session) -> SettingsOut:
    """Merge environment defaults with persisted SQLite settings."""
    env = get_settings()
    stored = _load_db_settings(db)
    linkedin_row = db.get(LinkedInAuth, 1)

    dry_run_raw = stored.get("dry_run")
    dry_run = (dry_run_raw.lower() == "true") if dry_run_raw is not None else env.DRY_RUN

    return SettingsOut(
        dry_run=dry_run,
        llm_provider=env.LLM_PROVIDER,
        llm_model=stored.get("llm_model") or env.LLM_MODEL,
        llm_fast_model=stored.get("llm_fast_model") or env.LLM_FAST_MODEL,
        default_tone=stored.get("default_tone") or DEFAULT_SETTING_VALUES["default_tone"],
        default_style_guide=(
            stored.get("default_style_guide") or DEFAULT_SETTING_VALUES["default_style_guide"]
        ),
        default_hashtags=(
            stored.get("default_hashtags") or DEFAULT_SETTING_VALUES["default_hashtags"]
        ),
        emoji_policy=stored.get("emoji_policy") or DEFAULT_SETTING_VALUES["emoji_policy"],
        series_marker_format=(
            stored.get("series_marker_format") or DEFAULT_SETTING_VALUES["series_marker_format"]
        ),
        groq_configured=bool(env.GROQ_API_KEY),
        tavily_configured=bool(env.TAVILY_API_KEY),
        linkedin_configured=bool(linkedin_row and linkedin_row.access_token_enc),
    )


@router.get("", response_model=SettingsOut)
def read_settings(db: Session = Depends(get_db)) -> SettingsOut:
    """Return global Threadly configuration and integration status."""
    return _build_settings_out(db)


@router.put("", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)) -> SettingsOut:
    """Persist updated global settings in SQLite."""
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if value is None:
            continue
        str_val = str(value).lower() if isinstance(value, bool) else str(value)
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=str_val))
        else:
            row.value = str_val
    db.commit()
    return _build_settings_out(db)
