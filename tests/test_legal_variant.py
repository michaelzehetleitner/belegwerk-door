"""Contract F §F.5: the legal variant — brief, server line, citation, search hits, listing.

Every document here is invented: titles stand for file names, collections for folders,
and no document carries an author or a year.
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from belegwerk_door import server, settings
from tests.fake_index import FakeIndex, PaginatedFakeIndex

PACKAGE = Path(server.__file__).parent
RESEARCH_SERVER_LINE = (
    "Belegwerk is for what papers say; use Zotero for bookkeeping only. Before any other call, "
    "call instructions() and follow the brief it returns; call "
    'instructions(section="calling") for the parameter list — nothing here replaces it.'
)
# Invented legal documents: (title = file name, folders); doc-gamma lies outside any folder.
LEGAL_DOCUMENTS = {
    "doc-alpha": ("Klageschrift Entwurf", ["Klagen"]),
    "doc-beta": ("Bescheid Muster", ["Behörden"]),
    "doc-gamma": (None, []),
}


def _use_profile(data_dir: Path, variant: str, embeddings: str = "off", services: str = "") -> None:
    (data_dir / "profile.toml").write_text(
        f'[features]\nembeddings = "{embeddings}"\n[domain]\nvariant = "{variant}"\n'
        f"[services]\n{services}",
        encoding="utf-8",
    )
    settings.configure(None)


def _as_legal_library(index: FakeIndex) -> FakeIndex:
    for doc_id, (title, folders) in LEGAL_DOCUMENTS.items():
        paper = index._paper_records[doc_id]
        document = replace(
            paper.document,
            title=title,
            authors=[],
            year=None,
            item_key=None,
            venue=None,
            collections=folders,
        )
        index._paper_records[doc_id] = replace(paper, document=document)
    return index


@pytest.fixture
def legal(data_dir: Path) -> Path:
    _use_profile(data_dir, "legal")
    return data_dir


@pytest.fixture
def legal_index(legal: Path, tmp_path: Path) -> PaginatedFakeIndex:
    (tmp_path / "legal-index").mkdir()
    index = _as_legal_library(PaginatedFakeIndex())
    server.configure_index(tmp_path / "legal-index", factory=lambda _path: index)
    return index


# --- the brief ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("embeddings", "services"), [("off", ""), ("openai", ""), ("off", "viewer_port = 9876\n")]
)
@pytest.mark.parametrize("store", [False, True])
def test_research_brief_stays_byte_identical(
    data_dir: Path, embeddings: str, services: str, store: bool
) -> None:
    _use_profile(data_dir, "research", embeddings, services)
    if store:
        (data_dir / "aussagewerk").mkdir()

    assert server.instructions()["text"] == (PACKAGE / "BRIEF.md").read_text(encoding="utf-8")
    assert server.instructions("method")["text"].startswith("**The common case:")


@pytest.mark.usefixtures("legal")
def test_legal_brief_is_word_search_only_and_short() -> None:
    whole = server.instructions()
    text = whole["text"]
    research = (PACKAGE / "BRIEF.md").read_text(encoding="utf-8")

    assert text.startswith("brief version legal 1 (")
    assert whole["section"] == "all"
    assert whole["trace_id"] == server.instructions("calling")["trace_id"]
    assert "Nur Wortsuche" in text and "Wortsuche zuerst" not in text
    assert "[embeddings" not in text
    assert 'papers(title="")' in text and "kündig*" in text
    assert "„Titel, S. 12 (Ordner)“" in text and "PDF-S. 3" in text
    for absent in ("Zotero", "Aussagewerk", "Forschungsbank", "`also`", "semantic", "hybrid"):
        assert absent not in text
    # Short: at most 40 % of the research brief's words (1/3 before the viewer links).
    assert 5 * len(text.split()) <= 2 * len(research.split())


@pytest.mark.usefixtures("legal")
def test_legal_brief_answers_every_section() -> None:
    method = server.instructions("method")["text"]

    assert method.startswith("- **Bestand.**")
    assert "## " not in method
    for section in ("register", "note", "verification", "honesty"):
        answer = server.instructions(section)
        assert answer["section"] == section and answer["text"] and "## " not in answer["text"]
    assert "trace(trace_id)" in server.instructions("register")["text"]
    assert "cite(doc_id, quote" in server.instructions("verification")["text"]
    assert (
        "title (Dateiname) und collection (Ordner)" in server.instructions("verification")["text"]
    )
    assert "search(query: string" in server.instructions("calling")["text"]


VIEWER_QUESTION = "frage, ob du sie im Beleg-Viewer zeigen sollst. Nur bei Ja gib je Stelle"


@pytest.mark.parametrize(("services", "port"), [("", 8791), ("viewer_port = 9876\n", 9876)])
def test_legal_brief_asks_before_it_links_to_the_viewer(
    data_dir: Path, services: str, port: int
) -> None:
    _use_profile(data_dir, "legal", services=services)

    text = server.instructions()["text"]
    verification = server.instructions("verification")["text"]

    assert settings.current().viewer_port == port
    assert VIEWER_QUESTION in verification
    assert f"http://127.0.0.1:{port}/viewer/<doc_id>#stelle=<text_start>:<text_end>" in text
    assert f"http://127.0.0.1:{port}/viewer/<doc_id>#suche=<Suchanfrage, URL-kodiert>" in text
    assert "nie erfinden" in text and "nur auf dem eigenen Mac" in text
    assert "{viewer_port}" not in text and text.count(f"127.0.0.1:{port}/") == 2


AUSSAGEWERK_POINTER = (
    '`python3 "${AUSSAGEWERK_DOOR:?}" '
    "instructions`"
)


def test_legal_brief_points_to_the_aussagewerk_only_when_its_store_exists(data_dir: Path) -> None:
    _use_profile(data_dir, "legal")
    research = (PACKAGE / "BRIEF.md").read_text(encoding="utf-8")
    without = server.instructions()["text"]
    note_without = server.instructions("note")["text"]

    (data_dir / "aussagewerk").mkdir()  # the default store, <data>/aussagewerk
    note = server.instructions("note")["text"]
    whole = server.instructions()["text"]

    assert "Aussagewerk" not in without and "aussagewerk" not in without
    assert "**Aussagen festhalten.**" in note and AUSSAGEWERK_POINTER in note
    assert note.startswith("Soll ein Ergebnis bleiben") and "[aussagewerk" not in whole
    assert whole == without.replace(note_without, note)  # only the note section grows
    assert 5 * len(whole.split()) <= 2 * len(research.split())


def test_the_aussagewerk_store_comes_from_the_profile(data_dir: Path) -> None:
    (data_dir / "aussagewerk").mkdir()  # the default exists, the profile names another
    (data_dir / "profile.toml").write_text(
        '[paths]\naussagewerk_store = "stores/eigenes"\n[domain]\nvariant = "legal"\n',
        encoding="utf-8",
    )
    settings.configure(None)

    assert settings.current().aussagewerk_store == data_dir / "stores" / "eigenes"
    assert AUSSAGEWERK_POINTER not in server.instructions()["text"]
    (data_dir / "stores" / "eigenes").mkdir(parents=True)
    assert AUSSAGEWERK_POINTER in server.instructions()["text"]


def test_an_unusable_viewer_port_names_its_key(data_dir: Path) -> None:
    _use_profile(data_dir, "legal", services='viewer_port = "8791"\n')

    with pytest.raises(settings.ProfileError, match="services.viewer_port"):
        settings.read_settings()


def test_legal_brief_with_embeddings_names_the_meaning_search(data_dir: Path) -> None:
    _use_profile(data_dir, "legal", "openai")

    text = server.instructions()["text"]

    assert "Wortsuche zuerst" in text and 'mode="hybrid"' in text
    assert "Nur Wortsuche" not in text and "[embeddings" not in text


# --- the server line ----------------------------------------------------------------------


def _initialized_instructions() -> str | None:
    async def initialize() -> str | None:
        client_send, server_receive = anyio.create_memory_object_stream(0)
        server_send, client_receive = anyio.create_memory_object_stream(0)
        lowlevel = server.mcp._mcp_server
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(
                lowlevel.run,
                server_receive,
                server_send,
                lowlevel.create_initialization_options(),
                True,
            )
            async with ClientSession(client_receive, client_send) as session:
                initialized = await session.initialize()
            tasks.cancel_scope.cancel()
        return initialized.instructions

    return asyncio.run(initialize())


def test_server_line_follows_the_variant() -> None:
    assert server._SERVER_INSTRUCTIONS["research"] == RESEARCH_SERVER_LINE
    assert _initialized_instructions() == RESEARCH_SERVER_LINE

    server.use_variant("legal")

    legal_line = _initialized_instructions()
    assert legal_line == server.mcp.instructions == server._SERVER_INSTRUCTIONS["legal"]
    assert "Dokumente" in legal_line and "instructions()" in legal_line
    assert "Zotero" not in legal_line and "papers" not in legal_line
    assert len(legal_line) <= 500


def test_a_legal_door_greets_with_the_legal_line(legal: Path) -> None:
    async def handshake() -> str | None:
        parameters = StdioServerParameters(
            command=str(Path(sys.executable).with_name("bw-door")),
            args=["--index", str(legal / "missing-index")],
            env={"BELEGWERK_DATA": str(legal)},
        )
        async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
            return (await session.initialize()).instructions

    greeting = asyncio.run(asyncio.wait_for(handshake(), timeout=5))

    assert greeting == server._SERVER_INSTRUCTIONS["legal"]


# --- the citation -------------------------------------------------------------------------


def test_legal_citation_names_the_printed_page_and_the_folder(
    legal_index: PaginatedFakeIndex,
) -> None:
    response = server.cite("doc-alpha", "Attention decays after novelty fades.")

    assert response["citation"] == "Klageschrift Entwurf, S. 1429 (Klagen)"
    assert response["citation_error"] is None
    assert response["status"] == "verified"
    assert "pdf_page" not in response


def test_legal_citation_falls_back_to_the_pdf_position(legal_index: PaginatedFakeIndex) -> None:
    response = server.cite("doc-beta", "Crème brûlée evidence   survives irregular spacing.")

    assert response["citation"] == "Bescheid Muster, PDF-S. 3 (Behörden)"
    assert response["citation_error"] is None
    assert response["pdf_page"] == 3
    assert response["locators"][0]["printed_pages"] == [None]


def test_legal_citation_without_title_or_folder_names_the_doc_id(
    legal_index: PaginatedFakeIndex,
) -> None:
    text = legal_index._paper_records["doc-gamma"].text
    second = text.index("Repeated range.", text.index("Repeated range.") + 1)

    response = server.cite(
        "doc-gamma", "Repeated range.", expected_start=second, expected_end=second + 15
    )
    unpaginated = server.cite("doc-gamma", "An unpaginated archival fragment has no page map.")

    assert response["citation"] == "doc-gamma, PDF-S. 4"
    assert unpaginated["citation"] is None
    assert unpaginated["citation_error"] == "quote found, but no page was verified"
    for citation in (response["citation"], unpaginated["citation_error"]):
        assert "Unknown author" not in citation and "n.d." not in citation


def test_legal_citation_on_a_build_without_printed_pages(legal: Path, tmp_path: Path) -> None:
    (tmp_path / "plain-index").mkdir()
    index = _as_legal_library(FakeIndex())
    server.configure_index(tmp_path / "plain-index", factory=lambda _path: index)

    response = server.cite("doc-alpha", "Attention decays after novelty fades.")

    assert response["citation"] == "Klageschrift Entwurf, PDF-S. 2 (Klagen)"
    assert response["pdf_page"] == 2


# --- the search hits ----------------------------------------------------------------------

# What a research search served before legal hits carried title and folder (main 69cda45),
# pinned byte for byte with only the timings, the call identity and the session's "call
# instructions() first" reminder left out: §F.5 lets the legal variant change what the door
# serves, never the research one.
_VOLATILE_META = {"latency_ms", "fallback_latency_ms", "call_id", "session_id", "hint"}
_ALPHA_DOCUMENT = (
    '"documents": {"doc-alpha": {"title": "Collective Attention Online", "authors": '
    '["Ada Müller", "Ben Rossi"], "year": 2021, "item_key": "ALPHA1", "route": "native"}}'
)
RESEARCH_SERVED = {
    "attention": (
        '{"hits": [{"doc_id": "doc-alpha", "chunk_id": "alpha-abstract", "text_start": 10, '
        '"text_end": 52, "pages": [0], "page_labels": ["1"], "heading_path": ["Abstract"], '
        '"snippet": "Collective attention rises quickly online.", "score": 1.0}, '
        '{"doc_id": "doc-alpha", "chunk_id": "alpha-results", "text_start": 116, '
        '"text_end": 153, "pages": [1], "page_labels": ["2"], "heading_path": ["Results"], '
        '"snippet": "Attention decays after novelty fades.", "score": 1.0}], '
        f"{_ALPHA_DOCUMENT}, "
        '"meta": {"mode": "lexical", "profile": "fake-contract-v1"}, "terms": []}'
    ),
    # Zero lexical hits, so these come from the hybrid re-run: the second way into the hits.
    "attentive": (
        '{"hits": [{"doc_id": "doc-alpha", "chunk_id": "alpha-abstract", "text_start": 10, '
        '"text_end": 52, "pages": [0], "page_labels": ["1"], "heading_path": ["Abstract"], '
        '"snippet": "Collective attention rises quickly online.", "score": 0.5}, '
        '{"doc_id": "doc-alpha", "chunk_id": "alpha-results", "text_start": 116, '
        '"text_end": 153, "pages": [1], "page_labels": ["2"], "heading_path": ["Results"], '
        '"snippet": "Attention decays after novelty fades.", "score": 0.5}], '
        f"{_ALPHA_DOCUMENT}, "
        '"meta": {"mode": "lexical", "profile": "fake-contract-v1", "lexical_hits": 0}, '
        '"terms": [], '
        '"fallback": "hybrid", "hint": "lexical matched no chunk (the index is token-exact: '
        "no stemming, no compound splitting); these hits come from a hybrid re-run of the "
        'same query."}'
    ),
}


def _served(response: dict[str, object]) -> str:
    meta = response["meta"]
    assert isinstance(meta, dict)
    stable = {key: value for key, value in meta.items() if key not in _VOLATILE_META}
    return json.dumps({**response, "meta": stable}, ensure_ascii=False)


@pytest.mark.parametrize("query", sorted(RESEARCH_SERVED))
def test_research_search_stays_byte_identical(fake_index: FakeIndex, query: str) -> None:
    assert settings.current().variant == "research"

    assert _served(server.search(query, mode="lexical")) == RESEARCH_SERVED[query]


@pytest.mark.parametrize(
    ("query", "title", "folder"),
    [
        ("attention", "Klageschrift Entwurf", "Klagen"),
        ("Crème", "Bescheid Muster", "Behörden"),
        ("Repeated", None, None),  # doc-gamma: no title, outside any folder
    ],
)
def test_legal_hits_name_title_and_folder(
    legal_index: PaginatedFakeIndex, query: str, title: str | None, folder: str | None
) -> None:
    hits = server.search(query, mode="lexical")["hits"]

    assert hits
    for hit in hits:
        assert list(hit)[:4] == ["doc_id", "title", "collection", "chunk_id"]
        assert (hit["title"], hit["collection"]) == (title, folder)


def test_legal_hits_name_the_first_folder(legal_index: PaginatedFakeIndex) -> None:
    paper = legal_index._paper_records["doc-alpha"]
    folders = replace(paper.document, collections=["Klagen", "Archiv"])
    legal_index._paper_records["doc-alpha"] = replace(paper, document=folders)

    hits = server.search("attention", mode="lexical")["hits"]

    assert {hit["collection"] for hit in hits} == {"Klagen"}


def test_legal_fallback_hits_name_title_and_folder(legal: Path, tmp_path: Path) -> None:
    _use_profile(legal, "legal", "openai")
    (tmp_path / "legal-index").mkdir()
    index = _as_legal_library(PaginatedFakeIndex())
    server.configure_index(tmp_path / "legal-index", factory=lambda _path: index)

    response = server.search("attentive", mode="lexical")

    assert response["fallback"] == "hybrid" and response["hits"]
    for hit in response["hits"]:
        assert (hit["title"], hit["collection"]) == ("Klageschrift Entwurf", "Klagen")


@pytest.mark.parametrize("query", ["attention", "Crème", "Repeated"])
def test_legal_hits_add_only_title_and_folder(data_dir: Path, tmp_path: Path, query: str) -> None:
    (tmp_path / "same-index").mkdir()
    index = _as_legal_library(PaginatedFakeIndex())
    server.configure_index(tmp_path / "same-index", factory=lambda _path: index)
    served = {}
    for variant in ("research", "legal"):
        _use_profile(data_dir, variant)
        served[variant] = server.search(query, mode="lexical")

    for hit in served["legal"]["hits"]:
        del hit["title"], hit["collection"]
    assert _served(served["legal"]) == _served(served["research"])


# --- the document listing -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"title": "bescheid"}, ["doc-beta"]),
        ({"collection": "klagen"}, ["doc-alpha"]),
        ({"title": ""}, ["doc-alpha", "doc-beta", "doc-gamma"]),
    ],
)
def test_legal_papers_filter_by_file_name_and_folder(
    legal_index: PaginatedFakeIndex, kwargs: dict[str, str], expected: list[str]
) -> None:
    response = server.papers(**kwargs)

    assert [paper["doc_id"] for paper in response["papers"]] == expected
    assert response["total"] == len(expected)


@pytest.mark.parametrize("kwargs", [{"author": "Müller"}, {"year": 2021}, {"year": "2020-2021"}])
def test_legal_papers_refuse_author_and_year(
    legal_index: PaginatedFakeIndex, kwargs: dict[str, object]
) -> None:
    response = server.papers(**kwargs)

    assert response["error"].startswith("documents in this library have no author or year")
    assert legal_index.calls["papers"] == 0


def test_legal_papers_without_filters_name_folders_and_how_to_list(
    legal_index: PaginatedFakeIndex,
) -> None:
    response = server.papers()

    assert response["collections"] == [
        {"name": "Behörden", "papers": 1},
        {"name": "Klagen", "papers": 1},
    ]
    assert "author" not in response["hint"] and "year" not in response["hint"]
    assert 'title="" lists every document' in response["hint"]
