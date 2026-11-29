"""Twin editions: the library holds the same work twice when it was ingested twice.

CONTRACT-B §B.7 V4 gives `idx.twins(doc_id)`. This module is the only place that calls it:
it guards against a search build that predates V4, caches the answer per document for the
process, turns a twin into the compact `also_in` marker every tool adds to its response,
and holds the collapsing policy `search` applies to its ranking.
"""

from __future__ import annotations

from typing import Any

from .formatting import _attr, _value

# Twin lookups are stable for an index and cost ~6 ms each; search touches many documents.
_twins_cache: dict[str, list[dict[str, Any]]] = {}


def _twins(idx: Any, doc_id: str) -> list[dict[str, Any]]:
    """Every other edition of this document; [] on a search build without twins()."""
    cached = _twins_cache.get(doc_id)
    if cached is not None:
        return cached
    lookup = getattr(idx, "twins", None)
    found: list[dict[str, Any]] = []
    if callable(lookup):
        try:
            found = [_value(twin) for twin in lookup(doc_id)]
        except (LookupError, OSError, RuntimeError, TypeError, ValueError):
            found = []
    _twins_cache[doc_id] = found
    return found


def _is_edition_of_record(idx: Any, doc_id: str) -> bool:
    """True when this document is the edition of record — exactly one of a group is."""
    return not any(twin.get("edition_of_record") for twin in _twins(idx, doc_id))


def _containment(idx: Any, doc_id: str, twin_id: str) -> float | None:
    for twin in _twins(idx, doc_id):
        if twin.get("doc_id") == twin_id and twin.get("containment") is not None:
            return round(float(twin["containment"]), 2)
    return None


def _also_in(idx: Any, doc_id: str) -> dict[str, Any] | None:
    """The marker for a work the library holds twice; None when it holds it once."""
    twins = _twins(idx, doc_id)
    if not twins:
        return None
    twin = min(
        twins,
        key=lambda item: (
            not item.get("edition_of_record"),
            -float(item.get("containment") or 0.0),
            str(item.get("doc_id")),
        ),
    )
    marker: dict[str, Any] = {
        "doc_id": twin.get("doc_id"),
        "year": twin.get("year"),
        "doi": twin.get("doi"),
        "containment": _containment(idx, doc_id, twin.get("doc_id")),
        "edition_of_record": bool(twin.get("edition_of_record")),
    }
    others = [item.get("doc_id") for item in twins if item.get("doc_id") != twin.get("doc_id")]
    if others:
        marker["others"] = others
    return marker


def _with_also_in(idx: Any, doc_id: str, response: dict[str, Any]) -> dict[str, Any]:
    """Stamp one response with the twin marker, so a receipt records which edition was read."""
    marker = _also_in(idx, doc_id)
    if marker is not None:
        response["also_in"] = marker
    return response


def _mark_twins(idx: Any, documents: dict[str, dict[str, Any]]) -> None:
    for doc_id, entry in documents.items():
        marker = _also_in(idx, doc_id)
        if marker is not None:
            entry["also_in"] = marker


def _record_collapse(
    idx: Any, collapsed: list[dict[str, Any]], dropped_id: str, kept_id: str
) -> None:
    collapsed.append(
        {
            "doc_id": dropped_id,
            "in_favour_of": kept_id,
            "containment": _containment(idx, dropped_id, kept_id),
        }
    )


def _collapse_hits(idx: Any, index_hits: Any, collapsed: list[dict[str, Any]]) -> list[Any]:
    """Keep the higher-ranked of two editions of one work; every drop lands in `collapsed`.

    A hit whose document has no twin in the result set is never dropped, and further hits of
    a document already kept stay: collapsing is between documents, not between chunks.
    """
    kept: list[Any] = []
    kept_at: dict[str, int] = {}  # doc_id -> position of its first kept hit
    dropped: dict[str, str] = {}  # dropped doc_id -> the document kept instead
    for position, hit in enumerate(index_hits):
        doc_id = _attr(hit, "doc_id")
        if doc_id in dropped:
            continue
        if doc_id in kept_at:
            kept.append(hit)
            continue
        twin_ids = {twin.get("doc_id") for twin in _twins(idx, doc_id)}
        rival = next((other for other in kept_at if other in twin_ids), None)
        if rival is None:
            kept_at[doc_id] = position
            kept.append(hit)
            continue
        if position - kept_at[rival] == 1 and _is_edition_of_record(idx, doc_id):
            # Adjacent ranks are a coin toss between two editions: keep the one of record.
            kept = [item for item in kept if _attr(item, "doc_id") != rival]
            del kept_at[rival]
            _record_collapse(idx, collapsed, rival, doc_id)
            dropped[rival] = doc_id
            kept_at[doc_id] = position
            kept.append(hit)
        else:
            _record_collapse(idx, collapsed, doc_id, rival)
            dropped[doc_id] = rival
    return kept
