# Manual installation on Apple Silicon macOS

**Installation guide for the public alpha release `v0.1.0-alpha.6.1`, 29 November 2026. The alpha.6.1 installation check passed on 29 November 2026; a fresh macOS 26.3 core installation passed with alpha.4; alpha.6 embedding additions were checked separately.**
The matched source set is `v0.1.0-alpha.6.1` across the six repositories: alpha.6
plus a small patch of search fixes, one viewer fix, Aussagewerk clean-ups, library
updates and document corrections (see the
[release notes](RELEASE-NOTES.md#alpha61-patch)). Its installation check passed on
29 November 2026 on native Apple Silicon macOS 26.6.2 (see
[section 12](#12-validation-status-of-this-release)); the other checks described here
were made with alpha.6 and earlier versions. The base
installation passed production dependency setup for five projects in fresh local clones
with Python 3.12.12, uv 0.12.16 and unchanged lockfiles. The versioned private tools
bootstrap also passed on that Mac, whose native prerequisites were already installed.
Cold intake/OCR, live MCP, browser evidence and service/browser restart passed in
isolated folders on native Apple Silicon macOS. The alpha.6 version adds optional
local statement embeddings alongside paper search with Ollama and Qwen3. Embeddings
remain off by default, and the earlier port-check and missing-printed-page fixes
remain included. Alpha.6
left dependency locks unchanged. A fresh macOS 26.3 guest passed
native-prerequisite setup and the alpha.4 core walkthrough. Human entry and
same-store restart checks passed; the alpha.6 local embedding checks used a
separate native Mac and fresh matched-source application clones.
The GitHub clone commands in section 2 fetch the published release tags. Cloning
from public GitHub was not yet checked at the time of release; the installation check
used six local clones of exactly the released files. See section 12 for the checks
actually performed.

Belegwerk holds documents and finds source passages. Aussagewerk holds statements
and their evidence. The Beleg-Viewer displays PDFs; the Werkbank is the local
workbench where the human owner reviews and enters statements. The first alpha
supports Apple Silicon macOS. Intel Macs and Linux are unverified for this release.
Original application code is licensed under GNU Affero General Public License version
3 only, with academic purpose and commercial use allowed. User documents, profiles
and statement stores stay private. Author: Michael Zehetleitner. Report application
problems through the relevant public repository's GitHub Issues.

## 1. Prerequisites

The installation target is **Apple Silicon, native arm64, macOS 15 or newer**, using
Homebrew's supported installation route. This is a prerequisite target, not a claim
that every macOS version has passed the application test. The review host was macOS
26.6.2. Locked ingestion wheels require at least macOS 14; the Homebrew route sets
the higher floor. See [Homebrew's requirements](https://docs.brew.sh/Installation).

Use five separate project environments; their locks deliberately resolve some
different package versions. Do not combine them into one environment. The reference
prerequisites are:

| Prerequisite | Reference version / requirement |
|---|---|
| Python | 3.12.12, installed privately by uv |
| uv | 0.12.16, installed privately below |
| Dolt | 2.4.2, native darwin-arm64 binary installed privately below |
| OCRmyPDF | 16.11.1, separate private Python tool environment; native tools must be on PATH |
| Tesseract | 5.5.2 baseline, with both `eng` and `osd` trained data |
| Ghostscript | 10.07.1 baseline |
| qpdf | 12.2.0 baseline |
| Git | 2.51.2 baseline; Apple's Command Line Tools supply Git on a fresh Mac |
| Homebrew | 7.0.9 review-host baseline; supported macOS installation |

A fresh macOS 26.3 guest also passed the core alpha.4 installation with Homebrew
7.0.9, Apple Git 2.50.1, Tesseract 5.5.3 (`eng`, `osd`), Ghostscript 10.08.0 and
qpdf 12.4.2. Python, uv, Dolt and OCRmyPDF used the pinned versions listed here.

The exact reference versions describe the release that was checked. Wider native-tool
version ranges are unverified. In particular, do not silently substitute OCRmyPDF
17: it changed the implementation behind the renderer used by this application.
Poppler is useful for optional PDF QA, but is not a runtime prerequisite. This small
demo needs no GPU, API key, OpenAI account, Zotero library or GROBID server. Allow
space for five environments, OCR tools, downloaded models and private copies of
input PDFs. In the alpha.6.1 check the installation occupied about 3.5 GiB, not
counting the reused native OCR/PDF tools (see section 12); this is one observation,
not a guaranteed requirement.

Check the machine first. Install Apple's Command Line Tools only if absent, and
complete their interactive installation before continuing:

```sh
uname -m                         # expected: arm64
sw_vers -productVersion          # target: macOS 15 or newer
xcode-select -p                  # if absent: run xcode-select --install, then wait
git --version
brew --version                  # install Homebrew from brew.sh if absent
```

On a clean Mac, install the native tools with `brew install tesseract ghostscript
qpdf`. The English demo does not need the optional `tesseract-lang` formula. On a
Mac with an existing installation, first inspect these installed tools; Homebrew
installation can update shared prerequisites, so do not run it merely to create a
second demo. The commands in the following tools folder do not replace system or
Homebrew executables or edit shell startup files.

Choose a **new** tools folder. The grouped block stops before any write if that
folder already exists, including as a dangling symlink. Downloads use versioned
upstream release assets; the uv installer is saved locally before execution:

```sh
export BELEGWERK_TOOLS="$HOME/Applications/Belegwerk-Tools"
(
  set -eu
  test ! -e "$BELEGWERK_TOOLS"
  test ! -L "$BELEGWERK_TOOLS"
  umask 077
  mkdir -p "$BELEGWERK_TOOLS/bin" "$BELEGWERK_TOOLS/downloads" "$BELEGWERK_TOOLS/notices"
  curl --fail --location --output "$BELEGWERK_TOOLS/downloads/uv-installer.sh" \
    https://github.com/astral-sh/uv/releases/download/0.12.16/uv-installer.sh
  env UV_INSTALL_DIR="$BELEGWERK_TOOLS/bin" UV_UNMANAGED_INSTALL="$BELEGWERK_TOOLS/bin" \
    UV_NO_MODIFY_PATH=1 sh "$BELEGWERK_TOOLS/downloads/uv-installer.sh"
  curl --fail --location --output "$BELEGWERK_TOOLS/downloads/dolt.tar.gz" \
    https://github.com/dolthub/dolt/releases/download/v2.4.2/dolt-darwin-arm64.tar.gz
  tar -xzf "$BELEGWERK_TOOLS/downloads/dolt.tar.gz" -C "$BELEGWERK_TOOLS/downloads"
  install -m 755 "$BELEGWERK_TOOLS/downloads/dolt-darwin-arm64/bin/dolt" "$BELEGWERK_TOOLS/bin/dolt"
  cp -R "$BELEGWERK_TOOLS/downloads/dolt-darwin-arm64/LICENSES" "$BELEGWERK_TOOLS/notices/dolt"
)
```

The Dolt archive's `LICENSES` material stays beside the privately installed binary.
The upstream Dolt installer uses a system-wide destination, so this guide extracts
the release archive directly. uv's unmanaged installation keeps its files in the
chosen folder; see [uv installation options](https://docs.astral.sh/uv/reference/installer/).
If a download or command fails, preserve the partial folder and investigate rather
than pasting the next block or replacing an earlier installation.

Set these variables in the installation terminal. uv's cache, Python installations
and OCR tool environment now belong to that separate tools folder:

```sh
unset UV_PROJECT_ENVIRONMENT UV_PROJECT UV_WORKING_DIR UV_CONFIG_FILE UV_PYTHON
unset VIRTUAL_ENV PYTHONPATH PYTHONHOME
export BELEGWERK_UV="$BELEGWERK_TOOLS/bin/uv"
export UV_CACHE_DIR="$BELEGWERK_TOOLS/cache"
export UV_PYTHON_INSTALL_DIR="$BELEGWERK_TOOLS/python"
export UV_TOOL_DIR="$BELEGWERK_TOOLS/python-tools"
export UV_TOOL_BIN_DIR="$BELEGWERK_TOOLS/bin"
export PATH="$BELEGWERK_TOOLS/bin:$PATH"
(
  set -eu
  "$BELEGWERK_UV" --version
  case "$("$BELEGWERK_UV" --version)" in
    'uv 0.12.16'|'uv 0.12.16 ('*) ;;
    *) printf '%s\n' 'Expected uv 0.12.16; stop and check the selected executable.' >&2; exit 1 ;;
  esac
  "$BELEGWERK_UV" python install --no-bin 3.12.12
)
export DEMO_PYTHON="$("$BELEGWERK_UV" python find --managed-python --no-project 3.12.12)"
(
  set -eu
  test -x "$DEMO_PYTHON"
  test ! -e "$BELEGWERK_TOOLS/bin/python3"
  test ! -L "$BELEGWERK_TOOLS/bin/python3"
  ln -s "$DEMO_PYTHON" "$BELEGWERK_TOOLS/bin/python3"
  "$BELEGWERK_UV" tool install --python "$DEMO_PYTHON" 'ocrmypdf==16.11.1'
  "$DEMO_PYTHON" --version
  command -v uv python3 dolt ocrmypdf tesseract gs qpdf
  dolt version                    # may look online for a newer Dolt and print a warning
  ocrmypdf --version
  tesseract --version
  tesseract --list-langs          # must include eng and osd
  gs --version
  qpdf --version
)
```

`uv tool install` pins OCRmyPDF itself; its independent dependencies are resolved
when this tools environment is created. Record their installed versions with
`"$BELEGWERK_UV" pip freeze --python "$UV_TOOL_DIR/ocrmypdf/bin/python"` during
the clean-machine test. This external tools environment is separate from the five
unchanged application lockfiles. A failure or a native-tool version different from
the reference baseline requires a checked installation trial, not a passing claim.
The private tools bootstrap passed on the existing review Mac after correcting a
uv version guard to allow its build metadata. Native/Homebrew installation and the
complete recipe on a fresh machine remain untested.

Aussagewerk uses Python's standard library, Git and Dolt; it has no Python project
sync. Package installation and first Docling model/tokenizer downloads need internet
access. Later runs can use caches; a fresh installation is not initially offline-ready.

Keep the tools folder private and out of application Git repositories. A failed
partial setup can be diagnosed or retried explicitly; it is not permission to
delete an existing tools or data folder.

## 2. Six application repositories in one compatible layout

Choose a code folder separate from data:

| Component | Matched release tag |
|---|---|
| belegwerk-pdf2multiview — PDF intake and OCR | `v0.1.0-alpha.6.1` |
| belegwerk-cutter — text-cutting library | `v0.1.0-alpha.6.1` |
| belegwerk-search — lexical and optional semantic index | `v0.1.0-alpha.6.1` |
| belegwerk-door — MCP service and this guide | `v0.1.0-alpha.6.1` |
| beleg-viewer — PDF, notes and chains | `v0.1.0-alpha.6.1` |
| aussagewerk — private statement store and Werkbank | `v0.1.0-alpha.6.1` |

Use this set together. Package version strings alone do not identify the matching
sources. Each of the six repositories on GitHub carries the tag `v0.1.0-alpha.6.1`;
cloning them from public GitHub was not yet checked at the time of release.

```sh
export BELEGWERK_APPS="$HOME/Applications/Belegwerk"
export BELEGWERK_RELEASE='v0.1.0-alpha.6.1'
(
  set -eu
  test ! -e "$BELEGWERK_APPS"
  test ! -L "$BELEGWERK_APPS"
  mkdir -p "$BELEGWERK_APPS"
  for component in belegwerk-pdf2multiview belegwerk-cutter belegwerk-search \
                   belegwerk-door beleg-viewer aussagewerk; do
    git clone --branch "$BELEGWERK_RELEASE" --single-branch \
      "https://github.com/michaelzehetleitner/$component.git" "$BELEGWERK_APPS/$component"
    test "$(git -C "$BELEGWERK_APPS/$component" rev-parse HEAD)" = \
      "$(git -C "$BELEGWERK_APPS/$component" rev-parse "$BELEGWERK_RELEASE^{commit}")"
  done
)
```

The installation check of 29 November 2026 used six local Git clones of exactly
these released files, with the same sibling names and layout, not
this GitHub block. The absence guard preserves an
existing application folder. Stop if any clone fails; do not continue with a partial set.

```text
Belegwerk/
  belegwerk-pdf2multiview/
  belegwerk-cutter/
  belegwerk-search/
  belegwerk-door/
  beleg-viewer/
  aussagewerk/
```

Search installs cutter from `../belegwerk-cutter`; door and viewer install search
from `../belegwerk-search`. Keep these names and sibling positions. The cutter is
a library and has no service to start. Each repository contains its contracts as
ordinary files; no further checkout or symlink is needed.

## 3. Production dependency sync

```sh
(
  set -eu
  for component in belegwerk-cutter belegwerk-search belegwerk-door \
                   beleg-viewer belegwerk-pdf2multiview; do
    (cd "$BELEGWERK_APPS/$component" && \
      "$BELEGWERK_UV" sync --locked --no-dev --python "$DEMO_PYTHON")
  done
)
```

Stop at any failing command and inspect its error before continuing. `--locked`
refuses to rewrite an incompatible lockfile; `--no-dev` excludes development groups.
Explicitly sync cutter too so all five checked-out projects have a runtime for
inspection. Subsequent commands use `"$BELEGWERK_UV" run --no-sync` so startup cannot silently
install development dependencies. Production syncs passed in five fresh local
clones on the review Mac and in a fresh macOS 26.3 guest with alpha.4. That guest
also passed native-tool and private Python installation. Alpha.6.1 changes the
lock files compared with alpha.6. Its production sync passed in five fresh local
clones on 29 November 2026; the installation did not modify the lock files. If
`--locked` reports an inconsistent lock, stop and report it; do not work around it
by unlocking installation. Each sync prints
``warning: `build_system.requires = ["uv-build>=0.9.6,<0.10.0"]` does not contain the current uv version 0.12.16``;
expect it, the sync still passes.

## 4. Fresh private profile and demo data

This walkthrough deliberately creates a separate fictional research profile.
The selected directory must not already contain a profile or store. Existing user
installations should choose another fresh path and unused local ports. Never use a
real library or statement store for the demo.

```sh
export BELEGWERK_DATA="$HOME/Belegwerk-Demo-Daten"
(
set -eu
test ! -e "$BELEGWERK_DATA"
test ! -L "$BELEGWERK_DATA"
umask 077
mkdir -m 700 "$BELEGWERK_DATA"
mkdir -p "$BELEGWERK_DATA/library/stores" "$BELEGWERK_DATA/library/indexes" \
         "$BELEGWERK_DATA/viewer/notes" "$BELEGWERK_DATA/viewer/chains" \
         "$BELEGWERK_DATA/logs" "$BELEGWERK_DATA/cache" "$BELEGWERK_DATA/demo"
cat > "$BELEGWERK_DATA/profile.toml" <<'TOML'
[person]
name = "Demo Researcher"
email = "demo@example.invalid"
owner_token = "owner"

[paths]
stores = "library/stores"
indexes = "library/indexes"
aussagewerk_store = "aussagewerk"
viewer_notes = "viewer/notes"
viewer_chains = "viewer/chains"
logs = "logs"
cache = "cache"

[services]
label_prefix = "org.belegwerk.demo"
door_port = 18765
viewer_port = 18791
werkbank_port = 18796

[library]
store = "academic-demo"
index_profile = "current"
metadata_source = "files"

[features]
embeddings = "off"
grobid = "off"
ocr_languages = ["eng"]
door_log = "off"
door_log_retention_days = 30

[domain]
variant = "research"
TOML
chmod 600 "$BELEGWERK_DATA/profile.toml"
)
```

The fictional email only signs the private demo store's local commits; nothing is
sent there. For real use, create another profile with the actual owner's values.
Paths in the profile are relative to the private data folder unless absolute.
Flag overrides precede environment overrides, then the profile, then defaults.
The profile is read on startup: restart components after editing it.

Export the same `BELEGWERK_DATA` in every terminal that runs a component. Remove
old component overrides from those demo terminals if present:

```sh
unset BELEGWERK_WORKSPACE BW_DOOR_INDEX BW_ZOTERO_SQLITE BW_DOOR_LOG
unset AUSSAGEWERK_STORE AUSSAGEWERK_BACKEND AUSSAGEWERK_DOLT
export AUSSAGEWERK_DOOR="$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py"
```

These overrides can point a service at another installation. The commands below
also explicitly name the important store/index paths. Never copy personal runtime
configuration or credentials into a checkout. Embeddings and GROBID remain off.

## 5. Intake and build the lexical index

Copy the invented PDF into private input data; do not OCR or overwrite the public
original yourself. Intake keeps the original source and constructs its working OCR
text internally.

```sh
mkdir -p "$BELEGWERK_DATA/demo/input"
cp "$BELEGWERK_APPS/belegwerk-door/demo/academic-example.pdf" \
   "$BELEGWERK_DATA/demo/input/academic-example.pdf"
cd "$BELEGWERK_APPS/belegwerk-pdf2multiview"
"$BELEGWERK_UV" run --no-sync bw-ingest folder "$BELEGWERK_DATA/demo/input" \
  --out "$BELEGWERK_DATA/library/stores/academic-demo" --workers 1 --limit 1

cd "$BELEGWERK_APPS/belegwerk-search"
"$BELEGWERK_UV" run --no-sync bw-search build \
  --store "$BELEGWERK_DATA/library/stores/academic-demo" \
  --index "$BELEGWERK_DATA/library/indexes" --profile v4 --no-embed --workers 1
```

The intake prints a JSON summary that must contain `"papers": 1`, `"succeeded": 1`,
`"failed": 0`, `"succeeded_with_failed_ocr": 0`, `"pages": 2` and
`"terminated": false`. The search build's summary line must show `papers_total=1`,
`papers_indexed=1`, `papers_failed=0`, `vectors_written=0` and `spend_eur=0.0`; it
does not print an intake page count.
`v4` is the
current research cutter alias, not a user profile file. The checked sources resolve
it to `v4-v4@1.2.2__te3l-1024-f32`, meaning the research cutter version 1.2.2 index
directory; the name mentions a vector model even when there are no vectors.
This is the exact directory for this release. The build's summary line does not
print the directory name; its spend-estimate line names it as
`profile=v4-v4@1.2.2__te3l-1024-f32`. Use this declared path and verify both files:

```sh
export DEMO_INDEX="$BELEGWERK_DATA/library/indexes/academic-demo/v4-v4@1.2.2__te3l-1024-f32"
(
set -eu
test -f "$DEMO_INDEX/index.sqlite"
test -f "$DEMO_INDEX/profile.json"
test ! -e "$BELEGWERK_DATA/library/indexes/academic-demo/current"
test ! -L "$BELEGWERK_DATA/library/indexes/academic-demo/current"
ln -s "$(basename "$DEMO_INDEX")" "$BELEGWERK_DATA/library/indexes/academic-demo/current"
"$BELEGWERK_UV" run --no-sync bw-search status --index "$DEMO_INDEX" --json
"$BELEGWERK_UV" run --no-sync bw-search query --index "$DEMO_INDEX" --mode lexical \
  --limit 3 --json amberleaf
)
```

The `current` link points readers to the built profile directory. Create it only
after the build succeeds. Word search for `amberleaf` must return the invented
paper: that word occurs only on its scanned page. Read the receipt from the one
imported paper's SQLite database without changing it:

```sh
"$DEMO_PYTHON" - <<'PY'
import json, os, sqlite3
from pathlib import Path
store = Path(os.environ['BELEGWERK_DATA']) / 'library/stores/academic-demo'
papers = list(store.glob('documents/*/paper.sqlite'))
assert len(papers) == 1, f'Expected one demo paper, found {len(papers)}'
with sqlite3.connect(papers[0].resolve().as_uri() + '?mode=ro', uri=True) as db:
    verdict = json.loads(db.execute('SELECT quality_verdicts FROM receipt').fetchone()[0])
assert verdict['pages'][0]['ocr'] is False
assert verdict['pages'][1]['ocr'] is True
assert verdict['pages'][1]['ocr_applied'] is True
assert verdict['ocr']['pages_enhanced'] == [1]
assert verdict['ocr']['failed'] == []
print('Passed: native PDF position 1 and successful OCR at PDF position 2.')
PY
```

Page indexes are zero-based; the displayed PDF positions are 1 and 2. Do not treat
CLI exit zero as sufficient if a summary lists failures. Search status reports
document state counts, chunks, vectors and spend; the demo must have zero vectors
and zero spend.

Folder intake is repeatable: already imported identical PDFs are skipped. Changed
files create new documents and retain earlier documents; vanished files are reported,
not deleted. Run the same folder command and then the same build after adding PDFs.

## 6. Fresh empty Aussagewerk store

```sh
export DEMO_PYTHON="$("$BELEGWERK_UV" python find --managed-python --no-project 3.12.12)"
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" instructions
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" create --variant research
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" create --variant research --write
```

The first create is a dry run. Continue only if it has no refusals. The write creates
a new empty store from application templates, with its own local Git history, Dolt
database, generic schema and fictional person record. It refuses any nonempty target.
Never copy a live store's schema or SQL dump into the demo. A failed partial creation
requires inspection; preserve it and use a different fresh target rather than
deleting data blindly. No backup remote is configured yet and no network push occurs.

## 7. Start the three local services manually

Open three Terminal windows. In each, set these same variables and then run its
one command below. Keep the terminals running; Ctrl-C stops that service.

```sh
export BELEGWERK_APPS="$HOME/Applications/Belegwerk"
export BELEGWERK_DATA="$HOME/Belegwerk-Demo-Daten"
export BELEGWERK_TOOLS="$HOME/Applications/Belegwerk-Tools"
unset UV_PROJECT_ENVIRONMENT UV_PROJECT UV_WORKING_DIR UV_CONFIG_FILE UV_PYTHON
unset VIRTUAL_ENV PYTHONPATH PYTHONHOME
export BELEGWERK_UV="$BELEGWERK_TOOLS/bin/uv"
export UV_CACHE_DIR="$BELEGWERK_TOOLS/cache"
export UV_PYTHON_INSTALL_DIR="$BELEGWERK_TOOLS/python"
export UV_TOOL_DIR="$BELEGWERK_TOOLS/python-tools"
export UV_TOOL_BIN_DIR="$BELEGWERK_TOOLS/bin"
export PATH="$BELEGWERK_TOOLS/bin:$PATH"
export DEMO_INDEX="$BELEGWERK_DATA/library/indexes/academic-demo/current"
export DEMO_PYTHON="$("$BELEGWERK_UV" python find --managed-python --no-project 3.12.12)"
unset BELEGWERK_WORKSPACE BW_DOOR_INDEX BW_ZOTERO_SQLITE BW_DOOR_LOG
unset AUSSAGEWERK_STORE AUSSAGEWERK_BACKEND AUSSAGEWERK_DOLT
export AUSSAGEWERK_DOOR="$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py"
```

Before starting any service, run this once in the walkthrough terminal. It refuses
an occupied port without stopping another application's listener. `SO_REUSEADDR`
allows an immediate restart when a closed demo connection is still in TCP TIME_WAIT.
Check both loopback and wildcard IPv4 addresses: macOS can otherwise allow a
loopback bind beside an active wildcard listener. These temporary sockets never
listen or accept connections:

```sh
"$DEMO_PYTHON" - <<'PY'
import socket
from contextlib import ExitStack
with ExitStack() as stack:
    for port in (18765, 18791, 18796):
        for host in ('127.0.0.1', '0.0.0.0'):
            sock = stack.enter_context(socket.socket())
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
            except OSError as exc:
                raise SystemExit(f'Port {port} unavailable; preserve its listener and choose other demo ports: {exc}')
print('Passed: the three demo ports are available.')
PY
```

If ports must change, update all three profile values, service flags, cross-links,
demo helper/client addresses and browser URLs together. Aussagewerk reads the door
port from the profile; changing only `bw-door --http` is insufficient.

Terminal 1, the Belegwerk MCP door:

```sh
cd "$BELEGWERK_APPS/belegwerk-door"
"$BELEGWERK_UV" run --no-sync bw-door settings --index "$DEMO_INDEX"
"$BELEGWERK_UV" run --no-sync bw-door serve --index "$DEMO_INDEX" --http 127.0.0.1:18765
```

Terminal 2, the Werkbank:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/serve_werkbank.py" \
  --store "$BELEGWERK_DATA/aussagewerk" --port 18796 --viewer http://127.0.0.1:18791
```

Terminal 3, the PDF viewer:

```sh
cd "$BELEGWERK_APPS/beleg-viewer"
"$BELEGWERK_UV" run --no-sync python3 --version       # expected: Python 3.12.12
"$BELEGWERK_UV" run --no-sync beleg-viewer --port 18791 --index "$DEMO_INDEX" \
  --store "$BELEGWERK_DATA/library/stores/academic-demo" \
  --notes "$BELEGWERK_DATA/viewer/notes" --chains "$BELEGWERK_DATA/viewer/chains" \
  --aussagewerk-door "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --aussagewerk-store "$BELEGWERK_DATA/aussagewerk" --werkbank http://127.0.0.1:18796
```

Open the viewer at `http://127.0.0.1:18791/` and Werkbank at
`http://127.0.0.1:18796/`. These local applications bind to loopback. Do not put them
behind a public proxy or change their bind address. The viewer's statement-store
child process uses `python3` from PATH; `uv run` supplies its project interpreter,
and the private tools alias supplies the pinned interpreter to Werkbank-generated
commands. Foreground HTTP startup and browser PDF/evidence checks passed in the
isolated native walkthrough. Use manual startup; the LaunchAgent installer is
outside this tested path.

## 8. Register a local agent client

Client registration is optional for the manual demo. The local Python helper in
the demo walkthrough can exercise the Belegwerk MCP door directly without an agent
or paid service. Aussagewerk is currently a command-line door, not another MCP server.
An agent with shell access calls its `system/aussagewerk.py` and reads `instructions`
before asking or drafting. It may write proposals only on the human owner's instruction;
entry and attestation belong to the human owner.

For Codex, the user can add this table to their existing private configuration
`~/.codex/config.toml`, merging it without overwriting other settings:

```toml
[mcp_servers.belegwerk_demo]
url = "http://127.0.0.1:18765/mcp"
```

Codex supports a named MCP table with a Streamable HTTP `url`; see the
[official OpenAI MCP configuration documentation](https://developers.openai.com/codex/mcp#configure-with-configtoml).
Use a distinct demo registration so an existing real-library entry remains intact.
Quit and restart the agent app, then call the demo door's `instructions`, followed
by `instructions(section="calling")`. Use its returned trace identifier on subsequent
search/read/cite calls. Ask for lexical search for `amberleaf`, limit 3. Do not assume
an already-open process acquired a new registration.

Claude Code's alternative, after its CLI is installed independently:

```sh
claude mcp add --transport http belegwerk_demo http://127.0.0.1:18765/mcp --scope user
claude mcp list
```

The syntax is checked against the [official Claude MCP documentation](https://code.claude.com/docs/en/mcp#user-scope).
Both client registrations are **not run**. A subscription or
agent account may have its own costs; neither is required for the local demonstration.

## 9. Run the invented academic demonstration

Follow [the demo walkthrough](demo/README.md). It covers intake, OCR, word search,
exact passage verification, citation limits, PDF display, waiting drafts, notes,
chains, the human owner's entry and persistence after restarting all three services.
The supporting `prepare_demo_requests.py` helper is included beside this guide.
The runtime sources retained in the alpha.6 matched set passed the core walkthrough,
including human entry and same-store restart. The alpha.6.1 installation check
passed the walkthrough, including the human owner's entry and its persistence after
a same-store restart; only the trace register step was not checked. Its repeat on
the corrected publication files passed the walkthrough up to the entry; the human
owner's entry and the restarts were not repeated there. Fresh-Mac
prerequisites and cloning from public GitHub were not yet checked at the time of
release; see section 12 and the
[release notes](RELEASE-NOTES.md).

## 10. Optional embeddings

**Skip this section for the default demonstration.** Every default profile keeps
`features.embeddings = "off"`. Meaning search requires an explicit provider choice
and an index made with that provider's fixed model. Ollama supports local paper
and statement search; OpenAI supports both through its external API. Their vectors
are not interchangeable. Other local providers/models are not supported in this release.

### Local paper and statement search with Ollama and Qwen3

Install [Ollama for macOS](https://docs.ollama.com/macos) separately. The tested
reference is Ollama 0.40.4 with
[Qwen3-Embedding 0.6B](https://ollama.com/library/qwen3-embedding:0.6b), Q8_0 weights
(about 639 MB), producing 1,024-dimensional vectors. The application fixes that
model and dimensions; it does not download a model automatically. Ollama manages
its own models/configuration outside the application repositories. Initial
installation and model download need internet; embedding requests use loopback
and need no API key or paid provider. Downloads/updates are separate from inference.

Stop the three Belegwerk services before changing their private profile. For an
explicit foreground Ollama server, quit an already-running Ollama app first and
keep this command running in a fourth terminal:

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 ollama serve
```

This uses loopback and disables Ollama's cloud features; see its
[server configuration and local-only guidance](https://docs.ollama.com/faq). In
another terminal, obtain the fixed model and check the installed runtime:

```sh
export OLLAMA_HOST=127.0.0.1:11434
ollama --version
ollama pull qwen3-embedding:0.6b
ollama list
```

Edit the existing private profile tables; keep the other feature keys such as
`grobid = "off"`, and do not append a second `[features]` table:

```toml
[features]
embeddings = "ollama"

[embeddings.ollama]
url = "http://127.0.0.1:11434"
```

Only numeric `127.0.0.1`, HTTP and an explicit port are accepted. Proxies and HTTP
redirects are not used. No OpenAI key is read and no external provider is used as
fallback. Build a separate local-model index from the already ingested demo:

```sh
export OLLAMA_INDEX_ROOT="$BELEGWERK_DATA/library/ollama-indexes"
cd "$BELEGWERK_APPS/belegwerk-search"
"$BELEGWERK_UV" run --no-sync bw-search build \
  --store "$BELEGWERK_DATA/library/stores/academic-demo" \
  --index "$OLLAMA_INDEX_ROOT" --profile v4 --embed --workers 1
```

`--embed` is deliberate; it refuses if the profile is still off. Local builds
require no spend cap and report zero API spend. Check success, failed-paper counts
and vectors written before continuing. Repeating the same command resumes missing
vectors without duplicating committed work; interruption commits at paper boundaries.
Cross-index `--reuse-from` is unavailable for local embeddings.

```sh
export OLLAMA_INDEX="$OLLAMA_INDEX_ROOT/academic-demo/v4-v4@1.2.2__qwen3e-06b-1024-f32"
(
set -eu
test -f "$OLLAMA_INDEX/index.sqlite"
test -f "$OLLAMA_INDEX/profile.json"
"$BELEGWERK_UV" run --no-sync bw-search status --index "$OLLAMA_INDEX" --json
test ! -e "$OLLAMA_INDEX_ROOT/academic-demo/current"
test ! -L "$OLLAMA_INDEX_ROOT/academic-demo/current"
ln -s "$(basename "$OLLAMA_INDEX")" "$OLLAMA_INDEX_ROOT/academic-demo/current"
)
"$BELEGWERK_UV" run --no-sync bw-search query --index "$OLLAMA_INDEX" \
  --mode semantic --limit 3 --json "Did wider gaps accelerate completion?"
"$BELEGWERK_UV" run --no-sync bw-search query --index "$OLLAMA_INDEX" \
  --mode semantic --limit 3 --json \
  "Welche Anordnung der Schilder verkürzte im erfundenen Versuch die benötigte Zeit?"
```

Preserve any existing `current` link. Set the profile's existing `paths.indexes`
to `"library/ollama-indexes"` and `library.index_profile` to `"current"`. Restart
the three services using
`DEMO_INDEX="$BELEGWERK_DATA/library/ollama-indexes/academic-demo/current"`,
updating explicit `--index` arguments too; flags override the profile. In the
viewer's Belegwerk tab choose **Bedeutung** (meaning) or **beides** (hybrid). On a
narrow browser pane, widen it to show the sidebar. Nearest passages are candidates:
check the source before treating a result as support.

#### Build Aussagewerk's separate local statement index

The same shared profile also enables local statement embeddings. First inspect
its pending work, then build explicitly:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" index --status --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" index --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" ask "Did wider gaps accelerate completion?" \
  --also "Welche Anordnung der Schilder verkürzte im erfundenen Versuch die benötigte Zeit?" \
  --mode semantic --limit 3 --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" \
  ask "Welche Anordnung der Schilder verkürzte im erfundenen Versuch die benötigte Zeit?" \
  --also "Did wider gaps accelerate completion?" --mode hybrid --limit 3 --json
```

This searches statements already in the store, including proposed statements;
it does not search or enter waiting drafts. The normal status filters and human
review remain unchanged. Reads by meaning refresh the index when wordings change;
lexical reads refresh only its word side without model calls. A semantic result
is a retrieval candidate, not an attestation or a verification of its evidence.

Statement vectors share the derived `index.sqlite` with their word index, with
model-specific cache keys. Switching between OpenAI and Qwen rebuilds the model's
wording references and preserves the other provider's vectors. Repeating `index`
reuses existing vectors, and a failed/interrupted build resumes committed batches.
Local input tokens are counted separately from historical paid OpenAI tokens;
local build/query spend is zero. No OpenAI key is read. Paper search and evidence
checks continue through Belegwerk as before.

Allow working memory in addition to the model file. On one Apple M5 Max with
48 GiB RAM, the loaded runner's maximum measured physical footprint was about
945 MiB, separate from the daemon's 15 MiB. Warm English/German engine-query
medians were about 23/25 ms; the first query including loading took about 4.8 s.
These observations do not establish a minimum memory requirement. Queries time
out after 30 seconds and index batches after 120 seconds. Missing models, oversized
input and unavailable Ollama fail explicitly without silent truncation. Lexical
search remains available; a failed semantic search does not silently switch providers.

To disable the option, stop the three Belegwerk services, restore
`embeddings = "off"`, `paths.indexes = "library/indexes"` and the original lexical
`DEMO_INDEX`/explicit arguments, then restart. Existing vectors can remain on disk.
Stop the foreground Ollama server with Ctrl-C when it is no longer needed.

### OpenAI embeddings

The external opt-in uses fixed `text-embedding-3-large` with 1,024 stored
dimensions. Private key storage and the paper-index build ceiling are described
below. Ollama does not need that key or ceiling.

OpenAI embedding requests send document passages, query text and, when Aussagewerk's
semantic index is used, statement text to the external provider. Choose the private
data folder you intend to enable and stop its three services before editing its
profile. Enabling the shared profile affects Belegwerk and Aussagewerk together.
This section is documentation only: paid calls and these opt-in commands were
**not run** during preparation.

#### Store the API key privately

Use an OpenAI API key with access to the embeddings endpoint. Keep it outside all
application repositories. In the terminal whose `BELEGWERK_DATA` points at the
chosen private installation:

```sh
umask 077
mkdir -p "$BELEGWERK_DATA/credentials"
chmod 700 "$BELEGWERK_DATA/credentials"
touch "$BELEGWERK_DATA/credentials/openai.env"
chmod 600 "$BELEGWERK_DATA/credentials/openai.env"
nano "$BELEGWERK_DATA/credentials/openai.env"
```

In the editor, add or update the single assignment `OPENAI_API_KEY=YOUR_ACTUAL_KEY`,
then save and exit. Enter the actual key only in that private editor; do not paste
it into chat, a public configuration example, a shell command or a log. Preserve
any existing credential file rather than replacing it blindly.

Both applications use the process's `OPENAI_API_KEY` first, then this private file.
To use the file consistently, remove an old environment override in each service
terminal with `unset OPENAI_API_KEY`. Do not use the deprecated checkout-local
`.env` fallback. No key belongs in `profile.toml`.

Edit the chosen private profile's existing features table:

```toml
[features]
embeddings = "openai"
```

Keep its other feature keys, including `grobid = "off"`; do not append a duplicate
`[features]` table. The default profile example remains unchanged.

#### Create an index with an explicit estimated-spend ceiling

This example builds in a separate private index root so the default lexical index
remains available. It uses the guide's invented `academic-demo` store. For another
installation, substitute its actual store directory name consistently.

```sh
export OPENAI_INDEX_ROOT="$BELEGWERK_DATA/library/openai-indexes"
cd "$BELEGWERK_APPS/belegwerk-search"
"$BELEGWERK_UV" run --no-sync bw-search build \
  --store "$BELEGWERK_DATA/library/stores/academic-demo" \
  --index "$OPENAI_INDEX_ROOT" --profile v4 --embed --max-spend-eur 1 --workers 1
```

The explicit EUR 1 value is this example's estimated ceiling, not a recommended
budget for an arbitrary corpus. Choose an amount before running. `--embed` requires
`--max-spend-eur`; do not combine it with `--no-embed`. If the profile still says
`off`, the command refuses embedding rather than overriding that default.

The application counts pending text tokens before contacting the provider and
refuses if the estimated cost of this invocation exceeds the ceiling. The estimate
uses the application's built-in conversion/rate assumptions; it is not a guaranteed
invoice limit or an OpenAI account budget. The summary reports cumulative estimated
embedding spend for that index, which can exceed one invocation's ceiling after
several runs. A refused preflight may already have created the local lexical index,
but does not send its pending embedding requests. Repeating a successful build
embeds only eligible chunks still missing vectors; it does not charge again for
vectors already stored successfully.

Check command success and the build summary: zero failed papers, vectors created,
and the measured token/spend report. Do not assume every chunk receives a vector;
the embedding role selection excludes some material, such as bibliography.

```sh
export OPENAI_INDEX="$OPENAI_INDEX_ROOT/academic-demo/v4-v4@1.2.2__te3l-1024-f32"
(
set -eu
test -f "$OPENAI_INDEX/index.sqlite"
test -f "$OPENAI_INDEX/profile.json"
"$BELEGWERK_UV" run --no-sync bw-search status --index "$OPENAI_INDEX" --json
test ! -e "$OPENAI_INDEX_ROOT/academic-demo/current"
test ! -L "$OPENAI_INDEX_ROOT/academic-demo/current"
ln -s "$(basename "$OPENAI_INDEX")" "$OPENAI_INDEX_ROOT/academic-demo/current"
)
```

This is the declared profile-directory name for this release. Create the
`current` link only if that link is absent and the build succeeded; preserve an
existing link. To make this new index the chosen installation's served index, edit
the existing profile keys to `paths.indexes = "library/openai-indexes"` and
`library.index_profile = "current"`. Restart the three services with
`DEMO_INDEX="$BELEGWERK_DATA/library/openai-indexes/academic-demo/current"`, updating
any explicit `--index` flags too. Explicit flags take precedence over the profile.

#### Query costs and Aussagewerk's separate index

With the chosen installation enabled, an optional semantic smoke query is:

```sh
cd "$BELEGWERK_APPS/belegwerk-search"
"$BELEGWERK_UV" run --no-sync bw-search query --index "$OPENAI_INDEX" --mode semantic \
  --limit 3 --json "spacing labels in the fictional sorting task"
```

This query makes another paid request. The build ceiling does **not** cover query
embeddings, the door's semantic startup warm-up, repeated future builds or
Aussagewerk. Lexical queries do not need a query embedding.

Aussagewerk's statement index is separate from the paper index. Inspect it without
spending:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" index --status --json
```

The result reports statement wordings without vectors. If the owner deliberately
chooses to embed those statements, the existing command is:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" index --json
```

**Aussagewerk currently has no `--max-spend-eur` option.** Its semantic and hybrid
reads can refresh the statement index and send statement wordings still missing
vectors; querying by meaning also adds a query embedding. Its lexical reads refresh
only the word index and do not request embeddings. Do not infer a shared spending
cap from Belegwerk's build flag. Use `index --no-embed` for an explicit word-index-only
refresh and leave the shared profile off when external embedding calls are unwanted.

To return to the default, stop services, set the existing profile value back to
`embeddings = "off"`, restore `paths.indexes = "library/indexes"` if using the
original lexical index, and restart with its original `DEMO_INDEX` and explicit
paths. Existing vectors need not be deleted; the off setting disables their semantic
use. GROBID remains off throughout.

## 11. Manual updates

Stop the three foreground services before replacing application revisions. Let intake
finish or stop cleanly. Record each installed component's revision with
`git -C "$BELEGWERK_APPS/<component>" rev-parse HEAD` and preserve local edits.
Use the six compatible refs in the next release announcement, repeat production sync
with the pinned interpreter, then restart with the same profile and private data.
Run the demo checks and read back the entered statement and linked notes/chain.
Do not update components independently or run `uv lock` to force compatibility.

Backups are the installation owner's responsibility; see the [README](README.md).
The alpha supplies no backup service, backup configuration or monitored recovery
procedure. Local history/export files are not a substitute for owner-managed backups.

For each component, substitute the component name and its ref from the release
announcement, after checking its status and preserving local edits:

```sh
export NEXT_BELEGWERK_RELEASE='REPLACE_WITH_THE_NEXT_MATCHED_PUBLISHED_TAG'
(
  set -eu
  test "$NEXT_BELEGWERK_RELEASE" != 'REPLACE_WITH_THE_NEXT_MATCHED_PUBLISHED_TAG'
  for component in belegwerk-pdf2multiview belegwerk-cutter belegwerk-search \
                   belegwerk-door beleg-viewer aussagewerk; do
    git -C "$BELEGWERK_APPS/$component" status --short
    test -z "$(git -C "$BELEGWERK_APPS/$component" status --porcelain)"
  done
  for component in belegwerk-pdf2multiview belegwerk-cutter belegwerk-search \
                   belegwerk-door beleg-viewer aussagewerk; do
    git -C "$BELEGWERK_APPS/$component" fetch --tags origin
    git -C "$BELEGWERK_APPS/$component" rev-parse --verify "$NEXT_BELEGWERK_RELEASE^{commit}"
  done
  for component in belegwerk-pdf2multiview belegwerk-cutter belegwerk-search \
                   belegwerk-door beleg-viewer aussagewerk; do
    git -C "$BELEGWERK_APPS/$component" checkout --detach "$NEXT_BELEGWERK_RELEASE"
  done
)
```

The current release is the six-component `v0.1.0-alpha.6.1` set. For an update,
replace the placeholder only with the next release's explicitly matched tag. This
block checks every tree and fetches every target before switching any component.
If a later switch or sync fails, keep services stopped until the entire matching set
is restored or completed; do not start a mixed set. Preserve local edits separately
before proceeding. Never use `checkout --force` or `reset --hard` to discard them.

If a future release changes a store format, follow that release's explicit migration
instructions. Never run an older version blindly against a possibly upgraded store.

## 12. Validation status of this release

**The alpha.6.1 installation check passed on 29 November 2026.** Alpha.6.1 changes
search, viewer and Aussagewerk code, the dependency locks and the documents (see the
[release notes](RELEASE-NOTES.md#alpha61-patch)). The check had two parts. Its first
run, made before the Aussagewerk changes and document corrections, ran on native Apple Silicon
macOS 26.6.2 with six fresh local clones of the release commits, a new private tools
folder (uv 0.12.16, Dolt 2.4.2, Python 3.12.12, OCRmyPDF 16.11.1), five
`uv sync --locked --no-dev` environments whose lock files the installation left
unchanged, a new fictional
profile and data folder, cold model caches and isolated folders. All six clones were
clean afterwards. The host's native tools were reused read-only (Tesseract 5.5.2 with
`eng` and `osd`, Ghostscript 10.07.1, qpdf 12.2.0, Git 2.51.2, Homebrew 7.0.15); this
was not a fresh OS or user account. Sections 1 to 7 of this guide and sections 1 to 6
of the demo walkthrough were followed, through the human owner's entry and the restart
after it. No existing installation, data or service was touched. Paid/API spend
was zero.

Passed: intake of the fictional two-page paper with one success, zero failed and zero
failed OCR, native page 1 text kept and page 2 OCR, in 97.5 seconds with cold model
caches; a lexical index of 1 paper, 11 chunks and zero vectors, built in 1.6 seconds;
word searches for the scan-only word `amberleaf` (PDF position 2) and `spaced labels`;
two exact passage verifications over the HTTP MCP door, one occurrence each at PDF
positions 1 and 2; waiting-request check, preview, submission and status with three
drafts and four Beleg references to two passages. In a Chromium-based browser both
PDF pages rendered, the `amberleaf` hit was highlighted on PDF position 2, the note
showed three boxes with four matching verified Belege, the chain resolved the three
waiting drafts and Werkbank listed three open drafts and none entered, with no
console errors. After the three services were stopped and started on the same store,
the waiting status (three drafts), the word-search hit and the PDF, note and chain
were unchanged. The human owner then entered one fictional statement with its
selected Beleg himself, through the complete Kontrollblick in Werkbank; no agent
clicked or ran the entry. Readback from the store showed the statement attested and
authored by the owner, with one Beleg whose quote is verified; the waiting list
reported one draft entered and two still waiting. In the viewer the note and chain
resolved the entered draft to the stored statement, and the two other drafts still
showed as waiting. After a second stop and start of the three services on the same
store, the statement readback and the waiting status were identical, the word search
returned the same hit, note and chain resolved to the same stored statement, both PDF
pages rendered and there were no console errors. The installation occupied about
3.5 GiB as measured by `du`: private tools 1.6 GiB (uv's cache 1.2 GiB), the six
clones with their five environments 1.4 GiB, downloaded models 0.5 GiB and demo data
under 2 MiB; files shared between uv's cache and the environments may be counted
twice.

The check was repeated the same day on the corrected files: six fresh local clones,
the five locked production environments (lock files unchanged by the installation)
and a new fictional profile and data folder; the private tools and downloaded models
of the first run were reused. Passed: intake of the two-page paper (one success, zero
failed, page 2 OCR; 66.5 seconds with reused models); a lexical index of 11 chunks
and zero vectors; both word searches; two exact passage verifications over the HTTP
MCP door; a fresh empty statement store whose commits carry no co-author line; the
three services; waiting check, preview, submission and status (three drafts, four
Beleg references); and in a Chromium-based browser the start page, both PDF pages,
the note with its verified Belege, the chain and the Werkbank list, without console
errors. Not repeated on the corrected files: the human owner's entry and the
restarts. The automated suites passed on the corrected files: search 205 (1 skipped),
MCP door 186 (1 skipped), viewer Python 335, viewer JavaScript 73, cutter 172, PDF
intake 134 and Aussagewerk 967.

Not repeated with alpha.6.1: the trace register, because the demo profile keeps the
door log off and the register call reported no door log; optional embeddings; a
real-browser check of the blank-page fix with a tagged PDF (the demo PDF is not
tagged; an automated test covers the fix); client registration; manual matched-set
updates; public GitHub cloning; a fresh Mac or the declared minimum macOS 15.

Everything below in this section describes checks made with alpha.6 and earlier
versions.

The 14 October native Apple Silicon walkthrough used six fresh local
clones, private versioned tools, five `uv sync --locked --no-dev` environments,
new fictional data and cold model/tokenizer caches. Locks were unchanged. Existing
native OCR/PDF tools were reused read-only; this was not a fresh OS or user account.
Existing installations, data and services were not modified.

Passed: one fictional two-page Docling intake, native page 1 preservation and page 2
OCR; lexical indexing and scan-only word search; two exact MCP quote verifications;
waiting request preview/submission/readback; browser PDF, note/chain and evidence
highlights; service and browser restart. Intake took 107.178 seconds, with one success
and zero failed OCR; the first index build took 2.252 seconds for 11 chunks and
zero vectors. Paid/API spend was zero.

Immediate restart exposed a TIME_WAIT false refusal in the original port check.
The corrected check was verified on native macOS against unused ports, preserved
loopback/wildcard listeners and a confirmed closed connection in TIME_WAIT. The
missing-folio fix has focused ingestion/display regressions: absent printed folios
stay empty, while valid Roman and numeric labels remain unchanged. Detailed private
evidence is retained outside the public repositories; no private corpus is shipped.

Human entry of one fictional statement and its selected Beleg was read back as
attested, with two other drafts still waiting. Same-store service restart preserved
the complete statement, evidence, answers, wordings and resolved note/chain content.
Backup/restore is owner-managed and is not a release acceptance requirement.

The optional Ollama path was checked separately on 15 October with native Ollama
0.40.4 and Qwen3-Embedding 0.6B. The integrated release copies built a fresh
11-chunk/11-vector index with zero failed papers and zero API spend. A repeat
build added no vectors. English and German lexical/semantic/hybrid CLI searches,
real MCP bilingual calls, viewer search/PDF/settings and the compatible Aussagewerk
review page passed. An unavailable backend failed meaning search explicitly while
word search worked; an omitted profile kept the CLI lexical with zero input tokens.
The isolated demonstration was also reviewed by the human owner before integration.
The paper-side automated suites passed with alpha.5: search 186 tests (1 skipped),
MCP door 186 (1 skipped), viewer Python 335 and viewer JavaScript 71. These runtime
sources are unchanged in alpha.6. The statement addition passed all 967 Aussagewerk
tests and a native Ollama/Dolt check with seven invented proposed statements.
English/German semantic and hybrid calls ranked both matching result statements
first; builds and queries reported zero API spend. Rebuilding reused all seven
vectors, and searches left the statements and Dolt commit unchanged. Unavailable
Ollama and the off setting left lexical reads working. New local statement files
passed lint; existing edited files retain their baseline warnings. Existing
unrelated formatting differences remain unchanged.
Fresh-user Ollama installation and first-time key creation remain untested; this
check reused the isolated model cache and an existing native Ollama setup.

The separate fresh macOS 26.3 guest passed native prerequisites, all five locked
production environments and the alpha.4 core workflow: cold intake/OCR, lexical
search, exact MCP verification, Safari rendering, human entry and same-store
service restart. That baseline used no credentials or embeddings. The alpha.6
optional embedding additions were validated separately on native Apple Silicon;
they have not been exercised inside that guest. The alpha.6 application dependency
locks were unchanged from the guest-tested baseline; this does not hold for
alpha.6.1, which changed the locks, and the guest test was not repeated with it.

Not run: the declared minimum macOS 15; optional client registration; manual
matched-set updates; public GitHub cloning; or a fresh-user Ollama GUI install.
The successful macOS 26.3 run does not establish behavior on every supported OS.

The inherited `regex` licensing question remains unresolved and documented in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The maintainer accepts that
uncertainty for the source alpha while pursuing upstream clarification. It does
not block this source alpha; acceptance does not establish compatibility or clear
a future redistributed binary/container environment.

Known demo limit: file metadata supplies a filename title, not author/year extraction.
The current research cite result verifies the passage but reports `Unknown author
(n.d.)` and no recoverable printed folio for this PDF. It separately reports PDF
positions 1 and 2. Do not invent bibliographic metadata or call these positions
printed pages. The visible fictional names and references in the PDF are not real
sources. An agent's exact quote verification and a human's statement attestation
still do not turn invented numbers into real evidence.

The viewer's **Finden** searches the original PDF's native text layer. Use the
**Belegwerk** tab to search indexed OCR text on the scanned page; `amberleaf` is the
demo check. An unknown printed folio is shown as missing, never as a guessed PDF
position. Legacy stored labels are not rewritten by the missing-folio correction.
