#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Rebuild extracted.txt + page_numbers.txt from a saved raw_ocr.txt.

`raw_ocr.txt` holds olmOCR-2's untouched responses. The PAGE_NUMBER/HEADER/
BODY_TEXT parsing and the page-number reconciliation of step 1 (_ocr_parse.py,
_ocr_folios.py ...) run on those. This lets you re-apply an improved
parse/reconcile to an already-OCR'd book without paying the OCR cost again.

Usage:
    python3 reprocess_extracted.py <stem> ...      # these books (or their folders)
    python3 reprocess_extracted.py --all           # every book with a raw_ocr.txt
    (a book marked finished is skipped without --unlock -- _books.py)
"""
import glob
import json
import re
import os
import sys

import _pageio
import _layout
import _margins
import _overrides

# step 1's parsing and reconciliation, the same code it runs
from _ocr import postprocess_parsed_pages
from _ocr_cleanup import _fold_caption_only_body, fold_caption_header_into_figure, is_plate_leaf
from _ocr_folios import (
    apply_folio_witness, reconcile_page_numbers, strip_fieldless_folio, text_layer_folio_bands,
)
from _ocr_heads import (
    apply_read_heads, chapter_numerals, head_stops, known_headmatter, leaked_top_header, reconcile_headers, settle_disputed_heads, split_head_and_text, title_heads_to_body,
    strip_leaked_headmatter, tail_catchwords,
)
from _ocr_parse import _norm_head, collapse_runs, has_page_number_field, parse_vlm_response
from _ocr_text import join_split_notes, join_split_sentences

import _books
targets = [_books.folder_of(n) for n in _books.select(
    sys.argv[1:], "usage: python3 /app/reprocess_extracted.py <stem or folder> [...] | --all")]

for folder in targets:
    int_dir = os.path.join(folder, "intermediate")
    raw_path = os.path.join(int_dir, "raw_ocr.txt")
    if not os.path.isfile(raw_path):
        print(f"skip (no raw_ocr.txt): {folder}")
        continue

    raw_pages = [collapse_runs(p) for p in
                 _pageio.split_pages(open(raw_path, encoding="utf-8").read())]
    # the reviewer's corrections of OCR misreadings ([[ocr_fix]]); raw_ocr.txt is never changed
    _stem = os.path.basename(folder).replace("_translated", "")
    _n, _miss = _overrides.apply_ocr_fixes(raw_pages, _overrides.load(_stem))
    if _miss:
        print(f"  ⚠ overrides: [[ocr_fix]] text not found on scan page(s) {_miss} -- "
              f"read right by a re-OCR? Review {_overrides.path_for(_stem)}")
    parsed = [parse_vlm_response(p) for p in raw_pages]
    postprocess_parsed_pages(parsed)
    # running heads read from the page where the OCR reply left the field out
    _hp = os.path.join(int_dir, "heads.json")
    _read = json.load(open(_hp, encoding="utf-8")) if os.path.isfile(_hp) else {}
    apply_read_heads(parsed, raw_pages, {} if _layout.no_running_heads(folder) else _read)
    split_head_and_text(parsed)
    _kh = known_headmatter(parsed)
    # pages the layout detector is sure print no running head (_layout.py)
    _no_head = _layout.no_head_pages(folder, [p.get("header") for p in parsed])
    # ... and those the reviewer says print none (`[pages.N] header = ""`): a title
    # lifted there would be lost with the head (André 9 «AVANT-PROPOS»)
    _no_head |= {n - 1 for n, v in _overrides.load(_stem)["pages"].items() if v.get("header") == ""}
    _disputed = _layout.disputed_heads(folder, [p.get("header") for p in parsed])
    _catch = tail_catchwords(parsed)
    for i, p in enumerate(parsed):
        if i in _no_head:
            p["body"] = strip_fieldless_folio(p["body"], raw_pages[i])
            continue
        own = (p.get("header") or "").strip()   # the VLM's own, pre-promotion
        if not (p.get("header") or "").strip():
            promoted = leaked_top_header(p["body"], _kh)
            if promoted:
                p["header"] = promoted
        p["body"] = strip_leaked_headmatter(p["body"], _kh, own, _catch)
    _fold_caption_only_body(parsed)
    fold_caption_header_into_figure(parsed)
    _no_head |= settle_disputed_heads(
        parsed, _disputed, {n - 1 for n, v in _overrides.load(_stem)["pages"].items() if v.get("header")})
    _no_head |= _margins.number_only_pages(folder, _read)
    reconcile_headers(parsed, _no_head)
    # a chapter title the OCR filed as the running head (or that the lift
    # above put there) goes into the text; a head the reviewer set stays
    _ov = _overrides.load(_stem)
    _moved = title_heads_to_body(parsed, _overrides.head_decisions(_ov),
                                 {n - 1 for n, v in _ov["pages"].items() if "header" in v},
                                 any_line=_layout.no_running_heads(folder))
    with open(os.path.join(f"{folder}/intermediate", "title_heads.json"), "w", encoding="utf-8") as fh:
        json.dump(sorted(_moved), fh)       # for the review report's layout check
    chapter_numerals(parsed)        # «III» read as the page number
    head_stops(parsed)              # a head's printed stop on every page
    # margin notes as ⟦MARGIN: …⟧ lines, each before its paragraph (_margins.py)
    _m_placed, _m_lost = _margins.apply_to_book(folder, parsed)
    # every sentence on one page, so it is translated whole (_ocr_text.py)
    join_split_notes(parsed)
    _joined = join_split_sentences(parsed, frozenset(_moved))
    _is_plate = [any(f.get("kind") == "plate" for f in (p.get("figures") or []))
                 or is_plate_leaf(p.get("body"))
                 for p in parsed]
    _pdfs = glob.glob(f"{folder}/intermediate/*_OCR.pdf")
    nums = reconcile_page_numbers([p["page_raw"] for p in parsed], _is_plate,
                                  [p.get("body") for p in parsed],
                                  text_layer_folio_bands(_pdfs[0]) if _pdfs else None,
                                  [has_page_number_field(r) for r in raw_pages])
    # a second reading of the page's margins confirms a hidden number (read_folios.py)
    _fs = f"{folder}/intermediate/folio_strips.json"
    if os.path.exists(_fs):
        nums = apply_folio_witness(nums, json.load(open(_fs, encoding="utf-8")))
    # the reviewer's per-book decisions always win (see _overrides.py)
    nums = _overrides.apply_extraction(
        parsed, nums, _overrides.load(os.path.basename(folder).replace("_translated", "")))

    canonical = []
    for raw, f, n in zip(raw_pages, parsed, nums):
        if raw.lstrip().startswith("[VLM Error"):
            canonical.append(raw)
            continue
        canonical.append(
            f"PAGE_NUMBER: {n}\nHEADER: {f['header'] or 'none'}\nBODY_TEXT:\n{f['body']}")

    figures_map = {str(i): p["figures"]
                   for i, p in enumerate(parsed) if p.get("figures")}

    with open(os.path.join(int_dir, "extracted.txt"), "w", encoding="utf-8") as fh:
        fh.write(_pageio.join_pages(canonical))
    with open(os.path.join(int_dir, "page_numbers.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(nums))
    # Keep step 2's work: it cleans each caption and adds its translation
    # (caption_en) in place. A figure whose caption is unchanged by this
    # reprocess keeps both; without this every translated caption was lost.
    _fp = os.path.join(int_dir, "figures.json")
    _old = json.load(open(_fp, encoding="utf-8")) if os.path.exists(_fp) else {}
    _words = lambda c: set(re.findall(r"\w+", (c or "").lower()))
    for k, figs in figures_map.items():
        olds = _old.get(k) or []
        for j, f in enumerate(figs):
            o = olds[j] if j < len(olds) else None
            # step 2 only ever REMOVES from a caption (a description in
            # parentheses, a library stamp) -- so the cleaned caption's words
            # are a subset of the raw one's when it's the same caption
            if o and o.get("kind") == f.get("kind") and _words(o.get("caption")) <= _words(f.get("caption")):
                f["caption"] = o.get("caption", "")
                if o.get("caption_en"):
                    f["caption_en"] = o["caption_en"]
    with open(os.path.join(int_dir, "figures.json"), "w", encoding="utf-8") as fh:
        json.dump(figures_map, fh, ensure_ascii=False, indent=1)

    real = sum(1 for n in nums if n and not n.startswith("["))
    n_fig = sum(len(v) for v in figures_map.values())
    print(f"✓ {os.path.basename(folder)}: {len(raw_pages)} pages, "
          f"{real} corroborated folios, {len(nums) - real} inferred, "
          f"{n_fig} figure(s) on {len(figures_map)} page(s)"
          + (f", {_m_placed} margin note(s)" + (f" ({_m_lost} unanchored)" if _m_lost else "")
             if _m_placed else ""))
