from __future__ import annotations

import asyncio

import anyio
from mcp import ClientSession

from belegwerk_door import server


def test_in_process_protocol_contract() -> None:
    async def inspect_protocol() -> tuple[object, dict[str, object], object, object]:
        client_send, server_receive = anyio.create_memory_object_stream(0)
        server_send, client_receive = anyio.create_memory_object_stream(0)
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(
                server.mcp._mcp_server.run,
                server_receive,
                server_send,
                server.mcp._mcp_server.create_initialization_options(),
                True,
            )
            async with ClientSession(client_receive, client_send) as session:
                initialized = await session.initialize()
                listed = {tool.name: tool for tool in (await session.list_tools()).tools}
                first = await session.call_tool("instructions", {})
                second = await session.call_tool("instructions", {})
            tasks.cancel_scope.cancel()
        return initialized, listed, first.structuredContent, second.structuredContent

    initialized, tools, first, second = asyncio.run(inspect_protocol())

    assert initialized.instructions == server.mcp.instructions
    assert initialized.instructions is not None
    assert "Belegwerk is for what papers say" in initialized.instructions
    assert "first 2-3 unscoped searches" not in initialized.instructions
    assert "first 2–3 unscoped searches" not in initialized.instructions
    assert set(tools) == {
        "papers",
        "search",
        "read",
        "cite",
        "trace",
        "instructions",
        "tables",
        "table",
        "outline",
        "witness",
    }
    assert "hint" not in first["meta"]
    assert "hint" not in second["meta"]
    assert first["trace_id"] == second["trace_id"]

    for tool in tools.values():
        assert tool.annotations is not None
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.openWorldHint is False

    search = tools["search"]
    assert "document-scoped lexical exact wording" in search.description
    assert "first 2-3 unscoped searches" not in search.description
    assert search.inputSchema["$defs"]["SearchMode"]["enum"] == [
        "lexical",
        "semantic",
        "hybrid",
    ]
    assert search.inputSchema["$defs"]["ResultLimit"]["minimum"] == 1
    assert search.inputSchema["$defs"]["ResultLimit"]["maximum"] == 100

    papers = tools["papers"]
    assert "doc_ids" in papers.inputSchema["properties"]
    assert "source-freshness checks" in papers.description

    read = tools["read"]
    assert "never run lexical search" in read.description
    assert read.inputSchema["properties"]["context_chars"]["default"] == 500
    assert read.inputSchema["$defs"]["ContextChars"]["minimum"] == 0
    assert read.inputSchema["$defs"]["ContextSentences"]["minimum"] == 0

    cite = tools["cite"]
    assert "supplied quotation and occurrence" in cite.description
    assert {"expected_start", "expected_end", "trace_id"} <= cite.inputSchema["properties"].keys()

    trace = tools["trace"]
    assert "papers surfaced" in trace.description
    assert {"trace_id", "session_id", "days"} <= trace.inputSchema["properties"].keys()

    instructions = tools["instructions"]
    assert "call it once per session" in instructions.description
    assert instructions.inputSchema["$defs"]["BriefSection"]["enum"] == [
        "method",
        "register",
        "note",
        "verification",
        "honesty",
        "calling",
    ]
