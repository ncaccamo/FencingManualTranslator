#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""A book's footnote that runs over more than one paragraph, or on to the
next page, set in the English as body text (general rule 1, 2026-11-06).

The OCR reads a page top to bottom: the note's first paragraph starts "(1)"
and step 2 moves it into the page's notes (_tx_notes.extract_source_
footnotes), but a second paragraph of the same note, or the part of a note
carried over to the next page, has no mark of its own and stays in the text
-- often in the middle of a sentence that runs on to the next page
(Masiello pdf 210: «Questa è fra le guardie la migliore» between "almost
without the cooperation" and "active of muscles"; pdf 212: eight paragraphs
of note under three lines of text; Barbasetti pdf 24).

What tells them apart is the type: the book sets its notes smaller. The
scan's text layer gives each printed line's height, so the note area is the
run of lines at the foot of the page that are all smaller than every line
of text above them (the running head and folio left out). The source
paragraphs set there are the note; the English paragraphs at the same
places (when the source and the English have as many) move into the
page's notes: added to the "(N)" note before them on the page, or, before
any, as the continuation of the last page's note ("… "), only when that
note breaks off mid-sentence.

A note marked «¹», «(*)», «*» or «*)» instead of "(1)" (card
gen-step2-note-labels, 2026-12-30): step 2 recognizes only "(N)", so the
whole note stays in the English as text (Cordelois pdf 38 «¹ En escrime on
a la main tournée en tierce …» under the page's text; Marchionni 1847
«(*)», Danet «*», Saint-Martin «*)»). The same type test moves it: a source
paragraph opening on such a mark whose printed lines, from there to the
foot, are all in the smaller note type becomes a note line of its own,
mark and all, and its further paragraphs join it. A line of the text that
opens on an asterisk (a catalogue entry, «* * *») is in the text's type
and stays.
"""
import re

FN_HEADER = "___FOOTNOTES___"
_NOTE_MARK = re.compile(r"^\((\d{1,2})\)[ .]")
# a note's own mark other than "(N)": superscript figures, (*), *, *) -- one to
# three stars, then a space or line break («*Threat.* —», an italic word in
# the OCR's markdown, and «* * *» are no mark)
_MARKED = re.compile(r"^(?:[¹²³⁴⁵⁶⁷⁸⁹]{1,2}|\(\*{1,3}\)|\*{1,3}\)?)(?=\s)(?!\s+\*)")
_IMAGE = re.compile(r"\s*!\[.*\]\(.*\)\s*$")
_OPEN = re.compile(r"[^.!?»”\")\]…]\s*$")
# the text resumes: a titled section heading («§ 341. Differenza tra la lezione
# e l'assalto.», Florio pdf 199) -- a bare «§ 387.» over a quotation inside a
# note (Masiello pdf 278) is not one
_HEADING = re.compile(r"^§\s*\d+\s*[.—-]\s*\S.{2,}")
# the printer's signature line at the foot («MASIELLO, La scherma di sciabola.»)
_SIGNATURE = re.compile(r"^[A-ZÀ-Ý][A-ZÀ-Ý'’]{3,}\s*,")


def _norm(s):
    import _textlayer
    return _textlayer.norm(s)


def _lines(page):
    """The text layer's lines: (top, height, text), top to bottom, the
    running head / folio strip (top 9 %) and scraps of under six letters
    (scan noise like «OO > fc>», Masiello pdf 210) left out."""
    import fitz
    H = page.rect.height
    out = []
    for b in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            x0, y0, x1, y1 = ln["bbox"]
            if y0 / H >= 0.09 and len(_norm(t)) >= 6:
                out.append((y0 / H, y1 - y0, t))
    return sorted(out)


def _span_sizes(page):
    """The font size of each line _lines keeps (the median of its spans'),
    in the same order: where the scan's line boxes are uneven, the size the
    OCR layer gives tells the note type from the text's better (Cordelois
    pdf 38: boxes 35-54 high for both; sizes about 28 for the text, 22-23
    for the note)."""
    import fitz
    from statistics import median
    H = page.rect.height
    out = []
    for b in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            y0 = ln["bbox"][1]
            if y0 / H >= 0.09 and len(_norm(t)) >= 6:
                out.append((y0 / H, ln["bbox"][3] - y0, t, median(s["size"] for s in ln["spans"])))
    return [s for *_, s in sorted(out)]


def _marked_notes(sp, lines, at, small, foot_box):
    """The marked notes among the source paragraphs: {index of the mark's
    paragraph: True when its further paragraphs may follow it (the type
    test), False when only the marked paragraphs move (the box test)}.
    By type: the printed lines from the mark to the foot are all in the note
    type (line height, or the OCR layer's font size). By the layout
    detector's footnote box on the page, where the type says nothing (no
    text layer -- Marchionni 1847, Tiboldi -- or a mark the OCR dropped from
    the text, Danet pdf 234): the paragraph and every one after it are
    marked notes, or a printer's signature («S 3»)."""
    out = {}
    for j, q in enumerate(sp):
        if not _MARKED.match(q):
            continue
        if at and at[j] is not None and any(all(s[at[j]:]) for s in small):
            out[j] = True
        elif foot_box and all(_MARKED.match(sp[k]) or len(_norm(sp[k])) <= 4 for k in range(j + 1, len(sp))):
            out[j] = False
    return out


