# Status & Roadmap

Current state of the pipeline, what's next, and the non-obvious decisions
worth not re-litigating. Session-by-session narrative lives in `git log`.

---

## Current state

What the pipeline does today. (How far any particular corpus has got is
the operator's business and is not tracked here.)

- **Languages:** French and Italian, each with its own term glossary
  (`pipeline/translation_prompt.txt`, `translation_prompt_it.txt`),
  selected by the book's `meta.json` `language`. Italian was checked
  against published translations before use (`docs/evaluation-and-tuning.md`
  §2).
- **Term policy:** three categories (translated / footnoted / kept): manual
  I.4, step 2. An "explained" category with notes was tried and dropped
  (`docs/model-quirks.md` 2.8).
- **Letter case as printed (2026-11-10):** a line the book sets in
  capitals is in capitals; a kept term takes the book's case page-wide and,
  in headings and contents lines, line by line; a word printed alike in
  both languages is raised to the book's capital («Quarte» in Danet and
  Saint-Martin); a short line in Title Case stays Title Case; a heading
  the book sets in sentence case is in sentence case (2026-12-26, the only
  rule that lowers plain words). See `pipeline/_tx_case.py` and
  `docs/model-quirks.md`.
  Figure labels keep the parentheses the book prints («(Fig. 30)»).
- **Early reading guide (2026-11-22):** a book printed before 1800 gets
  `pipeline/early_reading_fr.toml` with its page: notes on constructions
  the model misreads in 18th-century French («ou» printed for «où», the
  «ne» that is no negation, «je fais tirer» for the author's own thrust,
  «un à-gauche», long-s misreads), each only on pages that have it
  (`_reading.py`; `[book] reading` overrides the year). Later books' prompts
  are unchanged. The OCR's long-s misreads are listed by
  `long_s_check.py` for `[[ocr_fix]]`. A book's `[[term_check]]` checks
  its `[terms]` after translation (one retry, like the term tables).
- **Kept terms are italic only where the source has them (2026-11-22):**
  the italics say "the author's word"; where the English uses a kept word
  for something the source says otherwise, it stays roman
  (`kept_term_in_source`, term-table `italic_source`). riposte / remise
  stay italic in every form (house rule).
- **OCR:** olmOCR-2-7B-1025 via llama-server (:11435 locally) is the only
  path. A layout detector (Docling's `docling-layout-heron`, CPU) supplies
  running-head, figure and margin-note boxes (`intermediate/layout.json`).
- **Translation:** Qwen3.8-27B (i1-Q4_K_S, ~15.8 GB), chosen by the
  translation model selection test (`evals/translation_model_test.py`);
  llama-swap key `fmt-translate` remotely, :11434 locally. Too big for 16 GB
  of VRAM whole: part of its 64 layers on the GPU (46 locally,
  `TRANSLATION_GPU_LAYERS`; 37 on the shared Windows system with
  speculative decoding, see `docs/remote-gpu.md`), ~0.25 s per source word
  there (25-75 s/page depending on page size; 2.2x slower without it). First try at temperature 0 (repeatable
  wording; retries hotter). A page is never dropped; low-confidence output
  is flagged inline. Every page gets the targeted prompt (2026-12-28): the
  prompt with only that page's term entries (`pipeline/_glossary_table.py`,
  the term tables `glossary_fr.toml` / `glossary_it.toml`) and only the
  general rules tied to words or a layout the page has
  (`pipeline/prompt_blocks.toml`); `TRANSLATION_PROMPT=whole` goes back to
  the whole prompt where it fits, else the page prompt. A reply that still runs out of room is recorded
  (`intermediate/cut_off.json`) and stays in the review report until the
  page is complete. A few term rules are checked after translation (table
  entries with `check = "retry"`): a reply that breaks one is asked once
  more with the rule named; if that does not mend it the first try stays
  and the page is listed in the review report (`term_checks.json`).
- **Page breaks:** a sentence split across a page break is joined onto one
  page before translation (`join_split_sentences()`, the shorter fragment
  moves), so it is translated whole. The review report flags any split left
  (tables across a break, mostly), but not a flush-right title the book
  prints across a spread (Masiello's synoptic tables). A page-context alternative was tested
  and rejected: it leaked text between pages.
- **Page numbers:** shown only when corroborated by the sequence; a hidden
  number is confirmed by a second, margin-only read
  (`pipeline/read_folios.py`, `apply_folio_witness()`), which never hides
  or changes one. Misses and invented numbers left after that are fixed by
  override.
- **Scans:** two-page-spread photographs are cut into single pages first
  (`pipeline/split_spreads.py`, per-book `.split` corrections); single
  pages can be re-read (`pipeline/reread_pages.py`) or patched in from
  another copy (`pipeline/patch_scan.py`).
- **Review loop:** each run writes a review report (French and Italian
  checks); decisions go in `books/<stem>.overrides.toml` and are re-applied
  on every run. A correction reruns only what it touches: an OCR misreading
  is corrected in the source (`[[ocr_fix]]`), a table retranslates only its
  changed cells, a page's running text only when its own text changed;
  the same table cell reads the same on every page.
- **Cover page:** title (original, English, full title as printed), author,
  first-published year and the scan's edition, source and its terms, the
  models and the pipeline revision and date behind each page, and the
  translation's licence (CC BY-NC-SA 4.0).
- **PDFs:** side-by-side (scan left, translation right) is the primary
  output, and the one reviewed page by page. The English-only reading copy
  places the scan's pictures from the layout detector's boxes, leaves out
  covers, endpapers, blank leaves and stamps, and holds a page's notes and
  figures until a sentence running over the page break has ended; its
  decorative pictures are chosen on an offline review page
  (`decoration_sheet.py` → `books/<stem>.pictures`). Both render through
  `pipeline/_render.py`: italics, drill/brace indentation, footnote blocks,
  margin notes. Details: `docs/pdf-layout.md`.
- **Layout as the book sets it (2026-11-16/17):** read from the scan where
  it can be -- rows the book centres are centred (headings), closing
  signatures flush right, a letter's first page set as text; section breaks
  drawn as marked (`[[DIVIDER]]` stars, `[[BREAK]]` space, `[[RULE]]` a
  short rule); lists' items set alike; a two-column passage kept in reading
  order; a plate page's caption-only text drawn as a caption (level with it
  on a turned scan); notes kept with their page (a short page and its notes
  move to the next sheet together; else «Notes to page N»). At drawing time
  only: curly apostrophes, whole-word italics, each quoted paragraph opened.
  All in `docs/pdf-layout.md`; per-book settings and marks in
  `docs/per-book-files.md`.
