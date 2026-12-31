# User Manual — Section III: Using the Pipeline

Day-to-day operation, once Section II's host setup is done and the image
is built. Section I explains what each step does and why.

Throughout, the container is `fmt-translator` and the project
root is `~/FencingManualTranslator`. Helper scripts live in
`~/FencingManualTranslator/scripts/`.

---

## III.1 — Quick start

```bash
cd ~/FencingManualTranslator

# one-time (verifies the host, writes .env/backend.env, builds, brings up):
bash scripts/setup.sh                    # ~20-30 min first build

# every run:
cp "/path/to/smith_1875_fencing.pdf" books/
scripts/run_full_pipeline.sh smith_1875_fencing
```

Every script works on the books you **name** (the file name without
`.pdf`, its *stem*), or on every book with `--all`. Nothing runs on the
whole `books/` folder by default, so a finished book is never reprocessed
because a new one was added. A book marked finished (`[book] final = true`
in its overrides file) is left alone even under `--all`, unless the run is
given `--unlock`. A book moved to `books/_skip` (an English translation
exists) is likewise left out unless the run is given `--with-skipped`. See
`docs/per-book-files.md`.

`scripts/setup.sh` is the first-run path (see Section II for the host
steps it checks). After that, `startup_docker.sh` / `run_full_pipeline.sh`
/ `shutdown_docker.sh` are all you need.

**Remote GPU:** on a GPU-less host, `bash scripts/setup.sh --remote`
instead, then fill `REMOTE_HOST` / `REMOTE_API_KEY` in `backend.env` and
stand up the GPU system (`docs/remote-gpu.md`). Day-to-day is the same —
with llama-swap on the GPU system, `run_full_pipeline.sh` works unchanged;
`monitor_gpu.sh` and the local server-log tips below don't apply (watch
the GPU system's console instead).

When it finishes, the two PDFs are in
`processed/smith_1875_fencing_translated/`.

`run_full_pipeline.sh` recreates the container, then runs steps 1→2→3→4 in
order, then prints a summary and waits for Enter. If step 1 fails it stops
before translating.

## III.2 — The four steps, run individually

The full-pipeline script is just these four `docker exec` calls with
framing. Run them one at a time when you're iterating.

```bash
docker compose up -d       # container must be up; comes up idle

docker exec fmt-translator python3 /app/1_ocr_and_extract_vlm.py <stem>
docker exec fmt-translator python3 /app/2_translate.py <stem>
docker exec fmt-translator python3 /app/3_english_only_pdf.py <stem>
docker exec fmt-translator python3 /app/4_side_by_side_pdf.py <stem>
```

Name one or more books, or `--all`. With no book named, a step prints its
usage and does nothing. (`PDF_ONLY=<stem>,<stem>`, the older form, still
works.) Within the named books, each step decides what still needs doing:

| Step | Acts on a book when… | To force a re-run |
|---|---|---|
| 1 — OCR | `processed/<stem>_translated/` does **not** exist yet | `rm -rf processed/<stem>_translated/` (loses everything), or see III.5 to re-parse without re-OCR |
| | …or its OCR run was interrupted: OCR saves after every page (`intermediate/raw_ocr.partial.json`), and re-running step 1 resumes after the last saved page, reading any failed pages again. The save is used only while the scan's page count and crop are unchanged, and is deleted once `raw_ocr.txt` is written | start over instead: `rm processed/<stem>_translated/intermediate/raw_ocr.partial.json` |
| 2 — translate | `intermediate/translation.txt` is missing (whole book); otherwise only the pages whose running text changed since they were translated (fingerprints in `intermediate/translated_from.json`; a table is left out of the fingerprint, as the table pass has its own record). The plate captions on the pages translated are translated again with them, except a caption whose English you set (`caption_en`) | whole book: `rm processed/<stem>_translated/intermediate/translation.txt`; chosen pages: `2_translate.py --pages <stem> 12,40-42` (III.5b) |
| | A whole-book run saves after every page (`intermediate/translation.partial.json`); if it crashes or is cancelled, re-running step 2 resumes after the last saved page, with the footnote state it had then. The save is used only while those pages' source text is unchanged, and is deleted when the book finishes | start over instead: `rm processed/<stem>_translated/intermediate/translation.partial.json` |
| 3 — English-only PDF | `intermediate/translation.txt` exists | just re-run it — it overwrites |
| 4 — side-by-side PDF | `intermediate/translation.txt` and `intermediate/<stem>_OCR.pdf` exist | just re-run it — it overwrites |

So the normal iteration loops are:

- **Tune the translation** — edit `pipeline/translation_prompt.txt` or
  the term rules in `pipeline/translation_prompt.txt`, `rm intermediate/translation.txt`, re-run steps
  2, 3, 4.
- **Tune a PDF's layout** — edit `pipeline/3_…` or `pipeline/4_…`, re-run
  just that step. `pipeline/` is mounted read-only into the container at
  `/app`, so your host edits are picked up immediately with no rebuild.
