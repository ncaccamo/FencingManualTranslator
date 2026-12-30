# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Rich-text layout shared by 3_english_only_pdf.py and 4_side_by_side_pdf.py.

Replaces the old `translation_text.replace('\\n', ' ')` + `re.sub(r'\\s+', ' ')`
collapse, which threw away every line break, indent and <i> span -- turning
fencing drills / braced command tables (see LaMarche pp. 82-83) into a wall of
prose. This keeps:

  * line breaks and blank-line paragraph gaps
  * leading-whitespace indentation (drill blocks, braced command groups)
  * <i>...</i> rendered as real italics
  * greedy word wrap inside the indent
  * overflow reported as a return value (leftover lines) so callers flow to
    the next slot / page instead of silently dropping text

Text is placed with fitz.TextWriter so glyph advances (accents, italics) are
computed by the font, not by summing get_text_length() -- an earlier version
did the latter and accented words like "DEUXIÈME" / "Coupé" collided with the
following word.
"""
import os
import re
from pathlib import Path

from _spelling import american_spelling

import fitz


_DEG = {"cw": 270, "ccw": 90, "90": 270, "-90": 90, "180": 180}


# ---- figure captions ---------------------------------------------------------
# Step 1 records a caption per picture; sometimes the OCR model wrote a
# description of the picture instead of the printed caption, or left a piece
# of its own prompt on the end. Checked on all 455 recorded captions,
# 2026-10-07 (review-notes/archive/experiments/CAPTION_CHECK_SAMPLE.md).
_CAPTION_JUNK = [
    # "Fig. 11 -- the picture is essentially the whole page (little or no
    # running text)": the OCR prompt's own wording (Edom x4, Masiello 1887 x6)
    re.compile(r"\s*-{1,2}\s*the picture (?:is essentially|sits on)\b.*$", re.I | re.S),
    # an image tag: "— ![Notre garde ...](../images/page_127.png)" (Dubois
    # 82), mid-caption with text after it (Rossi 213), or cut off at the
    # end: "... Rossi. — ![Vel" (Rossi 285)
    re.compile(r"\s*[—–-]*\s*!\[[^\]]*\]\([^)]*\)"),
    re.compile(r"\s*[—–-]*\s*!\[[^\]\n]*$"),
]
_PRINTED_SHAPE = re.compile(r"(?i)^(?:fig(?:ura|ure)?\.?|tav(?:ola)?\.?|pl(?:anche)?\.?)\s*[\divxlc]+\b")
_DESCRIBES = re.compile(
    r"(?i)^(?:immagine|figura che|disegno (?:di|che)|due figure mostranti|"
    r"diagram (?:of|showing)|photograph of|illustration of|image of|picture of|drawing of)\b"
    r"|\b(?:che mostra|mostranti|raffigurante|con etichette|labell?ed|drawing of|depicting|demonstrating)\b")
_ENGLISH = re.compile(r"(?i)\b(?:the|of a|with (?:his|her|a|the)|and the|in a|is|are|showing|holding|"
                      r"wearing|person|man|fencers?)\b")


def clean_caption(text):
    """A recorded caption without the OCR prompt's fragments / image tags."""
    t = text or ""
    for rx in _CAPTION_JUNK:
        t = rx.sub("", t)
    return t.strip()


def describes_picture(text):
    """True when a recorded caption is the OCR model's description of the
    picture, not a caption the book prints: "Two fencers demonstrating a
    parry and counterattack", "Immagine di una mano che impugna la spada",
    "Diagram showing a triangle with labeled points". A caption shaped like
    a printed one ("Fig. 55. — Figure théorique. — Montrant que ...") is
    kept unless it says it is a drawing / image of something."""
    t = clean_caption(text)
    if not t:
        return False
    if _PRINTED_SHAPE.match(t) and not re.search(r"(?i)\b(?:drawing|image|photograph|picture) of\b", t):
        return False
    if _DESCRIBES.search(t):
        return True
    return len({m.group(0).lower() for m in _ENGLISH.finditer(t)}) >= 2


def figure_caption(fig):
    """The caption to print for a figures.json record ("" = none): the
    reviewer's always; otherwise the recorded one, cleaned, unless it is a
    description of the picture rather than a printed caption."""
    en = (fig.get("caption_en") or "").strip()
    src = (fig.get("caption") or "").strip()
    if fig.get("decided"):
        return en or src
    if describes_picture(src) or describes_picture(en if not src else ""):
        return ""
    return clean_caption(en or src)


def distinct_figures(rows):
    """A page's figures.json records without the copies step 1 sometimes
    makes of one picture's record (2026-12-29): a record whose caption is
    another's but for case and punctuation (Vauresmont scan 115 «… à la
    tête» / «… à la tête.»; André scan 26), or an undecided record that
    starts like a caption the reviewer decided on the same page (André scan
    377, where the copy kept the OCR's «XIV\\textsuperscript{e}»). Two
    pictures sharing a label but captioned apart stay (Dubois scan 104,
    «Fig. 56bis (en haut)» / «(en bas)»). The decided record wins."""
    if not isinstance(rows, list) or len(rows) < 2:
        return rows

    def key(r):
        return re.sub(r"[\W_]+", " ", (r.get("caption") or "").lower()).strip()

    order = sorted(range(len(rows)), key=lambda j: not rows[j].get("decided"))
    kept = []
    for j in order:
        r, k = rows[j], key(rows[j])
        if k and any(k == key(rows[m]) or (rows[m].get("decided") and not r.get("decided")
                     and len(k) >= 30 and k[:30] == key(rows[m])[:30]) for m in kept):
            continue
        kept.append(j)
    return [rows[j] for j in sorted(kept)]


def folio_sides(folder, folios):
    """Per page, where the book prints its number and running head (see
    _layout.folio_plan; reviewer, 2026-10-18), or None for every page when
    the scans don't say clearly -- the old fixed layout then."""
    import _layout
    plan = _layout.folio_plan(folder, folios)
    return [_layout.page_side(plan, folios, i) for i in range(len(folios))]


def slot_x(slot, txt, font, size, x0, x1):
    """Left x for `txt` set at `slot` ('L' / 'C' / 'R') between x0 and x1."""
    w = _font(font).text_length(txt, fontsize=size)
    return x0 if slot == "L" else x1 - w if slot == "R" else (x0 + x1 - w) / 2


def place_row(items, x0, x1):
    """[(text, slot, font, size)] -> [(text, x, font, size, line)]: one line
    when they don't collide, else each later item on the next line."""
    out, spans, line = [], [], 0
    for txt, slot, font, size in items:
        x = slot_x(slot, txt, font, size, x0, x1)
        w = _font(font).text_length(txt, fontsize=size)
        if any(not (x + w + 8 <= a or b + 8 <= x) for a, b in spans):
            line += 1
            spans = []
        spans.append((x, x + w))
        out.append((txt, x, font, size, line))
    return out


def header_map(int_dir):
    """intermediate/headers.json (running head -> English), plus each
    two-part head the other way round: a book that prints the halves on
    alternate sides ("LA MISE EN GARDE / FLEURET" on a left-hand page,
    "FLEURET / LA MISE EN GARDE" on a right-hand one -- Kirchhoffer) uses
    the same English, halves swapped, without translating it twice."""
    import json
    p = os.path.join(int_dir, "headers.json")
    hmap = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    for k, v in list(hmap.items()):
        if "\t" in k and "\t" in v:
            a, b = k.split("\t", 1)
            ea, eb = v.split("\t", 1)
            hmap.setdefault(f"{b}\t{a}", f"{eb}\t{ea}")
    return hmap


def _rotate_file(folder):
    stem = Path(folder).name.replace("_translated", "")
    for base in (f"/data/books/{stem}.rotate", f"{folder}/{stem}.rotate"):
        if os.path.exists(base):
            return base
    return None


def rotation_plan(folder):
    """books/<stem>.rotate -> (book, pages). Steps 3 & 4 turn sideways-
    printed plates upright when embedding the source page.

    One rule per line ('#' starts a comment):
      cw | ccw | 180            every figure page of the book ('plates:' prefix
                                optional), e.g. Gomard
      all:cw                    every page
      cw: 35, 39, 55-229        these scan pages (1-based), whatever they hold --
      ccw: 241                  for books whose plates face different ways
      none: 31                  these pages stay as scanned
      auto: off                 no plates found sideways (below)
    book = (scope, degrees) or None; pages = {0-based index: degrees}. A
    page rule wins over the book rule.

    Without a file too, the plates the layout boxes and the text layer show
    printed sideways (_layout.sideways_plates) are turned: listed pages
    as given, then the book rule's direction where it has one (its figure
    list missed Gomard's Plate IX), else the direction found."""
    path = _rotate_file(folder)
    book, pages, keep, auto = None, {}, set(), True
    if path:
        book, pages, keep, auto = _read_rotate(path)
    if auto:
        import _layout
        for n, d in _layout.sideways_plates(folder).items():
            if n not in pages and n not in keep and (book or d != "sideways"):
                pages[n] = book[1] if book else _DEG[d]
    for n in keep:              # as scanned: 0, so the book rule doesn't turn it either
        pages[n] = 0
    return book, pages


def _read_rotate(path):
    book, pages, keep, auto = None, {}, set(), True
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].strip().lower()
        if not line:
            continue
        if re.match(r"^auto\s*:\s*off$", line):
            auto = False
            continue
        m = re.match(r"^(cw|ccw|180|-?90|none)\s*:\s*([\d,\s-]+)$", line)
        if m:
            for part in re.split(r"[,\s]+", m.group(2).strip()):
                if not part:
                    continue
                a, _, b = part.partition("-")
                for n in range(int(a), int(b or a) + 1):
                    if m.group(1) == "none":
                        keep.add(n - 1)
                    else:
                        pages[n - 1] = _DEG[m.group(1)]
            continue
        scope = "all" if line.startswith("all:") else "plates"
        deg = _DEG.get(line.split(":")[-1].strip())
        if deg:
            book = (scope, deg)
    return book, pages, keep, auto


def load_rotate(folder):
    """The book-wide rule only: (scope, degrees) or None (see rotation_plan)."""
    return rotation_plan(folder)[0]


# reserved names for the built-in PDF base-14 fonts
ROMAN, ITALIC, BOLD, BOLD_ITALIC = "times-roman", "times-italic", "times-bold", "times-bolditalic"
_TAG = re.compile(r"(</?i>)", re.I)
_SPACE_PT = 3.0      # width credited to one leading space when deriving indent
_MIN_WRAP = 48.0     # never wrap into a column narrower than this (pt)

_FONTS = {}


def _font(name):
    if name not in _FONTS:
        _FONTS[name] = fitz.Font(name)
    return _FONTS[name]


# The OCR model writes printed italics as markdown -- *Inside line*, *The
# Adventuress* -- and the translation keeps the asterisks (21 places, 12 in
# Vauresmont's glossary). Rendered as italics. Only a pair within one line
# that opens on a letter/digit/quote and closes on a non-space, so a note
# marker "(*)", a bullet "* In the bout", "* * *" or a lone "*" is untouched.
_MD_ITALIC = re.compile(r"(?<![\w*])\*(?=[A-Za-zÀ-ÿ0-9<«\"“])([^*\n]{1,80}?)(?<=[^\s*(])\*(?![\w*])")


# The French lines / parries are kept in French and italicised, like riposte
# (translation_prompt.txt rule 2) -- but only the model applied that, and it
# mostly didn't: across the French books ~95% came out roman ("parry of quarte"),
# while the Italian books italicise terza / quarta 99% of the time. Applied here,
# at drawing time, every book gets it on a PDF rebuild, no retranslation
# (reviewer's decision, 2026-10-11). Words that are never English are always
# italicised; "prime" only where it is the fencing term -- not "past his prime",
# "prime importance"; "octave" not beside verse or music. Text already inside <i>..</i> (a whole italic running head,
# a kept phrase) is left alone; a plural keeps a roman "s", as <i>volte</i>s; in
# a compound only the line name is italic: counter-<i>quarte</i>, <i>tierce</i>-<i>prime</i>.
_LINE_NAMES = re.compile(r"(?<![\w>/])(seconde|tierce|quarte|quinte|sixte|septime|octave|prime)(s?)(?![\w<])",
                         re.IGNORECASE)
_PRIME_ENGLISH_BEFORE = re.compile(r"\b(?:his|her|their|its|my|your|one's|of\s+(?:the\s+)?first)\s+$", re.IGNORECASE)
_PRIME_ENGLISH_AFTER = re.compile(
    r"^\s+(?:importance|minister|example|reason|cause|object|objective|necessity|condition|"
    r"quality|mover|number|numbers|motive|consideration|concern|purpose|target\s+of\s+criticism)\b", re.IGNORECASE)
