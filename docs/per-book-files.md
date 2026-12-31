# Per-book files: every setting a book can have

Everything particular to one book lives in `books/`, next to its scan, under
the scan's file name (its *stem*). The pipeline reads these files on every
run. Nothing under `processed/` is ever edited by hand: it is regenerated,
and a hand edit there is lost on the next run.

This page lists every such file and every setting in it: what it's for, a
real example, which step reads it, and what to rerun to see the change.
How to use the review report that leads you here is in manual III.5a; the
step-by-step workflow is in III.5b and III.5c.

**Pages are scan pages**: the page number of the source scan PDF in
`books/`, counting from 1. That isn't the number printed on the page, and
it isn't the side-by-side PDF's page, which shifts when a long page spills
onto a second sheet. The review report gives both.

**Book names**: every pipeline script takes the books to work on by name
(`2_translate.py florio_1844_scienza`), or `--all`. Nothing runs on every
book by default, so a finished book is never reprocessed because another
was added.

| File | What it holds |
|---|---|
| `<stem>.pdf` | the scan |
| `<stem>.meta.json` | the cover's bibliographic block, the book's language, the editor's name |
| `<stem>.overrides.toml` | your review decisions: page numbers, running heads, wording, terms, fixes, book-wide settings |
| `<stem>.edits/scan-NNNN.txt` | whole pages of English edited by hand |
| `<stem>.crop` | a border to trim off every page before OCR |
| `<stem>.split` | corrections for cutting two-page spreads apart |
| `<stem>.rotate` | which plates to turn upright in the PDFs |
| `<stem>.pictures` | decorative pictures left out of the English-only PDF; pictures the detector missed, boxed by hand |
| `<stem>.review` | your answers on the review page (`review_page.py`): fix / fine as is / later, per report item |
| `_alt/<stem>_original.pdf` | the untouched scan, kept when a scan is split or patched |

---

## `<stem>.overrides.toml`

A TOML file. A typo in a key or a malformed file stops the run with a
message naming it; a decision is never silently ignored. Start one with a
comment saying what the book is. Every section is optional.

### `[book]`: book-wide settings

| Key | Meaning | Example |
|---|---|---|
| `running_heads = false` | The book prints **no running heads**. The line the layout detector takes for one is really the page number. With this set, only the OCR's own reading decides whether a page has a running head, and none is copied onto a page from its neighbours. A line the OCR filed as the running head on one page only (4+ letters) goes into that page's text: it is the page's title, a dedication or a plate caption. | Florio 1844 (`⁂ 3 ⁂` centred between ornaments), Bruno 1891 (a bare centred `19`), Lambertini 1870 (the page number in the outer corner). |
| `paragraphs = "spaced"` | The book prints a **blank line between paragraphs** and no first-line indent. Unset (`"indented"`): each paragraph opens with an indent and no blank line, as most of these books print them. Only the PDFs change (rebuild steps 3 & 4). | A book whose scans show spaced paragraphs. |
| `page_numbers = "outer"` | Where the book prints its **page numbers**, for scans the layout detector can't read for it: `"outer"` (odd right, even left), `"inner"`, `"centre"`, or `"bottom-outer"` etc. The running head is then centred. Unset: learned from the scans. Side-by-side PDF only (the English-only PDF has one fixed layout). | Jacob-André 1887 (yellowed scans, no page-number boxes detected). |
| `chapter_summaries = "centred"` | The book prints the **line of topics under each chapter heading** («Esercizi convenzionali. — Spratico. — Assalto.») centred in small type. Such a line -- topics apart by « — », right under a chapter heading -- is set so. Books print these differently (André: bold, hanging), so it is a setting. Only the PDFs change. | Masiello 1887. |
| `bold_headings = true` | The book sets its **section headings in bold**. A heading that is not a part or chapter is set in bold, with a leading number label («§ 4. —») in roman as printed. A line opening «§ N. —» is taken as a heading even when it is long or its text follows on the next line. Only the PDFs change (rebuild steps 3 & 4). | Masiello 1887 and 1902 («§ 4. — **Posizione normale.**»). |
| `reading = "early"` / `"modern"` | Whether the book gets the **early reading guide** (`pipeline/early_reading_<language>.toml`): notes on constructions of pre-1800 French the model misreads («ou» printed for «où», the «ne» that is no negation, «je fais tirer» for the author's own thrust, long-s misreads), each sent only on pages that have it. Unset: a book printed before 1800 gets it (year from `meta.json` "year", else from the name, `girard_1740_armes`), a later one never does. Set it only for an exception: a reprint, or an 1800s book that reads like Girard. A language with no notes file gets nothing (no Italian guide yet: one is written from the first early Italian book's review). The review report says under its title when the guide is on. **Rerun:** retranslate. | Girard 1740, Danet 1766 (by their year). |
| `text_size = 12` | The **side-by-side PDF's text size**, in points (9 to 13, in half points; unset = 9). Every page tries it first and steps down a point at a time only where the page would not fit, so the size stays the same through the book; notes and title pages scale with it. Run `text_size_survey.py <stem>` first: it shows, for each size, how many pages fit, which step down, and any that would spill onto a continuation sheet. The build prints the pages drawn smaller. Only the side-by-side PDF changes (rebuild step 4). | Jacob-André 1887 (short pages: every page fits at 13 pt). |
| `final = true` | The book is **finished**. Every script that would change it (steps 1–4, `reprocess_extracted.py`, `apply_overrides.py`, `reread_pages.py`, …) skips it, even under `--all`, unless run with `--unlock`. The review report still runs. | Set it once a book is released. |