- **Tune the OCR prompt** — edit `pipeline/vlm_ocr_prompt.txt`, then see
  III.5 (you usually don't need to re-run the vision model).

## III.3 — Preparing a source PDF

- **Format:** a PDF, scanned or born-digital. Any page count. Spaces and
  punctuation in the filename are fine — the filename stem becomes the
  output folder name.
- **Quality:** clean flatbed / library scans work best. 300 DPI or better
  in the source. Colour or greyscale both fine. Phone photos of a book
  have not been tested and will probably align poorly in step 4.
- **Put it in `books/`.** That directory is mounted read-only into the
  container; the pipeline never writes there.

### Per-book overrides

Drop a sidecar file next to the PDF in `books/`, named with the same stem:

| File | Content | Effect |
|---|---|---|
| `<stem>.overrides.toml` | your review decisions | Page numbers, headers, header wording, book terms, caption fixes and fixes to the English, book-wide settings (`[book]`); re-applied on every run. See III.5b. |
| `<stem>.edits/` | whole pages of English edited by hand | Made by `pipeline/edit_page.py`; each replaces its page's English on every run. See III.5b. |
| `<stem>.meta.json` | title (short, English, full as printed) / author / first-published year / the scan's edition, publisher and year / rights / source / language | The cover page's bibliographic block; `language` also picks the translation prompt. Generate it from `books/library.md` with `scripts/make_book_meta.py`, then check it against the scan's title page. `year_first` is the year in the stem, so stems sort as a timeline. |
| `<stem>.crop` | `left,top,right,bottom` — fractions, e.g. `0.06,0.04,0.06,0.08` | Trims that fraction off each page image before OCR. Use it to cut a dark scanner-bed border or a gutter shadow that the vision model keeps transcribing as noise. |
| `<stem>.split` | `140: 0.512` (cut at that share of the width) or `66-95: whole`, one per line | Corrections for `pipeline/split_spreads.py`, which cuts a scan of two-page spreads (an open book photographed flat) into single pages before step 1. |
| `<stem>.rotate` | `cw` / `ccw` / `180` (every plate), or page lists: `cw: 35, 39, 55-229` and `ccw: 241` | Turns sideways-printed plates upright in both PDFs. Page lists are for books whose plates face different ways. See `docs/pdf-layout.md`. |

Every file and every setting, with real examples and what to rerun after
changing it: **`docs/per-book-files.md`**.

## III.4 — What lands in `processed/<stem>_translated/`

Only the two finished PDFs sit in the book's own folder root. Everything
else — the raw OCR, the parsed scaffold, the reconciled page numbers, the
translation, and the verbatim OCR-source PDF step 4 draws its left column
from — lives in an `intermediate/` subfolder, so the root stays clean.

| File | From step | What it is |
|---|---|---|
| `intermediate/<stem>_OCR.pdf` | 1 | Verbatim copy of the source, for step 4 to draw the left column from |
| `intermediate/raw_ocr.txt` | 1 | The vision model's untouched per-page responses. The recovery point — never deleted by any step |
| `intermediate/extracted.txt` | 1 | Canonical `PAGE_NUMBER / HEADER / BODY_TEXT` scaffold per page |
| `intermediate/page_numbers.txt` | 1 | One reconciled folio per line; `[n]` = inferred sheet ordinal, not a printed number |
| `intermediate/translation.txt` | 2 | English, one record per page (U+001E separator), aligned with `extracted.txt` |
| `intermediate/cut_off.json` | 2 | The pages whose English is a reply that ran out of room and stops early. The review report lists them until they are translated again in full or given a hand edit |
| `intermediate/term_checks.json` | 2 | The pages where a checked term rule was still broken after the retry; the review report lists them ("term") |
| `… — English Only (Portrait).pdf` | 3 | Reading copy |
| `… — Side by Side (Landscape).pdf` | 4 | Comparison copy |

Because the container runs as your user, these are owned by you. (On a
fresh checkout where `processed/` was created by an older root container,
run `sudo chown -R "$(id -u):$(id -g)" processed/` once —
`run_full_pipeline.sh` also does this automatically.)

## III.5 — Re-parsing OCR without re-running the vision model

`intermediate/raw_ocr.txt` holds the model's raw output. The page-number
reconciliation and the repetition-loop cleanup that produce
`intermediate/extracted.txt` and `intermediate/page_numbers.txt` run *on
that file*. If you improve that logic — or just want the latest cleanup
applied to a book OCR'd before it existed — rebuild the two derived files
without paying for OCR again:

```bash
docker exec fmt-translator python3 /app/reprocess_extracted.py <stem> [<stem> ...]
# or every book that has a raw_ocr.txt (finished books are skipped):
docker exec fmt-translator python3 /app/reprocess_extracted.py --all
```

It applies the overrides file's `[[ocr_fix]]` corrections on the way
(III.5b); `raw_ocr.txt` itself is never edited. Then re-run steps 2→4. This does **not** re-apply the OCR *prompt* —
changing `vlm_ocr_prompt.txt` genuinely needs the vision model, which
means `rm -rf` the book's folder and re-running step 1.

## III.5a — The review report: which pages to check

Every full run ends with a **review report** per book,
`processed/<stem>_translated/<stem> — Review Report.md`. It lists the pages
the pipeline itself has reason to doubt, by side-by-side **pdf page**
(plus scan page and printed page number), each with the reason. No model is
involved, so it runs in seconds, and you can rerun it any time:

```bash
docker exec fmt-translator python3 /app/quality_report.py <stem>   # or --all
```

Rebuild the PDFs first, since pdf page numbers are read from the built
side-by-side PDF. What it checks:

- **Translation:** pages step 2 flagged low-confidence or couldn't
  translate, paragraphs left in French, English much shorter than the French
  (something dropped), model chatter, a plate's "Planche N." label
  missing from the English, and a line left in Latin (or French in an
  Italian book) that rule 0 says to translate, with an "… in the original"
  note. A **Latin quotation** the model was asked for on its own is listed
  beside its original: the local model's Latin is weak, so compare the two.
  Also a page whose reply was **cut off** (it ran out of room and
  stops before the page does).
- **Term:** a term rule that step 2 checks after translation (a table
  entry set to `check = "retry"`, e.g. Italian *colpo* never "blow") was
  broken, and asking the model again with the rule named did not mend it.
  The first try's wording was kept. Fix the wording, or, if the book is
  right to differ, set its own rendering under `[terms]`. Under *About
  this book*, **first-use note**: a term that is translated with a note at
  its first use ("French: liement") is on three or more pages and the
  book has no such note. Add it at the first use, or leave it if the note
  was taken out on purpose.
- **Wording:** misspellings the model is known to make (THUST, THROUGHS) and
  renderings against the glossary ("THROWS" for *coup*, "romp" for *rompre*,
  "plank" for *planche*). This covers running heads too. In Italian books
  also: *tempo* counting movements as "time" ("on the first time"),
  *slancio* as anything but "drive", *col mancino* as "with the left hand",
  the blade's *taglio* as "the cut", and a translated word kept in Italian
  in italics (*affondo*, *puntata*, *elsa*).
- **Picture:** the detector boxed what may be a figure, but rated it too low
  for the English-only PDF to draw it. The entry gives the line that draws
  it, `add: <scan page> <box>`, for `books/<stem>.pictures`. If it is a
  stamp or a block of text, answer it "fine as is".
- **Page numbers:** a shown number that goes backwards or jumps further than
  the scans allow. Both pages involved are listed.
- **Terminology to settle:** a book-wide section, not per page. One French
  phrase rendered several ways across the book (e.g. *coups composés* as
  "blows" on some pages and "thrusts" on others). Choose one, put it under
  `[terms]` (III.5b), and retranslate the other pages with `--pages`.
  When the split is right (two different source words, e.g. Gomard's
  *coup* → thrust beside *botte* → finish), answer the entry "fine as is"
  on the review page; book-wide entries (this section and *About this
  book*) take that answer like page items and leave the report. Their
  text holds counts, so an entry whose count changes is a new item.
- **Consistency:** a short line (a heading, a lesson label) whose identical
  source text is translated two or more ways in the book: "I. TEMPO" as
  "I. TIME" and "I. TEMPO", a lesson numbered "forty-third" in one place and
  "thirty-third" in another, a garbled repeat. Pick one: a `[[fix]]`, or a
  code rule when it recurs.
- **Kept term:** a word left in the original, in italics, that is not one of
  the prompt's kept terms (Jacob-André *baleine*). Translate it, or add it to
  the kept terms. Glossary pages are skipped (their headwords are kept on
  purpose); a long list (old weapon names) comes as one book-wide entry.
- **Table:** table cells left in the original language; a cell where the
  same words repeat over and over (the OCR ran on); row numbers that break
  their run ("243, 214, 245"); and, for a table printed across two facing
  pages with its rows numbered on the left one, a right-hand page with more
  or fewer rows than the left. Read the table on the scan, then rebuild it
  with `table_from_scan.py` or write it in a page edit (III.5b).
- **False friend:** a source word rendered by its English look-alike that
  means something else («ignorer» → "ignore" for "not know», «sensible» →
  "sensible" for "perceptible", «actuellement» → "actually", «soggezione» →
  "subjection" for "awe", «arme blanche» → "white weapon" for "edged
  weapon").
- **Caption** (a note): a plate caption with a word found nowhere else in
  the book but one or two letters from a word the book uses often: an OCR
  misread of an engraved or sideways caption ("Segamento" for *Legamento*,
  "Pavata" for *Parata*). Check the scan, then `[pages.N] caption`. A misread
  that is itself a real word ("terra" for *terza*) isn't caught.
- **Negation:** a page whose source has two or more negations more than its
  English: a "not" lost (the sentence now says the opposite), or a passage
  left out.
- **Override:** your own `[[fix]]`, `[[table_fix]]` and `[[ocr_fix]]`
  decisions, checked against the text (an `[[ocr_fix]]` against the page's
  OCR: after a re-OCR read the page again, its `find` may be gone). A fix whose text is no longer on the page (the page
  was retranslated after you wrote it, or the find has a typo) is listed:
  your decision is not in the PDFs. Rewrite the fix for the new text, or
  remove it. A fix not yet in the text means `apply_overrides.py` hasn't
  run since you added it. A fix that a later fix on the same page undoes
  is a note: remove the pair, or the earlier one.
- **Source changed:** a page whose source text changed after it was
  translated (an `[[ocr_fix]]`, a re-read, a patched scan). The next step-2
  run would translate it again. If its English is right, keep it
  (`keep_english.py <stem> <scan>`, on the host); if not, translate it
  (`2_translate.py <stem> --pages <scan>`).
- **Marks left in the text:** a paragraph printed twice in a row that the
  source prints once; a translator's note (†N) with no mark in the text, or
  a mark with no note; a line opening with ", ", "; ", ": " or a stray
  ". " (a sentence not joined across the page break, or a mark the book
  doesn't print); "•" inside a line (guillemets read as bullets); the OCR's
  "(!)" or "(i)" for a note mark (1); a word still split at a line end
  ("supple- ness"). A line that is only "»" is a note: a ditto mark the
  book prints, or a stray.
- **Note:** one of the book's own notes that nothing in the text calls: the
  mark ("(1)", "¹", "*", "(a)") was lost in translation (the card says when
  the source text has it), or the OCR missed or misread it. The mark is also
  looked for in the page's tables, captions and other notes, and on the page
  before and after, where a sentence split by the page break takes its mark
  with it. A note still standing in the text; and a line filed as the rest
  of the last page's note when that page has none (text taken for a note).
  Check the scan: put the mark back with a `[[fix]]`, or, for a misread, an
  `[[ocr_fix]]`; answer "fine as is" if the book prints none.
- **Name:** a word one letter off the author's name in `meta.json`
  (author, title_full), or the same letters in odd case: "Mosiello" for
  Masiello, "JOLIVET" for Jollivet, "LeCuyer" for Lecuyer. Two letters off is
  a note. Accents don't count. Check the scan: the book may print it that way.
- **English-only PDF:** a figure number out of sequence ("Fig. 41" between
  10 and 12: a misread); a table with no English, which that PDF shows as
  the scan's untranslated table; and, as a note, a caption that is also a
  line of the text, which that PDF may print twice.
- **Notes:** things worth a glance but often fine. For example, a paragraph
  moved to the notes as a margin note, which is a heuristic and is sometimes wrong.

- **Title head:** a chapter or section title the OCR read as the page's
  running head, printed only there, among running heads of its kind. Step
  1 moves a title like this into the text by itself when it can tell
  (`docs/model-quirks.md` 1.21); this card is the case it can't. Answer
  "It is the page's title: put it in the text" or "It is a running head:
  leave it", after looking at the scan.
- **Layout:** a running head shown on a page that prints none (title page,
  plate, chapter opener), or one missing from a page that prints one. This
  comes from a page-layout detection model (`pipeline/_layout.py`, CPU only)
  that step 1 runs on every page into `intermediate/layout.json`. For a book
  OCR'd before it existed, run
  `docker exec fmt-translator python3 /app/layout_scan.py <stem>`
  (about 0.5 s per page). Pages where the detector and the OCR disagree are
  listed as notes.

Not covered yet: a title the OCR never transcribed (Gomard pdf 316), and
most meaning errors: a wrong word sense, an idiom taken literally, a garbled
OCR word translated as if real. These need a reading against the source;
the checks above catch the recurring ones only.

The review loop: read the report → look at those pages → record decisions
in the overrides file (III.5b) → `apply_overrides.py` and/or
`2_translate.py --pages` → rebuild the PDFs → rerun the report.

### The review page: deciding the report's items in a browser

For a page that shows every report item as a card, with its side-by-side
PDF page (the words it is about outlined in red; the English-only page too
where only that PDF is affected) and the page's English text:

```bash
docker exec fmt-translator python3 /app/review_page.py <stem>
```

Open `processed/<stem>_translated/<stem> — Review.html` (the pictures are in
the `— Review files` folder beside it; rebuild the PDFs first). Answer each
card:

- **Change the English**, with a find / replace on the page's English (copy
  the words from the page text shown on the card; the page warns when they
  don't match), or with a note saying what to change.
- **Leave it as it is**: the page's English stays, and the report stops
  listing it as a page to check.
- **Later**: undecided.

Press *Save .review file* and put `<stem>.review` in `books/`, replacing
the old one. Then, on the host, from the repository:

```bash
python3 pipeline/apply_review.py <stem>     # find / replace answers -> [[fix]]
```

That writes each new find / replace answer as a `[[fix]]` in the overrides
file, with a comment naming its card. A find that isn't on the page now is
skipped and listed. Then run `apply_overrides.py <stem>` in the container and
rebuild the PDFs. Your answers fill in the page the next time it is made, and
cards you haven't answered are marked New. Until `apply_review.py` has run,
the report lists each Fix answer not yet in the overrides file. A Fix with
only a note stays listed until the item itself is resolved.

Settled decisions -- answered *fine as is*, or fixed so the report no longer
lists the item -- are archived: they leave the report and the page's cards,
and the saved file keeps them in an archive section at its end. The report
reads that section, so a settled item stays closed. A finished book's report
and page are empty.

Using another review tool instead: `review_page.py` also writes the same
cards as `<stem> — Review cards.json`. Answers from such a tool come back as
a JSON list of `{"stem", "id", "answer", "find", "replace", "note", "scan",
"pdf", "kind", "issue"}` (`id` = the card's `id`, `answer` = `fix` / `fine` /
`later`):

```bash
python3 pipeline/apply_review.py --answers answers.json <stem>
```

merges them into `books/<stem>.review` (the same card's new answer wins;
the file's other cards stay), then writes the fixes as above.

### Margin notes

Printed margin (shoulder) notes are found by the layout detector, read by the
OCR model, and placed in the translation as a grey italic line with a side
bar, right before the paragraph (or sentence) they're printed beside. New
books get this in step 1. For a book OCR'd earlier:

```bash
docker exec fmt-translator python3 /app/layout_scan.py --margins <stem>
docker exec fmt-translator python3 /app/reprocess_extracted.py /data/processed/<stem>_translated
docker exec fmt-translator python3 /app/2_translate.py   # retranslates just the changed pages
```

### Running heads the OCR left out

On some pages the OCR's reply has no running-head field at all (on
LaMarche, more than half the pages), or says "none" or gives the page
number where the layout detector sees a head. The running head is then read
straight from the box the layout detector found at the top of the page —
the same way margin notes are read — and used as the OCR's own answer; the
book's usual spelling is kept, and a box holding only the page number or a
plate label is ignored. New books get this in step 1 (`intermediate/
heads.json`). For a book OCR'd earlier:

```bash
docker exec fmt-translator python3 /app/layout_scan.py --heads <stem>
docker exec fmt-translator python3 /app/reprocess_extracted.py /data/processed/<stem>_translated
```

then translate any new running-head wording (`2_translate.py --pages <stem>
N` for one page that carries it) and rebuild the PDFs.

### Patching a scan with pages from another copy

When a scan has a defect another digitised copy doesn't — a missing page, a
page scanned twice, a folded plate — `patch_scan.py` builds a corrected scan
and keeps the OCR and translation of every other page. A plan file
(`books/_alt/<stem>.patch.json`) lists the new scan page by page: a number is
a page of the original scan, `{"file": "_alt/x.pdf", "page": 1}` a page of
another PDF, `{"image": "_alt/plate.jpg"}` a picture. Its `note` goes on the
cover ("Changes to this scan: …"), since the scan is then no longer only the
digitisation it names. The untouched original is kept as
`books/_alt/<stem>_original.pdf`, and the book's data is backed up.

```bash
X="docker exec fmt-translator python3"
$X /app/patch_scan.py <stem> /data/books/_alt/<stem>.patch.json            # dry run
$X /app/patch_scan.py <stem> /data/books/_alt/<stem>.patch.json --apply    # stage scan, move data
# books/ is read-only in the container: run the printed host commands, which keep
# the original in books/_alt/ and move the staged scan (processed/_patch/) into books/
docker exec -e PDF_ONLY=<stem> fmt-translator python3 /app/1_ocr_and_extract_vlm.py  # reads the new pages only
$X /app/patch_scan.py <stem> x --finish                                     # re-parse; prints the pages to translate
$X /app/2_translate.py --pages <stem> <pages>                               # as printed
```

To change a plan that has already been applied (say, a better copy of the
plates turns up), first put the book's data back as it was: move
`processed/<stem>_translated/intermediate` aside and copy
`intermediate.before_patch-<time>` in its place — the plan's page numbers
refer to the original scan, so the data has to as well — then `--apply` the
new plan.

Then rebuild the PDFs and the review report as usual. Renumbering pages
shifts scan page numbers after the first change, so a book with an
overrides file needs its scan numbers updated (the dry run warns).

## III.5b — Recording your review decisions: the overrides file

When a review finds something the pipeline got wrong and can't fix
automatically — a misread page number, a header that shouldn't be there,
wording you want changed — record the decision in
`books/<stem>.overrides.toml`, **not** by editing files under
`processed/`. Those files are regenerated (III.5, step 2) and a hand edit
there is silently lost; the overrides file is re-applied on every run.

Pages are **scan pages**: the page number of the source scan PDF, starting
at 1. (The side-by-side PDF's numbering shifts when a page overflows onto a
continuation sheet, so it can't key a durable decision.)

```toml
[book]                           # book-wide settings
running_heads = false            # the book prints none: the line the layout detector
                                 # takes for one is the page number (rerun step 1 after)

[headers]                        # running head (French, as extracted) -> English
"DES COUPS SIMPLES." = "OF SIMPLE THRUSTS."

[terms]                          # book-specific glossary, added to the translation prompt
"contre-opposé" = "opposing counter"

[pages.314]                      # scan page 314
page_number = "298"              # folio to show ("" = none)
header = ""                      # French running head ("" = none)
head_is_title = true             # the "running head" is this page's chapter title: into the text
note = "free text"

[pages.346]                      # a plate whose engraved caption the OCR misread
caption = "Coup de tierce, 3e coup paré dans la même position en tierce."
caption_en = "..."               # optional: your own English (else step 2 translates it)
# figure = "inset"               # only if the OCR missed the figure entirely and it's a
                                 # small picture on a text page (default "plate")

[[fix]]                          # edit to the English, re-applied after every translation
scan = 314
prepend = "OF DISARMING."        # skipped if the page already starts with it
[[fix]]
scan = 153
find = "ON THE COUNTER-<i>RIPOSTE</i>"
replace = "OF THE COUNTER-<i>RIPOSTE</i>"

[[table_fix]]                    # the same, in a table drawn on that page (tables.json);
scan = 709                       # it also sets every other page that prints the same cell
find = "transport of <i>quarta</i>"
replace = "transport of <i>terza</i>"

[[ocr_fix]]                      # the OCR MISREAD the print: correct the source text
scan = 263                       # (applied before parsing; raw_ocr.txt is never edited)
find = "indietro"
replace = "indentro"
```

**Which kind of correction.** Decide first where the mistake was made:

- **The OCR misread the print** (the scan says *indentro*, the text says
  *indietro*): `[[ocr_fix]]`. The source becomes right, so the translation
  is made from the right words and the error cannot come back at the next
  retranslation. Rerun: `queue.py add reprocess <stem>` then
  `add tables <stem>` for a table, or `add book <stem>` for running text;
  run `scripts/dry_run.py <stem>` first to see that only your corrections
  change.
  If the English is already right (a `[[fix]]` corrected it before the
  misread was found), correct the source anyway but don't retranslate:
  after the reprocess, run on the host
  `python3 pipeline/keep_english.py <stem> <scan pages>`. It tells step 2
  that the page's English belongs to the corrected source, so no later run
  translates the page again and replaces English you have checked. Run it
  without page numbers to list the pages whose source changed since their
  translation; read each one first, and keep the English only where it is
  right for the corrected words. The source is then accurate for any later
  use (a retranslation with a better model, search) and the book is
  unchanged.
- **The source is right, the English is wrong:** `[[fix]]` for running
  text, `[[table_fix]]` for a table cell, `[terms]` for a term used
  throughout the book. Rerun: `apply_overrides.py`, then the PDFs.
- **The same mistake in many places, or in other books:** a pipeline rule
  (prompt, glossary, code), not a list of corrections.

Every rerun redoes only what the correction touched: a corrected table
cell is the only cell translated again (the rest of the page keeps its
English, your fixes included), and a page's running text is retranslated
only when its own text changed — a correction inside a table never
retranslates the page around it.

Apply it to a book's existing outputs (no model, seconds), then rebuild
the PDFs:

```bash
docker exec fmt-translator python3 /app/apply_overrides.py <stem>
docker exec fmt-translator python3 /app/4_side_by_side_pdf.py <stem>
```

Step 1, `reprocess_extracted.py` and step 2 apply the same file themselves.
A malformed file or a typo'd key stops the run with a message naming it,
rather than silently ignoring a decision. A `find` that no longer matches
(the page was retranslated since) is reported, not an error.

### Retranslating individual pages

Tables are translated in a pass of their own (a book's grids drawn in
English in both PDFs; without it they show a pointer to the scan). A new
translation runs it; for a book translated before it existed, or after a
source page with a table changed:

```bash
docker exec fmt-translator python3 /app/2_translate.py --tables <stem>
```

It translates only the pages whose tables changed, and on those only the
cells whose source text changed (every other cell keeps its English), so a
stopped run resumes; then rebuild the PDFs.

To redo a few pages without retranslating the book (a changed source page,
a bad translation, a new `[terms]` entry), name the scan pages:

```bash
docker exec fmt-translator python3 /app/2_translate.py --pages <stem> 12,40-42
```

or mark them in the overrides file and run without a list:

```toml
[pages.40]
retranslate = true
```
```bash
docker exec fmt-translator python3 /app/2_translate.py --pages <stem>
```

**Pages the review report flags.** After fixing a mistake at its source (a
prompt rule, a `[terms]` entry), retranslate just the pages the report
flags for it:

```bash
docker exec fmt-translator python3 /app/2_translate.py --flagged <stem> risposta --list   # which pages
docker exec fmt-translator python3 /app/2_translate.py --flagged <stem> risposta          # retranslate them
```

`<words>` is matched against the report's check text ("'answer' against the
glossary (risposta → riposte)"), or `kind:<kind>` takes every check of that
kind (`kind:split`). The queue has the same job: `queue.py add flagged …`.

Marked pages are done once per version of their source text
(`intermediate/retranslated.json` keeps a fingerprint), so the flag can stay
in the file: rerunning costs nothing until that page's extracted text
changes. Only the named pages change. Footnote first-use is worked out from
the rest of the book, and the header/title harmonization and your overrides
are re-applied afterwards. Rebuild the PDFs as above. GPU cost is about 10–30
seconds per page.

### Looking at one page

To see why a page is flagged, look at what the pipeline had for it, not at a
similar page from another book:

```bash
docker exec fmt-translator python3 /app/show_page.py <stem> <scan page>
```

prints the OCR's raw reply, what step 1 made of it (page number, running
head, text), the English, the page's figures and captions (and what the
caption reading found), the layout detector's boxes, the review report's
items and your decisions for that page, and writes two pictures to
`processed/_audit/show/`: the scan page and the side-by-side sheet as built.

## III.5c — Manual corrections: which tool for which problem

The pipeline handles most of a book on its own, but some books need a
human decision here and there: an engraved caption the OCR can't read, a
page missing from the scan, a heading worded differently. Every such
correction is **a small file in `books/`, next to the scan** — never an edit
of the files under `processed/`, which are regenerated and would silently
lose it. The pipeline re-applies these files on every run, so a correction
is made once and survives retranslation and rebuilding.

Pages are always **scan pages**: the page number your PDF viewer shows for
the source scan in `books/`, counting from 1 — not the number printed on the
page, and not the side-by-side PDF's page (a long page can spill onto a
second sheet there). The review report lists pages as scan pages.

| The problem | The fix | Where it's described |
|---|---|---|
| A word or sentence in the English is wrong | `[[fix]]` find/replace in `<stem>.overrides.toml` | III.5b |
| A table cell's English is wrong | `[[table_fix]]` find/replace in `<stem>.overrides.toml` | III.5b |
| A section break is missing, or drawn wrong: stars where the book prints a mark, space where it leaves only space, a short rule where it prints one | a `[[fix]]` putting `[[DIVIDER]]` (stars), `[[BREAK]]` (space) or `[[RULE]]` (a short rule) on its own line between the two paragraphs | III.5b; `docs/pdf-layout.md` |
| One line is aligned wrong on one page (indented / flush right / centred where the book does otherwise) | a `[[fix]]` putting `\u0003`, `\u0006` or `\u0007` at the line's start | III.5b; `docs/per-book-files.md` |
| The book centres its chapter summaries in small type | `[book] chapter_summaries = "centred"` | `docs/per-book-files.md` |
| A list or table the book prints in columns without rules comes out as lines | a `[[fix]]` replacing the lines with `<table data-plain="1"><tr><td>…</td>…</tr>…</table>` on its own line (a list that closes the page: `[pages.N] columns`) | III.5b |
| A paragraph or page needs rewriting, or a line is missing | `python3 pipeline/edit_page.py <stem> N` (on the host), edit `books/<stem>.edits/scan-NNNN.txt` | below |
| A book is finished and must not change by accident | `[book] final = true` | III.1 |
| A heading / running head is translated badly | `[headers]` in the overrides file | III.5b |
| A term should always be rendered a certain way in this book | `[terms]` in the overrides file (then retranslate the pages that use it) | III.5b |
| A page number is misread, or shown where none is printed | `[pages.N] page_number = "…"` | III.5b |
| A running head is wrong, or shouldn't be there | `[pages.N] header = "…"` | III.5b |
| A chapter or section title is missing from a page's text: the OCR read it as the running head (a "title head" card) | `[pages.N] head_is_title = true` (the card's "It is the page's title" answer writes it), then `reprocess_extracted.py`, `2_translate.py`, the PDFs | III.5b |
| The report says "probably the page number" under *About this book* (the book prints no running heads) | `[book] running_heads = false`, then `reprocess_extracted.py` | III.5b |
| A plate caption is misread (engraved script, damage) | `[pages.N] caption = "…"` (the printed text, corrected), optionally `caption_en` | III.5b |
| A page's translation is poor and should be redone | `2_translate.py --pages <stem> N` or `[pages.N] retranslate = true` | III.5b |
| Plates are printed sideways | `<stem>.rotate` | III.3 |
| A dark border or gutter shadow gets transcribed as text | `<stem>.crop` | III.3 |
| A page is missing, scanned twice, or a plate is folded/cut in this copy | patch the scan with pages from another digitised copy: `patch_scan.py` | III.5a, "Patching a scan" |

