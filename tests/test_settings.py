"""The profile as the door reads it (Contract F §F.3, §F.4) — invented values only."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from belegwerk_door import calllog, serve, server, settings
from tests.fake_index import FakeIndex


def _write_profile(data_dir: Path, text: str) -> None:
    (data_dir / "profile.toml").write_text(text, encoding="utf-8")
    settings.configure(None)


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


@pytest.fixture
def run_main(monkeypatch: pytest.MonkeyPatch):
    """Run ``bw-door`` in-process; transports and the warm-up are recorded, not started."""
    started: dict[str, Any] = {"transports": [], "warmed": 0}
    monkeypatch.setattr(
        server.mcp, "run", lambda transport: started["transports"].append(transport)
    )
    monkeypatch.setattr(serve, "_warm_index", lambda: started.__setitem__("warmed", 1))
    monkeypatch.setattr(server.mcp.settings, "host", server.mcp.settings.host)
    monkeypatch.setattr(server.mcp.settings, "port", server.mcp.settings.port)
    monkeypatch.setattr(calllog, "_transport", calllog._transport)

    def run(*argv: str) -> dict[str, Any]:
        monkeypatch.setattr(sys, "argv", ["bw-door", *argv])
        serve.main()
        return started

    yield run
    server.configure_index(None)


def _printed_settings(text: str) -> dict[str, str]:
    return {
        key: value
        for line in text.splitlines()
        for key, value in [shlex.split(line)[0].split("=", 1)]
    }


def test_local_warmup_failure_still_starts_lexical_door(data_dir, run_main, monkeypatch, capsys):
    _write_profile(data_dir, '[features]\nembeddings = "ollama"\n')

    def unavailable():
        raise ValueError("Ollama is unavailable")

    monkeypatch.setattr(serve, "_warm_index", unavailable)
    started = run_main("serve")
    assert started["transports"] == ["streamable-http"]
    assert "serving lexical search" in capsys.readouterr().err


# --- reading the profile ---------------------------------------------------------------


def test_without_a_profile_the_generic_defaults_hold(data_dir: Path) -> None:
    (data_dir / "profile.toml").unlink()

    door = settings.read_settings()

    assert door.profile_file is None
    assert door.data_dir == data_dir
    assert door.index_dir == data_dir / "library" / "indexes" / "library" / "current"
    assert door.logs_dir == data_dir / "logs" / "door"
    assert door.witnesses_dir == data_dir / "cache" / "door" / "witnesses"
    assert (door.door_log, door.door_log_retention_days) == (False, 30)
    assert (door.embeddings, door.door_port, door.label_prefix) == ("off", 8765, "org.belegwerk")
    assert door.variant == "research"


def test_data_folder_defaults_to_the_home_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(settings.DATA_DIR_ENV)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    assert settings.find_data_dir() == tmp_path / "home" / "Belegwerk-Daten"


def test_profile_paths_resolve_against_the_data_folder(
    data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    _write_profile(
        data_dir,
        f"""
