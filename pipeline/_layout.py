# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Page-layout detection: which printed line is a running head.

olmOCR-2 transcribes well but is unreliable at telling a running head (the
small line in the top margin, usually beside the folio) from a title or the
first line of text -- the source of most header bugs in batch-2 review. A
layout-detection model answers exactly that question from the page image.

Model: docling-project/docling-layout-heron (IBM Docling; RT-DETR v2 trained
on DocLayNet; Apache-2.0), baked into the image at a pinned revision, CPU
only (~0.5 s/page). Classes include page_header, title, section_header,
text, picture, caption. Evaluation on all 1,673 pages of the 6-book corpus
(2026-09-25, review-notes/archive/experiments/TITLE_PROMPT_TEST.md): where it disagreed with the
text-heuristic headers, the scans sided with it on nearly every page checked.

Results are cached per book in intermediate/layout.json so the model never
runs twice for the same scan: {"model": <rev>, "pages": {idx: {"w", "h",
"boxes": [[label, score, [x0, y0, x1, y1] as fractions of the page]]}}}.
"""
import json
import re
import unicodedata
import os
import statistics

MODEL_DIR = os.environ.get("LAYOUT_MODEL_DIR", "/opt/layout/docling-layout-heron")
MODEL_REV = "8f39ad3c0b4c58e9c2d2c84a38465abf757272d8"
RENDER_DPI = 150
BODY = ("text", "list_item", "table", "footnote", "formula")
HEADISH = ("page_header", "section_header", "title")

_model = None


def _load():
    global _model
    if _model is None:
        import torch
        from transformers import RTDetrV2ForObjectDetection, RTDetrImageProcessor
        torch.set_num_threads(max(1, (os.cpu_count() or 2) - 2))
        proc = RTDetrImageProcessor.from_pretrained(MODEL_DIR, local_files_only=True)
        model = RTDetrV2ForObjectDetection.from_pretrained(MODEL_DIR, local_files_only=True).eval()
        _model = (torch, proc, model)
    return _model


def detect_page(page) -> dict:
    """page: a fitz Page. Returns {"w", "h", "boxes"} (boxes >= 0.3 score)."""
    import fitz
    from PIL import Image
    torch, proc, model = _load()
    pix = page.get_pixmap(dpi=RENDER_DPI, colorspace=fitz.csRGB)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    with torch.no_grad():
        out = model(**proc(images=img, return_tensors="pt"))
    det = proc.post_process_object_detection(
        out, target_sizes=torch.tensor([img.size[::-1]]), threshold=0.3)[0]
    lab = model.config.id2label
    boxes = [[lab[int(l)], round(float(s), 3),
              [round(float(v) / d, 4) for v, d in zip(b, (img.width, img.height) * 2)]]
             for s, l, b in zip(det["scores"], det["labels"], det["boxes"])]
    return {"w": img.width, "h": img.height, "boxes": boxes}


def scan_book(folder: str, pdf_path: str, force: bool = False, progress=print) -> dict:
    """Detect every page of the book's scan PDF into intermediate/layout.json
    (resuming a partial file). Returns the loaded/updated data."""
    import fitz
    path = f"{folder}/intermediate/layout.json"
    data = {"model": MODEL_REV, "pages": {}}
    if os.path.exists(path) and not force:
        data = json.load(open(path, encoding="utf-8"))
        if data.get("model") != MODEL_REV:
            data = {"model": MODEL_REV, "pages": {}}
    doc = fitz.open(pdf_path)
    todo = [i for i in range(len(doc)) if str(i) not in data["pages"]]
    for k, i in enumerate(todo, 1):
        data["pages"][str(i)] = detect_page(doc[i])
        if k % 25 == 0 or k == len(todo):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            if progress:
                progress(f"  layout: {k}/{len(todo)} page(s)")
    if not todo and not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    return data


def load(folder: str):
    path = f"{folder}/intermediate/layout.json"
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


# ---- plates printed sideways ---------------------------------------------
# A plate printed sideways on a portrait page (Masiello 1887, Prévost-
# Jollivet, Baudry, André) was embedded as it lies. Two signals, from data
# the pipeline already has:
#   the layout boxes  a level caption just under or over a picture: upright;
#                     one tall, narrow caption beside a large picture,
#                     centred on its height: sideways, its foot on that side
#                     (the caption is printed under the plate);
#   the text layer    (Google / Gallica scans) real words on the page running
#                     up (cw) or down (ccw), none across.
# A page is turned when the signals agree, or one says so and the other has
# nothing to say. Checked against the hand-made lists (Prévost-Jollivet 24 of
# 24, Baudry 12 of 13) and by eye on every book's turned plates (2026-11-07).
_TEXT_BOXES = ("caption", "text", "title", "page_header", "section_header", "list_item", "footnote")
_PIC_BOXES = ("picture", "figure", "image")
_WORD = re.compile(r"^[A-ZÀ-Ý]?[a-zà-ÿ]{3,}[.,;:]?$|^[A-ZÀ-Ý]{4,}[.,;:]?$")


def plate_boxes_say(entry):
    """One page's layout entry -> "none" (no large picture), "upright",
    "cw" / "ccw" (sideways, turn this way), "sideways" (but which way the
    boxes can't tell) or "unknown"."""
    W, H = entry["w"], entry["h"]
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    pics = [b[2] for b in entry["boxes"] if b[0] in _PIC_BOXES and b[1] >= 0.5
            and b[2][3] < 0.95 and area(b[2]) >= 0.04]       # not a digitiser's footer mark
    big = [p for p in pics if area(p) >= 0.15]
    if not big:
        return "none"
    for lab, sc, (x0, y0, x1, y1) in entry["boxes"]:
        if lab in _TEXT_BOXES and sc >= 0.3 and (x1 - x0) * W > 2 * (y1 - y0) * H and (y0 + y1) / 2 < 0.94:
            for px0, py0, px1, py1 in pics:
                if x0 < px1 and x1 > px0 and (-0.01 <= y0 - py1 < 0.06 or -0.01 <= py0 - y1 < 0.06):
                    return "upright"
                # the picture box takes in its captions (Robaglia scan 85): a
                # wide one level in its top or bottom quarter
                ph = py1 - py0
                if (x1 - x0 >= 0.25 and px0 <= x0 and x1 <= px1 + 0.01 and py0 <= y0 and y1 <= py1 + 0.01
                        and (y0 - py0 > 0.75 * ph or py1 - y1 > 0.75 * ph)):
                    return "upright"
    px0, py0, px1, py1 = max(big, key=area)
    pw, ph = px1 - px0, py1 - py0
    votes = set()
    for lab, sc, (x0, y0, x1, y1) in entry["boxes"]:
        if lab not in _TEXT_BOXES or sc < 0.3:
            continue
        w, h = (x1 - x0) * W, (y1 - y0) * H
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # a corner label or page number is not the caption (Florio scan 243)
        if h > 3 * w and h > 0.06 * H and abs(cy - (py0 + py1) / 2) < 0.2 * ph:
            if px1 - 0.25 * pw <= cx <= px1 + 0.1 and x1 < 0.985:
                votes.add("cw")
            elif px0 - 0.1 <= cx <= px0 + 0.25 * pw and x0 > 0.015:
                votes.add("ccw")
    # captions on both sides (a plate's title over it and its caption under
    # it, Gomard): sideways, but the boxes can't tell which side is the foot
    return votes.pop() if len(votes) == 1 else "sideways" if votes else "unknown"


def plate_text_says(page):
    """A source page's text layer -> "none", "across" (upright text),
    "cw" / "ccw" / "180" or "unknown". Only real words count: the text layer
    reads an engraving's hatching as junk (Danet scan 215, Gomard)."""
    import collections
    c = collections.Counter()
    foot = page.rect.height * 0.94
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            if (l["bbox"][1] + l["bbox"][3]) / 2 > foot:
                continue                # the digitiser's mark ("Google", Gomard)
            words = [w for w in "".join(s["text"] for s in l["spans"]).split() if _WORD.match(w)]
            n = sum(map(len, words))
            if not n:
                continue
            dx, dy = l["dir"]
            k = "h" if dx > 0.9 else "cw" if dy < -0.9 else "ccw" if dy > 0.9 else "180" if dx < -0.9 else None
            # a line's run far shorter than its letters: not where the
            # words lie (Gomard's sideways captions: each word a level line,
            # all stacked in one small box)
            x0, y0, x1, y1 = l["bbox"]
            size = max((sp["size"] for sp in l["spans"]), default=0)
            if k and (abs(x1 - x0) if k in ("h", "180") else abs(y1 - y0)) >= 0.35 * size * n:
                # one word a level line is a sideways caption read word by
                # word (André scan 47 «Parade» / «prime»), not level text
                if k == "h" and len(words) < 2:
                    continue
                c[k] += n
    side = {k: v for k, v in c.items() if k != "h"}
    if not side:
        return "across" if c.get("h", 0) >= 10 else "none"
    k = max(side, key=side.get)
    if side[k] >= 10 and side[k] > 3 * c.get("h", 0) and side[k] > 3 * (sum(side.values()) - side[k]):
        return k
    return "unknown"


def sideways_plates(folder: str, books_dir: str = "/data/books") -> dict:
    """{0-based scan page: "cw" | "ccw" | "180" | "sideways"}: the plates
    printed sideways, found from the layout boxes and the source scan's text
    layer (see above); "sideways": which way is not known (a book rule
    gives it). {} without a layout.json."""
    lay = load(folder)
    if not lay:
        return {}
    stem = os.path.basename(folder.rstrip("/")).replace("_translated", "")
    src = None
    try:
        import fitz
        if os.path.exists(f"{books_dir}/{stem}.pdf"):
            src = fitz.open(f"{books_dir}/{stem}.pdf")
    except ImportError:
        pass
    out = {}
    for k, entry in lay.get("pages", {}).items():
        n = int(k)
        b = plate_boxes_say(entry)
        if b in ("none", "upright"):
            continue
        t = plate_text_says(src[n]) if src is not None and n < len(src) else "none"
        if t in ("cw", "ccw", "180") and b in (t, "unknown", "sideways"):
            out[n] = t
        elif b in ("cw", "ccw") and t in ("none", b):
            out[n] = b
        elif b == "sideways" and t in ("none", "unknown"):
            out[n] = "sideways"
    return out


def no_running_heads(folder: str, books_dir: str = "/data/books") -> bool:
    """The reviewer's [book] running_heads = false (_overrides.py): the
    book prints none, and the detector's page_header box on its pages is
    the page number (Florio's "~ 3 ~", Bruno's "19", Lambertini's corner
    folio -- scan-checked 2026-10-05)."""
    import _overrides
    try:
        ov = _overrides.load(os.path.basename(folder.rstrip("/")).replace("_translated", ""),
                             books_dir)
    except _overrides.OverridesError:
        return False
    return ov["book"].get("running_heads") is False


def head_pages(folder: str, n: int):
    """The n pages' layout entries for the running-head decision, or None
    without a layout.json. In a book set to print no running heads the
    page_header boxes (its page numbers) are left out, so only the OCR's
    own HEADER says a page has a head."""
    lay = load(folder)
    if not lay:
        return None
    pages = [lay["pages"].get(str(i), {"boxes": []}) for i in range(n)]
    if no_running_heads(folder):
        pages = [dict(p, boxes=[b for b in p["boxes"] if b[0] != "page_header"]) for p in pages]
    return pages


# ---- decisions -------------------------------------------------------------

def _yc(b): return (b[2][1] + b[2][3]) / 2
def _hgt(b): return b[2][3] - b[2][1]
def _wid(b): return b[2][2] - b[2][0]
def _horiz(b): return _wid(b) > 2 * _hgt(b) and _yc(b) < 0.25


def header_band(pages: list):
    """Where this book prints its running head: (y_lo, y_hi, max_height) as
    page fractions, from the confident page_header boxes; None if too few."""
    heads = [b for p in pages for b in p["boxes"] if b[0] == "page_header" and b[1] >= 0.7]
    if len(heads) < 10:
        return None
    ys = [_yc(b) for b in heads]
    m = statistics.median(ys)
    mad = statistics.median([abs(y - m) for y in ys])
    w = max(0.012, 4 * mad)
    return (m - w, m + w, statistics.median([_hgt(b) for b in heads]) * 2.0)


def no_head_pages(folder: str, own_headers: list) -> set:
    """Page indices the detector is sure print NO running head, given the
    OCR model's own HEADER per page (before any promotion). The page parse
    must not add a running head to these -- by lifting a body line or by
    carrying one over from neighbouring pages (stage 2; all 32 such
    disagreements on Gomard / Kirchhoffer / Prévost were the pipeline's own
    additions: chapter titles, plates, title pages -- scan-checked). Empty
    when the book has no layout.json."""
    pages = head_pages(folder, len(own_headers))
    if pages is None:
        return set()
    band = header_band(pages)
    out = set()
    for i, own in enumerate(own_headers):
        own = (own or "").strip()
        # a plate's own label read into HEADER ("Pl. 2.", "Planche V.") is
        # not a running head (La Boëssière's plates)
        if re.match(r"(?i)(?:pl\.?|planche|fig\.?)\s*[\divxlc]", own):
            own = ""
        printed, unsure, _ = running_head(pages[i], band, bool(own) and own.lower() != "none")
        if not printed and not unsure:
            out.add(i)
    return out


def disputed_heads(folder: str, own_headers: list) -> set:
    """Page indices where the OCR reported a running head but the detector
    sees none on the page (its "unsure" case: only the OCR's word says
    printed). See settle_disputed_heads() in _ocr_heads.py."""
    pages = head_pages(folder, len(own_headers))
    if pages is None:
        return set()
    band = header_band(pages)
    out = set()
    for i, own in enumerate(own_headers):
        own = (own or "").strip()
        if not own or own.lower() in ("none", "[none]"):
            continue
        printed, unsure, _ = running_head(pages[i], band, True)
        if not printed:
            out.add(i)
    return out


def running_head(page: dict, band, vlm_header: bool) -> tuple:
    """Does this page print a running head? -> (decision, unsure, reason).

    - a page_header box (>= 0.5) that is wide, not tall, in the top quarter
    - or a heading-class box (>= 0.4) sitting in the book's own running-head band
    - or: the first text box starts in that band AND olmOCR reported a
      header -- the detector merged the running head into the paragraph box
    unsure = the detector and olmOCR disagree and geometry can't settle it."""
    bx = page["boxes"]
    strong = [b for b in bx if b[0] == "page_header" and b[1] >= 0.5 and _horiz(b)]
    banded = [b for b in bx if band and b[0] in HEADISH and b[1] >= 0.4 and _horiz(b)
              and band[0] <= _yc(b) <= band[1] and _hgt(b) <= band[2]]
    if strong:
        return True, False, "detector"
    if banded:
        return True, not vlm_header, "book's running-head position"
    first = min((b for b in bx if b[0] in BODY and b[1] >= 0.5), key=lambda b: b[2][1], default=None)
    merged = bool(band and first and band[0] - 0.01 <= first[2][1] <= band[1])
    if vlm_header and merged:
        return True, False, "text starts at the running-head position"
    return False, vlm_header, "no running head detected"


# ---- where the book prints its page number and running head ---------------

def _slot(b, page=None):
    """'L' / 'C' / 'R': where a box sits across the page. (Not measured
    against the text block: the detector's text boxes often miss part of
    its width -- Masiello's centred heads came out "R".)"""
    c = (b[2][0] + b[2][2]) / 2
    return "L" if c < 0.38 else "R" if c > 0.62 else "C"


def _page_numbers_setting(folder: str):
    import _overrides
    try:
        ov = _overrides.load(os.path.basename(folder.rstrip("/")).replace("_translated", ""))
    except _overrides.OverridesError:
        return None
    return ov["book"].get("page_numbers")


def folio_plan(folder: str, folios: list):
    """Where the book prints its page number and running head, learned from
    the scans (reviewer, 2026-10-18: the English mirrors the book's places).
    `folios` = each page's PAGE_NUMBER. Returns {"odd": side, "even": side},
    side = {"folio": ("top"|"bottom", "L"|"C"|"R"), "head": "L"|"C"|"R"},
    from the detector's boxes on pages with a read folio -- a narrow box in
    the top or bottom margin is the number, the widest other one at the top
    the head.
    The side is learned per odd / even folio, not assumed: Kirchhoffer has
    its odd numbers on the left. None when the scans don't say clearly
    (no layout.json, too few pages, or under 80 % agreement): then the PDFs
    keep their old fixed layout."""
    import collections
    set_by_hand = _page_numbers_setting(folder)
    if set_by_hand:
        where, _, kind = set_by_hand.rpartition("-")
        where = where or "top"
        odd, even = {"outer": ("R", "L"), "inner": ("L", "R"), "centre": ("C", "C")}[kind]
        return {"odd": {"folio": (where, odd), "head": "C"},
                "even": {"folio": (where, even), "head": "C"}}
    lay = load(folder)
    if not lay:
        return None
    # the raw boxes: in a book set to print no running heads, head_pages()
    # drops the top boxes -- which are exactly its page numbers
    pages = [lay["pages"].get(str(i), {"boxes": []}) for i in range(len(folios))]
    lone = 0.1 if no_running_heads(folder) else 0.05
    seen = {p: collections.Counter() for p in ("odd", "even")}
    heads = {p: collections.Counter() for p in ("odd", "even")}
    for page, num in zip(pages, folios):
        if not re.fullmatch(r"\d+", (num or "").strip()):
            continue
        par = "odd" if int(num) % 2 else "even"
        bx = [b for b in page["boxes"] if b[1] >= 0.5]
        # the number is the narrowest box in the margin -- a one-word head
        # ("ÉPÉE", Kirchhoffer) is nearly as narrow, so never just the first
        tops = sorted((b for b in bx if b[0] == "page_header" and _yc(b) < 0.15), key=_wid)
        bot = [b for b in bx if b[0] == "page_footer" and _yc(b) > 0.85 and _wid(b) < 0.1]
        top = tops[0] if tops and _wid(tops[0]) < 0.1 and (len(tops) > 1 or _wid(tops[0]) < lone) else None
        if top and not bot:
            seen[par][("top", _slot(top, page))] += 1
        elif bot and not top:
            seen[par][("bottom", _slot(min(bot, key=_wid), page))] += 1
        rest = [b for b in tops if b is not top]
        if rest:
            heads[par][_slot(max(rest, key=_wid), page)] += 1
    plan = {}
    for par in ("odd", "even"):
        total = sum(seen[par].values())
        if total < 10:
            return None
        where, n = seen[par].most_common(1)[0]
        if n < 0.8 * total:
            return None
        # the head: where most pages print it (a stretch of shifted scans
        # mustn't move it -- Masiello 1887 has 63 of 270 off to one side);
        # never on the number's side of a shared top line
        head = heads[par].most_common(1)[0][0] if heads[par] else "C"
        if where[0] == "top" and head == where[1]:
            head = "C"
        plan[par] = {"folio": where, "head": head}
    return plan


def page_side(plan, folios: list, i: int):
    """The plan's side for page i: by its own folio, else by the nearest
    page with a read one (pages alternate), else None. A roman folio counts
    too (reviewer, 2026-11-14: Jacob-André's long prefaces, "v" odd like 5,
    fell back to the fixed layout more than 12 pages before page 1)."""
    if not plan:
        return None
    from _ocr_folios import _roman_to_int

    def num(s):
        s = (s or "").strip()
        return int(s) if re.fullmatch(r"\d+", s) else _roman_to_int(s)

    for d in range(0, 12):
        for k in ((i - d, i + d) if d else (i,)):
            if 0 <= k < len(folios) and num(folios[k]):
                odd = (num(folios[k]) + (i - k)) % 2
                return plan["odd" if odd else "even"]
    return None


def two_part_heads(folder: str, headers: list) -> bool:
    """Does the book really print two-part running heads (a topic left, a
    subtopic right: Kirchhoffer's plates, "ÉPÉE ... LA GARDE")? Step 1 also
    splits a head the OCR read on two lines or with a wide gap -- one
    printed line in every other book checked (Jacob-André "CONSEILS AUX
    TÉMOINS.", Prévost-Jollivet, Gomard, Masiello; 2026-10-18). Yes only when
    the scans show two separate head boxes on 3+ such pages (Kirchhoffer 13,
    every other book 0); else the PDFs join the halves into one line."""
    lay = load(folder)
    if not lay:
        return False
    two = 0
    for k, h in enumerate(headers):
        if "\t" not in (h or ""):
            continue
        bx = sorted((b for b in lay["pages"].get(str(k), {"boxes": []})["boxes"]
                     if b[0] == "page_header" and b[1] >= 0.5 and _yc(b) < 0.15 and _wid(b) >= 0.06),
                    key=lambda b: b[2][0])
        apart = []
        for b in bx:
            if not apart or b[2][0] > apart[-1][2][2]:
                apart.append(b)
        two += len(apart) >= 2 and apart[1][2][0] - apart[0][2][2] > 0.1
    return two >= 3


def ornaments(folder: str, i: int) -> list:
    """Small marks the detector boxes between paragraphs -- a section
    divider (Joseph-Renaud's ⁂, which the OCR never reads: dropped on about
    half its pages, format review 2026-10-22): boxes under 6 % of the page
    wide and 3 % high, mid-page (not the head or foot margins), centred in
    the text column. Their heights (0-1, top down), one per mark. The
    caller still checks that no line of text runs through one (a note
    marker, a short word)."""
    pages = load(folder)
    page = (pages or {}).get("pages", {}).get(str(i)) if pages else None
    if not page:
        return []
    boxes = page.get("boxes", [])
    text = [b for b in boxes if b[0] in ("text", "list_item") and _wid(b) > 0.3]
    if not text:
        return []
    mid = statistics.median((b[2][0] + b[2][2]) / 2 for b in text)
    out = []
    for b in boxes:
        x0, y0, x1, y1 = b[2]
        if (x1 - x0) < 0.06 and (y1 - y0) < 0.03 and 0.15 < y0 < 0.9 and abs((x0 + x1) / 2 - mid) < 0.06:
            y = round((y0 + y1) / 2, 3)
            if all(abs(y - o) > 0.01 for o in out):
                out.append(y)
    return sorted(out)


def block_places(folder: str, i: int, n_paras: int, as_one: bool = False):
    """For a page of a few short paragraphs -- picture captions, a title
    page, a dedication: where each text block sits on the scan, top to
    bottom, as [(how far down 0-1, centred?)]: the boxes the detector reads
    as text, caption or heading, outside the head and foot margins, merged
    where they touch. Only when there are exactly `n_paras` of them, so each
    English paragraph can be drawn level with its own and centred like it
    (Kirchhoffer pdf 66's captions, its title pages; 2026-10-18); else None."""
    lay = load(folder)
    if not lay:
        return None
    page = lay["pages"].get(str(i))
    if not page:
        return None
    bx = sorted((b for b in page["boxes"] if b[0] in ("caption", "text", "title", "section_header",
                                                      "list_item", "footnote") and b[1] >= 0.5
                 and 0.1 < _yc(b) < 0.92), key=lambda b: b[2][1])
    groups = []
    for b in bx:
        if groups and b[2][1] <= groups[-1][1] + 0.02:
            g = groups[-1]
            g[1], g[2], g[3] = max(g[1], b[2][3]), min(g[2], b[2][0]), max(g[3], b[2][2])
        else:
            groups.append([b[2][1], b[2][3], b[2][0], b[2][2]])
    if as_one and n_paras == 1 and len(groups) > 1:
        # a title page the English sets as one block (author and title on
        # two lines) and the detector reads as two: it starts level with the
        # first (Barbasetti pdf 3 sat at the top of the column)
        groups = [[groups[0][0], groups[-1][1], min(g[2] for g in groups), max(g[3] for g in groups)]]
    if len(groups) != n_paras or not n_paras:
        return None
    body = [b for b in page["boxes"] if b[0] in BODY + ("caption", "picture") and b[1] >= 0.5]
    # the frame: boxes a fifth of the page wide or more -- a library stamp,
    # a shelf mark or a corner badge is narrower and would pull the frame
    # aside (Kirchhoffer pdf 6: the Larousse corner badge made the centred
    # subtitles look flush left)
    body = [b for b in body if _wid(b) >= 0.2] or body
    x0 = min((b[2][0] for b in body), default=0.1)
    x1 = max((b[2][2] for b in body), default=0.9)
    return [(g[0], abs((g[2] - x0) - (x1 - g[3])) < 0.06 * (x1 - x0) and (g[3] - g[2]) < 0.85 * (x1 - x0))
            for g in groups]


def picture_caption(folder: str, i: int):
    """(top, bottom), 0-1 down the scan, of a wide caption set right under a
    picture on a page of text (Kirchhoffer pdf 12, 42: «L'Éducation d'un
    prince ...» under the woodcut) -- the English page draws its caption
    there, centred (reviewer, 2026-10-22). None if there is no such box."""
    lay = load(folder)
    page = lay and lay["pages"].get(str(i))
    if not page:
        return None
    pics = [b[2] for b in page["boxes"] if b[0] == "picture" and b[1] >= 0.5 and b[2][2] - b[2][0] >= 0.3]
    for b in sorted((b for b in page["boxes"] if b[0] == "caption" and b[1] >= 0.5), key=lambda b: b[2][1]):
        x0, y0, x1, y1 = b[2]
        if x1 - x0 >= 0.3 and any(y0 - 0.06 <= p[3] <= y0 + 0.01 for p in pics):
            return y0, y1
    return None


def caption_places(folder: str, i: int, n: int):
    """How far down the scan (0-1) the page's `n` picture captions sit --
    the detector's caption boxes, top to bottom, when there are exactly n
    (Kirchhoffer pdf 92: a plate page with only its caption, 78 % down);
    else None."""
    lay = load(folder)
    page = lay and lay["pages"].get(str(i))
    if not page:
        return None
    caps = sorted((b for b in page["boxes"] if b[0] == "caption" and b[1] >= 0.5), key=lambda b: b[2][1])
    merged = []
    for b in caps:
        if merged and b[2][1] <= merged[-1][1] + 0.02:
            merged[-1][1] = max(merged[-1][1], b[2][3])
        else:
            merged.append([b[2][1], b[2][3]])
    return [m[0] for m in merged] if len(merged) == n and n else None


# ---- pictures (English-only PDF, 2026-11-04) -------------------------------

_LAY_CACHE = {}


def _lay(folder):
    if folder not in _LAY_CACHE:
        _LAY_CACHE[folder] = load(folder)
    return _LAY_CACHE[folder]


def _overlap(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def pictures(folder: str, i: int, score: float = 0.8, whole: bool = True, sideways: bool = False) -> list:
    """The pictures the detector boxed on page i: (x0, y0, x1, y1) fractions,
    top to bottom. Confident boxes only (0.8+), a box mostly inside a
    stronger one dropped, and the detector's usual non-pictures left out: a
    sliver (under 15 % wide or 5 % high), the scanner's watermark strip at
    the foot ("Digitized by Google": Gomard, Prévost-Jollivet), and a
    decorated capital -- a small box at the text's left edge (Joseph-Renaud
    pdf 28, 74), whose letter is already in the English. The step-3 caller
    still checks the box holds ink. `score`: 0.6 on a page with no text of
    its own, where the detector rates plates and frontispieces 0.6-0.75;
    `whole=False` leaves out a box that is the whole scan. `sideways`: the
    book's .rotate turns this page, so a printed caption runs down the
    picture's side as a tall thin strip the detector rates low (0.35-0.5,
    as caption, text or page header: Gomard's Planches) -- cut those off
    too. Checked on the scans of Barbasetti,
    Masiello, Gomard, Prévost-Jollivet, Joseph-Renaud, Kirchhoffer,
    2026-11-04."""
    lay = _lay(folder)
    page = (lay and lay["pages"].get(str(i))) or {}
    if not page and i not in added_pictures(folder):
        return []
    boxes = page.get("boxes", [])
    text = [b[2] for b in boxes if b[0] in ("text", "list_item") and b[1] >= 0.5 and _wid(b) > 0.3]
    left = min((t[0] for t in text), default=None)
    out = []
    for b in sorted((b for b in boxes if b[0] == "picture" and b[1] >= score), key=lambda b: -b[1]):
        x0, y0, x1, y1 = b[2]
        w, h = x1 - x0, y1 - y0
        small = w < 0.15 or h < 0.05 or w * h < 0.012
        if small and not (b[1] >= 0.85 and w >= 0.08 and h >= 0.015 and w * h >= 0.0015):
            continue                                    # a sliver; a small ornament the detector is sure of stays
                                                        # (Joseph-Renaud's title vignettes pdf 12, 18, tailpiece pdf 310; Barbasetti's leaf tailpieces pdf 86, 106)
        if not whole and w > 0.9 and h > 0.9:           # the whole scan: a cover, an endpaper
            continue
        if y0 > 0.85 and h < 0.08:                      # watermark strip at the foot
            continue
        if left is not None and w < 0.2 and h < 0.15 and abs(x0 - left) < 0.03:
            continue                                    # a decorated capital
        if any(_overlap(b[2], o) > 0.5 * w * h for o in out):
            continue
        # a weaker box round a stronger one, with a margin on every side, that
        # it fills a third of or more: the plate's printed frame or the page
        # round it, drawn again (Kirchhoffer pdf 17). Not a box the stronger
        # one only touches inside (Tiboldi pdf 7: the hand of a whole figure)
        if any(o[0] - x0 >= 0.02 and o[1] - y0 >= 0.02 and x1 - o[2] >= 0.02 and y1 - o[3] >= 0.02
               and (o[2] - o[0]) * (o[3] - o[1]) >= w * h / 3 for o in out):
            continue
        out.append(b[2])
    for bx in added_pictures(folder).get(i, []):
        # a picture boxed by hand in .pictures ("add:"): one the detector
        # missed (Masiello pdf 164, a faint line drawing), or a better box
        # for one it found, which it replaces (Gomard pdf 347: the detector's
        # box took in the sideways «Planche III.» beside the plate)
        area = (bx[2] - bx[0]) * (bx[3] - bx[1])
        out = [o for o in out if _overlap(bx, o) <= 0.5 * min(area, (o[2] - o[0]) * (o[3] - o[1]))]
        out.append(bx)
    caps = [c[2] for c in boxes if c[0] == "caption" and c[1] >= 0.5]
    strips = [c[2] for c in boxes if sideways and c[0] in ("caption", "text", "page_header") and c[1] >= 0.3
              and c[2][2] - c[2][0] < 0.1 and c[2][3] - c[2][1] > 0.25]
    trimmed = []
    for x0, y0, x1, y1 in out:
        # the printed "Fig. 14" inside the box's foot: cut above it, the
        # English caption is set under the picture (Barbasetti pdf 54)
        for c in caps:
            if c[0] >= x0 - 0.01 and c[2] <= x1 + 0.01 and y0 + 0.6 * (y1 - y0) < c[1] < y1:
                y1 = min(y1, c[1] - 0.003)
            elif c[1] >= y0 - 0.01 and c[3] <= y1 + 0.01 and x0 + 0.6 * (x1 - x0) < c[0] < x1:
                x1 = min(x1, c[0] - 0.003)   # a sideways plate's caption down its right edge (Gomard pdf 351-367)
            elif c[1] >= y0 - 0.01 and c[3] <= y1 + 0.01 and x0 < c[2] < x0 + 0.4 * (x1 - x0):
                x0 = max(x0, c[2] + 0.003)
        for c in strips:                # a sideways plate's caption lines, low-rated
            if c[1] >= y0 - 0.03 and c[3] <= y1 + 0.03 and x0 + 0.6 * (x1 - x0) < c[0] < x1:
                x1 = min(x1, c[0] - 0.003)
            elif c[1] >= y0 - 0.03 and c[3] <= y1 + 0.03 and x0 < c[2] < x0 + 0.4 * (x1 - x0):
                x0 = max(x0, c[2] + 0.003)
        trimmed.append((x0, y0, x1, y1))
    # reading order: rows (boxes whose heights overlap by half), then left to right
    # (Kirchhoffer pdf 59: Fig. 8 left, Fig. 9 right)
    rows = []
    for bx in sorted(trimmed, key=lambda r: r[1]):
        for row in rows:
            ry0, ry1 = min(q[1] for q in row), max(q[3] for q in row)
            if min(ry1, bx[3]) - max(ry0, bx[1]) > 0.5 * min(ry1 - ry0, bx[3] - bx[1]):
                row.append(bx)
                break
        else:
            rows.append([bx])
    return [bx for row in rows for bx in sorted(row, key=lambda r: r[0])]


def clip_at_text(box, page):
    """A picture box cut where it takes in a printed line of the text above
    or below it (owner, 2026-11-16; Kirchhoffer pdf 103: the vignette's box
    took in «de chaque poule, le classement des tireurs»). Only a line of the
    scan's text layer that runs across the box's edge -- its middle inside
    the box's top or foot fifth -- and on past the box's side by 3 % of the
    page: the text column, not words inside the drawing (a stamp's own
    lettering, Jacob-André pdf 195) and not a caption under it. Unchanged
    without a text layer."""
    if page is None:
        return box
    x0, y0, x1, y1 = box
    W, H = page.rect.width, page.rect.height
    try:
        words = page.get_text("words")
    except Exception:                       # noqa: BLE001 -- no usable layer
        return box
    lines = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    h, top, foot = y1 - y0, y0, y1          # bands from the box as found: no cascade
    for ws in lines.values():
        lx0, ly0 = min(w[0] for w in ws) / W, min(w[1] for w in ws) / H
        lx1, ly1 = max(w[2] for w in ws) / W, max(w[3] for w in ws) / H
        if sum(len(w[4]) for w in ws) < 12 or ly1 - ly0 > 0.04:
            continue                        # a scrap, or not one printed line
        if min(x1, lx1) - max(x0, lx0) < 0.8 * (x1 - x0) or not (lx0 < x0 - 0.03 or lx1 > x1 + 0.03):
            continue                        # beside the picture (text set round a vignette, Prévost 1886 pdf 41)
        mid, lh = (ly0 + ly1) / 2, ly1 - ly0
        # at the box's top -- inside its top fifth, across its edge, or just
        # above it: the layer's line box stops short of the letters' feet
        # (Kirchhoffer pdf 103, Barbasetti Fig. 29 pdf 73, the bottle pdf 192)
        if mid < top + 0.2 * h and top - 0.8 * lh < ly1 < top + 0.2 * h:
            y0 = max(y0, ly1 + 0.35 * lh)
        elif foot - 0.2 * h < mid < foot and ly0 > foot - 0.2 * h:
            y1 = min(y1, ly0 - 0.002)
    return (x0, y0, x1, y1)


def picture_captioned(folder: str, i: int, box) -> bool:
    """A caption box set right under (or just over) the picture: a numbered
    figure ("Fig. 25"), not a decoration."""
    lay = _lay(folder)
    page = lay and lay["pages"].get(str(i))
    if not page:
        return False
    for b in page.get("boxes", []):
        if b[0] != "caption" or b[1] < 0.5:
            continue
        x0, y0, x1, y1 = b[2]
        across = min(x1, box[2]) - max(x0, box[0]) > 0
        if across and (-0.01 <= y0 - box[3] <= 0.07 or -0.01 <= box[1] - y1 <= 0.05):
            return True
    return False


def caption_box(folder: str, i: int, box):
    """The caption box set right under (or just over) the picture, as
    picture_captioned() finds it: (x0, y0, x1, y1), 0-1 of the scan, or
    None."""
    lay = _lay(folder)
    page = lay and lay["pages"].get(str(i))
    caps = [b[2] for b in (page or {}).get("boxes", []) if b[0] == "caption" and b[1] >= 0.5
            and min(b[2][2], box[2]) - max(b[2][0], box[0]) > 0]
    # under the picture first: a caption just over it is often the one under
    # the picture above (André pdf 371: «Fig. 43.» between two pictures)
    under = [c for c in caps if -0.01 <= c[1] - box[3] <= 0.07]
    over = [c for c in caps if -0.01 <= box[1] - c[3] <= 0.05]
    return tuple(under[0]) if under else tuple(over[0]) if over else None


_BARE_LABEL = re.compile(r"\(?\s*(fig(?:ura|ure)?\.?)\s*(\d+)\s*(bis)?\s*\.?\s*\)?", re.I)

_FIG_LINE = r"fig(?:ure|\.)?\s*\d+[a-z]?\.?"


def label_lines(figs: list):
    """The pattern for a page's figure label lines («Fig. 5» on a line of
    its own; group 1 is the label as drawn). A caption the reviewer decided
    that is a label in parentheses («(Fig. 30)», as printed under the
    picture, Barbasetti pdf 74) is one too, parentheses kept -- only that
    line: other «(Fig. N)» lines are references set under a heading."""
    alts = [_FIG_LINE]
    for f in figs or []:
        cap = (f.get("caption_en") or "").strip()
        if f.get("decided") and re.fullmatch(r"\(\s*" + _FIG_LINE + r"\s*\)", cap, re.I):
            alts.insert(0, re.escape(cap))
    return re.compile(r"(?im)^[ \t]*(?:<i>)?(" + "|".join(alts) + r")(?:</i>)?[ \t]*$")


def printed_label(folder: str, i: int, box, page):
    """The picture's printed caption when it is a bare figure label: the
    scan's text layer, inside the width and height of the caption box under
    (or over) the picture, reads «Fig. 5» and nothing else -> "Fig. 5"
    (Barbasetti: the OCR recorded a heading or a description of the picture
    as its caption, or nothing, pdf 44-164). "Fig." when the label's number
    did not come through. None for anything else -- a fuller printed caption
    («FIG. 1. — LA GARDE …») keeps the recorded one."""
    cb = caption_box(folder, i, box)
    if cb is None or page is None:
        return None
    import _textlayer
    try:
        pieces = _textlayer.page_pieces(page)
    except Exception:
        return None
    W, H = page.rect.width, page.rect.height
    text = " ".join(t for x0, y, t, x1 in pieces
                    if cb[1] - 0.012 <= y / H <= cb[3] + 0.012
                    and x0 / W >= cb[0] - 0.03 and x1 / W <= cb[2] + 0.03).strip()
    if re.fullmatch(r"(?i)\(?\s*fig(?:ura|ure)?\.?\s*\)?", text):
        return "Fig."                     # the number too faint for the layer (Barbasetti pdf 60)
    if not _BARE_LABEL.fullmatch(text):
        return None
    return re.sub(r"\s+", " ", text.strip())     # as printed: «Fig. 82.», «FIG. 5», «(Fig. 30)» (Barbasetti pdf 74)


def paras(text):
    """Paragraphs: blocks between blank lines, stripped."""
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


def caption_paras(tr_body, src_body, src_page, folder, i, boxes):
    """Paragraphs of the English that are a picture's printed caption, set
    in the text by the OCR as well (general rule 2, 2026-11-06: Kirchhoffer
    pdf 52 «Schéma A.», Prévost-Jollivet pdf 282-305 «Le corps-à-corps.»,
    «En joue.»): {picture index: English paragraph index}. A source
    paragraph is the caption when the scan's text layer prints it inside
    the detector's caption box under (or over) that picture; its English is
    the paragraph at the same place, so only when the source and the
    English have as many paragraphs and both are short. The next paragraph
    is the caption's too when the detector's larger caption box around both
    (or the one right under it) holds its printed line (Blengini pdf 56: «Scuola C. A. Blengini» over
    «(Posizione della Parata di Fianco destro fig. N. 16).», the layer's
    «{Posizione … N. i6)» close enough): {picture index: (paragraph
    indices)}. Needs a text layer; without one, nothing."""
    if src_page is None:
        return {}
    sp = paras("\n".join(l for l in (src_body or "").splitlines()
                          if not re.match(r"\s*!\[.*\]\(.*\)\s*$", l)))     # the OCR's image links
    ep = paras(tr_body)
    if not sp or len(sp) != len(ep):
        return {}
    try:
        import _textlayer
        lines = _textlayer.page_lines(src_page)
    except Exception:
        return {}
    if not lines:
        return {}
    H = src_page.rect.height
    from difflib import SequenceMatcher
    lay = _lay(folder)
    all_caps = [c[2] for c in ((lay and lay["pages"].get(str(i))) or {}).get("boxes", []) if c[0] == "caption"]
    short = lambda j: len(sp[j].split()) <= 25 and len(ep[j].split()) <= 30
    out, used = {}, set()
    for k, b in enumerate(boxes):
        cb = caption_box(folder, i, b)
        if cb is None:
            continue
        band = lambda y0, y1: _textlayer.norm(" ".join(t for x0, y, t, x1 in lines if y0 <= y / H <= y1))
        # the lines that start inside the box: the next line of text can
        # start just under it (Spinnewyn pdf 72, «un seul instant» under Fig. 53)
        printed = band(cb[1] - 0.012, cb[3])
        if len(printed) < 4:
            continue
        # a caption's second line, in a larger caption box around both or a
        # caption box right under it (Blengini pdf 56, 58)
        big = [c for c in all_caps if (cb[1] - 0.02 <= c[1] <= cb[1] + 0.01 or -0.01 <= c[1] - cb[3] <= 0.03)
               and c[3] >= cb[3] + 0.015]
        below = band(cb[3] + 0.0001, max(c[3] for c in big) + 0.005) if big else ""
        whole = band(cb[1] - 0.012, max(c[3] for c in big) + 0.005) if big else ""
        # the closest paragraph, not the first close enough: a numbered heading
        # over the picture can read like its caption («§ 27. — Molinello di
        # testa a destra.» over the caption «Molinello di testa a destra.»,
        # Masiello 1902 saber pdf 69, 71, 72, 97; 2026-12-29)
        best = None
        # ties (the comparison keeps letters only, so «§ 27. —» drops out):
        # the paragraph closest with its numbers kept
        raw = lambda t: re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", "", t or "").lower()))
        printed_raw = raw(" ".join(t for x0, y, t, x1 in lines if cb[1] - 0.012 <= y / H <= cb[3]))
        for j, q in enumerate(sp):
            nq = _textlayer.norm(q)
            if len(nq) < 4 or not short(j) or j in used:
                continue
            # exact, or a letter or two misread in a longer one («Blengiui»,
            # Blengini pdf 57)
            r = 2.0 if nq == printed else (SequenceMatcher(None, nq, printed).ratio() if len(nq) >= 10 else 0.0)
            if r >= 0.9:
                js = [j]
                if below and j + 1 < len(sp) and short(j + 1) and j + 1 not in used:
                    nxt = _textlayer.norm(sp[j + 1])
                    # not the rest of a sentence the picture broke (a small letter:
                    # «puts the adversary at his mercy», Prévost-Jollivet pdf 218)
                    if len(nxt) >= 8 and not re.match(r"\s*[a-zà-ÿ]", sp[j + 1]) \
                            and SequenceMatcher(None, nxt, below).ratio() >= 0.8:
                        js.append(j + 1)
            elif whole and len(nq) >= 12 and SequenceMatcher(None, nq, whole).ratio() >= 0.85:
                r, js = SequenceMatcher(None, nq, whole).ratio(), [j]   # both lines one paragraph (pdf 49, 50, 57)
            else:
                continue
            r = (r, SequenceMatcher(None, raw(q), printed_raw).ratio())
            if best is None or r > best[0]:
                best = (r, js)
        if best:
            out[k] = tuple(best[1])
            used.update(best[1])
    return out


def text_after(folder: str, i: int, box) -> bool:
    """More of the page's text sits above the picture than below it: the
    picture is printed after the page's text in the English (a tailpiece,
    a figure under its paragraph; Kirchhoffer pdf 74, 103)."""
    lay = _lay(folder)
    page = lay and lay["pages"].get(str(i))
    above = below = 0.0
    for b in (page or {}).get("boxes", []):
        if b[0] not in BODY + ("section_header", "title") or b[1] < 0.5:
            continue
        a = _wid(b) * _hgt(b)
        if b[2][3] <= box[1] + 0.01:
            above += a
        elif b[2][1] >= box[3] - 0.01:
            below += a
    return above > below


def text_frame(folder: str, i: int) -> float:
    """How wide (0-1 of the scan) the page's text column is, so a picture
    keeps its size relative to the text; 0.65 when unknown."""
    lay = _lay(folder)
    page = lay and lay["pages"].get(str(i))
    text = [b[2] for b in (page or {}).get("boxes", []) if b[0] in ("text", "list_item") and b[1] >= 0.5 and _wid(b) > 0.3]
    if not text:
        return 0.65
    return max(t[2] for t in text) - min(t[0] for t in text)


def _pictures_file(folder: str):
    stem = os.path.basename(folder.rstrip("/")).replace("_translated", "")
    return next((q for q in (f"/data/books/{stem}.pictures", f"{folder}/{stem}.pictures") if os.path.exists(q)), None)


_ADDED = {}


def added_pictures(folder: str) -> dict:
    """books/<stem>.pictures "add:" lines -> {page index: [(x0, y0, x1, y1)]}:
    a picture the layout detector did not box, given by hand as fractions
    of the scan page -- "add: 163 0.07,0.28,0.88,0.35" (scan page 163; more
    than one: one "add:" line each). Drawn like a detected picture, with
    the page's figure record for its caption."""
    path = _pictures_file(folder)
    st = os.stat(path) if path else None
    key = (path, st.st_mtime_ns, st.st_size) if st else (None,)
    if key in _ADDED:
        return _ADDED[key]
    out = {}
    for line in (open(path, encoding="utf-8") if path else []):
        m = re.match(r"^\s*add\s*:\s*(\d+)\s+([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)",
                     line.split("#")[0], re.I)
        if m:
            out.setdefault(int(m.group(1)) - 1, []).append(tuple(float(m.group(k)) for k in range(2, 6)))
    _ADDED[key] = out
    return out


def pictures_in_doubt(folder: str, i: int, text: str, recorded: bool) -> list:
    """Detected pictures step 3 does not draw but may well be figures:
    [(box, score)] on a page with text of its own. The limit for drawing one
    there is 0.8, and line drawings, folded plates and pairs of small figures
    are often rated 0.4-0.79. A lower limit is no answer: most boxes down
    there are stamps, ornament bands, endpapers and blocks of text. Listed
    is a box with no text in it that has a printed caption by it, or a
    "Fig. 3" in the page's text; or a large one on a page of few words.
    `text`: the page's OCR text; `recorded`: step 1 recorded a figure.

    Measured 2026-12-31 on 36 books against the 23 pages whose missing
    picture had been found by eye: 18 listed, and nine other pages (one of
    them a real miss)."""
    words = len(re.findall(r"[^\W\d_]+", text))
    if words < 15 or "<table" in text or page_dropped(picture_rules(folder)[1], i):
        return []
    page = (_lay(folder) or {"pages": {}})["pages"].get(str(i)) or {}
    boxes = page.get("boxes", [])
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    drawn = pictures(folder, i, 0.6 if recorded or words <= 20 else 0.8) + added_pictures(folder).get(i, [])
    running = [b[2] for b in boxes if b[0] in ("text", "list_item", "footnote") and b[1] >= 0.5]
    label = re.search(r"(?im)^\W*(?:fig|pl|planche|tav|figura|figure)\b|\bfig\. ?\d", text)
    out = []
    for b in pictures(folder, i, 0.4):
        a = area(b)
        if a > 0.8 or any(_overlap(b, o) > 0.3 * min(a, area(o)) for o in drawn):
            continue
        score = max((q[1] for q in boxes if q[0] == "picture" and _overlap(b, q[2]) > 0.8 * a), default=0)
        inside = sum(_overlap(b, t) for t in running) / a
        if (inside < 0.15 and a >= 0.03 and words < 400 and (label or picture_captioned(folder, i, b))) \
                or (inside < 0.25 and a >= 0.15 and words <= 80 and score >= 0.5):
            out.append((b, score))
    return out


def picture_rules(folder: str):
    """books/<stem>.pictures -> (decoration_off, drop). Decorative pictures
    (no caption, no figure record) are drawn in the English-only PDF unless
    the book says "decoration: none" (Jacob-André: library stamps only) or
    lists the scan page under "drop:" -- "drop: 17, 103" for every
    decorative picture on those pages, "drop: 103.2" for the second one
    down the page. Written from the decoration review sheet."""
    path = _pictures_file(folder)
    off, drop = False, set()
    if not path:
        return off, drop
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].strip().lower()
        if not line:
            continue
        if re.match(r"^decoration\s*:\s*none$", line):
            off = True
            continue
        m = re.match(r"^drop\s*:\s*(.+)$", line)
        if m:
            for part in re.split(r"[,\s]+", m.group(1).strip()):
                if not part:
                    continue
                n, _, k = part.partition(".")
                a, _, b = n.partition("-")
                for x in range(int(a), int(b or a) + 1):
                    drop.add((x - 1, int(k) if k else 0))
    return off, drop


def page_dropped(drop: set, i: int) -> bool:
    """Does "drop: N" in the .pictures file name the whole page (0-based i),
    not one picture of it ("drop: N.2")? Such a page with no text is left out
    of the English-only PDF even when the OCR recorded a plate on it: the
    plate of the next leaf showing through (Robaglia pdf 87, 89)."""
    return (i, 0) in drop
