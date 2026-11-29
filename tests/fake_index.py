"""In-memory implementation of the CONTRACT-B §B.7 search API.

Every paper, author, title and quotation here is invented.

The fake intentionally mirrors only the public objects and methods the door may use.
It neither imports nor emulates private ``belegwerk_search`` implementation details.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class Hit:
    doc_id: str
    chunk_id: str
    score: float
    rank: int
    lexical_rank: int | None
    semantic_rank: int | None
    snippet: str
    pages: list[int]
    heading_path: list[str]
    item_key: str | None
    title: str | None


@dataclass(frozen=True, slots=True)
class Chunk:
    text: str
    text_start: int
    text_end: int
    role: str
    pages: list[int]
    heading_path: list[str]


@dataclass(frozen=True, slots=True)
class Document:
    doc_id: str
    item_key: str | None
    title: str | None
    authors: list[str] | None
    year: int | None
    route: str
    state: str
    text_len: int
    page_count: int
    source_pdf: Path | None
    source_pdf_sha256: str | None
    recipe_version: str
    collections: list[str]
    venue: str | None
    doi: str | None
    chunk_count: int


@dataclass(frozen=True, slots=True)
class Locator:
    text_start: int
    text_end: int
    pages: list[int]
    exact: bool


@dataclass(frozen=True, slots=True)
class Geometry:
    pages: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Status:
    profile: str
    documents: int
    chunks: int
    vectors: int
    bytes: int


@dataclass(frozen=True, slots=True)
class TableInfo:
    index: int
    label: str | None
    caption: str | None
    page_index: int
    page_label: str
    bbox: list[float]
    rows: int
    columns: int
    cells: int
    header_quality: str


@dataclass(frozen=True, slots=True)
class Section:
    index: int
    heading_path: list[str]
    text_start: int
    text_end: int
    pages: list[int]
    chunk_count: int


@dataclass(frozen=True, slots=True)
class Cell:
    row: int
    column: int
    row_header: str
    column_header: str
    value: str
    bbox: list[float]
    page_index: int


@dataclass(frozen=True, slots=True)
class Table:
    index: int
    label: str | None
    caption: str | None
    page_index: int
    page_label: str
    bbox: list[float]
    rows: int
    columns: int
    cells: list[Cell]
    header_quality: str
    row_headers: list[str]
    column_headers: list[str]


@dataclass(frozen=True, slots=True)
class PrintedPage:
    page_index: int
    printed_page: str
    source: str
    basis: str


@dataclass(frozen=True, slots=True)
class Pagination:
    fit: tuple[int, int]
    support: int
    kind: str
    prefix: str | None
    pages: dict[int, PrintedPage]


@dataclass(frozen=True, slots=True)
class Twin:
    doc_id: str
    title: str | None
    year: int | None
    doi: str | None
    collections: list[str]
    text_len: int
    containment: float
    edition_of_record: bool


@dataclass(frozen=True, slots=True)
class _Paper:
    document: Document
    text: str
    chunks: dict[str, Chunk]
    bibliography: list[dict[str, Any]]


def _chunk(
    text: str,
    phrase: str,
    *,
    pages: list[int],
    heading_path: list[str],
    role: str = "body",
) -> Chunk:
    start = text.index(phrase)
    return Chunk(
        text=phrase,
        text_start=start,
        text_end=start + len(phrase),
        role=role,
        pages=pages,
        heading_path=heading_path,
    )


def _papers() -> dict[str, _Paper]:
    alpha_text = (
        "Abstract\n\nCollective attention rises quickly online.\n\n"
        "Methods\n\nWe measured sharing across three networks.\n\n"
        "Results\n\nAttention decays after novelty fades.\n\n"
        "References\n\nChandra (2019). Network novelty."
    )
    alpha_chunks = {
        "alpha-abstract": _chunk(
            alpha_text,
            "Collective attention rises quickly online.",
            pages=[0],
            heading_path=["Abstract"],
        ),
        "alpha-methods": _chunk(
            alpha_text,
            "We measured sharing across three networks.",
            pages=[0],
            heading_path=["Methods"],
        ),
        "alpha-results": _chunk(
            alpha_text,
            "Attention decays after novelty fades.",
            pages=[1],
            heading_path=["Results"],
        ),
        "alpha-bibliography": _chunk(
            alpha_text,
            "Chandra (2019). Network novelty.",
            pages=[1],
            heading_path=["References"],
            role="bibliography",
        ),
    }
    beta_text = (
        "Summary\n\nDeliberation improves when evidence is shared.\n\n"
        "Discussion\n\nCrème brûlée evidence   survives irregular spacing."
    )
    beta_chunks = {
        "beta-summary": _chunk(
            beta_text,
            "Deliberation improves when evidence is shared.",
            pages=[0],
            heading_path=["Summary"],
        ),
        "beta-discussion": _chunk(
            beta_text,
            "Crème brûlée evidence   survives irregular spacing.",
            pages=[2],
            heading_path=["Discussion"],
        ),
    }
    gamma_text = (
        "Note\n\nAn unpaginated archival fragment has no page map.\n\n"
        "Repeated range.\n\nBridge.\n\nRepeated range.\n\n"
        "Lead sentence. OMITTED INTERLUDE Tail sentence."
    )
    first_repeated = gamma_text.index("Repeated range.")
    second_repeated = gamma_text.index("Repeated range.", first_repeated + 1)
    multirange_start = gamma_text.index("Lead sentence.")
    multirange_end = gamma_text.index("Tail sentence.") + len("Tail sentence.")
    gamma_chunks = {
        "gamma-note": _chunk(
            gamma_text,
            "An unpaginated archival fragment has no page map.",
            pages=[],
            heading_path=["Note"],
        ),
        "gamma-repeat-one": Chunk(
            text="Repeated range.",
            text_start=first_repeated,
            text_end=first_repeated + len("Repeated range."),
            role="body",
            pages=[0],
            heading_path=["Note", "Repeated material"],
        ),
        "gamma-repeat-two": Chunk(
            text="Repeated range.",
            text_start=second_repeated,
            text_end=second_repeated + len("Repeated range."),
            role="body",
            pages=[3],
            heading_path=["Note", "Repeated material"],
        ),
        "gamma-multirange": Chunk(
            text="Lead sentence.\n\nTail sentence.",
            text_start=multirange_start,
            text_end=multirange_end,
            role="body",
            pages=[4],
            heading_path=["Note", "Multi-range material"],
        ),
    }

    def document(
        doc_id: str,
        text: str,
        *,
        item_key: str | None,
        title: str | None,
        authors: list[str] | None,
        year: int | None,
        route: str,
        page_count: int,
        source_pdf_sha256: str | None,
        recipe_version: str,
        collections: list[str],
        venue: str | None,
        chunk_count: int,
    ) -> Document:
        return Document(
            doc_id=doc_id,
            item_key=item_key,
            title=title,
            authors=authors,
            year=year,
            route=route,
            state="indexed",
            text_len=len(text),
            page_count=page_count,
            source_pdf=None,
            source_pdf_sha256=source_pdf_sha256,
            recipe_version=recipe_version,
            collections=collections,
            venue=venue,
            doi=None,
            chunk_count=chunk_count,
        )

    return {
        "doc-alpha": _Paper(
            document=document(
                "doc-alpha",
                alpha_text,
                item_key="ALPHA1",
                title="Collective Attention Online",
                authors=["Ada Müller", "Ben Rossi"],
                year=2021,
                route="native",
                page_count=2,
                source_pdf_sha256="sha-alpha",
                recipe_version="fake-recipe-v1",
                collections=["Digital Society", "Networks"],
                venue="Journal of Digital Society",
                chunk_count=len(alpha_chunks),
            ),
            text=alpha_text,
            chunks=alpha_chunks,
            bibliography=[
                {
                    "entry_id": "alpha-ref-1",
                    "authors": ["Chandra"],
                    "year": 2019,
                    "title": "Network novelty",
                }
            ],
        ),
        "doc-beta": _Paper(
            document=document(
                "doc-beta",
                beta_text,
                item_key="BETA2",
                title="Evidence in Deliberation",
                authors=["Cora Dupont"],
                year=2020,
                route="ocr",
                page_count=3,
                source_pdf_sha256="sha-beta",
                recipe_version="fake-recipe-v1",
                collections=["Deliberation"],
                venue="Deliberation Quarterly",
                chunk_count=len(beta_chunks),
            ),
            text=beta_text,
            chunks=beta_chunks,
            bibliography=[],
        ),
        "doc-gamma": _Paper(
            document=document(
                "doc-gamma",
                gamma_text,
                item_key=None,
                title="Archival Fragment",
                authors=None,
                year=None,
                route="native",
                page_count=5,
                source_pdf_sha256="sha-gamma",
                recipe_version="fake-recipe-v1",
                collections=["Archive"],
                venue=None,
                chunk_count=len(gamma_chunks),
            ),
            text=gamma_text,
            chunks=gamma_chunks,
            bibliography=[],
        ),
    }


_EDITION_A_TEXT = (
    "Kapitel 18\n\nMessung und Wiederholung prüfen das Lernprojekt; Wiederholung bestätigt den Befund.\n\n"
    "Kapitel 17\n\nDer Aufgabenplan nennt die Schritte des Lernprojekts."
)
_EDITION_B_TEXT = (
    "Kapitel 18\n\nMessung und Wiederholung prüfen den Ablauf des Lernprojekts.\n\n"
    "Kapitel 17\n\nDer Aufgabenplan nennt die Schritte des Lernprojekts."
)
_DELTA_TEXT = "Notiz\n\nWiederholung im Testkollektiv klärt die Messfrage."


def _edition(
    doc_id: str, text: str, *, year: int, doi: str | None, collections: list[str]
) -> Document:
    return Document(
        doc_id=doc_id,
        item_key=doc_id.upper(),
        title="Kapitel 18: Messung und Wiederholung",
        authors=["Alex Example"],
        year=year,
        route="native",
        state="indexed",
        text_len=len(text),
        page_count=2,
        source_pdf=None,
        source_pdf_sha256=f"sha-{doc_id}",
        recipe_version="fake-recipe-v1",
        collections=collections,
        venue=None,
        doi=doi,
        chunk_count=2,
    )


def _twin_papers() -> dict[str, _Paper]:
    """Two editions of one chapter plus an untwinned document that ranks between them."""
    editions = {}
    for doc_id, text in (("doc-edition-a", _EDITION_A_TEXT), ("doc-edition-b", _EDITION_B_TEXT)):
        editions[doc_id] = {
            f"{doc_id}-scham": _chunk(
                text,
                text.split("\n\n")[1],
                pages=[0],
                heading_path=["Kapitel 18: Messung und Wiederholung"],
            ),
            f"{doc_id}-wert": _chunk(
                text,
                "Der Aufgabenplan nennt die Schritte des Lernprojekts.",
                pages=[1],
                heading_path=["Kapitel 17: Der Aufgabenplan"],
            ),
        }
    delta_document = Document(
        doc_id="doc-delta",
        item_key="DELTA4",
        title="Testkollektive Wiederholung",
        authors=["Eva Lang"],
        year=2015,
        route="native",
        state="indexed",
        text_len=len(_DELTA_TEXT),
        page_count=1,
        source_pdf=None,
        source_pdf_sha256="sha-delta",
        recipe_version="fake-recipe-v1",
        collections=["Archive"],
        venue=None,
        doi=None,
        chunk_count=1,
    )
    return {
        "doc-delta": _Paper(
            document=delta_document,
            text=_DELTA_TEXT,
            chunks={
                "doc-delta-note": _chunk(
                    _DELTA_TEXT,
                    "Wiederholung im Testkollektiv klärt die Messfrage.",
                    pages=[0],
                    heading_path=["Notiz"],
                )
            },
            bibliography=[],
        ),
        "doc-edition-a": _Paper(
            document=_edition(
                "doc-edition-a",
                _EDITION_A_TEXT,
                year=2012,
                doi=None,
                collections=["chapters_03-22"],
            ),
            text=_EDITION_A_TEXT,
            chunks=editions["doc-edition-a"],
            bibliography=[],
        ),
        "doc-edition-b": _Paper(
            document=_edition(
                "doc-edition-b",
                _EDITION_B_TEXT,
                year=2020,
                doi="10.1000/moral-18",
                collections=["moral_2020_chapters_all"],
            ),
            text=_EDITION_B_TEXT,
            chunks=editions["doc-edition-b"],
            bibliography=[],
        ),
    }


def _normalised_with_positions(value: str) -> tuple[str, list[int]]:
    normalised: list[str] = []
    positions: list[int] = []
    whitespace_pending: int | None = None
    for position, character in enumerate(value):
        decomposed = unicodedata.normalize("NFKD", character)
        plain = "".join(char for char in decomposed if not unicodedata.combining(char))
        for char in plain:
            if char.isspace():
                if normalised:
                    whitespace_pending = position
                continue
            if whitespace_pending is not None:
                normalised.append(" ")
                positions.append(whitespace_pending)
                whitespace_pending = None
            normalised.append(char)
            positions.append(position)
    return "".join(normalised), positions


_STEM_CHARS = 5


def _term_score(term: str, folded: str, words: set[str], *, relaxed: bool) -> float | None:
    """Score one query term against a chunk; None when the term does not match at all.

    The lexical leg is token-exact, as the real index is. Only the semantic leg (used by
    ``semantic`` and as the second leg of ``hybrid``) reaches a morphological variant —
    modelled here as a shared word stem, which is what "Konformität" vs
    "Konformitätsdruck" costs a caller in practice.
    """
    if (count := folded.count(term)) > 0:
        return float(count)
    if relaxed and len(term) >= _STEM_CHARS and " " not in term:
        stem = term[:_STEM_CHARS]
        if any(word.startswith(stem) for word in words):
            return 0.5
    return None


# The tables of the fake corpus: doc_id -> (PDF page index, caption). doc-alpha's table
# sits on PDF page 1, which the paginated fixture's high-confidence band prints as 1429;
# doc-beta's sits on PDF page 2, OUTSIDE its band, so no printed folio is recoverable for
# it and the door must report null rather than the position (§B.7 V5/V6).
_TABLE_PAGES: dict[str, tuple[int, str]] = {
    "doc-alpha": (1, "Attention by network"),
    "doc-beta": (2, "Evidence by year"),
}


class FakeIndex:
    """Small deterministic index implementing every method in §B.7."""

    profile = "fake-contract-v1"

    def __init__(self) -> None:
        self._paper_records = _papers()
        self.calls = {
            name: 0
            for name in (
                "search",
                "chunk",
                "document",
                "text",
                "find_quote",
                "bibliography",
                "papers",
                "collections",
                "locate",
                "status",
                "tables",
                "table",
                "sections",
                "render",
                "twins",
                "pagination",
            )
        }
        self.last_search_kwargs: dict[str, Any] | None = None

    def search(
        self,
        query: str,
        *,
        mode: str = "hybrid",
        limit: int = 20,
        doc_ids: list[str] | None = None,
        item_keys: list[str] | None = None,
        collection: str | None = None,
        section: str | None = None,
        roles: tuple[str, ...] | None = None,
        per_doc: int | None = None,
        also: list[str] | None = None,
    ) -> list[Hit]:
        self.calls["search"] += 1
        self.last_search_kwargs = {
            "mode": mode,
            "limit": limit,
            "doc_ids": doc_ids,
            "item_keys": item_keys,
            "collection": collection,
            "section": section,
            "roles": roles,
            "per_doc": per_doc,
        }
        if also is not None:
            self.last_search_kwargs["also"] = also
        return self._search(
            query,
            mode=mode,
            limit=limit,
            doc_ids=doc_ids,
            item_keys=item_keys,
            collection=collection,
            section=section,
            roles=roles,
            per_doc=per_doc,
        )

    def _search(
        self,
        query: str,
        *,
        mode: str,
        limit: int,
        doc_ids: list[str] | None,
        item_keys: list[str] | None,
        collection: str | None,
        section: str | None,
        roles: tuple[str, ...] | None,
        per_doc: int | None,
    ) -> list[Hit]:
        if mode not in {"lexical", "semantic", "hybrid"}:
            raise ValueError(f"unsupported search mode: {mode}")
        if limit < 0:
            raise ValueError("limit must be non-negative")
        terms = [
            phrase or word for phrase, word in re.findall(r'"([^"]+)"|(\w+)', query.casefold())
        ]
        allowed_docs = set(doc_ids) if doc_ids is not None else None
        allowed_items = set(item_keys) if item_keys is not None else None
        allowed_roles = (
            set(roles)
            if roles is not None
            else {
                "body",
                "table",
                "figure",
                "formula",
                "footnote",
                "caption",
            }
        )
        candidates: list[tuple[float, str, str, Chunk, Document]] = []
        for doc_id, paper in self._paper_records.items():
            document = paper.document
            if allowed_docs is not None and doc_id not in allowed_docs:
                continue
            if allowed_items is not None and document.item_key not in allowed_items:
                continue
            if collection is not None and not any(
                collection.casefold() in name.casefold() for name in document.collections
            ):
                continue
            for chunk_id, chunk in paper.chunks.items():
                if chunk.role not in allowed_roles or not self._matches_section(chunk, section):
                    continue
                folded = chunk.text.casefold()
                words = set(re.findall(r"\w+", folded))
                relaxed = mode in {"semantic", "hybrid"}
                scores = [_term_score(term, folded, words, relaxed=relaxed) for term in terms]
                if terms and all(score is not None for score in scores):
                    total = float(sum(score for score in scores if score is not None))
                    candidates.append((total, doc_id, chunk_id, chunk, document))
        candidates.sort(key=lambda row: (-row[0], row[1], row[2]))
        if per_doc is not None:
            limited: list[tuple[float, str, str, Chunk, Document]] = []
            counts: dict[str, int] = {}
            for row in candidates:
                doc_id = row[1]
                if counts.get(doc_id, 0) >= per_doc:
                    continue
                counts[doc_id] = counts.get(doc_id, 0) + 1
                limited.append(row)
            candidates = limited
        hits: list[Hit] = []
        for rank, (score, doc_id, chunk_id, chunk, document) in enumerate(
            candidates[:limit], start=1
        ):
            hits.append(
                Hit(
                    doc_id=doc_id,
                    chunk_id=chunk_id,
                    score=score,
                    rank=rank,
                    lexical_rank=rank if mode in {"lexical", "hybrid"} else None,
                    semantic_rank=rank if mode in {"semantic", "hybrid"} else None,
                    snippet=chunk.text,
                    pages=list(chunk.pages),
                    heading_path=list(chunk.heading_path),
                    item_key=document.item_key,
                    title=document.title,
                )
            )
        return hits

    def papers(
        self,
        *,
        author: str | None = None,
        title: str | None = None,
        year: int | tuple[int, int] | None = None,
        collection: str | None = None,
        doc_ids: list[str] | None = None,
        limit: int = 50,
    ) -> list[Document]:
        self.calls["papers"] += 1
        if all(value is None for value in (author, title, year, collection, doc_ids)):
            raise ValueError("at least one filter is required")
        allowed_docs = set(doc_ids) if doc_ids is not None else None
        results = []
        for doc_id, paper in self._paper_records.items():
            document = paper.document
            if allowed_docs is not None and doc_id not in allowed_docs:
                continue
            if author is not None and not any(
                author.casefold() in name.casefold() for name in document.authors or []
            ):
                continue
            if title is not None and title.casefold() not in (document.title or "").casefold():
                continue
            if isinstance(year, int) and document.year != year:
                continue
            if isinstance(year, tuple) and (
                document.year is None or not year[0] <= document.year <= year[1]
            ):
                continue
            if collection is not None and not any(
                collection.casefold() in name.casefold() for name in document.collections
            ):
                continue
            results.append(document)
        return results[:limit]

    def twins(self, doc_id: str) -> list[Twin]:
        self.calls["twins"] += 1
        if doc_id not in self._paper_records:
            raise KeyError(doc_id)
        return []

    def collections(self) -> list[tuple[str, int]]:
        self.calls["collections"] += 1
        counts: dict[str, int] = {}
        for paper in self._paper_records.values():
            for collection in paper.document.collections:
                counts[collection] = counts.get(collection, 0) + 1
        return sorted(counts.items())

    def tables(self, doc_id: str) -> list[TableInfo]:
        self.calls["tables"] += 1
        if doc_id not in _TABLE_PAGES:
            return []
        page_index, caption = _TABLE_PAGES[doc_id]
        return [
            TableInfo(
                0,
                "1",
                caption,
                page_index,
                str(page_index + 1),
                [10.0, 20.0, 110.0, 120.0],
                2,
                2,
                4,
                "marked",
            )
        ]

    def sections(self, doc_id: str) -> list[Section]:
        self.calls["sections"] += 1
        paper = self._paper_records[doc_id]
        chunks = sorted(paper.chunks.values(), key=lambda chunk: chunk.text_start)
        sections: list[Section] = []
        for index, chunk in enumerate(chunks):
            heading = chunk.heading_path
            section_start = paper.text.rfind("\n\n", 0, chunk.text_start - 2) + 2
            next_start = (
                paper.text.rfind("\n\n", 0, chunks[index + 1].text_start - 2) + 2
                if index + 1 < len(chunks)
                else len(paper.text)
            )
            sections.append(
                Section(index, list(heading), section_start, next_start, list(chunk.pages), 1)
            )
        return sections

    def table(self, doc_id: str, index: int) -> Table:
        self.calls["table"] += 1
        if doc_id not in _TABLE_PAGES or index != 0:
            raise IndexError(index)
        page_index, caption = _TABLE_PAGES[doc_id]
        cells = [
            Cell(0, 0, "SDO", "Dom", ".34", [10.0, 20.0, 50.0, 40.0], page_index),
            Cell(0, 1, "SDO", "Age", ".52", [50.0, 20.0, 90.0, 40.0], page_index),
            Cell(1, 0, "Other", "Dom", ".21", [10.0, 40.0, 50.0, 60.0], page_index),
            Cell(1, 1, "Power", "Age", "\x00 .12 †", [50.0, 40.0, 90.0, 60.0], page_index),
        ]
        return Table(
            0,
            "1",
            caption,
            page_index,
            str(page_index + 1),
            [10.0, 20.0, 110.0, 120.0],
            2,
            2,
            cells,
            "marked",
            ["SDO", "Other"],
            ["Dom", "Age"],
        )

    @staticmethod
    def _matches_section(chunk: Chunk, section: str | None) -> bool:
        if section is None:
            return True
        synonyms = {
            "method": {"method", "methods", "materials and methods", "methode", "methoden"},
            "introduction": {"introduction", "einleitung"},
        }
        allowed = synonyms.get(section.casefold(), {section.casefold()})
        heading = " / ".join(chunk.heading_path).casefold()
        return any(value in heading for value in allowed)

    def chunk(self, doc_id: str, chunk_id: str) -> Chunk:
        self.calls["chunk"] += 1
        return self._paper_records[doc_id].chunks[chunk_id]

    def document(self, doc_id: str) -> Document:
        self.calls["document"] += 1
        return self._paper_records[doc_id].document

    def text(self, doc_id: str, start: int, end: int) -> str:
        self.calls["text"] += 1
        paper = self._paper_records[doc_id]
        if not 0 <= start <= end <= len(paper.text):
            raise ValueError(f"invalid text range [{start}, {end})")
        return paper.text[start:end]

    def find_quote(self, doc_id: str, quote: str) -> list[Locator]:
        self.calls["find_quote"] += 1
        paper = self._paper_records[doc_id]
        locators: list[Locator] = []
        search_from = 0
        while quote and (start := paper.text.find(quote, search_from)) >= 0:
            end = start + len(quote)
            locators.append(Locator(start, end, self._pages_for_range(paper, start, end), True))
            search_from = end
        if locators or not quote:
            return locators

        normalised_text, positions = _normalised_with_positions(paper.text)
        normalised_quote, _ = _normalised_with_positions(quote)
        if not normalised_quote:
            return []
        normalised_start = normalised_text.find(normalised_quote)
        if normalised_start < 0:
            return []
        start = positions[normalised_start]
        end = positions[normalised_start + len(normalised_quote) - 1] + 1
        return [Locator(start, end, self._pages_for_range(paper, start, end), False)]

    def bibliography(self, doc_id: str) -> list[dict[str, Any]]:
        self.calls["bibliography"] += 1
        return list(self._paper_records[doc_id].bibliography)

    def locate(self, doc_id: str, start: int, end: int) -> Geometry:
        self.calls["locate"] += 1
        pages = self._pages_for_range(self._paper_records[doc_id], start, end)
        return Geometry(
            pages=[
                {
                    "page_index": page,
                    "rects": [],
                }
                for page in pages
            ]
        )

    def render(
        self,
        doc_id: str,
        page_index: int,
        rects: list[list[float]] | None = None,
        *,
        dpi: int = 150,
        crop: str = "region",
        margin_pt: float = 36.0,
    ) -> dict[str, Any]:
        self.calls["render"] += 1
        del doc_id, rects, dpi, crop, margin_pt
        png = (
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + (320).to_bytes(4, "big") + (240).to_bytes(4, "big")
        )
        return {
            "png": png,
            "page_index": page_index,
            "page_label": str(page_index + 1),
            "width_px": 320,
            "height_px": 240,
            "clip": [0.0, 0.0, 100.0, 100.0],
            "pdf_sha256": "fake-pdf-sha",
        }

    def status(self) -> Status:
        self.calls["status"] += 1
        chunks = sum(len(paper.chunks) for paper in self._paper_records.values())
        bytes_ = sum(len(paper.text.encode()) for paper in self._paper_records.values())
        return Status(self.profile, len(self._paper_records), chunks, chunks, bytes_)

    @staticmethod
    def _pages_for_range(paper: _Paper, start: int, end: int) -> list[int]:
        pages = {
            page
            for chunk in paper.chunks.values()
            if chunk.text_start < end and chunk.text_end > start
            for page in chunk.pages
        }
        return sorted(pages)


class TwinFakeIndex(FakeIndex):
    """The library holding one chapter twice: doc-edition-a (2012) and doc-edition-b (2020)."""

    def __init__(self) -> None:
        super().__init__()
        self._paper_records.update(_twin_papers())

    def twins(self, doc_id: str) -> list[Twin]:
        self.calls["twins"] += 1
        if doc_id not in self._paper_records:
            raise KeyError(doc_id)
        pairs = {"doc-edition-a": ("doc-edition-b", 0.86), "doc-edition-b": ("doc-edition-a", 0.79)}
        if doc_id not in pairs:
            return []
        twin_id, containment = pairs[doc_id]
        twin = self._paper_records[twin_id].document
        return [
            Twin(
                doc_id=twin.doc_id,
                title=twin.title,
                year=twin.year,
                doi=twin.doi,
                collections=list(twin.collections),
                text_len=twin.text_len,
                containment=containment,
                # doc-edition-b carries the DOI, so it is the edition of record.
                edition_of_record=twin.doi is not None,
            )
        ]


# The HIGH-CONFIDENCE band of §B.7 V5, per document: the fit, its kind, and the pages whose
# own furniture confirmed it. doc-alpha is a journal offprint printing 1428-1429; doc-beta
# prints a supplement folio on its first page and nothing recoverable on the rest; doc-gamma
# (an archival fragment) has no band at all.
_PRINTED_BANDS: dict[str, tuple[tuple[int, int], str, str | None, dict[int, str]]] = {
    "doc-alpha": ((1, 1428), "arabic", None, {0: "1428", 1: "1429"}),
    "doc-beta": ((1, 174), "prefixed", "S", {0: "S174"}),
}


class PaginatedFakeIndex(FakeIndex):
    """A search build carrying the §B.7 V5 pagination() extension."""

    def pagination(self, doc_id: str) -> Pagination:
        self.calls["pagination"] += 1
        if doc_id not in self._paper_records:
            raise KeyError(doc_id)
        fit, kind, prefix, printed = _PRINTED_BANDS.get(doc_id, ((1, 1), "arabic", None, {}))
        return Pagination(
            fit=fit,
            support=len(printed),
            kind=kind,
            prefix=prefix,
            pages={
                page_index: PrintedPage(page_index, value, "folio", "read")
                for page_index, value in printed.items()
            },
        )


class PreV4FakeIndex(TwinFakeIndex):
    """Fake search API from before the V4 twins() extension."""

    twins = None


class PreD5FakeIndex(FakeIndex):
    """Fake search API from before the D5 extension."""

    papers = None
    collections = None
    locate = None

    def search(
        self,
        query: str,
        *,
        mode: str = "hybrid",
        limit: int = 20,
        doc_ids: list[str] | None = None,
        item_keys: list[str] | None = None,
    ) -> list[Hit]:
        self.calls["search"] += 1
        return self._search(
            query,
            mode=mode,
            limit=limit,
            doc_ids=doc_ids,
            item_keys=item_keys,
            collection=None,
            section=None,
            roles=None,
            per_doc=None,
        )


def fake_index_factory(_path: str | Path) -> FakeIndex:
    """Match ``belegwerk_search.open_index(path)`` for dependency injection."""

    return FakeIndex()
