"""Command line and transports: `bw-door` over stdio, or resident over loopback HTTP."""

from __future__ import annotations

import argparse
import os
import shlex
import sys
import time

from . import calllog, settings
from .formatting import _elapsed
from .index import _get_index, configure_index
from .server import mcp, use_variant


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Belegwerk MCP search door. Unset options come from the profile "
        f"<data>/{settings.PROFILE_FILE_NAME} (data = ${settings.DATA_DIR_ENV}, else "
        f"{settings.DATA_DIR_DEFAULT}). `settings` prints what the door would use."
    )
    parser.add_argument("command", nargs="?", choices=("serve", "settings"))
    parser.add_argument(
        "--index",
        default=os.environ.get("BW_DOOR_INDEX"),
        help="index profile directory (or set BW_DOOR_INDEX; else the profile's paths.indexes/"
        "library.store/library.index_profile)",
    )
    parser.add_argument(
        "--http",
        help="resident bind address: 127.0.0.1:<port> (default: services.door_port, else 8765)",
    )
    return parser


def _http_address(value: str) -> tuple[str, int]:
    host, separator, port_text = value.rpartition(":")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ValueError("--http must be 127.0.0.1:<port>") from exc
    if separator != ":" or host != "127.0.0.1" or not 1 <= port <= 65535:
        raise ValueError("--http must be 127.0.0.1:<port>")
    return host, port


def _warm_index() -> None:
    started = time.perf_counter()
    _get_index().search("belegwerk resident warm-up", mode="semantic", limit=1)
    print(f"resident warm-up wall_ms={_elapsed(started):.3f}", flush=True)


def _settings_lines(door: settings.DoorSettings, index: str, port: int) -> str:
    """Shell-assignable lines; install-registration.sh evaluates them."""
    values = {
        "profile_file": door.profile_file or "",
        "data_dir": door.data_dir,
        "door_index": index,
        "door_port": port,
        "door_label": f"{door.label_prefix}.door",
        "door_log": "on" if calllog.log_enabled() else "off",
        "door_log_dir": door.logs_dir,
        "door_log_retention_days": door.door_log_retention_days,
        "door_witnesses_dir": door.witnesses_dir,
        "door_embeddings": door.embeddings,
        "domain_variant": door.variant,
    }
    return "\n".join(f"{key}={shlex.quote(str(value))}" for key, value in values.items())


def main() -> None:
    started = time.perf_counter()
    args = _parser().parse_args()
    try:
        door = settings.read_settings()
    except (OSError, settings.ProfileError) as exc:
        _parser().error(str(exc))
    settings.configure(door)
    use_variant(door.variant)
    # Precedence (Contract F §F.3.1): --index > BW_DOOR_INDEX > profile > generic default.
    index = args.index or str(door.index_dir)
    configure_index(index)
    if args.http is not None and args.command is None:
        _parser().error("--http is only valid with serve")
    try:
        host, port = _http_address(args.http or f"127.0.0.1:{door.door_port}")
    except ValueError as exc:
        _parser().error(str(exc))
    if args.command == "settings":
        print(_settings_lines(door, index, port))
        return
    if removed := calllog.delete_old_logs(door.logs_dir, door.door_log_retention_days):
        print(
            f"door log retention: deleted {removed} day files older than "
            f"{door.door_log_retention_days} days in {door.logs_dir}",
            file=sys.stderr,
            flush=True,
        )
    if args.command == "serve":
        calllog._transport = "http"
        mcp.settings.host, mcp.settings.port = host, port
        if door.embeddings != "off":  # lexical only: nothing semantic to warm
            try:
                _warm_index()
            except ValueError as error:
                if door.embeddings != "ollama":
                    raise
                print(
                    f"local semantic warm-up unavailable: {error}; serving lexical search",
                    file=sys.stderr,
                    flush=True,
                )
        print(f"resident startup wall_ms={_elapsed(started):.3f}", flush=True)
        mcp.run(transport="streamable-http")
        return
    mcp.run(transport="stdio")