# "octave" as verse or music ("sung in such beautiful octaves by Poliziano")
_OCTAVE_ENGLISH = re.compile(r"\b(?:sung|sing|song|verse|stanza|rhym|poet|poem|music|note|chord|tone)", re.IGNORECASE)


def line_name_italics(s):
    if not s or not _LINE_NAMES.search(s):
        return s
    out, depth = [], 0
    for part in re.split(r"(</?i>)", s):
        low = part.lower()
        if low == "<i>":
            depth += 1
        elif low == "</i>":
            depth = max(0, depth - 1)
        elif depth == 0 and part:
            def sub(m, part=part):
                w = m.group(1).lower()
                if w == "prime" and (_PRIME_ENGLISH_BEFORE.search(part[:m.start()])
                                     or _PRIME_ENGLISH_AFTER.match(part[m.end():])):
                    return m.group(0)
                if w == "octave" and _OCTAVE_ENGLISH.search(part[max(0, m.start() - 60):m.end() + 60]):
                    return m.group(0)
                return f"<i>{m.group(1)}</i>{m.group(2)}"
            part = _LINE_NAMES.sub(sub, part)
        out.append(part)
    return "".join(out)


# Italian hand positions / lines written as numerals ("4ª", "4a", "3<sup>a</sup>-in-
# 4<sup>a</sup>", "2nd-in-3rd") -> the line name, drawn when the PDF is made
# (prompt rule: never "4th"; Barbasetti 1902, Bruno 1891). Only these Italian
# shapes: a French book's "5th position" (Cordelois, Baudry) is a numbered drill
# position and is left alone, as are "1.a"-style equation / day references.
_IT_N = {"1": "prima", "2": "seconda", "3": "terza", "4": "quarta",
         "5": "quinta", "6": "sesta", "7": "settima", "8": "ottava"}
_NUM_A = r"([1-8])(?:ª|<sup>a</sup>|\^a|a)"
_NUM_ORD = r"([1-8])(?:st|nd|rd|th)"
_IT_LINE_NUMERAL = re.compile(
    r"(?<![\w.§/(])(?<!fig\. )(?<!plate )(?<!table )(?<!no\. )(?<!p\. )(?<!part )"
    r"(?:" + _NUM_A + r"|" + _NUM_ORD + r"(?=-in-))"
    r"(?:-in-(?:" + _NUM_A + r"|" + _NUM_ORD + r"))?"
    r"(?!\w)", re.IGNORECASE)


def italian_line_numerals(s):
    def sub(m):
        a, b = m.group(1) or m.group(2), m.group(3) or m.group(4)
        return f"<i>{_IT_N[a]}</i>" + (f"-in-<i>{_IT_N[b]}</i>" if b else "")
    return _IT_LINE_NUMERAL.sub(sub, s) if s else s


# Italian "quarta bassa" / "terza alta" -> "low quarta" / "high terza": English
# says low / high, not bassa / alta (reviewer, 2026-10-12). The model wrote it
# three ways (Masiello 1887: "<i>quarta bassa</i>", "<i>quarta</i> bassa",
# "low <i>quarta</i>"); applied when the PDF is drawn, so no retranslation.
# Feminine singular only: the French books' "quarte basse" is a different word.
_IT_LINE_LOW_HIGH = re.compile(
    r"<i>\s*(prima|seconda|terza|quarta|quinta|sesta|settima|ottava)\s+(bassa|alta)\s*</i>"
    r"|<i>\s*(prima|seconda|terza|quarta|quinta|sesta|settima|ottava)\s*</i>\s+(bassa|alta)\b",
    re.IGNORECASE)


def italian_low_high(s):
    def sub(m):
        line, pos = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        word = "low" if pos.lower() == "bassa" else "high"
        if line.isupper() and pos.isupper():
            return f"{word.upper()} <i>{line}</i>"
        if line[:1].isupper():
            return f"{word.capitalize()} <i>{line.lower()}</i>"
        return f"{word} <i>{line}</i>"
    return _IT_LINE_LOW_HIGH.sub(sub, s) if s else s


def markdown_italics(s):
    return _MD_ITALIC.sub(lambda m: "<i>" + re.sub(r"</?i>", "", m.group(1)) + "</i>", s)


_SUP = re.compile(r"<sup>\s*([^<]{1,4}?)\s*</sup>", re.I)
_SUP_DIGITS = {"1": "¹", "2": "²", "3": "³"}          # the ones the PDF's base fonts have


def _sup(m):
    """A superscript the translation marked up (a note number in a heading
    set in capitals came out as a literal "<SUP>2</SUP>", Prévost-Jollivet
    pdf 210): drawn as ¹ ² ³ where the font has it, else as plain text."""
    t = m.group(1)
    return "".join(_SUP_DIGITS.get(c, c) for c in t) if all(c in _SUP_DIGITS for c in t) else t


def _spans(s):
    """'a <i>b</i> c' -> [('a ', 0), ('b', 1), (' c', 0)]"""
    out, ital = [], 0
    s = _SUP.sub(_sup, s or "")
    for part in _TAG.split(markdown_italics(s)):
        if not part:
            continue
        low = part.lower()
        if low == "<i>":
            ital = 1
        elif low == "</i>":
            ital = 0
        else:
            out.append((part, ital))
    return out or [("", 0)]


def _face(ital, bold=False):
    # a span's flag: 1 italic, 2 bold (bold_title), 3 both
    bold = bold or bool(ital & 2)
    ital = ital & 1
    return (BOLD_ITALIC if ital else BOLD) if bold else (ITALIC if ital else ROMAN)


def _w(txt, ital, size, bold=False):
    return _font(_face(ital, bold)).text_length(txt, fontsize=size)


def _wrap(spans, width, size, first_indent=0.0, bold=False):
    """Greedy word-wrap (text, ital) spans into visual lines; the first
    line is `first_indent` pt narrower (a paragraph's first-line indent);
    `bold`: measured in bold (a heading)."""
    lines, cur, cur_w = [], [], first_indent
    for text, ital in spans:
        for tok in re.findall(r"\S+\s*|\s+", text):
            w = _w(tok, ital, size, bold)
            if cur and tok.strip() and cur_w + w > width:
                # punctuation glued to the word before it (after an italic
                # term: "<i>quarte</i>; diseng.") goes down with that word,
                # never alone at the start of a line (Gomard scan 229)
                # -- and so does any piece of the same word in another span,
                # with no space between: «terza» / «-in-quarta», «(» /
                # «seconda», «“» / «flanconnade» (page sweep 2026-11-15,
                # Barbasetti, Masiello pdf 46, Joseph-Renaud)
                carry = []
                while len(cur) > 1 and not cur[-1][0][-1:].isspace():
                    carry.insert(0, cur.pop())
                lines.append(cur)
                cur = carry                   # later lines: full width
                cur_w = sum(_w(t, i, size, bold) for t, i in carry)
                tok = tok.lstrip()
                w = _w(tok, ital, size, bold)
            if not tok:
                continue
            cur.append((tok, ital))
            cur_w += w
    if cur:
        lines.append(cur)
    return lines or [[("", 0)]]


class Line:
    __slots__ = ("indent", "spans", "gap", "note", "tail", "table", "scale", "bold")

    def __init__(self, indent=0.0, spans=None, gap=False, note=False, tail="", table="",
                 scale=1.0, bold=False):
        self.indent = indent
        self.spans = spans or []
        self.gap = gap
        self.note = note        # an author's margin note (see layout())
        self.tail = tail        # a contents line's page number: set flush right, dot leaders before it
        self.table = table      # an HTML table drawn as a grid in the flow (draw_table)
        self.scale = scale      # a heading: its type size, as a multiple of the body's
        self.bold = bold        # a heading: set in bold


def line_height(ln, size, leading=1.28, gap_frac=0.55):
    """The height a Line takes at body size `size` (a heading's is larger)."""
    return size * leading * (gap_frac if ln.gap else ln.scale)


def line_width(ln, size):
    """The width of a Line's text at body size `size`."""
    return sum(_w(t, i, size * ln.scale, ln.bold) for t, i in ln.spans if t)


# A margin note arrives from step 2 as its own line, ⟦MARGIN: …⟧, placed
# right before the paragraph it annotates (_margins.py). Drawn as a distinct
# grey italic line with a thin bar at its left edge -- in the text flow, next
# to its paragraph, never stacked elsewhere and never as raw brackets.
_MARGIN_RE = re.compile(r"^\s*⟦MARGIN:\s*(.*?)\s*⟧\s*$")
NOTE_INDENT = 10.0
NOTE_COLOR = (0.38, 0.38, 0.38)
# The English-only copy (step 3) sets a note as a label over its paragraph:
# a blank line above it, none between it and the paragraph, the paragraph
# indented as the book prints it (every Gomard note stands beside a
# paragraph's first line; the text layer reads that line flush, the note
# beside it), and no bar -- the bar there marks a page turn (MARGIN_FOLIOS).
NOTE_BAR = True
NOTES_SNUG = False


# Leading spaces are kept as indentation for structure -- drills, braced
# command groups, lists (LaMarche pp. 82-83). The OCR also indents ordinary
# paragraphs, but only some of them, so running prose came out randomly
# indented (LaMarche pp. 14-16): a long prose line with no list marker and
# no brace is set flush left.
_LIST_START = re.compile(r"(?:[—–\-•*]|\d+\s*[°.)]|[a-zA-Z]\)|[IVXLC]+\.\s)")


# A paragraph that follows another with no blank line between them -- the
# OCR often separates paragraphs with a single line break (every book; most
# in LaMarche, Joseph-Renaud, Masiello 1887) -- gets a first-line indent, as
# printed books do; without it the page reads as one dense block
# (Joseph-Renaud pdf 50, 54; 2026-10-06 review). Only prose after a line
# that ends a sentence: list items, drills and verse keep their own layout.
PARA_INDENT_EM = 1.5
_SENT_END = re.compile(r"[.!?…»”\")](?:</i>)?\s*$")   # not ":" -- a list follows it (Masiello 1887 scan 120)
# a section divider of stars on its own line (Joseph-Renaud's "★★") is not
# drawn: the OCR caught it on some pages only (2026-10-06 review); the blank
# lines around it still leave the gap
_STARS = re.compile(r"^\s*[★☆⁂✶✱]+(?:\s*[★☆⁂✶✱]+)*\s*$")
DIVIDER = "[[DIVIDER]]"     # a section divider kept from the book (2_translate.restore_dividers)
BREAK = "[[BREAK]]"         # a section break the book marks with space only (Jacob-André pdf 56)
RULE = "[[RULE]]"           # a section break the book marks with a short rule (Jacob-André pdf 208)


def _divider(width, size):
    """The book's section divider: centred stars with space around them
    (reviewer, 2026-10-18), where the book prints a mark (⁂, stars, an
    ornament). A break the book leaves as space only is [[BREAK]]: space,
    no stars (owner, 2026-11-16)."""
    mark = "*      *      *"
    return [Line(gap=True), Line(max(0.0, (width - _w(mark, 0, size)) / 2), [(mark, 0)]), Line(gap=True)]


def _rule(width, size):
    """A short centred rule, where the book marks a break with one."""
    mark = "—————"
    return [Line(gap=True), Line(max(0.0, (width - _w(mark, 0, size)) / 2), [(mark, 0)]), Line(gap=True)]


def _para_line(s):
    """A line of running text (any length): starts with a word or a quote,
    isn't a list item, part of a braced group, or a heading in capitals."""
    letters = [c for c in re.sub(r"<[^>]+>", "", s) if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) > 0.7 * len(letters):
        return False
    return ("{" not in s and "}" not in s and not _LIST_START.match(s)
            and bool(re.match(r"[\w“\"«(<]", s)))


def _prose_indent(s):
    return (len(s) >= 60 and "{" not in s and "}" not in s
            and not _LIST_START.match(s) and bool(re.match(r"[\w“\"«(<]", s)))


# a line that ends a paragraph in the book: a sentence end, or the ";" / ":"
# that closes each item of a run-in list (Kirchhoffer pdf 13: "La lame, ...;"
# / "La garde, ...;" each its own indented paragraph)
_PARA_END = re.compile(r"[.!?…»”\")\];:](?:</i>)?\s*$")


