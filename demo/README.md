# Fictional academic demonstration

Part of the [public alpha](../RELEASE-NOTES.md), supported first on macOS Apple
Silicon. Start with the [installation guide](../INSTALL.md).

**Walkthrough for v0.1.0-alpha.6.1, 29 November 2026; its steps are unchanged since
alpha.6 of 15 October 2026.** Alpha.6 added optional local paper and statement
embeddings while keeping this default exercise lexical and its dependency locks
unchanged. Intake/OCR, browser, human entry and same-store restart
passed both on the base installation and in a fresh macOS 26.3 guest at alpha.4.
The optional local embedding additions were tested separately on a native Mac.
For the additional English/German meaning-search demonstration, use the
[optional Ollama instructions](../INSTALL.md#10-optional-embeddings) after completing
this default exercise.

[academic-example.pdf](academic-example.pdf) is a wholly invented two-page article,
"Spacing labels in a fictional seed-sorting task". People, institute, observations,
data, journal and references are fictional. No experiment was conducted. Never use
the PDF as real evidence. Page 1 contains native text. Page 2 is a 300 dpi raster
image with no embedded text; its unique word `amberleaf` tests OCR. Mock crowded-label
times average 42 seconds and spaced-label times average 36 seconds, eight invented
pairs. The six-second difference says nothing about real people.

No actual third-party paper or research material was used. Fictional bylines are
characters in the example, not attribution to a real study. Application author and
public contact remain Michael Zehetleitner and the repositories' GitHub Issues.
The example is intended to accompany the project's version-3-only GNU Affero
General Public License release; its AGPL-3.0-only license and required notices are included.

## 1. Start from a fresh isolated installation

Follow [INSTALL.md](../INSTALL.md) through service startup. Keep its fresh fictional
profile and private data folder, `~/Belegwerk-Demo-Daten`, separate from real work.
Embeddings and GROBID are off. There are no API keys or paid calls in this exercise.
Native dependencies and the first model/tokenizer downloads still need internet.

Use these variables in the walkthrough terminal:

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

Intake must report one successful two-page paper and no failed OCR. Search build must
report one indexed paper and zero vectors/spend. Inspect the imported paper receipt:
page index 0 is native; page index 1 requests and receives OCR. The preparation run
passed these checks. Intake preserves the unmodified source PDF, so the source viewer
may lack selectable text on its scanned page even though OCR text is searchable.

## 2. Word search and exact passage verification

```sh
cd "$BELEGWERK_APPS/belegwerk-search"
"$BELEGWERK_UV" run --no-sync bw-search query --index "$DEMO_INDEX" --mode lexical \
  --limit 3 --json amberleaf
"$BELEGWERK_UV" run --no-sync bw-search query --index "$DEMO_INDEX" --mode lexical \
  --limit 3 --json "spaced labels"
```

Both searches must return the fictional paper. The first establishes that OCR text
from PDF position 2 reached the index. Save the returned document identifier as the
identifier of this fictional paper, not as a statement identifier. Identifiers are
computed from the source file; do not copy a real library's identifier into the demo.

With the demo HTTP door running, prepare verified drafts and viewer files:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/belegwerk-door/prepare_demo_requests.py" \
  --aussagewerk-system "$BELEGWERK_APPS/aussagewerk/system"
```

The supporting helper is included at that location in the matched release. It uses the standard-library
Aussagewerk MCP client. It calls `instructions` and its parameter section, searches
lexically, reads returned source text, cites two exact occurrences, and asks for the
trace register. The register is available only when the door log is on; the demo
profile keeps it off. It writes only demo request/evidence files and viewer notes/chains
under the private data folder. It creates no statement and no waiting-room entry.
The HTTP helper passed against the isolated local services, including both exact
source verifications.

The exact passages verified in preparation are:

> In the invented dataset, spaced labels reduced mean sorting time from 42 seconds to 36 seconds.

> The mock study cannot support conclusions about real participants.

Verification found one exact occurrence of each, in PDF positions 1 and 2. The current
file-metadata route does not supply fictional author/year metadata; research citation
returns `Unknown author (n.d.)` with a missing-printed-page warning. Keep its PDF
position explicitly labelled. Do not infer a page locator from the PDF's visible
number, title or mock abstract. Read the full `cite` result, including
`citation_error`; verified bytes alone are not complete bibliographic metadata.

The helper saves source responses in private `demo/passages.json` and three proposed
wordings in private `demo/waiting-request.json`. Those files record invented values
only. Draft labels `result`, `limit` and `conclusion` mean the reported mock numbers,
their limitation, and the conclusion that they must not count as real evidence.

## 3. Display the PDF

Read the viewer address from private `demo/preparation-result.json`; open it at the
demo viewer's origin, `http://127.0.0.1:18791`. It names the fictional paper and the
note `academic-demo`. Initially the note's draft references are unresolved because
the waiting list has not been submitted. To see just the paper, replace the fragment
with `#kapitel`. To search the OCR text, use `#suche=amberleaf`.

Verify both pages load and the intended words match the page image. OCR is an
interpretation of the image and can be wrong. A locator that lacks reliable page
placement must remain flagged; inspect PDF position 2 itself. The source scanned
page has no text selection layer; do not expect every source-text selection gesture
to work there. Native page 1 can be used for the manual passage-selection handoff.
Browser rendering and native/scanned evidence highlights passed on both pages.

## 4. Publish drafts into the demo waiting room

Only the fresh fictional owner's store is used. These commands check source
evidence over the local HTTP door, then preview and submit the list:

```sh
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" instructions
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" waiting check \
  "$BELEGWERK_DATA/demo/waiting-request.json" --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" waiting submit \
  "$BELEGWERK_DATA/demo/waiting-request.json" --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" waiting submit \
  "$BELEGWERK_DATA/demo/waiting-request.json" --write --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" waiting status academic-demo --json
```

Stop if any command reports `ok: false`. Full checking, preview, submission and
readback passed for three drafts and four Beleg references (two unique source
passages, reused by the conclusion). Structure-only checking never verifies
source quotes and cannot replace the full check. Submitting a list creates drafts,
not statements or rulings. Identical retries preserve existing content; changed
content under the same list name is refused.

## 5. Notes, chains and the human owner's entry

Reload the PDF note, then open `http://127.0.0.1:18791/kette/academic-demo`.
The note includes commentary linked to verified source passages and references to
waiting drafts. The chain names the reported values and limitation as premises,
and a possible conclusion. Their proposed sentences live in the waiting room;
the note and chain contain references, not copied proposal text. This chain is an
illustration of reasoning about fictional content, not real academic evidence.
Shape checks and reference resolution through running services passed.

Open the Werkbank link returned by waiting submission, on port 18796. The human
owner reads the exact proposed wording and passages, compares them to the PDF,
chooses the draft and its Belege, and saves any wording or note edits. For this demo,
choose the reported-values draft only after confirming that it explicitly says the
paper and values are fictional. Keep the limitation visible during review.

On the **complete Kontrollblick** (review overview), the human owner checks exactly
what will enter and clicks **Eintragen** (Enter). The agent must not click or run
attestation on the owner's behalf. Do not describe UI review as entry until the
store reports it. A human's attestation means the statement faithfully describes
the fictional source; it does not attest that an experiment took place.

Record the statement identifier returned by the actual entry, together with its
fictional wording. Read it back, replacing the placeholder with that real demo result:

```sh
export DEMO_STATEMENT='REPLACE_WITH_THE_RETURNED_DEMO_STATEMENT_ID'
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" statement show "$DEMO_STATEMENT" --full --json
"$DEMO_PYTHON" "$BELEGWERK_APPS/aussagewerk/system/aussagewerk.py" \
  --store "$BELEGWERK_DATA/aussagewerk" waiting status academic-demo --json
```

Check the stored wording, author/owner, status, source quotes and actual identifier.
The waiting-room result must mark that draft entered and name its statement.
The note and chain should now resolve that reference to the stored statement;
the other drafts remain waiting. On native page 1 the owner may alternatively mark
a passage in the PDF and hand its draft to Werkbank `/neu`; any writing/entry there
is also the owner's own click. Entry through the complete Kontrollblick passed;
this alternative native-page handover remains untested.

## 6. Persistence after restart

Before stopping services, keep the statement's readback JSON and waiting-status JSON
in the private demo folder. Stop all three foreground services with Ctrl-C, then
restart the same commands from INSTALL.md with the same profile and data folder.
Do not create a new store or rerun the preparation helper over edited demo files.

Run the same `statement show "$DEMO_STATEMENT" --full --json` and
`waiting status academic-demo --json` commands again. Compare wording, author,
status, Belege, statement identifier, draft state, saved human note and wordings.
Reload the PDF note and chain; both must resolve to the same stored statement and
the same remaining drafts. Run word search for `amberleaf` again. The paper, search
index and statement database are disk-backed, while a selection still only in the
viewer page is an unsaved draft and should not be expected to survive restart.
This same-store persistence check passed for the human-entered fictional statement,
its Beleg, initial wording and saved selection; the two other drafts remained waiting.

## 7. What passed and what remains

Passed with existing runtimes: two-page PDF generation and visual review; 1,534
extractable characters on native page 1 and zero on image page 2; intake/OCR; one
paper indexed into 11 chunks with zero vectors; scanned keyword search; two exact
passage verifications; note/chain parsing; fresh empty store; waiting request
structure. All focused application work used an isolated private data folder and
zero API spend.

Fresh project dependency installation, HTTP transport, waiting submission, browser
review and the human owner's entry passed with alpha.6, and again in the alpha.6.1
installation check of 29 November 2026 (entry and restarts in its first run, before
the publication corrections). The entered statement and its
evidence/answers/wording survived same-store service restarts.
Fresh-Mac native prerequisites, public-network installation and manual updates remain
untested. Backups and restoration are each owner's responsibility, as described in
the [README](../README.md), and are not alpha acceptance requirements. No statement
was attested or inserted into any real store.

The fictional PDF is original demonstration material under the project license. Its reproducible source is `../generate_academic_example.py`; that optional developer script needs ReportLab and PyMuPDF in a separate development environment. Those tools are not added to the runtime dependencies.