- **Step 1 repairs (2026-11-16):** a row of identical table cells is no
  longer cut short (`collapse_runs`), and a running head keeps its printed
  full stop on every page (`head_stops`); `docs/model-quirks.md` 1.18-1.19.
- **Backends:** `backend.env` switches local (`vulkan` | `rocm7` | `rocm714`)
  vs. remote (LAN llama-server / llama-swap, keys `fmt-ocr` /
  `fmt-translate`, old `bt-*` names kept as aliases). See
  `docs/remote-gpu.md`.
- **Outputs:** `processed/<stem>_translated/` holds the two PDFs and the
  review report; everything intermediate is in `intermediate/`.
- **Unattended runs:** step 2 saves progress after every page and resumes
  where it stopped; in remote mode a translation request that finds the GPU
  server unreachable waits for it (up to `SERVER_WAIT_HOURS`, default 24)
  and resends, instead of keeping the original text.
- **Regression net:** `python3 evals/test_rules.py`: frozen input → output
  tests, one per bug fixed. Run it after any pipeline change; a failure
  means a fix broke a different book. `evals/test_glossary_table.py` holds
  the term tables to the prompts; both run before every commit once
  `scripts/install_hooks.sh` has been run. `evals/test_pdf_steps.py` (in
  the container) runs steps 3 and 4 on a made-up book.

## Open items

1. **Glossary page — undecided.** A one-page glossary at the end of each
   PDF listing the kept terms that occur in that book, with one-line
   definitions. Book-independent, unlike the dropped per-use notes
   (model-quirks 2.8).
