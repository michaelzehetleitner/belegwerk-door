# Belegwerk door

**Public alpha release `v0.1.0-alpha.6.1` — macOS on Apple Silicon.** Belegwerk imports local
PDFs, finds and verifies passages, and displays their evidence in the browser.
Aussagewerk stores statements with their evidence and human review. The applications
are intended for academic work; company and commercial use are allowed under
GNU Affero General Public License version 3 only. Documents, credentials,
configuration and statement stores remain private local data.

Start with the [complete installation guide](INSTALL.md), then the
[fictional academic demonstration](demo/README.md). The first release uses six
separate application repositories in one compatible sibling layout; this repository
provides the shared guide and MCP service. See [release notes](RELEASE-NOTES.md) for
the matched versions, completed checks and known limitations. This first public
release, published on 29 November 2026, consists of the six repositories, each with
the tag `v0.1.0-alpha.6.1`; the guide's GitHub clone commands fetch that tag. Cloning
from public GitHub was not yet checked at the time of release.

The door is a Model Context Protocol (MCP) server over the public API of
`belegwerk_search` ([`CONTRACT-B.md`](CONTRACT-B.md) §B.7). It exposes `search`, `read`,
`cite`, `papers`, `trace`, and `instructions` to a locally configured agent client.
The manual demo also works through its included Python helper without an agent
account or paid service.

## MCP interface

Tool surface notes:
- `pages` are 0-based PDF page indexes.
- `page_labels` are 1-based positions in the PDF file, **not** printed pages.
- `printed_pages` are the printed folios (§B.7 V5 `idx.pagination`), one per
  reported page, `null` where no printed number is recoverable. `cite` builds its
  citation from these; where the printed page is unknown it returns the citation
  without a page and names the PDF position in `citation_error` and `pdf_page`.
- Every non-error `read` and `cite` response includes `source` with the PDF
  fingerprint (possibly null), page count, route, and recipe version.
- `read(..., with_geometry=True)` and `cite(..., with_geometry=True)` add
  `geometry`; geometry is otherwise opt-in.
- `search`, `read`, `cite`, and `papers` report `route`; OCR-backed results add
  the text-quality warning for number-heavy passages.
- Calls return a unique `call_id`; use the session `trace_id` returned by
  `instructions()` to correlate every call in that session.
- Every response and log entry carries a stable 16-character `session_id`; call
  `trace(trace_id=...)` to reconstruct papers surfaced, chunks read, and quotes verified.
- Call `instructions()` once per session for the complete working brief; call
  `instructions(section="calling")` for the parameter list. Pass
  `context_sentences` to `read` when sentence-based context should override character context.
- `papers(doc_ids=...)` returns document source receipts for cheap freshness checks.
- `cite` reports `verified`, `unpaginated`, `not_found`, `occurrence_mismatch`, or
  `ambiguous`. Ambiguous and unpaginated results are unresolved; pass exact read
  offsets to resolve repeated wording.

Verification guidance:
- For a known paper, start with a document-scoped lexical search and a small limit;
  use hybrid or unscoped search only when the source or wording is unknown.
- Lexical is OR over the terms, ranked by BM25, and token-exact (no stemming, no
  compound splitting): adding a term widens the result and never narrows it, and a
  missing word is not a missing concept. A zero-hit lexical search is therefore
  re-run as hybrid; the response carries `fallback: "hybrid"`, `meta.lexical_hits`
  and `meta.fallback_latency_ms`. Leave the fallback on: an absence claim reports
  the lexical search and that hybrid re-run, with both hit counts.
- Start `read` with roughly 400-600 context characters, then pass its exact
  `selection_start` and `selection_end` to `cite` for repeated quotations.
- Request geometry only when page layout is semantically necessary, such as an
  ambiguous or damaged table. `per_doc` is for multi-document discovery, not
  single-paper verification.

Run it over standard input/output with an index profile directory:

```sh
uv run --no-sync bw-door --index /absolute/path/to/index/profile
```

Alternatively, set `BW_DOOR_INDEX`, or leave both unset: the door then reads the person's
profile `<data>/profile.toml` ([`CONTRACT-F.md`](CONTRACT-F.md); data is `$BELEGWERK_DATA`,
else `~/Belegwerk-Daten`) — `paths`, `services.door_port`, `services.label_prefix`,
`library`, `features.embeddings`, `features.door_log*` and `domain` — with flag >
environment > profile > generic default. Without a profile the call log is off and search
is lexical only (`features.embeddings = "off"`: every search runs lexical, says
`meta.search = "lexical only"`, and a zero-hit search is not re-run as hybrid).
`uv run --no-sync bw-door settings` prints the resolved values. The server starts without opening the index;
the first tool call opens it lazily. If the configured directory is absent, tools
return an error payload instead of terminating the server.

For one warm, resident HTTP process shared by client sessions:

~~~sh
uv run --no-sync bw-door serve --http 127.0.0.1:8765 --index /absolute/path/to/index/profile
~~~

Resident startup opens the index and, with embeddings on, performs one semantic warm-up
query; the port comes from `--http`, else `services.door_port`, else 8765. Calls are
serialised because the SQLite-backed index is not shared across worker threads. A
repointed index-directory symlink is detected before the next tool call.

See [`REGISTER.md`](REGISTER.md) for Claude Code and Codex registration.

## Installation and updates

Use the complete [Apple Silicon macOS manual](INSTALL.md) and the [invented academic demonstration](demo/README.md). Keep all six sibling repositories separate from your profile and user data. Run `uv sync --locked --no-dev` before starting services; runtime and registration commands use `uv run --no-sync` so development groups are not installed implicitly. Update only to declared compatible component revisions, review local changes first, and repeat the manual installation checks after updates.

You are responsible for backing up your private data, configuration and credentials using tools and storage you choose. The project does not provide, configure or monitor backups. We recommend arranging your own backups before changing or moving an existing installation.

Original application code: Copyright 2026 Michael Zehetleitner, GNU Affero General Public License version 3 only. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md). Feedback: [GitHub Issues](https://github.com/michaelzehetleitner/belegwerk-door/issues).

## Contributing and source privacy

Keep private files and installation identity out of source commits. The unresolved
regex question is documented and accepted for the source alpha in
[the third-party notices](THIRD_PARTY_NOTICES.md).

### For maintainers: before a public push

Set `git config core.hooksPath .githooks` and run
`python3 scripts/check_public_release_files.py --history --data "$BELEGWERK_DATA"`.
Supply an external private data folder with its profile; the check prints finding
locations and categories without matched values.
