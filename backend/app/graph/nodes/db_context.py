"""Helpers for accessing SQLAlchemy sessions inside LangGraph nodes."""

from collections.abc import Iterator
from contextlib import contextmanager

from langchain_core.runnables import RunnableConfig
from sqlalchemy.orm import Session

from app.db import SessionLocal


@contextmanager
def node_db_session(config: RunnableConfig | None = None) -> Iterator[Session]:
    """Yield an injected test Session from RunnableConfig or open a new SessionLocal."""
    configurable = (config or {}).get("configurable", {})
    injected = configurable.get("db_session")
    if isinstance(injected, Session):
        yield injected
        return

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