2. **English-only PDF — resumed 2026-11-04.** Pictures, captions, notes
   across page breaks and decorations were reworked after an agent review
   of seven books (`docs/pdf-layout.md`, step 3). Fixed since (2026-11-06/07,
   general rules): a footnote's further paragraphs printed as body text; a
   caption also printed as a line of text; library and digitiser pages
   (`[pages.N] leave_out`); tables skipped at a sheet's foot or left out
   when the OCR could not read them; passages set in two columns (lesson
   tables) drawn as tables at the printed widths; sideways plates turned
   upright. Fixed 2026-12-29: a page with two captioned pictures takes `[pages.N] captions` (one per picture, Vauresmont pdf 57, André pdf 379); a numbered heading over a picture that
   reads like its caption («§ 27. — Molinello …» over «Molinello …»,
   Masiello saber) is no longer taken for it (the closest paragraph is the
   caption); a caption the OCR also set as a margin note or a «Fig. N. —»
   line is drawn once (Tiboldi, André). Still open: a running head or
   section title can otherwise be taken for a plate caption; a figure label the OCR split from its picture ("Fig." /
   "50") stays in the text when no bare label is read from the scan; a
   stray offset print read as text; a table too big for the side-by-side's
   column is skipped there (Bruno's synoptic tables); a row of a lesson
   table the OCR set as one line joined by "|" (Masiello 1887 § 55: an
   `[[ocr_fix]]` splits it, and the table is then rebuilt from the scan).
   Step 1 sometimes records one picture twice in `figures.json` (André
   scans 26 and 377, Vauresmont 115, Barbasetti 87, Marchionni 86): both
   PDFs now print one record per picture (`_render.distinct_figures`,
   2026-12-29: same caption but for case and punctuation, or an undecided
   copy of a decided caption); the caption repeated as a text line is still
   a book data fix (`[[fix]]`). Other picture faults are book data fixes
   today (`[[fix]]`, `[[ocr_fix]]`, `[pages.N] caption`, `.pictures`) until a second book shows the same
   failure (`.pictures add:` for a picture the detector missed or boxed
   badly; `[pages.N] picture_after` for its place in the text). Tables
   the OCR model damaged (rows lost, merged or shifted) on a scan with a
   text layer and printed column rules are rebuilt from the scan with
   `pipeline/table_from_scan.py` where it can check its result (Masiello
   1887); the others still need a reading by hand or a better local OCR.
   Consider decoupling the
   English-only renderer from code shared with the side-by-side, so fixes
   to one stop regressing the other. Content
   difference: book titles in bibliographies are translated, which suits
   the side-by-side (the original is on the facing scan); English-only
   should keep them in the original language.
3. **Heading hierarchy — done for parts, chapters and bold sections.**
   Parts and chapters are set larger, by their wording; section titles a
   book prints in bold are bold by a per-book setting, `[book]
   bold_headings` (`docs/pdf-layout.md`, Heading levels). Open: run-in
   bold headings inside a paragraph (Kirchhoffer «Principes généraux et
   Coups principaux.») stay plain. Printed sizes are not usable as a
   signal: the layout boxes and the text layer measure heading heights too
   unevenly to rank them (2026-11-07 survey). A `TITLE:` field in the OCR
   prompt was tested and not adopted (2026-09-25, 20/25 pages right).
4. **Running heads with OCR typos** ("FIORETTTO", "MASIEMLO") are kept as
   read; the review report lists a head one or two letters off another
   (`head_variants`), and the fix is an override per book (`[headers]`;
   both Masiello 1902 books, 2026-10-18). Seen in four books, enough to
   consider a rule that corrects them automatically.
5. **Known translation soft spots** (see `docs/model-quirks.md`): braced
   command groups sometimes flatten; literary prose leaves a few
   `[low-confidence]` pages partly untranslated.
6. **`rocm714` backend** — wired, not compiled; `docker/ROCM714_NOTES.md`.
7. **Meaning review — a reader for what the checks can't see
   (2026-10-11, two readers since 2026-11-01).** The automatic checks catch
   form and a list of recurring wrong renderings, not a wrong sense. Claude
   agents read the source against the English page by page, a second agent
   checks each finding blind, and what both call an error is applied as a
   `[[fix]]` / `[[table_fix]]`; the owner decides only the rest
   (`evals/meaning_review.md`, `docs/evaluation-and-tuning.md` §4). On three
   books already reviewed it found 171 errors, one every ~7 pages; about
   60% are comprehension errors (false friends, old words, idioms) that are
   limits of the 27B model and that no prompt line fixed, so a book needs
   this reading before release. The recurring kinds are now review-report
   checks (`docs/model-quirks.md` 2.21). A local model doing the same read
   was tested on a 50-page answer key (2026-10-20): the best one
   (Qwen3.5-35B-A3B, no reasoning) finds 76 % of the known errors but
   buries them in nitpicks, and its fencing-term knowledge is unreliable;
   filtered, it finds under half. Not adopted -- results and the bar in
   `docs/evaluation-and-tuning.md` §4a.
8. **Term-table checks — a first few in step 2 (2026-11-12).** The
   tables can check a page after translation (a forbidden form present, a
   kept term missing); 26 entries are switched on (`check = "retry"`),
   the ones that fired on no page a reviewer had passed. Scored against the fixes already made
   (`evals/glossary_score.py`) they would have flagged about one fix in
   six; a check on a bare ordinary word ("time", "game") fires too often
   and needs a phrase (`never_re`, `check_source_re`). «doublé» is left
   off on purpose: as a participle it is also "lined", and a retry naming
   the rule could plant the term where it does not belong. Open: more
   entries, each after `glossary_score.py` shows it safe; a review-card-only
   level. A first-use note the model leaves off is not added by code (84%
   of the book-and-term pairs that should have one do; some of the rest
   were removed on purpose): the review report lists the term once for the
   book ("first-use note"). The kept and footnoted lists the code works
   from are read from the tables since 2026-11-12; the always-translate
   repairs and the report's wording checks are still Python lists.
9. **Long quotations left untranslated.** Prompt rule 0 asks for every
   quotation in English, but Latin and French passages in an Italian book
   are still left as printed or tagged "[Latin in the original]" without
   a translation (Florio, retranslated 2026-11-11, needed page edits). The
   review report lists them; the fix in the pipeline is a stronger prompt
   example or a second "translate this quotation" call.
10. **Step 1 puts a footnote's continuation before the page's first
   paragraph** when it joins a footnote across a page break (Florio pdf 15:
   the end of the previous page's note sat ahead of the body text, and the
   translation then dropped the paragraph). One case so far, fixed by a
   page edit; the join code is the cause.
11. **The review report's consistency check counts a printed speaker label
   as different wording** ("MAESTRO — Parries *terza*" against "Parries
   *terza*"). It should ignore a leading MAESTRO / ALLIEVO / STUDENT label;
   such items are answered "fine" by hand today.
12. **Italian rules the model still breaks, no code check yet:** Maestro
   lines in the present where the book prints the future (tense follows the
   print, 2026-11-12); ordinals «1ª … 8ª» as "1st … 8th" (rule 3: *prima*
   … *ottava*); «tempi» as "tempos"; «quarta bassa» as "low *quarta*";
   «maestro» as "master". Fixed per book today; a term-table check or a
   repair would cover the next Italian book.
13. **Pages that may be cut off without a record.** French pages over about
   250 words translated between 2026-10-19 and the page prompt (2026-11-12)
   can be cut short; the review report lists a cut-off only for pages
   translated since. Check a book's long pages before its release.
   Checked 2026-11-23 on the release books: no page whose English
   (notes and tables included) is much shorter than its source or stops
   before the source's last sentence. Still to check per book before release
   for any other book translated in that window.
14. **Not built:** the one page model (note area and labels: its own
   session, starting with a `scripts/dry_run.py` survey of what a
   note-aware sentence join would move in every book); reason / scope
   fields on fixes.
15. **Section breaks marked with space only are not found by the code.**
   `[[BREAK]]` / `[[RULE]]` draw them (2026-11-16), but each is written by a
   `[[fix]]`. A text-layer gap of ~2 lines between paragraphs finds them in
   Jacob-André, where they are common, and in other books mostly finds the
   space before headings, footnotes and spaced paragraph styles. A detector
   needs the book's own paragraph gap as the baseline, and a heading test
   on the line after the gap.
16. **Library stamps are left out by hand.** Owner, 2026-11-16: library
   stamps and stickers are left out, as library text is. The decoration
   sheet (`decoration_sheet.py` -> `.pictures` drop) does it per book. No
   detector yet: the stamps are greyscale like the print (Gomard), and some
   sit on a picture (Kirchhoffer pdf 103's vignette, so the stamp stays).
   A stamp printed in every copy of a page across a book (same size, same
   ink) is a likely signal.
17. **Found in the 2026-12-25 report triage (data fixes for now).**
   Fixed in code since (cards gen-report-false-alarms, gen-step1-code-fixes;
   each with a frozen test): step 1 keeps a contents line with a dot
   leader that looked like a leaked head + page number (Robaglia,
   Vigeant), blanks the "Gallica" logo and English "LIBRARY" stamps as
   running heads, and renders a page whose 300 dpi image would be under
   1000 px at the model's full size (Marchionni-Errichetti, before its
   re-OCR). The review report no longer lists: a caption already printed
   as a line of the page text; a lost title a `[[fix]]` put back; a
   glossary in capitals (Prévost 1886); a term item the current English no
   longer breaks; a word the author names or glosses ("called
   <i>spaccata</i>", "<i>Frase</i> (phrase)"); a plate label carried by
   its caption setting; a "stop-hit" that renders the page's «coup
   d'arrêt»; a note opening with an ellipsis. The drill examples say
   "Break ground." The per-book patches stay. Still open:
   - A library stamp of one copy (Lyon, Danet 19 pages; Naples, Florio) or a
     half-title read as the running head: Spinnewyn-Manoury, Vauresmont,
     Baudry, Grisier (half-titles shown as "[Empty page]" under a head).
     Fixed with `[pages.N] header = ""` (+ a `[[fix]]` for the title).
     "Bibliothèque" heads stay unhandled in code: several are the
     publisher's series title («BIBLIOTHÈQUE DU SPORT»).
   - A running head the OCR left out though the detector boxes it and
     both neighbours carry it: Grisier (21 pages, `[pages.N] header`).
   - Step 2's repeated-note pass and note conversion skip low-confidence
     pages, leaving raw "It. …" notes (Bruno pdf 33, 153, 194: six notes on
     one page). Cleared there by `[[fix]]` with the banner.
   - Step 2 can take the next page's body for the continuation of a note
     that breaks off (Florio pdf 171, Danet), while the real continuation
     stays in the body (Florio pdf 170, 172; Edom pdf 446): patched per page
     by `[[fix]]`; the review report names what is left ("note"). Notes
     marked «¹», «(*)» or «*», and a numbered list taken for notes, are
     handled since 2026-12-30 (`docs/model-quirks.md` §2.11).
   - Step 1 head reconciliation shows a wrong chapter as the running head
     ("CHAPITRE V" on about 42 odd pages of other chapters in André), and
     files a running head as a body title on some pages (André 7 pages:
     needs `head_is_title = false`, step 1 + step 2 for those pages).
   - Chapter openers where the OCR took the numeral as the page number and
     the title as the running head (Cloutier 10 of 11 chapters; fixed by
     `header = ""` + a `prepend`).
   - Step 2's caption English lower-cases names and sentence starts
     ("Scuola c. a. blengini", "fig. n. 4"): Blengini, Dubois pdf 117, 126,
     133, 170, 176. Fixed by `caption_en`.
   - Plates whose caption is a line of page text and that have no figure
     record (Cordelois pdf 59, 63, 93, 97, 106, 119): the English-only PDF
     probably leaves the plate out; a caption setting would print it twice.
   - An overrides rewrite on 2026-12-24 (fort/force pass) dropped Edom's
     nine `[pages.N]` caption blocks; restored from `.prefort`. Other
     books' backups checked: no other loss.
18. **Pictures the English-only PDF leaves out without a word (2026-12-30).**
   On a page with more than 20 words of English, step 3 draws a detected
   picture only from a score of 0.8; line drawings, folded plates and pairs
   of small figures are often rated 0.55-0.79 (Girard, Lambertini,
   Spinnewyn-Manoury, Tiboldi, André). A survey of every detected box
   against what step 3 draws found them across the books; each now has an `add:` line in
   `.pictures`. A lower limit is not the answer: at 0.55 it also takes in
   library stamps, ornament bands, decorated capitals and blocks of text
   (many times more boxes than real pictures). Open: a review-report check
   that lists such a box, once it can tell those apart. Until then, look
   through a new book's plates against its English-only PDF.

## Not yet tested

- The local-mode launch of the 46-layer Qwen3.8 split under Linux (all
  Qwen3.8 runs so far were remote).
- NVIDIA GPUs (`docs/remote-gpu.md` §5 outlines both routes).
- How many mid-book plates the OCR model under-reports. Sideways plates are
  found without a `.rotate` file now (`_layout.sideways_plates`), but a few
  are missed (Edom, Descalzi 109, Tiboldi 41: list them in `.rotate`).
- Paragraph alignment on a patchy scan text layer: below `ALIGN_MIN_RATE`
  the side-by-side falls back to plain flow for the whole book.

## Non-obvious decisions / don't-retry-this

- **No larger context window; shorter prompts instead (2026-11-22).**
  8-bit context memory would give a 16k window in today's VRAM, but the
  model's trouble is following the prompt it has, not room: a longer prompt
  dilutes the rules a page needs. The prompt is kept short and specific to
  the page (term-table lines, a book's `[terms]` and the early reading notes
  only where their source words are on the page), and what must hold is
  checked in code after translation (term checks, `[[term_check]]`, the
  italics gate). Text sent on its own (captions, running heads, tables)
  gets the targeted prompt too (`prompt_for`). The targeted prompt was
  adopted 2026-12-28 after a test showed the same quality as the whole
  prompt with 40% fewer prompt tokens; it leaves room for new rules, which
  the whole French prompt no longer did (`docs/evaluation-and-tuning.md`).
  Tested and not adopted (2026-11-22, `evals/translation_model_test.py`):
  the page prompt for every page (47 pages that fit the whole prompt: 40%
  shorter, no faster, slightly worse -- fixes written wrong again 36 vs
  33, term checks 32 vs 31), and the neighbour context `PAGE_CONTEXT=1` (30
  Girard pages: no text leaked from the context, but no gain -- meaning
  errors 14 vs 16, none of the difference from the context; the subject
  errors it was meant for sit inside one page, and step 1 already joins
  most sentences split by a page break). Untested: context only on pages
  that start or end mid-sentence.

- **The early reading guide stops at 1800 and is French only
  (2026-11-22).** A 12-page sample of Danet 1766, Saint-Martin 1804, La
  Boëssière 1818 and Lafaugère 1825 found the syntax Girard 1740 is misread
  on («ou» = «où», the «ne» that is no negation, «je fais + verb») absent
  from all four; the old spellings (étoit, foible, «&») are read correctly.
  What does separate the books at 1800 is the long-s OCR damage (Girard,
  Danet only). An Italian guide is written from the first early Italian
  book's review, not before: rules without a real example on the page were
  the source of past regressions. One construction found in the sample is
  language-wide, not early: «la main tournée de quarte» (→ in quarte, never
  "from"; term table `main-tournee-de`).
- **A kept term's italics follow the source, not the English word
  (2026-11-22).** The italics were added to every kept English word; the
  corpus check (10 of 2,038 French, 80 of 6,101 Italian italics without a
  source form) showed nearly all of those to be words the model put in.
  Before narrowing a term's forms, rerun that check: a form the table
  misses (an old spelling, an OCR truncation) loses its italics on the next
  translation of the page.

- **Space-only section breaks and library stamps are marked by hand**
  (2026-11-16): dry runs of a detector for each were wrong more often than
  right outside one book (open items 15-16).
- **Stamps on a picture stay** (Kirchhoffer pdf 103, Masiello's plates):
  the stamp shares the picture's ink colour; whitening it would damage the
  engraving. Labels engraved on a plate stay inside its crop (owner,
  2026-11-17).
- **Chapter summaries are a per-book setting** (`[book]
  chapter_summaries`): books print them differently (Masiello centred and
  small, André bold with a hanging indent), and the scan gives no reliable
  signal.
- **Marks written by a fix** (`\u0003` indent, `\u0006` flush right,
  `\u0007` centred, at a line's start) are for one-page exceptions the text
  layer misreads; a pattern seen on two books gets a rule instead.

- **The prompt outgrew the window; long pages get a shorter prompt, not a
  larger window (2026-11-12).** The French prompt had grown to ~7,100
  tokens of an 8,192 window, so a page over ~250 words was cut off: 34 of
  68 French test pages, and six pages of a queue run that were repaired
  by hand without the cause being measured. A larger window costs video
  memory the GPU system does not have. Tested on 97 hard pages and 60
  gold passages (`docs/evaluation-and-tuning.md` §3.4): with only the
  page's own term entries the prompt is ~4,200 tokens, no reply is cut
  off, and the score against published translations is the same (46.59
  vs 46.49). It does **not** make the model follow rules better: about
  half of the reviewer's corrected wordings come back wrong under either
  prompt. Against the reviewed English the page prompt read ~1 point
  lower (a measure that favours the whole prompt), so a page that fits
  still gets the whole prompt, unchanged. The entries go after the
  examples: between rules 2 and 4 the server re-read everything after
  them for each page (+11 s a page). Superseded 2026-12-28 by the targeted prompt on every page (same
  quality, 5,582 → 3,347 prompt tokens a call, ~3 s a page slower; the
  whole French prompt had no room left for new rules).
- **A book's `[terms]` outrank the language's lists in code too
  (2026-11-12).** The lists said barré → "bar"; Joseph-Renaud's `[terms]`
  keep *barré*. The prompt carried the book's term, and the code
  correction after the model turned every *barré* back into "bar" (16
  hand fixes). What looked like the model ignoring a rule was the code.
  `_tx_terms.set_book_terms()`.
- **A repeated fix is not a rule by its count (2026-11-12).**
  `scripts/repeated_fixes.py` lists the corrections made again and again;
  the reviewer decides each one's scope. Some are one book's choice, and a
  word with an ordinary sense is never rewritten by code: «double» (two)
  and «doublé» (the technique) stand on the same page, and where the OCR
  lost the accent only a reader can tell them apart. The term tables'
  checks flag; they do not rewrite.
- **Tense follows the print (2026-11-12).** Italian lesson lines printed
  in the future («Inviterà di terza») read "He will invite in *terza*".
  An example in the Italian prompt had shown them in the present, and
  fixes followed the example; the example was the mistake. Corrected, it
  pulled the impersonal «si …rà» to "he will" as well, so a second
  example gives that form: "One will bring the right foot forward" (a
  passive version was tried first and turned the reviewed books' "one
  will" into passives).
- **«professeur» → professor; *moulinet* kept (2026-11-13).** «professeur»
  is the word printed, so it reads "professor" ("professeur d'escrime" →
  professor of fencing); «maître (d'armes)» stays "fencing master". The
  prompt had no line for it and the model wrote "fencing master" or
  "master", which merged two words the authors keep apart. *moulinet* is
  the name English fencing usage already has, so it joins the kept terms.
- **«montante» → rising cut (2026-11-13; was "rising").** The saber books
  use it as a noun, the cut from below («finta montante esterno»), and
  "rising" alone read as a verb ("and rising outside"). Side first, like
  "outside face": outside / inside rising cut. «molinello montante» stays
  rising <i>molinello</i>.
- **«coup d'arrêt» / «colpo d'arresto» → stop-hit in both languages
  (2026-11-12; French was "stop-thrust").** «dérobement» keeps its
  first-use note. A book whose own terms make «coup» a thrust keeps its
  wording through `[terms]`.

- **English-only pictures: the detector's boxes, a person picks the
  decorations (2026-11-04).** The density profiler and the OCR model's
  figure list missed line engravings and second figures and drew covers
  and stamps; the layout detector's picture boxes replaced both. Figures
  (recorded, captioned on the scan, a large picture on a caption or
  "PLATE N" page) go in automatically; everything else is a decoration,
  drawn unless `books/<stem>.pictures` drops it. Which ornaments to keep
  is taste, not a classification a model would do better, so there is no
  AI pre-sort: `decoration_sheet.py` shows them for a quick Keep / Drop.
  The book's `.rotate` turns figures only (it turned stamps and endpapers
  before), and the sideways-caption trim runs only on pages `.rotate`
  turns: without that gate it touched 74 pages in 11 books.

- **Sideways plates found from data already there (2026-11-07).** The
  layout boxes (a tall caption beside the plate) and the scan's text layer
  (words running up or down) decide; a page turns only when they agree or
  one is silent. No OCR / vision-model call: olmOCR's own rotation output
  is not in our prompt's format, and the two signals matched the
  hand-made lists (Prévost-Jollivet 24/24, Baudry 13/13). The text layer
  is noisy -- hatching read as words, the "Google" footer mark, sideways
  captions stored as one-word level lines -- each filtered; don't loosen
  those filters without rechecking every book's turned plates by eye.

- **Literal translation (2026-10-11).** The reviewer prefers the author's
  words to paraphrase even where both read fine. Rule 0 of the prompt asks
  for it, with three guards found by testing (false friends, *di*/*de* of
  means → "by", kept terms keep their italics) -- `docs/model-quirks.md`
  2.15. Judge prompt changes by closeness to the *source* as well as the
  published translations: those are mostly free and reward paraphrase.
- **Italics: original-language fencing words italic (2026-10-11,
  confirmed 2026-10-31).** French line names *prime* … *octave* are italic
  like *riposte*, matching the Italian *prima* … *ottava*; drawn italic in
  `_render.py` (the text stores them plain, so `[[fix]]` finds match either
  way). *riposte* / *remise* are italic as noun, plural and English verb
  alike ("has *remised*"). `house_italics()` in step 2, also run by
  `apply_overrides.py` and over the `[[fix]]` texts, so no fix needs
  rewriting.

- **Fencing slang translated, original noted once (2026-10-31).** Slang and
  coined terms with no ready English (fencer types, figurative verbs) are
  translated literally with a bare "French: …" / "Italian: …" note at first
  use per book, like rule 3b: «se loger» → lodge oneself, «picoteur» →
  pricker, «s'enferrer» → run oneself onto the point, «camminando» →
  advancing, «forconatore» → pitchforker, and others in the prompts. Terms
  that are ordinary words elsewhere are in `_FOOTNOTED_FR_REFS` /
  `_FOOTNOTED_IT_REFS` (`pipeline/_glossary_fr.py` / `_glossary_it.py`; the model's note is accepted, no backstop rewrite).
  «legatura» (the wrist strap) is "strapping", never "binding", which reads
  as the blade action.

- **Translation temperature 0 for the first try (2026-10-10; was 0.3).**
  0.3 dated from the 7B model and was never chosen for Qwen3.8. At 0 the
  normal entry repeats itself (35 of 36 test pages word for word; two runs
  at 0.3 share only ~5), so a retranslated page keeps its reviewed wording
  and `[[fix]]` entries keep matching. Against published translations
  (`evals/gold_passages.py`, 60 passages from Bazancourt, Rosaroll,
  Pecoraro; chrF++): 0 → 46.49, 0.3 → 46.31 / 46.22 (two runs; their gap,
  0.09, is the noise floor). 0.1 was also tried: it changed 24 of 36 pages
  against 0, giving back most of the repeatability. Retries stay at 0.55 /
  0.8 (they exist to break a failed answer) and the 3-sample header /
  caption votes keep their temperatures.
- **Speculative decoding (MTP): faster, not identical (2026-10-10).** The
  GGUF carries a draft head (`qwen35.nextn_predict_layers = 1`,
  `blk.64.nextn.*`); llama.cpp b11182 runs it with `--spec-type draft-mtp
  --spec-draft-n-max 3`. ~90% of drafted tokens accepted, 2.17-2.18x per
  page at temperature 0 and 0.3, ~0.3 GB VRAM (37 layers instead of 38;
  11.2 GB dedicated). In principle it can't change the output; measured at
  temperature 0 it does: 23 of 36 test pages / 35 of 60 gold passages
  identical, the rest small rewordings ("evident" for "obvious", one lost
  `<i>sixte</i>`, one fixed "RIPOSTES"). The normal entry's own repeat run
  differed on 1 page, so this is not noise -- MTP or the one-layer change
  (not separated). Gold score 46.34 vs 46.49 for normal at 0: equal to the
  old 0.3 production, slightly below the best. `/props` reports
  `speculative.types: none` even when it is on -- check a completion's
  `timings.draft_n` instead.

- **A swapped line name is rejected, not trusted to temperature
  (2026-10-11).** quarte → "tierce" on one page, sixte → septime on
  another: the model's probabilities at the first one were a near-tie
  (tierce 34%, quarte 33%), and once written it stays consistent with its
  own choice (84%, 64% at the next two). The 0.3 translations had as many
  swaps, on other pages. `line_names_swapped()` rejects such a try; the
  retry is told which lines the source names. Details: `docs/model-quirks.md` 2.16.
- **Rule 0's "word from the same root" needs its guard spelled out
  (2026-10-11).** The literal prompt replaced kept terms with English
  look-alikes (*reprise* → "re-attack", *maestro* → "master", *tocchi* →
  "touches", *manrovesci* → "reversals") and left third-language
  quotations untranslated; rule 0 now names those traps, a quotation is
  translated with "French in the original", and *Maestro* is kept every
  time in an Italian book (reviewer). Details: `docs/model-quirks.md` 2.17.
- **The glossary is where meaning errors are fixed (2026-10-11).** The
  meaning reviews showed most wrong senses are fencing terms the prompt
  never defined; one glossary line fixes every book. Our own rule was
  wrong once: *caver* → "to drop the point" (65 pages in one book) -- the
  books define it as the opposite of opposition, an angled thrust, now
  "angle". Reviewer's choices: *pointe d'arrêt*, *flanconnade*, *appel*
  kept in French; *coup fourré* = *coup double* → double hit (a book's own
  glossary: "même signification"); *barré* → bar; *à-propos* → timing; *épée*
  meaning the blade translated (attack on the blade). A book that defines
  *coup* and *botte* as two things keeps both in French through `[terms]`. Round 3 (2026-10-12): *dessus* /
  *dessous* → over / under; *coccia* → bell guard; *pugno* → fist; *parade
  sèche* → dry parry (the book explains it; the adverb *coup sec* stays
  "sharp"); *tendre la perche / la broche* → stick the arm out stiffly (no
  English saying); *parata di tasto* → opposition parry (a published
  translator's choice); *spratico* → practice bout; *tempista* →
  tempo-fencer; a book that defines *tiratore* against *schermidore* gets
  swordsman / fencer through `[terms]`. Round 4 (2026-10-13, from reviews of the full retranslation):
  every line names its scope, because the worst new errors were our own
  lines applied to a neighbouring phrase (*tendre la perche* → plain
  *tendre*, *dérober le corps* → *dérober* the blade, *tempi* the actions →
  *tempi* counting movements; `docs/model-quirks.md` 2.19). Decided:
  *doublé* / *dédoublé* kept (the books explain them); *remiser* → to
  remise; *prendre le temps* → take the tempo ("take the time" reads as "be
  slow"); *plastron* → plastron (the jacket), plastron work (the lesson),
  lesson-giver (the master who gives it); *Académie d'armes* kept; Italian
  old masters' cut names kept as printed, *armi* of the army → arms of the
  service.
- **Translation speed: MTP adopted (2026-10-11).** More GPU layers is
  ruled out: the Windows system has other uses, so 38 is the setting that
  holds up. Speculative decoding with Qwen3.8's built-in draft head (MTP)
  is **2.2x faster** for about 0.3 GB more VRAM (37 layers + the head),
  equal in accuracy and closeness to the source; `fmt-translate` runs it,
  and `fmt-translate-plain` is the fallback (`docs/remote-gpu.md`). Still
  untested: its repeatability at temperature 0 (the plain entry differed on
  1 of 36 pages between two runs), and 8-bit context memory (`-ctk q8_0
  -ctv q8_0`, ~3 more layers).
- **Page numbers: hidden numbers re-read with the margin crop
  (2026-10-09).** A page number step 1 couldn't confirm is hidden ("[13]"); `read_folios.py` asks the OCR model about the margins
  alone and `apply_folio_witness()` shows the number only if a margin names
  exactly it. Its old full-width strip could stop above the head line on
  photographed pages (Jacob-André scan 14 "II" missed); the margins are
  now cut from the layout detector's printed area, top and bottom read
  separately. Measured with `evals/folio_choice_test.py` (137 labelled
  pages): 40/47 printed numbers confirmed, 0 wrong, 0 invented on 90
  pages that print none; misses are one-stroke misreads (XIII for XII,
  viii for ix) and a numeral under a stamp. A choice question ("II, III or
  IV?") was rejected: 8 invented numbers, and it picks wrong values when
  only wrong ones are offered. Re-read all books (~2,300 pages, 1 h
  GPU): 69 numbers in 20 books confirmed and shown, each checked against
  the scan first; none wrong. The queue's book job now runs it after
  step 1 (`scripts/queue.py`); by hand: `read_folios.py <stem>`, then
  `--apply`.
- **Negation count: a coarse gate, not a check for single losses
  (2026-10-11, revised 2026-10-19).** A single lost negation (*il ne faut
  … parer* → "one must … parry") can't be found by counting per page: on
  every known page the English had as many as the French (a lost one offset
  by another elsewhere); that needs sentence alignment, and the meaning
  review is the check for it. What counting does catch is a page **two or
  more** short -- several lost, or a passage left out: `lost_negations()`
  retries such a try in step 2 and the review report lists the pages where
  every try lost them (6 pages in all books). Whole pages, notes included on
  both sides (a page opening with a footnote's end has it in the English
  notes); not the expletive *ne*, *ne … que* / *ne pouvoir … que* ("only"),
  *ne … guère* ("seldom"), Italian *non … che* / *se non*.

- **Page separator: now U+001E, was `\n---\n`.** All stages join / split
  the multi-page files (`raw_ocr.txt`, `extracted.txt`, `translation.txt`)
  on it. The translation model emits Markdown, and a lone `---`
  thematic-break line inside one page silently split 178 pages into 179
  (Spinnewyn run), misaligning every later page with its source.
  `pipeline/_pageio.py` now owns it: `PAGE_SEP = "\n\x1e\n"` (a
  non-printing control char that cannot occur in OCR text or model
  output). `split_pages()` still reads a legacy `\n---\n` file so existing
  `processed/` folders keep working without a re-run; a file is one format
  or the other, never mixed. Step 2's (`_translate.py`) `^---+$` → `* * *`
  sanitiser and the `translation_prompt.txt` Markdown ban stay as
  defence-in-depth.

- **olmOCR-2, not Tesseract.** 8-page three-way eval (Gallica text layer /
  forced Tesseract / olmOCR-2). Forced Tesseract is unusable on any page
  with an in-text figure (dozens–hundreds of garbage tokens the cleanup
  can't remove) and misreads stains (`matière`→`2 latiére`). No
  Tesseract-first / per-page-fallback scheme.
- **olmOCR-2, not a newer general Qwen vision model** (2026-10-14:
  Qwen3-VL-8B and Qwen3.5-9B on 26 pages). They fix olmOCR-2's known
  misreads, but split words, modernise spellings, read tables as text and
  put margin notes in the body. Repair olmOCR-2's habits one by one
  instead (`_OCR_PHRASE_FIXES`). `docs/evaluation-and-tuning.md` §3a.
- **The book's own bold and italic type are not kept** (accepted
  2026-10-18). olmOCR-2 records no type style; asked to mark italics (as
  `<i>`, or Markdown `*…*`) it marked none on 8 test pages, nor did
  Qwen3-VL-8B. Asked only to list italic words, Qwen3-VL found some on one
  page but also listed roman sentences, and missed a glossary page's italic
  headwords. So italics in the English mean a kept term only, and run-in
  bold headings come out plain. Retry with a better local vision model.
  (Section headings a book sets in bold on their own line are a per-book
  setting instead, `[book] bold_headings`.)
- **The pipeline owns the llama-servers, not the container entrypoint.**
  An earlier entrypoint started both servers under `wait -n`; a `pkill`
  from any pipeline step then dropped PID 1 and bounced the whole
  container (hidden by `restart: unless-stopped`). Entrypoint now just
  checks models and `exec tail -f /dev/null`.
- **`docker exec` shells don't inherit the entrypoint's
  `LD_LIBRARY_PATH`.** Any new `Popen` starting a llama-server needs the
  `_llama_server_env()` handling already in `_ocr.py` / `_translate.py` (restores
  `/usr/local/lib/llama-<backend>/`).
- **Raw intermediates are always kept** (`intermediate/raw_ocr.txt`,
  `intermediate/extracted.txt`, `intermediate/translation.txt`) so you
  can iterate on a prompt without re-running the previous stage.
  `pipeline/reprocess_extracted.py` re-applies the parse/reconcile logic
  to a saved `raw_ocr.txt` without re-OCR.
- **olmOCR-2 fabricates page numbers** from stray marks (engraving plate
  numbers, stamps) and normalizes roman numerals.
  `reconcile_page_numbers()` only trusts a folio corroborated by ≥2
  consecutive pages; everything else is a bracketed sheet ordinal `[n]`.
  Never emits ≤ 0. **Adjacent-pages false agreement, fixed 2026-09-25:**
  two misreads that differ by exactly 1 (Gomard 298/299 → 208/209,
  Prévost 198/199 → 108/109, Spinnewyn invented 10/11) no longer vouch for
  each other when the pages around them agree; a repeated folio on a
  different-text page is dropped (a duplicate scan keeps it). Writeup:
  `docs/model-quirks.md` §1.2.
- **olmOCR-2 falls into repetition loops** on some table-of-contents
  (dot-leaders) and ornament (`* * *`) pages — thousands of tokens of one
  pattern, which then overflows the translation model's context. Mitigated
  three ways: `repeat_penalty: 1.12` on the VLM request, `collapse_runs()`
  clips pathological runs before parsing (also in `reprocess_extracted.py`),
  and step 2 (`_translate.py`) caps oversized input at ~2500 words.
- **Switching between local backends is `docker compose up -d`, never a
  rebuild** — both binaries are baked into the image. Only `rocm714`
  (not built) or a Dockerfile change needs a rebuild.
- **`backend.env` must have clean `KEY=value` lines** — no trailing inline
  comments (compose's `env_file` parser is inconsistent about them).
- **`restart: "no"` everywhere** — a crash must stay visible, not be
  papered over by an auto-restart. `unless-stopped` previously hid a
  PID-1 container-bounce bug. (Set 2026-08-27; matches the CLAUDE.md
  invariant.)
- **The host installs no ROCm / Vulkan / Mesa** — only the in-kernel
  `amdgpu` driver (kernel ≥ 6.12) + Docker. All GPU userspace is compiled
  into the image; `docker exec` inference never reads host `/opt/rocm`.
  `scripts/monitor_gpu.sh` reads `rocm-smi` from inside the container so a
  ROCm-free host still has GPU monitoring (or use host `nvtop`).
  (Decided 2026-08-27; `setup_inference_backend.sh`, which did a host
  ROCm install, was retired for `scripts/setup.sh`.) In `remote` mode the
  host needs no GPU at all — `scripts/setup.sh --remote` skips the GPU
  checks and `docker-compose.override.yml` `!reset`s the compose device
  mounts.

- **A skipped book is not processed.** `books/_skip/` holds books with a
  readily available English translation (they become gold pairs) and
  out-of-scope scans. Nothing reads from it; to work on a book again, move
  it back to `books/` (its overrides file travels with it).
- **One glossary per source language.** French in `translation_prompt.txt`,
  Italian in `translation_prompt_it.txt` (replaces the French term rules);
  the review report's term checks are per language too — the Italian list
  fired on French books (their own *volant*, Italian titles in
  bibliographies) until it was scoped.
- **Provenance is per page and never guessed.** `translated_from.json`
  records model, revision and date for each page; the cover summarises
  them. Pages from before the record existed got a date range only where
  the evidence supported it (model record + file dates), no revision.
- **Term categories have names in code, numbers only in docs.** The code
  says "footnoted" / "kept": the numbering changed twice
  (2026-09-30) and a number in an identifier would have gone wrong again.

