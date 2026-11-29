"""The `read` and `cite` tools: retrieve text, verify a quotation."""

from __future__ import annotations

import re
import time
from typing import Annotated, Any

from pydantic import Field

from . import settings
from .formatting import (
    _attr,
    _authors_label,
    _d5_error,
    _elapsed,
    _error,
    _legal_work,
    _page_label,
    _page_labels,
    _source,
    _text_quality,
    _value,
)
from .index import _get_index, _locate, _profile, _serialised
from .pagination import _printed, _printed_page_label
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, mcp
from .twins import _with_also_in

type ContextChars = Annotated[int, Field(ge=0)]
type ContextSentences = Annotated[int, Field(ge=0)]

_SECTION_MAX_CHARS = 12_000


def _sentence_window(
    idx: Any, doc_id: str, text_len: int, start: int, end: int, count: int
) -> tuple[int, int]:
    boundary = re.compile(r"""[.!?]\s+(?=[A-Z"'(\[])""")
    prefix_start = max(0, start - 3000)
    prefix = idx.text(doc_id, prefix_start, start)
    before = list(boundary.finditer(prefix))
    window_start = prefix_start + before[-count].end() if len(before) >= count else prefix_start
    suffix_start = max(0, end - 1)
    suffix_end = min(text_len, end + 3000)
    suffix = idx.text(doc_id, suffix_start, suffix_end)
    after = list(boundary.finditer(suffix))
    window_end = suffix_start + after[count - 1].start() + 1 if len(after) >= count else suffix_end
    return window_start, window_end