def centres_headings(folder):
    """Does the book centre its headings? From the layout detector: most of
    its heading boxes sit centred over the text (70-98 % in most books;
    Bruno, Danet, Saint-Martin under half -- those stay flush left)."""
    import _layout
    lay = _layout.load(folder)
    if not lay:
        return False
    centred = total = 0
    for p in lay["pages"].values():
        body = [b for b in p["boxes"] if b[0] == "text" and b[1] >= 0.5]
        if not body:
            continue
        x0, x1 = min(b[2][0] for b in body), max(b[2][2] for b in body)
        for b in p["boxes"]:
            if b[0] in ("section_header", "title") and b[1] >= 0.5 and (b[2][1] + b[2][3]) / 2 > 0.12:
                left, right = b[2][0] - x0, x1 - b[2][2]
                total += 1
                centred += abs(left - right) < 0.06 * (x1 - x0) and left > 0.04
    return total >= 20 and centred >= 0.5 * total


# a page whose English the reviewer left out ([pages.N] leave_out = true):
# the side-by-side says so beside the scan, the English-only skips the page
LEFT_OUT = "[library / digitiser notice, not translated]"


def left_out_label(what=None):
    """The side-by-side's line for a left-out page: what the page is, when
    the overrides say ("[handwritten inscription, not translated]"), else
    LEFT_OUT."""
    return f"[{what.replace(chr(39), '’')}, not translated]" if what else LEFT_OUT


def apply_left_out(translations, stem, books_dir="/data/books"):
    """The translations with each left-out page's English replaced by
    LEFT_OUT. translation.txt is not changed, so taking the setting out
    brings the English back."""
    import _overrides
    try:
        pages = _overrides.left_out_pages(_overrides.load(stem, books_dir))
    except _overrides.OverridesError:
        return translations
    out = list(translations)
    for s in pages:
        if 1 <= s <= len(out):
            out[s - 1] = LEFT_OUT
    return out


def page_left_open(tail, runs_on=False, centred=False):
    """The page's text stops mid-sentence, so the next page's notes and
    pictures wait for its first paragraph (English-only PDF). `tail` is the
    page's English as drawn, `runs_on` the source test (runs_on() in step
    3), `centred` a title page. Open: the English ends in a letter, a comma,
    a hyphen or dash, or "(fig."; or its last line has an unclosed "("
    ("(see fig." with the number on the next page: Barbasetti pdf 92 drew
    Fig. 44 inside the reference). Never a contents page, and never a title
    page, whose last line is an imprint ("Paris. - 13-17, rue Montparnasse":
    Kirchhoffer pdf 12's picture waited behind its caption)."""
    last = tail.splitlines()[-1] if tail else ""
    return (runs_on or bool(re.search(r"(?:[a-zà-ÿ,\-–—]|\([Ff]ig\.)$", tail))
            or bool(re.search(r"\([^()]*$", last))) and not toc_page(tail) and not centred


def book_text_size(stem, books_dir="/data/books"):
    """The side-by-side PDF's body size for this book ([book] text_size),
    9 pt when unset. Env FMT_TEXT_SIZE overrides it (text_size_survey.py)."""
    import _overrides
    env = os.environ.get("FMT_TEXT_SIZE")
    if env:
        return float(env)
    try:
        return float(_overrides.load(stem, books_dir)["book"].get("text_size", 9))
    except _overrides.OverridesError:
        return 9.0


def size_ladder(base):
    """The sizes a page tries, largest first: the book's size, then a point
    less at a time down to 7 -- (9, 8, 7) for a book left at 9 pt."""
    out = [base]
    s = float(int(base)) if base != int(base) else base - 1
    while s >= 7:
        out.append(s)
        s -= 1
    return tuple(out)


def book_bold_headings(stem, books_dir="/data/books"):
    """Does the book set its section headings in bold ([book] bold_headings)?"""
    import _overrides
    try:
        return bool(_overrides.load(stem, books_dir)["book"].get("bold_headings", False))
    except _overrides.OverridesError:
        return False


CENTRED_SUMMARIES = False   # [book] chapter_summaries = "centred" (set by the PDF steps)


def book_chapter_summaries(stem, books_dir="/data/books"):
    """Does the book centre its chapter summaries ([book] chapter_summaries)?"""
    import _overrides
    try:
        return _overrides.load(stem, books_dir)["book"].get("chapter_summaries", "") == "centred"
    except _overrides.OverridesError:
        return False


def _summary_row(plain):
    """A chapter summary's line: topics apart by « — », each short, ending
    with a full stop; not a numbered or capitalised section title."""
    segs = [x.strip() for x in re.split(r"\s+[—–]\s+", plain) if x.strip()]
    return (len(segs) >= 2 and all(len(x.split()) <= 12 for x in segs) and plain.rstrip().endswith(".")
            and not re.match(r"(?:§\s*)?\d", plain) and not _heading_line(plain))


_LABEL = re.compile(r"\s*(?:§\s*)?[\dIVXLC]+[.°]?\s*[—–-]\s*")


def bold_title(spans):
    """A section heading's spans in bold, a leading number label in roman as
    the books print it («§ 4. — **Posizione normale.**», Masiello 1887)."""
    text = "".join(t for t, _ in spans)
    m = _LABEL.match(text)
    cut, out, at = (m.end() if m else 0), [], 0
    for t, i in spans:
        k = max(0, min(len(t), cut - at))
        if t[:k]:
            out.append((t[:k], i))
        if t[k:]:
            out.append((t[k:], i | 2))
        at += len(t)
    return out


def book_paragraphs(stem, books_dir="/data/books"):
    """The book's paragraph style ([book] paragraphs; "indented" unless set)."""
    import _overrides
    try:
        return _overrides.load(stem, books_dir)["book"].get("paragraphs", "indented")
    except _overrides.OverridesError:
        return "indented"


_APOS_AFTER = set(".,!?;:’”)]")


def curly_apostrophes(text):
    """Straight ' as typeset (owner, 2026-11-16: «curly» everywhere in the
    PDFs, as the “” rule): an apostrophe or closing single quote after a
    letter, digit or closing mark -> ’ («l’arme», «fencers’»), any other ->
    the opening ‘. HTML tags (<i>, a table's attributes) are left alone;
    translation.txt and the [[fix]] texts keep the straight form -- this is
    drawing only."""
    if "'" not in (text or ""):
        return text
    out, in_tag, prev = [], False, ""
    for ch in text:
        if ch == "<":
            in_tag = True
        elif ch == ">" and in_tag:
            in_tag = False
            out.append(ch)
            continue
        if ch == "'" and not in_tag:
            ch = "’" if prev and (prev.isalnum() or prev in _APOS_AFTER) else "‘"
        out.append(ch)
        if not in_tag:
            prev = ch
    return "".join(out)


def typeset(text):
    """What every drawn text goes through: American spelling (_spelling,
    owner 2026-12-25), then the curly apostrophes. Drawing only --
    translation.txt and the [[fix]] texts keep what they have."""
    return curly_apostrophes(american_spelling(text))


_GLUED = re.compile(r"(?<=[^\W\d_])</i>([^\W\d_]+)\b")


def whole_word_italics(text):
    """An ending glued to an italic word goes inside the italics: «<i>épée</i>s»
    -> «<i>épées</i>», «<i>riposte</i>d» -> «<i>riposted</i>» (owner,
    2026-11-16: the whole word italic, all books, at draw time)."""
    return _GLUED.sub(lambda m: m.group(1) + "</i>", text) if "</i>" in (text or "") else text


def layout(text, width, size, paras=None, centre=False, toc=None, as_printed=False):
    """text -> list[Line], pre-wrapped to `width` pt at `size`.

    `paras` -- body text only: the book's paragraph style (reviewer,
    2026-10-18). The OCR marks paragraphs at random -- a blank line or a
    bare line break, 0, 2 or 4 leading spaces (Kirchhoffer pdf 13) -- so the
    page came out partly indented, partly spaced. "indented": every
    paragraph of running text opens with a first-line indent and a blank
    line between two of them is dropped; "spaced": a blank line between
    paragraphs, no indent. Either way headings, lists, drills, verse and
    tables keep their own layout, and a page that opens mid-sentence (a
    small letter) gets no indent. None: the old rules (captions, notes).
    `centre` -- the book centres its headings (_layout.centres_headings):
    a heading line in capitals is centred too. `toc` -- the page is a
    contents / index page (None: decided from this text; a caller drawing
    a page paragraph by paragraph decides once for the page). Text starting
    _textlayer.CONT opens mid-paragraph (the scan says so): no indent."""
    cont = (text or "").startswith("\x02")
    text = typeset(whole_word_italics((text or "").lstrip("\x02")))
    if not paras or (toc if toc is not None else False):
        text = re.sub("[\x03-\x07]", "", text)    # _textlayer's row marks: body text only
    if paras:
        return _layout_paras(text, width, size, paras, centre, toc, cont, as_printed)
    out = []
    para_end = False            # the line before ended a prose sentence
    text = italian_low_high(italian_line_numerals(line_name_italics(text)))
    for raw in (text or "").split("\n"):
        if raw.strip().strip("\x03\x04\x05\x06\x07") == BREAK:
            out += [Line(gap=True), Line(gap=True)]
            para_end = False
            continue
        if raw.strip().strip("\x03\x04\x05\x06\x07") == RULE:
            out += _rule(width, size)
            para_end = False
            continue
        if _STARS.match(raw) or raw.strip().strip("\x03\x04\x05\x06\x07") == DIVIDER:
            out += _divider(width, size)
            para_end = False
            continue
        if not raw.strip():
            out.append(Line(gap=True))
            para_end = False
            continue
        m = _MARGIN_RE.match(raw)
        if m:
            para_end = False
            # the note is italic throughout; an <i> term inside it stays italic
            note = re.sub(r"</?i>", "", m.group(1))
            for vline in _wrap([(note, 1)], max(width - NOTE_INDENT, _MIN_WRAP), size):
                out.append(Line(NOTE_INDENT, vline, note=True))
            continue
        n = len(raw) - len(raw.lstrip(" "))
        prose = _prose_indent(raw[n:])
        if n and prose:
            raw, n = raw[n:], 0
        indent = n * _SPACE_PT
        avail = max(width - indent, _MIN_WRAP)
        text_line = n == 0 and _para_line(raw)
        first = size * PARA_INDENT_EM if text_line and para_end else 0.0
        for k, vline in enumerate(_wrap(_spans(raw[n:]), avail, size, first)):
            out.append(Line(indent + (first if k == 0 else 0.0), vline))
        para_end = text_line and bool(_SENT_END.search(raw))
    return out


_LEADERS = re.compile(r"\.{3,}|…{2,}|\s\d+\s*$")   # a contents line: dot leaders, a page number


_RUN_IN = re.compile(r"[^\W\d][^.!?—]{0,40}?[.:]\s*[—–]\s")   # "L'épée. — ", up to ~6 words


def _heading_line(plain):
    """A heading set in capitals: mostly capital letters, short, not a
    contents line."""
    letters = [c for c in plain if c.isalpha()]
    return (len(letters) >= 3 and sum(c.isupper() for c in letters) > 0.7 * len(letters)
            and len(plain.split()) <= 15 and not _LEADERS.search(plain))


def _in_caps_block(rows, at):
    """Row `at` stands between two lines of capitals with no blank line
    between, and opens with 2+ words in capitals itself."""
    pl = lambda r: re.sub(r"<[^>]+>|[\x03-\x07]", "", r).strip()
    a, b, c = pl(rows[at - 1]), pl(rows[at]), pl(rows[at + 1])
    lead = re.match(r"(?:[A-ZÀ-Ý][A-ZÀ-Ý'’]+\s+){2,}", b + " ")
    # the rest a name: capitalised words only (not a catalogue's «or
    # calculating rule. In-18.», Lafaugère pdf 379)
    rest = b[lead.end():].split() if lead else []
    name = all(re.fullmatch(r"[A-ZÀ-Ý][\w'’.\-]*[.,]?", w) for w in rest)
    return bool(a and c and lead and name and _heading_line(a) and _heading_line(c) and not _heading_line(b))


_ITEM_KIND = [("num", re.compile(r"\d{1,2}\s*[°º.)]")), ("letter", re.compile(r"[a-z]\)")),
              ("dash", re.compile(r"[—–]\s"))]


def _item_kind(row):
    body = re.sub(r"<[^>]+>", "", row.lstrip(" \x03\x04\x05")).lstrip()
    return next((k for k, p in _ITEM_KIND if p.match(body)), None)