**What each correction needs rerun.** Every correction is read by the step
it affects, and that step re-applies it on every run — so order doesn't
matter, and a later rerun never undoes one. What differs is how much has to
run again before you see it:

| Correction | Read by | To see it | GPU? |
|---|---|---|---|
| `[headers]`, `[[fix]]`, `[[table_fix]]`, `caption_en`, page edits (`<stem>.edits/`) | end of step 2 (`--tables` too); `apply_overrides.py` | `apply_overrides.py`, rebuild PDFs | no |
| `[book] running_heads` | step 1 / `reprocess_extracted.py` | `reprocess_extracted.py`, `2_translate.py <stem>` (changed pages only), rebuild PDFs | yes, changed pages |
| `<stem>.rotate` | steps 3 and 4 | rebuild PDFs | no |
| `source_changes` in `<stem>.meta.json` (cover note) | steps 3 and 4 | rebuild PDFs | no |
| `[pages.N]` `page_number`, `header` | step 1 / `reprocess_extracted.py` (after the automatic logic, so the decision wins) | `apply_overrides.py`, rebuild PDFs | no |
| `[pages.N] caption` | step 1 / `reprocess_extracted.py`, and step 2 (translates it) | `apply_overrides.py`, `2_translate.py --pages <stem> N` (not needed when `caption_en` is set too), rebuild PDFs | yes, seconds (no, with `caption_en`) |
| `[terms]`, `[pages.N] retranslate` | step 2 | `2_translate.py --pages <stem> <pages>`, rebuild PDFs | yes, ~10–30 s per page |
| `<stem>.crop` | step 1 (trims the image before OCR) | a full rerun: remove `processed/<stem>_translated/` (III.2), then steps 1–4 — so set it before a book's first run | yes, whole book |
| patched scan (`patch_scan.py`) | step 1 (new pages only) | the `patch_scan.py` sequence | yes, new pages only |

