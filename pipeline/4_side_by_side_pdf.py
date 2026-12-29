#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Side-by-side PDF: original scan (left) beside its English translation (right).

Rewritten: the old right column ran
`translation_text.replace('\n', ' ')` then a single `insert_textbox`, so it
lost all drill / command-table structure and silently truncated any page
whose translation didn't fit. Now the right column flows through _render
(line breaks, indentation, <i> italics), shrinks 9->8->7 pt to fit, and
spills to "(cont.)" pages if even 7 pt overflows -- text is never dropped.

Paragraph alignment: when the scan carries a usable embedded text layer
(Gallica etc.), each translated paragraph is top-anchored at roughly the
same fraction down the column as the corresponding source paragraph sits
on the scan, so reading across lands near the right place. `reconcile_fracs`
maps the scan's anchors onto the translation's paragraph count, resampling
when the scan splits into line-level rather than paragraph-level blocks
(that mismatch was pinning whole pages' text to the top). The per-page
dry-fit is the real gate -- a patchy layer (Google Books) mostly overflows
it and falls back to plain flow. Books with no embedded layer always get
plain flow.
"""
import fitz
import os
import sys
import json
from pathlib import Path
import glob
import re

import _render
import _textlayer
import _columns
import _overrides
import _layout
import _pageio
import _cover

print("\n" + "=" * 60)
print("STEP 4: SIDE-BY-SIDE PDF GENERATION")
print("=" * 60 + "\n")

PAGE_W, PAGE_H = 792, 612
LEFT = fitz.Rect(12, 12, 388, PAGE_H - 12)
DIVIDER_X = 396
RIGHT = fitz.Rect(406, 40, PAGE_W - 16, PAGE_H - 20)
SIZES = (9, 8, 7)

SKIP_MARKERS = ("[Empty page]", "[Empty page after cleaning]", _render.LEFT_OUT)


LEADING = 1.28
PARA_GAP = 4.0
PARAS = "indented"      # the book's paragraph style, set per book below
CENTRE = False          # the book centres its headings, set per book below


def turned_caption_spots(folder, i, rot, src_page):
    """On a scan the side-by-side shows turned (rot 90 / 270): where its
    caption boxes land on the turned page, top to bottom then left to right,
    as [(y on the sheet, x0, x1 as column fractions)] -- the captions under
    the turned pictures (Masiello 1887's sideways plates, Kirchhoffer pdf
    59; page sweep 2026-11-15). None on an upright page or with no box."""
    if rot not in (90, 270):
        return None
    lay = (_layout._lay(folder) or {}).get("pages", {}).get(str(i)) or {}
    boxes = [b[2] for b in lay.get("boxes", []) if b[0] in ("caption", "text", "page_header", "title") and b[1] >= 0.3]
    pics = [b[2] for b in lay.get("boxes", []) if b[0] == "picture" and b[1] >= 0.5]
    if not boxes or not pics:
        return None
    turn = (lambda x0, y0, x1, y1: (x0, x1, 1 - y1, 1 - y0)) if rot == 270 else \
           (lambda x0, y0, x1, y1: (1 - x1, 1 - x0, y0, y1))     # -> (y0, y1, x0, x1) on the turned page
    tp = [turn(*b) for b in pics]
    foot = max(t[1] for t in tp)
    caps = []
    for b in boxes:
        t = turn(*b)
        if t[0] >= foot - 0.03 and not any(abs(t[0] - c[0]) < 0.01 and abs(t[2] - c[2]) < 0.02 for c in caps):
            caps.append(t)
    if not caps:
        return None
    r = src_page.rect
    disp_h = min(LEFT.height, LEFT.width * r.width / r.height)
    top = LEFT.y0 + (LEFT.height - disp_h) / 2
    row = min(c[0] for c in caps)
    level = sorted((c for c in caps if c[0] <= row + 0.03), key=lambda c: c[2])
    return [(top + c[0] * disp_h, c[2], c[3]) for c in level]


def displayed_scan_span(src_page):
    """Vertical extent (y0, y1) that show_pdf_page(LEFT, ...) actually paints
    the scan into, given it fits-and-centres preserving aspect."""
    r = src_page.rect
    disp_h = min(LEFT.height, LEFT.width * r.height / r.width)
    off = (LEFT.height - disp_h) / 2
    return LEFT.y0 + off, LEFT.y0 + off + disp_h


def paragraph_fracs(src_page):
    """y0-of-each-source-paragraph as a fraction of page height, from the
    scan's own embedded text layer. None if there's no usable layer."""
    blocks = [b for b in src_page.get_text("blocks") if b[6] == 0 and b[4].strip()]
    if len(blocks) < 2:
        return None
    H = src_page.rect.height
    blocks.sort(key=lambda b: b[1])
    fracs, prev_y1 = [], -1e9
    for x0, y0, x1, y1, *_ in blocks:
        if y0 - prev_y1 > H * 0.012:
            fracs.append(min(0.98, max(0.0, y0 / H)))
        prev_y1 = max(prev_y1, y1)
    return fracs or None


def reconcile_fracs(fracs, n_paras):
    """Map the scan's paragraph anchors onto the translation's paragraph
    count. None when there's nothing usable (<2 anchors). When the scan
    has MORE anchors than the translation has paragraphs (line-level
    blocks vs. paragraph-level prose), resample evenly so paragraph k
    lands at a sensible fraction down the page rather than at the k-th
    source line -- that mismatch was pinning whole pages' text to the top.
    The per-page dry-fit in render_aligned() stays the real gate; a
    genuinely patchy layer (Google Books) mostly fails that and falls back
    to plain flow -- there's no clean frac-only signal for 'unreliable'."""
    if not fracs or len(fracs) < 2:
        return None
    # Only step in for the pathological mismatch -- the scan's text layer
    # split into line-level blocks (many more anchors than paragraphs),
    # which pins the whole page's text to the top. A mild mismatch is left
    # alone: render_aligned() only anchors paragraph k while k < len(fracs)
    # and that behaviour was fine on clean scans.
    if n_paras >= 2 and len(fracs) > n_paras * 2:
        last = len(fracs) - 1
        return [fracs[round(k * last / (n_paras - 1))] for k in range(n_paras)]
    return fracs


def render_aligned(page, y_top, tr, size, fracs, src_page, bottom=RIGHT.y1, toc=None):
    """Draw the translation with each paragraph top-anchored to its source
    paragraph's height. Returns True on success, False when the caller
    should fall back to plain flow.

    Anchoring can only ADD whitespace (push a paragraph down to its source
    fraction), never remove it. So:
      * if any single anchor gap is huge, or the total added whitespace is
        more than a third of the column, the anchors are untrustworthy
        (patchy Google Books text layer) -> plain flow;
      * if the anchored layout overflows only a little, compress every gap
        proportionally so a bigger font still fits (better than shrinking
        to 7 pt with full gaps);
      * otherwise render as-is."""
    paras = [p for p in re.split(r"\n\s*\n", tr.strip()) if p.strip()]
    # the chunks split where the OCR left a blank line; in an indented book
    # that is an ordinary paragraph break, not extra space (Kirchhoffer pdf
    # 13, reviewer 2026-10-21) -- only the anchoring may push one down
    para_gap = 0.0 if PARAS == "indented" else PARA_GAP
    span0, span1 = displayed_scan_span(src_page)
    span_h = span1 - span0
    laid = [_render.layout(p, RIGHT.width, size, paras=PARAS, centre=CENTRE, toc=toc) for p in paras]
    def h_of(ln):
        # a table at its drawn height, not a line's (as _render.draw sets it):
        # counted as one line, it was placed where it did not fit and skipped
        # (two of Masiello sabre's synoptic tables)
        if ln.table:
            th = _render.draw_table(page, (RIGHT.x0, 0, RIGHT.x1, 10000), ln.table, size=min(size, 8.5), dry=True)
            return (th if th is not None else 10000) + size * LEADING * 0.4
        return _render.line_height(ln, size, LEADING)
    line_h = [sum(h_of(ln) for ln in L) for L in laid]

    cur = y_top
    gaps = []
    for k, h in enumerate(line_h):
        anchor = (span0 + fracs[k] * span_h) if k < len(fracs) else None
        if any(ln.table for ln in laid[k]):
            # a table has no text in the scan's layer to place it by: it
            # follows the text above it (Kirchhoffer pdf 75: the scoring grid
            # was set level with the page's second table, 250 pt too low)
            anchor = None
        want = max(cur, anchor) if anchor is not None else cur
        gaps.append(want - cur)
        cur = want + h + para_gap
    # a heading stays with its text: the space the anchoring puts under a
    # heading goes above it (page sweep 2026-11-15: Masiello pdf 201, 213,
    # Prévost-Jollivet, Barbasetti -- headings tight under the text above and
    # a large gap under them)
    head = lambda L: 0 < len([l for l in L if not l.gap]) <= 2 and all(
        _render._heading_like(l, RIGHT.width) for l in L if not l.gap)
    for k in range(1, len(laid)):
        if head(laid[k - 1]) and not head(laid[k]) and gaps[k] > 0:
            gaps[k - 1] += gaps[k]
            gaps[k] = 0.0
    W = sum(gaps)
    Gmax = max(gaps) if gaps else 0.0
    X = cur - bottom                                    # overflow (<=0 fits)
    NORMAL_GAP = size * LEADING

    if Gmax > max(55.0, 5 * NORMAL_GAP) or W > 0.35 * (bottom - y_top):
        return False
    scale = 1.0
    if X > 0:
        if W <= 0 or X > 0.8 * W:
            return False
        scale = max(0.0, 1.0 - X / W)

    # placed as planned, every line must fit: draw() hands back what does not,
    # and that was dropped here -- the page's last line lost without a trace
    # (page sweep 2026-11-15: Masiello pdf 14, Barbasetti pdf 179). A dry run
    # first; a page that would lose a line takes the plain flow, which shrinks
    # or spills it instead.
    for dry in (True, False):
        cur = y_top
        for k, L in enumerate(laid):
            cur = min(cur + gaps[k] * scale, bottom - size)
            left, cur = _render.draw(page, (RIGHT.x0, cur, RIGHT.x1, bottom), L, size, dry=dry)
            if dry and left:
                return False
            cur += para_gap
    return True


def parse_vlm_output(text: str) -> dict:
    result = {"page_num": "", "header": ""}
    # [ \t]*, not \s* -- \s also matches the newline, so on a genuinely
    # blank value ("PAGE_NUMBER: \nHEADER: ...", common since blank folios
    # stopped getting a bracketed [n]) it ate straight through into the
    # next field's label and captured THAT instead -- rendered onto the
    # page as a bogus "Page HEADER: <header text>" tag.
    m = re.search(r'PAGE_NUMBER:[ \t]*(.+?)(?:\n|$)', text, re.IGNORECASE)
    if m:
        result["page_num"] = m.group(1).strip()
    m = re.search(r'HEADER:[ \t]*(.+?)(?:\n|BODY_TEXT:)', text, re.IGNORECASE | re.DOTALL)
    if m and m.group(1).strip().lower() != "none":
        result["header"] = m.group(1).strip()
    return result


_load_rotate = _render.load_rotate


def new_spread(doc, src, src_idx, struct, *, cont=False, rotate=0, side=None):
    """One landscape page: original scan left, labels + divider right.
    `side` (_render.folio_sides): where the book prints this page's number
    and running head -- mirrored here; None keeps the fixed layout.
    Returns (page, right_rect_top_y)."""
    p = doc.new_page(width=PAGE_W, height=PAGE_H)
    try:
        p.show_pdf_page(LEFT, src, src_idx, rotate=rotate)
    except Exception as e:
        p.insert_text((LEFT.x0 + 10, LEFT.y0 + 20), f"[original page unavailable: {e}]",
                      fontsize=9, fontname=_render.ROMAN)
    p.draw_line((DIVIDER_X, 10), (DIVIDER_X, PAGE_H - 10), width=1)

    y = RIGHT.y0
    pn = struct.get("page_num") or ""
    # a bracketed number is reconcile's inference, not a read folio -- don't
    # present it at all (front matter, unnumbered plate leaves). A tight
    # single-page gap between two read folios was already promoted to a
    # real number upstream.
    trusted = pn and not str(pn).startswith("[")
    tag = (f"Page {pn}{'  (cont.)' if cont else ''}" if trusted
           else "(cont.)" if cont else None)
    hdr = _render.typeset((struct.get("header") or "").replace("\n", " ").strip())
    if side and "\t" not in hdr and len(hdr.split()) <= 12:
        # the book's places (reviewer, 2026-10-18): number on its side, top
        # or bottom; the head where the book sets it. "(cont.)" stays on top.
        where, slot = side["folio"]
        top_tag = tag if (where == "top" or not trusted) else ("(cont.)" if cont else None)
        items = [(top_tag, slot, _render.BOLD, 9)] if top_tag else []
        if hdr:
            items.append((hdr, side["head"], _render.ITALIC, 8))
        rows = _render.place_row(items, RIGHT.x0, RIGHT.x1)
        for txt, x, font, size, line in rows:
            p.insert_text((x, y + 13 * line), txt, fontsize=size, fontname=font)
        if rows:
            y += 13 * (rows[-1][4] + 1)
        if trusted and where == "bottom":
            low = f"Page {pn}"
            p.insert_text((_render.slot_x(slot, low, _render.BOLD, 9, RIGHT.x0, RIGHT.x1),
                           PAGE_H - 7), low, fontsize=9, fontname=_render.BOLD)
        p.draw_line((RIGHT.x0, y), (RIGHT.x1, y), width=0.5)
        return p, y + 8
    if tag:
        p.insert_text((RIGHT.x0, y), tag, fontsize=9, fontname=_render.BOLD)
        y += 14
    if "\t" in hdr:
        # a two-part running head: topic left, sub-topic right (F13).
        left, right = [s.strip() for s in hdr.split("\t", 1)]
        p.insert_text((RIGHT.x0, y), left, fontsize=8, fontname=_render.ITALIC)
        p.insert_text((RIGHT.x1 - _render._w(right, 1, 8), y), right,
                      fontsize=8, fontname=_render.ITALIC)
        y += 12
    elif hdr and len(hdr.split()) > 12:
        # not a running head -- a title-page title etc. Wrap it as a block
        # instead of a single clipped line.
        _, y = _render.draw(p, (RIGHT.x0, y, RIGHT.x1, RIGHT.y1),
                            _render.layout(f"<i>{hdr}</i>", RIGHT.width, 8), 8)
        y += 4
    elif hdr:
        p.insert_text((RIGHT.x0, y), hdr, fontsize=8, fontname=_render.ITALIC)
        y += 12
    p.draw_line((RIGHT.x0, y), (RIGHT.x1, y), width=0.5)
    y += 8
    return p, y


CAPTION_SIZE = 8
CAPTION_COLOR = (0.3, 0.3, 0.3)


def missing_captions(figs, body, src_body=""):
    """English captions of a page's figures to draw above its text: only
    the ones a reviewer set ([pages.N] caption in the overrides file --
    Kirchhoffer pdf 76), and only when the English text doesn't already
    carry them. Not every recorded caption: many are the OCR model's own
    description of the picture ("Two fencers demonstrating...", "Immagine
    di una mano..."), not text the book prints -- checked 2026-10-07, no
    automatic test tells them apart. The English can carry it in other
    words (a retranslation, Kirchhoffer pdf 76 again, 2026-10-22), so the
    book's own caption is looked for in the source page too (`src_body`)."""
    norm = lambda t: re.sub(r"[\W_]+", " ", re.sub(r"<[^>]+>", "", t or "")).lower().strip()
    # a picture's alt text ("![caption](...)") is not printed text: the
    # translation drops it, so it says nothing about the English carrying the
    # caption (Prévost-Jollivet pdf 307, 2026-11-13)
    src_body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", src_body or "")
    text, src = norm(body), norm(src_body)
    out = []
    for f in figs:
        cap = _render.figure_caption(f)
        in_src = bool(src) and " ".join(norm(f.get("caption")).split()[:5]) in src if f.get("caption") else False
        if f.get("decided") and cap and " ".join(norm(cap).split()[:5]) not in text and not in_src:
            out.append(cap)
    return out


created_count = 0

# the books named on the command line, or --all (_books.py; PDF_ONLY= still read)
import _books
for folder in [_books.folder_of(n) for n in _books.select(sys.argv[1:],
               "usage: python3 /app/4_side_by_side_pdf.py <stem> [<stem> ...] | --all")]:
    book = _books.stem_of(folder)

    int_dir = f"{folder}/intermediate"

    if not os.path.exists(f"{int_dir}/translation.txt"):
        print(f"⊘ Skip (no translation): {book}")
        continue

    ocr_pdf = next((os.path.join(int_dir, f) for f in os.listdir(int_dir)
                    if f.endswith(".pdf") and "OCR" in f), None)
    if not ocr_pdf or not os.path.exists(ocr_pdf):
        print(f"⊘ Skip (no OCR PDF): {book}")
        continue

    with open(f"{int_dir}/translation.txt", "r", encoding="utf-8") as f:
        translations = [_render.inline_notes(t) for t in _render.apply_left_out(
            [p.strip() for p in _pageio.split_pages(f.read())], book)]   # a fix's <fn> -> †N
    with open(f"{int_dir}/extracted.txt", "r", encoding="utf-8") as f:
        extractions = [p.strip() for p in _pageio.split_pages(f.read())]
    fig_map = {}
    if os.path.exists(f"{int_dir}/figures.json"):
        with open(f"{int_dir}/figures.json", encoding="utf-8") as f:
            fig_map = json.load(f)
        fig_map = {k: _render.distinct_figures(v) for k, v in fig_map.items()}
    # headers.json, plus two-part heads printed the other way round (_render)
    header_map = _render.header_map(int_dir)
    TABLES = _render.load_tables(int_dir)

    src = fitz.open(ocr_pdf)
    n = min(len(src), len(translations))
    PARAS = _render.book_paragraphs(book)
    try:
        COLS = _overrides.list_columns(_overrides.load(book))
        SHOWN = _overrides.display_pages(_overrides.load(book))
        LEFT_OUT_WHAT = _overrides.left_out_labels(_overrides.load(book))
    except Exception:
        COLS, SHOWN, LEFT_OUT_WHAT = {}, set(), {}
    _render.BOLD_SECTIONS = _render.book_bold_headings(book)
    _render.CENTRED_SUMMARIES = _render.book_chapter_summaries(book)
    CENTRE = _render.centres_headings(folder)
    # the book's body size ([book] text_size, 9 pt unset): every page tries
    # it first and steps down only when it doesn't fit; notes in proportion
    BASE = _render.book_text_size(book)
    SIZES = _render.size_ladder(BASE)
    FN = round(7 * BASE / 9 * 2) / 2
    used = {}             # pdf page -> the size it was drawn at ("cont." spilled)
    TWO_PART = _layout.two_part_heads(folder, [parse_vlm_output(e).get("header", "") for e in extractions])
    sides = _render.folio_sides(folder, [parse_vlm_output(e).get("page_num", "") for e in extractions])
    sides += [None] * max(0, n - len(sides))
    if any(sides):
        print("  page number / running head: in the book's places")
    _rot, _rot_pages = _render.rotation_plan(folder)
    print(f"Creating: {book}  ({n} pages)"
          + (f"  [rotate {_rot[1]}° {_rot[0]}]" if _rot else "")
          + (f"  [rotate {len(_rot_pages)} listed page(s)]" if _rot_pages else ""))

    doc = fitz.open()
    _cover.render(doc, book, page_w=PAGE_W, page_h=PAGE_H, margin=48)

    # Book-level alignment gate: paragraph alignment needs a usable scan
    # text layer. On a book where most pages don't have one (Google-Books
    # scans), the per-page bail still fires but the result is a jitter of
    # aligned / bailed / near-miss pages. If fewer than ALIGN_MIN_RATE of
    # the text pages can align, don't attempt it anywhere -- a consistent
    # plain flow reads better.
    _ALIGN_MIN_RATE = float(os.environ.get("ALIGN_MIN_RATE", "0.65"))
    _txt = _ok = 0
    for i in range(n):
        t = translations[i]
        if not t or t in SKIP_MARKERS or fig_map.get(str(i)):
            continue
        _txt += 1
        bt, _ = _render.split_footnotes(t)
        npar = len([p for p in re.split(r"\n\s*\n", bt.strip()) if p.strip()])
        fr = reconcile_fracs(paragraph_fracs(src[i]), npar)
        if fr and len(fr) >= 2:
            _ok += 1
    book_align = _txt >= 8 and _ok >= _ALIGN_MIN_RATE * _txt
    if _txt:
        print(f"  text layer usable on {_ok}/{_txt} pages"
              + ("" if book_align else "  → book-level plain flow"))

    cont_pages = aligned = 0
    for i in range(n):
        struct = parse_vlm_output(extractions[i]) if i < len(extractions) else {}
        if struct.get("header"):
            struct["header"] = re.sub(r"</?i>", "", header_map.get(struct["header"], struct["header"]))
            if not TWO_PART:            # one printed line, split by step 1
                struct["header"] = struct["header"].replace("\t", " ")
        tr = translations[i]

        # a scoring/poule table: step 2 left a [[TABLE]] sentinel where the
        # markup was. Render it as a short pointer among the prose (the
        # real grid is on the facing scan); a pure-table page becomes just
        # the pointer.
        # translated tables (tables.json) go in the text where the markers
        # are; a table without one keeps the pointer
        tr, _ = _render.place_tables(tr or "", TABLES.get(str(i)))
        tr = re.sub(r"(?m)^\s*\[\[TABLE\]\]\s*$",
                    "[table — see facing page]", tr or "")

        # a title page, half-title, plate title (_render.display_page): its
        # lines centred, and a line the OCR took for a running head is the
        # page's title, drawn first (Kirchhoffer pdf 10)
        DISPLAY = i + 1 in SHOWN or _render.display_page(_render.split_footnotes(tr)[0], struct.get("page_num"))
        title_hdr = ""
        if DISPLAY and struct.get("header") and "\t" not in struct["header"]:
            title_hdr, struct["header"] = struct["header"], ""

        rot = _rot_pages.get(i, _rot[1] if (_rot and (_rot[0] == "all" or str(i) in fig_map)) else 0)
        page, y = new_spread(doc, src, i, struct, rotate=rot, side=sides[i])

        if not tr or tr in SKIP_MARKERS:
            # No body text. If figures.json has a caption for the page,
            # render just that -- the plate is on the facing scan, so a
            # "see facing page" pointer would only be noise. No caption ->
            # say whether the original page is blank.
            # cleaned; a description of the picture is not a caption (_render)
            caps = [c for c in (_render.figure_caption(f) for f in fig_map.get(str(i), [])) if c]
            if tr == _render.LEFT_OUT:       # the reviewer left this page's English out
                # a full font, as the body text: the built-in one has no ’
                tw = fitz.TextWriter(page.rect)
                tw.append((RIGHT.x0, y + 4), _render.left_out_label(LEFT_OUT_WHAT.get(i + 1)),
                          font=_render._font(_render.ITALIC), fontsize=9)
                tw.write_text(page)
            elif caps:
                # level with the caption on the scan when the detector found
                # it (Kirchhoffer pdf 92), else at the top
                where = _layout.caption_places(folder, i, len(caps))
                span0, span1 = displayed_scan_span(src[i])
                yy = y + 4
                for k, c in enumerate(caps):
                    if where:
                        yy = min(max(yy, span0 + where[k] * (span1 - span0)), RIGHT.y1 - 30)
                    # centred, as the book sets a caption under its plate
                    lines = _render.centre_lines(_render.layout(c, RIGHT.width, 9), RIGHT.width, 9)
                    _, yy = _render.draw(page, (RIGHT.x0, yy, RIGHT.x1, RIGHT.y1), lines, 9)
                    yy += 6
            else:
                page.insert_text((RIGHT.x0, y + 4), "[blank / no text in original]",
                                 fontsize=9, fontname=_render.ITALIC)
            continue

        # Split off the glossary/footnote block; it goes in a reserved strip
        # at the bottom of the right column.
        body_txt, notes = _render.split_footnotes(tr)
        TOC = _render.toc_page(body_txt)     # decided once for the page
        if i + 1 in COLS:                    # a word list printed in columns ([pages.N] columns)
            body_txt = _columns.word_list(body_txt, COLS[i + 1])
        if not TOC:
            # a passage set in two columns (master | pupil): a table, rows as printed
            lay = _layout._lay(folder)
            body_txt = _columns.column_tables(body_txt, extractions[i].split("BODY_TEXT:", 1)[-1]
                                              if i < len(extractions) else "", src[i],
                                              ((lay or {}).get("pages", {}).get(str(i)) or {}).get("boxes", []),
                                              notes=bool(notes), stored=_render.split_footnotes(translations[i])[0])
            # paragraph starts as printed, where the scan has a text layer
            body_txt = _textlayer.apply(_render.english_quotes(body_txt), extractions[i].split("BODY_TEXT:", 1)[-1]
                                        if i < len(extractions) else "", src[i], src[i - 1] if i else None,
                                        _layout.ornaments(folder, i))
            body_txt = _render.lesson_glue(_render.drop_margin_echoes(body_txt))   # a lesson's two columns, one block
        if title_hdr:
            body_txt = title_hdr + "\n\n" + body_txt.strip()
        notes = [_render.english_quotes(n) for n in notes]
        fn_lines = _render.footnote_lines(notes, RIGHT.width, FN) if notes else []
        fn_h = _render.measure(fn_lines, FN) + 4 if fn_lines else 0.0
        body_bottom = RIGHT.y1 - fn_h

        def _footer(pg):
            if fn_lines:
                _render.draw(pg, (RIGHT.x0, body_bottom, RIGHT.x1, RIGHT.y1),
                             fn_lines, FN, color=(0.25, 0.25, 0.25))

        # Try paragraph-aligned layout first (needs a usable scan text
        # layer, and the whole page must still fit with the whitespace).
        # Skip it on a page with a figure -- the scan's text blocks span
        # the gap where the picture sits, so the anchors jump and the
        # translation ends up misaligned.
        has_fig = bool(fig_map.get(str(i)))
        # a picture's caption that opens the page's text (Kirchhoffer pdf 12):
        # centred, level with the caption under the picture on the scan, and
        # the text after it (reviewer, 2026-10-22)
        cb = None if has_fig else _layout.picture_caption(folder, i)
        if cb and "\n\n" in body_txt.strip() and not re.search(r"\x00TABLE|\[table|\[\[TABLE", body_txt):
            first, rest = body_txt.strip().split("\n\n", 1)
            # running text must follow: a page of captions only keeps its
            # block placement below (Kirchhoffer pdf 66)
            if (len(re.sub(r"<[^>]+>", "", first).split()) <= 45 and not first.startswith("\x02")
                    and any(len(q.split()) >= 60 for q in re.split(r"\n\s*\n", rest))):
                span0, span1 = displayed_scan_span(src[i])
                yc = min(max(y, span0 + cb[0] * (span1 - span0)), body_bottom - 60)
                lines = _render.centre_lines(_render.layout(re.sub("[\x03-\x07]", "", first), RIGHT.width, BASE), RIGHT.width, BASE)
                _, yc = _render.draw(page, (RIGHT.x0, yc, RIGHT.x1, body_bottom), lines, BASE)
                y, body_txt = yc + 8, rest
        n_paras = len([p for p in re.split(r"\n\s*\n", body_txt.strip()) if p.strip()])
        fracs = (None if (has_fig or not book_align or DISPLAY)
                 else reconcile_fracs(paragraph_fracs(src[i]), n_paras))
        if fracs and len(fracs) >= 2:
            for s in SIZES:
                if render_aligned(page, y, body_txt, s, fracs, src[i], body_bottom, toc=TOC):
                    aligned += 1
                    used[page.number + 1] = s
                    break
            else:
                fracs = None  # didn't fit at any size -> plain flow below
        if fracs and len(fracs) >= 2:
            _footer(page)
            continue  # aligned render already drew the page

        # A page of a few short paragraphs -- picture captions, a title page,
        # a dedication: each level with its own block on the scan, centred
        # where the book centres it (Kirchhoffer pdf 66: the second caption
        # sat under the first, half a page above its photo; title pages)
        paras_ = [q for q in re.split(r"\n\s*\n", body_txt.strip()) if q.strip()]
        places = (_layout.block_places(folder, i, len(paras_))
                  if paras_ and len(paras_) <= 8 and all(len(q.split()) <= 30 for q in paras_) else None)
        if DISPLAY and paras_:
            # every block centred, as title pages are set; each level with its
            # own on the scan when the blocks pair up, else one under another
            if not places and len(paras_) == 1:
                places = _layout.block_places(folder, i, 1, as_one=True)
            places = [(f, True) for f, _ in places] if places else [(0.0, True)] * len(paras_)
        if places:
            span0, span1 = displayed_scan_span(src[i])
            cur = y
            for q, (f, centred) in zip(paras_, places):
                cur = min(max(cur, span0 + f * (span1 - span0)), body_bottom - BASE * LEADING)
                lines = _render.layout(q, RIGHT.width, BASE, paras=PARAS, centre=CENTRE, toc=TOC, as_printed=DISPLAY)
                if centred:
                    lines = _render.centre_lines(lines, RIGHT.width, BASE)
                _, cur = _render.draw(page, (RIGHT.x0, cur, RIGHT.x1, body_bottom), lines, BASE)
                cur += PARA_GAP
            _footer(page)
            continue

        # A figure on a text page whose caption a reviewer set: the caption
        # goes above the text in small grey type, unless the English text
        # already carries it (Kirchhoffer pdf 76, 2026-10-07 review)
        for cap in missing_captions(fig_map.get(str(i), []), body_txt,
                                    extractions[i].split("BODY_TEXT:", 1)[-1] if i < len(extractions) else ""):
            for vl in _render.layout(cap, RIGHT.width, CAPTION_SIZE):
                _, y = _render.draw(page, (RIGHT.x0, y, RIGHT.x1, body_bottom), [vl],
                                    CAPTION_SIZE, color=CAPTION_COLOR)
            y += 6

        # a plate page whose only text is its caption, which the OCR gave as
        # the page's text: drawn as the recorded captions are, small and grey,
        # not at body size and bold by turns (Masiello 1887 pdf 444-564, page
        # sweep 2026-11-15)
        plain_words = len(re.sub(r"<[^>]+>|[\x02-\x07]", "", body_txt).split())
        plate_here = has_fig or any((b[2] - b[0]) * (b[3] - b[1]) >= 0.25
                                    for b in _layout.pictures(folder, i, 0.6, whole=False))
        if (plate_here and not DISPLAY and 0 < plain_words <= 45 and not re.search(r"\x00TABLE|\[table|\[\[TABLE|<table", body_txt)
                and len([q for q in re.split(r"\n\s*\n", body_txt.strip()) if q.strip()]) <= 3
                and not body_txt.strip().startswith("[")):
            capt = re.sub("[\x02-\x07]", "", body_txt.strip())
            spots = turned_caption_spots(folder, i, rot, src[i])
            paras_c = [q for q in re.split(r"\n\s*\n", capt) if q.strip()]
            if spots and len(spots) == len(paras_c) and len(spots) > 1:
                # captions side by side under side-by-side pictures, each in
                # its part of the column (Kirchhoffer pdf 59)
                for q, (yy, fx0, fx1) in zip(paras_c, spots):
                    x0c = RIGHT.x0 + fx0 * RIGHT.width
                    x1c = RIGHT.x0 + fx1 * RIGHT.width
                    ls = _render.centre_lines(_render.layout(q, x1c - x0c, CAPTION_SIZE, as_printed=True), x1c - x0c, CAPTION_SIZE)
                    for vl in ls:
                        vl.bold, vl.scale = False, 1.0
                    _render.draw(page, (x0c, max(y, yy), x1c, body_bottom), ls, CAPTION_SIZE, color=CAPTION_COLOR)
                body_txt = ""
            else:
                if spots:
                    # under the turned picture, level with the scan's caption
                    y = min(max(y, spots[0][0]), body_bottom - 40)
                ls = _render.layout(capt, RIGHT.width, CAPTION_SIZE, as_printed=True)
                if spots:
                    ls = _render.centre_lines(ls, RIGHT.width, CAPTION_SIZE)
                for vl in ls:
                    vl.bold, vl.scale = False, 1.0
                    _, y = _render.draw(page, (RIGHT.x0, y, RIGHT.x1, body_bottom), [vl],
                                        CAPTION_SIZE, color=CAPTION_COLOR)
                body_txt = ""
        # pick the largest size that fits; fall back to the smallest + spill
        chosen, lines = SIZES[-1], None
        for s in SIZES:
            cand = _render.layout(body_txt, RIGHT.width, s, paras=PARAS, centre=CENTRE, toc=TOC)
            left, _ = _render.draw(page, (RIGHT.x0, y, RIGHT.x1, body_bottom),
                                   cand, s, dry=True)
            if not left:
                chosen, lines = s, cand
                break
        if lines is None:
            lines = _render.layout(body_txt, RIGHT.width, SIZES[-1], paras=PARAS, centre=CENTRE, toc=TOC)
            if body_txt.strip():
                used[page.number + 1] = "cont."        # no size fits: it spills
        elif body_txt.strip():
            used[page.number + 1] = chosen

        # a table that does not fit below the text goes to the continuation
        # sheet, not skipped (two of Masiello sabre's synoptic tables); on a continuation
        # sheet the column is fresh already
        leftover, _ = _render.draw(page, (RIGHT.x0, y, RIGHT.x1, body_bottom), lines, chosen,
                                   fresh_top=RIGHT.y0)
        _footer(page)
        while leftover:
            cont_pages += 1
            leftover = _render.strip_leading_gaps(leftover)
            page, y = new_spread(doc, src, i, struct, cont=True, rotate=rot, side=sides[i])
            leftover, _ = _render.draw(
                page, (RIGHT.x0, y, RIGHT.x1, RIGHT.y1), leftover, SIZES[-1])

    src.close()
    sheets = doc.page_count
    out = os.environ.get("FMT_SURVEY_OUT") or f"{folder}/{book} — Side by Side (Landscape).pdf"
    doc.save(out, garbage=4, deflate=True)
    # the size each text page was drawn at (text_size_survey.py compares a
    # book's sizes from these)
    small = sorted(k for k, s in used.items() if s == "cont." or s < BASE)
    json.dump({"text_size": BASE, "pages": {str(k): s for k, s in sorted(used.items())}},
              open(os.environ.get("FMT_SURVEY_OUT", "")[:-4] + ".sizes.json" if os.environ.get("FMT_SURVEY_OUT")
                   else f"{int_dir}/side_sizes.json", "w"), indent=0)
    if BASE != 9 or small:
        print(f"  text {BASE:g} pt: {len(used) - len(small)} of {len(used)} text pages"
              + (f"; smaller on pdf {', '.join(map(str, small[:20]))}{' …' if len(small) > 20 else ''}" if small else ""))
    doc.close()
    extra = f", +{cont_pages} continuation" if cont_pages else ""
    print(f"✓ Created: {Path(out).name}  ({n} spreads{extra} → {sheets} sheets; "
          f"{aligned} para-aligned)\n")
    created_count += 1

if created_count == 0:
    print("✗ No PDFs created (translations missing or failed)\n")
else:
    print(f"✓ Created {created_count} side-by-side PDF(s)\n")

print("=" * 60)
print("SIDE-BY-SIDE PDF GENERATION COMPLETE")
print("=" * 60 + "\n")
