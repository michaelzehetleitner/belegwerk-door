"""The `witness` tool: render the cited span or table cells for a human to check."""

from __future__ import annotations

import re
import time
from typing import Any

from . import settings
from .formatting import (
    _attr,
    _d5_error,
    _elapsed,
    _error,
    _header_path,
    _page_labels,
    _source,
    _table_cell,
    _value,
)
from .index import _get_index, _locate, _profile, _serialised
from .pagination import _pagination, _printed
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, mcp
from .twins import _with_also_in


def _png_size(png: bytes) -> tuple[int, int]:
    if len(png) < 24 or png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("idx.render() did not return a PNG")
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def _witness_table_matches(cell: Any, row: str | None, column: str | None) -> bool:
    row_query = row.casefold() if row is not None else None
    column_query = column.casefold() if column is not None else None
    row_path = _header_path(_attr(cell, "row_header", "")).casefold()
    column_path = _header_path(_attr(cell, "column_header", "")).casefold()
    return (row_query is None or row_query in row_path) and (
        column_query is None or column_query in column_path
    )


def _witness_response(
    started: float,
    idx: Any,
    doc_id: str,
    source: dict[str, Any],
    selection: dict[str, Any],
    status: str,
) -> dict[str, Any]:
    return _with_also_in(
        idx,
        doc_id,
        {
            "doc_id": doc_id,
            "pdf_sha256": source["pdf_sha256"],
            "selection": selection,
            "status": status,
            "source": source,
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        },
    )


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("witness")
@_serialised
def witness(
    doc_id: str,
    chunk_id: str | None = None,
    start: int | None = None,
    end: int | None = None,
    quote: str | None = None,
    expected_start: int | None = None,
    expected_end: int | None = None,
    table: int | None = None,
    index: int | None = None,
    row: str | None = None,
    column: str | None = None,
    dpi: int = 150,
    crop: str = "region",
    margin_pt: float = 36.0,
    inline: bool = False,
    with_geometry: bool = False,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Render the cited span or table cells with a translucent highlight for human checking. A rendered page names its position as page_index and a table cell names its own as pages; both are 0-based PDF page indexes, NOT printed pages. printed_pages are the printed folios — the only page field that belongs in a citation — one entry per page the record names, null where none is recoverable."""
    started = time.perf_counter()
    try:
        if table is None and index is not None:
            table = index  # table() calls the selector index; accept it here too
        selector_names = []
        if chunk_id is not None:
            selector_names.append("chunk_id")
        if start is not None or end is not None:
            selector_names.append("start/end")
        if quote is not None:
            selector_names.append("quote")
        if table is not None:
            selector_names.append("table")
        if len(selector_names) > 1:
            raise ValueError(f"got {' and '.join(selector_names)} — provide exactly one selector")
        if not selector_names:
            raise ValueError("provide exactly one of chunk_id, start/end, quote, or table")
        if (start is None) != (end is None):
            raise ValueError("provide both start and end")
        if quote is not None and (expected_start is None) != (expected_end is None):
            raise ValueError("expected_start and expected_end must be supplied together")
        if dpi < 1:
            raise ValueError("dpi must be positive")
        if crop == "context":
            crop = "region"
        if crop not in {"region", "page"}:
            raise ValueError("crop must be region or page")
        if margin_pt < 0:
            raise ValueError("margin_pt must be non-negative")
        idx = _get_index()
        document = idx.document(doc_id)
        source = _source(document)
        selection: dict[str, Any]
        page_rects: dict[int, list[list[float]]] = {}
        filename_stem: str
        if chunk_id is not None:
            chunk = idx.chunk(doc_id, chunk_id)
            text_start, text_end = _attr(chunk, "text_start"), _attr(chunk, "text_end")
            selection = {
                "text_start": text_start,
                "text_end": text_end,
                "text": _attr(chunk, "text"),
            }
            filename_stem = f"{text_start}-{text_end}"
        elif start is not None:
            text_start, text_end = start, end
            selection = {
                "text_start": text_start,
                "text_end": text_end,
                "text": idx.text(doc_id, text_start, text_end),
            }
            filename_stem = f"{text_start}-{text_end}"
        elif quote is not None:
            locators = idx.find_quote(doc_id, quote)
            if expected_start is not None and expected_end is not None:
                locators = [
                    locator
                    for locator in locators
                    if _attr(locator, "text_start") == expected_start
                    and _attr(locator, "text_end") == expected_end
                ]
            if not locators:
                return _witness_response(started, idx, doc_id, source, {"text": quote}, "not_found")
            if expected_start is None and len(locators) > 1:
                response = _witness_response(
                    started, idx, doc_id, source, {"text": quote}, "ambiguous"
                )
                response.update(
                    {
                        "locators": [
                            {
                                "text_start": _attr(item, "text_start"),
                                "text_end": _attr(item, "text_end"),
                                "pages": _value(_attr(item, "pages", [])),
                                "page_labels": _page_labels(_value(_attr(item, "pages", []))),
                                **_printed(idx, doc_id, _value(_attr(item, "pages", []))),
                                "exact": bool(_attr(item, "exact")),
                            }
                            for item in locators
                        ],
                    }
                )
                return response
            locator = locators[0]
            text_start, text_end = _attr(locator, "text_start"), _attr(locator, "text_end")
            selection = {
                "text_start": text_start,
                "text_end": text_end,
                "text": idx.text(doc_id, text_start, text_end),
            }
            filename_stem = f"{text_start}-{text_end}"
        else:
            if row is None and column is None:
                raise ValueError("table must select a row and/or column")
            raw_table = _value(idx.table(doc_id, table))
            if not isinstance(raw_table, dict):
                raise TypeError("idx.table() must return a table record")
            selected = [
                cell
                for cell in raw_table.get("cells", [])
                if _witness_table_matches(cell, row, column)
            ]
            if not selected:
                return _witness_response(
                    started, idx, doc_id, source, {"table": table, "cells": []}, "not_found"
                )
            band = _pagination(idx, doc_id)
            selection = {
                "table": table,
                "cells": [_table_cell(cell, band) for cell in selected],
            }

            def _slug(value: str | None) -> str:
                return re.sub(r"[^A-Za-z0-9]+", "-", value or "any").strip("-")[:40] or "any"

            filename_stem = f"t{table}-r{_slug(row)}-c{_slug(column)}"
            margin_pt = 72.0 if margin_pt == 36.0 and len(selected) == 1 else margin_pt
            for cell in selected:
                page_rects.setdefault(_attr(cell, "page_index"), []).append(
                    _value(_attr(cell, "bbox"))
                )

        if not page_rects:
            geometry = _locate(idx, doc_id, text_start, text_end)
            for page in geometry.get("pages", []):
                page_rects[page["page_index"]] = page.get("rects", [])
        if not page_rects:
            return _witness_response(started, idx, doc_id, source, selection, "not_found")
        render = getattr(idx, "render", None)
        if not callable(render):
            return _d5_error(started)
        # The person's cache (<paths.cache>/door/witnesses), never inside an index profile
        # directory: a rebuilt index must not take the witnesses with it. Resolved, so a
        # linked cache folder reports the path the image really has.
        root = settings.current().witnesses_dir.resolve()
        pages = []
        for page_index, rects in sorted(page_rects.items()):
            path = root / doc_id / f"{filename_stem}@{dpi}-{crop}-p{page_index}.png"
            if path.is_file():
                png = path.read_bytes()
                width, height = _png_size(png)
                rendered = None
            else:
                rendered = _value(
                    render(doc_id, page_index, rects, dpi=dpi, crop=crop, margin_pt=margin_pt)
                )
                png = rendered["png"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(png)
                width, height = rendered["width_px"], rendered["height_px"]
            page_info = {
                # §B.7 V6: page_index is the sheet's 0-based position in the file. The
                # renderer's singular page_label is dropped — it is page_index + 1 unless
                # a /PageLabels string says otherwise, and V5 rejected that as an authority
                # on the printed folio, which is `printed_pages` and nothing else.
                "page_index": page_index,
                **_printed(idx, doc_id, [page_index]),
                "png_path": str(path),
                "width_px": width,
                "height_px": height,
                "bytes": len(png),
                "clip": (rendered or {}).get("clip"),
            }
            if with_geometry:
                page_info["rects"] = rects
            if inline:
                import base64

                if len(png) > 200_000:
                    page_info["inline_refused"] = f"png is {len(png)} bytes; open png_path instead"
                else:
                    page_info["png_base64"] = base64.b64encode(png).decode("ascii")
            pages.append(page_info)
        return _with_also_in(
            idx,
            doc_id,
            {
                "doc_id": doc_id,
                "pdf_sha256": source["pdf_sha256"],
                "selection": selection,
                "pages": pages,
                "status": "rendered",
                "source": source,
                "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
            },
        )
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
