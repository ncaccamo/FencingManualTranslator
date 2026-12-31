# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Step 2's term rules, applied to the model's English: footnoted, kept and
always-translated terms, known mistranslations and garbles, the house
italics. The lists here go with the glossary in translation_prompt.txt /
translation_prompt_it.txt. Functions that depend on the book's language
take it as `lang`."""

import re

import _glossary_table

from _tx_case import match_word_case, caps_kept_terms, source_caps_lines, source_case_kept_terms, source_sentence_lines
from _tx_common import _LANG_REF
from _glossary_fr import (
    _ALWAYS_TRANSLATE, _FOOTNOTED_FR, _FOOTNOTED_NOT_BEFORE, _FOOTNOTE_REF_FR, _KEEP_TERMS_FR,
)
from _glossary_it import _FOOTNOTED_IT, _FOOTNOTE_REF_IT, _KEEP_TERMS_IT


def _footnoted(lang: str):
    return _FOOTNOTED_IT if lang == "Italian" else _FOOTNOTED_FR


def _footnote_ref(lang: str):
    return _FOOTNOTE_REF_IT if lang == "Italian" else _FOOTNOTE_REF_FR


# Words the book being translated keeps in its own language through its
# [terms] (overrides file): «barré» = "<i>barré</i>" in Joseph-Renaud, where
# it is the author's named action. The lists here say barré → "bar", and
# enforce_footnoted_terms() turned every <i>barré</i> the model rightly
# wrote back into "bar" with a French note: 16 hand fixes in that book
# (2026-11-12). A book's decision outranks the language's list. Set by
# set_book_terms(), which step 2 calls wherever it takes up a book.
_BOOK_KEPT = set()


def set_book_terms(terms: dict) -> None:
    """Take up a book's [terms]: the keys whose English is the word itself
    (tags and a trailing remark aside) are kept terms of that book."""
    _BOOK_KEPT.clear()
    for key, value in (terms or {}).items():
        rendering = re.split(r"\s+--\s+|\s+\(|;", re.sub(r"<[^>]+>", "", value), maxsplit=1)[0]
        if rendering.strip().lower() == key.strip().lower():
            _BOOK_KEPT.add(key.strip().lower())


def enforce_footnoted_terms(text: str, seen: set, footnote: bool = True, lang: str = "French") -> str:
    """Backstop for footnoted terms. Translate EVERY occurrence the model
    left in French (bare or italicised) to its English rendering, and on
    the FIRST one in a book append "<fn>Fr. <term></fn>". Case of the
    surrounding token is preserved. `<fn>...</fn>` spans already in the
    text (the model's own source refs) are masked so a French term inside
    one is never re-wrapped."""
    if not text:
        return text
    masked = []

    def _mask(m):
        masked.append(m.group(0))
        return f"\x00{len(masked) - 1}\x00"

    text = re.sub(r"<fn>.*?</fn>", _mask, text, flags=re.DOTALL | re.IGNORECASE)

    label = _LANG_REF.get(lang, _LANG_REF["French"])[1]
    for fr, en in _footnoted(lang=lang):
        if fr.lower() in _BOOK_KEPT or _footnote_ref(lang=lang).get(fr, fr).lower() in _BOOK_KEPT:
            continue                                # this book keeps the word (its [terms])
        pat = re.compile(r"(?:<i>\s*)?(?<![\w-])" + re.escape(fr)
                         + r"(?![\w-])" + _FOOTNOTED_NOT_BEFORE.get(fr, "")
                         + r"(?:\s*</i>)?(?!\s*(?:</i>\s*)?\()", re.I)   # not a glossary headword: "<i>Caver</i> (to angle)"
        first = [True]
        note_fr = _footnote_ref(lang=lang).get(fr, fr)

        def _sub(m, en=en, note_fr=note_fr, first=first):
            g = m.group(0)
            r = match_word_case(en, g)
            if footnote and first[0] and note_fr not in seen:
                # mask the tag we add too, so a later footnoted-term pass can't
                # match the French term sitting inside it
                masked.append(f"<fn>{label}: {note_fr}</fn>")
                r += f"\x00{len(masked) - 1}\x00"
                seen.add(note_fr)
            first[0] = False
            return r

        text = pat.sub(_sub, text)

    text = re.sub(r"\x00(\d+)\x00", lambda m: masked[int(m.group(1))], text)
    return text


# French around the word: it is inside a French title or quotation kept as
# written ("L'exercice des armes ou le maniement du fleuret", "Escrime
# pratique", "Histoire de l'escrime" -- Masiello scans 102, 113, 128), not
# an English sentence, which never has "du foil" or "fencing pratique".
_FRENCH_BEFORE = re.compile(r"(?:\b(?:du|de|des|au|aux)\s+|\b[dl][’'])$", re.I)
_FRENCH_AFTER = re.compile(r"^\s+(?:pratique|française|italienne|ancienne|moderne|théorique|"
                           r"simplifiée|militaire|nouvelle|et\s+de|en\s+)", re.I)
# «Société» opening a society's name kept in French (prompt rule 4b: "the
# Société d'Escrime à l'épée de Paris"): "Société d'Encouragement de
# l'Escrime" was turned into "Society d'Encouragement…" here, a half-English
# name in Cloutier, Lamarche, Vauresmont, Spinnewyn, Baudry (user, 2026-12-24).
_SOCIETE_NAME_AFTER = re.compile(r"^\s+(?:d['’]|de\s|du\s|des\s|l['’]|[«“\"])", re.I)
_SOCIETE_NAME_BEFORE = re.compile(r"Soci(?:é|e)t(?:é|e)\s+d['’]Escrime\s+$", re.I)
_SOCIETY_HALF_FRENCH = re.compile(r"\b(society)(?=\s+(?:d['’]\w|de\s+l['’]|du\s|des\s|l['’]\s*[«“\"]))",
                                  re.I)


def apply_always_translate(text: str) -> str:
    if not text:
        return text
    for pat, repl in _ALWAYS_TRANSLATE:
        def _sub(m, r=repl):
            g = m.group(0)
            if _FRENCH_BEFORE.search(m.string[max(0, m.start() - 8):m.start()]) \
                    or _FRENCH_AFTER.match(m.string[m.end():m.end() + 24]):
                return g
            if g[:4].lower() == "soci" and _SOCIETE_NAME_AFTER.match(m.string[m.end():m.end() + 8]):
                return g
            # "… d'Escrime à l'épée" inside the same name
            if _SOCIETE_NAME_BEFORE.search(m.string[max(0, m.start() - 40):m.start()]):
                return g
            # a glossary headword kept in French (prompt rule 7b): "<i>Escrime</i> (fencing)"
            if m.string[max(0, m.start() - 3):m.start()] == "<i>" \
                    and re.match(r"\s*</i>\s*\(", m.string[m.end():m.end() + 8]):
                return g
            return match_word_case(r, g)
        text = re.sub(r"\b" + pat + r"\b", _sub, text, flags=re.IGNORECASE)
    return _phrase_repairs(_LOW_HIGH.sub(_low_high, text))


# «quarta bassa», «prima alta»: the line name is kept, the adjective is English
# and stands before it -> "low <i>quarta</i>" (prompt rule 2). The model left the
# Italian order and word on many pages (Masiello, Blengini, Bruno). Not inside
# Italian that is quoted ("di quarta bassa").
_LINE_IT = r"(?P<n{0}>prima|seconda|terza|quarta|quinta|sesta|settima|ottava)"
_LOW_HIGH = re.compile(
    r"(?<!\bdi )(?<!\bla )(?<!\be )(?<!\bo )(?:"
    + r"<i>" + _LINE_IT.format(1) + r"</i>\s+(?P<a1>bassa|alta)\b"
    + r"|(?P<i2><i>)?" + _LINE_IT.format(2) + r"\s+(?P<a2>bassa|alta)\b(?P<e2></i>)?"
    + r"|\b(?P<a3>bassa|alta)\s+<i>" + _LINE_IT.format(3) + r"</i>)", re.I)


def _low_high(m) -> str:
    if (m.group("i2") is None) != (m.group("e2") is None):
        return m.group(0)                       # italics that run on: not this phrase alone
    name = m.group("n1") or m.group("n2") or m.group("n3")
    adj = "low" if (m.group("a1") or m.group("a2") or m.group("a3")).lower() == "bassa" else "high"
    if name.isupper():
        adj = adj.upper()
    elif name[0].isupper() and re.search(r"(?:^|\n|[.!?—–]\s)\s*$", m.string[:m.start()]):
        adj, name = adj.capitalize(), name.lower()
    plain = m.group("n2") and not m.group("i2")
    return f"{adj} {name}" if plain else f"{adj} <i>{name}</i>"


# Free-standing repairs for known phrasings of the old 7B model that _ALWAYS_TRANSLATE's
# \b-anchored substitution can't reach (e.g. a phrase split by an <i> tag).
def _phrase_repairs(text: str) -> str:
    if not text:
        return text
    # the model's own half-English society name: "the Society d'Encouragement
    # de l'Escrime" -> "the Société d'Encouragement de l'Escrime" (rule 4b)
    text = _SOCIETY_HALF_FRENCH.sub(lambda m: match_word_case("Société", m.group(1)), text)
    # "épée fencing with the foil/fleuret" (épée possibly tagged) -> foil fencing
    text = re.sub(r"(?:<i>)?épée(?:</i>)?\s+fencing with the (?:foil|fleuret)",
                  "foil fencing", text, flags=re.IGNORECASE)
    # "Nᵉ temps" -> "Nth tempo"  (leaves "coup de temps", "temps d'arrêt" alone)
    text = re.sub(
        r"\b(\d{1,2}(?:er|re|nd|e|ème)?\.?)\s+temps\b",
        lambda m: m.group(1) + (" TEMPO" if m.group(0).isupper() else " tempo"),
        text, flags=re.IGNORECASE)
    # model already wrote "against-disengage..." for "contre-dégage..."
    text = re.sub(r"\b([Aa])gainst-(?=(?:dis)?engag|dégag)",
                  lambda m: ("C" if m.group(1).isupper() else "c") + "ounter-", text)
    # "glacé fabric" / "neither varnished nor glacé" -> glazed
    text = re.sub(r"\bglac[ée]s?\b",
                  lambda m: "Glazed" if m.group(0)[:1].isupper() else "glazed", text)
    # a title-page byline: French "PAR X ET Y" -> "By X and Y", not
    # "Translated by ..." (the model reads "par" as the translation credit).
    text = re.sub(
        r"(?m)^([ \t]*)Translated by(?=[ \t]+[\"“'’A-ZÀ-Þ][^\n]{0,60}$)",
        r"\1By", text)
    return text


# Maestro is kept every time in an Italian book (reviewer, 2026-10-11), in the
# book's case (2026-10-18: "il maestro" -> <i>maestro</i>, "Maestro Parise"): the
# lesson's master, a named one (Maestro Parise) and masters in general. The
# literal prompt had the model write "master" in prose (Masiello scan 434,
# 74 -> 56 kept). Each "master(s)" outside <i>...</i> becomes <i>Maestro</i> /
# <i>Maestri</i>, no more of them than the page's source has maestro/maestri
# (a "master" can render padrone); the verb ("to master") is left alone.
_MAESTRO_SRC = re.compile(r"(?<!\w)maestr[oi](?!\w)", re.I)
_MASTER_EN = re.compile(r"(?<![\w-])(?<!to )(master)(s?)(?![\w-])", re.I)


# rapière → "riposte": the model reads the weapon as the fencing term even
# with a glossary line (Prévost-Jollivet scans 21, 248; LaMarche 289 twice).
# The source's riposte / rapière words are paired in order with the English's
# riposte / rapier words; only when the counts match does a "riposte" standing
# where the source has rapière become "rapier". Otherwise nothing changes.
_RIPOSTE_OR_RAPIER_SRC = re.compile(r"\b(?:ripost\w*|rapi[eè]res?)\b", re.I)
_RIPOSTE_OR_RAPIER_EN = re.compile(r"(?:<i>)?\b(ripost(?:e|es|ed|ing)|rapiers?)\b(?:</i>)?", re.I)


def restore_rapier(text: str, src: str) -> str:
    if not text or not src or not re.search(r"rapi[eè]re", src, re.I):
        return text
    src_words = _RIPOSTE_OR_RAPIER_SRC.findall(src)
    out = list(_RIPOSTE_OR_RAPIER_EN.finditer(text))
    if len(src_words) != len(out):
        return text
    for sw, m in reversed(list(zip(src_words, out))):
        if sw.lower().startswith("rapi") and m.group(1).lower().startswith("ripost"):
            word = "rapiers" if m.group(1).lower().endswith("s") else "rapier"
            word = word.capitalize() if m.group(1)[:1].isupper() else word
            text = text[:m.start()] + word + text[m.end():]
    return text


# épée meaning the blade in set phrases (prompt rule 3): the model kept "the
# épée" on six Prévost-Jollivet pages and many Gomard ones after the rule
# said otherwise, headings included ("ATTACKS WITH THE ÉPÉE"). Only where the
# French page has the phrase.
_E = r"(?:the\s+)?(?:<i>\s*)?[ée]p[ée]es?(?:\s*</i>)?"
_BLADE_PHRASES = [
    (r"\battaques?\s+à\s+l['’]\s*épée", r"\b(attacks?)\s+(?:with|on|to|against)\s+" + _E + r"(?!\w)", r"\1 on the blade"),
    (r"\babsences?\s+d['’]\s*épée", r"\b(absences?)\s+of\s+" + _E + r"(?!\w)", r"\1 of blade"),
    (r"\bdonne\w*\s+(?:l['’]|de\s+l['’])\s*épée", r"\b(giv(?:e|es|en|ing)|gave)\s+(?:the\s+)?(?:<i>\s*)?[ée]p[ée]e(?:\s*</i>)?(?!\w)(?!(?:\s*</i>)?\s+or\s+the\s+blade)", r"\1 the blade"),
    (r"\b(?:joindre|joint|joignez|engager|engagez|engage)\s+l['’]\s*épée", r"\b(join\w*|engag\w*)\s+(?:the\s+)?(?:<i>\s*)?[ée]p[ée]e(?:\s*</i>)?(?!\w)", r"\1 the blade"),
]


def restore_blade_phrases(text: str, src: str, lang: str = "French") -> str:
    if not text or not src or lang == "Italian":
        return text
    for fr, en, repl in _BLADE_PHRASES:
        if re.search(fr, src, re.I):
            def sub(m, repl=repl):
                out = m.expand(repl)
                return out.upper() if re.sub(r"</?i>", "", m.group(0)).isupper() else out
            text = re.sub(en, sub, text, flags=re.I)
    return text


# "reprise d'attaque" written as "re-attack" despite prompt rule 0
# (Kirchhoffer scan 23, Joseph-Renaud scans 158, 226; 2026-10-12): back to
# the kept term, never more times than the source has the phrase. Italian
# books are untouched -- their source has no "reprise d'attaque".
_REPRISE_SRC = re.compile(r"\breprises?\s+d['’]\s*attaques?\b", re.I)
_REATTACK_EN = re.compile(r"(?:<i>\s*)?\b(re-attack)(s?)\b(?![-\w])(?:\s*</i>)?", re.I)


def restore_reprise(text: str, src: str) -> str:
    budget = [len(_REPRISE_SRC.findall(src or ""))]
    if not text or not budget[0]:
        return text

    def sub(m):
        if budget[0] <= 0:
            return m.group(0)
        budget[0] -= 1
        word = "reprises" if m.group(2) else "reprise"
        if m.group(1).isupper():
            return f"<i>{word.upper()}</i> OF ATTACK"
        word = word.capitalize() if m.group(1)[:1].isupper() else word
        return f"<i>{word}</i> of attack"
    return _REATTACK_EN.sub(sub, text)


# Italian «colpo diritto / dritto / diretto» is the straight thrust (rule 3);
# the model keeps its "colpo → hit" habit and writes "straight hit" even with
# the spelling in the rule (Marchionni 1847: 120 of 142, 2026-10-14). As many
# as the source has, Italian books only.
_STRAIGHT_SRC = re.compile(r"(?i)\bcolp[oi]\s+(?:di?ritt[oi]|dritt[oi]|dirett[oi])\b")
_STRAIGHT_EN = re.compile(r"\b(straight|Straight|STRAIGHT)\s+(hit|attack|HIT|ATTACK)(s|S)?\b")


def restore_straight_thrust(text: str, src: str, lang: str = "French") -> str:
    if lang != "Italian":
        return text
    budget = [len(_STRAIGHT_SRC.findall(src or ""))]
    if not text or not budget[0]:
        return text

    def sub(m):
        if budget[0] <= 0:
            return m.group(0)
        budget[0] -= 1
        word = "THRUST" if m.group(2).isupper() else "thrust"
        return f"{m.group(1)} {word}{m.group(3) or ''}"
    return _STRAIGHT_EN.sub(sub, text)


def enforce_maestro(text: str, src: str, lang: str = "French") -> str:
    if lang != "Italian" or not text:
        return text
    budget = [len(_MAESTRO_SRC.findall(src or ""))]
    if not budget[0]:
        return text

    def sub(m):
        if budget[0] <= 0:
            return m.group(0)
        budget[0] -= 1
        word = "Maestri" if m.group(2) else "Maestro"
        if m.group(1).isupper():
            word = word.upper()
        return f"<i>{word}</i>"

    out = []
    for part in re.split(r"(<i>.*?</i>)", text, flags=re.S | re.I):
        if not part.lower().startswith("<i>"):
            part = _MASTER_EN.sub(sub, part)
        else:
            budget[0] -= len(re.findall(r"maestr[oi]", part, re.I))
        out.append(part)
    # in the book's case (reviewer, 2026-10-18): "il maestro" -> <i>maestro</i>
    return source_case_kept_terms("".join(out), src)


def _keep_terms(lang: str):
    return _KEEP_TERMS_IT if lang == "Italian" else _KEEP_TERMS_FR


# A source-language token the old 7B model reliably garbles. rassemblant is now a
# footnoted (translated) term, so snap the garble back to the BARE French
# word -- enforce_footnoted_terms() then translates it and adds the note.
_MANGLE_PRONE = [(r"rassembl", "rassemblant")]


def repair_mangled_terms(dst: str, src: str) -> str:
    """When the SOURCE has a term the old 7B model is known to mangle and the output
    has lost it, swap the first quoted non-English token back to the term."""
    if not dst or not src:
        return dst
    for needle, term in _MANGLE_PRONE:
        if re.search(needle, src, re.I) and not re.search(needle, dst, re.I):
            dst = re.sub(
                r'([«"“(])\s*[A-Za-zÀ-ÿ]{5,}\s*([»"”)])',
                lambda m: f'{m.group(1)}{term}{m.group(2)}', dst, count=1)
    return dst


def fix_known_garbles(text: str, src: str = "") -> str:
    """Deterministic repairs for REPEATABLE model mistakes -- ones that
    survive the 3-sample majority vote because the model makes them the
    same way every time (Gomard, batch-2 pass 8):
      * "THUST" for "thrust" -- in headers AND body, 13 lines + 4 headers.
        Also "SIMPLE THROUGHS" (pdf 174 retranslation). Neither is an
        English word, so safe to fix anywhere.
      * "THRUST/HIT" -- the prompt glossary's old "botte -> thrust/hit"
        copied verbatim. botte -> thrust (coup -> attack: Gomard pdf 158
        defines the coup as the whole action, the botte as its finish).
      * "plank(s)" for planche(s) -- the carpentry sense; in these books a
        planche is always an illustration plate. Only when the source
        actually has "planche", so a genuine plank elsewhere survives."""
    if not text:
        return text

    def _case(m, word):
        g = m.group(0)
        plural = g.lower().endswith("s")
        w = word + ("s" if plural else "")
        return match_word_case(w, g)
    text = re.sub(r"\bthusts?\b", lambda m: _case(m, "thrust"), text, flags=re.I)
    text = re.sub(r"\bthroughs\b", lambda m: _case(m, "thrust"), text, flags=re.I)
    # "RIPONSES" for riposte(s) -- an Italian heading "DELLE RISPOSTE"
    # (Masiello 1902, sample 2026-09-30), already italicised. Not a word in
    # any of the languages here, so safe to fix anywhere.
    text = re.sub(r"\briponses?\b", lambda m: _case(m, "riposte"), text, flags=re.I)
    # "Parrhes" for parades (Kirchhoffer scans 22, 105 -- three times, the
    # same way). Not a word in any of the languages here.
    text = re.sub(r"\bparrhes\b", lambda m: "PARRIES" if m.group(0).isupper()
                  else "Parries" if m.group(0)[0].isupper() else "parries", text, flags=re.I)
    # "the du tac-au-tac riposte": the French article left in front. Only
    # after an English article -- French kept in a translation ("je ne
    # parle pas du tac au tac", LaMarche scan 128) must stay as it is
    text = re.sub(r"\b(the|a|an)\s+du\s+((?:<i>)?tac[- ]au[- ]tac)", r"\1 \2", text, flags=re.I)
    # a French book title with its *escrime* turned into English by the
    # glossary: "Traité d'Fencing pratique" (Joseph-Renaud scan 35),
    # "Bibliographie de l'Fencing" (Barbasetti). English never writes
    # "d'Fencing" / "l'Fencing", so it is always such a title -- or French
    # quoted as it stands, lower case: "Histoire de l'fencing" (Masiello
    # scan 133), "dans l'fencing" (Barbasetti scan 36).
    text = re.sub(r"(\b[dlDL][’'])(fencing|Fencing|FENCING)\b",
                  lambda m: m.group(1) + {"fencing": "escrime", "Fencing": "Escrime",
                                          "FENCING": "ESCRIME"}[m.group(2)], text)
    # "RIPOSTES AT THE <i>TAC-AU-TAC</i>." (Gomard scans 242, 246): the
    # idiom read as a place. Only "at the" -- "of the" can be a real noun
    # use ("the speed of the tac-au-tac")
    text = re.sub(r"\bat\s+the\s+((?:<i>)?tac[- ]au[- ]tac)", r"\1", text, flags=re.I)
    text = re.sub(r"\bripposte(s?)\b", lambda m: _case(m, "riposte") + m.group(1).lower()
                  if not m.group(0).isupper() else "RIPOSTE" + m.group(1).upper(), text, flags=re.I)
    # A capitals line with one word the model split while spelling it
    # ("RIPostes AFTER THE PARRIES", Gomard scan 239): the model reads an
    # all-caps word as fragments and can reassemble it in mixed case.
    # Restore capitals when the rest of the line is capitals.
    def _caps_line(line):
        plain = re.sub(r"</?i>", "", line)
        words = re.findall(r"[^\W\d_]+", plain)
        # "RIPostes" (scan 239) and "RIPostES" (scan 244)
        odd = [w for w in words if re.fullmatch(r"[A-Z]{2,}[a-z]+[A-Z]*", w)]
        rest = [w for w in words if w not in odd and len(w) > 1]
        if odd and rest and all(w.isupper() for w in rest):
            for w in odd:
                line = re.sub(r"\b" + w + r"\b", w.upper(), line)
        return line
    text = "\n".join(_caps_line(l) for l in text.split("\n"))
    text = re.sub(r"\bthrusts?\s*/\s*hits?\b",
                  lambda m: _case(re.search(r"thrusts?", m.group(0), re.I), "thrust"),
                  text, flags=re.I)
    if src and re.search(r"\bplanches?\b", src, re.I):
        text = re.sub(r"\bplanks?\b", lambda m: _case(m, "plate"), text, flags=re.I)
    # a plate's label and its caption on one line: "Plate V. — Blow
    # delivered …" (operator preference, Gomard review 2026-09-28)
    text = re.sub(r"\A(\s*)((?:<i>)?(?:PLATE|Plate|PLANCHE|Planche)\s+[IVXLC]+[a-z]*\.?(?:</i>)?)[ \t]*\n\s*\n?(?=\S)(?![\s\S]*\n\s*\n[\s\S]*\n\s*\n)",
                  lambda m: m.group(1) + m.group(2).rstrip() + " — ", text, count=1)
    # ",," -- a print mark beside a comma read as a second one (Prévost scan 157)
    text = re.sub(r",\s*,(?!,)", ",", text)
    # a name's particle translated: "Mr. A. OF LA FORGE" -> "A. DE LA FORGE"
    # (Jacob), "Count F. of L'Angle-Beaumanoir" (Spinnewyn) -- after an initial
    text = re.sub(r"\b([A-Z]\.\s+)(of|OF|Of)(\s+(?:La|LA|Le|LE|L['’]))",
                  lambda m: m.group(1) + ("DE" if m.group(2) == "OF" else "de") + m.group(3), text)
    # a lesson's step label printed "I. TEMPO" stays "I. TEMPO", never
    # "I. TIME" (Barbasetti, 38 of 86; reviewer, 2026-10-18)
    if src and re.search(r"(?im)^\s*[IVX]+\.?\s+TEMPO\b", src):
        text = re.sub(r"(?m)^(\s*[IVX]+\.?\s+)(TIME|Time)\b",
                      lambda m: m.group(1) + ("TEMPO" if m.group(2).isupper() else "Tempo"), text)
    text = source_caps_lines(source_case_kept_terms(text, src), src)
    text = source_sentence_lines(text, src)
    return caps_kept_terms(text, src)


# A French book's line names are stored plain and drawn italic: the PDF
# italicises every one (_render.line_name_italics, reviewer 2026-10-11,
# confirmed 2026-10-31), and the model italicised only ~5%. One stored form
# means a [[fix]] matches whichever way the model wrote them.
_ITALIC_LINE_NAME = re.compile(
    r"<i>((?:prime|seconde|tierce|quarte|quinte|sixte|septime|octave)s?)</i>", re.I)


def plain_line_names(text: str) -> str:
    return _ITALIC_LINE_NAME.sub(r"\1", text) if text else text


# riposte / remise in every form -- the plural, and the English verb made
# from the kept noun ("he ripostes", "has remised") -- italic like the noun
# (reviewer, 2026-10-31: one word, one look; JR and Kirchhoffer had both).
_BARE_KEPT_FORM = re.compile(r"(?<![\w>])(?:riposte[sd]?|riposting|remise[sd]?|remising)(?![\w<])", re.I)


def english_quotes(text: str) -> str:
    """«guillemets» -> “English quotes” (house rule; the prompt asks for it
    but the model left ~290 pairs in 22 books, 2026-11-09). A pair opened
    mid-paragraph and closed in the same paragraph is converted. Left as
    printed: a paragraph in the per-line style (two or more of its lines
    open with «, as old books mark a running quotation), a lone » (a
    ditto mark in a table), an empty «» at a line break, and, after more
    than six words, a » followed by a small letter with no stop before it
    -- a mark that the quotation runs on ("its infancy and » its manhood",
    Marchionni pdf 27), not the close of a quoted term ("the « grip » of")."""
    if not text or "«" not in text:
        return text
    out = []
    for para in re.split(r"(\n\s*\n)", text):
        lines = para.lstrip("\n").split("\n")
        if sum(1 for line in lines if line.lstrip().startswith("«")) >= 2 \
                or any(line.lstrip().startswith("«") for line in lines[1:]):
            out.append(para)
            continue

        def conv(m, para=para):
            inner = m.group(1)
            if not inner.strip():
                return m.group(0)
            if re.match(r"\s+[a-zà-ÿ]", para[m.end():m.end() + 3]) and len(inner.split()) > 6 \
                    and not re.search(r"[.,;:!?…]$", inner.rstrip()):
                return m.group(0)
            return "\u201c" + inner + "\u201d"
        out.append(re.sub(r"«\s*([^«»\n]*?(?:\n(?!\s*«)[^«»\n]*?)*?)\s*»", conv, para))
    return "".join(out)


def house_italics(text: str, french: bool = True, quotes: bool = True) -> str:
    """The house rules applied to finished text: line names stored plain
    (French books; drawn italic), riposte / remise italic in every form,
    and English quotation marks (english_quotes). quotes=False for a
    [[fix]]'s text: a fragment can't tell a per-line quotation from a
    mid-line one, so a fix keeps its marks and apply_fixes tries both."""
    if not text:
        return text
    if french:
        text = plain_line_names(text)
    text = _BARE_KEPT_FORM.sub(lambda m: f"<i>{m.group(0)}</i>", text)
    return english_quotes(text) if quotes else text


_KEPT_ENTRIES = {}


def kept_term_in_source(term: str, src: str, lang: str = "French") -> bool:
    """Is the kept term `term` (its English form) the author's own word on
    this page -- does the source have one of its forms (the term table's
    `source`, matched loosely: accents optional, so an unaccented heading
    still counts)? With no source text, or a term the table does not know,
    yes (the old behaviour). The italics of a kept term say "the author's
    word"; where the English uses the word for something the source says
    otherwise (Girard's «coup repris» rendered "reprise", 2026-11-22), it
    is the translator's English and stays roman."""
    if not src:
        return True
    if lang not in _KEPT_ENTRIES:
        m = {}
        try:
            for t in _glossary_table.load(lang):
                if t.get("kind") == "keep":
                    for e in t.get("enforce") or []:
                        m.setdefault(e[0].lower(), []).append(t)
        except (KeyError, ValueError, OSError):
            pass
        _KEPT_ENTRIES[lang] = m
    entries = _KEPT_ENTRIES[lang].get(term.lower())
    if not entries:
        return True
    text = _glossary_table.running_text(src)
    normed = _glossary_table.norm(text)
    return any(_glossary_table.on_page(t, text, normed)
               or (t.get("_italic_re") is not None and t["_italic_re"].search(normed)) for t in entries)


def enforce_kept_terms(text: str, src: str = "", lang: str = "French") -> str:
    """Make sure a kept term is present and italicised: repair a
    known mistranslation, then wrap any bare occurrence in <i>...</i>
    (skipping what is already inside a tag), matching the case of
    whatever prompted the wrap. Only for a term the source has
    (kept_term_in_source): otherwise the word is the translator's English."""
    if not text:
        return text
    text = repair_mangled_terms(text, src)
    text = fix_known_garbles(text, src)
    for term, wrongs in _keep_terms(lang=lang):
        if not kept_term_in_source(term, src, lang):
            # the translator's English, not the author's word: no italics,
            # the model's own included (riposte / remise: house_italics below)
            text = re.sub(r"<i>(" + term.replace(" ", r"\s+") + r"s?)</i>", r"\1", text, flags=re.IGNORECASE)
            continue
        for w in wrongs:
            def _sub_term(m, term=term):
                # preserve plurality of the garbled match ("RAPISES" ->
                # "ripostes", not the always-singular "riposte")
                g = m.group(0)
                plural = (g.rstrip().lower().endswith("s") and not term.endswith("s")
                          and not term.split()[0].endswith("s"))   # "pointes d'arrêt" is already plural
                disp = term + ("s" if plural else "")
                return f"<i>{match_word_case(disp, g)}</i>"
            text = re.sub(r"(?<!<i>)\b" + w + r"\b(?!</i>)",
                          _sub_term, text, flags=re.IGNORECASE)
        # wrap a bare occurrence not already tagged
        text = re.sub(
            r"(?<![\w>])" + term.replace(" ", r"\s+") + r"(?![\w<])",
            lambda m: f"<i>{match_word_case(term, m.group(0))}</i>",
            text, flags=re.IGNORECASE)
        # collapse any accidental double-wrap, keeping whichever case is
        # already inside it rather than reinserting the lower-cased term
        text = re.sub(
            rf"<i>\s*<i>({re.escape(term)})</i>\s*</i>",
            lambda m: f"<i>{m.group(1)}</i>", text, flags=re.IGNORECASE)
    return house_italics(text, lang != "Italian")


_PARRY_WRONG = {
    "first": "prime", "second": "seconde", "third": "tierce", "fourth": "quarte",
    "fifth": "quinte", "sixth": "sixte", "seventh": "septime", "eighth": "octave",
    # the name cut short in a capitals caption ("PARRY OF QUINT.", Kirchhoffer
    # scan 31, on two separate translations)
    "quint": "quinte",
}


def fix_parry_names(en: str, src: str) -> str:
    """Numbered parries (prime..octave) are kept terms -- kept, not
    translated. When the source names one and the model turned it into an
    English ordinal, snap it back."""
    if not en or not re.search(
            r"parade\s+d|de\s+(?:prime|seconde|tierce|quarte|quinte|sixte|septime|octave)",
            src, re.I):
        return en
    for wrong, right in _PARRY_WRONG.items():
        en = re.sub(r"\b(of\s+|parry\s+of\s+)(" + wrong + r")\b",
                    lambda m, r=right: m.group(1) + (r.upper() if m.group(2).isupper() else r),
                    en, flags=re.I)
    return en
