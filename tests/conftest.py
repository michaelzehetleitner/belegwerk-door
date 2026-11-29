from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from belegwerk_door import server, settings
from tests.fake_index import FakeIndex

TEST_PROFILE = """\
[features]
embeddings = "openai"
door_log = "on"
"""


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Every test gets an invented data folder (Contract F §F.2), never a real profile.

    Its profile switches on what most tests exercise — embeddings and the call log — so the
    log lands in ``tmp_path/logs/door`` and witnesses in ``tmp_path/cache/door/witnesses``.
    Subprocesses inherit ``BELEGWERK_DATA`` and read the same folder.
    """
    (tmp_path / "profile.toml").write_text(TEST_PROFILE, encoding="utf-8")
    monkeypatch.setenv(settings.DATA_DIR_ENV, str(tmp_path))
    settings.configure(None)
    yield tmp_path
    settings.configure(None)
    server.use_variant("research")  # a started door may have switched the server line


@pytest.fixture
def fake_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeIndex:
    index_path = tmp_path / "fake-index"
    index_path.mkdir()
    # The log tests assert on written entries, so a developer's BW_DOOR_LOG=off in the
    # environment must not silently disable them (ten tests failed that way, 2026-08-25).
    # A test that wants logging off sets it itself.
    monkeypatch.delenv("BW_DOOR_LOG", raising=False)
    index = FakeIndex()
    server.configure_index(index_path, factory=lambda _path: index)
    return index