def _snap_section_start(idx: Any, doc_id: str, start: int, end: int) -> int:
    if start == 0:
        return start
    around = idx.text(doc_id, start - 1, min(end, start + 1))
    if len(around) < 2 or not all(character.isalnum() for character in around):
        return start
    section_text = idx.text(doc_id, start, end)
    boundary = re.search(r"(?:[.!?][\"'»”)]*|(?:\r?\n){2,})\s*", section_text)
    if boundary is not None:
        return start + boundary.end()
    whitespace = re.search(r"\s+", section_text)
    return start + whitespace.end() if whitespace is not None else start


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("read")
@_serialised
def read(
    doc_id: str,
    chunk_id: str | None = None,
    start: int | None = None,
    end: int | None = None,
    section: int | None = None,
    context_chars: ContextChars = 500,
    context_sentences: ContextSentences | None = None,
    with_geometry: bool = False,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve one chunk, section, or character range with surrounding text. Chunk reads retain a heading path; range reads infer a containing section when available and never run lexical search. Start with roughly 400-600 context characters. Request geometry only when page layout matters. pages are 0-based PDF page indexes; page_labels are 1-based PDF positions, NOT printed pages; printed_pages are the printed folios where recoverable and null where they are not."""
    started = time.perf_counter()
    try:
        if context_chars < 0:
            raise ValueError("context_chars must be non-negative")
        if context_sentences is not None and context_sentences < 0:
            raise ValueError("context_sentences must be non-negative")
        if chunk_id is not None and context_sentences == 0:
            raise ValueError("context_sentences must be positive for chunk reads")
        if chunk_id is not None and (start is not None or end is not None or section is not None):
            raise ValueError("choose chunk_id, start/end, or section")
        if section is not None and (start is not None or end is not None):
            raise ValueError("choose section or start/end")
        if (start is None) != (end is None):
            raise ValueError("provide chunk_id or both start and end")
        selections = int(chunk_id is not None) + int(section is not None) + int(start is not None)
        if selections != 1:
            raise ValueError(
                "provide exactly one of chunk_id, both start and end, or section; "
                "provide chunk_id or both start and end"
            )
        idx = _get_index()
        document = idx.document(doc_id)
        route = _attr(document, "route")
        heading_path: list[str] = []
        pages: list[int] = []
        heading_path_available = chunk_id is not None
        section_info: dict[str, Any] | None = None
        if chunk_id is not None:
            chunk = idx.chunk(doc_id, chunk_id)
            selected_start = _attr(chunk, "text_start")
            selected_end = _attr(chunk, "text_end")
            heading_path = _value(_attr(chunk, "heading_path", []))
            pages = _value(_attr(chunk, "pages", []))
            selection_text = _attr(chunk, "text")
            truncated = False
        elif section is not None:
            list_sections = getattr(idx, "sections", None)
            if not callable(list_sections):
                return _d5_error(started)
            section_items = [_value(item) for item in list_sections(doc_id)]
            if section < 0 or section >= len(section_items):
                raise IndexError(section)
            section_info = section_items[section]
            selected_start = section_info["text_start"]
            selected_end = section_info["text_end"]
            selected_start = _snap_section_start(idx, doc_id, selected_start, selected_end)
            pages = _value(section_info.get("pages", []))
            heading_path = _value(section_info.get("heading_path", []))
            heading_path_available = True
            truncated = selected_end - selected_start > _SECTION_MAX_CHARS
            if truncated:
                selected_end = selected_start + _SECTION_MAX_CHARS
        else:
            assert start is not None and end is not None
            selected_start, selected_end = start, end
            list_sections = getattr(idx, "sections", None)
            if callable(list_sections):
                for item in list_sections(doc_id):
                    candidate = _value(item)
                    if candidate["text_start"] <= start and end <= candidate["text_end"]:
                        heading_path = _value(candidate.get("heading_path", []))
                        heading_path_available = "inferred"
                        break
            truncated = False
        text_len = int(_attr(document, "text_len", selected_end))
        if selected_start < 0 or selected_end < selected_start or selected_end > text_len:
            raise ValueError(f"range must satisfy 0 <= start <= end <= {text_len}")
        if context_sentences is None:
            window_start = max(0, selected_start - context_chars)
            window_end = min(text_len, selected_end + context_chars)
        elif context_sentences == 0:
            window_start, window_end = selected_start, selected_end
        else:
            window_start, window_end = _sentence_window(
                idx, doc_id, text_len, selected_start, selected_end, context_sentences
            )
        text = idx.text(doc_id, window_start, window_end)
        if chunk_id is None:
            selection_text = idx.text(doc_id, selected_start, selected_end)
            matches = idx.find_quote(doc_id, selection_text) if selection_text else []
            exact = [
                match
                for match in matches
                if _attr(match, "exact", False)
                and _attr(match, "text_start") == selected_start
                and _attr(match, "text_end") == selected_end
            ]
            if exact:
                pages = _value(_attr(exact[0], "pages", []))
        response = {
            "doc_id": doc_id,
            "chunk_id": chunk_id,
            "text": text,
            "window_start": window_start,
            "window_end": window_end,
            "text_start": selected_start,
            "text_end": selected_end,
            "selection_text": selection_text,
            "selection_start": selected_start,
            "selection_end": selected_end,
            "selection_start_in_text": selected_start - window_start,
            "selection_end_in_text": selected_end - window_start,
            "pages": pages,
            "page_labels": _page_labels(pages),
            **_printed(idx, doc_id, pages),
            "heading_path": heading_path,
            "heading_path_available": heading_path_available,
            "title": _attr(document, "title"),
            "route": route,
            "source": _source(document),
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        }
        if section_info is not None:
            response["section"] = {
                "index": section_info["index"],
                "heading_path": _value(section_info.get("heading_path", [])),
            }
            if truncated:
                response["truncated"] = True
                response["next_start"] = selected_end
        if (quality := _text_quality(route)) is not None:
            response["text_quality"] = quality
        if with_geometry:
            try:
                response["geometry"] = _locate(idx, doc_id, selected_start, selected_end)
            except (AttributeError, TypeError):
                return _d5_error(started)
        # Locators, pages and text are untouched; the marker only records that the library
        # holds this work twice, so the receipt names the edition that was read.
        return _with_also_in(idx, doc_id, response)
    except (FileNotFoundError, LookupError, OSError, RuntimeError, ValueError) as exc:
        return _error(started, str(exc))


def _cite_locator(idx: Any, doc_id: str, locator: Any) -> dict[str, Any]:
    pages = _value(_attr(locator, "pages", []))
    return {
        "text_start": _attr(locator, "text_start"),
        "text_end": _attr(locator, "text_end"),
        "pages": pages,
        "page_labels": _page_labels(pages),
        **_printed(idx, doc_id, pages),
        "exact": bool(_attr(locator, "exact")),
    }


def _citation(
    idx: Any, doc_id: str, work: str, pages: list[int]
) -> tuple[str | None, str | None, int | None]:
    """The citation string, its refusal reason, and the PDF position to fall back on.

    A page enters a citation only as the printed folio the reader sees. Where that number
    is not recoverable the citation comes back without a page rather than with the PDF
    position dressed up as one: measured 2026-08-25 over 300 random documents, the two
    differ on 66 % of the pages whose printed number is recoverable.
    """
    if not pages:
        return None, "quote found, but no page was verified", None
    printed = _printed(idx, doc_id, pages).get("printed_pages")
    if printed is None:  # a search build older than §B.7 V5: unchanged behaviour
        return f"{work}{_page_label(pages)}", None, None
    if all(printed):
        return f"{work}{_printed_page_label([str(page) for page in printed])}", None, None
    positions = _page_labels(pages)
    reason = (
        f"the cited page carries no recoverable printed number; the PDF position is {positions[0]}"
        if len(positions) == 1
        else (
            "the cited pages carry no recoverable printed number; "
            f"the PDF positions are {', '.join(positions)}"
        )
    )
    return work, reason, int(pages[0]) + 1


def _legal_citation(
    idx: Any, doc_id: str, document: Any, pages: list[int]
) -> tuple[str | None, str | None, int | None]:
    """Legal variant: `<title>, S. <printed>` when every cited page has its printed number,
    else `<title>, PDF-S. <position>` — named as the file position, never as a folio — and
    ` (<folder>)` after either when the document lies in one."""
    if not pages:
        return None, "quote found, but no page was verified", None
    title, folder = _legal_work(document)
    printed = _printed(idx, doc_id, pages).get("printed_pages")
    if printed is not None and all(printed):
        return f"{title}, S. {', '.join(str(page) for page in printed)}{folder}", None, None
    return f"{title}, PDF-S. {', '.join(_page_labels(pages))}{folder}", None, int(pages[0]) + 1


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("cite")
@_serialised
def cite(
    doc_id: str,
    quote: str,
    expected_start: int | None = None,
    expected_end: int | None = None,
    with_geometry: bool = False,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Verify a supplied quotation and occurrence. expected_start and expected_end together may be supplied; expected_start/expected_end may be the exact quote range or a containing range (for example a chunk's range from a search hit). A citation is returned only for one occurrence with a verified page, and it names the printed page: when the cited page has no recoverable printed number the citation comes back without a page, with citation_error and pdf_page saying so. pages are 0-based PDF page indexes; page_labels are 1-based PDF positions, NOT printed pages; printed_pages are the printed folios where recoverable and null where they are not."""
    started = time.perf_counter()
    try:
        if not quote.strip():
            raise ValueError("quote must not be empty")
        if (expected_start is None) != (expected_end is None):
            raise ValueError("expected_start and expected_end must be supplied together")
        if (
            expected_start is not None
            and expected_end is not None
            and (expected_start < 0 or expected_end < expected_start)
        ):
            raise ValueError("expected range must satisfy 0 <= expected_start <= expected_end")
        idx = _get_index()
        document = idx.document(doc_id)
        if expected_end is not None and expected_end > int(_attr(document, "text_len")):
            raise ValueError("expected range must be within the document text")
        locators = idx.find_quote(doc_id, quote)
        route = _attr(document, "route")
        source = _source(document)
        meta = {"latency_ms": _elapsed(started), "profile": _profile(idx)}
        if not locators:
            return _with_also_in(
                idx,
                doc_id,
                {
                    "found": False,
                    "locators": [],
                    "status": "not_found",
                    "source": source,
                    "meta": meta,
                },
            )
        selected_locators = locators
        range_widened = False
        if expected_start is not None and expected_end is not None:
            selected_locators = [
                locator
                for locator in locators
                if _attr(locator, "text_start") >= expected_start
                and _attr(locator, "text_end") <= expected_end
            ]
            if len(selected_locators) != 1:
                actual_ranges = ", ".join(
                    f"[{_attr(locator, 'text_start')}, {_attr(locator, 'text_end')})"
                    for locator in locators
                )
                actual = actual_ranges or "nowhere"
                return _with_also_in(
                    idx,
                    doc_id,
                    {
                        "found": False,
                        "locators": [],
                        "status": "occurrence_mismatch",
                        "source": source,
                        "occurrence_mismatch": (
                            f"quote was found at {actual}, not at the expected range "
                            f"[{expected_start}, {expected_end})"
                        ),
                        "meta": meta,
                    },
                )
            range_widened = (
                _attr(selected_locators[0], "text_start") != expected_start
                or _attr(selected_locators[0], "text_end") != expected_end
            )
        if expected_start is None and len(locators) > 1:
            response = {
                "found": True,
                "doc_id": doc_id,
                "item_key": _attr(document, "item_key"),
                "route": route,
                "citation": None,
                "citation_error": (
                    "quotation occurs multiple times; expected_start and expected_end are required"
                ),
                "locators": [_cite_locator(idx, doc_id, locator) for locator in locators],
                "status": "ambiguous",
                "source": source,
                "meta": meta,
            }
            if (quality := _text_quality(route)) is not None:
                response["text_quality"] = quality
            return _with_also_in(idx, doc_id, response)
        cited_locator = selected_locators[0]
        first_pages = _value(_attr(cited_locator, "pages", []))
        if settings.current().variant == "legal":
            citation, citation_error, pdf_page = _legal_citation(idx, doc_id, document, first_pages)
        else:
            year = _attr(document, "year")
            work = (
                f"{_authors_label(_attr(document, 'authors', []))} "
                f"({year if year is not None else 'n.d.'})"
            )
            citation, citation_error, pdf_page = _citation(idx, doc_id, work, first_pages)
        response = {
            "found": True,
            "doc_id": doc_id,
            "item_key": _attr(document, "item_key"),
            "route": route,
            "citation": citation,
            "citation_error": citation_error,
            "locators": [_cite_locator(idx, doc_id, locator) for locator in selected_locators],
            "status": "verified" if first_pages else "unpaginated",
            "source": source,
            "meta": meta,
        }
        if pdf_page is not None:
            response["pdf_page"] = pdf_page
        if range_widened:
            response["range_widened"] = True
        if (quality := _text_quality(route)) is not None:
            response["text_quality"] = quality
        if with_geometry:
            try:
                for item, locator in zip(response["locators"], selected_locators, strict=True):
                    if item["exact"]:
                        item["geometry"] = _locate(
                            idx,
                            doc_id,
                            _attr(locator, "text_start"),
                            _attr(locator, "text_end"),
                        )
            except (AttributeError, TypeError):
                return _d5_error(started)
        return _with_also_in(idx, doc_id, response)
    except (FileNotFoundError, LookupError, OSError, RuntimeError, ValueError) as exc:
        return _error(started, str(exc))
