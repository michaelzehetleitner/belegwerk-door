"""The `search` and `papers` tools: find passages, identify indexed sources."""

from __future__ import annotations

import re
import time
from typing import Annotated, Any, Literal

from pydantic import Field

from . import settings
from .formatting import (
    _attr,
    _d5_error,
    _elapsed,
    _error,
    _exact_author_match,
    _page_labels,
    _source,
    _text_quality,
    _value,
)
from .index import _get_index, _profile, _serialised
from .pagination import _printed
from .server import _READ_ONLY_CLOSED_CORPUS, _logged, mcp
from .twins import _also_in, _collapse_hits, _mark_twins

type SearchMode = Literal["lexical", "semantic", "hybrid"]
type ResultLimit = Annotated[int, Field(ge=1, le=100)]
type PaperLimit = Annotated[int, Field(ge=1)]
type PaperOffset = Annotated[int, Field(ge=0)]

# Lexical is OR over the terms (BM25 over the matches), and the index is token-exact:
# no stemming, no German compound splitting. A zero-hit lexical search is a wording
# failure far more often than an absence, so the door re-runs it as hybrid by default.
_FALLBACK_HINT = (
    "lexical matched no chunk (the index is token-exact: no stemming, no compound "
    "splitting); these hits come from a hybrid re-run of the same query."
)
_LEXICAL_ZERO_HINT = (
    "lexical is OR over the terms, ranked by BM25 — adding a term widens the result and "
    "never narrows it; the index is token-exact, so try a stem with a trailing *, a "
    "morphological variant, or mode=hybrid"
)
_ALL_TERMS_ZERO_HINT = (
    "all_terms=true requires every term of the query in the SAME chunk, so adding a "
    "term narrows the result and never widens it; the tally beside this shows what each "
    "term matches on its own, and the index is token-exact (Polizei does not match "
    "Polizisten)"
)
_FALLBACK_ZERO_HINT = (
    "lexical matched no chunk and a hybrid re-run of the same query matched nothing "
    "either (the index is token-exact: no stemming, no compound splitting); lexical is "
    "OR over the terms, ranked by BM25 — adding a term widens the result and never "
    "narrows it, so try a stem with a trailing *, a morphological variant, or a wider scope"
)
_FALLBACK_FAILED_HINT = (
    "lexical matched no chunk and the hybrid re-run failed, so nothing has been shown about "
    "absence; retry, or run mode=hybrid yourself before concluding the wording is not there"
)
# features.embeddings = "off" (Contract F): the door offers lexical only, says so on every
# search, runs any requested mode as lexical and never re-runs a zero-hit search as hybrid.
_LEXICAL_ONLY_HINT = (
    "lexical only: this door runs without embeddings, so mode={mode} ran as lexical — "
    "token-exact, OR over the terms, ranked by BM25"
)
_LEXICAL_ONLY_ZERO_HINT = (
    "lexical matched no chunk, and this door runs without embeddings, so no hybrid re-run was "
    "made; the index is token-exact (no stemming, no compound splitting) and lexical is OR over "
    "the terms — try a stem with a trailing *, a morphological variant, or a wider scope before "
    "concluding the wording is not there"
)


# Legal variant (Contract F §F.5): a document's title is its file name and its collection its
# folder; it has no author and no year, so the door lists without those filters.
_LEGAL_PAPERS_HINT = (
    "pass title (part of a file name) or collection (a folder) to list documents; "
    'title="" lists every document'
)
_LEGAL_NO_AUTHOR_YEAR = (
    "documents in this library have no author or year; filter by title (part of the file "
    "name) or collection (the folder)"
)

_PAPERS_PAGE_MAX = 100
_PAPERS_FETCH_ALL = 1_000_000


def _papers_year(year: int | str | None) -> int | tuple[int, int] | None:
    if year is None:
        return None
    if isinstance(year, int) and not isinstance(year, bool):
        return year
    if isinstance(year, str):
        match = re.fullmatch(r"\s*(\d{4})\s*-\s*(\d{4})\s*", year)
        if match is not None:
            first, last = (int(value) for value in match.groups())
            if first <= last:
                return first, last
    raise ValueError("year must be an integer or a range such as '2020-2022'")