The review report doesn't read corrections directly; it checks the output
they produced, so rerun it last.

After editing the overrides file:

```bash
X="docker exec fmt-translator python3"
$X /app/apply_overrides.py <stem>                   # writes the decisions in (no model, seconds)
$X /app/2_translate.py --pages <stem> <pages>       # only if English is needed: [terms], retranslate, a new caption
$X /app/3_english_only_pdf.py <stem>
$X /app/4_side_by_side_pdf.py <stem>
$X /app/quality_report.py <stem>                    # confirm the page no longer shows up
```

`apply_overrides.py` says which pages still need a translation (a new
caption without `caption_en`, for example). A typo'd key or malformed file
stops the run with a message naming it; a `[[fix]]` whose text no longer
matches (the page was retranslated since) is reported so you can update it.

### Editing a page by hand

When a book is down to its last few errors, fixing them by hand can beat
another rerun. A `[[fix]]` suits a word or a sentence; for a paragraph, a
whole page, or a line the OCR dropped, edit the page:

```bash
python3 pipeline/edit_page.py <stem> 91        # on the host: books/ is read-only in the container
# edit books/<stem>.edits/scan-0091.txt below its --- line, save, then:
$X /app/apply_overrides.py <stem>
$X /app/3_english_only_pdf.py <stem>
$X /app/4_side_by_side_pdf.py <stem>
```

