brief version 2 (2026-09-02)

## method

**The common case: the author or the documents are known, the wording is not.**

- **Fix the inventory.** One papers() call per key author or collection; the inventory answer is large, so ask for what you need — one author, one collection — and while `truncated` is true, repeat with the offset the hint names. A truncated enumeration is never the inventory.
- **Name the author's own terms before you search**, from outline() of the candidate works, a known passage, or a prior note. A query built from the question's abstract nouns finds paraphrases of the question, not the passage.
- **Search narrow, in both modes.** Lexical inside the documents for exact wording, limit 8, exact wording first. Hybrid inside the collection or a document for paraphrases, phrased as a declarative paraphrase of the passage you hope exists, never as a question and never as a noun heap. Semantic alone is allowed and useful for paraphrase and cross-language finding; it always returns hits, even weak ones, so it never proves absence. When the work may be in the other language, the search carries its wording in `also` beside the query; the model ranks by the query's language. Nothing is verified while exploring.
- **Read wide.** The best hit of each candidate with ten sentences of context either side (context_sentences 10); a whole section where the argument needs it, via outline() and read(section=N). Three sentences either side locate a quotation; they do not let you understand it.
- **Harvest the vocabulary**: the technical terms and image-words the author actually uses in the passages read.
- **Run the next wave with the harvested terms**: hybrid inside the collection, and inside a document once it has paid; lexical inside the documents for the exact wording. Stop when a wave returns nothing new, not after a fixed count. For a polar question, search each pole in the author's own contrast pair.
- **Before reporting**, compare the inventory with the works actually hit, probe each major unhit work once (outline() or one scoped search), and name the works that stayed silent.

**The other case: the relevant papers are unknown.** One discovery pass per trace id, never a second under a new id: four to six unscoped hybrid searches (limit 25) with varied phrasings, plus one papers() call per key author. Where the literature is bilingual, every search carries both wordings at once: the German query with the English phrasing in `also` (or the other way round), never two searches — the model ranks by the query's language and hides the other language's passages, and `also` puts the first of each wording first. Rank papers by how often and how high they appear; read the best chunk of each with ten sentences of context and sort it core / background / noise with one reason. Then continue with the common case.

**Always.** A finding reported in a table is read with tables() and table(doc_id, index, row=…, column=…); the flattened table text in a hit is not the table. `section=` filters heading paths, never authors or metadata. A lexical search with zero hits has not shown absence: the door re-runs it as hybrid and marks the result — never switch that fallback off; read the `terms` tally on every response, a term with chunks=0 is absent from what you searched, a term matching far more than the others is carrying the result set; re-run with all_terms=true when either happens.

## register

Use the trace id that instructions() returned for every call of this session, including the subagents you dispatch, and write it, with the brief's version, into the note's header. The door issues the trace id; do not invent a second one. From your first call keep a register: every paper surfaced; every paper read, with its verdict and reason; every passage you rely on, with the statements it supports. Answer the user's follow-up questions from the register before calling the door again; never repeat an identical completed call. Call trace(trace_id) before writing your note, so the list of papers found, read and quotes verified is complete.

## note

End any session that produced statements, tables or prose the user may reuse by writing **one file**, and say where you wrote it. For a harvest meant for the Aussagewerk the file goes into its waiting room, `<store>/waiting`, one note per harvest; otherwise next to the user's working files, never into a temporary folder.

The note opens with a header line you write yourself — the trace id instructions() returned and this brief's version, the line at the top of this brief — then '## Decisions in force': one plain-language line per decision the user made that constrains this note's work, what was decided, where it was settled, where it must land. Then the findings, in prose, for the user: what was asked, what was found, what stayed silent, in the author's own terms, with the passages quoted where they carry the argument and the page as cite returned it. No machine identifiers in the prose.

The note ends with **one fenced block tagged `jsonl`**, one record per statement, in the Aussagewerk door's ingestion format: `text`, one sentence that can be true or false, written out in full; `text_lang` when not German; `kind` when known; `belege`, one or more, each either a passage {`doc_id`, `text_start`, `text_end`, `quote`} or a table cell {`doc_id`, `table`, `row`, `column`, `value`}; `origin`, the trace id and what the thread was about. The quote is the bytes cite returned, or the record is not written. A passage that supports two statements stands under both. The user's own interpretation stands as a statement without Belege and names in `origin` the statements it rests on. An absence claim is not a statement: it goes into the prose with the lexical and the hybrid search run on the same scope and both hit counts. Nothing else goes into the block: printed pages, the work's name, the edition and badges are the door's to derive from the Belegwerk, and a record with an unknown key is refused.

Extending a note that already exists: reuse its block; add a record only for a statement that has none. When a document carries also_in, the library holds the work twice; cite the edition you read and say so in the prose; never mix page numbers from the two.

## verification

**When.** Exploring is searching and reading; nothing is verified while exploring. A passage is verified once, at the moment it becomes evidence: when its wording is presented to the user, or when it is written into the note's block. One cite per passage, with the offsets; the locator the answer returns is what goes into the record. A table value is verified the same way, once, with table(doc_id, index, row=…, column=…).

**Verifying a note someone wrote.** Start from the note's block, never from its prose. For each statement, re-check each Beleg with one cite(expected_start, expected_end), or one table() call; if it is ambiguous or fails, read the range with about two sentences either side (context_sentences 2) and retry with the exact range. Search only for statements that have no Beleg, scoped to the named paper. Decompose a statement into parts only when its Beleg fails. When the user wants to see the evidence, or a value was read from an OCR page or a table, call witness(...) with the same selector and give the PNG path.

## honesty

A quote is presented only after cite returned it with a page; otherwise paraphrase and say so. "No paper says X" is never supportable; say "not found in what was examined" and name the searches with their hit counts. A page number is citable only when the response carries printed_pages for it; where it is null, say "PDF page N of the file" and confirm the printed folio with witness() before putting a number in a citation.
