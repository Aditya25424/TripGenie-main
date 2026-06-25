"""File-based JSON cache for place descriptions and images."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CACHE_FILE = Path(__file__).resolve().parent / "place_cache.json"


def _load() -> dict[str, Any]:
    """Load the full cache dict from disk."""
    if not _CACHE_FILE.exists():
        return {}
    try:
        return json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("place_cache: corrupt cache file, resetting: %s", exc)
        return {}


def _save(data: dict[str, Any]) -> None:
    """Persist the cache dict to disk."""
    try:
        _CACHE_FILE.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError as exc:
        logger.error("place_cache: failed to write cache: %s", exc)


def _make_key(destination: str, place_name: str) -> str:
    """Normalised cache key: 'destination/place_name' in lowercase."""
    return f"{destination.strip().lower()}/{place_name.strip().lower()}"


def get_cached(destination: str, place_name: str) -> dict[str, Any] | None:
    """Return cached place info or None."""
    cache = _load()
    return cache.get(_make_key(destination, place_name))


def set_cached(destination: str, place_name: str, data: dict[str, Any]) -> None:
    """Store place info in cache."""
    cache = _load()
    cache[_make_key(destination, place_name)] = data
    _save(cache)
