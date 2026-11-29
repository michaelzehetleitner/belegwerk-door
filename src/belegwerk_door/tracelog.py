"""Read compact evidence tracks from the door's append-only call logs."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from .pagination import _printed

type TraceView = Literal["full", "counts", "verified", "appendix_b"]
_TRACE_MAX_CHARS = 30_000


def _title(idx: Any, doc_id: str) -> Any:
    document = idx.document(doc_id)
    return document.get("title") if isinstance(document, dict) else getattr(document, "title", None)


def _logs(directory: Path, days: int) -> list[dict[str, Any]]:
    if not directory.is_dir():
        raise FileNotFoundError(f"door log not found at {directory}")
    cutoff = datetime.now(UTC) - timedelta(days=days)
    entries: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            timestamp = datetime.fromisoformat(entry["ts"])
            if timestamp >= cutoff:
                entries.append(entry)
    return entries


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _read_args_for(
    reads: list[tuple[str, dict[str, Any], dict[str, Any]]],
    doc_id: str,
    text_start: int | None,
    text_end: int | None,
) -> dict[str, Any]:
    if text_start is None or text_end is None:
        return {}
    matches = [
        arguments
        for read_doc_id, result, arguments in reads
        if read_doc_id == doc_id
        and result.get("text_start") is not None
        and result.get("text_end") is not None
        and result["text_start"] <= text_start
        and result["text_end"] >= text_end
    ]
    return dict(matches[-1]) if matches else {}


def _appendix_record(idx: Any, index: int, quote: dict[str, Any]) -> dict[str, Any]:
    """One Appendix B line. The printed folio comes from `pagination.py` and its cache;
    a search build without §B.7 V5 leaves the field out, as it did before printed pages."""
    return {
        "id": f"E{index:02d}",
        "doc_id": quote["doc_id"],
        "chunk_id": quote.get("chunk_id"),
        "text_start": quote["text_start"],
        "text_end": quote["text_end"],
        "quote": quote["quote"],
        "pages": quote["pages"],
        "page_labels": quote["page_labels"],
        **_printed(idx, quote["doc_id"], quote["pages"]),
        "supports": [],
        "read_args": quote["read_args"],
        "cite_args": quote["cite_args"],
    }


def _appendix_text(records: list[dict[str, Any]]) -> str:
    lines = [_compact(record) for record in records]
    return "```jsonl\n" + "\n".join(lines) + "\n```"


def _appendix_page(records: list[dict[str, Any]], offset: int) -> tuple[str, bool, int]:
    full = _appendix_text(records)
    if len(_compact({"appendix_b": full})) <= _TRACE_MAX_CHARS and offset == 0:
        return full, False, len(full)
    header = "```jsonl\n"
    footer = "\n```"
    starts: list[int] = []
    position = len(header)
    for record in records:
        starts.append(position)
        position += len(_compact(record)) + 1
    first = next((index for index, start in enumerate(starts) if start >= offset), len(records))
    selected: list[str] = []
    next_offset = len(full)
    for index in range(first, len(records)):
        candidate = header + "\n".join(selected + [_compact(records[index])]) + footer
        if len(_compact({"appendix_b": candidate})) > _TRACE_MAX_CHARS:
            next_offset = starts[index]
            break
        selected.append(_compact(records[index]))
        next_offset = starts[index] + len(selected[-1]) + 1
    else:
        next_offset = len(full)
    truncated = next_offset < len(full)
    return header + "\n".join(selected) + footer, truncated, next_offset


def _verified_page(
    quotes: list[dict[str, Any]], offset: int
) -> tuple[list[dict[str, Any]], bool, int]:
    starts: list[int] = []
    position = 1
    encoded = [_compact(quote) for quote in quotes]
    for line in encoded:
        starts.append(position)
        position += len(line) + 1
    first = next((index for index, start in enumerate(starts) if start >= offset), len(quotes))
    selected: list[dict[str, Any]] = []
    next_offset = position
    for index in range(first, len(quotes)):
        candidate = _compact(selected + [quotes[index]])
        if len(candidate) > _TRACE_MAX_CHARS:
            next_offset = starts[index]
            break
        selected.append(quotes[index])
        next_offset = starts[index] + len(encoded[index]) + 1
    return selected, next_offset < position, next_offset


def _full_page(blocks: dict[str, Any], offset: int) -> tuple[dict[str, Any], bool, int]:
    if len(_compact(blocks)) <= _TRACE_MAX_CHARS and offset == 0:
        return blocks, False, len(_compact(blocks))
    page = {key: list(value) if isinstance(value, list) else value for key, value in blocks.items()}
    truncated = False
    while len(_compact(page)) > _TRACE_MAX_CHARS:
        candidates = [key for key, value in page.items() if isinstance(value, list) and value]
        if not candidates:
            break
        key = max(candidates, key=lambda item: len(_compact(page[item])))
        page[key].pop()
        truncated = True
    return page, truncated, len(_compact(page))


def trace(
    directory: Path,
    idx: Any,
    *,
    trace_id: str | None,
    session_id: str | None,
    days: int,
    view: TraceView = "full",
    offset: int = 0,
    now: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    started = now()
    entries = [
        entry
        for entry in _logs(directory, days)
        if (trace_id is None or entry.get("trace_id") == trace_id)
        and (session_id is None or entry.get("session_id") == session_id)
    ]
    surfaced: dict[str, dict[str, Any]] = {}
    read: dict[str, dict[str, Any]] = {}
    quotes: list[dict[str, Any]] = []
    searches: list[dict[str, Any]] = []
    reads = [
        (
            entry["doc_ids"][0],
            entry.get("result", {}),
            dict(entry.get("arguments", {})),
        )
        for entry in entries
        if entry.get("tool") == "read" and entry.get("doc_ids")
    ]
    counts: dict[str, int] = {}
    for entry in entries:
        tool = entry.get("tool")
        counts[tool] = counts.get(tool, 0) + 1
        arguments = entry.get("arguments", {})
        for doc_id in entry.get("doc_ids", []):
            if tool in {"search", "papers"} and doc_id not in surfaced:
                surfaced[doc_id] = {
                    "doc_id": doc_id,
                    "title": _title(idx, doc_id),
                    "first_seen": entry.get("ts"),
                }
        if tool == "read" and entry.get("doc_ids"):
            doc_id = entry["doc_ids"][0]
            paper = read.setdefault(
                doc_id, {"doc_id": doc_id, "title": _title(idx, doc_id), "chunks": []}
            )
            result = entry.get("result", {})
            chunk_id = (entry.get("chunk_ids") or [None])[0]
            paper["chunks"].append(
                {
                    "chunk_id": chunk_id,
                    "heading_path": result.get("heading_path", []),
                    "text_start": result.get("text_start"),
                    "text_end": result.get("text_end"),
                }
            )
        if tool == "cite" and entry.get("doc_ids"):
            result = entry.get("result", {})
            locators = result.get("locators", []) if result.get("status") == "verified" else []
            for locator in locators:
                pages = locator.get("pages", [])
                quotes.append(
                    {
                        "doc_id": entry["doc_ids"][0],
                        "chunk_id": (entry.get("chunk_ids") or [None])[0],
                        "quote": arguments.get("quote"),
                        "text_start": locator.get("text_start"),
                        "text_end": locator.get("text_end"),
                        "pages": pages,
                        "page_labels": [str(page + 1) for page in pages],
                        # BRIEF §register tells every session to call trace() before writing
                        # its note, and "full" is the default view — so the summary a note is
                        # written from must carry the citable folio, not only appendix_b.
                        **_printed(idx, entry["doc_ids"][0], pages),
                        "status": result.get("status"),
                        "read_args": _read_args_for(
                            reads,
                            entry["doc_ids"][0],
                            locator.get("text_start"),
                            locator.get("text_end"),
                        ),
                        "cite_args": dict(arguments),
                    }
                )
        if tool == "search":
            record: dict[str, Any] = {
                "query": arguments.get("query"),
                "mode": arguments.get("mode"),
                "scope": arguments.get("doc_ids"),
                "result_count": entry.get("result_count", 0),
            }
            if entry.get("fallback") is not None:
                record["fallback"] = entry["fallback"]
                record["lexical_hits"] = entry.get("lexical_hits", 0)
            if entry.get("lexical_only"):
                record["mode"] = "lexical"  # embeddings off: no other mode ran
                record["lexical_only"] = True
            searches.append(record)
    blocks = {
        "papers_surfaced": list(surfaced.values()),
        "papers_read": list(read.values()),
        "quotes_verified": quotes,
        "searches": searches,
        "counts": {
            **counts,
            "papers_surfaced_not_read": len(set(surfaced) - set(read)),
        },
    }
    if view == "full":
        projected, truncated, next_offset = _full_page(blocks, offset)
    elif view == "counts":
        projected, truncated, next_offset = {"counts": blocks["counts"]}, False, 0
    elif view == "verified":
        verified, truncated, next_offset = _verified_page(quotes, offset)
        projected = {"quotes_verified": verified}
    elif view == "appendix_b":
        appendix, truncated, next_offset = _appendix_page(
            [_appendix_record(idx, index, quote) for index, quote in enumerate(quotes, start=1)],
            offset,
        )
        projected = {"appendix_b": appendix}
    else:
        raise ValueError(f"unsupported trace view: {view}")
    if truncated:
        projected["truncated"] = True
        projected["next_offset"] = next_offset
    projected["meta"] = {"latency_ms": round((now() - started) * 1000, 3)}
    return projected
