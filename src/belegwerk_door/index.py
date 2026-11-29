"""The index handle: where it lives, when it opens, who may touch it."""

from __future__ import annotations

import importlib
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from threading import RLock
from typing import Any

from .formatting import _attr, _value
from .pagination import _pagination_cache
from .twins import _twins_cache

_index_path: Path | None = None
_index: Any | None = None
_index_factory: Callable[[str], Any] | None = None
_index_target: Path | None = None
_index_lock = RLock()
_profile_cache: Any = None


def configure_index(
    path: str | Path | None, *, factory: Callable[[str], Any] | None = None
) -> None:
    """Configure the index location; ``factory`` exists for in-process contract fakes."""
    global _index_path, _index, _index_factory, _index_target, _profile_cache
    _index_path = Path(path).expanduser() if path else None
    _index = None
    _index_factory = factory
    _index_target = None
    _profile_cache = None
    _twins_cache.clear()
    _pagination_cache.clear()


def _get_index() -> Any:
    global _index, _index_target, _profile_cache
    if _index_path is None:
        raise FileNotFoundError("index not found at <unset>; pass --index or BW_DOOR_INDEX")
    if not _index_path.exists():
        raise FileNotFoundError(f"index not found at {_index_path}")
    target = _index_path.resolve()
    with _index_lock:
        if _index is not None and _index_target == target:
            return _index
        factory = _index_factory
        if factory is None:
            # The search package is deliberately absent from the startup path.
            factory = importlib.import_module("belegwerk_search").open_index
        _index = factory(str(target))
        _index_target = target
        _profile_cache = None
        _twins_cache.clear()
        _pagination_cache.clear()
        return _index


def _serialised(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    @wraps(function)
    def wrapped(*args: Any, **kwargs: Any) -> dict[str, Any]:
        # Index uses SQLite-backed state; keep one resident connection process-safe.
        with _index_lock:
            return function(*args, **kwargs)

    return wrapped


def _profile(idx: Any) -> Any:
    # status() counts the whole index (~3 s on the corpus); the profile name is constant per
    # index, so it is computed once per configured index (2026-08-21 hotfix).
    global _profile_cache
    if _profile_cache is None:
        _profile_cache = _value(_attr(idx.status(), "profile"))
    return _profile_cache


def _locate(idx: Any, doc_id: str, text_start: int, text_end: int) -> Any:
    locate = getattr(idx, "locate", None)
    if not callable(locate):
        raise TypeError("search API predates D5")
    geometry = _value(locate(doc_id, text_start, text_end))
    # §B.7 V6: the singular page_label leaves the door here too. A geometry page rides
    # inside read/cite responses whose locator already carries the printed folio, so
    # without this a response that correctly cites p. 1429 also hands the reader a field
    # called page_label reading "5" — the adjacency the ruling exists to remove.
    for page in (geometry or {}).get("pages", []) if isinstance(geometry, dict) else []:
        if isinstance(page, dict):
            page.pop("page_label", None)
    return geometry
