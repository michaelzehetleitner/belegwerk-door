# Public alpha release notes

**Release: v0.1.0-alpha.6.1 — 29 November 2026.** This is the first public release.
It consists of the six repositories listed below, each published on GitHub with the
tag `v0.1.0-alpha.6.1`. Alpha.6.1 is the alpha.6
version of 15 October 2026 plus a small patch: search fixes, one viewer fix,
Aussagewerk clean-ups, library updates and document corrections (see
[alpha.6.1 patch](#alpha61-patch)). Its installation check
passed on 29 November 2026 on native Apple Silicon macOS (see
[Completed checks](#completed-checks)); the other checks reported below were made
with alpha.6 and earlier versions.

The alpha.6 version adds local statement embeddings alongside the existing paper
search, using Ollama and Qwen3-Embedding 0.6B. Embeddings remain off by default.
Alpha.6 left dependency locks unchanged.

## Scope and installation

This first public alpha supports **macOS on Apple Silicon (arm64)** through a
manual installation guide. The prerequisite target is macOS 15 or newer; the
completed native application walkthrough ran on macOS 26.6.2. Intel Macs, Linux
and Windows are unverified for this release. No packaged installer, application
bundle or container image is provided by this source release.

Install these six repositories side by side at the same declared tag:

| Repository | Role | Compatible source ref |
|---|---|---|
| [belegwerk-pdf2multiview](https://github.com/michaelzehetleitner/belegwerk-pdf2multiview) | PDF intake and OCR | `v0.1.0-alpha.6.1` |
| [belegwerk-cutter](https://github.com/michaelzehetleitner/belegwerk-cutter) | Text-cutting library | `v0.1.0-alpha.6.1` |
| [belegwerk-search](https://github.com/michaelzehetleitner/belegwerk-search) | Passage indexing and search | `v0.1.0-alpha.6.1` |
| [belegwerk-door](https://github.com/michaelzehetleitner/belegwerk-door) | Local MCP service and shared installation guide | `v0.1.0-alpha.6.1` |
| [beleg-viewer](https://github.com/michaelzehetleitner/beleg-viewer) | Browser PDF and evidence viewer | `v0.1.0-alpha.6.1` |
| [aussagewerk](https://github.com/michaelzehetleitner/aussagewerk) | Statement store and human review workbench | `v0.1.0-alpha.6.1` |

Use the [installation guide](INSTALL.md) for the exact prerequisite versions,
private tools bootstrap, five locked Python environments, private profile, three
foreground services and matched-set updates. The reference tools are Python
3.12.12, uv 0.12.16, Dolt 2.4.2 and OCRmyPDF 16.11.1, with Tesseract, Ghostscript,
qpdf, Git and Homebrew as specified there. Keep configuration, credentials and
user data outside the application repositories.

The default [fictional academic demo](demo/README.md) uses lexical search with
embeddings and GROBID off. It needs no GPU, API key, OpenAI account or real research
library. Package installation and first model/tokenizer downloads require internet.
Optional Ollama paper embeddings use a separately installed loopback server and
the fixed `qwen3-embedding:0.6b` model, with no API key, paid request or remote
fallback. Local statements use the same Qwen model. OpenAI remains a separate
opt-in that sends text externally and can incur charges; consult the guide before
enabling either option.

## Alpha.6.1 patch

Alpha.6.1 is alpha.6 with the following fixes, Aussagewerk changes and library
updates. In all six repositories the documents were also corrected for publication
(links, status wording, third-party version tables, contract wording); no other
program behaviour changed.

Fixes:

- **Word search and ligatures (belegwerk-search).** Many PDFs store "fi", "fl", "ff"
  and similar letter pairs as one special character (ﬁ, ﬂ, ﬀ …). Word search now
  treats these and similar compatibility characters as the ordinary letters, so a
  typed "significant" also finds "signiﬁcant". The stored text stays exactly as in
  the PDF.
- **Reference lists without GROBID (belegwerk-search).** When a paper has no GROBID
  reference entries, the passages under a detected "References", "Bibliography",
  "Reference list", "Literaturverzeichnis", "Literatur" or "Quellenverzeichnis"
  heading no longer appear in default search results. A search limited to the
  bibliography still finds them. Tables under such a heading stay searchable.
- **Blank pages in the viewer (beleg-viewer).** A page of a tagged PDF no longer
  stays blank after fast scrolling.

Aussagewerk changes:

- The chain view no longer contains special layout, bridges and colouring for
  particular statements and one research topic; its general behaviour is unchanged.
- Backup commits in a statement store no longer carry an AI co-author line.
- The schema template and help texts use a neutral owner placeholder instead of
  fixed initials. New stores get the same tables as before; existing stores keep
  working.

Library updates, mostly to move past published security advisories:

| Repository | Updated libraries |
|---|---|
| belegwerk-search | pypdf 7.1.0 (now required exactly), certifi 2026.11.20, urllib3 2.8.0 |
| belegwerk-cutter | certifi 2026.11.20, urllib3 2.8.0 |
| belegwerk-pdf2multiview | certifi 2026.11.20, urllib3 2.8.0, filelock 4.3.2 |
| belegwerk-door | pypdf 7.1.0, certifi 2026.11.20, urllib3 2.8.0, mcp 1.30.0, PyJWT 2.15.1 |
| beleg-viewer | pypdf 7.1.0, certifi 2026.11.20 |

The PDF intake's pillow, docling, transformers and accelerate are unchanged; see
[Known issues](#known-issues).

**Upgrade note.** Update all six repositories together to `v0.1.0-alpha.6.1` and
repeat the production sync, as described in the
[installation guide](INSTALL.md#11-manual-updates). An index built with alpha.6 gets the
ligature fix once, on its next build; run a build after updating. The
reference-list change needs no rebuild.

The alpha.6.1 installation check passed; see [Completed checks](#completed-checks).

## Completed checks

On 29 November 2026 the alpha.6.1 installation check passed in two parts. The
first run, made before the Aussagewerk changes and document corrections, used
native Apple Silicon macOS 26.6.2 with six fresh local clones, a new private tools
folder, five locked production environments whose lock files the installation left
unchanged, cold model
caches and new fictional data. The host's native OCR/PDF tools were reused
read-only; this was not a fresh OS or user account.

- The fictional two-page paper passed intake in 97.5 seconds with cold caches:
  native page 1 text kept, page 2 OCR, zero failed OCR pages.
- Lexical indexing produced 11 chunks and zero vectors in 1.6 seconds. Search found
  the scanned page's unique word; two exact MCP source passages were verified.
- Waiting drafts, browser PDF rendering, the search highlight, note and chain passed
  without console errors. After all three services were restarted on the same
  store, the waiting drafts, search, PDF, note and chain were unchanged.
- The human owner then entered one fictional statement with its selected evidence
  himself. Readback showed it attested and authored by the owner, with a verified
  quote; note and chain resolved the entered draft to the stored statement, and two
  other drafts remained waiting. A second same-store restart of all three services
  left the statement, waiting status, search, note, chain and PDF unchanged.
- The installation occupied about 3.5 GiB, not counting the reused native tools.
  Paid/API spend was zero.
- A repeat on the corrected files the same day (six fresh local clones, the five
  locked environments with lock files unchanged by the installation, new fictional
  data; the first run's tools and downloaded models reused) passed intake in
  66.5 seconds, the lexical index, both word searches, two exact MCP verifications,
  a fresh statement store whose commits carry no co-author line, the waiting
  drafts, and the browser start page, PDF, note, chain and Werkbank list without
  console errors. The human owner's entry and the restarts were not repeated on
  the corrected files.
- The automated suites of all six components passed on the corrected files,
  including all 967 Aussagewerk tests.

Not repeated with alpha.6.1: the trace register (the demo profile keeps the door
log off), optional embeddings, and a browser check of the blank-page fix with a
tagged PDF (an automated test covers it). Details are in the
[installation guide](INSTALL.md#12-validation-status-of-this-release).

The checks below were made with alpha.6 and earlier versions.

The native Apple Silicon walkthrough used fresh local clones, private tools,
fresh production Python environments, cold model caches and fictional data.
It reused the host's installed native OCR/PDF prerequisites read-only.

- Locked production dependency installation passed for all five Python projects;
  application lockfiles remained unchanged.
- A two-page fictional paper passed intake: native text was preserved and the
  image-only second page received OCR, with zero failed OCR pages.
- Lexical indexing produced 11 chunks and zero vectors. Search found the scanned
  page's unique word; two exact MCP source passages were verified.
- Browser PDF rendering, evidence highlights, waiting drafts, notes and argument
  chains passed. Three local services and the browser were restarted successfully.
- The human owner entered one fictional statement with its selected evidence.
  Readback and same-store restart preserved that statement, evidence, answers,
  wording and linked note/chain resolution; two other drafts remained waiting.
- The corrected port check passed native restart/listener-preservation checks.
  Missing printed-page values remain missing rather than displaying `None`.

The initial cold intake took 107.178 seconds and lexical indexing took 2.252 seconds.
The demo incurred zero paid/API spend. These are single-host observations, not
performance guarantees. No real documents or statements are included in the demo.

## Optional local embeddings

The native Ollama 0.40.4/Qwen3-Embedding 0.6B trial passed before integration and
the human owner reviewed the English semantic result in the viewer. The release
copies then passed a fresh 11-chunk/11-vector build, a repeat build with no new
vectors, English/German CLI searches, real MCP bilingual search and viewer
search/PDF/settings checks. The normal Aussagewerk review page remained available.
An unavailable Ollama failed meaning search without remote fallback while lexical
search worked. With no profile, the CLI stayed lexical with no embedding tokens.
API spend was zero. See the [setup instructions](INSTALL.md#10-optional-embeddings).

On the single Apple M5 Max/48 GiB trial host, warm engine medians were about
23 ms for English and 25 ms for German. The loaded runner's maximum observed
physical footprint was about 945 MiB, measured separately from the daemon's
15 MiB. First-query model loading took about 4.8 seconds. These observations are
not minimum-hardware requirements or performance guarantees.

Aussagewerk also uses the shared Ollama profile for local statement embeddings
and semantic/hybrid statement search. Its separate derived index preserves
model-specific cached vectors across provider switches and resumes committed
batches. Wordings and human review/entry remain unchanged. Other local models and
providers are outside this release. Ollama and model weights are downloaded
separately and are not bundled in any application repository.

Statement integration passed the full Aussagewerk suite: **967 tests**, including
13 local client/index regressions. A native Ollama test used a fresh Dolt fixture
with seven invented proposed statements: seven vectors were built, a repeat built
none, and English/German semantic and hybrid calls ranked both matching result
statements first. Whole CLI calls took 0.27–0.31 seconds including Dolt reads; local
index work took 0.113 seconds. API spend was zero. The statements, their statuses
and the Dolt commit remained unchanged by searching. An unavailable backend and
the off profile left lexical reads working without external fallback.

The unchanged paper-side code retains its alpha.5 results: search 186 tests
(1 skipped), MCP door 186 (1 skipped), viewer Python 335 and JavaScript 71; those
suites were not rerun for statement-only changes. New statement files passed lint;
existing edited files retain exactly their baseline lint findings. Unrelated
whole-tree formatting differences remain unchanged. Guide shell syntax and all
six source/history privacy checks passed without changing dependency locks.

From alpha.6.1 on, the viewer's JavaScript tests need Node.js 22 or newer: one of
them loads the bundled pdf.js, which uses `Promise.withResolvers`, and older
Node.js versions lack it.

## Known issues

These issues are known in alpha.6.1 and are not fixed by it.

- **Text twice on pages sent to OCR.** When the PDF intake sends a page to a fresh
  OCR, the page keeps its original text layer underneath the new OCR text. On such
  pages, search and read can show text twice or garbled, and an exact quote there
  can be reported as ambiguous. This affects pages with a large image and little
  text (for example a figure page with a short caption), pages with characters
  that cannot be decoded, and pages in non-Latin scripts.
- **Intake libraries with published advisories.** The PDF intake
  (belegwerk-pdf2multiview) uses pillow 12.3.0, docling 2.111.0, transformers 5.8.1
  and accelerate 1.14.0, which have published security advisories. A review on
  12 November 2026 found them not reachable from PDFs in the configured pipeline:
  Docling's PDF pipeline with Tesseract OCR; remote services and external plugins
  switched off; models used offline. They will be updated in a later release.
- **Page numbers of author copies and preprints.** When an author copy or preprint
  numbers its own pages starting near 1, and these numbers do not overlap the page
  range recorded in Zotero, the page numbers in a citation are computed from the
  Zotero range. They may not appear anywhere in the PDF.
- **Reference lists without GROBID.** Without GROBID, a reference list leaves the
  default search results only when one of the headings named in the
  [alpha.6.1 patch](#alpha61-patch) is detected above it.
- **Zotero open during a build.** Building the index while Zotero is open can miss
  recently edited metadata. Close Zotero before a build.
- **Markings in the viewer.** When the same words occur more than once on a page,
  a marking can attach to another occurrence of them. Markings are not widened to
  whole words.
- **GROBID.** GROBID is off by default. The route through a remote GROBID server
  was not tested again for this alpha.

## Known limitations and checks still pending

- The alpha.6.1 installation check passed on a native Mac that reused its native
  tools, including the human owner's entry and its persistence after restart; these
  ran before the Aussagewerk changes and document corrections and were not repeated
  on the corrected files. It
  did not repeat optional embeddings or a browser check of the blank-page fix with
  a tagged PDF. Optional embeddings were last checked with alpha.6; an automated
  test covers the fix.
- A fresh macOS 26.3 guest passed native prerequisites and the complete alpha.4
  core walkthrough, including Safari visuals, human entry and service restart.
  Alpha.6 local embeddings were checked separately on a native Mac, not in that
  guest. The declared minimum macOS 15 and fresh-user Ollama installation remain
  unverified; the guest test does not establish every supported OS version.
- Cloning from public GitHub was not yet checked at the time of release: the
  installation check used six local clones of exactly the released files. Optional desktop
  agent registration and manual matched-set updates have not been exercised.
- Imported ordinary-file metadata currently supplies a filename title rather than
  extracted author/year. For this demo, citations report `Unknown author (n.d.)`
  and missing printed folios, with PDF positions separately labelled. Exact quote
  verification does not establish complete bibliographic metadata.
- The viewer's **Finden** searches the source PDF's native text layer. Use its
  **Belegwerk** tab for indexed OCR text. The image-only source page has no
  selectable text layer. The alternative native-page selection handoff to a new
  Werkbank draft remains untested.
- Start the three services manually on loopback. Automatic launch-agent setup,
  remote hosting, other operating systems, OpenAI and optional enrichment paths
  are outside the completed first-alpha walkthrough. The Ollama path has separate
  native application checks; fresh-user Ollama installation remains unverified.

## License and feedback

Original application code and documentation: Copyright 2026 Michael Zehetleitner.
The license is [GNU Affero General Public License version 3 only](LICENSE).
Academic purpose is the project's focus, with company and commercial use allowed
under those terms. Ordinary documents, credentials, configuration and private
statement data are not application source and are not required to be published.

Preserve upstream licenses and [third-party notices](THIRD_PARTY_NOTICES.md).
The inherited regex licensing question remains unresolved. Its documented
uncertainty is accepted for this source alpha while upstream clarification
continues; this is not a compatibility determination or clearance for a bundled
binary/container distribution.

Report problems through [GitHub Issues](https://github.com/michaelzehetleitner/belegwerk-door/issues)
or the relevant component's issue tracker. Include the six installed source refs,
macOS/architecture and a small invented reproduction. Review logs and screenshots
before sharing them; omit credentials, personal paths and private documents.
