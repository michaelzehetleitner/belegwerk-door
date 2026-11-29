from __future__ import annotations

import os
from pathlib import Path

import pytest

from belegwerk_door import server

REAL_INDEX = Path(os.environ["BW_DOOR_INDEX"]) if os.environ.get("BW_DOOR_INDEX") else None
REAL_INDEX_AVAILABLE = bool(REAL_INDEX and (REAL_INDEX / "index.sqlite").is_file())


@pytest.mark.skipif(
    not REAL_INDEX_AVAILABLE,
    reason="BW_DOOR_INDEX does not point to a real index profile",
)
def test_real_index_search_and_read() -> None:
    assert REAL_INDEX is not None
    server.configure_index(REAL_INDEX)

    result = server.search("the", mode="lexical", limit=1)
    assert "error" not in result
    assert result["meta"]["latency_ms"] >= 0
    if not result["hits"]:
        pytest.skip("real index returned no lexical hit for the smoke query")

    hit = result["hits"][0]
    reading = server.read(hit["doc_id"], chunk_id=hit["chunk_id"], context_chars=20)
    assert "error" not in reading
    assert reading["text"]
    assert reading["meta"]["latency_ms"] >= 0