def even_lists(rows):
    """The items of one list set alike (page sweep 2026-11-15: Masiello pdf
    93, 454; Prévost-Jollivet's 1°-5°; Joseph-Renaud): rows in a run -- blank
    lines between allowed -- that open with the same kind of marker («1°»,
    «2.º», «a)», «— ») take the text-layer mark and the leading spaces most
    of them have; each was read line by line from the scan or the OCR's
    spaces, and came out flush, indented and half-indented by turns. A run
    needs 3+ items and a clear majority; else it is left as it is."""
    from collections import Counter
    out, k = list(rows), 0
    while k < len(out):
        kind = _item_kind(out[k]) if out[k].strip() else None
        if not kind:
            k += 1
            continue
        run, j = [k], k + 1
        while j < len(out):
            if not out[j].strip():
                j += 1
                continue
            if _item_kind(out[j]) != kind:
                break
            run.append(j)
            j += 1
        if len(run) >= 3:
            def form(r):
                t = out[r]
                mark = t[:1] if t[:1] in "\x03\x04\x05" else ""
                rest = t[len(mark):]
                return mark, len(rest) - len(rest.lstrip(" "))
            forms = Counter(form(r) for r in run)
            (mark, sp), n = forms.most_common(1)[0]
            if n * 2 > len(run) and n < len(run):
                for r in run:
                    t = out[r]
                    body = t[1:] if t[:1] in "\x03\x04\x05" else t
                    out[r] = mark + " " * sp + body.lstrip(" ")
        k = max(j, k + 1)
    return out


REJOIN_LISTS = True       # _rejoin: keep a parallel list's lines apart (a switch for dry runs)


_COMMON = {"the", "a", "an", "and", "on", "it", "he", "she", "they", "this", "that", "to", "in", "is", "one", "but", "which", "who"}


def _parallel(a, b):
    """Two lines of one list, not one sentence broken at a line end: they
    open with the same two words and the second ends as a list item does («from
    one's own invitations, / from one's own engagements,», Barbasetti scan
    71 -- page sweep 2026-11-15)."""
    w = lambda t: re.findall(r"[^\W\d_]+", re.sub(r"<[^>]+>", "", t).lower())[:2]
    plain_b = re.sub(r"<[^>]+>", "", b).strip()
    wa, wb = w(a), w(b)
    same = (len(wa) == 2 and wa == wb) or (wa[:1] == wb[:1] and wa[:1] and wa[0] not in _COMMON)
    return bool(same) and len(plain_b) < 80 and bool(re.search(r"[,;.:]$", plain_b))


def _rejoin(text):
    """The text's lines, with a sentence the OCR broke at a printed line end
    put back together ("Saber bouts, in the fencing hall," / "are less
    subject ...", Jacob-André pdf 220): the line runs on (a comma or a word,
    25+ letters) and the next opens with a small letter. Never inside a
    brace group or a heading."""
    out = []
    for line in (text or "").split("\n"):
        last = out[-1] if out else ""
        if (last.strip() and len(re.sub(r"<[^>]+>", "", last).strip()) >= 25
                and re.search(r"[,\w](?:</i>)?$", last.rstrip())
                and re.match(r" {0,4}(?:<i>)?[a-zà-ÿ]", line)
                and "{" not in last and "{" not in line and "}" not in line
                and not _heading_line(re.sub(r"<[^>]+>", "", last).strip())
                and not _MARGIN_RE.match(last) and not _MARGIN_RE.match(line)
                and not (REJOIN_LISTS and _parallel(last, line))):
            out[-1] = last.rstrip() + " " + line.strip()
        else:
            out.append(line)
    return out


# Heading levels (the renderer had one body size, so a part or chapter title
# read as one more line). The level comes from what the heading says -- the
# books mark their divisions in words, and their printed sizes are not in
# the OCR (layout boxes and the text layer measure too unevenly):
#   1  a part or book: "PART ONE", "FIRST PART", "BOOK II"
#   2  a chapter, or a front / back matter title: "CHAPTER III", "PREFACE"
#   3  any other heading (a numbered section, a title in capitals)
_ORD = (r"FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH")
_NUM = r"(?:[IVXLC]+|\d+|ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|ELEVEN|TWELVE|" + _ORD + r")\b"
_LEVEL1 = re.compile(r"(?:(?:PART|BOOK)\s+" + _NUM + r"|(?:" + _ORD + r")\s+(?:PART|BOOK)\b)[.:]?(?:\s*[—–-].*)?$", re.I)
_LEVEL2 = re.compile(r"(?:(?:CHAPTER|CHAP\.)\s+" + _NUM + r"|(?:" + _ORD + r")\s+CHAPTER\b)[.:]?(?:\s*[—–-].*)?$"
                     r"|(?:PREFACE|INTRODUCTION|FOREWORD|PRESENTATION|DEDICATION|CONCLUSION|APPENDIX|PROLOGUE|EPILOGUE"
                     r"|TO THE READER|NOTICE|ADVERTISEMENT|GLOSSARY|BIBLIOGRAPHY)\.?$", re.I)
HEAD_SCALE = {1: 1.45, 2: 1.2, 3: 1.0}
_FIG_REF = re.compile(r"(?i)^\s*\((?:<i>)?fig(?:ure|\.)?\s*\d+[a-z]?\.?(?:</i>)?\)\s*$")
# not bold: the books set parts and chapters in larger roman capitals
# (Barbasetti «PARTE II», Masiello «CAPITOLO SECONDO», Danet «CHAPITRE II.»)
HEAD_BOLD = {1: False, 2: False, 3: False}
BOLD_SECTIONS = False           # the book sets its section headings in bold (set per book)
HEAD_LOG = None                 # a list: each heading's (level, text) is appended (dry runs)


def heading_level(plain):
    """1, 2 or 3 (see above) for a line already taken as a heading."""
    t = re.sub(r"\s+", " ", plain).strip()
    if len(t.split()) <= 8 and _LEVEL1.match(t):
        return 1
    if len(t.split()) <= 8 and _LEVEL2.match(t):
        return 2
    return 3


def _title_cased(plain):
    words = [w for w in re.findall(r"[^\W\d_]{4,}", plain)]
    return bool(words) and sum(w[0].isupper() for w in words) >= 0.6 * len(words)


def _title_line(plain):
    """A heading in ordinary case standing alone between blank lines: short,
    one phrase, not a sentence of running text -- "52. Double Circling and
    Double Controcavazione" (Barbasetti), "Synoptic charts." (Masiello).
    Not a quotation, a colon line, or a contents line."""
    words = plain.split()
    return (0 < len(words) <= 10 and not re.match(r"[«“\"(]", plain)
            and not re.search(r"[:;,]$", plain) and not _LEADERS.search(plain)
            and not re.search(r"[.!?…]\s+\S", re.sub(r"^(?:§\s*)?[\dIVXLC]+[.°]\s*(?:—\s*)?", "", plain))
            and plain[:1] not in "-—–•*" and bool(re.match(r"(?:§\s*)?[\w(]", plain))
            and not plain[:1].islower()
            # a clause after a semicolon is a sentence, not a title («Azione
            # (action); it indicates …», Masiello pdf 736; Gomard pdf 67); a
            # «1°» / «2.º» item is a list item unless title-cased («2° The
            # Sixte and Its Counter.», Dubois) -- page sweep 2026-11-15
            and ";" not in plain
            # a future tense is a sentence, never a title: a lesson's label
            # alone at a page's foot («He will engage in terza.», Masiello
            # pdf 291) or a paragraph after a divider («The professor will
            # show the pupil all these times.», Joseph-Renaud pdf 142) was
            # set bold / centred as a heading
            and not re.search(r"\b(?:will|shall)\b", plain)
            and not (re.match(r"\d+\s*\.?\s*[°º]", plain) and not _title_cased(plain)))


# a contents / index line: its page number at the end, after dot leaders, or
# "Page 61" / "Pag. 61" / "» 263" / "ibid." (Barbasetti, Masiello, Kirchhoffer)
_TOC_END = re.compile(r"^(?P<text>.*?\S)(?:\s*(?:\.\s*){2,}|\s*…+\s*|\s+)"
                      r"(?P<num>(?:(?:Page|Pag\.|p\.)\s*)?(?:[»\"]\s*)?(?:\d{1,4}\*?|[IVXLC]{1,7}|ibid\.?))\s*$")
_TOC_STRONG = re.compile(r"(?:\.\s*){2,}|…|\b(?:Page|Pag\.)\s*\d|»\s*(?:\d|ibid)")


def toc_page(text):
    return _toc_page((text or "").split("\n"))


def _toc_page(rows):
    """A contents or index page: 3+ lines ending in a page number with
    dot leaders, "Page N" or "» N"."""
    return sum(1 for r in rows if _TOC_END.match(r.strip()) and _TOC_STRONG.search(r)) >= 3


def _layout_toc(rows, width, size, centre):
    """Contents lines: the text, dot leaders, the page number flush right
    (as the book sets them); a two-column row ("10. Parry ... Page 61 | 22.
    Parries ...", Barbasetti) is split in two. No paragraph indent; the
    OCR's own indents and blank lines stay; headings centred."""
    out = []
    lines = []
    # a two-column contents ("49. … Pag. 119 | 53. … Pag. 124", Barbasetti):
    # a run of such rows is read column by column -- the left column down,
    # then the right -- as the book is (format review, 2026-10-22, pdf 9)
    run = []
    def flush():
        lines.extend([l for l, _ in run] + [r for _, r in run if r])
        run.clear()
    for r in rows:
        if " | " in r or r.rstrip().endswith(" |"):
            parts = re.split(r"\s+\|\s*", r.rstrip(), maxsplit=1)
            run.append((parts[0], parts[1].strip() if len(parts) > 1 else ""))
        else:
            flush()
            lines.append(r)
    flush()
    # the contents' own title in ordinary case: «Table of Contents.», centred
    # as the book prints it (Kirchhoffer pdf 104; in capitals it is a heading
    # already). Only the title: other short lines of a contents are set as
    # the book sets them (Jacob-André's lesson summaries, Gomard's «Page.»)
    title = next((k for k, l in enumerate(lines)
                  if re.fullmatch(r"(?:Table of )?Contents|Index|List of Plates",
                                  re.sub(r"<[^>]+>", "", l).strip().rstrip("."), re.I)), None)
    # the OCR doesn't always keep a two-column contents in pairs ("11. Lunge"
    # alone on a row, Barbasetti pdf 7): its entries are numbered, so each run
    # of numbered entries goes in number order
    if any(" | " in r or r.rstrip().endswith(" |") for r in rows):
        num = lambda l: re.match(r"\s*(\d+)\.\s", l)
        k = 0
        while k < len(lines):
            j = k
            while j < len(lines) and num(lines[j]):
                j += 1
            if j - k > 1:
                lines[k:j] = sorted(lines[k:j], key=lambda l: int(num(l).group(1)))
            k = max(j, k + 1)
    for k_row, raw in enumerate(lines):
        # OCR debris in the leaders: "parry...... /...... 78" (Prévost-Jollivet)
        raw = re.sub(r"(\.{2,})\s*[/|\\]\s*(\.{2,})", r"\1\2", raw)
        if not raw.strip():
            out.append(Line(gap=True))
            continue
        if raw.strip().strip("\x03\x04\x05\x06\x07") == BREAK:
            out += [Line(gap=True), Line(gap=True)]
            continue
        if raw.strip().strip("\x03\x04\x05\x06\x07") == RULE:
            out += _rule(width, size)
            continue
        if _STARS.match(raw) or raw.strip().strip("\x03\x04\x05\x06\x07") == DIVIDER:
            out += _divider(width, size)
            continue
        n = min(len(raw) - len(raw.lstrip(" ")), 8)
        body = raw.strip()
        plain = re.sub(r"<[^>]+>", "", body)
        # the page-number column's own label, «Pages.», set over the numbers
        # (Kirchhoffer pdf 105, Gomard pdf 330); the OCR often reads it as
        # the first entry's page number, «Note n° 2 …… Pages.» (Cordelois
        # pdf 400, Gomard pdf 325): the label goes above, the entry stays,
        # its number lost. Only a capitalised label after leaders: not «»
        # same page» (Lambertini pdf 132), nor Tiboldi's inline «… pag.»
        # with «» 14» dittos below (pdf 64)
        lab = re.fullmatch(r"(?P<lab>(?i:pages?|pag|pagine|pagina)\.?)", plain) \
            or re.fullmatch(r"(?P<text>.*?\S)\s*(?:(?:\.\s*){2,}|…+)\s*(?P<lab>(?:Pages?|Pag|Pagine|Pagina)\.?)", plain)
        if lab:
            out.append(Line(max(0.0, width - _w(lab.group("lab"), 0, size)), _spans(lab.group("lab"))))
            if "text" in lab.groupdict():
                entry = re.sub(r"\s*(?:(?:\.\s*){2,}|…+)\s*(?:Pages?|Pag|Pagine|Pagina)\.?\s*$", "", body)
                for k, v in enumerate(_wrap(_spans(entry), max(width - n * _SPACE_PT - 12, _MIN_WRAP), size, -12)):
                    out.append(Line(n * _SPACE_PT if k == 0 else n * _SPACE_PT + 12, v))
            continue
        m = _TOC_END.match(body)
        if m and not _heading_line(plain):
            tail = m.group("num")
            reserve = _w(tail, 0, size) + 24
            entry = re.sub(r"\s+\.$", "", m.group("text"))      # "Beat Parries . » 67"
            vl = _wrap(_spans(entry), max(width - n * _SPACE_PT - reserve - 12, _MIN_WRAP), size, -12)
            for k, v in enumerate(vl):
                out.append(Line(n * _SPACE_PT if k == 0 else n * _SPACE_PT + 12, v,
                                tail=tail if k == len(vl) - 1 else ""))
            continue
        if centre and (k_row == title or _heading_line(plain) or re.fullmatch(r"(?:CHAPTER|CAPITOLO|CHAPITRE|PART|PARTE)\b.*", plain, re.I)):
            for v in _wrap(_spans(body), width, size):
                out.append(Line(max(0.0, (width - sum(_w(t, i, size) for t, i in v)) / 2), v))
            continue
        # (the lines after the first sit 12 pt further in: wrapped that much
        # narrower, or they ran past the column -- Jacob-André pdf 324)
        for k, v in enumerate(_wrap(_spans(body), max(width - n * _SPACE_PT - 12, _MIN_WRAP), size, -12)):
            out.append(Line(n * _SPACE_PT if k == 0 else n * _SPACE_PT + 12, v))
    return out