**When to use `running_heads = false`:** the review report says so. It
shows a note under *About this book* ("…it is probably the page number…")
and stops listing "the page prints a running head, but none is shown" on
every page. Check two or three pages of the scan to confirm, then set it.
**Rerun:** `reprocess_extracted.py <stem>`, then `2_translate.py <stem>`
(only pages whose text changed are retranslated: chapter titles move from
the header back into the text), then the PDFs.

### `[pages.N]`: one scan page

| Key | Meaning | Example |
|---|---|---|
| `page_number = "7"` | the page number to show (`""` = none) | Florio scan 17 prints 7; the OCR read 1. |
| `header = "…"` | the running head, in the source language, as in `extracted.txt` (`""` = none) | Jacob scan 49: a title, not a running head → `header = ""`. |
| `head_is_title = true` | the running head the OCR read is this page's chapter / section title: it goes into the text (and is translated); `false`: it is a running head. The review report asks ("title head" card) when step 1 can't tell; the review page writes the answer. | Marchionni scan 344 «SEZIONE SECONDA». |
| `caption = "…"` | the printed caption of the page's plate or figure, corrected (source language). Step 2 translates it. | La Boëssière's engraved captions the OCR can't read. |
| `caption_en = "…"` | your own English for that caption (wins over the model's) | |
| `captions = ["…", "…"]` | a page with several captioned pictures: one caption per picture, in reading order (`caption` sets the first picture only). Not together with `caption` / `caption_en`. | Vauresmont scan 56 `["Veste.", "Masque."]`; André scan 378 `["Fig. 43.", "Fig. 44."]`. |
| `captions_en = ["…", "…"]` | your own English for each, same order (optional) | |
| `figure = "inset"` | only if the OCR missed the figure entirely: `"plate"` (default) or `"inset"` (a small picture on a text page) | |
| `retranslate = true` | retranslate this page with `2_translate.py --pages <stem>` (once per version of its source text, so the flag can stay) | |
| `leave_out = true` or `leave_out = "<what the page is>"` | the page is not the book's text (a bookplate, a library stamp, a digitiser's notice, a handwritten inscription): its English is left out of both PDFs. The side-by-side shows the scan with "[<what the page is>, not translated]" -- give the description, e.g. `leave_out = "handwritten inscription"` (Gomard pdf 8); `true` alone labels it "[library / digitiser notice, not translated]". `translation.txt` is untouched, so removing the setting brings it back | Masiello scan 2 (the library bookplate); Prévost-Jollivet scan 1 (Google's notice). A page that mixes such text with the book's own: `[[fix]]` the lines out instead. |
| `columns = 3` | the page ends in a list of short entries (terms, names) the book prints in 2, 3 or 4 columns: both PDFs draw it as a table without rules, as printed, instead of one entry a line. Where the OCR kept the printed rows (entries 2+ spaces apart) each line is a row; else the entries fill the columns top to bottom. A row missing its spaces: a `[[fix]]` adding them. PDFs only. | Gomard scans 112-113 (pdf 113-114, the list of fencing terms). |
| `display = true` | the page is a title page, dedication or colophon: every line centred as the book prints it. The PDFs find most such pages themselves (no printed page number, a few short blocks, or one block in capitals); this is for one with a long block in ordinary case. PDFs only. | Gomard scan 11 (pdf 12, the title page). |
| `picture_after = "<words>"` | the page's picture goes after the paragraph of its English holding these words, where the book prints it inside the text and no caption line marks the place (Prévost-Jollivet pdf 53, 290). English-only PDF; rebuild it. | |
| `note = "…"` | free text, ignored by the pipeline: why you decided it | `"prints 7 between ornaments; the OCR read 1"` |

**Rerun:** `page_number` and `header`: `apply_overrides.py <stem>`, then the
PDFs. `leave_out`: the PDFs only. `caption`: also `2_translate.py --pages <stem> N`. `retranslate`:
`2_translate.py --pages <stem>`, then the PDFs. `head_is_title`: `reprocess_extracted.py <stem>`, then
`2_translate.py <stem>` (only the page whose text changed), then the PDFs.

### `[headers]`: a running head's English

```toml
[headers]
"DES COUPS SIMPLES." = "OF SIMPLE THRUSTS."
```

The left side is the head exactly as in `extracted.txt`. **Rerun:**
`apply_overrides.py`, then the PDFs.

### `[terms]`: the book's own glossary

```toml
[terms]
"cartoccio volante" = "flying <i>cartoccio</i>"
```

Added to the translation prompt for this book only, and only on the pages
whose text has the term: the key is the source word (alternatives apart by
"/" or ",", a remark in brackets ignored; all its words must be on the page,
a long word by its stem, so «frapper du pied» also finds «frapez du pied»).
Write the key in the book's own language; a key with no source word in it
goes on every page. It overrides the general term lists, for a term the
book uses in its own way. The code
follows it too: a word the book keeps in its own language (`"barré" =
"<i>barré</i>"`) is not turned back into the general list's English after
the model, and the term tables' checks do not flag a rendering the book
sets here. **Rerun:**
retranslate the pages that use the term (`2_translate.py --pages <stem>
<pages>`), then the PDFs.

### `[[term_check]]`: check that a `[terms]` entry was followed

```toml
[[term_check]]
source = ["Pointeur", "POINTEUR"]          # on a page whose French has one of these
never = ["Pointer", "Thruster"]            # the English must not have any of these
term = "Pointeur"                          # optional: the [terms] key it enforces
replace = "pointeur"                       # optional: write this instead, if the retry fails too
```

A `[terms]` line asks the model; this checks the answer. After a page is
translated, step 2 looks for each `never` word (whole word, any case,
italics ignored) on pages whose source has a `source` word; if one is
there, the model is asked once more with the book's rule named (the
`term` line), like the term tables' `check = "retry"`. If the retry breaks
it too, the first try is kept and the page is listed in the review report --
unless the check has `replace`: then each `never` word is replaced by it
(case and a plural -s as written) and the page is not listed. Give
`replace` only where every `never` form can mean nothing else in the book
(Girard: "Sponton" → "Spontoon"); the replacement is mechanical.
Use it for a rendering the review found against a decision (Girard:
"Pointer" for *pointeur*, *épée* in a smallsword book), not for a word the
English can rightly contain for other reasons. **Rerun:** retranslate the
pages.