The file shows the page's original text for reference above the `---`
line. The edit replaces the machine English on every later run. If the
page's source text changes afterwards, the review report lists the edit
as possibly out of date. Delete the file to go back to the machine
translation. The cover counts every page a person changed (`[[fix]]` and
page edits): *"Corrected by hand on 14 pages."* Set `"edited_by"` in
`<stem>.meta.json` to be named there.

**Keep corrections few.** If the same kind of mistake shows up on many
pages or in several books, it's a pipeline rule to improve, not a list of
corrections to maintain — report it (with scan page numbers) rather than
adding dozens of `[[fix]]` entries. The corrections file is for what is
genuinely particular to one book: its engraved captions, its print damage,
its one odd heading.

## III.5d — Reviewing a book, start to finish

1. **Report and checklist.** After the book's run, its review report is in
   `processed/<stem>_translated/<stem> — Review Report.md`. For a checklist to
   tick off and write your own findings in:
   `docker exec fmt-translator python3 /app/review_sheet.py <stem>` (paste it
   where you keep your notes).
2. **Book-wide settings first.** If the report's *About this book* says the
   running head is probably the page number, check two pages and set
   `[book] running_heads = false` (`docs/per-book-files.md`), then queue
   `reprocess <stem>` and `book <stem>` (the changed pages are retranslated).
   **A book printed before 1800** (the report says so under its title) gets
   the early reading guide by itself (`[book] reading`,
   `docs/per-book-files.md`). Its OCR also reads the long s as f:
   `docker exec fmt-translator python3 /app/long_s_check.py <stem>` lists the
   words («femelle» for «semelle», «eft» for «est») with the `[[ocr_fix]]`
   lines to add once the scan confirms them; then `scripts/dry_run.py <stem>`,
   queue `reprocess <stem>` and retranslate the pages it changed. When you
   read a sample (step 6), take pages from every kind of section the book
   has (fencing, drill, other weapons): a word one section uses its own way
   is cheaper to settle before a full run than after.
