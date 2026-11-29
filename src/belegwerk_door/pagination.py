"""Printed pages: the folio the reader sees, not the position of the page in the file.

CONTRACT-B §B.7 V5 gives `idx.pagination(doc_id)`. This module is its only caller: it
guards a search build that predates V5, caches the high-confidence band per document for
the process, and hands every tool the one shape it adds to a response — `printed_pages`,
one entry per reported page, `None` where no printed number is recoverable. `page_index
+ 1` is never returned under that name.
"""

from __future__ import annotations

from typing import Any

from .formatting import _attr, _value

# One lookup costs ~3 ms and is stable for an index; search touches many documents.
_pagination_cache: dict[str, dict[int, str] | None] = {}
_MISSING = object()


def _pagination(idx: Any, doc_id: str) -> dict[int, str] | None:
    """page_index -> printed page, HIGH band only; None on a build without pagination()."""
    cached = _pagination_cache.get(doc_id, _MISSING)
    if cached is not _MISSING:
        return cached  # type: ignore[return-value]
    lookup = getattr(idx, "pagination", None)
    band: dict[int, str] | None = None
    if callable(lookup):
        band = {}
        try:
            found: Any = lookup(doc_id)
        except (LookupError, OSError, RuntimeError, TypeError, ValueError):
            found = None
        for page_index, printed in (_value(_attr(found, "pages", {})) or {}).items():
            number = _attr(printed, "printed_page")
            if number:
                band[int(page_index)] = str(number)
    _pagination_cache[doc_id] = band
    return band


def _printed(idx: Any, doc_id: str, pages: Any) -> dict[str, Any]:
    """`{"printed_pages": [...]}` to splat into a record; `{}` on a build without V5.

    An absent page reads as null; the PDF position is never substituted for it.
    """
    band = _pagination(idx, doc_id)
    if band is None:
        return {}
    return {"printed_pages": [band.get(int(page)) for page in pages or []]}


def _printed_page_label(printed_pages: list[str]) -> str:
    """The page part of a citation string, built from printed folios."""
    if not printed_pages:
        return ""
    if len(printed_pages) == 1:
        return f", p. {printed_pages[0]}"
    return f", pp. {', '.join(printed_pages)}"