### `[[fix]]`: a small edit to the English

```toml
[[fix]]                    # replace a phrase
scan = 153
find = "ON THE COUNTER-<i>RIPOSTE</i>"
replace = "OF THE COUNTER-<i>RIPOSTE</i>"

[[fix]]                    # add a line at the top of the page
scan = 314
prepend = "OF DISARMING."
```

Applied after every translation run. A `find` that no longer matches (the
page was retranslated since) is reported, not an error: update or remove
it. When the decision is still on the page and only a later change moved
its words -- a later `[[fix]]` on the page, or a case rule raising a letter
-- `python3 pipeline/repoint_fixes.py <stem>` (host; `--write` to save)
sets the replace to the page's wording; it leaves the rest for a person.
Two fixes on one page must not feed each other: when one fix's result
contains another's find, every run applies them again and the page grows
(a notes block added on each run). The review report flags such a page
("change it again on every run"). Fold the fixes into one, then remove the
extra copies from the page. For more than a sentence, use a page edit (below). **Rerun:**
`apply_overrides.py`, then the PDFs.

Marks a `[[fix]]` can put on a line of their own, between two paragraphs:
`[[DIVIDER]]` (centred stars: the book prints ⁂, stars or an ornament),
`[[BREAK]]` (space only, where the book leaves a blank line between
sections: Jacob-André pdf 56), `[[RULE]]` (a short centred rule, where the
book prints one: Jacob-André pdf 208). A list or short table the book sets
in columns without rules: `<table data-plain="1">…</table>` on its own
line (Barbasetti pdf 162, Masiello's errata pdf 752); with rules,
`<table>…</table>` (Gomard pdf 90).

Marks a `[[fix]]` can put at the start of a line, for a one-page
exception the scan's text layer misreads: `\u0003` (start a paragraph at
the indent: Kirchhoffer pdf 38, Joseph-Renaud pdf 169), `\u0006` (flush
right: Masiello's spread-title halves), `\u0007` (centred: Kirchhoffer pdf
52 «Diagram A.»; Gomard pdf 195's three centred lines). Write them as TOML
escapes; the PDFs read them, the text keeps them out of sight. The text
layer never adds a second mark in front of one. When the same misreading shows on a second book,
it becomes a rule instead.

### `[[book_fix]]`: one wording change on every page

```toml
[[book_fix]]               # Gomard: «coup» -> thrust (2026-11-09)
find = "<i>coup</i>"
replace = "thrust"
```

A find / replace applied to every page of the English, for a book-wide
change of wording that would otherwise take a `[[fix]]` per page. No
`scan`. The book fixes run first, in file order, so put the specific
phrases before the general one ("<i>coup</i> thrust" -> "thrust
delivered" before "<i>coup</i>" -> "thrust"). Each page's own `[[fix]]`
is then read in the new wording, so a fix written before the change
still finds its text. A page fix can also make an exception on its page:
its find is written in the old wording (`scan = 41`, "The <i>coups</i>
are of two kinds" -> "The blows are of two kinds"). Change the book's
`[terms]` line too, so a page retranslated later says the same. The
review report lists a book fix when it matches no page, or when its old
wording is still in the text (run `apply_overrides.py`).

It changes the body text only: running heads take a `[headers]` line,
table cells a `[[table_fix]]`, a caption its `[pages.N]` entry. A replace
may not contain its own find (it would be added again on every run).
A page fix's replace is read in the new wording too, so an exception that
keeps the old word on one page works only when that word doesn't contain
the book fix's find.

### `[[table_fix]]`: a small edit to a table's English

```toml
[[table_fix]]              # a wrong cell in the table drawn on this page
scan = 709
find = "transport of <i>quarta</i>"
replace = "transport of <i>terza</i>"
```

Tables are translated cell by cell into `intermediate/tables.json`, which
`[[fix]]` never reaches. `find` is matched in the page's table HTML (all
the tables on that page); it is applied after every table translation run
and reported when it no longer matches, like `[[fix]]`. **Rerun:**
`apply_overrides.py`, then the PDFs.

The same printed cell reads the same on every page of the book, like the
running heads: after the fixes, each cell is set to the English of the
same source text elsewhere in the book (exact text, case as printed). The
English a `[[table_fix]]` produced wins, else the most common one. So one
fix on one page corrects a repeated heading everywhere; the other pages
need no fix of their own.

A table is never retranslated wholesale: when a page's table source
changes (an `[[ocr_fix]]`, a re-read), only the cells whose source text
changed go to the model; every other cell keeps the English it has, your
fixes included.

### `[[ocr_fix]]`: a correction to the OCR text

```toml
[[ocr_fix]]                # the scan prints «inden-tro» split at a line end;
scan = 263                 # the OCR read «indietro»
find = "indietro"
replace = "indentro"
```

For a word the OCR **misread** — the scan clearly prints something else.
The correction is made to the page's OCR reply before it is parsed, so the
source text is right and everything built from it follows: the table cell
or the running text is translated from the corrected words. `raw_ocr.txt`
itself is never changed (it keeps what the model read), so the correction
survives a re-OCR and is reported in the review report when its `find` is
no longer in the page (the page was read again). `find` is plain text in
the OCR reply and replaces every occurrence on that page; check that it
cannot match anything that is right (`show_page.py`, or a dry run).

**What it reruns, and only that:**

| The corrected word is in… | Rerun | What is translated again |
|---|---|---|
| a table | `queue.py add reprocess <stem>`, then `add tables <stem>` | only the table cells whose text changed |
| the running text | `queue.py add book <stem>` (it reprocesses first, then translates the changed pages) | that page's running text |
| the running text, but its English is already right (a `[[fix]]` corrected it) | `queue.py add reprocess <stem>`, then on the host `python3 pipeline/keep_english.py <stem> <scan>` | nothing: the source is corrected, the English stays |

Before the reprocess, `scripts/dry_run.py <stem>` shows every page it
would change: it should list only your corrections. Then the PDFs.

**Correcting the source without retranslating.** Often the misread was
found because its English was wrong, and a `[[fix]]` has already put the
English right. The source correction is still worth making: the source
text is what any later retranslation (with a better model, say) starts
from, and what search, evaluation or a transcription would use. But step 2
remembers which source text each page's English was translated from
(`intermediate/translated_from.json`), so after the reprocess the page
counts as *changed*, and the next step-2 run on the book translates it
again, replacing English you have checked. `keep_english.py` (host) settles
that: it records the corrected source as the one the page's English
belongs to.

```
python3 pipeline/keep_english.py <stem>              # list the pages whose source changed
python3 pipeline/keep_english.py <stem> 175,183      # keep their English
python3 pipeline/keep_english.py <stem> --changed    # keep it on every changed page
```

Read each page first (`show_page.py`): keep the English only where it is
right for the corrected words; where it is not, translate the page
instead (`2_translate.py <stem> --pages N`). Nothing else changes: not
the English, not the fixes, not the PDFs. A hand-edited page's edit file
gets the new fingerprint too. Each use is logged in
`intermediate/english_kept.json`. Until a page is settled one way or the
other, the review report lists it ("the page's source text changed after
it was translated"). A picture caption is separate: a corrected caption
loses its English at the reprocess and is translated again by itself.

Prefer `[[ocr_fix]]` to a `[[fix]]` / `[[table_fix]]` on the English when
the cause is a misreading: the English fix hides the error but leaves the
wrong word in the source, so it returns at the next retranslation; the
OCR fix removes the cause. Never edit `raw_ocr.txt` or `extracted.txt` by
hand: a hand edit there is invisible to review and lost at the next run.

---

## `<stem>.edits/`: pages edited by hand

For the last few errors in a book that's nearly done: a garbled paragraph,
a subtitle the OCR dropped, wording no prompt change will fix. Rerunning
would cost more than fixing it by hand.

1. **On the host**, from the repo (`books/` is read-only in the container):
   ```bash
   python3 pipeline/edit_page.py florio_1844_scienza 91
   ```
   This writes `books/florio_1844_scienza.edits/scan-0091.txt`: a header
   with the page's original text for reference, a `---` line, then the
   page's current English.
2. Edit the English **below the `---` line** in any editor. Keep the
   markup (`<i>…</i>`, `<fn>…</fn>`, `⟦MARGIN: …⟧`) as it is. A table the
   OCR read as plain lines can be written as one HTML `<table>` on a line
   of its own (`<th>` heading cells, `<br>` inside a cell); both PDFs draw
   it as a ruled grid. If the scan picture of that table is also drawn,
   drop it in `<stem>.pictures`.
3. In the container:
   ```bash
   python3 /app/apply_overrides.py florio_1844_scienza
   python3 /app/3_english_only_pdf.py florio_1844_scienza
   python3 /app/4_side_by_side_pdf.py florio_1844_scienza
   ```

The edit replaces the machine English on every later run (after the
`[[fix]]` edits). If the page's source text changes afterwards (a re-read,
a pipeline fix), the review report lists the edit as possibly out of date.
The review report skips its machine checks on an edited page, since a
person has read it. Delete the file to go back to the machine translation.

**The cover says so.** Every page a person changed, through a `[[fix]]` or
a page edit, is counted on the cover: *"Corrected by hand on 14 pages."* To
be named, set `"edited_by": "Your Name"` in `<stem>.meta.json`: *"Corrected
by hand on 14 pages, edited by Your Name."*

---

## `<stem>.meta.json`

The cover's bibliographic block. Generate it from `books/library.md` with
`scripts/make_book_meta.py`, then check it against the scan's title page.

| Key | Meaning |
|---|---|
| `title`, `title_en` | short title as printed, and in English |
| `title_full`, `title_full_en` | the full title-page wording, when it says more |
| `author` | as it should appear on the cover |
| `author_short` | the author as shared file names give it, when the stem runs it together: `"Joseph-Renaud"`, `"La Marche"`, `"Kirchhoffer et al."` (`scripts/release.py`) |
| `title_short_en` | the English title for shared file names, when `title_en` cut at its first colon or full stop reads badly |
| `year_first` | first published (the year in the stem, so stems sort as a timeline) |
| `year_edition`, `edition`, `publisher`, `first_as` | the edition this scan is |
| `language` | `French` / `Italian`: picks the translation prompt and term lists |
| `rights` | the original's status (default: public domain) |
| `source`, `source_id`, `source_url`, `source_terms` | where the scan came from, and its terms of reuse |
| `source_changes` | a note when the scan was patched from another copy (`patch_scan.py` writes it) |
| `edited_by` | your name, when you want hand corrections credited (see above) |

**Rerun:** the PDFs (`language` also needs a retranslation).

---

## Scan preparation

Set these **before a book's first run**. Changing one later means rerunning
step 1 for the whole book.

| File | Content | Effect |
|---|---|---|
| `<stem>.crop` | `left,top,right,bottom` as fractions, e.g. `0.06,0.04,0.06,0.08` | Trims that much off each page image before OCR: a dark scanner-bed border or a gutter shadow that the vision model keeps transcribing. |
| `<stem>.split` | `140: 0.512` (cut at that share of the width) or `66-95: whole`, one per line | Corrections for `split_spreads.py`, which cuts a scan of two-page spreads into single pages. |
| `<stem>.rotate` | `cw` / `ccw` / `180` (every plate), page lists: `cw: 35, 39, 55-229` and `ccw: 241`, `none: 31` (a page left as scanned), `auto: off` | Turns sideways plates upright in both PDFs. Without it the PDFs already turn the plates they find printed sideways (from the layout boxes and the scan's text layer); the file is for what that misses or gets wrong. A book rule's direction is used for the plates found. Read by steps 3 and 4 only: change it any time and rebuild the PDFs. |
| `<stem>.pictures` | `decoration: none` (the book has no decorations, only stamps: Jacob-André), `drop: 17, 103` (every decoration on those scan pages; a page with no text is left out whole, also when the OCR recorded a plate on it -- a blank leaf the next plate shows through), `drop: 103.2` (the second picture down the page), `kept: 55.1, 85.1` (reviewed and kept) | Pictures the English-only PDF leaves out, and `add: 163 0.07,0.28,0.88,0.35` for one the layout detector missed, or a better box for one it found (it replaces the detected box it mostly covers: Gomard pdf 347, a sideways «Planche III.» left out) (scan page, then the box as fractions of the page: left, top, right, bottom; one `add:` line per picture -- Masiello pdf 164, a faint line drawing). The review sheet keeps `add:` lines when it saves the file. `decoration: none` touches only decorations (no caption, no figure record); a page listed under `drop:` loses the listed pictures whatever they are. `kept:` changes nothing in the PDF: it tells the review sheet which pictures were already decided, so only new ones are marked New. Written by the decoration review sheet (`decoration_sheet.py`, manual III.5d); read by step 3 only, rebuild the PDFs. |
| `<stem>.review` | `[[card]]` entries: `id`, `scan`, `pdf`, `kind`, `issue`, `answer` = `"fix"` / `"fine"` / `"later"`, and optionally `note`, `find`, `replace`; optionally `[history] earlier = ["<file> -- <section>", …]`, where the book's reviews before the review page are kept (kept on every save) | Written by the review page (`review_page.py`, manual III.5a). The review report stops listing an item answered *fine* (settled answers are an archive: neither the report nor the page's cards mention them), and lists a *fix* with a find / replace until `pipeline/apply_review.py` (host) has written it into the overrides file as a `[[fix]]`. Changes nothing in the PDFs by itself. |

A page missing, scanned twice, or a folded plate is fixed by patching the
scan with pages from another digitised copy: `patch_scan.py` (manual
III.5a). The original is kept in `books/_alt/`.

---

## Which correction for which problem

| The problem | The fix |
|---|---|
| The report: "probably the page number" under *About this book* | `[book] running_heads = false` |
| A book is released and must not change by accident | `[book] final = true` |
| A page number is misread, or shown where none is printed | `[pages.N] page_number` |
| A running head is wrong, or shouldn't be there | `[pages.N] header` |
| A running head's English is wrong | `[headers]` |
| A term should always be rendered one way in this book | `[terms]`, then retranslate the pages that use it |
| The OCR misread a word (the scan prints something else) | `[[ocr_fix]]`, then reprocess and translate what it feeds (or `keep_english.py` where the English is already right) |
| A word or sentence in the English is wrong | `[[fix]]` |
| A table cell's English is wrong (one fix covers every page with the same cell) | `[[table_fix]]` |
| A paragraph or page needs rewriting, or a line is missing | `edit_page.py` (`<stem>.edits/`) |
| A page's translation is poor and a retranslation may fix it | `2_translate.py --pages <stem> N` or `[pages.N] retranslate` |
| A plate caption is misread | `[pages.N] caption` (+ `caption_en`); two or more captioned pictures on the page: `captions` (+ `captions_en`) |
| A page is a bookplate, a library label, a digitiser's notice or a handwritten inscription | `[pages.N] leave_out = "<what it is>"` |
| Plates are sideways | `<stem>.rotate` |
| A border or shadow is transcribed as text | `<stem>.crop` (before the first run) |
| A page is missing or damaged in this copy | `patch_scan.py` |

**Correct the cause where it happens.** An OCR misreading is corrected in
the source (`[[ocr_fix]]`), a translation choice in the English (`[[fix]]`,
`[[table_fix]]`, `[terms]`), a mistake that recurs in a pipeline rule.
Each correction reruns only what it affects: a corrected table cell
retranslates that cell, not its page; a page's running text is
retranslated only when its own text changed.

**Keep corrections few.** When the same mistake shows up on many pages or
in several books, it is a pipeline rule to improve, not a list of
corrections to maintain. The corrections files are for what is genuinely
particular to one book.

---

## Sharing a finished book: `scripts/release.py`

```bash
python3 scripts/release.py <stem> --dry-run     # show the names
python3 scripts/release.py <stem>               # copy the PDFs to release/<Name>/
```

Copies the two PDFs under readable names (author, year, short English
title, edition), in plain ASCII so they survive URLs and chat uploads:

```
release/Florio-1844-The-Science-of-Fencing-Explained/
    Florio-1844-The-Science-of-Fencing-Explained-English.pdf
    Florio-1844-The-Science-of-Fencing-Explained-Parallel-Italian-English.pdf
```

The names come from `author_short` (or the stem), the year in the stem, and
`title_short_en` / `title_en`. It warns when the book isn't marked
`final`, its review report still lists pages to check, or a PDF is older
than the translation. `processed/` keeps the pipeline's own names.

