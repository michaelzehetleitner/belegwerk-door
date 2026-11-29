"""The door's call log: one JSON line per tool call, written off the calling thread."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from typing import Any

from . import index, settings
from .formatting import _value

_transport = "stdio"
_log_failed = False
_log_queue: SimpleQueue[tuple[Path, datetime, dict[str, Any]]] = SimpleQueue()
_log_thread_started = False


def _returned_ids(response: dict[str, Any]) -> tuple[list[Any], list[Any]]:
    doc_ids: list[Any] = []
    chunk_ids: list[Any] = []

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "doc_id":
                    if item is not None:
                        doc_ids.append(item)
                elif key == "chunk_id":
                    if item is not None:
                        chunk_ids.append(item)
                elif isinstance(item, (dict, list)):
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(response)
    return doc_ids, chunk_ids


def _json_bytes(value: Any) -> int:
    return len(
        json.dumps(_value(value), default=str, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    )


def _geometry_bytes(response: dict[str, Any]) -> int:
    geometries: list[Any] = []

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "geometry":
                    geometries.append(item)
                else:
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(response)
    return sum(_json_bytes(geometry) for geometry in geometries)


def _result_count(response: dict[str, Any]) -> int:
    if response.get("error") is not None:
        return 0
    for key in ("hits", "papers", "locators"):
        if isinstance(items := response.get(key), list):
            return len(items)
    return 1 if "text" in response and "doc_id" in response else 0


def _write_logs() -> None:
    global _log_failed
    while True:
        directory, now, entry = _log_queue.get()
        if _log_failed:
            continue
        try:
            directory.mkdir(parents=True, exist_ok=True)
            with (directory / f"{now.date().isoformat()}.jsonl").open("a", encoding="utf-8") as log:
                log.write(json.dumps(entry, default=str, separators=(",", ":")) + "\n")
        except (OSError, TypeError, ValueError) as exc:
            _log_failed = True
            print(
                f"warning: door call logging disabled after write failure: {exc}", file=sys.stderr
            )


def log_enabled() -> bool:
    """``BW_DOOR_LOG`` (on/off) over the profile's ``features.door_log`` (default off)."""
    switch = os.environ.get("BW_DOOR_LOG")
    if switch in {"on", "off"}:
        return switch == "on"
    return settings.current().door_log


def delete_old_logs(directory: Path, days: int, today: date | None = None) -> int:
    """At start: delete ``<date>.jsonl`` call logs older than ``days``; other files stay."""
    if not directory.is_dir():
        return 0
    cutoff = (today or datetime.now(UTC).date()) - timedelta(days=days)
    removed = 0
    for path in directory.glob("*.jsonl"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day < cutoff and path.is_file():
            path.unlink()
            removed += 1
    return removed


def _log_call(tool: str, arguments: dict[str, Any], response: dict[str, Any]) -> None:
    global _log_thread_started
    if _log_failed or index._index_path is None or not log_enabled():
        return
    now = datetime.now(UTC)
    doc_ids, chunk_ids = _returned_ids(response)
    meta = response.get("meta", {})
    entry = {
        "ts": now.isoformat(),
        "pid": os.getpid(),
        "transport": _transport,
        "tool": tool,
        "arguments": _value(arguments),
        "doc_ids": doc_ids,
        "chunk_ids": chunk_ids,
        "call_id": meta.get("call_id"),
        "latency_ms": meta.get("latency_ms"),
        "response_bytes": _json_bytes(response),
        "geometry_bytes": _geometry_bytes(response),
        "result_count": _result_count(response),
        "error": response.get("error"),
        "session_id": meta.get("session_id"),
    }
    if (fallback := response.get("fallback")) is not None:
        # What was actually searched: a zero-hit lexical leg plus a hybrid re-run.
        entry["fallback"] = fallback
        entry["lexical_hits"] = meta.get("lexical_hits")
    if meta.get("search") == "lexical only":
        # Embeddings off: what ran was lexical, whatever mode the arguments asked for.
        entry["lexical_only"] = True
    if tool == "cite":
        entry["result"] = {
            "locators": [
                {key: locator.get(key) for key in ("text_start", "text_end", "pages", "exact")}
                for locator in response.get("locators", [])
            ],
            "status": response.get("status"),
        }
    elif tool == "read":
        entry["result"] = {
            key: response.get(key)
            for key in ("text_start", "text_end", "pages", "heading_path", "section")
        }
        if entry["result"]["section"] is None:
            del entry["result"]["section"]
    elif tool == "outline":
        entry["result"] = {
            "sections": [section.get("index") for section in response.get("sections", [])]
        }
    elif tool == "tables":
        entry["result"] = {
            "index": [table.get("index") for table in response.get("tables", [])],
            "cells": sum(table.get("cells", 0) for table in response.get("tables", [])),
        }
    elif tool == "table":
        entry["result"] = {"index": response.get("index"), "cells": len(response.get("cells", []))}
    elif tool == "witness":
        entry["result"] = {
            "pages": len(response.get("pages", [])),
            "bytes": sum(page.get("bytes", 0) for page in response.get("pages", [])),
        }
    if meta.get("trace_id") is not None:
        entry["trace_id"] = meta["trace_id"]
    if not _log_thread_started:
        Thread(target=_write_logs, daemon=True).start()
        _log_thread_started = True
    _log_queue.put((settings.current().logs_dir, now, entry))