def _body_height(lines):
    """The text's type: the tallest line height that at least three lines
    share (a page of mostly note still has its few lines of text)."""
    from collections import Counter
    c = Counter(round(h) for _, h, _ in lines)
    common = [h for h, n in c.items() if n >= 3]
    return max(common) if common else None


def _paras(text):
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


def _locate(sp, lines):
    """For each source paragraph, the index of the text-layer line it starts
    on (in order down the page), or None."""
    from difflib import SequenceMatcher
    keys = [_norm(t) for _, _, t in lines]
    out, last = [], -1
    for q in sp:
        k = _norm(_NOTE_MARK.sub("", q))[:12]
        n = next((n for n in range(last + 1, len(lines)) if len(k) >= 6 and k in keys[n]), None)
        if n is None and len(k) >= 8:
            # a paragraph starts a printed line: its first letters against each
            # line's, for an OCR slip («mentre» for the printed «mente», the end
            # of a word broken over the page: Masiello pdf 280)
            n = next((n for n in range(last + 1, len(lines))
                      if SequenceMatcher(None, k, keys[n][:len(k)]).ratio() >= 0.75), None)
        if n is not None:
            last = n
        out.append(n)
    return out


def note_paragraphs(src_body, page, foot_box=False):
    """Indices of the source paragraphs (the OCR's image links left out) that
    are set as a note: after a "(N)" note whose printed lines, from there to
    the foot of the page, are all smaller than the text (that note's further
    paragraphs); or, before any "(N)", the run at the foot of a page whose
    lines are all smaller than every line above (a smaller-type paragraph
    of text, Masiello's «AVVERTENZA», included) and at most 0.8 of the
    text's size (a note carried over from the last page). [] when the type does not
    tell them apart (Barbasetti's text layer: 8-10 pt text, 6-8 pt notes).
    A marked note («¹ …», «(*) …») and, found by type, its further
    paragraphs (_marked_notes; `foot_box`: the layout detector found a
    footnote on the page)."""
    sp = [q for q in _paras(src_body) if not _IMAGE.match(q)]
    lines = _lines(page)
    body_h = _body_height(lines)
    if not body_h or len(lines) < 4:
        return sorted(_marked_notes(sp, None, None, [], foot_box))
    at = _locate(sp, lines)
    small = [h < 0.9 * body_h for _, h, _ in lines]
    sizes = _span_sizes(page)
    body_s = max((s for s in set(round(x) for x in sizes) if sum(round(x) == s for x in sizes) >= 3), default=None)
    small_s = [x < 0.9 * body_s for x in sizes] if body_s and len(sizes) == len(lines) else None
    marked = _marked_notes(sp, lines, at, [small] + ([small_s] if small_s else []), foot_box)
    out = set(marked)
    # a note's further paragraphs, after its "(N)", or after a marked note
    # found by type
    for j, q in enumerate(sp):
        if not (marked.get(j) or (_NOTE_MARK.match(q) and at[j] is not None and all(small[at[j]:]))):
            continue
        for k in range(j + 1, len(sp)):
            if _NOTE_MARK.match(sp[k]) or _MARKED.match(sp[k]) or _HEADING.match(sp[k]):
                break
            if at[k] is not None and at[k] < at[j]:
                break                     # set above the note: the OCR's order, not the page's
            if not _signature(sp, k):
                out.add(k)
    # a note carried over from the last page: the foot of a clean two-size page
    first_mark = next((j for j, q in enumerate(sp) if _NOTE_MARK.match(q) or _MARKED.match(q)), len(sp))
    top = next((n for n in range(len(lines)) if all(small[n:])), None)
    clean = bool(top) and max(h for _, h, _ in lines[top:]) < min(h for _, h, _ in lines[:top]) - 0.3 \
        and max(h for _, h, _ in lines[top:]) <= 0.8 * body_h
    if not clean and small_s:
        # the same test on the OCR layer's font sizes, where the line boxes
        # are uneven (Cordelois pdf 278: text boxes up to 119 high; note
        # type 22-23 to the text's 28, so 0.85 here)
        top = next((n for n in range(len(lines)) if all(small_s[n:])), None)
        clean = bool(top) and max(sizes[top:]) < min(sizes[:top]) - 0.3 and max(sizes[top:]) <= 0.85 * body_s
    if clean:
        start = next((j for j in range(first_mark) if at[j] is not None and at[j] >= top), None)
        if start is not None:
            for k in range(start, first_mark):
                if _HEADING.match(sp[k]):
                    break
                if not _signature(sp, k):
                    out.add(k)
    return sorted(out)


def _signature(sp, k):
    """The page's last paragraph is the printer's signature line: a few
    words opening on the author's name in capitals and a comma."""
    return k == len(sp) - 1 and len(sp[k].split()) <= 8 and bool(_SIGNATURE.match(sp[k]))


