from __future__ import annotations

import json
import re
import statistics
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from belegwerk_door import server
from tests.fake_index import (
    FakeIndex,
    PaginatedFakeIndex,
    PreD5FakeIndex,
    PreV4FakeIndex,
    Twin,
    TwinFakeIndex,
)


def _assert_latency(response: dict[str, Any]) -> None:
    assert isinstance(response["meta"]["latency_ms"], int | float)
    assert response["meta"]["latency_ms"] >= 0


def _has_key(payload: Any, name: str) -> bool:
    """True when ``name`` occurs as a key anywhere in a response, however deeply nested."""
    if isinstance(payload, dict):
        return any(key == name or _has_key(value, name) for key, value in payload.items())
    if isinstance(payload, list):
        return any(_has_key(item, name) for item in payload)
    return False


def _log_entries(directory: Path, count: int) -> list[dict[str, Any]]:
    deadline = time.monotonic() + 1
    entries: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        entries = [
            json.loads(line)
            for path in directory.glob("*.jsonl")
            for line in path.read_text(encoding="utf-8").splitlines()
        ]
        if len(entries) >= count:
            return entries
        time.sleep(0.001)
    return entries


def test_index_is_opened_lazily(tmp_path: Path) -> None:
    path = tmp_path / "fake-index"
    path.mkdir()
    opened: list[object] = []

    def factory(received_path: object) -> FakeIndex:
        opened.append(received_path)
        return FakeIndex()

    server.configure_index(path, factory=factory)
    assert opened == []
    assert server.search("attention")["hits"]
    assert len(opened) == 1
    server.search("attention")
    assert len(opened) == 1


def test_instructions_returns_packaged_brief_and_sections() -> None:
    whole = server.instructions()
    method = server.instructions("method")
    calling = server.instructions("calling")

    assert whole["text"] == (Path(server.__file__).with_name("BRIEF.md")).read_text(encoding="utf-8")
    assert whole["section"] == "all"
    assert re.fullmatch(r"\d{8}-[0-9a-f]{8}", whole["trace_id"])
    assert whole["trace_id"] == method["trace_id"] == calling["trace_id"]
    assert method["section"] == "method"
    assert method["text"].startswith(
        "**The common case: the author or the documents are known, the wording is not.**"
    )
    assert "## register" not in method["text"]
    assert (
        "Use the trace id that instructions() returned" in server.instructions("register")["text"]
    )
    assert "search(query: string" in calling["text"]
    assert "read(doc_id: string" in calling["text"]
    assert "context_chars: ContextChars = 500" in calling["text"]
    assert all(f"{name}(" in calling["text"] for name in server.mcp._tool_manager._tools)


def test_instructions_trace_id_changes_between_sessions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "_session_trace_ids", {})
    monkeypatch.setattr(server, "_stdio_session_id", "a" * 16)
    first = server.instructions()
    second = server.instructions("calling")
    monkeypatch.setattr(server, "_stdio_session_id", "b" * 16)
    third = server.instructions()

    assert first["trace_id"] == second["trace_id"]
    assert first["trace_id"] != third["trace_id"]
    assert first["trace_id"].endswith("-aaaaaaaa")
    assert third["trace_id"].endswith("-bbbbbbbb")


def test_hint_persists_until_instructions_is_called(fake_index: FakeIndex) -> None:
    server._session_hint_sent.discard(server._stdio_session_id)

    first = server.search("attention")
    second = server.search("attention")
    brief = server.instructions()
    after = server.search("attention")

    assert first["meta"]["hint"] == "Call instructions() once before working."
    assert second["meta"]["hint"] == "Call instructions() once before working."
    assert "hint" not in brief["meta"]
    assert "hint" not in after["meta"]


def test_repointed_index_symlink_reopens_before_the_next_call(tmp_path: Path) -> None:
    first, second = (tmp_path / name for name in ("first", "second"))
    first.mkdir()
    second.mkdir()
    current = tmp_path / "current"
    current.symlink_to(first, target_is_directory=True)
    opened: list[Path] = []

    def factory(path: str) -> FakeIndex:
        opened.append(Path(path))
        return FakeIndex()

    server.configure_index(current, factory=factory)
    server.search("attention")
    current.unlink()
    current.symlink_to(second, target_is_directory=True)
    server.search("attention")

    assert opened == [first, second]


def test_search_returns_citable_enriched_hits(fake_index: FakeIndex) -> None:
    response = server.search("attention", explain=True)

    _assert_latency(response)
    assert response["meta"]["mode"] == "hybrid"
    assert response["meta"]["profile"] == "fake-contract-v1"
    assert len(response["hits"]) == 2
    hit = response["hits"][0]
    assert {
        "doc_id",
        "chunk_id",
        "text_start",
        "text_end",
        "pages",
        "page_labels",
        "heading_path",
        "snippet",
        "score",
        "lexical_rank",
        "semantic_rank",
    } <= hit.keys()
    assert {
        "title",
        "authors",
        "year",
        "item_key",
        "route",
    } <= response["documents"]["doc-alpha"].keys()
    assert hit["doc_id"] == "doc-alpha"
    assert response["documents"]["doc-alpha"]["title"] == "Collective Attention Online"
    assert response["documents"]["doc-alpha"]["authors"] == ["Ada Müller", "Ben Rossi"]
    assert response["documents"]["doc-alpha"]["year"] == 2021
    assert response["documents"]["doc-alpha"]["item_key"] == "ALPHA1"
    assert hit["pages"] in ([0], [1])
    assert hit["page_labels"] in (["1"], ["2"])
    assert response["documents"]["doc-alpha"]["route"] == "native"
    assert hit["text_end"] > hit["text_start"]
    assert fake_index.calls["search"] == 1
    assert fake_index.calls["document"] == 1
    assert fake_index.calls["chunk"] == 2


def test_search_hoists_metadata_once_per_document(fake_index: FakeIndex) -> None:
    beta = fake_index._paper_records["doc-beta"]
    summary = beta.chunks["beta-summary"]
    fake_index._paper_records["doc-beta"] = replace(
        beta,
        chunks={**beta.chunks, "beta-summary": replace(summary, text=f"{summary.text} Attention")},
    )

    response = server.search("attention")

    assert set(response["documents"]) == {"doc-alpha", "doc-beta"}
    assert len(response["documents"]) == len({hit["doc_id"] for hit in response["hits"]})
    for hit in response["hits"]:
        assert not {"title", "authors", "year", "item_key", "route", "text_quality"} & hit.keys()


def test_call_log_appends_one_identifier_only_line(fake_index: FakeIndex, tmp_path: Path) -> None:
    response = server.read("doc-alpha", chunk_id="alpha-methods")

    log_directory = tmp_path / "logs" / "door"
    entries = _log_entries(log_directory, 1)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["tool"] == "read"
    assert entry["transport"] == "stdio"
    assert entry["arguments"]["doc_id"] == "doc-alpha"
    assert entry["doc_ids"] == ["doc-alpha"]
    assert entry["chunk_ids"] == ["alpha-methods"]
    assert entry["call_id"] == response["meta"]["call_id"]
    assert entry["latency_ms"] == response["meta"]["latency_ms"]
    assert entry["error"] is None
    assert fake_index.chunk("doc-alpha", "alpha-methods").text not in json.dumps(entry)