3. **Terms.** A word the book uses in its own sense, or that came out wrong
   throughout: `[terms]` in the overrides file, then `flagged <stem> <word>`
   or `pages <stem> …` in the queue. A rendering the model keeps writing
   against that decision: a `[[term_check]]` for it (`docs/per-book-files.md`).
4. **Page by page.** For each check: `show_page.py <stem> <scan>`, then the
   fix from III.5c — an override (page number, running head, caption), a
   `[[fix]]`, or a hand edit (`edit_page.py`). For captions,
   `review_sheet.py <stem> --captions` prints the entries to fill in.
5. **Decorations.** The English-only PDF draws the scan's uncaptioned
   pictures too: ornaments, tailpieces, but also library stamps and labels.
   `docker exec fmt-translator python3 /app/decoration_sheet.py <stem>` writes
   `processed/<stem>_translated/<stem> — Decoration Review.html` (after step
   3 has run). Open it in a browser — it works offline — and mark each
   picture Keep or Drop; pictures you haven't decided on before are marked
   New. Then *Save .pictures file* (or copy the text it shows) into
   `books/<stem>.pictures` and rebuild the English-only PDF. A real figure
   the PDF draws wrongly can be dropped the same way, e.g. a table already
   translated as text (see `docs/per-book-files.md`).
6. **Read.** About 15 pages spread through the book, side by side, plus front
   matter and plates. What you find goes in your checklist; a problem on many
   pages or in several books is a pipeline issue to report, not a list of fixes.
7. **Apply and rebuild:** `apply_overrides.py <stem>`, then queue `pdfs <stem>`
   (or run steps 3 and 4). Check the report again: decided pages drop off.
8. **Finish:** `[book] final = true` in the overrides file (nothing changes the
   book by accident after this), then `python3 scripts/release.py <stem>` for
   the files to share.

## III.6 — Processing several books: the work queue

For more than one book, or for fixes while books run, use the queue. It runs
unattended, one job after another, and can be paused, stopped, reordered and
added to while it runs:

```bash
scripts/queue.py add book smith_1875_fencing jones_1880_sabre   # whole books, in this order
scripts/queue.py add flagged smith_1875_fencing risposta --front # an urgent fix goes first
scripts/queue.py start                                           # runs in the background
scripts/queue.py list                                            # running / queued / last finished
scripts/progress.sh                                              # the page-by-page view (III.7)
scripts/queue.py pause      # stop after the current job
scripts/queue.py stop       # stop now -- the job stays first and resumes on the next start
scripts/queue.py move 3 1   # reorder;  scripts/queue.py remove 2
scripts/queue.py hold "model test"   # something else needs the GPU: start refuses ...
scripts/queue.py release             # ... until released (stop the queue as well)
```

| Job | What it does |
|---|---|
| `book <stem>` | OCR a new book (step 1) -- or re-derive the text of one already read, with the current code -- then the caption reading, a second read of the page numbers step 1 couldn't confirm (`read_folios.py`, shown only where it names exactly the expected number), translation (only pages new or whose text changed), a second try for pages that failed, PDFs and the review report |
| `pages <stem> 12,40-42` | retranslate those scan pages, then PDFs + report |
| `flagged <stem> <words>` | retranslate the pages the review report flags for `<words>` (or `kind:split`), then PDFs + report (III.5b) |
| `pdfs <stem>` | rebuild the PDFs and the report |
| `captions <stem>` | the caption reading, then the report |
| `reprocess <stem>` | re-derive step 1's text (no GPU), then the report |

The queue is the file `processed/_status/queue.txt` (one job per line, top
first; you can edit it by hand). Finished jobs are listed in
`queue_done.txt`, the steps' output is in `queue.log`. PDFs are built only
from committed code (the cover records the revision): with uncommitted
changes under `pipeline/`, a job's PDFs are skipped and logged -- commit, then
queue `pdfs <stem>`. A book marked finished is refused (its job is logged as
failed). In remote mode the queue waits for the GPU system to answer before
each GPU step; step 2 also waits out an outage mid-page.

