"""Pure presentation helpers: labels, page numbers, record shapes, error envelopes.

No I/O, no index, no MCP — imported by every other module of the door.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

_D5_API_ERROR = "search API predates D5 — upgrade belegwerk-search"
_CONTROL_BEFORE_NUMBER = re.compile(r"[\x00-\x1f]\s*(?=[+-]?(?:\d|\.\d))")


def _elapsed(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 3)


def _error(start: float, message: str) -> dict[str, Any]:
    return {"error": message, "meta": {"latency_ms": _elapsed(start)}}


def _d5_error(start: float) -> dict[str, Any]:
    return _error(start, _D5_API_ERROR)


def _value(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _value(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, tuple):
        return [_value(item) for item in value]
    if isinstance(value, list):
        return [_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _value(item) for key, item in value.items()}
    return value


def _attr(record: Any, name: str, default: Any = None) -> Any:
    if isinstance(record, dict):
        return record.get(name, default)
    return getattr(record, name, default)


def _authors_label(authors: Any) -> str:
    if isinstance(authors, str):
        return authors or "Unknown author"
    names = [
        str(name.get("lastName") or name.get("name") or name.get("firstName") or "")
        if isinstance(name, dict)
        else str(name)
        for name in (authors or [])
        if name
    ]
    names = [name for name in names if name]
    if not names:
        return "Unknown author"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return f"{names[0]} et al."


def _normalise_author(value: Any) -> str:
    return " ".join(str(value or "").casefold().replace(",", " ").split())


def _author_name_forms(author: Any) -> tuple[str, str]:
    if isinstance(author, dict):
        last_name = author.get("lastName") or author.get("family") or author.get("last_name")
        first_name = author.get("firstName") or author.get("given") or author.get("first_name")
        full_name = " ".join(str(part).strip() for part in (first_name, last_name) if part)
        return _normalise_author(full_name), _normalise_author(last_name)
    raw = str(author)
    parts = [part.strip() for part in raw.split(",", 1)]
    if len(parts) == 2:
        full_name = f"{parts[1]} {parts[0]}"
        last_name = parts[0]
    else:
        full_name = raw
        last_name = raw.rsplit(maxsplit=1)[-1] if raw.split() else raw
    return _normalise_author(full_name), _normalise_author(last_name)


def _exact_author_match(document: Any, query: str) -> bool:
    requested = _normalise_author(query)
    if not requested:
        return False
    authors = _attr(document, "authors", []) or []
    if isinstance(authors, (str, dict)):
        authors = [authors]
    for author in authors:
        full_name, last_name = _author_name_forms(author)
        if requested == full_name or requested == last_name:
            return True
    return False


def _page_label(pages: list[int]) -> str:
    if not pages:
        return ""
    visible = [page + 1 for page in pages]
    if len(visible) == 1:
        return f", p. {visible[0]}"
    return f", pp. {', '.join(str(page) for page in visible)}"


def _page_labels(pages: list[int]) -> list[str]:
    return [str(page + 1) for page in pages]


def _legal_work(document: Any) -> tuple[str, str]:
    """Legal variant (Contract F §F.5): the document's name — its title, which is the file
    name, else its doc id — and the folder suffix `" (<folder>)"`, empty without a folder."""
    title = str(_attr(document, "title") or "").strip() or str(_attr(document, "doc_id"))
    folders = ", ".join(str(name) for name in _attr(document, "collections", None) or [] if name)
    return title, f" ({folders})" if folders else ""


def _text_quality(route: Any) -> str | None:
    if route == "ocr":
        return (
            "OCR-derived text layer: digits and symbols may be garbled; "
            "verify numbers against the page witness"
        )
    return None


def _source(document: Any) -> dict[str, Any]:
    return {
        "pdf_sha256": _attr(document, "source_pdf_sha256"),
        "page_count": _attr(document, "page_count"),
        "route": _attr(document, "route"),
        "recipe_version": _attr(document, "recipe_version"),
    }


def _normalised_heading(heading: str) -> str:
    """Move an OCR-spliced section number to the front: 'Die Wende zum äußeren 11.1.1 Sinn'."""
    tokens = heading.split()
    number = next(
        (token for token in tokens[1:] if re.fullmatch(r"\d+(?:\.\d+)+\*?", token)),
        None,
    )
    if number is None:
        return heading
    tokens.remove(number)
    return " ".join([number.rstrip("*"), *tokens])


def _header_path(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return " › ".join(str(item) for item in value)
    return "" if value is None else str(value)


def _table_cell(cell: Any, printed: dict[int, str] | None = None) -> dict[str, Any]:
    """One citable cell. ``printed`` is the document's printed-page band, or None on a
    search build without §B.7 V5 pagination — then the cell reports no printed page.

    §B.7 V6: the singular ``page_label`` is not emitted. ``pages`` is the sheet's 0-based
    position in the file; the folio, when there is one, is ``printed_pages``.
    """
    page_index = _attr(cell, "page_index")
    raw_value = _attr(cell, "value")
    value = raw_value
    cleaned = False
    if isinstance(raw_value, str):
        value = _CONTROL_BEFORE_NUMBER.sub("−", raw_value)
        value = re.sub(r"[\x00-\x1f]", "", value)
        cleaned = value != raw_value and bool(_CONTROL_BEFORE_NUMBER.search(raw_value))
    result = {
        "value": value,
        "row_header": _attr(cell, "row_header", ""),
        "column_header": _attr(cell, "column_header", ""),
        "bbox": _value(_attr(cell, "bbox")),
        "pages": [page_index] if page_index is not None else [],
    }
    if printed is not None:
        result["printed_pages"] = [printed.get(int(page_index))] if page_index is not None else []
    if cleaned:
        result["value_raw"] = raw_value
        result["value_cleaned"] = True
    return result