_STEP = re.compile(r"^(?:[IVX]+|\d+)\.?\s+(?:TIME|TEMPO|TEMPS)\b", re.I)
_SPEAKER = re.compile(r"^(?:<i>)?(Maestro|Master|Allievo|Student|Pupil|Professeur|Élève)(?:</i>)?\s*[:.]?\s*$", re.I)


def lesson_glue(text):
    """A lesson with numbered steps -- the master's actions, then the
    pupil's "I. TEMPO ..." steps -- as one block, its blank lines gone, so
    _pair_lesson sees both halves (the side-by-side lays a page out block by
    block; the OCR sometimes leaves a blank line between every line of a
    lesson, Barbasetti pdf 141). The lesson runs back from its first step
    over speaker heads and short lines to a heading ("IV. EXAMPLE") or a
    long paragraph, and on to the line after its last step's text."""
    rows = (text or "").split("\n")
    plain = [_unmarked(r) for r in rows]
    steps = [k for k, r in enumerate(plain) if _STEP.match(r)]
    if not steps:
        return text
    drop = set()
    k = 0
    while k < len(steps):
        first = steps[k]
        # the steps: each with the lines straight under it; after a blank
        # line only another step continues the lesson
        j, last = first, first
        while j < len(rows) and _STEP.match(plain[j]):
            j += 1
            while j < len(rows) and plain[j] and not _STEP.match(plain[j]):
                j += 1
            last = j - 1
            while j < len(rows) and not plain[j]:
                j += 1
        start = first
        n = first - 1
        while n >= 0:
            r = plain[n]
            if not r:
                n -= 1
                continue
            heading = r.isupper() or re.match(r"^[IVX]+\.\s+\w+$", r) or re.match(r"^[a-z]\)\s", r)
            if heading or len(r.split()) > 40:
                break
            start = n
            n -= 1
        for m in range(start, last + 1):
            if not rows[m].strip():
                drop.add(m)
        while k < len(steps) and steps[k] <= last:
            k += 1
    return "\n".join(r for m, r in enumerate(rows) if m not in drop)


def _unmarked(row):
    """A row without _textlayer's start marks (INDENTED / FLUSH), stripped."""
    return row.strip().lstrip("\x03\x04\x05\x06\x07").strip()


def _pair_lesson(rows):
    """A lesson set in two columns in the book -- the master's actions left,
    the pupil's numbered steps right (Barbasetti: "Maestro: | Allievo: / I.
    TEMPO ...") -- arrives as two blocks one after the other. When the
    master has as many lines as the pupil has steps, pair them back into a
    two-column table, so the actions alternate as printed (reviewer,
    2026-10-18). Returns the rows with each such run replaced by one
    "\x00TABLE" row."""
    import html as _html
    out, k = [], 0
    while k < len(rows):
        j = k
        heads = []
        if _SPEAKER.match(_unmarked(rows[j])):
            heads.append(_unmarked(rows[j])); j += 1
        left = []
        while j < len(rows) and _unmarked(rows[j]) and not _STEP.match(_unmarked(rows[j])) \
                and not _SPEAKER.match(_unmarked(rows[j])):
            left.append(_unmarked(rows[j])); j += 1
        while j < len(rows) and not _unmarked(rows[j]):
            j += 1
        if j < len(rows) and _SPEAKER.match(_unmarked(rows[j])):
            heads.append(_unmarked(rows[j])); j += 1
        steps = []
        while j < len(rows) and _unmarked(rows[j]):
            line = _unmarked(rows[j])
            if _STEP.match(line):
                steps.append([line])
            elif steps:
                steps[-1].append(line)
            else:
                break
            j += 1
        if left and len(steps) >= 2 and len(left) == len(steps) and all(len(x) >= 2 for x in steps) \
                and all(len(re.sub(r"<[^>]+>", "", l).split()) <= 25 for l in left):    # (Barbasetti pdf 141: 19 words)
            cell = lambda t: re.sub(r"&lt;(/?i)&gt;", r"<\1>", _html.escape(t))
            body = ""
            if len(heads) == 2:
                body += "<tr>" + "".join(f"<th>{cell(re.sub(r'[:.]$', '', h))}</th>" for h in heads) + "</tr>"
            for l, st in zip(left, steps):
                body += f"<tr><td>{cell(l)}</td><td>{cell(st[0])}<br>{cell(' '.join(st[1:]))}</td></tr>"
            out.append("\x00TABLE" + "<table>" + body + "</table>")
            k = j
            continue
        out.append(rows[k]); k += 1
    return out


