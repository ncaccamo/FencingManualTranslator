# FencingManualTranslator

Turns a scanned historical fencing manual into an English study edition:
the original page on the left, the translation on the right, page
for page. Everything runs on local hardware, and no text is sent to a
cloud service.

This project is built for reading and research. It grew out of finding
public-domain fencing manuals with no English translation available.

## More than a prompt

Hand a scanned manual to a language model with "translate this to English"
and the result reads well and is wrong in ways that are hard to see: a
parry named for the wrong line, a dropped "not", a technical term given
three different English names, footnotes run into the text, plates and page
numbers gone. This project is the system built around the models to prevent
that, or to catch it:

- **A researched fencing vocabulary.** Over 400 glossary entries for French
  and Italian record how each term is handled: translated, translated with a
  footnote, or kept in the original.
- **Terminology rules for each book.** Authors disagree about what words
  mean, so each book can have its own glossary. It overrides the general
  one, and the translation can be checked against it.
- **Code that checks the model.** A page that loses a negation, swaps one
  line of engagement for another, breaks a checked term rule or is left
  partly in the original language is translated again. What still looks
  doubtful is listed for a person to review.
- **Over 390 regression tests.** Nearly all come from a fault found in a real
  book, so a fix for one book cannot silently undo another.
- **Failures studied, not just patched.** Dozens of OCR and translation
  problems are [documented](docs/model-quirks.md) with their causes and fixes.
- **A layout engine for old books.** It rebuilds running heads, page numbers,
  margin notes, footnotes, tables, lesson dialogues and engraved plates.

The models supply the reading and the first draft. The vocabulary, the
rules, the checks and the page design come from many rounds of human review
against the original pages.

The output is not intended to replace translations by professional
scholars. It fills gaps in the study of historical fencing manuals that
have not yet received a translator's attention.

## What it produces

- **Side by Side (Landscape) PDF**: scan on the left, translation on the
  right. Running heads, chapter titles, page numbers, the author's
  footnotes and margin notes, and plate captions are carried over.
- **English Only (Portrait) PDF**: a flowing reading copy with figures
  inline; the book's page numbers in the margin, so a passage can be
  cited and found in the original.
- **A cover page** naming the models used and the pipeline revision and
  date behind the translation.
- **A review report** listing the pages worth checking, and why.

Sample pages and short PDF excerpts from two translated books are in
[samples/](samples/README.md).

Pages the model struggled with are marked in the output
(`[low-confidence translation — review]`), and `†` footnotes give the
original wording of terms whose English is only an approximation.

## How it works

The models read the page and draft the translation; the pipeline around
them does the rest.

- **Layout first.** A layout detector locates text, figures, tables and
  margin notes before the vision model reads each page.
- **Book structure rebuilt.** Page numbers are reconciled across the book,
  running heads cross-checked, hyphenation across page breaks rejoined,
  scan-library stamps removed, footnotes and margin notes kept in place.
- **A term glossary per language.** Each source language has its own
  glossary, since each fencing tradition has its own vocabulary; a new
  language starts by building one. Every term is translated, translated
  with the original in a footnote, or kept in italics as English fencing
  literature keeps it. Tests keep the glossary and the model's instructions
  in agreement.
- **Per-book rules.** Where an author uses a word his own way, the book's
  settings file says so. In smallsword manuals, for instance, *épée* is
  translated as "sword"; in 19th-century ones the word is kept.
- **A reading guide for early books.** Books printed before 1800 get notes on
  the constructions of the period that the model misreads.
- **Checks after the model.** Code enforces the term policy, repairs known
  model errors, and retries a page that fails. A review report then gives
  each remaining doubt by page, with the reason.
- **Measured.** Output is scored against published human translations, and
  the OCR and translation models were chosen by comparative tests ([evaluation](docs/evaluation-and-tuning.md)).
- **Review loop.** An offline review page shows each doubtful passage for a
  decision. Decisions go in a per-book file that every later run re-applies,
  and only pages whose source text changed are retranslated.

![Pipeline overview](docs/img/pipeline.drawio.svg)

Four steps, each a script in `pipeline/`:

| Step | Does |
|---|---|
| 1 | Page layout, OCR and structure: scan → text with page numbers, heads, figures |
| 2 | Translation, term policy and checks → English |
| 3 | English Only PDF |
| 4 | Side by Side PDF |

Every intermediate file is kept, so any step can be rerun without
redoing the earlier ones. Step by step, with the files each step reads
and writes: [detailed pipeline diagram](docs/img/pipeline-detail.drawio.svg).