def move_into_notes(tr_page, src_body, page, prev_tr_page="", foot_box=False):
    """The page's English with its note paragraphs moved from the text into
    the notes, or None when nothing moves (no note area, the paragraphs do
    not line up, or a carried-over part whose last-page note did not break
    off)."""
    if page is None or not tr_page:
        return None
    idx = note_paragraphs(src_body, page, foot_box)
    if not idx:
        return None
    sp = [q for q in _paras(src_body) if not _IMAGE.match(q)]
    body, sep, notes = tr_page.partition(FN_HEADER)
    ep = _paras(body)
    plain = [j for j, q in enumerate(sp) if not _NOTE_MARK.match(q)]     # the source's text paragraphs
    if len(plain) != len(ep):
        return None
    note_lines = [l for l in notes.split("\n") if l.strip()]
    carried, added, moved, marked = [], {}, set(), []
    for j in idx:
        e = plain.index(j)
        if _MARKED.match(sp[j]):
            # a marked note: the English opens on the same kind of mark; one
            # line per mark when the OCR ran two notes together («¹ … \n² …»)
            if not _MARKED.match(ep[e]):
                return None
            marked.append([re.sub(r"\s+", " ", l).strip()
                           for l in re.split(r"\n(?=" + _MARKED.pattern[1:] + ")", ep[e]) if l.strip()])
            moved.add(e)
            continue
        mark = next((("*", k) if _MARKED.match(sp[k]) else _NOTE_MARK.match(sp[k]).group(1)
                     for k in range(j - 1, -1, -1)
                     if _NOTE_MARK.match(sp[k]) or _MARKED.match(sp[k])), None)   # the note it follows
        text = re.sub(r"\s+", " ", ep[e]).strip()
        if mark is None:
            carried.append(text)
        elif isinstance(mark, tuple):
            if mark[1] not in idx:
                return None              # its marked note stays in the text
            marked[[i for i in idx if _MARKED.match(sp[i])].index(mark[1])][-1] += " " + text
        else:
            added.setdefault(mark, []).append(text)
        moved.add(e)
    if carried and any(l.startswith("… ") for l in note_lines):
        return None                      # moved already: the paragraph at that place is another
                                         # (Cordelois pdf 300: a drill line, 2026-12-30)
    if carried:
        prev_notes = [l for l in (prev_tr_page or "").partition(FN_HEADER)[2].split("\n") if l.strip()]
        if not prev_notes or not _OPEN.search(prev_notes[-1]):
            return None                  # the last page's note did not break off
    for n, texts in added.items():
        k = next((k for k, l in enumerate(note_lines) if l.startswith(f"({n})")), None)
        if k is None:
            return None
        note_lines[k] = note_lines[k].rstrip() + " " + " ".join(texts)
    note_lines += [l for m in marked for l in m]
    if carried:
        note_lines.insert(0, "… " + " ".join(carried))
    new_body = "\n\n".join(q for e, q in enumerate(ep) if e not in moved)
    lead = "\n" if tr_page.startswith("\n") else ""
    return lead + new_body + "\n\n" + FN_HEADER + "\n" + "\n".join(note_lines) + "\n"


_NUMBERED = re.compile(r"^\(?(\d{1,2})[.)]\s+\S")


def numbered_run_in_text_type(src_body, page):
    """Step 2 takes a bare «1. … 2. …» run at the foot of a page for the
    book's notes (_tx_notes.extract_source_footnotes; Prévost sets notes so).
    True when the scan prints that run in the text's type -- drill lines, a
    list of hall rules (Danet pdf 177-179, Blengini pdf 115-117, Enrichetti
    pdf 128: body type, filed as notes; card gen-step2-note-labels,
    2026-12-30) -- so it stays text; False when it is in the smaller note
    type, or the text above refers to it («fendu¹»: Prévost-Jollivet pdf 201,
    a note its text layer gives the text's size); None when the scan cannot
    tell (no text layer, the run not found on it)."""
    if page is None:
        return None
    sp = [q for q in _paras(src_body) if not _IMAGE.match(q)]
    tail = len(sp)
    while tail > 0 and _NUMBERED.match(sp[tail - 1]):
        tail -= 1
    if tail == len(sp):
        return None
    if any(re.search(r"(?<=[^\W\d_])\s?(?:[¹²³]|\(1\)|<sup>\s*1)", q) for q in sp[:tail]):
        return False
    lines = _lines(page)
    if len(lines) < 4:
        return None
    at = _locate(sp, lines)
    first = next((at[j] for j in range(tail, len(sp)) if at[j] is not None), None)
    if first is None:
        return None
    # medians: one badly read line of an old scan does not decide it
    from statistics import median
    sizes = _span_sizes(page)
    if any(re.search(r"[^\W\d_]\s?[¹²³]", x) for _, _, x in lines[:first]):
        return False                     # the reference, where the OCR dropped it
    if first < 3:                        # hardly a line above to compare with
        return None
    ratio = median(sizes[first:]) / median(sizes[:first])
    return True if ratio >= 0.93 else False if ratio <= 0.87 else None