def _layout_paras(text, width, size, style, centre=False, toc=None, cont=False, as_printed=False):
    """layout() with a paragraph style. A line is a paragraph of running
    text only when it reads as one: long (60+ letters), or ending a sentence
    or list item right after another paragraph (Kirchhoffer's "The thumb
    guard, ...;"). Short lines without that ending, and the lines of a brace
    group, are structure -- drill steps, two-column dialogue tables (Barbasetti
    scan 134), Gomard's braced feints (scan 232) -- and keep the OCR's own
    lines and blank lines. A blank line is dropped only between two
    paragraphs, at least one of them long (two short ones -- lines of
    dialogue -- keep it). `cont`: the page opens mid-paragraph (the scan's
    text layer, _textlayer): its first paragraph gets no indent."""
    out = []
    prev, prev_long = "start", False    # start | prose | prose-open | other
    gap = brace = prev_colon = after_note = False
    head_above = 0                       # the heading line just above: its level (0: none)
    text = italian_low_high(italian_line_numerals(line_name_italics(text)))
    if toc if toc is not None else _toc_page((text or "").split("\n")):
        return _layout_toc(re.sub("[\x03-\x07]", "", text or "").split("\n"), width, size, centre)
    # `as_printed`: a title page's lines as the book breaks them, never joined
    # (Joseph-Renaud pdf 17: «were printed / on Holland paper» ran together)
    rows = even_lists(_pair_lesson((text or "").split("\n") if as_printed else _rejoin(text)))
    for at, raw in enumerate(rows):
        if raw.startswith("\x00TABLE"):
            # a full blank line before and after a table, never tight against
            # the text (reviewer, 2026-10-18)
            if out:
                out += [Line(gap=True), Line(gap=True)]
            out.append(Line(table=raw[len("\x00TABLE"):]))
            out += [Line(gap=True)]
            gap, prev, prev_long = False, "other", False
            continue
        if raw.strip().strip("\x03\x04\x05\x06\x07") == BREAK:
            # the book's space between two sections: a blank line in a book
            # that indents its paragraphs, two where a blank line already
            # parts them; the paragraph after it opens as a new one
            out += [Line(gap=True)] * (2 if style == "spaced" else 1)
            gap, prev, prev_long = False, "other", False
            continue
        if raw.strip().strip("\x03\x04\x05\x06\x07") == RULE:
            out += _rule(width, size)
            gap, prev, prev_long = False, "other", False
            continue
        if _STARS.match(raw) or raw.strip().strip("\x03\x04\x05\x06\x07") == DIVIDER:
            out += _divider(width, size)
            gap, prev, prev_long = False, "other", False
            continue
        if not raw.strip():
            gap = prev != "start" and not after_note
            brace = False
            continue
        # where the book starts this row (_textlayer): at the paragraph indent,
        # or flush -- what the print shows wins over the guesses below
        head = raw.lstrip(" ")[:1]
        forced = {"\x03": "indent", "\x04": "flush", "\x05": "hanging", "\x06": "right", "\x07": "centre"}.get(head)
        raw = raw.replace("\x03", "").replace("\x04", "").replace("\x05", "").replace("\x06", "").replace("\x07", "")
        m = _MARGIN_RE.match(raw)
        if m:
            if NOTES_SNUG:
                if out and not out[-1].gap and not out[-1].note:
                    out.append(Line(gap=True))
                after_note = True
            elif gap:
                out.append(Line(gap=True))
            gap, prev = False, "other"
            note = re.sub(r"</?i>", "", m.group(1))
            for vline in _wrap([(note, 1)], max(width - NOTE_INDENT, _MIN_WRAP), size):
                out.append(Line(NOTE_INDENT, vline, note=True))
            continue
        under_note, after_note = after_note, False
        brace = brace or "{" in raw
        n = len(raw) - len(raw.lstrip(" "))
        body = raw[n:]
        plain = re.sub(r"<[^>]+>", "", body).strip()
        long_ = len(plain) >= 60
        ends = bool(_PARA_END.search(body))
        # a long numbered paragraph ("4° Le bras droit ...", Joseph-Renaud pdf
        # 8) is a paragraph like any other; a short numbered drill step is not
        numbered = bool(_LIST_START.match(body)) and long_ and not body.lstrip().startswith(("—", "-", "•", "*"))
        prose = (not brace and (n <= 4 or long_) and (_para_line(body) or numbered)
                 and (long_ or (ends and prev == "prose")))
        # an indented sentence under a line ending ":" is a quotation, set
        # like the verse above it, not a title (Masiello pdf 67 «He would
        # rather be dead than called a coward.»; owner, 2026-11-16)
        quote = (prev_colon and n >= 2 and len(plain.split()) >= 6 and "—" not in plain
                 and (at == 0 or not rows[at - 1].strip()) and (at + 1 == len(rows) or not rows[at + 1].strip()))
        if quote and not forced:
            prose = False                 # kept at its indent, as the verse
        if forced and not brace:
            prose = True                  # the print says it's a paragraph of its own
        if prose:
            raw, n = body, 0
        new_para = prose and prev in ("start", "prose", "other") and not (
            prev == "start" and (cont or not long_ or re.match(r"(?:<i>)?[«“\"(]?[a-zà-ÿ]", raw)))
        if forced == "indent" and not brace:
            new_para = True
        elif forced in ("flush", "hanging"):
            new_para = False
        if NOTES_SNUG and under_note and prose and forced in (None, "flush"):
            new_para = True               # the paragraph a note stands beside (see NOTES_SNUG)
        # ... but not before a run-in section title ("L'épée. — Tous les
        # assauts", "Tactique générale. — "): the book leaves space there
        run_in = bool(_RUN_IN.match(plain))
        drop_gap = (style == "indented" and prose and prev == "prose" and (long_ or prev_long)
                    and not run_in and not prev_colon)
        # a figure reference set under a title («Parata di Seconda / (Fig. 30)»,
        # Barbasetti; Bruno) belongs to it: the title still stands alone
        # -- and the reference marks it a title even with the text right under
        # it («(Fig. 31) / a) Partendo…», Barbasetti pdf 74)
        fig_ref = at + 1 < len(rows) and bool(_FIG_REF.match(rows[at + 1]))
        alone = ((at == 0 or not rows[at - 1].strip())
                 and (fig_ref or at + 1 == len(rows) or not rows[at + 1].strip()))
        # a title ending "." ("Synoptic charts.") only after a heading or at
        # the top -- after running text it is a one-line paragraph ("He returns.")
        # the page's last line breaking off mid-sentence ("... taking a pace
        # forward, in", Prévost-Jollivet pdf 210) runs on to the next page
        cut = (not any(r.strip() for r in rows[at + 1:]) and len(plain.split()) >= 6
               and bool(re.search(r"[a-zà-ÿ,]$", plain)))
        # a row the text layer placed (indent, flush, hanging) is text, not a
        # heading (Prévost-Jollivet pdf 315: a glossary's last headword)
        title = alone and not cut and not forced and not quote and _title_line(plain) and (
            not re.search(r"\.(?:</i>)?$", body) or prev in ("start", "other")
            or bool(re.match(r"(?:§\s*)?[\dIVXLC]+[.°]", plain)))
        if CENTRED_SUMMARIES and head_above == 2 and not brace and _summary_row(plain):
            # a chapter's summary, centred in small type under its heading
            # (Masiello 1887 pdf 435, 482; page sweep 2026-11-15)
            for vline in _wrap(_spans(body), width, size * 0.85):
                w = sum(_w(t, i, size * 0.85) for t, i in vline)
                out.append(Line(max(0.0, (width - w) / 2), vline, scale=0.85))
            gap, prev = False, "other"
            continue
        is_head = not brace and not forced and (title or (not prose and _heading_line(plain)))
        # a row the book centres (_textlayer.CENTRE): a heading when it reads
        # as a title or is in capitals; else a centred line in body weight
        # below (page sweep 2026-11-15: Gomard, Prévost-Jollivet, Jacob-André,
        # Joseph-Renaud headings set as body lines)
        if forced == "centre" and not brace:
            is_head = _heading_line(plain) or _title_line(plain)
        # a line of a block of capitals with a name in its own case («THE
        # FRIEND AND MAESTRO Ferdinando Masiello», Masiello pdf 10): set like
        # the capitals round it (owner, 2026-11-16)
        if (not is_head and not brace and not forced and 0 < at < len(rows) - 1
                and len(plain.split()) <= 12 and _in_caps_block(rows, at)):
            is_head = True
        # a book that sets its numbered sections «§ 4. — Title.» in bold: such a
        # line is a heading even when long or with the text right under it
        # (Masiello 1887 «§ 54. — Straight feint on the outside, ...» was set
        # as running text, between headings centred in bold) -- also where
        # the text layer placed the row (indent, flush, centre: Masiello 1902
        # saber § 34, § 42, § 150; Masiello 1887 § 26, § 41, § 165; 2026-12-29)
        if (not is_head and BOLD_SECTIONS and not brace and forced != "right"
                and re.match(r"§\s*\d+[.°]?\s*[—–-]\s*\S", plain) and len(plain.split()) <= 30
                and not _LEADERS.search(plain)):
            is_head = True
        # a title in capitals right under a part or chapter heading is its
        # title, even where the text layer placed the row (Danet pdf 62
        # «DE LA MARCHE.» under «CHAPITRE II.»)
        if (not is_head and forced in ("flush", None) and not brace and head_above in (1, 2)
                and _heading_line(plain)):
            is_head = True
        # the «(Fig. 30)» line right under a title: set with it
        if not is_head and head_above and _FIG_REF.match(plain):
            is_head = True
        level = heading_level(plain) if is_head else 0
        if is_head and level == 3 and head_above in (1, 2) and not re.match(r"(?:§\s*)?\d+[.°]", plain):
            # a part's or chapter's own title, set under "CHAPTER III" -- not
            # its first numbered section (Barbasetti «14. Inviti»)
            level = head_above
        head_above = level if is_head else 0
        if is_head and (centre or level in (1, 2) or forced == "centre"):
            # a heading: centred (when the book centres them); a part or
            # chapter title larger and with more space before it
            if HEAD_LOG is not None:
                HEAD_LOG.append((level, plain))
            hs, hb = size * HEAD_SCALE[level], HEAD_BOLD[level]
            last = next((l for l in reversed(out) if not l.gap), None)
            follows = (level in (1, 2) and last is not None and last.scale == HEAD_SCALE[level])
            before = 0 if follows else {1: 2, 2: 1}.get(level, 1 if gap else 0)
            while follows and out and out[-1].gap:
                out.pop()                     # the space after the line above: the title sits under it
            if out and not all(l.gap for l in out):
                out += [Line(gap=True)] * before
            gap = prev_colon = False
            spans = _spans(body)
            if level == 3 and BOLD_SECTIONS:
                spans = bold_title(spans)
            for vline in _wrap(spans, width, hs, bold=hb):
                w = sum(_w(t, i, hs, hb) for t, i in vline)
                # parts and chapters centred even in a book that sets its other
                # headings flush left (Danet's «CHAPITRE II.»)
                out.append(Line(max(0.0, (width - w) / 2) if centre or level in (1, 2) or forced == "centre" else 0.0, vline,
                                scale=HEAD_SCALE[level], bold=hb))
            if level in (1, 2) and at + 1 < len(rows) and rows[at + 1].strip():
                out.append(Line(gap=True))    # space under it (a blank line in the text gives its own)
            prev, prev_long = "other", False
            continue
        if gap and not drop_gap:
            out.append(Line(gap=True))
        elif style == "spaced" and new_para and prev == "prose" and not gap:
            out.append(Line(gap=True))
        gap = False
        first = size * PARA_INDENT_EM if (style == "indented" and new_para) else 0.0
        indent = n * _SPACE_PT
        avail = max(width - indent, _MIN_WRAP)
        if forced == "centre" and not brace:
            for vline in _wrap(_spans(raw[n:]), width, size):
                w = sum(_w(t, i, size) for t, i in vline)
                out.append(Line(max(0.0, (width - w) / 2), vline))
        elif forced == "right" and not brace:
            # a closing signature, flush right as the book sets it; a title set
            # so at the top of a page (the left half of a spread title,
            # Masiello's synoptic tables) in bold where the book's headings are
            hb = BOLD_SECTIONS and prev == "start" and _title_line(plain)
            for vline in _wrap(_spans(raw[n:]), avail, size, bold=hb):
                w = sum(_w(t, i, size, hb) for t, i in vline)
                out.append(Line(max(indent, width - w), vline, bold=hb))
        elif (not forced and not brace and cont and not any(r.strip() for r in rows[:at])
              and any(r.lstrip(" ").startswith("\x05") for r in rows)):
            # a glossary entry run on from the page before, on a page set with
            # hanging indents: its lines at the indent, as the rest of the
            # entry (Prévost-Jollivet pdf 316, 319; page sweep 2026-11-15)
            hang = size * PARA_INDENT_EM
            for vline in _wrap(_spans(raw[n:]), max(avail - hang, _MIN_WRAP), size):
                out.append(Line(indent + hang, vline))
        elif forced == "hanging" and not brace:
            # a glossary entry as the book sets it: first line flush, the rest in
            hang = size * PARA_INDENT_EM
            for k, vline in enumerate(_wrap(_spans(raw[n:]), max(avail - hang, _MIN_WRAP), size, -hang)):
                out.append(Line(indent + (0.0 if k == 0 else hang), vline))
        else:
            for k, vline in enumerate(_wrap(_spans(raw[n:]), avail, size, first)):
                out.append(Line(indent + (first if k == 0 else 0.0), vline))
        prev = ("prose" if ends else "prose-open") if prose else "other"
        prev_long = long_
        # a line ending ":" introduces a list or table: the gap after it stays
        prev_colon = bool(re.search(r":(?:</i>)?\s*$", body))
    return out


_SALUTATION = re.compile(r"(?i)(?:my\s+)?(?:very\s+)?(?:dear|sir|madam|gentlemen|monsieur|madame|messieurs|cher|chère|caro|cara|egregio|gentile)\b[^.!?\n]{0,40},$")


def _all_caps(p):
    """A block in capitals: a title page's long subtitle (Gomard pdf 12,
    «LA THÉORIE DE L'ESCRIME … PRÉCÉDÉE D'UNE INTRODUCTION …», 50 words)."""
    letters = [c for c in re.sub(r"<[^>]+>", "", p) if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) > 0.9 * len(letters)


def display_page(text, page_num):
    """A display page -- title page, half-title, a plate's title leaf, a
    publisher's notice: no printed page number (none read, or reconcile's
    "[n]") and only a few short blocks (8 at most, 30 words each). The book
    centres such a page's lines, and a line the OCR filed as its running
    head is its title (Kirchhoffer pdf 10: «L'ESCRIME»), not a head."""
    pn = str(page_num or "").strip()
    if pn and not pn.startswith("[") and pn.lower() != "none":
        return False
    text = (text or "").strip()
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    # a letter's opening («MY DEAR JACOB,», Jacob-André pdf 42): set as text,
    # like the letter's other pages (owner, 2026-11-16)
    # -- a salutation with the letter's text under it, not a closing formula
    # («SIR, / OF YOUR IMPERIAL MAJESTY,», Grisier pdf 12)
    if any(_SALUTATION.match(re.sub(r"<[^>]+>", "", p).strip()) and k + 1 < len(paras)
           and len(paras[k + 1].split()) >= 15 for k, p in enumerate(paras[:3])):
        return False
    return (bool(paras) and not text.startswith("[") and len(paras) <= 8
            and all(len(p.split()) <= 30 or _all_caps(p) for p in paras)
            and not re.search(r"\[\[TABLE|\[table|<table", text) and not toc_page(text))


def centre_lines(lines, width, size):
    """The same lines, each centred in `width` (a title page's lines)."""
    for ln in lines:
        if not ln.gap and ln.indent >= 0 and not ln.tail:
            ln.indent = max(0.0, (width - line_width(ln, size)) / 2)
    return lines


def fit_on_sheet(y, w, h, below, bottom):
    """A picture (w x h, plus `below` under it) set at y: the size it is
    drawn at on this sheet, or None when it goes to the next one. One that
    misses the foot by up to a tenth of its height is drawn that much
    smaller, on the page the book prints it on (Danet pdf 127 ornament)."""
    short = y + h + below - bottom
    if short <= 0:
        return w, h
    if short <= 0.1 * h:
        return w * (h - short) / h, h - short
    return None


def _heading_like(ln, width):
    """A line set apart as a heading: larger, bold, in capitals or centred.
    draw(keep_heads=True) -- the English-only PDF, whose text runs on across
    sheets -- sends such a line that opens a paragraph to the next sheet with
    its text when no line of that text fits under it (page sweep 2026-11-14:
    Gomard 7 sheets, Kirchhoffer and Jacob-André 1 each ended on a heading)."""
    text = "".join(s for s, _ in ln.spans).strip()
    return bool(text) and (ln.scale > 1 or ln.bold or ln.indent > width * 0.15
                           or (text.isupper() and len(text) > 2))