[person]
name = "Erika Beispiel"
[paths]
indexes = "elsewhere/indexes"
logs = "~/door-logs"
cache = "{tmp_path / "shared-cache"}"
future_key = "ignored"
[services]
door_port = 9123
label_prefix = "org.example"
viewer_port = 9124
[library]
store = "invented-store"
index_profile = "v9"
[features]
embeddings = "openai"
door_log = "on"
door_log_retention_days = 7
grobid = "lrz"
[domain]
variant = "legal"
[section_from_the_future]
anything = 1
""",
    )

    door = settings.read_settings()

    assert door.profile_file == data_dir / "profile.toml"
    assert door.index_dir == data_dir / "elsewhere" / "indexes" / "invented-store" / "v9"
    assert door.logs_dir == tmp_path / "home" / "door-logs" / "door"
    assert door.witnesses_dir == tmp_path / "shared-cache" / "door" / "witnesses"
    assert (door.door_log, door.door_log_retention_days) == (True, 7)
    assert (door.embeddings, door.door_port, door.label_prefix) == ("openai", 9123, "org.example")
    assert door.variant == "legal"


@pytest.mark.parametrize(
    ("profile", "key"),
    [
        ('[features]\nembeddings = "local"\n', "features.embeddings"),
        ("[features]\ndoor_log = true\n", "features.door_log"),
        ("[features]\ndoor_log_retention_days = 0\n", "features.door_log_retention_days"),
        ('[services]\ndoor_port = "8765"\n', "services.door_port"),
        ('[library]\nstore = "a/b"\n', "library.store"),
        ("[paths]\nlogs = 3\n", "paths.logs"),
        ('domain = "legal"\n', "[domain]"),
    ],
)
def test_an_unusable_value_names_its_key(data_dir: Path, profile: str, key: str) -> None:
    _write_profile(data_dir, profile)

    with pytest.raises(settings.ProfileError, match=key.replace("[", r"\[").replace("]", r"\]")):
        settings.read_settings()


def test_a_broken_profile_stops_the_door_and_says_where(data_dir: Path, run_main, capsys) -> None:
    _write_profile(data_dir, "[features\n")

    with pytest.raises(SystemExit):
        run_main()

    assert "profile.toml is not valid TOML" in capsys.readouterr().err


# --- precedence: flag > environment > profile > default --------------------------------


def test_index_and_port_follow_flag_then_environment_then_profile(
    data_dir: Path, run_main, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.delenv("BW_DOOR_INDEX", raising=False)
    _write_profile(
        data_dir,
        '[paths]\nindexes = "ix"\n[library]\nstore = "s1"\nindex_profile = "p1"\n'
        '[services]\ndoor_port = 9001\nlabel_prefix = "org.example"\n',
    )

    run_main("settings")
    printed = _printed_settings(capsys.readouterr().out)
    assert printed["door_index"] == str(data_dir / "ix" / "s1" / "p1")
    assert (printed["door_port"], printed["door_label"]) == ("9001", "org.example.door")

    monkeypatch.setenv("BW_DOOR_INDEX", str(data_dir / "from-env"))
    run_main("settings")
    assert _printed_settings(capsys.readouterr().out)["door_index"] == str(data_dir / "from-env")

    run_main("settings", "--index", str(data_dir / "from-flag"), "--http", "127.0.0.1:9002")
    printed = _printed_settings(capsys.readouterr().out)
    assert printed["door_index"] == str(data_dir / "from-flag")
    assert printed["door_port"] == "9002"


def test_without_a_profile_the_port_and_label_stay_the_generic_ones(
    data_dir: Path, run_main, capsys
) -> None:
    (data_dir / "profile.toml").unlink()

    run_main("settings")

    printed = _printed_settings(capsys.readouterr().out)
    assert (printed["door_port"], printed["door_label"]) == ("8765", "org.belegwerk.door")
    assert (printed["door_log"], printed["door_embeddings"]) == ("off", "off")


def test_resident_door_binds_the_profile_port(data_dir: Path, run_main) -> None:
    _write_profile(data_dir, '[services]\ndoor_port = 9003\n[features]\nembeddings = "openai"\n')

    started = run_main("serve", "--index", str(data_dir / "missing"))

    assert started["transports"] == ["streamable-http"]
    assert (server.mcp.settings.host, server.mcp.settings.port) == ("127.0.0.1", 9003)
    assert started["warmed"] == 1


def test_settings_entry_point_prints_shell_assignments(data_dir: Path) -> None:
    _write_profile(data_dir, '[services]\nlabel_prefix = "org.example"\n')
    command = Path(sys.executable).with_name("bw-door")

    result = subprocess.run(
        [command, "settings"], capture_output=True, check=True, text=True, timeout=10
    )

    printed = _printed_settings(result.stdout)
    assert printed["profile_file"] == str(data_dir / "profile.toml")
    assert printed["door_label"] == "org.example.door"


# --- the call log: switch, location, retention ------------------------------------------


def test_call_log_goes_to_the_profile_log_folder_and_trace_reads_it_there(
    data_dir: Path, tmp_path: Path
) -> None:
    _write_profile(
        data_dir, f'[paths]\nlogs = "{tmp_path / "log-root"}"\n[features]\ndoor_log = "on"\n'
    )
    index_path = tmp_path / "store" / "fake-index"
    index_path.mkdir(parents=True)
    server.configure_index(index_path, factory=lambda _path: FakeIndex())

    server.search("evidence", mode="lexical", trace_id="trace-located")

    assert len(_log_entries(tmp_path / "log-root" / "door", 1)) == 1
    assert not (tmp_path / "store" / "door-log").exists()
    searches = server.trace(trace_id="trace-located")["searches"]
    assert [search["query"] for search in searches] == ["evidence"]


def test_call_log_is_off_unless_switched_on(
    data_dir: Path, fake_index: FakeIndex, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_profile(data_dir, '[features]\nembeddings = "openai"\n')

    server.search("evidence")
    time.sleep(0.05)
    assert not (data_dir / "logs").exists()

    monkeypatch.setenv("BW_DOOR_LOG", "on")  # the environment outranks the profile
    server.search("evidence")
    assert len(_log_entries(data_dir / "logs" / "door", 1)) == 1


def test_environment_switches_off_a_profile_log(
    data_dir: Path, fake_index: FakeIndex, monkeypatch
) -> None:
    monkeypatch.setenv("BW_DOOR_LOG", "off")

    server.search("evidence")
    time.sleep(0.05)

    assert not (data_dir / "logs").exists()


def test_retention_deletes_only_dated_call_logs_older_than_the_limit(tmp_path: Path) -> None:
    today = datetime(2026, 3, 31, tzinfo=UTC).date()
    names = {
        (today - timedelta(days=31)).isoformat() + ".jsonl": False,
        (today - timedelta(days=30)).isoformat() + ".jsonl": True,
        today.isoformat() + ".jsonl": True,
        "resident.log": True,
        "notes.jsonl": True,
    }
    for name in names:
        (tmp_path / name).write_text("{}\n", encoding="utf-8")

    assert calllog.delete_old_logs(tmp_path, 30, today=today) == 1
    assert {name for name in names if (tmp_path / name).exists()} == {
        name for name, kept in names.items() if kept
    }
    assert calllog.delete_old_logs(tmp_path / "absent", 30) == 0


def test_retention_runs_when_the_door_starts(data_dir: Path, run_main, capsys) -> None:
    _write_profile(data_dir, "[features]\ndoor_log_retention_days = 5\n")
    logs = data_dir / "logs" / "door"
    logs.mkdir(parents=True)
    today = datetime.now(UTC).date()
    old, recent = (today - timedelta(days=9)).isoformat(), today.isoformat()
    for name in (f"{old}.jsonl", f"{recent}.jsonl", "resident.log"):
        (logs / name).write_text("{}\n", encoding="utf-8")

    started = run_main("--index", str(data_dir / "missing"))

    assert started["transports"] == ["stdio"]
    assert sorted(path.name for path in logs.iterdir()) == [f"{recent}.jsonl", "resident.log"]
    assert "deleted 1 day files older than 5 days" in capsys.readouterr().err


# --- witnesses ---------------------------------------------------------------------------


def test_witnesses_go_to_the_profile_cache(
    data_dir: Path, fake_index: FakeIndex, tmp_path: Path
) -> None:
    _write_profile(data_dir, f'[paths]\ncache = "{tmp_path / "cache-root"}"\n')

    response = server.witness("doc-alpha", chunk_id="alpha-methods")

    png = Path(response["pages"][0]["png_path"])
    assert png.is_file()
    assert png.is_relative_to(tmp_path / "cache-root" / "door" / "witnesses" / "doc-alpha")
    assert not (tmp_path / "witnesses").exists()


# --- embeddings off: lexical only --------------------------------------------------------


@pytest.fixture
def lexical_only(data_dir: Path) -> None:
    _write_profile(data_dir, '[features]\nembeddings = "off"\ndoor_log = "on"\n')


@pytest.mark.usefixtures("lexical_only")
def test_without_embeddings_every_search_runs_lexical_and_says_so(fake_index: FakeIndex) -> None:
    response = server.search("evidence", also=["Beleg"])

    assert fake_index.last_search_kwargs["mode"] == "lexical"
    assert "also" not in fake_index.last_search_kwargs
    assert response["meta"]["mode"] == "lexical"
    assert response["meta"]["search"] == "lexical only"
    assert response["meta"]["requested_mode"] == "hybrid"
    assert response["hint"].startswith("lexical only: this door runs without embeddings")

    plain = server.search("evidence", mode="lexical")
    assert plain["meta"]["search"] == "lexical only"
    assert "requested_mode" not in plain["meta"]
    assert "hint" not in plain


@pytest.mark.usefixtures("lexical_only")
def test_without_embeddings_a_zero_hit_search_is_not_rerun(
    fake_index: FakeIndex, data_dir: Path
) -> None:
    response = server.search("deliberate", mode="lexical", trace_id="trace-lexical")

    assert response["hits"] == []
    assert fake_index.calls["search"] == 1
    assert "fallback" not in response
    assert "no hybrid re-run was made" in response["hint"]
    assert "mode=hybrid" not in response["hint"]

    server.search("deliberate", mode="semantic", trace_id="trace-lexical")
    entries = _log_entries(data_dir / "logs" / "door", 2)
    assert all(entry["lexical_only"] for entry in entries)
    searches = server.trace(trace_id="trace-lexical")["searches"]
    assert [search["mode"] for search in searches] == ["lexical", "lexical"]


def test_without_embeddings_the_resident_door_skips_the_warm_up(data_dir: Path, run_main) -> None:
    _write_profile(data_dir, '[features]\nembeddings = "off"\n')

    started = run_main("serve", "--index", str(data_dir / "missing"))

    assert started["transports"] == ["streamable-http"]
    assert started["warmed"] == 0
    assert server.mcp.settings.port == 8765
