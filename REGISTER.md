# Register the Belegwerk MCP server

First install the locked production environment with `uv sync --locked --no-dev`. Runtime commands below do not synchronize dependencies.

## Resident door

Run one warm, local HTTP door:

~~~sh
uv run --no-sync bw-door serve
~~~

Unset options come from the profile `<data>/profile.toml` (Contract F; data is
`$BELEGWERK_DATA`, else `~/Belegwerk-Daten`): the index from `paths.indexes`,
`library.store` and `library.index_profile`, the port from `services.door_port` (else
8765). `--index` / `BW_DOOR_INDEX` and `--http 127.0.0.1:<port>` override them;
`uv run --no-sync bw-door settings` prints what the door would use.

Startup opens the index once and, unless `features.embeddings = "off"`, runs one fixed
semantic warm-up query, and prints its wall time. Calls are serialised inside the process:
the index is SQLite-backed and one connection is not shared concurrently between worker
threads. The call log is written only when `features.door_log = "on"` (or
`BW_DOOR_LOG=on`; `BW_DOOR_LOG=off` always switches it off), to
`<paths.logs>/door/<date>.jsonl`; every entry includes the process identifier and transport
(http or stdio). At start the door deletes day files older than
`features.door_log_retention_days` (default 30). Witness images are cached in
`<paths.cache>/door/witnesses`.

The configured path may be a symlink. The door resolves it before every tool call; if
the symlink is repointed, the next call reopens the new target and refreshes its profile.

To install and keep the local endpoint alive with launchd:

~~~sh
./install-registration.sh --resident [--port N] [--label L] [/absolute/path/to/search-index/profile]
~~~

That operator-run command writes `~/Library/LaunchAgents/<label>.plist` (label:
`services.label_prefix` + `.door`, else `org.belegwerk.door`), sets RunAtLoad and
KeepAlive, and logs standard output and error to `<paths.logs>/door/resident.log`. It binds
only to 127.0.0.1 on the profile's port (else 8765). Without an index path the door reads
it from the profile at every start.

## Claude Code

After the resident service is running, register it in user scope (the port shown is the
default; `./install-registration.sh` prints the commands with yours):

~~~sh
claude mcp add --transport http belegwerk http://127.0.0.1:8765/mcp --scope user
~~~

## Codex

Add this to ~/.codex/config.toml:

~~~toml
[mcp_servers.belegwerk]
url = "http://127.0.0.1:8765/mcp"
~~~

Registration takes effect in **new app processes only**. Quit and restart Claude Code
or Codex after registering; an app process that is already running does not acquire the
resident server.

## Stdio compatibility

The original per-client mode remains available:

~~~sh
uv run --no-sync bw-door [--index /absolute/path/to/search-index/profile]
~~~

`./install-registration.sh [/absolute/path/to/search-index/profile]` prints the resident
installation and HTTP client-registration commands without changing any registration.