def draw(page, rect, lines, size, *, leading=1.28, gap_frac=0.55, fresh_top=None,
         color=(0, 0, 0), dry=False, keep_heads=False):
    """Draw as many `lines` as fit in `rect` (x0, y0, x1, y1).

    Returns (leftover_lines, y_end). `leftover_lines` is empty when everything
    fit. With dry=True nothing is drawn -- use it to test whether a given
    size fits before committing. `fresh_top`: the column's top on a new
    sheet -- a table that does not fit here but would there comes back in
    the leftover (without it, such a table is skipped).
    """
    x0, y0, x1, y1 = rect
    lh = size * leading
    y = y0
    tw = None if dry else fitz.TextWriter(page.rect)
    tw_note = None if dry else fitz.TextWriter(page.rect)
    wrote = wrote_note = False
    leftover = []
    for idx, ln in enumerate(lines):
        if ln.gap:
            y += lh * gap_frac
            continue
        if ln.indent < 0:            # rule sentinel (footnote separator)
            if y + lh * 0.8 > y1:
                leftover = lines[idx:]
                break
            y += lh * 0.35
            if not dry:
                page.draw_line((x0, y), (x0 + min(120, x1 - x0), y),
                               width=0.4, color=color)
            y += lh * 0.35
            continue
        if ln.table:
            h = draw_table(page, (x0, y, x1, y1), ln.table, size=min(size, 8.5), dry=True)
            if h is None:
                # the table is first and does not fit here: on a sheet of its
                # own it would (`fresh_top`, the column's top) -- hand it back
                # for the next sheet. It used to be skipped, and the rest of
                # the page went on below without it (Barbasetti pdf 119: the
                # II and III «Esercizi» lost at the foot of a sheet)
                if idx == 0 and fresh_top is not None and fresh_top < y and draw_table(
                        page, (x0, fresh_top, x1, y1), ln.table, size=min(size, 8.5), dry=True) is not None:
                    leftover = lines[idx:]
                    break
                if idx == 0:            # can't fit even on a fresh page: skip it
                    continue
                leftover = lines[idx:]
                break
            if not dry:
                draw_table(page, (x0, y, x1, y1), ln.table, size=min(size, 8.5))
            y = h + lh * 0.4
            continue
        lsz, llh = size * ln.scale, lh * ln.scale       # a heading: larger
        if y + llh > y1:
            leftover = lines[idx:]
            break
        if (keep_heads and (idx == 0 or lines[idx - 1].gap) and not ln.note
                and (fresh_top is None or y > fresh_top + 1)
                and _heading_like(ln, x1 - x0)):
            need, j = llh, idx + 1
            while j < len(lines) and lines[j].gap:
                need += lh * gap_frac
                j += 1
            if j < len(lines) and not lines[j].table and lines[j].indent >= 0 and y + need + lh > y1:
                leftover = lines[idx:]
                break
        if tw is not None:
            writer = tw_note if ln.note else tw
            pt = fitz.Point(x0 + ln.indent, y + lsz)
            for txt, ital in ln.spans:
                if not txt:
                    continue
                res = writer.append(pt, txt, font=_font(_face(ital, ln.bold)),
                                    fontsize=lsz)
                # TextWriter.append returns (text_rect, last_point) on this
                # PyMuPDF; older builds return just the point.
                pt = res[1] if isinstance(res, (tuple, list)) else res
                if ln.note:
                    wrote_note = True
                else:
                    wrote = True
            if ln.tail:
                tail_w = _font(ROMAN).text_length(ln.tail, fontsize=size)
                dot_w = _font(ROMAN).text_length(". ", fontsize=size)
                gap_w = x1 - tail_w - 4 - (pt.x + 4)
                if gap_w > dot_w:
                    writer.append(fitz.Point(pt.x + 4, y + size), ". " * int(gap_w / dot_w),
                                  font=_font(ROMAN), fontsize=size)
                writer.append(fitz.Point(x1 - tail_w, y + size), ln.tail,
                              font=_font(ROMAN), fontsize=size)
                wrote = wrote or not ln.note
            if ln.note and NOTE_BAR:
                bx = x0 + ln.indent - 5
                page.draw_line((bx, y + size * 0.15), (bx, y + lh * 0.95),
                               width=0.8, color=NOTE_COLOR)
        y += llh
    if wrote:
        tw.write_text(page, color=color)
    if wrote_note:
        tw_note.write_text(page, color=NOTE_COLOR)
    return leftover, y


def strip_leading_gaps(lines):
    i = 0
    while i < len(lines) and lines[i].gap:
        i += 1
    return lines[i:]


FN_HEADER = "___FOOTNOTES___"


_INLINE_NOTE = re.compile(r"†(\d+)|<fn>(.*?)</fn>", re.S | re.I)


def inline_notes(text):
    """A note written inline after step 2 -- in a [[fix]] or a page edit
    ("phrase<fn>Translator's note: …</fn>") -- becomes a numbered note:
    a † mark in the text and its line in the page's ___FOOTNOTES___ block.
    Step 2 numbers the model's notes (_tx_notes.pull_footnotes), but fixes
    are applied after it, so their <fn> reached the PDFs as raw tags (about
    50 notes in 19 books, found 2026-12-24). The page's † marks are numbered
    again in reading order; its other note lines (the book's own "(1) …"
    notes, "…" continuations) follow. translation.txt is not changed."""
    if not text or "<fn>" not in text.lower():
        return text
    body, sep, rest = text.partition(FN_HEADER)
    old, other = {}, []
    for line in rest.split("\n"):
        m = re.match(r"\s*†(\d+)\s*(.*)", line)
        if m:
            old.setdefault(m.group(1), m.group(2).strip())
        elif line.strip():
            other.append(line.strip())
    notes, used = [], set()

    def mark(m):
        if m.group(1) is not None:
            if m.group(1) not in old:
                return m.group(0)
            used.add(m.group(1))
            notes.append(old[m.group(1)])
        else:
            notes.append(re.sub(r"\s+", " ", m.group(2)).strip())
        return f"†{len(notes)}"

    body = _INLINE_NOTE.sub(mark, body)
    other = [_INLINE_NOTE.sub(mark, l) for l in other]   # a <fn> written inside a note
    notes += [n for k, n in old.items() if k not in used]
    lines = [f"†{i} {n}" for i, n in enumerate(notes, 1)] + other
    return body.rstrip() + "\n\n" + FN_HEADER + "\n" + "\n".join(lines)


def split_footnotes(text):
    """(body, [note_str, ...]) -- peel off the trailing ___FOOTNOTES___
    block that 2_translate.py appends. Empty list if there is none."""
    body, sep, rest = text.partition(FN_HEADER)
    if not sep:
        return text.rstrip(), []
    return body.rstrip(), [n for l in rest.strip().splitlines() if l.strip() for n in split_note_run(l)]


ECHO_KEEP_HEADS = True    # drop_margin_echoes: keep a heading the note repeats (a switch for dry runs)


def drop_margin_echoes(text):
    """A margin note the OCR also read into the running text (Gomard pdf
    310: "The gliding or glide." as a body line next to ⟦MARGIN: The
    gliding or glide.⟧): the body copy goes. A body line is an echo when
    it is short (12 words or fewer) and its words are a margin note's
    within eight lines of it."""
    lines = (text or "").split("\n")
    plain = lambda t: re.sub(r"[^\w]+", " ", re.sub(r"<[^>]+>", "", t)).strip().lower()
    notes = [(k, plain(m.group(1))) for k, l in enumerate(lines) for m in [_MARGIN_RE.match(l)] if m]
    if not notes:
        return text
    # the same note twice on one page is no margin note: the margin step
    # read a lesson's label column (Masiello pdf 581, «Parerà seconda.»
    # beside §56 and §57) -- the notes go, the labels stay in the text
    twice = {n for _, n in notes if sum(n == m for _, m in notes) > 1}
    if twice:
        gone = {j for j, n in notes if n in twice}
        gone |= {j + 1 for j in gone if j + 1 < len(lines) and not lines[j + 1].strip()}
        lines = [l for k, l in enumerate(lines) if k not in gone]
        notes = [(k, plain(m.group(1))) for k, l in enumerate(lines) for m in [_MARGIN_RE.match(l)] if m]
        if not notes:
            return "\n".join(lines)
    # a line standing alone between blank lines that is only the start of a
    # longer note is the book's own sub-heading, which the note repeats
    # (Gomard pdf 173 «De l'engagement de quarte.»): kept
    alone = lambda k: (k == 0 or not lines[k - 1].strip()) and (k + 1 == len(lines) or not lines[k + 1].strip())
    out = []
    for k, l in enumerate(lines):
        p = plain(l)
        if p and not _MARGIN_RE.match(l) and len(p.split()) <= 12 and (
                # further than 3 lines only a phrase of 4+ words (Gomard pdf 65, 6 apart):
                # a short lesson cell the margin step mistook for a note is text (Masiello pdf 581)
                any((abs(k - j) <= 3 or (abs(k - j) <= 8 and len(p.split()) >= 4))
                    and n and (p == n or (len(p) > 8 and p in n and not (ECHO_KEEP_HEADS and alone(k))))
                    for j, n in notes)):
            continue
        out.append(l)
    return "\n".join(out)


def drop_caption_copies(text, captions, labelled=None):
    """A picture's caption the OCR also set in the page's text, as a margin
    note or as a line of its own, in the English-only PDF where the caption
    is drawn under its picture (2026-12-29): «⟦MARGIN: Fig. 17. — Parry of
    terza.⟧» and the line «Fig. 16. — Parry of quarta.» beside pictures
    captioned "Parry of terza." / "Parry of quarta." (Tiboldi pdf 41);
    «⟦MARGIN: Fig. 4. — Mr. Camille Prévost. — Position of the lunge.⟧»
    under that caption (André pdf 27). A margin note goes when it is a
    drawn caption, with or without its figure label; a line of the text only
    when it opens with a figure label and the rest is a drawn caption -- a
    heading that reads like a caption stays (the book may print both).
    `labelled` (a dict), when given, gets {caption index: the copy} where
    the copy has the figure label the drawn caption lacks: the printed
    caption, label and case as the book sets them («Fig. 6. — The
    engagement. Engagement in quarte (1).» over step 1's «The engagement.
    engagement in quarte (1).», André pdf 31)."""
    plain = lambda t: re.sub(r"[\W_]+", " ", re.sub(r"<[^>]+>", "", t or "")).strip().lower()
    label = re.compile(r"^fig(?:ure|ura)?\s*\d+[a-z]?\s+")
    caps = [plain(c) if c and len(plain(c)) >= 6 else None for c in captions]
    if not any(caps) or not text:
        return text
    body, sep, notes = text.partition("___FOOTNOTES___")

    def copy(line):
        m = _MARGIN_RE.match(line)
        t = plain(m.group(1) if m else line)
        if not t or len(t.split()) > 25:
            return False
        bare = label.sub("", t)
        for k, c in enumerate(caps):
            if c and ((m and t == c) or (bare != t and bare == c)):
                if labelled is not None and bare != t and not label.match(c) and k not in labelled:
                    labelled[k] = (m.group(1) if m else line).strip()
                return True
        return False

    lines = body.split("\n")
    kept = [l for l in lines if not copy(l)]
    if len(kept) == len(lines):
        return text
    tail = body[len(body.rstrip("\n")):]          # the line break before the notes marker
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip("\n") + tail + sep + notes


_LINE_QUOTE = re.compile(r"^(\s*)(?:«|•)\s*")


REOPEN_QUOTES = True      # english_quotes: open each paragraph of a quotation (a switch for dry runs)


def english_quotes(text):
    """The book's quotation marks in English form (reviewer, 2026-10-22):
    «…» -> “…”, straight "…" -> “…”. Old books open every printed line of a
    quotation with « (Gomard, Barbasetti) -- the OCR sometimes reads it as
    • (Prévost-Jollivet pdf 237, which came out as a bulleted list): a run
    of 3+ such lines, one of them running on (a small letter), is one
    quotation -- its first mark opens it, the rest go. A » standing alone
    between spaces is a ditto mark ("4th  »  wide", contents "...... » 268")
    and stays. Table rows are left alone; contents pages are not passed in."""
    lines = (text or "").split("\n")
    # 1. per-line marks: a run of lines opening with « or •
    k = 0
    while k < len(lines):
        j = k
        while j < len(lines) and _LINE_QUOTE.match(lines[j]) and not lines[j].startswith("\x00TABLE"):
            j += 1
        if j - k >= 3 and any(re.match(r"\s*(?:«|•)\s*[a-zà-ÿ]", lines[n]) for n in range(k + 1, j)):
            lines[k] = _LINE_QUOTE.sub(lambda m: m.group(1) + "«", lines[k], count=1)
            for n in range(k + 1, j):
                lines[n] = _LINE_QUOTE.sub(lambda m: m.group(1), lines[n], count=1)
        k = max(j, k + 1)
    # 2. pair « with », dropping a « that reopens an open quotation, or that
    # opens a line (or follows a split word) before a small letter -- the
    # per-line mark of a quotation opened earlier: "after the examination /
    # « approved", "out- « side"
    out, open_, prev_text = [], False, ""
    for line in lines:
        if line.startswith("\x00TABLE"):
            out.append(line)
            continue
        if out and out[-1].strip():
            prev_text = out[-1]
        res, i = [], 0
        while i < len(line):
            c = line[i]
            if c == "«":
                rest = line[i + 1:].lstrip(" \u00a0")
                cont = bool(re.match(r"[a-zà-ÿ]", rest)) and (not line[:i].strip() or line[:i].rstrip().endswith("-"))
                # a paragraph that opens with « inside a quotation running on
                # from the paragraph before: English opens each paragraph of
                # a quotation again (Joseph-Renaud's dialogues: every
                # paragraph after the first had lost its mark)
                # (only after a full line of prose ending a sentence: old books
                # open every line of verse with «, which English doesn't)
                before = re.sub(r"<[^>]+>", "", prev_text).strip()
                reopen = (open_ and not cont and not line[:i].strip() and REOPEN_QUOTES
                          and bool(re.match(r"[A-ZÀ-Ý“\"<]", rest))
                          and len(before) >= 60 and bool(re.search(r"[.!?…:»”]$", before)))
                if reopen:
                    res.append("“")
                    i += 1
                    while i < len(line) and line[i] in " \u00a0":
                        i += 1
                    continue
                if open_ or cont:
                    i += 1                                   # a continuation mark: gone
                    while i < len(line) and line[i] == " ":
                        i += 1
                    continue
                open_ = True
                res.append("“")
                i += 1
                while i < len(line) and line[i] in " \u00a0":
                    i += 1
                continue
            if c == "»":
                before = line[:i].rstrip()
                after = line[i + 1:i + 2]
                # alone between spaces, not after the end of a sentence: a ditto mark
                ditto = (not open_ and (not before or line[i - 1] in " \u00a0\t.") and (not after or after in " \u00a0\t")
                         and not (re.search(r"[.!?…]$", before) and not re.search(r"(?:\.\s?){4,}$", before)))
                if ditto:
                    res.append(c)
                else:
                    while res and res[-1] in " \u00a0":
                        res.pop()
                    res.append("”")
                    open_ = False
                i += 1
                continue
            res.append(c)
            i += 1
        out.append("".join(res))
    # 3. straight double quotes, by position: opening after a space or start
    # (never inside a table row: its HTML has colspan="13" -- Kirchhoffer pdf 75)
    def straight(line):
        if line.startswith("\x00TABLE"):
            return line
        line = re.sub(r'(^|[\s(\[—–-])"(?=\S)', "\\1“", line)
        return line.replace('"', "”")
    return "\n".join(straight(l) for l in out)