def test_read_and_cite_log_result_locators_without_response_text(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    reading = server.read("doc-alpha", chunk_id="alpha-methods", trace_id="locator-test")
    citation = server.cite(
        "doc-alpha", "Attention decays after novelty fades.", trace_id="locator-test"
    )

    entries = _log_entries(tmp_path / "logs" / "door", 2)
    by_tool = {entry["tool"]: entry for entry in entries}
    assert by_tool["read"]["result"] == {
        "text_start": reading["text_start"],
        "text_end": reading["text_end"],
        "pages": reading["pages"],
        "heading_path": reading["heading_path"],
    }
    assert by_tool["cite"]["result"] == {
        "locators": [
            {
                "text_start": citation["locators"][0]["text_start"],
                "text_end": citation["locators"][0]["text_end"],
                "pages": citation["locators"][0]["pages"],
                "exact": citation["locators"][0]["exact"],
            }
        ],
        "status": citation["status"],
    }
    assert reading["text"] not in json.dumps(by_tool["read"])


def test_outline_lists_sections_and_section_read_returns_section_metadata(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    outlined = server.outline("doc-alpha", trace_id="section-test")

    assert outlined["title"] == "Collective Attention Online"
    assert [section["index"] for section in outlined["sections"]] == [0, 1, 2, 3]
    assert outlined["sections"][2]["heading_path"] == ["Results"]
    assert outlined["sections"][2]["page_labels"] == ["2"]

    reading = server.read("doc-alpha", section=2, context_chars=0, trace_id="section-test")

    assert reading["section"] == {"index": 2, "heading_path": ["Results"]}
    assert reading["selection_text"].rstrip() == "Results\n\nAttention decays after novelty fades."
    assert reading["heading_path"] == ["Results"]
    assert reading["selection_start"] == outlined["sections"][2]["text_start"]
    assert reading["selection_end"] == outlined["sections"][2]["text_end"]
    entries = _log_entries(tmp_path / "logs" / "door", 2)
    assert {entry["tool"] for entry in entries} == {"outline", "read"}


def test_read_requires_exactly_one_selection(fake_index: FakeIndex) -> None:
    assert "exactly one" in server.read("doc-alpha")["error"]
    assert (
        "choose chunk_id" in server.read("doc-alpha", chunk_id="alpha-methods", section=1)["error"]
    )
    assert "both start and end" in server.read("doc-alpha", start=1)["error"]


def test_witness_requires_exactly_one_selector(fake_index: FakeIndex) -> None:
    assert "exactly one" in server.witness("doc-alpha")["error"]
    assert (
        server.witness("doc-alpha", chunk_id="alpha-methods", start=0, end=2)["error"]
        == "got chunk_id and start/end — provide exactly one selector"
    )
    assert "both start and end" in server.witness("doc-alpha", start=1)["error"]
    assert "row and/or column" in server.witness("doc-alpha", table=0)["error"]


def test_witness_quote_ambiguity_returns_locators_without_image(fake_index: FakeIndex) -> None:
    response = server.witness("doc-gamma", quote="Repeated range.")

    assert response["status"] == "ambiguous"
    assert len(response["locators"]) == 2
    assert "pages" not in response
    assert fake_index.calls["render"] == 0


def test_witness_is_idempotent_and_renders_table_cell(fake_index: FakeIndex) -> None:
    first = server.witness("doc-alpha", chunk_id="alpha-methods")
    second = server.witness("doc-alpha", chunk_id="alpha-methods")
    table = server.witness("doc-alpha", table=0, row="SDO", column="Dom")

    assert first["status"] == second["status"] == "rendered"
    assert first["pages"][0]["png_path"] == second["pages"][0]["png_path"]
    assert first["pages"][0]["bytes"] == second["pages"][0]["bytes"]
    assert fake_index.calls["render"] == 2
    assert table["status"] == "rendered"
    assert table["selection"]["cells"][0]["value"] == ".34"
    assert "/witnesses/doc-alpha/t0-rSDO-cDom@150-region-p1.png" in table["pages"][0]["png_path"]


def test_witness_geometry_is_opt_in_and_context_is_region_alias(fake_index: FakeIndex) -> None:
    compact = server.witness("doc-alpha", chunk_id="alpha-methods")
    detailed = server.witness("doc-alpha", chunk_id="alpha-methods", with_geometry=True)
    context = server.witness("doc-alpha", chunk_id="alpha-methods", crop="context")

    assert "rects" not in compact["pages"][0]
    assert detailed["pages"][0]["rects"] == []
    assert "@150-region-p0.png" in context["pages"][0]["png_path"]


def test_witness_refuses_large_inline_png(fake_index: FakeIndex) -> None:
    original_render = fake_index.render

    def large_render(*args: Any, **kwargs: Any) -> dict[str, Any]:
        rendered = original_render(*args, **kwargs)
        rendered["png"] += b"x" * 200_001
        return rendered

    fake_index.render = large_render  # type: ignore[method-assign]
    response = server.witness("doc-alpha", chunk_id="alpha-methods", inline=True)

    page = response["pages"][0]
    assert "png_base64" not in page
    assert page["inline_refused"] == f"png is {page['bytes']} bytes; open png_path instead"


def test_long_section_read_truncates_and_returns_continuation(fake_index: FakeIndex) -> None:
    long_text = "x" * 13_100
    document = fake_index.document("doc-alpha")
    fake_index._paper_records["doc-alpha"] = replace(
        fake_index._paper_records["doc-alpha"],
        document=replace(document, text_len=len(long_text)),
        text=long_text,
    )
    fake_index.sections = lambda _doc_id: [
        {
            "index": 0,
            "heading_path": ["Results"],
            "text_start": 0,
            "text_end": len(long_text),
            "pages": [1],
            "chunk_count": 1,
        }
    ]

    reading = server.read("doc-alpha", section=0, context_chars=0)

    assert reading["truncated"] is True
    assert reading["next_start"] == 12_000
    assert reading["selection_end"] == 12_000
    assert len(reading["selection_text"]) == 12_000


def test_session_id_is_stable_and_logged(fake_index: FakeIndex, tmp_path: Path) -> None:
    responses = [server.search("attention"), server.read("doc-alpha", chunk_id="alpha-methods")]

    entries = _log_entries(tmp_path / "logs" / "door", 2)
    session_ids = {response["meta"]["session_id"] for response in responses}
    assert len(session_ids) == 1
    assert len(next(iter(session_ids))) == 16
    assert {entry["session_id"] for entry in entries} == session_ids


def test_trace_filters_calls_and_counts_papers(fake_index: FakeIndex, tmp_path: Path) -> None:
    server.search("attention", trace_id="trace-a")
    server.search("evidence", trace_id="trace-a")
    server.read("doc-alpha", chunk_id="alpha-methods", trace_id="trace-a")
    server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id="trace-a")
    server.search("attention", trace_id="trace-b")
    _log_entries(tmp_path / "logs" / "door", 4)

    result = server.trace(trace_id="trace-a")

    assert "error" not in result
    assert result["counts"] == {
        "search": 2,
        "read": 1,
        "cite": 1,
        "papers_surfaced_not_read": 1,
    }
    assert [paper["doc_id"] for paper in result["papers_surfaced"]] == [
        "doc-alpha",
        "doc-beta",
    ]
    assert [paper["doc_id"] for paper in result["papers_read"]] == ["doc-alpha"]
    assert result["papers_read"][0]["chunks"][0]["heading_path"] == ["Methods"]
    assert len(result["quotes_verified"]) == 1
    assert result["quotes_verified"][0]["status"] == "verified"
    assert {"text_start", "text_end", "pages", "page_labels"} <= result["quotes_verified"][0].keys()
    assert len(result["searches"]) == 2


def test_call_ids_trace_ids_and_payload_measurements_round_trip(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    trace_id = "batch-proposition-7"
    responses = [
        server.search("attention", trace_id=trace_id),
        server.papers(author="Ada", trace_id=trace_id),
        server.read("doc-alpha", chunk_id="alpha-methods", trace_id=trace_id),
        server.cite(
            "doc-alpha",
            "Attention decays after novelty fades.",
            with_geometry=True,
            trace_id=trace_id,
        ),
    ]

    entries = _log_entries(tmp_path / "logs" / "door", len(responses))
    by_call_id = {entry["call_id"]: entry for entry in entries}
    assert len({response["meta"]["call_id"] for response in responses}) == len(responses)
    for response in responses:
        call_id = response["meta"]["call_id"]
        entry = by_call_id[call_id]
        assert response["meta"]["trace_id"] == trace_id
        assert entry["trace_id"] == trace_id
        assert entry["response_bytes"] == len(
            json.dumps(response, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        )
        assert isinstance(entry["geometry_bytes"], int)
        assert isinstance(entry["result_count"], int)

    cite_response = responses[-1]
    cite_entry = by_call_id[cite_response["meta"]["call_id"]]
    assert cite_entry["geometry_bytes"] == len(
        json.dumps(
            cite_response["locators"][0]["geometry"], separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    )
    assert cite_entry["result_count"] == 1
    assert by_call_id[responses[0]["meta"]["call_id"]]["result_count"] == len(responses[0]["hits"])
    assert by_call_id[responses[1]["meta"]["call_id"]]["result_count"] == len(
        responses[1]["papers"]
    )
    read_entry = by_call_id[responses[2]["meta"]["call_id"]]
    assert read_entry["geometry_bytes"] == 0
    assert read_entry["result_count"] == 1
    assert responses[2]["text"] not in json.dumps(read_entry)
    assert '"page_index"' not in json.dumps(cite_entry)


def test_call_log_can_be_disabled(
    fake_index: FakeIndex, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BW_DOOR_LOG", "off")

    server.search("attention")

    assert not (tmp_path / "logs" / "door").exists()


def test_search_hides_explanation_and_honours_filters(fake_index: FakeIndex) -> None:
    response = server.search(
        "evidence", mode="lexical", limit=1, doc_ids=["doc-beta"], explain=False
    )

    _assert_latency(response)
    assert len(response["hits"]) == 1
    hit = response["hits"][0]
    assert hit["doc_id"] == "doc-beta"
    assert "lexical_rank" not in hit
    assert "semantic_rank" not in hit


def test_search_passes_d5_filters_to_the_index(fake_index: FakeIndex) -> None:
    response = server.search(
        "attention",
        mode="lexical",
        collection="digital",
        section="results",
        roles=["body"],
    )

    assert [hit["chunk_id"] for hit in response["hits"]] == ["alpha-results"]
    assert fake_index.last_search_kwargs == {
        "mode": "lexical",
        "limit": 10,
        "doc_ids": None,
        "item_keys": None,
        "collection": "digital",
        "section": "results",
        "roles": ("body",),
        "per_doc": None,
    }


def test_search_forwards_per_doc_and_reports_ocr_quality(fake_index: FakeIndex) -> None:
    response = server.search("evidence", mode="lexical", per_doc=1)

    assert len(response["hits"]) == 1
    assert response["hits"][0]["doc_id"] == "doc-beta"
    assert response["hits"][0]["page_labels"] == ["3"]
    assert response["documents"]["doc-beta"]["route"] == "ocr"
    assert response["documents"]["doc-beta"]["text_quality"] == (
        "OCR-derived text layer: digits and symbols may be garbled; verify numbers against "
        "the page witness"
    )
    assert fake_index.last_search_kwargs["per_doc"] == 1


def test_search_forwards_further_phrasings_to_the_semantic_leg(fake_index: FakeIndex) -> None:
    response = server.search("evidence", mode="hybrid", also=["Beleg", "  "])

    assert response["hits"]
    assert fake_index.last_search_kwargs["also"] == ["Beleg"]

    server.search("evidence", mode="hybrid")
    assert "also" not in fake_index.last_search_kwargs


def test_search_excludes_bibliography_by_default_and_can_include_it(fake_index: FakeIndex) -> None:
    default = server.search('"Network novelty"', mode="lexical")
    bibliography = server.search('"Network novelty"', mode="lexical", roles=["bibliography"])

    assert default["hits"] == []
    assert bibliography["hits"][0]["chunk_id"] == "alpha-bibliography"


def test_zero_hit_lexical_search_falls_back_to_hybrid(fake_index: FakeIndex) -> None:
    lexical_only = server.search("deliberate", mode="lexical", fallback=False)
    response = server.search("deliberate", mode="lexical")

    assert lexical_only["hits"] == []
    assert response["fallback"] == "hybrid"
    assert [hit["chunk_id"] for hit in response["hits"]] == ["beta-summary"]
    assert response["hint"] == (
        "lexical matched no chunk (the index is token-exact: no stemming, no compound "
        "splitting); these hits come from a hybrid re-run of the same query."
    )
    assert response["meta"]["mode"] == "lexical"
    assert response["meta"]["lexical_hits"] == 0
    assert isinstance(response["meta"]["fallback_latency_ms"], int | float)
    assert response["meta"]["fallback_latency_ms"] <= response["meta"]["latency_ms"]
    _assert_latency(response)


def test_fallback_repeats_the_same_limit_scope_and_filters(fake_index: FakeIndex) -> None:
    response = server.search(
        "deliberate",
        mode="lexical",
        limit=3,
        doc_ids=["doc-beta"],
        collection="Deliberation",
        section="summary",
        roles=["body"],
        per_doc=2,
    )

    assert response["fallback"] == "hybrid"
    assert fake_index.last_search_kwargs == {
        "mode": "hybrid",
        "limit": 3,
        "doc_ids": ["doc-beta"],
        "item_keys": None,
        "collection": "Deliberation",
        "section": "summary",
        "roles": ("body",),
        "per_doc": 2,
    }


def test_lexical_zero_hits_without_fallback_explain_the_or_semantics(
    fake_index: FakeIndex,
) -> None:
    response = server.search("deliberate", mode="lexical", fallback=False)

    assert response["hits"] == []
    assert "fallback" not in response
    assert "lexical_hits" not in response["meta"]
    assert response["hint"] == (
        "lexical is OR over the terms, ranked by BM25 — adding a term widens the result "
        "and never narrows it; the index is token-exact, so try a stem with a trailing *, "
        "a morphological variant, or mode=hybrid"
    )
    assert fake_index.calls["search"] == 1


def test_fallback_that_also_matches_nothing_says_so(fake_index: FakeIndex) -> None:
    response = server.search("zzzznotaword", mode="lexical")

    assert response["hits"] == []
    assert response["fallback"] == "hybrid"
    assert response["meta"]["lexical_hits"] == 0
    assert response["hint"] == (
        "lexical matched no chunk and a hybrid re-run of the same query matched nothing "
        "either (the index is token-exact: no stemming, no compound splitting); lexical "
        "is OR over the terms, ranked by BM25 — adding a term widens the result and never "
        "narrows it, so try a stem with a trailing *, a morphological variant, or a wider "
        "scope"
    )


def test_lexical_search_with_hits_never_falls_back(fake_index: FakeIndex) -> None:
    response = server.search("evidence", mode="lexical", doc_ids=["doc-beta"])

    assert response["hits"]
    assert "fallback" not in response
    assert "hint" not in response
    assert "lexical_hits" not in response["meta"]
    assert fake_index.calls["search"] == 1


def test_hybrid_and_semantic_zero_hits_are_left_alone(fake_index: FakeIndex) -> None:
    for mode in ("hybrid", "semantic"):
        response = server.search("zzzznotaword", mode=mode)

        assert response["hits"] == []
        assert "fallback" not in response
        assert "hint" not in response
    assert fake_index.calls["search"] == 2


def test_fallback_survives_a_failing_semantic_leg(
    fake_index: FakeIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = fake_index.search

    def failing(query: str, **kwargs: Any) -> Any:
        if kwargs.get("mode") == "hybrid":
            raise RuntimeError("embedding provider unavailable")
        return original(query, **kwargs)

    monkeypatch.setattr(fake_index, "search", failing)

    response = server.search("deliberate", mode="lexical")

    assert response["hits"] == []
    assert "error" not in response
    # The empty lexical answer survives, but the failure is named — a silent degradation
    # would read as absence (seen live 2026-08-24).
    assert response["fallback"] == "hybrid-failed"
    assert response["meta"]["fallback_error"].startswith("embedding provider unavailable")
    assert "hybrid re-run failed" in response["hint"]


def test_fallback_is_recorded_in_the_call_log(fake_index: FakeIndex, tmp_path: Path) -> None:
    server.search("deliberate", mode="lexical", trace_id="trace-fallback")
    server.search("evidence", mode="lexical", trace_id="trace-fallback")
    entries = _log_entries(tmp_path / "logs" / "door", 2)

    fallback_entry, plain_entry = entries
    assert fallback_entry["fallback"] == "hybrid"
    assert fallback_entry["lexical_hits"] == 0
    assert fallback_entry["result_count"] == 1
    assert "fallback" not in plain_entry

    searches = server.trace(trace_id="trace-fallback")["searches"]
    assert searches[0]["fallback"] == "hybrid"
    assert searches[0]["lexical_hits"] == 0
    assert "fallback" not in searches[1]


def test_papers_without_filters_lists_collections(fake_index: FakeIndex) -> None:
    response = server.papers()

    _assert_latency(response)
    assert response["collections"] == [
        {"name": "Archive", "papers": 1},
        {"name": "Deliberation", "papers": 1},
        {"name": "Digital Society", "papers": 1},
        {"name": "Networks", "papers": 1},
    ]
    assert response["hint"] == "pass author/title/year/collection to list papers"
    assert fake_index.calls["collections"] == 1


def test_tables_lists_metadata_and_table_filters_cells(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    listed = server.tables("doc-alpha", trace_id="table-test")
    # §B.7 V6: the position of the sheet in the file, never a singular page_label.
    assert listed["tables"][0]["pages"] == [1]
    assert listed["title"] == "Collective Attention Online"
    assert listed["source"]["route"] == "native"

    response = server.table("doc-alpha", 0, row="sdo", column="dom", trace_id="table-test")
    assert response["header_quality"] == "marked"
    assert "hint" not in response
    assert response["cells"] == [
        {
            "value": ".34",
            "row_header": "SDO",
            "column_header": "Dom",
            "bbox": [10.0, 20.0, 50.0, 40.0],
            "pages": [1],
        }
    ]

    cleaned = server.table("doc-alpha", 0, row="power")
    assert cleaned["cells"] == [
        {
            "value": "−.12 †",
            "value_raw": "\x00 .12 †",
            "value_cleaned": True,
            "row_header": "Power",
            "column_header": "Age",
            "bbox": [50.0, 40.0, 90.0, 60.0],
            "pages": [1],
        }
    ]

    entries = _log_entries(tmp_path / "logs" / "door", 2)
    by_tool = {entry["tool"]: entry for entry in entries}
    assert by_tool["tables"]["result"] == {"index": [0], "cells": 4}
    assert by_tool["table"]["result"] == {"index": 0, "cells": 1}


@pytest.mark.parametrize(
    ("kwargs", "expected_doc_ids"),
    [
        ({"author": "müller"}, ["doc-alpha"]),
        ({"title": "evidence"}, ["doc-beta"]),
        ({"year": 2021}, ["doc-alpha"]),
        ({"year": "2020-2021"}, ["doc-alpha", "doc-beta"]),
        ({"collection": "network"}, ["doc-alpha"]),
    ],
)
def test_papers_filters(
    fake_index: FakeIndex, kwargs: dict[str, Any], expected_doc_ids: list[str]
) -> None:
    response = server.papers(**kwargs)

    _assert_latency(response)
    assert [paper["doc_id"] for paper in response["papers"]] == expected_doc_ids
    assert {
        "doc_id",
        "item_key",
        "title",
        "authors",
        "year",
        "venue",
        "collections",
        "chunk_count",
        "route",
    } <= response["papers"][0].keys()


def test_papers_clamps_limit_and_reports_total(fake_index: FakeIndex) -> None:
    response = server.papers(year="2020-2021", limit=200)

    assert response["limit_clamped"] is True
    assert response["total"] == 2
    assert len(response["papers"]) == 2
    assert response["returned"] == 2
    assert response["truncated"] is False


def _seed_papers(fake_index: FakeIndex, count: int, author: str, prefix: str) -> list[str]:
    template = fake_index._paper_records["doc-alpha"]
    doc_ids = []
    for number in range(count):
        doc_id = f"doc-{prefix}-{number:03d}"
        fake_index._paper_records[doc_id] = replace(
            template,
            document=replace(
                template.document,
                doc_id=doc_id,
                title=f"Chapter {number:03d}",
                authors=[author],
            ),
        )
        doc_ids.append(doc_id)
    return doc_ids


def test_papers_reports_true_total_and_pages_past_100(fake_index: FakeIndex) -> None:
    seeded = _seed_papers(fake_index, 130, "Serial", "serial")

    first = server.papers(author="Serial", limit=100)
    second = server.papers(author="Serial", limit=100, offset=100)
    beyond = server.papers(author="Serial", limit=100, offset=500)

    assert first["total"] == 130
    assert first["returned"] == 100
    assert first["truncated"] is True
    assert "offset=100" in first["hint"]
    assert second["total"] == 130
    assert second["returned"] == 30
    assert second["truncated"] is False
    assert "hint" not in second
    assert [paper["doc_id"] for paper in first["papers"] + second["papers"]] == seeded
    assert beyond["papers"] == []
    assert beyond["returned"] == 0
    assert beyond["truncated"] is False


def test_papers_exact_author_refinement_sees_past_the_old_fetch_cap(
    fake_index: FakeIndex,
) -> None:
    _seed_papers(fake_index, 120, "Funkenhauer", "funkenhauer")
    template = fake_index._paper_records["doc-alpha"]
    fake_index._paper_records["doc-funke"] = replace(
        template,
        document=replace(template.document, doc_id="doc-funke", title="Zuletzt", authors=["Funke"]),
    )

    response = server.papers(author="Funke")

    assert [paper["doc_id"] for paper in response["papers"]] == ["doc-funke"]
    assert response["total"] == 1
    assert "author_match" not in response


def test_papers_prefers_exact_author_name_or_last_name(fake_index: FakeIndex) -> None:
    alpha = fake_index._paper_records["doc-alpha"]
    beta = fake_index._paper_records["doc-beta"]
    fake_index._paper_records["doc-alpha"] = replace(
        alpha,
        document=replace(alpha.document, authors=["Funke"]),
    )
    fake_index._paper_records["doc-beta"] = replace(
        beta,
        document=replace(beta.document, authors=["Funken"]),
    )

    exact = server.papers(author="Funke")
    fallback = server.papers(author="Fun")

    assert [paper["doc_id"] for paper in exact["papers"]] == ["doc-alpha"]
    assert exact["total"] == 1
    assert "author_match" not in exact
    assert {paper["doc_id"] for paper in fallback["papers"]} == {"doc-alpha", "doc-beta"}
    assert fallback["author_match"] == "substring"


def test_papers_doc_ids_return_source_receipts(fake_index: FakeIndex) -> None:
    response = server.papers(doc_ids=["doc-alpha", "doc-gamma"])

    assert [paper["doc_id"] for paper in response["papers"]] == ["doc-alpha", "doc-gamma"]
    assert response["papers"][0]["source"] == {
        "pdf_sha256": "sha-alpha",
        "page_count": 2,
        "route": "native",
        "recipe_version": "fake-recipe-v1",
    }
    assert response["meta"]["profile"] == "fake-contract-v1"


def test_papers_reports_ocr_quality_note(fake_index: FakeIndex) -> None:
    response = server.papers(title="evidence")

    assert response["papers"][0]["route"] == "ocr"
    assert response["papers"][0]["text_quality"] == (
        "OCR-derived text layer: digits and symbols may be garbled; verify numbers against "
        "the page witness"
    )


def test_papers_rejects_invalid_year(fake_index: FakeIndex) -> None:
    response = server.papers(year="2021")

    assert "year must be an integer" in response["error"]


def test_d5_api_predecessor_returns_a_clear_payload(tmp_path: Path) -> None:
    index_path = tmp_path / "pre-d5-index"
    index_path.mkdir()
    server.configure_index(index_path, factory=lambda _path: PreD5FakeIndex())

    # A plain search must keep working on a pre-D5 API (2026-08-21 regression); only the
    # D5-specific filters and tools degrade with the clear message.
    plain = server.search("attention")
    assert "error" not in plain and "hits" in plain
    assert (
        server.search("attention", section="method")["error"]
        == "search API predates D5 — upgrade belegwerk-search"
    )
    assert server.papers()["error"] == "search API predates D5 — upgrade belegwerk-search"
    assert server.papers(author="Ada")["error"] == (
        "search API predates D5 — upgrade belegwerk-search"
    )
    assert server.read("doc-alpha", chunk_id="alpha-abstract", with_geometry=True)["error"] == (
        "search API predates D5 — upgrade belegwerk-search"
    )
    assert (
        server.cite("doc-alpha", "Attention decays after novelty fades.", with_geometry=True)[
            "error"
        ]
        == "search API predates D5 — upgrade belegwerk-search"
    )


def test_read_chunk_includes_context_and_locator(fake_index: FakeIndex) -> None:
    chunk = fake_index.chunk("doc-alpha", "alpha-methods")
    response = server.read("doc-alpha", chunk_id="alpha-methods", context_chars=12)

    _assert_latency(response)
    assert response["text"] == fake_index.text(
        "doc-alpha",
        max(0, chunk.text_start - 12),
        min(fake_index.document("doc-alpha").text_len, chunk.text_end + 12),
    )
    assert response["window_start"] == max(0, chunk.text_start - 12)
    assert response["window_end"] == min(
        fake_index.document("doc-alpha").text_len, chunk.text_end + 12
    )
    assert response["text_start"] == chunk.text_start
    assert response["text_end"] == chunk.text_end
    assert response["selection_start"] == chunk.text_start
    assert response["selection_end"] == chunk.text_end
    assert response["selection_text"] == chunk.text
    assert response["pages"] == [0]
    assert response["page_labels"] == ["1"]
    assert response["heading_path"] == ["Methods"]
    assert response["heading_path_available"] is True
    assert response["title"] == "Collective Attention Online"
    assert response["route"] == "native"


def test_read_range_includes_context_and_overlapping_locator(fake_index: FakeIndex) -> None:
    paper = fake_index._paper_records["doc-beta"]
    phrase = "evidence is shared"
    start = paper.text.index(phrase)
    end = start + len(phrase)
    response = server.read("doc-beta", start=start, end=end, context_chars=5)

    _assert_latency(response)
    assert response["text"] == paper.text[start - 5 : end + 5]
    assert response["text_start"] == start
    assert response["text_end"] == end
    assert response["selection_start"] == start
    assert response["selection_end"] == end
    assert response["selection_text"] == phrase
    assert response["pages"] == [0]
    assert response["page_labels"] == ["1"]
    assert response["heading_path"] == ["Summary"]
    assert response["heading_path_available"] == "inferred"
    assert response["route"] == "ocr"
    assert response["text_quality"] == (
        "OCR-derived text layer: digits and symbols may be garbled; verify numbers against "
        "the page witness"
    )


def test_read_context_sentences_overrides_character_context(fake_index: FakeIndex) -> None:
    response = server.read(
        "doc-alpha", chunk_id="alpha-methods", context_chars=0, context_sentences=1
    )

    assert response["window_start"] < response["text_start"]
    assert response["window_end"] >= response["text_end"]
    assert response["text"].startswith("Methods")
    assert response["text"].endswith("networks.")


def test_section_read_snaps_midword_start_and_accepts_zero_sentence_context(
    fake_index: FakeIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_sections = fake_index.sections

    def sections(doc_id: str) -> list[object]:
        return [
            replace(item, text_start=item.text_start + 1) if item.index == 1 else item
            for item in original_sections(doc_id)
        ]

    monkeypatch.setattr(fake_index, "sections", sections)
    paper = fake_index._paper_records["doc-beta"]
    expected_start = paper.text.index("Crème brûlée")
    response = server.read("doc-beta", section=1, context_sentences=0)

    assert response["text_start"] == expected_start
    assert response["selection_start"] == expected_start
    assert response["text"].startswith("Crème brûlée")
    assert response["text"] == paper.text[expected_start : response["text_end"]]
    assert not response["selection_text"].startswith("iscussion")


def test_outline_normalises_number_spliced_into_heading(
    fake_index: FakeIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_sections = fake_index.sections

    def sections(doc_id: str) -> list[object]:
        return [
            replace(item, heading_path=["Die Wende zum äußeren 11.1.1 Sinn"])
            if item.index == 2
            else item
            for item in original_sections(doc_id)
        ]

    monkeypatch.setattr(fake_index, "sections", sections)
    result = server.outline("doc-alpha")

    section = result["sections"][2]
    assert section["heading_path"] == ["Die Wende zum äußeren 11.1.1 Sinn"]
    assert section["heading_normalised"] == "11.1.1 Die Wende zum äußeren Sinn"
    # heading_normalised is the section's OWN heading (the deepest one) and is always
    # reported, unchanged where no number was spliced in.
    for other in result["sections"]:
        if other["heading_path"]:
            assert other["heading_normalised"] == _normalised(other["heading_path"][-1])


def _normalised(heading: str) -> str:
    return server._normalised_heading(heading)


def test_sentence_context_stops_at_three_thousand_character_cap() -> None:
    text = ("A sentence. " * 400) + "Selection."

    class TextOnlyIndex:
        def text(self, _doc_id: str, start: int, end: int) -> str:
            return text[start:end]

    start = len(text) - len("Selection.")
    window_start, window_end = server._sentence_window(
        TextOnlyIndex(), "doc", len(text), start, len(text), 10
    )

    assert start - window_start <= 3000
    assert window_end == len(text)


def test_read_range_uses_the_locator_at_the_requested_repeated_offset(
    fake_index: FakeIndex,
) -> None:
    paper = fake_index._paper_records["doc-gamma"]
    phrase = "Repeated range."
    first_start = paper.text.index(phrase)
    second_start = paper.text.index(phrase, first_start + 1)

    response = server.read(
        "doc-gamma",
        start=second_start,
        end=second_start + len(phrase),
        context_chars=0,
    )

    _assert_latency(response)
    assert [locator.pages for locator in fake_index.find_quote("doc-gamma", phrase)] == [
        [0],
        [3],
    ]
    assert response["pages"] == [3]
    assert response["page_labels"] == ["4"]
    assert response["selection_text"] == phrase
    assert response["heading_path"] == ["Note", "Multi-range material"]
    assert response["heading_path_available"] == "inferred"
    assert fake_index.calls["search"] == 0

    outside = server.read("doc-gamma", start=0, end=1, context_chars=0)
    assert outside["heading_path"] == []
    assert outside["heading_path_available"] is False


def test_read_preserves_non_contiguous_public_chunk_text(fake_index: FakeIndex) -> None:
    chunk = fake_index.chunk("doc-gamma", "gamma-multirange")

    response = server.read("doc-gamma", chunk_id="gamma-multirange", context_chars=0)

    _assert_latency(response)
    assert response["text"] == fake_index.text("doc-gamma", chunk.text_start, chunk.text_end)
    assert response["selection_text"] == "Lead sentence.\n\nTail sentence."
    assert response["selection_text"] != response["text"]
    assert response["pages"] == [4]
    assert response["page_labels"] == ["5"]
    assert response["heading_path_available"] is True


def test_read_with_geometry_round_trips_source_and_geometry(fake_index: FakeIndex) -> None:
    response = server.read("doc-gamma", chunk_id="gamma-note", with_geometry=True)

    assert response["source"] == {
        "pdf_sha256": "sha-gamma",
        "page_count": 5,
        "route": "native",
        "recipe_version": "fake-recipe-v1",
    }
    assert response["geometry"] == {"pages": []}
    assert fake_index.calls["locate"] == 1


def test_cite_with_geometry_round_trips_exact_locators(fake_index: FakeIndex) -> None:
    response = server.cite("doc-alpha", "Attention decays after novelty fades.", with_geometry=True)

    assert response["source"] == {
        "pdf_sha256": "sha-alpha",
        "page_count": 2,
        "route": "native",
        "recipe_version": "fake-recipe-v1",
    }
    assert response["locators"][0]["page_labels"] == ["2"]
    assert response["locators"][0]["geometry"] == {"pages": [{"page_index": 1, "rects": []}]}
    assert fake_index.calls["locate"] == 1


def test_read_and_cite_return_source_and_profile_without_geometry(fake_index: FakeIndex) -> None:
    reading = server.read("doc-gamma", chunk_id="gamma-note")
    citation = server.cite("doc-gamma", "Repeated range.")

    expected_source = {
        "pdf_sha256": "sha-gamma",
        "page_count": 5,
        "route": "native",
        "recipe_version": "fake-recipe-v1",
    }
    assert reading["source"] == expected_source
    assert citation["source"] == expected_source
    assert reading["meta"]["profile"] == "fake-contract-v1"
    assert citation["meta"]["profile"] == "fake-contract-v1"
    assert fake_index.calls["locate"] == 0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({}, "provide chunk_id or both start and end"),
        ({"chunk_id": "alpha-abstract", "start": 0, "end": 2}, "choose chunk_id"),
        ({"start": 2}, "provide chunk_id or both start and end"),
        ({"start": 10, "end": 2}, "range must satisfy"),
        ({"start": 0, "end": 2, "context_chars": -1}, "context_chars"),
    ],
)
def test_read_rejects_ambiguous_or_invalid_ranges(
    fake_index: FakeIndex, kwargs: dict[str, Any], message: str
) -> None:
    response = server.read("doc-alpha", **kwargs)

    _assert_latency(response)
    assert message in response["error"]


def test_cite_exact_quote_has_verified_page_and_item_key(fake_index: FakeIndex) -> None:
    response = server.cite("doc-alpha", "Attention decays after novelty fades.")

    _assert_latency(response)
    assert response["found"] is True
    assert response["status"] == "verified"
    assert response["item_key"] == "ALPHA1"
    assert response["route"] == "native"
    assert response["locators"] == [
        {
            "text_start": fake_index._paper_records["doc-alpha"].text.index("Attention decays"),
            "text_end": fake_index._paper_records["doc-alpha"].text.index("Attention decays")
            + len("Attention decays after novelty fades."),
            "pages": [1],
            "page_labels": ["2"],
            "exact": True,
        }
    ]
    assert "(2021), p. 2" in response["citation"]
    assert "Müller" in response["citation"]


def test_cite_reports_normalised_match(fake_index: FakeIndex) -> None:
    response = server.cite("doc-beta", "Creme brulee evidence survives irregular spacing.")

    _assert_latency(response)
    assert response["found"] is True
    assert response["route"] == "ocr"
    assert response["text_quality"] == (
        "OCR-derived text layer: digits and symbols may be garbled; verify numbers against "
        "the page witness"
    )
    assert response["locators"][0]["exact"] is False
    assert response["locators"][0]["pages"] == [2]
    assert response["locators"][0]["page_labels"] == ["3"]
    assert response["status"] == "verified"
    assert "(2020), p. 3" in response["citation"]


def test_cite_never_invents_a_page(fake_index: FakeIndex) -> None:
    response = server.cite("doc-gamma", "An unpaginated archival fragment has no page map.")

    _assert_latency(response)
    assert response["found"] is True
    assert response["locators"][0]["pages"] == []
    assert response["locators"][0]["page_labels"] == []
    assert response["citation"] is None
    assert response["item_key"] is None
    assert response["status"] == "unpaginated"


def test_cite_expected_range_selects_the_second_repeated_occurrence(fake_index: FakeIndex) -> None:
    paper = fake_index._paper_records["doc-gamma"]
    quote = "Repeated range."
    first_start = paper.text.index(quote)
    second_start = paper.text.index(quote, first_start + 1)

    response = server.cite(
        "doc-gamma",
        quote,
        expected_start=second_start,
        expected_end=second_start + len(quote),
    )

    assert response["found"] is True
    assert response["locators"] == [
        {
            "text_start": second_start,
            "text_end": second_start + len(quote),
            "pages": [3],
            "page_labels": ["4"],
            "exact": True,
        }
    ]
    assert response["citation"] == "Unknown author (n.d.), p. 4"
    assert response["status"] == "verified"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"expected_start": 10}, "must be supplied together"),
        ({"expected_end": 10}, "must be supplied together"),
        ({"expected_start": -1, "expected_end": 10}, "expected range must satisfy"),
        ({"expected_start": 10, "expected_end": 9}, "expected range must satisfy"),
        ({"expected_start": 0, "expected_end": 10_000}, "within the document text"),
    ],
)
def test_cite_rejects_incomplete_or_invalid_expected_ranges(
    fake_index: FakeIndex, kwargs: dict[str, int], message: str
) -> None:
    response = server.cite("doc-gamma", "Repeated range.", **kwargs)

    assert message in response["error"]


def test_cite_expected_range_mismatch_cannot_cite_a_different_occurrence(
    fake_index: FakeIndex,
) -> None:
    paper = fake_index._paper_records["doc-gamma"]
    quote = "Repeated range."
    first_start = paper.text.index(quote)

    mismatched = server.cite(
        "doc-gamma",
        quote,
        expected_start=first_start + 1,
        expected_end=first_start + len(quote) + 1,
    )
    backward_compatible = server.cite("doc-gamma", quote)

    assert mismatched["found"] is False
    assert mismatched["locators"] == []
    assert "occurrence_mismatch" in mismatched
    assert mismatched["status"] == "occurrence_mismatch"
    assert mismatched["source"]["pdf_sha256"] == "sha-gamma"
    assert mismatched["meta"]["profile"] == "fake-contract-v1"
    assert backward_compatible["status"] == "ambiguous"
    assert backward_compatible["citation"] is None
    assert "expected_start and expected_end are required" in backward_compatible["citation_error"]
    assert [locator["pages"] for locator in backward_compatible["locators"]] == [[0], [3]]


def test_cite_expected_containing_range_widens_to_unique_quote(fake_index: FakeIndex) -> None:
    paper = fake_index._paper_records["doc-alpha"]
    quote = "Attention decays after novelty fades."
    quote_start = paper.text.index(quote)

    response = server.cite(
        "doc-alpha",
        quote,
        expected_start=quote_start - 5,
        expected_end=quote_start + len(quote) + 5,
    )

    assert response["status"] == "verified"
    assert response["range_widened"] is True
    assert response["locators"][0]["text_start"] == quote_start
    assert response["locators"][0]["text_end"] == quote_start + len(quote)


def test_cite_expected_range_rejects_two_occurrences_inside_range(fake_index: FakeIndex) -> None:
    paper = fake_index._paper_records["doc-gamma"]
    quote = "Repeated range."
    first_start = paper.text.index(quote)
    second_start = paper.text.index(quote, first_start + 1)

    response = server.cite(
        "doc-gamma",
        quote,
        expected_start=first_start,
        expected_end=second_start + len(quote),
    )

    assert response["status"] == "occurrence_mismatch"
    assert response["found"] is False
    assert f"[{first_start}, {first_start + len(quote)})" in response["occurrence_mismatch"]
    assert f"[{second_start}, {second_start + len(quote)})" in response["occurrence_mismatch"]


def test_cite_mismatch_reports_the_actual_locator(fake_index: FakeIndex) -> None:
    paper = fake_index._paper_records["doc-alpha"]
    quote = "Attention decays after novelty fades."
    actual_start = paper.text.index(quote)
    expected_start = actual_start + 1
    expected_end = actual_start + len(quote) + 1

    response = server.cite(
        "doc-alpha", quote, expected_start=expected_start, expected_end=expected_end
    )

    assert response["status"] == "occurrence_mismatch"
    assert response["occurrence_mismatch"] == (
        f"quote was found at [{actual_start}, {actual_start + len(quote)}), "
        f"not at the expected range [{expected_start}, {expected_end})"
    )


def test_trace_views_appendix_shape_and_both_id_filter(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    trace_id = "trace-views"
    reading = server.read("doc-alpha", chunk_id="alpha-results", trace_id=trace_id)
    server.cite(
        "doc-alpha",
        "Attention decays after novelty fades.",
        expected_start=reading["text_start"],
        expected_end=reading["text_end"],
        trace_id=trace_id,
    )
    _log_entries(tmp_path / "logs" / "door", 2)
    session_id = reading["meta"]["session_id"]

    counts = server.trace(trace_id=trace_id, view="counts")
    verified = server.trace(trace_id=trace_id, view="verified")
    appendix = server.trace(trace_id=trace_id, session_id=session_id, view="appendix_b")

    assert set(counts) == {"counts", "meta"}
    assert set(verified) == {"quotes_verified", "meta"}
    assert appendix["appendix_b"].startswith("```jsonl\n")
    assert appendix["appendix_b"].endswith("\n```")
    record = json.loads(appendix["appendix_b"].splitlines()[1])
    assert set(record) == {
        "id",
        "doc_id",
        "chunk_id",
        "text_start",
        "text_end",
        "quote",
        "pages",
        "page_labels",
        "supports",
        "read_args",
        "cite_args",
    }
    assert record["id"] == "E01"
    assert record["chunk_id"] is None
    assert record["read_args"]["chunk_id"] == "alpha-results"
    assert record["cite_args"]["expected_start"] == reading["text_start"]


def test_trace_views_cap_large_output_and_return_cursor(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    trace_id = "trace-large"
    for _ in range(100):
        server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id=trace_id)
    _log_entries(tmp_path / "logs" / "door", 100)

    for view, key in (
        ("full", "papers_surfaced"),
        ("verified", "quotes_verified"),
        ("appendix_b", "appendix_b"),
    ):
        response = server.trace(trace_id=trace_id, view=view)
        value = response[key]
        assert len(json.dumps(value, ensure_ascii=False, separators=(",", ":"))) <= 30_000
        assert response["truncated"] is True
        assert isinstance(response["next_offset"], int)


def test_cite_not_found_still_reports_latency(fake_index: FakeIndex) -> None:
    response = server.cite("doc-alpha", "words absent from this paper")

    assert response["found"] is False
    assert response["locators"] == []
    assert response["status"] == "not_found"
    assert response["source"] == {
        "pdf_sha256": "sha-alpha",
        "page_count": 2,
        "route": "native",
        "recipe_version": "fake-recipe-v1",
    }
    assert response["meta"]["profile"] == "fake-contract-v1"
    _assert_latency(response)


@pytest.mark.parametrize("tool", ["search", "read", "cite", "papers"])
def test_missing_index_is_a_clear_payload(tmp_path: Path, tool: str) -> None:
    missing = tmp_path / "does-not-exist"
    server.configure_index(missing, factory=lambda _path: FakeIndex())

    if tool == "search":
        response = server.search("attention")
    elif tool == "read":
        response = server.read("doc-alpha", chunk_id="alpha-abstract")
    elif tool == "papers":
        response = server.papers(author="Ada")
    else:
        response = server.cite("doc-alpha", "attention")

    assert response["error"] == f"index not found at {missing}"
    _assert_latency(response)


def _median_ms(operation: Callable[[], object], repeats: int = 100) -> float:
    samples = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        operation()
        samples.append((time.perf_counter_ns() - started) / 1_000_000)
    return statistics.median(samples)


@pytest.mark.parametrize("tool", ["search", "read", "cite", "papers"])
def test_door_overhead_is_at_most_twenty_ms(fake_index: FakeIndex, tool: str) -> None:
    if tool == "search":

        def index_operation() -> object:
            return fake_index.search("attention", limit=2)

        def door_operation() -> object:
            return server.search("attention", limit=2)

    elif tool == "read":
        chunk = fake_index.chunk("doc-alpha", "alpha-methods")

        def index_operation() -> object:
            document = fake_index.document("doc-alpha")
            fake_index.chunk("doc-alpha", "alpha-methods")
            return fake_index.text(
                "doc-alpha",
                max(0, chunk.text_start - 5),
                min(document.text_len, chunk.text_end + 5),
            )

        def door_operation() -> object:
            return server.read("doc-alpha", chunk_id="alpha-methods", context_chars=5)

    elif tool == "papers":

        def index_operation() -> object:
            return fake_index.papers(author="Ada")

        def door_operation() -> object:
            return server.papers(author="Ada")

    else:

        def index_operation() -> object:
            fake_index.document("doc-alpha")
            return fake_index.find_quote("doc-alpha", "Attention decays after novelty fades.")

        def door_operation() -> object:
            return server.cite("doc-alpha", "Attention decays after novelty fades.")

    direct_ms = _median_ms(index_operation)
    door_ms = _median_ms(door_operation)
    assert door_ms - direct_ms <= 20, (
        f"{tool} door overhead was {door_ms - direct_ms:.3f} ms "
        f"(door {door_ms:.3f} ms, index {direct_ms:.3f} ms)"
    )


def test_authors_label_handles_zotero_author_records() -> None:
    from belegwerk_door.server import _authors_label

    assert _authors_label([{"lastName": "Schulte", "firstName": "Peter"}]) == "Schulte"
    assert (
        _authors_label([{"lastName": "Green", "firstName": "E. J."}, {"lastName": "Schulte"}])
        == "Green & Schulte"
    )
    assert _authors_label(["Müller", "Meier", "Huber"]) == "Müller et al."


def test_failing_fallback_is_recorded_not_silent(fake_index: FakeIndex) -> None:
    """A hybrid leg that raises must not look like 'no fallback was attempted'."""
    original = fake_index.search

    def search(query: str, **kwargs: object) -> list:
        if kwargs.get("mode") == "hybrid":
            raise RuntimeError("embedding provider unavailable")
        return original(query, **kwargs)

    fake_index.search = search  # type: ignore[method-assign]
    try:
        response = server.search("zzzznotaword", mode="lexical")
    finally:
        fake_index.search = original  # type: ignore[method-assign]

    assert response["hits"] == []
    assert response["fallback"] == "hybrid-failed"
    assert "hybrid re-run failed" in response["hint"]
    assert response["meta"]["fallback_error"].startswith("embedding provider unavailable")


# --- Twin editions (CONTRACT-B §B.7 V4) ------------------------------------------------


@pytest.fixture
def twin_index(tmp_path: Path) -> TwinFakeIndex:
    index_path = tmp_path / "twin-index"
    index_path.mkdir()
    index = TwinFakeIndex()
    server.configure_index(index_path, factory=lambda _path: index)
    return index


def test_search_collapses_the_lower_ranked_edition(twin_index: TwinFakeIndex) -> None:
    """doc-edition-a ranks first, an untwinned paper sits between: the higher-ranked one stays."""
    response = server.search("Wiederholung", mode="lexical", limit=10)

    doc_ids = [hit["doc_id"] for hit in response["hits"]]
    assert doc_ids == ["doc-edition-a", "doc-delta"]
    assert response["collapsed"] == [
        {"doc_id": "doc-edition-b", "in_favour_of": "doc-edition-a", "containment": 0.79}
    ]
    assert response["documents"]["doc-edition-a"]["also_in"] == {
        "doc_id": "doc-edition-b",
        "year": 2020,
        "doi": "10.1000/moral-18",
        "containment": 0.86,
        "edition_of_record": True,
    }
    assert "doc-edition-b" not in response["documents"]


def test_search_without_collapsing_returns_todays_ranking(twin_index: TwinFakeIndex) -> None:
    response = server.search("Wiederholung", mode="lexical", limit=10, collapse_twins=False)

    assert [hit["doc_id"] for hit in response["hits"]] == [
        "doc-edition-a",
        "doc-delta",
        "doc-edition-b",
    ]
    assert "collapsed" not in response
    # The markers stay: a caller who asked for both editions still needs to know they are
    # twins (decision of 2026-08-24). Only the collapsing is switchable.
    assert response["documents"]["doc-edition-a"]["also_in"]["doc_id"] == "doc-edition-b"
    assert response["documents"]["doc-edition-b"]["also_in"]["doc_id"] == "doc-edition-a"
    assert "also_in" not in response["documents"]["doc-delta"]


def test_adjacent_editions_keep_the_edition_of_record(twin_index: TwinFakeIndex) -> None:
    """Rank 1 and rank 2 are a coin toss between two editions — the one of record wins."""
    uncollapsed = server.search("Aufgabenplan", mode="lexical", limit=10, collapse_twins=False)
    assert [hit["doc_id"] for hit in uncollapsed["hits"]] == ["doc-edition-a", "doc-edition-b"]

    response = server.search("Aufgabenplan", mode="lexical", limit=10)

    assert [hit["doc_id"] for hit in response["hits"]] == ["doc-edition-b"]
    assert response["collapsed"] == [
        {"doc_id": "doc-edition-a", "in_favour_of": "doc-edition-b", "containment": 0.86}
    ]
    assert response["documents"]["doc-edition-b"]["also_in"]["doc_id"] == "doc-edition-a"
    assert response["documents"]["doc-edition-b"]["also_in"]["edition_of_record"] is False


def test_untwinned_document_is_untouched(twin_index: TwinFakeIndex) -> None:
    response = server.search("Testkollektiv", mode="lexical", limit=10)

    assert [hit["doc_id"] for hit in response["hits"]] == ["doc-delta"]
    assert "collapsed" not in response
    assert "also_in" not in response["documents"]["doc-delta"]


def test_several_chunks_of_one_document_all_survive(twin_index: TwinFakeIndex) -> None:
    """Collapsing is between documents, never between the chunks of one document."""
    response = server.search("Lernprojekt", mode="lexical", limit=10)

    kept = [hit["doc_id"] for hit in response["hits"]]
    assert kept.count("doc-edition-a") == 2
    assert "doc-edition-b" not in kept


def test_papers_marks_twins_and_collapses_nothing(twin_index: TwinFakeIndex) -> None:
    response = server.papers(author="Example")

    returned = {paper["doc_id"]: paper for paper in response["papers"]}
    assert set(returned) == {"doc-edition-a", "doc-edition-b"}
    assert returned["doc-edition-a"]["also_in"]["doc_id"] == "doc-edition-b"
    assert returned["doc-edition-b"]["also_in"]["doc_id"] == "doc-edition-a"
    assert "collapsed" not in response


def test_read_and_cite_record_the_other_edition(twin_index: TwinFakeIndex) -> None:
    quote = "Der Aufgabenplan nennt die Schritte des Lernprojekts."
    reading = server.read("doc-edition-a", chunk_id="doc-edition-a-wert")
    citation = server.cite("doc-edition-a", quote)

    assert reading["also_in"]["doc_id"] == "doc-edition-b"
    assert reading["also_in"]["year"] == 2020
    assert citation["also_in"]["doc_id"] == "doc-edition-b"
    # Locators, pages and the citation itself are untouched by the marker.
    assert citation["citation"] == "Alex Example (2012), p. 2"
    assert citation["locators"][0]["pages"] == [1]
    assert reading["pages"] == [1]

    untwinned = server.read("doc-delta", chunk_id="doc-delta-note")
    assert "also_in" not in untwinned


def test_witness_records_the_other_edition(twin_index: TwinFakeIndex) -> None:
    response = server.witness("doc-edition-a", quote="Missing quotation.")

    assert response["status"] == "not_found"
    assert response["also_in"]["doc_id"] == "doc-edition-b"


def test_a_third_edition_is_named_not_hidden() -> None:
    """A twin group of three: also_in names one edition and lists the rest."""
    from belegwerk_door.twins import _also_in, _twins_cache

    class ThreeEditions:
        @staticmethod
        def twins(doc_id: str) -> list[Twin]:
            return [
                Twin("doc-2020", "Lernprojekt", 2020, "10.1/x", [], 100, 0.80, True),
                Twin("doc-2016", "Lernprojekt", 2016, None, [], 100, 0.90, False),
            ]

    _twins_cache.clear()
    try:
        marker = _also_in(ThreeEditions(), "doc-2012")
    finally:
        _twins_cache.clear()

    assert marker["doc_id"] == "doc-2020"
    assert marker["edition_of_record"] is True
    assert marker["others"] == ["doc-2016"]


def test_v4_api_predecessor_behaves_exactly_as_before(tmp_path: Path) -> None:
    index_path = tmp_path / "pre-v4-index"
    index_path.mkdir()
    server.configure_index(index_path, factory=lambda _path: PreV4FakeIndex())

    response = server.search("Wiederholung", mode="lexical", limit=10)

    assert [hit["doc_id"] for hit in response["hits"]] == [
        "doc-edition-a",
        "doc-delta",
        "doc-edition-b",
    ]
    assert "collapsed" not in response
    assert all("also_in" not in entry for entry in response["documents"].values())
    assert "also_in" not in server.read("doc-edition-a", chunk_id="doc-edition-a-wert")
    assert "also_in" not in server.papers(author="Example")["papers"][0]


def test_twin_lookups_are_cached_per_index(twin_index: TwinFakeIndex) -> None:
    server.search("Wiederholung", mode="lexical", limit=10)
    after_first = twin_index.calls["twins"]
    server.search("Wiederholung", mode="lexical", limit=10)

    assert after_first > 0
    assert twin_index.calls["twins"] == after_first


# --- Printed pages (CONTRACT-B §B.7 V5) ------------------------------------------------


@pytest.fixture
def paginated_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PaginatedFakeIndex:
    index_path = tmp_path / "paginated-index"
    index_path.mkdir()
    # As in conftest's fake_index: a developer's BW_DOOR_LOG=off must not silently disable
    # the log the trace tests assert on (that trap cost ten tests on 2026-08-25).
    monkeypatch.delenv("BW_DOOR_LOG", raising=False)
    index = PaginatedFakeIndex()
    server.configure_index(index_path, factory=lambda _path: index)
    return index


def test_search_and_read_report_the_printed_folio(paginated_index: PaginatedFakeIndex) -> None:
    """doc-alpha prints 1428-1429; the PDF positions 1 and 2 are not those numbers."""
    response = server.search("Attention decays", mode="lexical", limit=5)
    hit = response["hits"][0]

    assert hit["pages"] == [1]
    assert hit["page_labels"] == ["2"]
    assert hit["printed_pages"] == ["1429"]

    reading = server.read("doc-alpha", chunk_id="alpha-results")
    assert reading["pages"] == [1]
    assert reading["printed_pages"] == ["1429"]

    # One entry per page, in the same order: a range spanning both pages of the paper.
    whole = server.read("doc-alpha", start=0, end=paginated_index.document("doc-alpha").text_len)
    assert whole["pages"] == [0, 1]
    assert whole["page_labels"] == ["1", "2"]
    assert whole["printed_pages"] == ["1428", "1429"]


def test_a_page_outside_the_high_band_reads_as_null(paginated_index: PaginatedFakeIndex) -> None:
    """doc-beta's band holds page 0 only: page 2 has no recoverable printed number."""
    reading = server.read("doc-beta", chunk_id="beta-discussion")

    assert reading["pages"] == [2]
    assert reading["page_labels"] == ["3"]
    assert reading["printed_pages"] == [None]

    outlined = server.outline("doc-beta")
    assert outlined["sections"][0]["printed_pages"] == ["S174"]
    assert outlined["sections"][1]["printed_pages"] == [None]


def test_cite_names_the_printed_page(paginated_index: PaginatedFakeIndex) -> None:
    response = server.cite("doc-alpha", "Attention decays after novelty fades.")

    assert response["citation"] == "Ada Müller & Ben Rossi (2021), p. 1429"
    assert response["citation_error"] is None
    assert response["status"] == "verified"
    assert response["locators"][0]["page_labels"] == ["2"]
    assert response["locators"][0]["printed_pages"] == ["1429"]
    assert "pdf_page" not in response


def test_cite_refuses_to_invent_a_page(paginated_index: PaginatedFakeIndex) -> None:
    """The PDF position is never dressed up as a printed page — the citation loses the page."""
    quote = "Crème brûlée evidence   survives irregular spacing."
    response = server.cite("doc-beta", quote)

    assert response["citation"] == "Cora Dupont (2020)"
    assert response["citation_error"] == (
        "the cited page carries no recoverable printed number; the PDF position is 3"
    )
    assert response["pdf_page"] == 3
    assert response["status"] == "verified"
    assert response["locators"][0]["printed_pages"] == [None]


def test_a_quote_without_any_page_is_still_unpaginated(
    paginated_index: PaginatedFakeIndex,
) -> None:
    response = server.cite("doc-gamma", "An unpaginated archival fragment has no page map.")

    assert response["citation"] is None
    assert response["citation_error"] == "quote found, but no page was verified"
    assert response["status"] == "unpaginated"
    assert response["locators"][0]["printed_pages"] == []


def test_tables_and_witness_carry_the_printed_folio(
    paginated_index: PaginatedFakeIndex,
) -> None:
    listed = server.tables("doc-alpha")
    assert listed["tables"][0]["pages"] == [1]
    assert listed["tables"][0]["printed_pages"] == ["1429"]

    read_table = server.table("doc-alpha", 0, row="SDO", column="Dom")
    assert read_table["pages"] == [1]
    assert read_table["printed_pages"] == ["1429"]
    assert read_table["cells"][0]["pages"] == [1]
    assert read_table["cells"][0]["printed_pages"] == ["1429"]

    rendered = server.witness("doc-alpha", table=0, row="SDO", column="Dom")
    assert rendered["pages"][0]["printed_pages"] == ["1429"]
    assert rendered["selection"]["cells"][0]["printed_pages"] == ["1429"]


# --- The singular page_label is gone (CONTRACT-B §B.7 V6) ------------------------------


def test_the_door_never_emits_the_singular_page_label(
    paginated_index: PaginatedFakeIndex,
) -> None:
    """Every structural record names the folio; page_index + 1 is never dressed up as one."""
    listed = server.tables("doc-alpha")
    read_table = server.table("doc-alpha", 0, row="SDO", column="Dom")
    cells = server.witness("doc-alpha", table=0, row="SDO", column="Dom")
    spanned = server.witness("doc-alpha", chunk_id="alpha-results")

    assert listed["tables"][0]["pages"] == [1]
    assert listed["tables"][0]["printed_pages"] == ["1429"]
    assert read_table["pages"] == [1]
    assert read_table["printed_pages"] == ["1429"]
    assert read_table["cells"][0]["pages"] == [1]
    assert read_table["cells"][0]["printed_pages"] == ["1429"]
    assert cells["selection"]["cells"][0]["printed_pages"] == ["1429"]
    assert spanned["pages"][0]["page_index"] == 1
    assert spanned["pages"][0]["printed_pages"] == ["1429"]
    for response in (listed, read_table, cells, spanned):
        assert not _has_key(response, "page_label")


def test_a_table_page_outside_the_band_reports_a_null_folio(
    paginated_index: PaginatedFakeIndex,
) -> None:
    """doc-beta's table sits on PDF page 2; its band holds page 0, so no folio is recoverable.

    The reported folio is null — the position (which would read as "3") is never substituted.
    """
    listed = server.tables("doc-beta")
    read_table = server.table("doc-beta", 0, row="SDO", column="Dom")
    rendered = server.witness("doc-beta", table=0, row="SDO", column="Dom")

    assert listed["tables"][0]["pages"] == [2]
    assert listed["tables"][0]["printed_pages"] == [None]
    assert read_table["pages"] == [2]
    assert read_table["printed_pages"] == [None]
    assert read_table["cells"][0]["pages"] == [2]
    assert read_table["cells"][0]["printed_pages"] == [None]
    assert rendered["pages"][0]["page_index"] == 2
    assert rendered["pages"][0]["printed_pages"] == [None]
    assert rendered["selection"]["cells"][0]["printed_pages"] == [None]
    for response in (listed, read_table, rendered):
        assert not _has_key(response, "page_label")


def test_v6_predecessor_lacks_the_printed_field_instead_of_guessing(fake_index: FakeIndex) -> None:
    """On a build without §B.7 V5 the records carry no printed field at all — and still no
    page_label, so nothing offers page_index + 1 to a caller looking for a printed page."""
    listed = server.tables("doc-alpha")
    read_table = server.table("doc-alpha", 0, row="SDO", column="Dom")
    rendered = server.witness("doc-alpha", table=0, row="SDO", column="Dom")

    assert listed["tables"][0]["pages"] == [1]
    assert rendered["pages"][0]["page_index"] == 1
    for response in (listed, read_table, rendered):
        assert not _has_key(response, "printed_pages")
        assert not _has_key(response, "page_label")


def test_v5_api_predecessor_behaves_exactly_as_before(fake_index: FakeIndex) -> None:
    """A search build without pagination() adds nothing and cites the PDF position as today."""
    response = server.search("Attention decays", mode="lexical", limit=5)
    assert "printed_pages" not in response["hits"][0]
    assert "printed_pages" not in server.read("doc-alpha", chunk_id="alpha-results")
    assert "printed_pages" not in server.outline("doc-alpha")["sections"][0]
    assert "printed_pages" not in server.table("doc-alpha", 0)["cells"][0]

    citation = server.cite("doc-alpha", "Attention decays after novelty fades.")
    assert citation["citation"] == "Ada Müller & Ben Rossi (2021), p. 2"
    assert citation["citation_error"] is None
    assert "printed_pages" not in citation["locators"][0]
    assert "pdf_page" not in citation


def test_pagination_lookups_are_cached_per_index(paginated_index: PaginatedFakeIndex) -> None:
    server.search("Attention", mode="lexical", limit=10)
    after_first = paginated_index.calls["pagination"]
    server.search("Attention", mode="lexical", limit=10)
    server.read("doc-alpha", chunk_id="alpha-results")

    assert after_first > 0
    assert paginated_index.calls["pagination"] == after_first


def _appendix_records(response: dict[str, Any]) -> list[dict[str, Any]]:
    body = response["appendix_b"].removeprefix("```jsonl\n").removesuffix("\n```")
    return [json.loads(line) for line in body.splitlines()]


def test_appendix_b_carries_the_printed_folio(
    paginated_index: PaginatedFakeIndex, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The register that gets transcribed into a note carries the folio, single and multi-page.

    doc-alpha is an offprint printing 1428-1429; its PDF positions are 1 and 2.
    """
    monkeypatch.delenv("BW_DOOR_LOG", raising=False)
    trace_id = "trace-appendix-folio"
    server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id=trace_id)
    server.cite(
        "doc-alpha",
        "We measured sharing across three networks.\n\nResults\n\n"
        "Attention decays after novelty fades.",
        trace_id=trace_id,
    )
    _log_entries(tmp_path / "logs" / "door", 2)

    records = _appendix_records(server.trace(trace_id=trace_id, view="appendix_b"))

    assert [record["id"] for record in records] == ["E01", "E02"]
    assert records[0]["pages"] == [1]
    assert records[0]["page_labels"] == ["2"]
    assert records[0]["printed_pages"] == ["1429"]
    # One entry per reported page, in the same order.
    assert records[1]["pages"] == [0, 1]
    assert records[1]["page_labels"] == ["1", "2"]
    assert records[1]["printed_pages"] == ["1428", "1429"]
    assert list(records[0]) == [
        "id",
        "doc_id",
        "chunk_id",
        "text_start",
        "text_end",
        "quote",
        "pages",
        "page_labels",
        "printed_pages",
        "supports",
        "read_args",
        "cite_args",
    ]


def test_appendix_b_reports_an_unrecoverable_folio_as_null(
    paginated_index: PaginatedFakeIndex, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """doc-beta's band holds page 0 only: the PDF position is never dressed up as a folio."""
    monkeypatch.delenv("BW_DOOR_LOG", raising=False)
    trace_id = "trace-appendix-null"
    server.cite(
        "doc-beta", "Crème brûlée evidence   survives irregular spacing.", trace_id=trace_id
    )
    _log_entries(tmp_path / "logs" / "door", 1)

    record = _appendix_records(server.trace(trace_id=trace_id, view="appendix_b"))[0]

    assert record["pages"] == [2]
    assert record["page_labels"] == ["3"]
    assert "printed_pages" in record
    assert record["printed_pages"] == [None]


def test_appendix_b_predecessor_emits_exactly_todays_fields(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    """A search build without pagination() leaves the record as it was, field for field."""
    trace_id = "trace-appendix-pre-v5"
    reading = server.read("doc-alpha", chunk_id="alpha-results", trace_id=trace_id)
    server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id=trace_id)
    _log_entries(tmp_path / "logs" / "door", 2)

    record = _appendix_records(server.trace(trace_id=trace_id, view="appendix_b"))[0]

    assert list(record) == [
        "id",
        "doc_id",
        "chunk_id",
        "text_start",
        "text_end",
        "quote",
        "pages",
        "page_labels",
        "supports",
        "read_args",
        "cite_args",
    ]
    assert record["pages"] == [1]
    assert record["page_labels"] == ["2"]
    assert record["read_args"]["chunk_id"] == "alpha-results"
    assert record["cite_args"]["quote"] == "Attention decays after novelty fades."
    assert reading["pages"] == [1]


def test_the_default_trace_view_also_carries_the_printed_folio(
    paginated_index: PaginatedFakeIndex, tmp_path: Path
) -> None:
    """BRIEF tells every session to call trace() before writing, and "full" is the default.

    If only appendix_b carried the folio, the summary a note is actually written from would
    still hand out the PDF position.
    """
    trace_id = "trace-full-folio"
    server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id=trace_id)
    _log_entries(tmp_path / "logs" / "door", 1)

    for view in ("full", "verified"):
        quote = server.trace(trace_id=trace_id, view=view)["quotes_verified"][0]
        assert quote["pages"] == [1], view
        assert quote["page_labels"] == ["2"], view
        assert quote["printed_pages"] == ["1429"], view


def test_the_default_trace_view_predates_pagination_unchanged(
    fake_index: FakeIndex, tmp_path: Path
) -> None:
    """A build without §B.7 V5 leaves the field out rather than inventing one."""
    trace_id = "trace-full-no-pagination"
    server.cite("doc-alpha", "Attention decays after novelty fades.", trace_id=trace_id)
    _log_entries(tmp_path / "logs" / "door", 1)

    quote = server.trace(trace_id=trace_id, view="full")["quotes_verified"][0]
    assert "printed_pages" not in quote


def test_geometry_pages_carry_no_page_label_either(
    paginated_index: PaginatedFakeIndex,
) -> None:
    """A read/cite geometry page rides inside a response that already cites the folio.

    Leaving the singular field there means one response says p. 1429 in its citation and
    offers a field called page_label reading "5" beside it — the adjacency §B.7 V6 exists
    to remove.
    """
    response = server.read("doc-alpha", start=0, end=20, with_geometry=True)

    assert not _has_key(response, "page_label")
    assert response["printed_pages"] == ["1428"]


def test_the_tally_survives_per_doc_and_all_terms() -> None:
    """Neither is a scope, and term_counts takes neither.

    Passing them through raised TypeError inside _term_tally, which returns [] rather
    than failing the search — so the tally vanished for exactly the searches that need
    it most: the ones where a caller has already noticed something is wrong
    (2026-08-29).
    """

    from belegwerk_door.tools_search import _term_tally

    seen: dict[str, object] = {}

    class Engine:
        def term_counts(self, query: str, **kwargs: object) -> tuple[object, ...]:
            seen.update(kwargs)
            if {"per_doc", "all_terms"} & set(kwargs):
                raise TypeError("term_counts takes neither")

            class Count:
                term = query
                chunks = 7

            return (Count(),)

    tally = _term_tally(
        Engine(),
        "Ichkraft",
        None,
        {"per_doc": 3, "all_terms": True, "section": "Methods"},
    )
    assert tally == [{"term": "Ichkraft", "chunks": 7}]
    assert seen == {"doc_ids": None, "section": "Methods"}
