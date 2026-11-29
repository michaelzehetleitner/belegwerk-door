"""The `outline`, `tables` and `table` tools: what a paper is made of."""

from __future__ import annotations

import time
from typing import Any

from .formatting import (
    _attr,
    _d5_error,
    _elapsed,
    _error,
    _header_path,
    _normalised_heading,
    _page_labels,
    _source,
    _table_cell,
    _value,
)
from .index import _get_index, _profile, _serialised
from .pagination import _pagination, _printed
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, mcp


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("outline")
@_serialised
def outline(doc_id: str, trace_id: str | None = None) -> dict[str, Any]:
    """List a paper's sections with their character ranges; use read(section=…) to read one whole."""
    started = time.perf_counter()
    try:
        idx = _get_index()
        list_sections = getattr(idx, "sections", None)
        if not callable(list_sections):
            return _d5_error(started)
        document = idx.document(doc_id)
        sections = []
        for item in list_sections(doc_id):
            section = _value(item)
            if not isinstance(section, dict):
                raise TypeError("idx.sections() must return section records")
            pages = section.get("pages", [])
            section.setdefault("page_labels", _page_labels(pages))
            section.update(_printed(idx, doc_id, pages))
            # The section's own heading (the deepest one), with a spliced-in number moved to
            # the front. Always present, so a caller can use it without checking.
            if path := section.get("heading_path", []):
                section["heading_normalised"] = _normalised_heading(path[-1])
            sections.append(section)
        return {
            "doc_id": doc_id,
            "sections": sections,
            "title": _attr(document, "title"),
            "source": _source(document),
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        }
    except (FileNotFoundError, LookupError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return _error(started, str(exc))


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("tables")
@_serialised
def tables(doc_id: str, trace_id: str | None = None) -> dict[str, Any]:
    """List a paper's tables with label, caption, page and size; use table() to read one. A table sits on one page, so pages and printed_pages hold one entry each: pages are 0-based PDF page indexes, NOT printed pages; printed_pages are the printed folios — the only page field that belongs in a citation — null where none is recoverable."""
    started = time.perf_counter()
    try:
        idx = _get_index()
        list_tables = getattr(idx, "tables", None)
        if not callable(list_tables):
            return _d5_error(started)
        document = idx.document(doc_id)
        table_items = []
        for item in list_tables(doc_id):
            serialised = _value(item)
            if not isinstance(serialised, dict):
                raise TypeError("idx.tables() must return table records")
            entry: dict[str, Any] = {}
            for key, field in serialised.items():
                # §B.7 V6: the singular page_label is page_index + 1 dressed as a printed
                # page — the door reports the position as `pages` and the folio, when one
                # is recoverable, as `printed_pages`.
                if key == "page_label":
                    continue
                if key == "page_index":
                    entry["pages"] = [field]
                    entry.update(_printed(idx, doc_id, [field]))
                    continue
                entry[key] = field
            table_items.append(entry)
        return {
            "doc_id": doc_id,
            "tables": table_items,
            "title": _attr(document, "title"),
            "source": _source(document),
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        }
    except (FileNotFoundError, LookupError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return _error(started, str(exc))


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("table")
@_serialised
def table(
    doc_id: str,
    index: int,
    row: str | None = None,
    column: str | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Read one table as cells with row and column headers; filter by row and/or column to cite a single value. The table and each cell name one page, so their pages and printed_pages hold one entry each: pages are 0-based PDF page indexes, NOT printed pages; printed_pages are the printed folios — the only page field that belongs in a citation — null where none is recoverable."""
    started = time.perf_counter()
    try:
        idx = _get_index()
        read_table = getattr(idx, "table", None)
        if not callable(read_table):
            return _d5_error(started)
        document = idx.document(doc_id)
        raw_table = _value(read_table(doc_id, index))
        if not isinstance(raw_table, dict):
            raise TypeError("idx.table() must return a table record")
        page_index = raw_table["page_index"]
        table_info = {
            key: raw_table[key] for key in ("index", "label", "caption") if key in raw_table
        }
        table_info.setdefault("index", index)
        # §B.7 V6: the position of the sheet in the file under the door's own name; the
        # singular page_label (page_index + 1, which reads like a folio and is not one)
        # is never emitted.
        table_info["pages"] = [page_index]
        band = _pagination(idx, doc_id)
        table_info.update(_printed(idx, doc_id, [page_index]))
        table_info.update(
            {key: raw_table[key] for key in ("bbox", "rows", "columns") if key in raw_table}
        )
        row_query = row.casefold() if row is not None else None
        column_query = column.casefold() if column is not None else None

        def matches(cell: Any) -> bool:
            row_path = _header_path(_attr(cell, "row_header", "")).casefold()
            column_path = _header_path(_attr(cell, "column_header", "")).casefold()
            return (row_query is None or row_query in row_path) and (
                column_query is None or column_query in column_path
            )

        cells = [_table_cell(cell, band) for cell in raw_table.get("cells", []) if matches(cell)]
        if row_query is not None and column_query is not None and len(cells) > 1:
            # A short leaf query such as "Dom" can occur under several grouped
            # column paths. Keep the first document-order match so a requested
            # single value remains a single citable cell.
            unique_cells: list[dict[str, Any]] = []
            seen_headers: set[tuple[str, str]] = set()
            for cell in cells:
                header_key = (
                    _header_path(cell["row_header"]),
                    _header_path(cell["column_header"]).rsplit(" › ", 1)[-1],
                )
                if header_key in seen_headers:
                    continue
                seen_headers.add(header_key)
                unique_cells.append(cell)
            cells = unique_cells
        response = {
            "doc_id": doc_id,
            **table_info,
            "row_headers": _value(raw_table.get("row_headers", [])),
            "column_headers": _value(raw_table.get("column_headers", [])),
            "cells": cells,
            "header_quality": raw_table.get("header_quality"),
            "title": _attr(document, "title"),
            "source": _source(document),
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        }
        if response["header_quality"] != "marked":
            response["hint"] = (
                "column headers were inferred or missing — confirm against the page before citing a value"
            )
        return response
    except (
        FileNotFoundError,
        IndexError,
        LookupError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as exc:
        return _error(started, str(exc))
