# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""American spelling in the PDFs (owner, 2026-12-25: "I want American
English").

The translation model mixes British and American spelling: on 2026-12-25
about 300 British forms (honour, vigour, theatre, practised, defence, valour,
sabre, centre, skilful ...) stood in 22 books beside "saber", "favor",
"skillful". The prompts now ask for American spelling, and this list
converts the rest where the PDFs are drawn, like the curly apostrophes
(_render.curly_apostrophes): translation.txt and the [[fix]] texts keep what
they have, so every existing fix still matches.

A fixed word list, never a pattern: "-ise" -> "-ize" would break exercise,
surprise, treatise, remise, reprise, advise, compromise. Each entry's forms
are listed in full. Left alone:
  - text in <i>…</i> (kept French / Italian terms: «sabre», «centre» are
    French words too) and inside HTML tags;
  - text in [square brackets] (a title as printed, rule 0) and in «guillemets»
    (a word quoted in the source language in a note: up to six words. A
    longer «quotation» is the book's own, in English: Grisier pdf 146);
  - "Grey" with a capital (a family name); lower-case grey -> gray;
  - the society «Le Sabre», a French title «Theatre d'honneur», "lustres"
    (five-year periods).
A capitalised or all-capitals word keeps its case: Honour -> Honor,
HONOUR -> HONOR.
"""
import re

# British form -> American form (lower case; the case of the text is kept)
_PAIRS = {}


def _add(british: str, american: str, endings=("",)) -> None:
    for e in endings:
        _PAIRS[british + e] = american + e


# -our -> -or
for _w in ("honour", "dishonour", "vigour", "valour", "colour", "favour", "armour",
           "labour", "humour", "splendour", "ardour", "rumour", "neighbour", "endeavour",
           "behaviour", "rigour", "clamour", "candour", "odour", "parlour", "harbour",
           "savour", "tumour", "vapour", "demeanour", "fervour", "saviour"):
    _add(_w, _w[:-2] + "r", ("", "s", "ed", "ing", "able", "ably", "ful", "less", "er", "ers"))
_add("favourite", "favorite", ("", "s"))
_add("neighbourhood", "neighborhood", ("", "s"))
_add("honourably", "honorably")

# -tre -> -ter
for _w in ("centre", "theatre", "amphitheatre", "metre", "centimetre", "millimetre",
           "kilometre", "sceptre", "lustre", "philtre", "fibre", "calibre", "sombre",
           "spectre", "meagre", "mitre", "sabre"):
    _add(_w, _w[:-2] + "er", ("", "s"))
_add("centred", "centered")
_add("sabred", "sabered")

# -ence -> -ense
for _b, _a in (("defence", "defense"), ("offence", "offense"), ("pretence", "pretense"),
               ("licence", "license")):
    _add(_b, _a, ("", "s"))
_add("defenceless", "defenseless")

# -ise / -yse -> -ize / -yze (only these verbs)
for _w in ("recognis", "realis", "organis", "characteris", "criticis", "sympathis",
           "civilis", "revolutionis", "galvanis", "subtilis", "apologis", "emphasis",
           "utilis", "authoris", "memoris", "symbolis", "summaris", "familiaris",
           "neutralis", "immobilis", "harmonis", "specialis", "generalis", "idealis",
           "theoris", "methodis", "systematis", "regularis", "popularis", "moralis",
           "scandalis", "tyrannis", "agonis", "antagonis", "baptis", "categoris",
           "dramatis", "equalis", "formalis", "immortalis", "italicis", "legalis",
           "minimis", "modernis", "naturalis", "patronis", "personalis", "publicis",
           "stabilis", "standardis", "terroris", "vocalis", "visualis", "catechis",
           "jeopardis", "colonis", "fraternis"):
    _add(_w, _w[:-1] + "z", ("e", "ed", "es", "ing", "er", "ers"))
for _w in ("civilis", "organis", "realis", "characteris", "generalis", "specialis",
           "systematis", "naturalis", "modernis", "stabilis", "neutralis", "formalis",
           "harmonis", "immobilis", "colonis", "legalis", "popularis", "moralis"):
    _add(_w + "ation", _w[:-1] + "zation", ("", "s"))
for _w in ("analys", "paralys"):
    _add(_w, _w[:-1] + "z", ("e", "ed", "es", "ing"))
# "emphasise" -> but the noun "emphasis" is the same in both: only the verb forms
for _k in ("emphasis", "emphasiz"):
    _PAIRS.pop(_k, None)

# doubled l -> single l
for _b, _a in (("travell", "travel"), ("cancell", "cancel"), ("modell", "model"),
               ("levell", "level"), ("quarrell", "quarrel"), ("cudgell", "cudgel"),
               ("duell", "duel"), ("equall", "equal"), ("signall", "signal"),
               ("labell", "label"), ("channell", "channel"), ("counsell", "counsel"),
               ("marshall", "marshal"), ("rivall", "rival"), ("totall", "total"),
               ("fuell", "fuel"), ("dishevell", "dishevel"), ("revell", "revel"),
               ("shovell", "shovel"), ("tunnell", "tunnel"), ("worshipp", "worship"),
               ("kidnapp", "kidnap")):
    _add(_b, _a, ("ed", "ing", "er", "ers"))
_add("unrivalled", "unrivaled")
_add("duellist", "duelist", ("", "s"))
_add("councillor", "councilor", ("", "s"))
_add("counsellor", "counselor", ("", "s"))
_add("marvellous", "marvelous", ("", "ly"))
_add("jewellery", "jewelry")
_PAIRS.pop("marshaller", None)
_PAIRS.pop("marshallers", None)
_PAIRS.pop("totaller", None)
_PAIRS.pop("totallers", None)

# -ful / -l / -lment
for _b, _a in (("skilful", "skillful"), ("unskilful", "unskillful"), ("wilful", "willful")):
    _add(_b, _a, ("", "ly", "ness"))
for _b, _a in (("fulfil", "fulfill"), ("instil", "instill"), ("enrol", "enroll"),
               ("distil", "distill")):
    _add(_b, _a, ("", "s"))
for _b, _a in (("fulfilment", "fulfillment"), ("instalment", "installment"),
               ("enrolment", "enrollment")):
    _add(_b, _a, ("", "s"))

# practise (verb) -> practice
_add("practis", "practic", ("e", "ed", "es", "ing"))
_add("unpractised", "unpracticed")

# others
_add("manoeuvre", "maneuver", ("", "s"))
_add("manoeuvred", "maneuvered")
_add("manoeuvring", "maneuvering")
_add("manoeuvrable", "maneuverable")
_add("judgement", "judgment", ("", "s"))
_add("sceptic", "skeptic", ("", "s", "al", "ally", "ism"))
_add("mould", "mold", ("", "s", "ed", "ing"))
_add("plough", "plow", ("", "s", "ed", "ing"))
_add("programme", "program", ("", "s"))
_add("grey", "gray", ("", "s", "er", "est", "ish", "ness"))
_add("aeroplane", "airplane", ("", "s"))
_add("moustache", "mustache", ("", "s"))
_add("pyjamas", "pajamas")
_add("cheque", "check", ("", "s"))
_add("gaol", "jail", ("", "s", "er", "ers"))
_add("storey", "story")
_add("storeys", "stories")
_add("armoury", "armory")
_add("armouries", "armories")
_add("ploughshare", "plowshare", ("", "s"))
_add("moulder", "molder", ("", "s"))
_add("draughtsman", "draftsman")
_add("draughtsmen", "draftsmen")
_add("tyre", "tire", ("", "s"))
_add("aluminium", "aluminum")
_add("ageing", "aging")
_add("woollen", "woolen", ("", "s"))
_add("towards", "toward")
_PAIRS.pop("towards", None)          # both are American usage: left as written

_PAIRS.pop("lustres", None)          # "five lustres" (lustrum, five years): left as written
AMERICAN = dict(_PAIRS)
_WORD = re.compile(r"\b(" + "|".join(sorted(map(re.escape, AMERICAN), key=len, reverse=True))
                   + r")\b", re.I)
# kept as written: tags, italics, [titles as printed], «source words»
# and French left in the English: the society «Le Sabre» (rule 4b: a society's
# name as printed; Vauresmont, Kirchhoffer), a French title such as
# Colombière's «Theatre d'honneur» (Marchionni)
_PROTECT = re.compile(r"<i>.*?</i>|<[^>]*>|\[[^\]\n]*\]|«[^»\n]*»|\bLe\s+Sabre\b|\bTh[eé]atre\s+d[’']",
                      re.S | re.I)


def _case(word: str, new: str) -> str:
    if word.isupper() and len(word) > 1:
        return new.upper()
    if word[0].isupper():
        return new[0].upper() + new[1:]
    return new


def _convert(chunk: str) -> str:
    def one(m):
        w = m.group(1)
        if w[:4].lower() == "grey" and w[0].isupper() and not w.isupper():
            return w                                 # Grey: a family name
        return _case(w, AMERICAN[w.lower()])
    return _WORD.sub(one, chunk)


def american_spelling(text):
    """British spellings in drawn text -> American, outside the protected
    spans (italics, tags, [titles], «quotes»)."""
    if not text or not _WORD.search(text):
        return text
    out, at = [], 0
    for m in _PROTECT.finditer(text):
        if m.group(0)[0] == "«" and len(m.group(0).strip("«» ").split()) > 6:
            continue                    # a quotation in English, not a source word
        out.append(_convert(text[at:m.start()]))
        out.append(m.group(0))
        at = m.end()
    out.append(_convert(text[at:]))
    return "".join(out)