def _search_hits(
    idx: Any,
    index_hits: Any,
    *,
    explain: bool,
    document_records: dict[str, Any],
    documents: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    # Legal variant (§F.5): a hit names its document — title (the file name) and folder (the
    # first collection) — so a caller sees where it stands before read or cite. Research hits
    # stay as they were; there the documents block names the source once per document.
    legal = settings.current().variant == "legal"
    hits: list[dict[str, Any]] = []
    for hit in index_hits:
        doc_id = _attr(hit, "doc_id")
        if doc_id not in document_records:
            document_records[doc_id] = idx.document(doc_id)
        document = document_records[doc_id]
        chunk = idx.chunk(doc_id, _attr(hit, "chunk_id"))
        pages = _value(_attr(hit, "pages", []))
        route = _attr(document, "route")
        document_metadata = {
            "title": _attr(hit, "title") or _attr(document, "title"),
            "authors": _value(_attr(document, "authors", [])),
            "year": _attr(document, "year"),
            "item_key": _attr(hit, "item_key") or _attr(document, "item_key"),
            "route": route,
        }
        if (quality := _text_quality(route)) is not None:
            document_metadata["text_quality"] = quality
        documents.setdefault(doc_id, document_metadata)
        item: dict[str, Any] = {"doc_id": doc_id}
        if legal:
            item["title"] = document_metadata["title"]
            item["collection"] = next(iter(_attr(document, "collections") or ()), None)
        item |= {
            "chunk_id": _attr(hit, "chunk_id"),
            "text_start": _attr(chunk, "text_start"),
            "text_end": _attr(chunk, "text_end"),
            "pages": pages,
            "page_labels": _page_labels(pages),
            **_printed(idx, doc_id, pages),
            "heading_path": _value(_attr(hit, "heading_path", [])),
            "snippet": _attr(hit, "snippet"),
            "score": _attr(hit, "score"),
        }
        if explain:
            item["lexical_rank"] = _attr(hit, "lexical_rank")
            item["semantic_rank"] = _attr(hit, "semantic_rank")
        hits.append(item)
    return hits


def _term_tally(
    idx: Any,
    query: str,
    doc_ids: list[str] | None,
    filters: dict[str, Any],
) -> list[dict[str, Any]]:
    """How many chunks each query term matches alone, under this call's scope.

    A lexical search is OR over its terms, so the commonest one can carry the whole
    result set while a rare term matches nothing — and the reader cannot tell which
    without opening every hit. A search for "Ichstärke Ich-Stärke Ichkraft" returned
    ten hits holding none of the three. Ruled always-on 2026-08-26 (operator): the
    tally also separates a term matching two chunks from one matching twenty thousand,
    which a zero-only report would hide.

    Emitted in every mode — a semantic result set is exactly where a caller cannot see
    whether the word is in the corpus at all. Returns `[]` rather than failing the
    search if the engine predates the call.
    """

    counter = getattr(idx, "term_counts", None)
    if counter is None:
        return []
    # per_doc caps hits per document and all_terms changes how the terms combine;
    # neither is a scope, and term_counts takes neither. Passing them through made the
    # tally raise TypeError and return [] for exactly the searches that need it most
    # (2026-08-29).
    scope = {
        key: value for key, value in filters.items() if key not in {"per_doc", "all_terms", "also"}
    }
    try:
        return [
            {"term": count.term, "chunks": count.chunks}
            for count in counter(query, doc_ids=doc_ids, **scope)
        ]
    except (LookupError, OSError, RuntimeError, TypeError, ValueError):
        return []


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("search")
@_serialised
def search(
    query: str,
    mode: SearchMode = "hybrid",
    limit: ResultLimit = 10,
    doc_ids: list[str] | None = None,
    collection: str | None = None,
    section: str | None = None,
    roles: list[str] | None = None,
    per_doc: int | None = None,
    explain: bool = False,
    fallback: bool = True,
    all_terms: bool = False,
    collapse_twins: bool = True,
    also: list[str] | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Locate candidate passages. For a known paper, use document-scoped lexical exact wording and a small limit; hybrid or unscoped only when source or wording is unknown. Lexical ORs terms unless all_terms; terms counts each (0=absent); zero lexical hits re-run as hybrid, marked fallback=hybrid. per_doc is for multi-document discovery, not one-paper verification. Bibliography only when roles includes it. pages are 0-based PDF indexes; page_labels are 1-based PDF positions, NOT printed pages; printed_pages are printed folios or null. A work held twice: lower-ranked edition into collapsed, survivor carries also_in; collapse_twins=false keeps both. also: the query in the other language, semantic leg only; each phrasing ranks alone, a chunk stands by its best rank."""
    started = time.perf_counter()
    try:
        if not query.strip():
            raise ValueError("query must not be empty")
        if mode not in {"lexical", "semantic", "hybrid"}:
            raise ValueError("mode must be lexical, semantic, or hybrid")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        requested_mode = mode
        lexical_only = settings.current().embeddings == "off"
        if lexical_only:
            mode = "lexical"
        idx = _get_index()
        document_records: dict[str, Any] = {}
        documents: dict[str, dict[str, Any]] = {}
        # Forward the D5 filters only when given, so plain searches keep working on a
        # pre-D5 search API (regression seen 2026-08-21: every search failed as "predates D5").
        filters: dict[str, Any] = {}
        if collection is not None:
            filters["collection"] = collection
        if section is not None:
            filters["section"] = section
        if roles is not None:
            filters["roles"] = tuple(roles)
        if per_doc is not None:
            filters["per_doc"] = per_doc
        # The tally shows a term that matched nothing; this is what a caller does about
        # it. Forwarded only when asked, so the pre-D5 TypeError path below still reads
        # a plain search as plain (ruled 2026-08-29, operator).
        if all_terms:
            filters["all_terms"] = True
        # Further phrasings for the semantic leg (2026-09-17): forwarded only when given,
        # so a search API without them still answers a plain search.
        phrasings = [text for text in (also or []) if text.strip()]
        if phrasings and not lexical_only:  # `also` feeds the semantic leg only
            filters["also"] = phrasings
        try:
            index_hits = idx.search(query, mode=mode, limit=limit, doc_ids=doc_ids, **filters)
        except TypeError:
            if not filters:
                raise
            return _d5_error(started)
        collapsed: list[dict[str, Any]] = []
        if collapse_twins:
            index_hits = _collapse_hits(idx, index_hits, collapsed)
        hits = _search_hits(
            idx,
            index_hits,
            explain=explain,
            document_records=document_records,
            documents=documents,
        )
        meta: dict[str, Any] = {"mode": mode, "profile": _profile(idx)}
        response: dict[str, Any] = {"hits": hits, "documents": documents, "meta": meta}
        response["terms"] = _term_tally(idx, query, doc_ids, filters)
        if lexical_only:
            meta["search"] = "lexical only"
            if requested_mode != mode:
                meta["requested_mode"] = requested_mode
                response["hint"] = _LEXICAL_ONLY_HINT.format(mode=requested_mode)
        if mode == "lexical" and not hits:
            if lexical_only and not all_terms:
                response["hint"] = _LEXICAL_ONLY_ZERO_HINT
            elif not fallback or lexical_only:
                # The OR hint is the opposite of the truth under all_terms, where
                # each further term can only narrow the result (2026-08-29).
                response["hint"] = _ALL_TERMS_ZERO_HINT if all_terms else _LEXICAL_ZERO_HINT
            else:
                # Same query, same limit, same scope and filters — only the mode changes.
                fallback_started = time.perf_counter()
                try:
                    fallback_hits = idx.search(
                        query, mode="hybrid", limit=limit, doc_ids=doc_ids, **filters
                    )
                    if collapse_twins:
                        fallback_hits = _collapse_hits(idx, fallback_hits, collapsed)
                    hits.extend(
                        _search_hits(
                            idx,
                            fallback_hits,
                            explain=explain,
                            document_records=document_records,
                            documents=documents,
                        )
                    )
                except (LookupError, OSError, RuntimeError, TypeError, ValueError) as exc:
                    # A failing semantic leg must not swallow the (empty) lexical answer — but
                    # it must never look like "no fallback was attempted" either: a zero result
                    # would otherwise be read as absence (seen live 2026-08-24).
                    response["fallback"] = "hybrid-failed"
                    response["hint"] = _FALLBACK_FAILED_HINT
                    meta["lexical_hits"] = 0
                    meta["fallback_error"] = str(exc)[:200]
                    meta["fallback_latency_ms"] = _elapsed(fallback_started)
                else:
                    response["fallback"] = "hybrid"
                    response["hint"] = _FALLBACK_HINT if hits else _FALLBACK_ZERO_HINT
                    meta["lexical_hits"] = 0
                    meta["fallback_latency_ms"] = _elapsed(fallback_started)
        # also_in is always shown: a caller who asked to see both editions still needs to know
        # they are twins (operator, 2026-08-24). Only the collapsing is switchable.
        _mark_twins(idx, documents)
        if collapsed:
            response["collapsed"] = collapsed
        meta["latency_ms"] = _elapsed(started)
        return response
    except (FileNotFoundError, LookupError, OSError, RuntimeError, ValueError) as exc:
        return _error(started, str(exc))


@mcp.tool(annotations=_READ_ONLY_CLOSED_CORPUS)
@_logged("papers")
@_serialised
def papers(
    author: str | None = None,
    title: str | None = None,
    year: int | str | None = None,
    collection: str | None = None,
    doc_ids: list[str] | None = None,
    limit: PaperLimit = 50,
    offset: PaperOffset = 0,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Identify indexed sources. Author filters prefer exact last-name matches before a
    case-insensitive substring fallback; doc_ids support source-freshness checks. total is
    the full match count but at most 100 papers return per call — while truncated is true
    the enumeration is incomplete; repeat with offset to page through the rest."""
    started = time.perf_counter()
    try:
        if limit < 1:
            raise ValueError("limit must be positive")
        if offset < 0:
            raise ValueError("offset must not be negative")
        limit_clamped = limit > _PAPERS_PAGE_MAX
        legal = settings.current().variant == "legal"
        if legal and (author is not None or year is not None):
            raise ValueError(_LEGAL_NO_AUTHOR_YEAR)
        parsed_year = _papers_year(year)
        idx = _get_index()
        filters_given = any(
            value is not None for value in (author, title, year, collection, doc_ids)
        )
        if not filters_given:
            collections = getattr(idx, "collections", None)
            if not callable(collections):
                return _d5_error(started)
            try:
                return {
                    "collections": [
                        {"name": name, "papers": count} for name, count in collections()
                    ],
                    "hint": _LEGAL_PAPERS_HINT
                    if legal
                    else "pass author/title/year/collection to list papers",
                    "meta": {"latency_ms": _elapsed(started)},
                }
            except TypeError:
                return _d5_error(started)
        index_papers = getattr(idx, "papers", None)
        if not callable(index_papers):
            return _d5_error(started)
        try:
            # Fetch the full match set: a capped fetch made total the size of the
            # title-sorted slice and let the exact-author refinement drop papers past
            # the cut (silent-truncation regression seen 2026-08-24).
            documents = list(
                index_papers(
                    author=author,
                    title=title,
                    year=parsed_year,
                    collection=collection,
                    doc_ids=doc_ids,
                    limit=_PAPERS_FETCH_ALL,
                )
            )
        except TypeError:
            return _d5_error(started)
        author_match: str | None = None
        if author is not None:
            exact_documents = [
                document for document in documents if _exact_author_match(document, author)
            ]
            if exact_documents:
                documents = exact_documents
            else:
                author_match = "substring"
        total = len(documents)
        page = documents[offset : offset + min(limit, _PAPERS_PAGE_MAX)]
        response: dict[str, Any] = {
            "papers": [
                {
                    "doc_id": _attr(document, "doc_id"),
                    "item_key": _attr(document, "item_key"),
                    "title": _attr(document, "title"),
                    "authors": _value(_attr(document, "authors", [])),
                    "year": _attr(document, "year"),
                    "venue": _attr(document, "venue"),
                    "collections": _value(_attr(document, "collections", [])),
                    "chunk_count": _attr(document, "chunk_count"),
                    "route": _attr(document, "route"),
                    "source": _source(document),
                    **(
                        {"text_quality": _text_quality(_attr(document, "route"))}
                        if _text_quality(_attr(document, "route")) is not None
                        else {}
                    ),
                }
                for document in page
            ],
            "total": total,
            "returned": len(page),
            "truncated": offset + len(page) < total,
            "meta": {"latency_ms": _elapsed(started), "profile": _profile(idx)},
        }
        # An inventory shows what the library holds, so twins are marked here, never collapsed.
        for paper in response["papers"]:
            marker = _also_in(idx, paper["doc_id"])
            if marker is not None:
                paper["also_in"] = marker
        if response["truncated"]:
            response["hint"] = (
                f"showing matches {offset + 1}–{offset + len(page)} of {total} — "
                f"repeat with offset={offset + len(page)} for the rest"
            )
        if limit_clamped:
            response["limit_clamped"] = True
        if author_match is not None:
            response["author_match"] = author_match
        return response
    except (FileNotFoundError, LookupError, OSError, RuntimeError, ValueError) as exc:
        return _error(started, str(exc))