`scripts/run_full_pipeline.sh <stem> …` still runs steps 1→4 once, in the
foreground, for a quick single run.

## III.7 — Long runs: watching progress

A 350-page book is several hours. Steps 1 and 2 record their progress
after every page in `processed/_status/progress.json`: the book, the step,
pages done and left, the speed over the run so far (time spent waiting
for the GPU server left out, skipped table and blank pages averaged in) and
an estimated finish time.

```bash
scripts/progress.sh              # live view, refreshed every 5 s (Ctrl-C to quit)
scripts/progress.sh --once       # once, e.g. over ssh
scripts/progress.sh --every 15   # a slower refresh
scripts/progress.sh --history    # the speed of past runs, per book and step
```

Below the run, the view shows the inference backend, following
`BACKEND_MODE` in `backend.env`:

- **local:** whether the OCR (`:11435`) and translation (`:11434`) servers
  are loaded, and the GPU's busy %, VRAM, temperature and power, read from
  the amdgpu kernel files (no ROCm needed on the host).
- **remote:** whether the GPU system answers, and which model its
  llama-swap has loaded, with how many layers are on its GPU. Seeing the
  model needs `REMOTE_API_KEY` when llama-swap has one.

Every check is read-only. The view never sends a model request, so it
can't load a model or reset llama-swap's idle timer. It needs only
`python3` on the host.

Times are shown in your own time zone when `DISPLAY_TZ` is set in
`backend.env` (e.g. `DISPLAY_TZ=America/New_York`, `DISPLAY_TZ_LABEL=Eastern`
→ "14:39 Eastern (18:39 UTC)"); without it, in UTC, like the logs.

The view says **STALLED?** when a "running" step hasn't finished a page
in 15 minutes: the process may have died without saying so. Each finished
step adds a line to `processed/_status/history.jsonl` (pages, minutes,
seconds per page, model), the measured basis for estimating the next run.
The same file can feed a dashboard: the homelab's Homepage tile reads it
(see the homelab repo).

Both steps also print per-page progress to the `docker exec` stdout. In
separate terminals:

```bash
# live GPU: util should spike 50-90%, SCLK 1500-2500 MHz, VRAM 60-80%
scripts/monitor_gpu.sh

# the running server's own log
docker exec fmt-translator tail -f /tmp/vlm_server.log
docker exec fmt-translator tail -f /tmp/translation_server.log
```

Step 2 prints a running count of pages, marks footnoted pages with
`(N fn)`, and flags anything it had to keep as low-confidence.

## III.8 — Helper scripts

All in `scripts/`, run from anywhere.

| Script | Purpose |
|---|---|
| `run_full_pipeline.sh <stem> …` | Recreate container, run 1→2→3→4 and the review report on the named books (`--all` for every book), print summary. The normal entry point. |
| `queue.py` | The work queue: `add` books and fixes, `start`, `pause`, `stop`, `list`, `move`, `remove` (III.6). |
| `dry_run.py <stem> … / --all` | Before reprocessing for real after a change to step 1's code: what re-deriving would change in each book (pages, page numbers, running heads, words) — no GPU, books untouched. See `docs/evaluation-and-tuning.md`. |
| `release.py <stem>` | Copy a finished book's PDFs to `release/` under readable names (`Florio-1844-The-Science-of-Fencing-Explained-English.pdf`); `--dry-run` to preview. See `docs/per-book-files.md`. |
| `progress.sh` | Live view of the running step (book, pages done/left, speed, ETA) and of the local GPU or remote GPU system (III.7). |
| `startup_docker.sh` | `systemctl start docker` + `docker compose up -d`. Start-of-session. |
| `shutdown_docker.sh` | Stop the container and the Docker service — frees all VRAM/RAM for other use (e.g. gaming). Keeps images, volumes, data. |
| `monitor_gpu.sh` | `watch`-based live GPU + container-resource display. Ctrl-C to stop. |
| `check_gpu_usage.sh` | One-shot: container up? GPU visible? server healthy? single test inference. Run after setup or a rebuild. |
| `benchmark_backends.sh` | Runs `llama-bench` for each compiled backend against both models. Use when deciding vulkan vs rocm7. |
| `clean_rebuild.sh` | Stop, remove *this project's* image, clear build cache, rebuild, restart. Models are untouched (they live in `~/llm_models`). ~15-20 min. Use after a Dockerfile change. |
| `compact_docker_storage.sh` | Remove dangling images and unused build cache. Monthly housekeeping. Frees 2-10 GB. |
| `full_cleanup.sh` | Nuclear: every container, image, volume, and the overlay2 tree. Requires typing `YES`. Keeps `~/llm_models`, `books/`, `processed/`. Rebuild is ~20 min afterward (no model re-download). |

| `test_translation.sh` | Local mode only: start the translation server by hand and send one test request. For diagnosing a server that won't start. |

## III.9 — Switching inference backend

Edit `backend.env`, then `docker compose up -d` (recreate, **no rebuild**):

```bash
BACKEND_MODE=local
LLAMA_BACKEND=rocm7        # or: vulkan (default)
```

`vulkan` and `rocm7` are both compiled into the image, so the switch is
~10 seconds. `rocm714` is wired but not built and fails fast if selected
(`docker/ROCM714_NOTES.md`).

For `BACKEND_MODE=remote` (inference on another GPU system on your LAN), see
`docs/remote-gpu.md`. Set `REMOTE_HOST` / `REMOTE_PORT` / `REMOTE_API_KEY`
(and `VLM_MODEL_NAME` / `TRANSLATION_MODEL_NAME`) in `backend.env`. If the
GPU system runs **llama-swap**, it swaps the vision and text models
automatically by request name — nothing manual between steps, and
`run_full_pipeline.sh` works. With a bare `llama-server` on that system you
restart it with the other model between step 1 and step 2 (run the steps
individually). A GPU-less pipeline host is prepared by
`scripts/setup.sh --remote`.

## III.10 — Troubleshooting

### The vision server won't start / step 1 exits immediately

```bash
docker exec fmt-translator tail -50 /tmp/vlm_server.log
```

- **`libllama-server-impl.so: cannot open shared object file`** — a
  `docker exec` shell that starts a server without the backend lib dir on
  `LD_LIBRARY_PATH`. The pipeline scripts handle this themselves; if you
  see it, you're launching `llama-server` by hand — prepend
  `LD_LIBRARY_PATH=/usr/local/lib/llama-<vulkan|rocm|rocm714>`.
- **Model file not found** — check `~/llm_models` on the host is mounted
  and holds `allenai_olmOCR-2-7B-1025-Q6_K.gguf` +
  `mmproj-allenai_olmOCR-2-7B-1025-f16.gguf`. In `local` mode the
  entrypoint downloads missing models on `up`; watch
  `docker logs fmt-translator`.
- **RADV / device-lost on load** — transient. The wait loop now notices a
  dead server and reports it instead of hanging; re-run the step. If it
  repeats, try `LLAMA_BACKEND=rocm7` (III.9).

### `[VLM Error: …]` on some pages in `extracted.txt`

