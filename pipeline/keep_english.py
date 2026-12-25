#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Keep a page's English after its source text was corrected -- "the source
is fixed, the translation stays".

Step 2 remembers, for every page, a fingerprint of the source text its
English was translated from (intermediate/translated_from.json). When the
source text changes -- an [[ocr_fix]] for a misread word, a re-read page,
a patched scan -- the page counts as changed, and the next step-2 run on
the book translates it again, replacing English that may already have been
checked and corrected by hand. Often that is not wanted: the misread was
one word, its [[fix]] already gives the right English, and the correction
was made so the SOURCE is accurate (for search, a later retranslation with
a better model, evaluation), not to change the book.

This tool records the page's current source text as the one its English
belongs to. The page then no longer counts as changed: no step-2 run
retranslates it, and the review report stops listing it. The English, the
fixes and the PDFs are untouched. A hand-edited page's edit file
(books/<stem>.edits/scan-NNNN.txt) gets the same new fingerprint in its
"# source:" line, so the report stops saying its source changed.

Run on the HOST, from the repo (books/ is read-only in the container):

    python3 pipeline/keep_english.py <stem>                    list the changed pages
    python3 pipeline/keep_english.py <stem> <scan pages>       keep their English
                                                               e.g. 175  or  12,40-42
    python3 pipeline/keep_english.py <stem> --changed          keep it on every changed page

Only use it where the English is right for the corrected source: read each
page's source and English first (pipeline/show_page.py). Where the English
is wrong too, let step 2 translate the page instead
(2_translate.py <stem> --pages N). Each use is logged in
intermediate/english_kept.json (date, old and new fingerprint). A book
marked final is left alone unless --unlock.
"""
import json
import os
import re
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _books  # noqa: E402
import _overrides  # noqa: E402
import _pageio  # noqa: E402
from _translate import page_fingerprint, fingerprint_matches  # noqa: E402

ROOT = os.path.dirname(HERE)
BOOKS = os.path.join(ROOT, "books")
PROCESSED = os.path.join(ROOT, "processed")


def changed_pages(ex: list, fps: list) -> list:
    """Scan pages (1-based) whose source no longer matches the stored
    fingerprint of the text their English came from."""
    return [s for s, (t, fp) in enumerate(zip(ex, fps), 1)
            if fp and not fingerprint_matches(fp, t)]


def spec(pages: list) -> str:
    """[3, 4, 5, 9] -> "3-5,9"."""
    out, i = [], 0
    while i < len(pages):
        j = i
        while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
            j += 1
        out.append(str(pages[i]) if i == j else f"{pages[i]}-{pages[j]}")
        i = j + 1
    return ",".join(out)


def main(argv: list) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if not 1 <= len(args) <= 2:
        print(__doc__)
        return 2
    stem = args[0]
    I = os.path.join(PROCESSED, f"{stem}_translated", "intermediate")
    fp_path = os.path.join(I, "translated_from.json")
    if not os.path.exists(fp_path):
        sys.exit(f"✗ {stem}: no {fp_path} (not translated yet?)")
    ex = _pageio.split_pages(open(os.path.join(I, "extracted.txt"), encoding="utf-8").read())
    rec = json.load(open(fp_path, encoding="utf-8"))
    fps = rec["pages"]
    if len(fps) != len(ex):
        sys.exit(f"✗ {stem}: {len(ex)} source pages but {len(fps)} fingerprints -- the page "
                 f"count changed (patched scan?); finish that first (patch_scan.py --finish)")
    changed = changed_pages(ex, fps)
    edits = _overrides.load_edits(stem, BOOKS)
    if len(args) == 1 and "--changed" not in argv:
        if not changed:
            print(f"✓ {stem}: no page's source changed since its translation")
        else:
            print(f"{stem}: source changed since translation on scan "
                  f"{spec(changed)}")
            print("  step 2 would translate these again; keep the English with\n"
                  f"  python3 pipeline/keep_english.py {stem} <scan pages>")
        return 0
    if HERE == "/app" or not os.access(BOOKS, os.W_OK):
        sys.exit(f"✗ {BOOKS} is not writable here -- run this on the host, from the repo")
    _books.check_unlocked(stem, argv, BOOKS)
    wanted = changed if "--changed" in argv else _overrides.parse_page_spec(args[1])
    log_path = os.path.join(I, "english_kept.json")
    log = json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path) else {}
    today = date.today().isoformat()
    n = 0
    for s in wanted:
        if not 1 <= s <= len(ex):
            print(f"  ✗ scan {s}: the book has {len(ex)} pages")
            continue
        new = page_fingerprint(ex[s - 1])
        if s not in changed:
            print(f"  = scan {s}: source unchanged since its translation, nothing to keep")
            continue
        log.setdefault(str(s), []).append({"date": today, "old": fps[s - 1], "new": new})
        fps[s - 1] = new
        n += 1
        line = f"  ✓ scan {s}: English kept for the corrected source"
        if s in edits:
            p = os.path.join(_overrides.edits_dir(stem, BOOKS), f"scan-{s:04d}.txt")
            raw = open(p, encoding="utf-8").read()
            head, rule, text = raw.partition(f"\n{_overrides.EDIT_RULE}\n")
            if re.search(r"(?m)^# source: *\S*", head):
                head = re.sub(r"(?m)^# source: *\S*", f"# source: {new}", head, count=1)
            else:
                head += f"\n# source: {new}"
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(head + rule + text)
            line += " (and its hand edit)"
        print(line)
    if n:
        rec["pages"] = fps
        with open(fp_path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=0)
        os.replace(fp_path + ".tmp", fp_path)
        with open(log_path, "w", encoding="utf-8") as fh:
            json.dump(log, fh, indent=1, sort_keys=True)
        print(f"\n{n} page(s) kept. Nothing else changes; the review report no longer lists them.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
