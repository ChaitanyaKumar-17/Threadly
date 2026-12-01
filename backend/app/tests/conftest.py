"""Shared pytest fixtures for Threadly backend tests."""

from collections.abc import Generator

import pytest

from app.config import get_settings


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Generator[None, None, None]:
    """Ensure lru_cache on get_settings() never leaks env overrides between tests."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