```bash
grep -n "VLM Error" processed/<stem>_translated/intermediate/extracted.txt
```

Step 1 already retries a failed page up to 3 times, restarting the server
and dropping to a smaller image on the last try. Pages that still fail are
genuinely hard (enormous resolution, mangled scan). Options: add a
`.crop` to trim a noisy border, or accept it — step 2 will carry the error
line through as `[translation unavailable — original text follows]` and
the page count stays correct.

### A page reads `[low-confidence translation — review]` or `[translation unavailable …]`

Step 2 never drops a page. These markers mean 3 attempts failed the
wrong-script / too-much-non-English / too-short checks. Usually the OCR
for that page is garbled — look at the same page in
`intermediate/extracted.txt`. If OCR is clean and it's a translation
miss, adjust `translation_prompt.txt`, `rm intermediate/translation.txt`,
re-run step 2.

A fourth cause is logged as `cut off (out of room)`: the prompt, the page
and the reply together were larger than the model's window, so the reply
stops before the page does. Step 2 avoids it by sending a shorter prompt
for a long page; where it still happens, the page is also recorded in
`intermediate/cut_off.json` and the review report keeps listing it ("cut
off") even if the banner is removed, until the page is translated again
in full or completed with `edit_page.py`. Do not complete such a page by
editing `translation.txt` directly: the next run of that page overwrites
it, and nothing records that the text was replaced.

### A page reads `[Empty page]`

Expected for a blank leaf, a section-break page, or a page whose OCR body
was just a stray mark or a bare page number — step 2 detects near-blank
input and doesn't call the model (which would otherwise reply *"Please
provide the text you would like to translate"* and leak that into the
output). If you see `[Empty page]` where there was real text, the OCR for
that page failed — check `intermediate/extracted.txt`, and re-OCR with a
`.crop` if a scanner border is the cause.

The full catalogue of model failure modes and why each guard exists:
[`docs/model-quirks.md`](../docs/model-quirks.md).

### One page in the output is split in two / pages misalign after some point

The old `\n---\n` page separator was content-fragile — a stray Markdown
`---` from the translation model once split one page into two, shifting
every later page against its source. Pages are now separated by U+001E, a
control character no model output contains (`pipeline/_pageio.py`), so
this can't recur in new files; old `---` files are still read. If pages
misalign anyway, compare the page counts of `extracted.txt` and
`translation.txt` (step 2 refuses a partial retranslation when they
differ) and re-run step 2 for that book.

### Translation step never starts / server timeout

```bash
docker exec fmt-translator pkill -f llama-server
docker compose restart && sleep 20
docker exec fmt-translator python3 /app/2_translate.py <stem>
```

Step 2 resumes — it skips books whose `intermediate/translation.txt` is
already current, and a book interrupted mid-run continues after its last
saved page (`intermediate/translation.partial.json`; see the step table
at the top of this section).

### Container won't start

- **`Unable to find group render` / GPU device errors** — the
  `RENDER_GID` / `VIDEO_GID` in `.env` don't match this host. Re-run the
  Section II group-check (`getent group render video`) and fix `.env`.
- **`permission denied … docker daemon`** — `sudo usermod -aG docker
  $USER`, then log out and back in.
- **Crash loop right after `up`** — the container is *meant* to crash
  visibly rather than restart (`restart: "no"`). Read
  `docker logs fmt-translator`; don't add a restart policy
  to paper over it.

### Processing hangs mid-book

```bash
df -h                                          # need ≥10 GB free
docker ps                                      # container still up?
docker logs fmt-translator | tail -50
docker compose restart && sleep 20
# then re-run the step it stopped on
```

Steps 1 and 2 save after every page and resume from the last saved page
(`raw_ocr.partial.json` / `translation.partial.json` in
`intermediate/`); step 1 also reads pages that failed again. Steps 3 and
4 just rebuild their PDF from the start (a few minutes).

### Remote mode (`BACKEND_MODE=remote`)

```bash
docker exec -w /app fmt-translator \
  python3 -c "import backend_config as b; print(b.describe())"
```

- **`local -> …`** instead of `remote -> …` — `backend.env` didn't take.
  It must have `BACKEND_MODE=remote`; then `docker compose up -d` to
  recreate the container (env changes need a recreate, not `restart`).
- **`(auth: NO KEY)`** — `REMOTE_API_KEY` is empty in `backend.env`.
- **Step exits "server not reachable"** — the GPU system's `llama-server` /
  llama-swap isn't up, the firewall isn't open to this host, or
  `REMOTE_HOST` is stale. Test: `curl -sS http://$REMOTE_HOST:$REMOTE_PORT/v1/models`.
- **`404` / "model not found" from the remote** — the `"model"` the
  pipeline sends doesn't match a llama-swap key. Set `VLM_MODEL_NAME` /
  `TRANSLATION_MODEL_NAME` in `backend.env` to the llama-swap map keys.
- **`401`** — `REMOTE_API_KEY` here ≠ the server's `--api-key` (watch for
  a trailing newline).
- **OCR (step 1) fails, translate (step 2) is fine** — the remote is
  missing the `mmproj` projector, or (rarely) its `llama-server` build
  chokes on the base64 image upload. Confirm with a `_sample.pdf` first.
- There is **no local server log** in remote mode — watch the
  `llama-server` / llama-swap console on the GPU system.

## III.11 — Ending a session

```bash
scripts/shutdown_docker.sh
```

Stops the container and Docker, releasing all VRAM and RAM. Images,
models, `books/`, and `processed/` are all preserved. Restart later with
`scripts/startup_docker.sh`.

## III.12 — Housekeeping

- Each book costs roughly 2–3× its source PDF size in `processed/`.
  Archive finished books elsewhere and delete the folder.
- Run `scripts/compact_docker_storage.sh` monthly, or after a failed
  build.
- Models live in `~/llm_models` (host), not in the image — a rebuild or
  even `full_cleanup.sh` never re-downloads them.
- Keep an untouched copy of every source PDF outside `books/` — the
  pipeline treats `books/` as disposable input.
- **Who can reach the model servers.** In local mode the container's two
  model servers (ports 11434 and 11435) take no password, so they answer
  on this system only. To use them from another system on a network you
  trust, set `LLAMA_BIND=0.0.0.0` in `.env` and run `docker compose up -d`.
  Other containers on `ai-net` reach them by the container's name either
  way.
- **What a rebuild of the image changes.** The Python packages the
  pipeline reads and draws PDFs with are fixed to set versions in
  `docker/Dockerfile`, so a rebuild gives the same ones. llama.cpp, the
  program that runs the models, is **not** fixed: a rebuild compiles
  whatever its newest version is that day. That is deliberate. In remote
  mode the image's copy is not used at all (the GPU system runs its own,
  and that is the version that decides how a book is translated:
  `docs/remote-gpu.md`), and a newer version is how new features arrive.
  In local mode a rebuild can therefore change how the models run. After
  one, see which version the image holds:
  `docker exec -e LD_LIBRARY_PATH=/usr/local/lib/llama-vulkan fmt-translator llama-server-vulkan --version`,
  and translate a few pages you know before a whole book. To stay on a
  version that works, add a `git checkout <commit>` after the `git clone`
  line in the Dockerfile.