def split_note_run(note):
    """One line holding several of the author's notes -- "(1) ... (2) ...",
    "1. ... 2. ..." (the translation runs them together; Kirchhoffer pdf 26,
    Prévost-Jollivet pdf 210) -> one string per note. Split only at the
    next number in sequence, after the end of a sentence or a closing
    mark, so a number inside a note never splits it."""
    m = re.match(r"\s*(\()?(\d{1,3})(\))?[.)]?\s", note)
    if not m or (m.group(1) and not m.group(3)) or (not m.group(1) and not re.match(r"\s*\d{1,3}\.\s", note)):
        return [note]
    paren, k = bool(m.group(1)), int(m.group(2))
    out, rest = [], note
    while True:
        nxt = (rf"\({k + 1}\)\s" if paren else rf"{k + 1}\.\s+(?=[A-ZÀ-Ý«“\"(<])")
        hit = None
        for h in re.finditer(rf"(?<=[.!?»”)\]…:;])\s+(?={nxt})", rest):
            # not after "p." / "fig." / "art." ...: "see p. 3. Then" is no note 3
            # ("Op. cit." and "ibid." end a note, so they may come before one)
            if not re.search(r"(?i)\b(?:p|pp|fig|figs|art|n|no|nos|vol|ch|chap|cf)\.$", rest[:h.start()]):
                hit = h
                break
        if not hit:
            break
        out.append(rest[:hit.start()].rstrip())
        rest, k = rest[hit.end():], k + 1
    return out + [rest] if out else [note]


def footnote_lines(notes, width, size):
    """Lay a list of note strings for drawing: a thin rule, then each note
    wrapped with a hanging indent. Each note already self-identifies -- a
    "(1)" from the book, "[margin note] ...", or a "French: <term>" source
    reference -- so no block label (it just wasted a line). Returns
    list[Line] (first is a rule sentinel: indent<0)."""
    out = [Line(indent=-1.0)]  # rule marker for draw()
    hang = size * 0.9
    for n in notes:
        # the lines after the first are set in by the hanging indent: wrapped
        # that much narrower, or they ran past the column (Gomard pdf 32)
        n = typeset(whole_word_italics(n))
        wrapped = _wrap(_spans(n), max(width - hang, _MIN_WRAP), size, -hang)
        for j, vl in enumerate(wrapped):
            out.append(Line(0.0 if j == 0 else hang, vl))
    return out


def measure(lines, size, *, leading=1.28, gap_frac=0.55):
    """Total height `lines` will occupy."""
    h = 0.0
    for ln in lines:
        h += line_height(ln, size, leading, gap_frac)
    return h


# ---- tables ----------------------------------------------------------------

def parse_table(html_text):
    """An OCR'd HTML table -> (rows, n_cols): rows = [[cell, ...], ...],
    cell = {"text", "row", "col", "rowspan", "colspan", "head"} placed on a
    grid (rowspan / colspan honoured)."""
    import html as _html
    rows, taken, out = re.findall(r"<tr\b[^>]*>(.*?)</tr>", html_text, re.S | re.I), {}, []
    n_cols = 0
    for r, row in enumerate(rows):
        c, line = 0, []
        for m in re.finditer(r"<(t[hd])\b([^>]*)>(.*?)</t[hd]>", row, re.S | re.I):
            while taken.get((r, c)):
                c += 1
            rs = int((re.search(r'rowspan="?(\d+)', m.group(2)) or [0, 1])[1])
            cs = int((re.search(r'colspan="?(\d+)', m.group(2)) or [0, 1])[1])
            text = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<(?!/?i>|br\s*/?>)[^>]+>", " ", m.group(3)))).strip()
            text = typeset(whole_word_italics(re.sub(r"\s*<br\s*/?>\s*", "\n", text)))
            line.append({"text": text, "row": r, "col": c, "rowspan": rs, "colspan": cs,
                         "head": m.group(1).lower() == "th"})
            for dr in range(rs):
                for dc in range(cs):
                    taken[(r + dr, c + dc)] = True
            c += cs
        n_cols = max(n_cols, c)
        out.append(line)
    return out, n_cols


def draw_table(page, rect, html_text, size=7.5, dry=False, min_size=5.5):
    """Draw an HTML table as a ruled grid in rect = (x0, y0, x1, y1); the
    largest size from `size` down to `min_size` that fits. Returns the y
    under the table (or None when it can't fit at all). A table tagged
    <table data-split="0.40"> (two columns as the book prints them) keeps
    that share of the width for its first column."""
    rows, n_cols = parse_table(html_text)
    m = re.match(r'\s*<table\b[^>]*\bdata-split="([\d.]+)"', html_text or "", re.I)
    split = float(m.group(1)) if m else None
    # a word list the book prints in columns (_columns.word_list): no rules
    plain = bool(re.match(r'\s*<table\b[^>]*\bdata-plain=', html_text or "", re.I))
    if not rows or not n_cols:
        return None
    x0, y0, x1, y1 = rect
    W = x1 - x0
    pad = 2.0
    while size >= min_size:
        # column widths: by the longest word / content of single-column cells
        need = [8.0] * n_cols
        floor = [8.0] * n_cols          # the longest word: a column never narrower
        natural = [0.0] * n_cols        # the longest unwrapped line
        for line in rows:
            for c in line:
                if c["colspan"] == 1 and c["text"]:
                    # a heading cell is set in bold: measure it in bold (Bruno's
                    # "Paragraph" ran into "Order number")
                    wd = (lambda t: _font(BOLD).text_length(t, fontsize=size)) if c["head"] \
                        else (lambda t: _w(t, 0, size))
                    words = re.sub(r"</?i>", "", c["text"]).split()
                    longest = max((wd(w) for w in words), default=0)
                    full = wd(re.sub(r"</?i>", "", c["text"]))
                    need[c["col"]] = max(need[c["col"]], longest + 2 * pad, min(full, 140) * 0.6)
                    floor[c["col"]] = max(floor[c["col"]], longest + 2 * pad)
                    natural[c["col"]] = max([natural[c["col"]]] + [
                        wd(re.sub(r"</?i>", "", part)) for part in c["text"].split("\n")])
        if sum(floor) > W and size - 0.5 >= min_size:   # longest words don't fit: smaller type
            size -= 0.5
            continue
        if split and n_cols == 2 and floor[0] <= W * split and floor[1] <= W * (1 - split):
            # a passage the book sets in two columns (_columns): their widths as
            # printed, but a left column of short commands only as wide as its
            # text plus an em -- at the printed split it stood far from the
            # right column, on a sheet wider than the book's page
            left = min(W * split, max(floor[0], natural[0] + 2 * pad + size))
            widths = [left, W - left]
        elif sum(floor) > W:            # not even at the smallest size: squeeze all
            widths = [f_ * W / sum(floor) for f_ in floor]
        else:
            # share out what is left above the floors (Bruno's "Paragraph" was
            # squeezed under its own width and ran into "Order number")
            extra = [n_ - f_ for n_, f_ in zip(need, floor)]
            k = (W - sum(floor)) / sum(extra) if sum(extra) else 0.0
            widths = [f_ + e_ * min(k, 10.0) for f_, e_ in zip(floor, extra)]
            widths = [w * W / sum(widths) for w in widths]
        xs = [x0]
        for w in widths:
            xs.append(xs[-1] + w)
        # row heights from wrapped text
        n_rows = len(rows)
        lh = size * 1.2
        heights = [lh + 2 * pad] * n_rows
        laid = []
        for line in rows:
            for c in line:
                cw = xs[c["col"] + c["colspan"]] - xs[c["col"]] - 2 * pad
                lines = [v for part in c["text"].split("\n") if part.strip()
                         for v in _wrap(_spans(part), max(cw, 4), size)]
                laid.append((c, lines))
                if c["rowspan"] == 1:
                    heights[c["row"]] = max(heights[c["row"]], len(lines) * lh + 2 * pad)
        if sum(heights) <= y1 - y0:
            break
        size -= 0.5
    else:
        return None
    ys = [y0]
    for h in heights:
        ys.append(ys[-1] + h)
    if dry:
        return ys[-1]
    tw = fitz.TextWriter(page.rect)
    for c, lines in laid:
        cx0, cx1 = xs[c["col"]], xs[c["col"] + c["colspan"]]
        cy0, cy1 = ys[c["row"]], ys[min(c["row"] + c["rowspan"], n_rows)]
        if not plain:
            page.draw_rect(fitz.Rect(cx0, cy0, cx1, cy1), width=0.4, color=(0.45, 0.45, 0.45))
        ty = cy0 + pad
        for vl in lines:
            w = sum(_w(t, i, size) for t, i in vl)
            tx = (cx0 + cx1 - w) / 2 if c["head"] else cx0 + pad
            pt = fitz.Point(tx, ty + size)
            for t, ital in vl:
                if t:
                    res = tw.append(pt, t, font=_font((BOLD_ITALIC if ital else BOLD) if c["head"] else ITALIC if ital else ROMAN),
                                    fontsize=size)
                    pt = res[1] if isinstance(res, (tuple, list)) else res
            ty += lh
    tw.write_text(page)
    return ys[-1]


def load_tables(int_dir):
    """intermediate/tables.json (2_translate.translate_tables), or {}."""
    import json
    p = os.path.join(int_dir, "tables.json")
    try:
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    except ValueError:
        return {}


def untranslated_table_crops(boxes, en):
    """The scan crops, (y0, y1, x0, x1) fractions, of a page's tables that
    have no English: the layout detector's table boxes top to bottom, past
    the ones translated (`en`, the page's tables.json English, top to
    bottom) -- Kirchhoffer pdf 75: the scoring table has English, the order
    of bouts the OCR could not read is drawn from the scan."""
    done = sum(1 for t in en or [] if t)
    tb = sorted({tuple(round(v, 3) for v in b[2]) for b in boxes or []
                 if b[0] == "table" and b[1] >= 0.5}, key=lambda b: b[1])
    return [(y0, y1, x0, x1) for x0, y0, x1, y1 in tb[done:]]


def place_tables(text, entry):
    """Put a page's translated tables where its [[TABLE]] markers are, each
    as one layout row ("\x00TABLE<html>"); more tables than markers -> the
    rest follow the last marker. Returns (text, all_placed): a marker with
    no translated table (none yet, or one the OCR read as headings only)
    stays as the marker, for the caller's pointer to the scan. A table
    written as HTML in the English itself (a hand edit, <stem>.edits/ --
    Gomard's four-lines table, scan 159) is drawn as one too."""
    text = re.sub(r"(?m)^[ \t]*(<table\b.*?</table\s*>)[ \t]*$",
                  lambda m: "\x00TABLE" + m.group(1), text or "", flags=re.S | re.I)
    marks = len(re.findall(r"(?m)^[ \t]*\[\[TABLE\]\][ \t]*$", text or ""))
    tables = (entry or {}).get("en") or []
    if not marks or not tables:
        return text, not marks
    groups = [[t] for t in tables[:marks - 1]] + [tables[marks - 1:]]
    it = iter(groups)
    left = [False]

    def sub(m):
        group = next(it, [])
        if not group or None in group:
            left[0] = True
        # a table without a translation keeps its marker, in its place
        rows = [("\x00TABLE" + t) if t else "[[TABLE]]" for t in group]
        rows = [r for k, r in enumerate(rows) if r != "[[TABLE]]" or k == 0 or rows[k - 1] != r]
        return "\n".join(rows) or m.group(0)
    text = re.sub(r"(?m)^[ \t]*\[\[TABLE\]\][ \t]*$", sub, text)
    return text, not left[0]