## Architecture: local models on a consumer GPU

- **Models.** Two open-weight models, both run through
  [llama.cpp](https://github.com/ggml-org/llama.cpp): olmOCR-2-7B (a
  vision model trained for document OCR) reads the pages, and
  Qwen3.8-27B translates. They take turns on the GPU; the pipeline starts
  and stops each server as it needs it. The layout detector (Docling's
  RT-DETR) runs on the CPU.
- **Hardware.** Developed on a 16 GB AMD RX 9070 XT (RDNA4). The 27B
  translation model does not fit in 16 GB, so it is split between GPU
  and CPU. A 350-page book takes about an hour to read and four to five
  hours to translate.
- **Self-contained container.** The Docker image carries the whole GPU
  stack: ROCm 7.2 and Vulkan builds of llama.cpp, switchable without a
  rebuild. The host needs only a recent kernel and Docker, with no
  ROCm or driver install.
- **Remote GPU option.** Inference can instead run on another system on
  your network (a `llama-server` or llama-swap, e.g. a Windows gaming PC).
  The pipeline host then needs no GPU at all.
- **NVIDIA.** Untested. A CUDA `llama-server` works through remote mode
  as it stands, even on the same system; a CUDA backend inside the
  container is outlined but not built
  ([`docs/remote-gpu.md`](docs/remote-gpu.md) §5).

Hardware, software stack and backends in detail:
[`setup/MANUAL_SECTION_I_OVERVIEW.md`](setup/MANUAL_SECTION_I_OVERVIEW.md);
remote mode: [`docs/remote-gpu.md`](docs/remote-gpu.md).

## Quick start

```bash
bash scripts/setup.sh          # checks the host, builds the image (~20-30 min)
                               # (--remote for a host without a GPU)
                               # local mode: the first start downloads ~13 GB of models

# put scans in ./books/ as <author>_<year>_<short-title>.pdf, then name them:
scripts/run_full_pipeline.sh smith_1875_fencing
scripts/progress.sh            # in another terminal: pages done, speed, ETA

# several books, unattended, in order (pause / stop / reorder any time):
scripts/queue.py add book smith_1875_fencing jones_1880_sabre && scripts/queue.py start
```

Running steps individually, reviewing a book, and troubleshooting:
[`setup/MANUAL_SECTION_III_USAGE.md`](setup/MANUAL_SECTION_III_USAGE.md).
Every per-book setting and correction, including hand edits:
[`docs/per-book-files.md`](docs/per-book-files.md).

## Status

The pipeline works end to end for French and Italian manuals and is in
use; changes now are refinements found while reviewing books. Current
state and open items: [`docs/STATUS.md`](docs/STATUS.md).

- **Side-by-side PDF:** the primary output, reviewed page by page.
- **English Only PDF:** pictures, captions and footnotes reworked
  (2026-11); a few layout issues remain.

## Source scans

No books are included (only the few sample pages in
[samples/](samples/README.md)). Put your own scans in `books/`; public-domain
sources such as Gallica, Google Books and archive.org work well. The
`books/` and `processed/` folders are excluded from git, so your scans
and their translations are never committed.

## License

Copyright (C) 2026 Nicholas A. Caccamo.

The code is licensed under the [GNU Affero General Public License v3.0 or
later](LICENSE). You may use, modify and share it; modified versions,
including ones offered as an online service, must be released under the
same license with their source.

- **Models** are downloaded at setup, not included here, and each keeps
  its own license (see the model pages).
- **Translations** the pipeline produces are machine output; the cover
  page of each PDF shares it under CC BY-NC-SA 4.0 (non-commercial, with
  credit, same terms). The source books are your own scans of
  public-domain works.

## Documentation

- **User manual:**
  [overview](setup/MANUAL_SECTION_I_OVERVIEW.md) ·
  [host setup](setup/MANUAL_SECTION_II_HOST_PREREQUISITES.md) ·
  [usage](setup/MANUAL_SECTION_III_USAGE.md) ·
  [per-book settings and corrections](docs/per-book-files.md)
- **Every command:** [tools](docs/tools.md)
- **How it works:** [model failure modes and fixes](docs/model-quirks.md) ·
  [PDF layout](docs/pdf-layout.md) · [remote GPU](docs/remote-gpu.md)
- **For contributors:** [current status](docs/STATUS.md) ·
  [evaluation and tuning](docs/evaluation-and-tuning.md)
