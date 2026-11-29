"""FastMCP door over the public ``belegwerk_search`` API.

This module is the door's façade: it creates the MCP server, owns the per-session
identity every response is stamped with, and — at the bottom — imports the tool modules
in registration order. Every name of the split modules stays reachable as
``server.<name>`` (see ``__getattr__``), so callers keep the one import they had.
"""

from __future__ import annotations

import inspect
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from functools import wraps
from importlib import import_module
from typing import Any
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .calllog import _log_call

_READ_ONLY_CLOSED_CORPUS = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

# The line a client shows its agent at initialisation, per domain variant (Contract F §F.5).
_SERVER_INSTRUCTIONS = {
    "research": "Belegwerk is for what papers say; use Zotero for bookkeeping only. Before any "
    "other call, call instructions() and follow the brief it returns; call "
    'instructions(section="calling") for the parameter list — nothing here replaces it.',
    "legal": "Belegwerk durchsucht die Dokumente der Organisation, für die du arbeitest — Klagen, "
    "Gesetze, Kommentare, Behördenschreiben, Entwürfe — und belegt Zitate mit Dokument und Seite. "
    "Vor jedem anderen Aufruf instructions() aufrufen und dem Brief folgen; "
    'instructions(section="calling") nennt die Parameter — nichts hier ersetzt ihn.',
}

mcp = FastMCP("belegwerk", instructions=_SERVER_INSTRUCTIONS["research"])


def use_variant(variant: str) -> None:
    """Serve the variant's server line from the next initialisation on (set at start)."""
    mcp._mcp_server.instructions = _SERVER_INSTRUCTIONS[variant]


_stdio_session_id = uuid4().hex[:16]
_session_ids: dict[int, str] = {}
_session_trace_ids: dict[str, str] = {}
_session_hint_sent: set[str] = set()


def _session_id() -> str:
    try:
        session = mcp.get_context().request_context.session
    except (LookupError, ValueError):
        return _stdio_session_id
    key = id(session)
    if key not in _session_ids:
        _session_ids[key] = uuid4().hex[:16]
    return _session_ids[key]


def _session_trace_id() -> str:
    session_id = _session_id()
    if session_id not in _session_trace_ids:
        _session_trace_ids[session_id] = f"{datetime.now(UTC):%Y%m%d}-{session_id[:8]}"
    return _session_trace_ids[session_id]


def _logged(tool: str) -> Callable[[Callable[..., dict[str, Any]]], Callable[..., dict[str, Any]]]:
    def decorate(function: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        signature = inspect.signature(function)

        @wraps(function)
        def wrapped(*args: Any, **kwargs: Any) -> dict[str, Any]:
            response = function(*args, **kwargs)
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            meta = response.setdefault("meta", {})
            meta["call_id"] = uuid4().hex
            session_id = _session_id()
            meta["session_id"] = session_id
            # The hint stays on every response of a session until instructions() has been
            # called in that session (the short server line is deliberately not the brief).
            if tool == "instructions":
                _session_hint_sent.add(session_id)
            elif session_id not in _session_hint_sent:
                meta["hint"] = "Call instructions() once before working."
            if (trace_id := bound.arguments.get("trace_id")) is not None:
                meta["trace_id"] = trace_id
            _log_call(tool, dict(bound.arguments), response)
            return response

        return wrapped

    return decorate


# The ten tools live in six modules. They register on `mcp` when imported, and that
# import order is the order instructions(section="calling") prints — keep it.
_TOOL_MODULES = (
    "tools_search",  # search, papers
    "tools_structure",  # outline, tables, table
    "tools_witness",  # witness
    "tools_brief",  # instructions
    "tools_read",  # read, cite
    "tools_trace",  # trace
)
_SPLIT_MODULES = ("formatting", "index", "calllog", "serve")


def __getattr__(name: str) -> Any:
    """Re-export the split modules: ``server.X`` is their live ``X`` (state included)."""
    for module_name in (*_TOOL_MODULES, *_SPLIT_MODULES):
        module = sys.modules.get(f"{__package__}.{module_name}")
        if module is not None and hasattr(module, name):
            return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


for _module_name in (*_TOOL_MODULES, "serve"):
    import_module(f"{__package__}.{_module_name}")


if __name__ == "__main__":
    from .serve import main

    main()
