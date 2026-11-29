from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from belegwerk_door import server


def _door_command() -> Path:
    command = Path(sys.executable).with_name("bw-door")
    assert command.is_file(), f"entry point is not installed at {command}"
    return command


def test_help_starts_within_two_seconds() -> None:
    started = time.perf_counter()
    result = subprocess.run(
        [_door_command(), "--help"],
        capture_output=True,
        check=False,
        text=True,
        timeout=2,
    )
    elapsed = time.perf_counter() - started

    assert result.returncode == 0, result.stderr
    assert "--index" in result.stdout
    assert elapsed <= 2, f"bw-door --help took {elapsed:.3f} s"


def test_stdio_handshake_starts_within_two_seconds(tmp_path: Path) -> None:
    async def handshake() -> dict[str, str]:
        parameters = StdioServerParameters(
            command=str(_door_command()),
            args=["--index", str(tmp_path / "missing-index")],
            # The MCP client passes only a few variables (HOME, PATH, …) to the child, so
            # the invented data folder must be named here or a real profile would be read.
            env={"BELEGWERK_DATA": str(tmp_path), "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
                 "PYTHONDONTWRITEBYTECODE": "1"},
        )
        async with stdio_client(parameters) as streams, ClientSession(*streams) as session:
            await session.initialize()
            tools = await session.list_tools()
            return {tool.name: tool.description for tool in tools.tools}

    started = time.perf_counter()
    descriptions = asyncio.run(asyncio.wait_for(handshake(), timeout=2))
    elapsed = time.perf_counter() - started

    assert set(descriptions) == {
        "search",
        "read",
        "cite",
        "papers",
        "trace",
        "instructions",
        "tables",
        "table",
        "outline",
        "witness",
    }
    assert all(len(description.split()) <= 120 for description in descriptions.values())
    assert "Locate candidate passages" in descriptions["search"]
    assert "pages are 0-based" in descriptions["search"]
    assert "pages are 0-based" in descriptions["read"]
    assert "pages are 0-based" in descriptions["cite"]
    assert "document-scoped lexical exact wording" in descriptions["search"]
    assert "per_doc is for multi-document discovery" in descriptions["search"]
    assert "Identify indexed sources" in descriptions["papers"]
    assert "source-freshness checks" in descriptions["papers"]
    assert "roughly 400-600 context characters" in descriptions["read"]
    assert "geometry only when page layout" in descriptions["read"]
    assert "supplied quotation and occurrence" in descriptions["cite"]
    assert "expected_start and expected_end together" in descriptions["cite"]
    assert "papers surfaced" in descriptions["trace"]
    # §B.7 V6: the structural tools teach the same page vocabulary as search/read/cite.
    for name in ("tables", "table", "witness"):
        assert "0-based PDF page indexes" in descriptions[name]
        assert (
            "printed_pages are the printed folios — the only page field that belongs in a citation"
            in descriptions[name]
        )
    assert len(server.mcp.instructions) <= 500
    assert elapsed <= 2, f"stdio handshake took {elapsed:.3f} s"


def test_resident_http_address_is_loopback_only() -> None:
    assert server._http_address("127.0.0.1:8765") == ("127.0.0.1", 8765)
    for value in ("localhost:8765", "0.0.0.0:8765", "127.0.0.1:0", "not-a-port"):
        with pytest.raises(ValueError, match="127.0.0.1:<port>"):
            server._http_address(value)
