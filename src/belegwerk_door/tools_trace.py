"""The `trace` tool: what this session surfaced, read back from the call log."""

from __future__ import annotations

import time
from typing import Any, Literal

from . import settings
from .formatting import _elapsed, _error
from .index import _get_index, _serialised
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, mcp
from .tracelog import trace as read_trace

type TraceView = Literal["full", "counts", "verified", "appendix_b"]


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("trace")
@_serialised
def trace(
    trace_id: str | None = None,
    session_id: str | None = None,
    days: int = 7,
    view: TraceView = "full",
    offset: int = 0,
) -> dict[str, Any]:
    """Reconstruct papers surfaced, chunks read, quotes verified, and searches from recent calls; view may be full, counts, verified, or appendix_b. In appendix_b records pages are 0-based PDF page indexes; page_labels are 1-based PDF positions, NOT printed pages; printed_pages are the printed folios where recoverable and null where they are not."""
    started = time.perf_counter()
    try:
        if trace_id is None and session_id is None:
            raise ValueError("at least one of trace_id or session_id must be given")
        if days < 1:
            raise ValueError("days must be positive")
        if offset < 0:
            raise ValueError("offset must be non-negative")
        idx = _get_index()
        response = read_trace(
            settings.current().logs_dir,  # where calllog writes
            idx,
            trace_id=trace_id,
            session_id=session_id,
            days=days,
            view=view,
            offset=offset,
        )
        response["meta"]["latency_ms"] = _elapsed(started)
        return response
    except (FileNotFoundError, LookupError, OSError, RuntimeError, ValueError) as exc:
        return _error(started, str(exc))
