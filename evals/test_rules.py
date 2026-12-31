# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""Frozen regression cases for the pipeline's deterministic helpers.

Every entry here is a bug that was found by manual review and fixed. If a
later prompt/rule/regex change breaks one, that is the cheap early warning
before you spend an evening re-reading a book.

Runs with or without pytest:
    pytest evals/test_rules.py -q      # if pytest is installed
    python3 evals/test_rules.py        # plain, no deps
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _rules import PIPELINE as _PIPELINE
from _rules import match_dash_caps, apply_read_heads, match_case
from _rules import (
    apply_always_translate, match_case, enforce_kept_terms, plain_line_names, house_italics,
    enforce_footnoted_terms, pull_footnotes, fix_subheading_spacing, is_toc_page,
    repair_mangled_terms, contains_too_much_non_english,
    match_boundary_punctuation, deshout, _phrase_repairs,
    parse_figures_block, reconcile_page_numbers, _fold_caption_only_body,
    strip_leaked_headmatter, strip_fieldless_folio, tail_catchwords, dehyphenate_across_pages,
    leaked_top_header, is_plate_leaf,
    extract_source_footnotes,
    _clean_caption, _capitalize_definition_entries, fix_parry_names,
    salvage_leaked_folio_header, dehyphenate_across_pages, join_split_sentences, apply_folio_witness, plain_math,
    drop_google_boilerplate, mark_handwritten_inscriptions,
    drop_scan_apparatus, fold_caption_header_into_figure, reconcile_headers,
    recover_plate_captions, parse_vlm_response, clean_vlm_extraction,
    repair_source_ocr_misreads, restore_dropped_part_title,
    fix_known_garbles, harmonize_titles_with_headers,
    save_partial, load_partial, save_ocr_partial, load_ocr_partial,
)


def test_clean_vlm_extraction_empty_body_not_leaked():
    # (P-review A) a plate leaf with a genuinely empty BODY_TEXT and a
    # multi-word header must come back empty, not the header's own text --
    # the old fallback's PAGE_NUMBER:\s*\S+ ate the "HEADER:" label along
    # with it (\S+ doesn't stop at a colon), stranding "FLEURET LES
    # PARADES" unlabeled and indistinguishable from real body text (it
    # then got machine-translated and rendered in place of the real plate
    # caption already sitting in figures.json).
    page = "PAGE_NUMBER: \nHEADER: FLEURET\tLES PARADES\nBODY_TEXT:"
    assert clean_vlm_extraction(page) == ""


def test_clean_vlm_extraction_normal_body_unaffected():
    page = ("PAGE_NUMBER: 13\nHEADER: none\nBODY_TEXT:\n"
             "PARTICULARITÉS\n\nBattement. — Frapper le fer ennemi.")
    assert clean_vlm_extraction(page) == (
        "PARTICULARITÉS\n\nBattement. — Frapper le fer ennemi.")


def test_salvage_leaked_folio_header():
    p = [{"page_raw": "", "header": "", "figures": [],
          "body": "246 DES ATTAQUES SUR PRÉPARATIONS.\n\ntaque, une différence."}]
    salvage_leaked_folio_header(p, {"des attaques sur preparations"})
    assert p[0]["page_raw"] == "246"
    assert p[0]["header"] == "DES ATTAQUES SUR PRÉPARATIONS"
    assert p[0]["body"] == "taque, une différence."


def test_salvage_leaves_numbered_drill_alone():
    p = [{"page_raw": "", "header": "", "figures": [],
          "body": "1° Le coup droit de quarte.\nDans cette riposte."}]
    salvage_leaked_folio_header(p, set())
    assert p[0]["page_raw"] == "" and p[0]["body"].startswith("1°")


def test_dehyphenate_across_pages():
    p = [{"body": "les traités déjà pu-"}, {"body": "bliés, on pourrait"}]
    dehyphenate_across_pages(p)
    assert p[0]["body"].endswith("déjà publiés,")
    assert p[1]["body"] == "on pourrait"


def test_dehyphenate_skips_capital_continuation():
    p = [{"body": "composé par Henry de Sainct-"}, {"body": "Didier, gentilhomme"}]
    dehyphenate_across_pages(p)
    assert p[0]["body"].endswith("Sainct-") and p[1]["body"].startswith("Didier")


def test_reconcile_tight_gap_promotes():
    # the gap's value is known (15) but nothing was read there: kept for
    # sequencing, not shown (operator rule 2026-09-28: only printed numbers)
    assert reconcile_page_numbers(["14", "", "16"]) == ["14", "[15]", "16"]
    # ...unless the scan's text layer shows it
    assert reconcile_page_numbers(["14", "", "16"], printed=["", "  15 ", ""]) == ["14", "15", "16"]


def test_reconcile_plate_run_stays_bracketed():
    # 16 .. (3 unnumbered leaves) .. 17 : the two folio reads are a valid
    # monotonic pair and now show. The middle run has more leaves (3) than
    # the folio gap spans (1) -> unnumbered leaves -> emit blank, don't
    # seesaw a fabricated folio ([17][18][16]) off the nearest anchor.
    out = reconcile_page_numbers(["16", "", "", "", "17"])
    assert out[0] == "16" and out[-1] == "17"
    assert all(x == "" for x in out[1:-1])


def test_reconcile_single_unread_leaf_blanked():
    # 16 and 17 are consecutive folios; the unread leaf between them is an
    # inserted unnumbered plate/blank -> no folio, not a fabricated "[17]".
    out = reconcile_page_numbers(["16", "", "17"])
    assert out == ["16", "", "17"]


def test_extract_source_footnotes():
    state = {}
    txt = ("The riposte can be made immediately (1), or at a lost tempo.\n\n"
           "(1) The origin of the expression is not easy to explain.")
    out = extract_source_footnotes(txt, state)
    assert "___FOOTNOTES___" in out
    assert out.split("___FOOTNOTES___")[1].strip().startswith("(1)")
    assert "(1) The origin" not in out.split("___FOOTNOTES___")[0]


def test_extract_source_footnotes_bare_number_tail():
    state = {}
    txt = ("Body paragraph one about the guard position and how it is held.\n\n"
           "Body paragraph two, continuing on for a good while longer here.\n\n"
           "1. Redaction of the Academy of Arms of Paris.\n\n"
           "2. The name of the wall was first given to a similar exercise.")
    out = extract_source_footnotes(txt, state)
    block = out.split("___FOOTNOTES___")[1]
    assert "1. Redaction" in block and "2. The name" in block
    assert "1. Redaction" not in out.split("___FOOTNOTES___")[0]


def test_extract_source_footnotes_ignores_numbered_drill():
    state = {}
    txt = ("1. Advance the front foot.\n\n2. Lunge to the target.\n\n"
           "3. Recover to guard.")
    assert "___FOOTNOTES___" not in extract_source_footnotes(txt, state)


def test_is_toc_page():
    toc = ("TABLE DES MATIÈRES\n"
           "Nomenclature de la lame . . . . . . . . 5\n"
           "Notions de distance . . . . . . . . . . 12\n"
           "Les parades simples . . . . . . . . . . 28\n"
           "Les ripostes . . . . . . . . . . . . . . 41")
    assert is_toc_page(toc)
    prose = ("La riposte se fait immédiatement ou à temps perdu.\n\n"
             "On distingue trois sortes de parades, selon la ligne.\n\n"
             "Le contre est une parade circulaire.")
    assert not is_toc_page(prose)


def test_fix_subheading_spacing():
    # gap after the subheading, none before -> move it before
    src = "End of the previous paragraph.\nLES GRANDS ESCRIMEURS\n\nThe great fencers of the era."
    out = fix_subheading_spacing(src)
    assert out == ("End of the previous paragraph.\n\nLES GRANDS ESCRIMEURS\n"
                   "The great fencers of the era.")
    # a normal sentence is never touched
    keep = "He advanced.\nThe attack was parried.\n\nThen the riposte landed."
    assert fix_subheading_spacing(keep) == keep


def test_extract_source_footnotes_continuation_before_own_notes():
    # page N: a note runs off the bottom (no terminal punctuation)
    state = {}
    extract_source_footnotes(
        "Body (1).\n\n(1) The origin of this expression is not easy to", state)
    assert state["open"] is True
    # page N+1: continuation, then N+1's own (1) and (2)
    out = extract_source_footnotes(
        "explain, since the early masters disagree.\n\n"
        "More body referring to (1) and (2).\n\n"
        "(1) A first footnote of page N+1.\n\n"
        "(2) A second footnote of page N+1.", state)
    block = [l for l in out.split("___FOOTNOTES___")[1].strip().splitlines() if l]
    assert block[0].startswith("… explain, since")     # continuation first
    assert block[1].startswith("(1)") and block[2].startswith("(2)")
    assert state["open"] is False


def test_extract_source_footnotes_deferred_last_paragraph():
    # (P-review, Gomard src 220/221) the continuation isn't always the
    # very next thing OCR reads -- it can be deferred to the FOOT of the
    # next page, after that page's own unrelated new body text. The real
    # continuation opened on a kept italic term ("<i>riposte</i>, but…"),
    # which a bare [:1].islower() check misses ("<" isn't a letter) --
    # this first attempt at the fix passed with plain-text fixtures but
    # silently failed on the real translated data.
    state = {}
    extract_source_footnotes(
        "La riposte se fait du tac au tac (1), ou à temps perdu.\n\n"
        "(1) L'origine de l'expression n'est pas très facile à "
        "expliquer. Par le premier mot tac on a voulu peindre le choc de la",
        state)
    assert state["open"] is True

    out = extract_source_footnotes(
        "La riposte du tac au tac est celle qui suit immédiatement la "
        "parade et doit s'exécuter avec la plus grande rapidité.\n\n"
        "La riposte à temps perdu peut avoir lieu par un coup simple ou "
        "par un coup composé.\n\n"
        "<i>riposte</i>, but by the second word \"tac,\" what has been "
        "intended to depict? It is more probable that it signifies the "
        "button's strike.",
        state)
    assert state["open"] is False
    body, notes = out.split("___FOOTNOTES___")
    assert "second word" not in body             # not left as body text
    assert "… <i>riposte</i>, but by the second word" in notes


def test_clean_caption_drops_stamps_and_markdown():
    assert _clean_caption("BRITISH MUSEUM JUN 27 1947") == ""
    assert _clean_caption("ALPH. ROQUES, — 51, High Holborn, — LONDRES.") == ""
    assert _clean_caption(
        "![Photograph of a man](page_10.png) — DEUXIÈME MOUVEMENT.") \
        == "DEUXIÈME MOUVEMENT."


def test_fix_parry_names():
    assert fix_parry_names("Parry of second.", "Parade de seconde.") \
        == "Parry of seconde."
    assert fix_parry_names("Parry of second.", "Some other caption") \
        == "Parry of second."


def test_always_translate():
    for src, want in [
        ("DIVERS", "MISCELLANEOUS"),
        ("Rompre — Divers", "Rompre — Miscellaneous"),
        ("le fer", "the blade"),
        ("attaque au fer", "attack on the blade"),
        ("SOCIÉTÉS", "SOCIETIES"),
        ("Entraînement", "Training"),
        ("leçon d'assaut", "bout lesson"),
        ("la fente", "la lunge"),          # sub does the term, not the article
        ("FENTE", "LUNGE"),
        # Gomard "LISTE OF WORKS" bug: bare "LISTE" survived untranslated
        # on this isolated header even though it translates fine as part
        # of the two-part header "LISTE DES OUVRAGES\tCONSULTÉS."
        ("LISTE OF WORKS", "LIST OF WORKS"),
        ("Liste des ouvrages", "List des ouvrages"),
    ]:
        assert apply_always_translate(src) == want, (src, apply_always_translate(src))


def test_always_translate_leaves_prise_de_fer_for_footnoted():
    # apply_always_translate must NOT touch "prise de fer" -- it's Cat 3,
    # handled (with the footnote) by enforce_footnoted_terms.
    assert apply_always_translate("la prise de fer") == "la prise de fer"


def test_phrase_epee_fencing_with_the_foil():
    assert _phrase_repairs("that <i>épée</i> fencing with the foil was lacking") \
        == "that foil fencing was lacking"


def test_phrase_temps():
    for src, want in [
        ("1er TEMPS : feinte", "1er tempo : feinte"),
        ("2e TEMPS : coup droit", "2e tempo : coup droit"),
        ("1ER TEMPS : X", "1ER TEMPO : X"),
        ("in the same tempo", "in the same tempo"),
        ("coup de temps here", "coup de temps here"),
    ]:
        assert _phrase_repairs(src) == want, (src, _phrase_repairs(src))


def test_match_case():
    for src, dst, want in [
        ("ÉPÉE", "épée fencing", "ÉPÉE FENCING"),
        ("SOCIÉTÉS", "societies", "SOCIETIES"),
        ("La Garde", "the guard", "The Guard"),
        ("Coup d'arrêt", "stop hit", "Stop hit"),
        ("Schéma A", "Schéma A", "Schéma A"),
        ("Schéma A", "schéma a", "Schéma A"),
    ]:
        assert match_case(src, dst) == want, (src, dst, match_case(src, dst))


def test_match_case_italic_follows_all_caps():
    # ALL-CAPS source line: the kept <i> term goes up with the rest
    # (tags stay lowercase), so it doesn't sit lowercase mid-caption.
    out = match_case("UN COMMENCEMENT DE CORPS A CORPS.",
                     "beginning of <i>corps à corps</i>.")
    assert out == "BEGINNING OF <i>CORPS À CORPS</i>.", out


def test_match_case_sentence_lowers_shout_keeps_italic():
    # sentence-case source: lower the model's over-capitalisation but leave
    # a kept <i> term's own casing intact
    out = match_case("Parade de seconde.", "PARRY OF <i>seconde</i>")
    assert out == "Parry of <i>seconde</i>", out


def test_match_case_splits_parenthetical_case_register():
    # Real Kirchhoffer example (pdf 47): a caption combining an ALL-CAPS
    # main title with a trailing parenthetical set in ordinary sentence
    # case in the actual book ("LE CROISÉ AU FLANC." / "(La main de
    # l'attaquant reste haute.)"). Measuring case over the whole combined
    # string dilutes the all-caps title's upper_ratio below the 0.8
    # threshold, so the real all-caps title fell through to a broken
    # mixed case instead. Each side must be case-matched independently.
    src = "Fig. 4. — LE CROISÉ AU FLANC. (La main de l'attaquant reste haute.)"
    dst = "fig. 4. the croisé to the side. (the attacker's hand remains high.)"
    out = match_case(src, dst)
    assert "THE CROISÉ TO THE SIDE" in out.upper()
    assert out.split("(")[0].isupper() or out.split("(")[0].strip().isupper()
    assert "(The attacker" in out   # parenthetical: own sentence case, capitalized


def test_match_case_splits_dash_tail_case_register():
    # Real Kirchhoffer example (pdf 58): the same combined-case-register
    # problem as the parenthetical case, but with a trailing "-- <clause>"
    # annotation instead of parens -- "PRISE DE FER SUR LE BRAS TENDU."
    # (all-caps title) then "-- 3e TEMPS : coup droit au corps." (genuine
    # lower case in print, confirmed by the same pattern repeating
    # identically across 3 plates in the same run: Fig. 5/6/7).
    src = "FIG. 7. — PRISE DE FER SUR LE BRAS TENDU. — 3e TEMPS : coup droit au corps."
    dst = "fig. 7. — taking the blade on the extended arm. — 3rd tempo: straight thrust to the body."
    out = match_case(src, dst)
    assert "TAKING THE BLADE ON THE EXTENDED ARM" in out.upper()
    assert "TAKING THE BLADE ON THE EXTENDED ARM." in out   # main title: all-caps
    assert "3rd" in out and "3RD" not in out.upper().replace("3RD TEMPO".upper(), "")  # not "3Rd"/mid-token cap
    assert "straight thrust to the body" in out.lower()   # tail: own lower case


def test_match_case_dash_tail_accepts_spelled_out_ordinal():
    # Real Kirchhoffer bug: Fig. 5 in the SAME plate run as the test
    # above translates "1er" as the spelled-out "FIRST" (still visually
    # part of the caps run) instead of a digit form like "2nd"/"3rd" --
    # the dash-tail split's lowercase-or-digit requirement silently
    # stopped firing on this ONE plate, leaving the whole caption
    # (wrongly) diluted to lower case throughout.
    src = "FIG. 5. — PRISE DE FER SUR LE BRAS TENDU. — 1er TEMPS : feinte de liement de seconde."
    dst = "FIG. 5. — TAKING THE BLADE ON THE EXTENDED ARM. — FIRST TEMPO: feinted bind to seconde."
    out = match_case(src, dst)
    assert "TAKING THE BLADE ON THE EXTENDED ARM." in out   # main title: all-caps
    assert "feinted bind to seconde" in out.lower()          # tail: own lower case
    assert "FEINTED BIND" not in out                         # not dragged into caps


def test_match_case_dash_tail_requires_lowercase_start():
    # A caption that only uses "--" to separate two SAME-case segments
    # must stay whole -- must NOT split just because there's a dash.
    src = "FIG. 4. — LE CROISÉ AU FLANC."
    dst = "fig. 4. the croisé to the side."
    out = match_case(src, dst)
    assert out == out.upper()   # whole thing uppercased together, no split


def test_match_case_sentence_skips_ordinal_mid_token_capital():
    # A sentence-case clause starting with an ordinal ("3rd tempo...")
    # must not capitalise the first LETTER found (mid-token, "r" in
    # "3rd", producing a broken "3Rd") -- only a genuine word-initial
    # letter.
    out = match_case("3e temps.", "3rd tempo.")
    assert "3Rd" not in out
    assert out.startswith("3rd")


def test_restore_dropped_part_title():
    # Real Prévost example: "PREMIÈRE PARTIE" / "DEUXIÈME PARTIE" / etc
    # as the body's own first line gets silently dropped by the
    # translation model on EVERY occurrence in the book (5/5 confirmed:
    # Première, Deuxième, Quatrième, Cinquième, Sixième), while the very
    # next title line on the same page translates fine.
    source = "PREMIÈRE PARTIE\n\nDE LA MANIÈRE\nDE TENIR LE FLEURET OU L'ÉPÉE"
    candidate = "ON THE WAY\nTO HOLD THE FOIL OR THE ÉPÉE"
    out = restore_dropped_part_title(candidate, source)
    assert out.startswith("FIRST PART\n\n") or out.startswith("First Part\n\n")
    assert "ON THE WAY" in out


def test_restore_dropped_part_title_noop_when_already_present():
    # Must not double up when the candidate already has the part title.
    source = "DEUXIÈME PARTIE\n\nLIGNES"
    candidate = "SECOND PART\n\nLINES"
    out = restore_dropped_part_title(candidate, source)
    assert out == candidate


def test_restore_dropped_part_title_noop_on_other_pages():
    # Must not fire when the source's first line isn't a part title at all.
    source = "Le doigté est la faculté de conduire sa pointe."
    candidate = "Finger control is the ability to direct one's point."
    out = restore_dropped_part_title(candidate, source)
    assert out == candidate


def test_enforce_kept_terms():  # Cat-2 only now
    for dst, src, needle in [
        ("a body-to-body was forbidden", "un corps à corps", "<i>corps à corps</i>"),
        ("he made a croisé", "il fit un croisé", "<i>croisé</i>"),
        ("a feeling of the blade", "le sentiment du fer", "<i>sentiment du fer</i>"),
    ]:
        assert needle in enforce_kept_terms(dst, src), (dst, enforce_kept_terms(dst, src))


def test_enforce_kept_terms_catches_rapises_garble():
    # Real Kirchhoffer example: "PARADES ET RIPOSTES" -> "PARRIES AND
    # RAPISES" in the isolated header-translation path (no retry ladder
    # caught it, since the model garbles it the same way every attempt --
    # not a one-off sampling fluke). enforce_kept_terms() already had a
    # known-garble list for "riposte" (comment: "OF THE RAPIER RAPIER")
    # but didn't include this spelling, and always replaced with the
    # singular "riposte" regardless of the garbled match's plurality.
    out = enforce_kept_terms("PARRIES AND RAPISES", "PARADES ET RIPOSTES")
    assert "<i>ripostes</i>" in out.lower() or "ripostes" in out.lower()
    assert "rapise" not in out.lower()


def test_enforce_kept_terms_matches_surrounding_case():
    # Real Prévost bug: "DE LA RIPOSTE" (Part Four's own body-level,
    # all-caps title line) translated to "OF THE riposte" -- the kept
    # term was ALWAYS forced lowercase, even inside an otherwise all-caps
    # title, which was never the intent (that forcing was only meant to
    # fix the garbled-word substitution, not override the term's actual
    # case everywhere). Match the case of whatever prompted the wrap,
    # same convention as apply_always_translate.
    assert enforce_kept_terms("OF THE RIPOSTE") == "OF THE <i>RIPOSTE</i>"
    # Ordinary mid-sentence usage is unaffected -- still lowercase.
    assert enforce_kept_terms("a riposte follows") == "a <i>riposte</i> follows"
    # The garbled-word repair path also now preserves case.
    out = enforce_kept_terms("PARRIES AND RAPISES", "PARADES ET RIPOSTES")
    assert "<i>RIPOSTES</i>" in out


def test_enforce_footnoted_translates_and_footnotes_once():
    seen = set()
    out = enforce_footnoted_terms(
        "a prise de fer, then a <i>liement</i>, then another liement", seen)
    assert out == ("a taking the blade<fn>French: prise de fer</fn>, then a "
                   "bind<fn>French: liement</fn>, then another bind"), out
    assert seen == {"prise de fer", "liement"}


def test_enforce_footnoted_caption_mode_no_footnote():
    assert enforce_footnoted_terms("PARADE DU DÉGAGEMENT", set(), footnote=False) \
        == "PARADE DU DISENGAGEMENT"


def test_enforce_footnoted_leaves_english_alone():
    assert enforce_footnoted_terms("a bind and a disengagement", set()) \
        == "a bind and a disengagement"


def test_pull_footnotes_dedupes_across_book():
    seen = set()
    body, n = pull_footnotes("a bind<fn>Fr. liement</fn> then a bind<fn>French: liement</fn>",
                             "", seen)
    assert n == 1 and body.count("†") == 2  # one marker in text, one in block
    assert body.endswith("†1 French: liement")


def test_repair_mangled_rassemblant_to_bare_french():
    # rassemblant is Cat 3 now -> mangle repair yields the BARE French word
    out = repair_mangled_terms('IN "RAASSEMBLANT".', "EN « RASSEMBLANT ».")
    assert 'rassemblant' in out and '<i>' not in out, out


def test_repair_mangled_leaves_clean_quote_alone():
    assert repair_mangled_terms('a "QUOTED" english word', "une phrase") \
        == 'a "QUOTED" english word'


def test_french_page_flagged():
    fr = ("Il faut que le tireur se place en garde et que la main soit tenue "
          "de telle sorte que la pointe menace le corps de l'adversaire sans "
          "que le bras soit tendu.")
    assert contains_too_much_non_english(fr)


def test_english_page_not_flagged():
    en = ("The fencer must come on guard with the hand held so that the point "
          "threatens the opponent's body without the arm being straight.")
    assert not contains_too_much_non_english(en)


def test_boundary_strips_added_full_stop():
    # source ends mid-sentence -> strip the model's added terminal
    # punctuation, add nothing; the page just continues on the next.
    assert match_boundary_punctuation("was lacking.", "manquait") == "was lacking"
    assert match_boundary_punctuation("the blade —", "la lame") == "the blade"


def test_boundary_lowercases_continuation():
    assert match_boundary_punctuation("Decidedly practical.", "décidément pratique.") \
        .startswith("decidedly")


def test_boundary_leaves_complete_sentence():
    assert match_boundary_punctuation("A full sentence.", "Une phrase complète.") \
        == "A full sentence."


def test_deshout_body_lower_source_caps():
    src = "L'ESCRIME au fleuret est un exercice."
    dst = "FENCING WITH THE FOIL IS AN EXERCISE THAT DEMANDS PATIENCE AND CARE."
    out = deshout(dst, src)
    assert out[0].isupper() and out[1:5].islower(), out


def test_figures_block_cuts_leaked_body():
    raw = ("HEADER: x\nFIGURES:\nplate | FIG. 3\nno caption\n\n"
           "BODY_TEXT:\nFIG. 4 leaked\n2e TEMPS : x")
    assert parse_figures_block(raw) == [{"kind": "plate", "caption": "FIG. 3"}]


def test_figures_block_recovers_markdown_image():
    raw = "BODY_TEXT:\ntext ![Schéma A.](http://x/y.png)\nSchéma A.\nmore text"
    assert any("Schéma A" in f["caption"] for f in parse_figures_block(raw))


def test_figures_block_prefers_unlabeled_caption_repeat_case():
    # olmOCR-2 sometimes skips BODY_TEXT: on a plate-only page and just
    # repeats the caption a second time, in the case actually printed on
    # the plate -- more reliable than its own FIGURES: line. Real example:
    # Kirchhoffer src 27 ("Parade de seconde." in FIGURES:, "PARADE DE
    # SECONDE." repeated after it with no label -- the book prints it caps).
    raw = "HEADER: x\nFIGURES:\nplate | Parade de seconde.\n\nPARADE DE SECONDE."
    assert parse_figures_block(raw) == [
        {"kind": "plate", "caption": "PARADE DE SECONDE."}]


def test_figures_block_unlabeled_repeat_must_match_caption():
    # A trailing all-caps line that is NOT the same caption (a genuine
    # second figure or unrelated leaked text) must not be swallowed as a
    # case-correction -- only an exact normalized match qualifies.
    raw = "HEADER: x\nFIGURES:\nplate | Parade de seconde.\n\nAUTRE TITRE."
    figs = parse_figures_block(raw)
    assert figs[0]["caption"] == "Parade de seconde."


def test_figures_block_keeps_parenthetical_continuation():
    # Real example: Kirchhoffer pdf 47, "FIG. 4. — LE CROISÉ AU FLANC."
    # followed by "(La main de l'attaquant reste haute.)" on its own line
    # -- a parenthetical continuation, not a fresh figure. It starts with
    # "(" rather than a digit/lowercase letter, which the old continuation
    # check didn't recognise, silently dropping the whole second line.
    raw = ("HEADER: x\nFIGURES:\nplate | Fig. 4. — LE CROISÉ AU FLANC.\n"
           "(La main de l'attaquant reste haute.)")
    figs = parse_figures_block(raw)
    assert len(figs) == 1
    assert "reste haute" in figs[0]["caption"]


def test_reconcile_trusts_run():
    assert reconcile_page_numbers(["20", "21", "22"]) == ["20", "21", "22"]


def test_reconcile_promotes_matching_read():
    # 24 matches the run's projection -> promoted. "12" in the 22 .. 24 slot
    # is what the OCR invents on unnumbered pages: value 23, not shown.
    assert reconcile_page_numbers(["20", "21", "22", "12", "24"]) \
        == ["20", "21", "22", "[23]", "24"]
    # ...but if that slot is a PLATE leaf it carries no folio -> blank.
    assert reconcile_page_numbers(["20", "21", "22", "12", "24"],
                                  is_plate=[0, 0, 0, 1, 0]) \
        == ["20", "21", "22", "", "24"]


def test_reconcile_monotonic_chain_across_plates():
    # text p.160, four unnumbered leaves, text p.161, then p.162 -- sheet !=
    # folio so the strict check can't fire; the monotonic chain trusts them.
    out = reconcile_page_numbers(
        ["160", "", "", "", "", "161", "", "162"],
        is_plate=[0, 1, 0, 0, 0, 0, 0, 0])
    assert out[0] == "160" and out[5] == "161" and out[7] == "162"


def test_reconcile_plate_own_read_never_trusted():
    # Real example: Gomard pdf 375 -- a whole-page plate's own printed
    # "Planche XVII." reads as folio 17, which happened to be exactly
    # what the surrounding sequence's arithmetic predicted, so it got
    # trusted as if it were a genuine folio ("Page XVII" rendered). A
    # plate leaf's own number is an engraver's plate number, never a
    # folio, and must not be trusted for ITSELF even when it lines up --
    # it must fall through to the existing "inferred plate leaf -> no
    # folio" path (blank), not render the bogus value.
    out = reconcile_page_numbers(["16", "17", "18"], is_plate=[0, 1, 0])
    assert out == ["16", "", "18"]


def test_reconcile_chain_rejects_bracketed_outlier():
    # Real Kirchhoffer bug (src idx 11-19, pdf 18): p.8, an "8*" plate the
    # VLM didn't flag, two flagged plates around an unnumbered INSET plate
    # it read as "10", then a real p.9. The monotonic chain paired 8 -> 10
    # across one plate leaf and trusted both, rendering "Page 10" on a
    # leaf with no folio. 8 -> 9 around it brackets the 10 out as bogus.
    out = reconcile_page_numbers(["6", "7", "8", "8", "12", "10", "12", "9", "10"],
                                 is_plate=[0, 0, 0, 0, 1, 0, 1, 0, 0])
    assert out == ["6", "7", "8", "", "", "", "", "9", "10"]


def test_reconcile_rejects_mutually_corroborating_misreads():
    # Three real cases where two adjacent pages' reads differ by exactly 1,
    # so each vouched for the other, while the pages outside them agree
    # with each other and contradict the pair:
    #   Gomard scans 314-315: 298/299 read "208/209" (9->0, blurred print)
    #   Prévost scans 262-263: 198/199 in old-style figures read "108/109"
    #   Spinnewyn scans 170-171: a blank + a title page, no folio printed,
    #   the VLM invented "10/11"
    assert reconcile_page_numbers(["295", "296", "297", "208", "209", "300", "301"]) \
        == ["295", "296", "297", "298", "299", "300", "301"]
    assert reconcile_page_numbers(["196", "197", "108", "109", "200", "201"]) \
        == ["196", "197", "198", "199", "200", "201"]
    # (invented numbers: values known, not shown)
    assert reconcile_page_numbers(["138", "139", "10", "11", "142", "143"]) \
        == ["138", "139", "[140]", "[141]", "142", "143"]


def test_reconcile_repeated_folio():
    # Kirchhoffer scans 64-66: p. 38, an unflagged plate the VLM also read
    # "38", a flagged plate, then p. 39. A folio can't repeat -> the plate's
    # copy is dropped. But Jacob scans 201-202 are ONE leaf scanned twice
    # (same text, both p. 155): that repeat is faithful and stays.
    out = reconcile_page_numbers(["36", "37", "38", "38", "", "39", "40"],
                                 is_plate=[0, 0, 0, 0, 1, 0, 0],
                                 bodies=["a", "b", "text of p38", "plate", "", "c", "d"])
    assert out == ["36", "37", "38", "", "", "39", "40"]
    out = reconcile_page_numbers(["153", "154", "155", "155", "156", "157"],
                                 bodies=["a", "b", "terrain et plus d'élan", "terrain et plus d'élan", "c", "d"])
    assert out == ["153", "154", "155", "155", "156", "157"]


def test_reconcile_keeps_genuine_renumbering():
    # A real change of numbering (roman front matter -> arabic 1, a second
    # volume restarting) must survive: its outer pages don't agree across
    # the gap, so nothing is "exposed".
    assert reconcile_page_numbers(["xii", "xiii", "", "1", "2", "3"]) \
        == ["xii", "xiii", "", "1", "2", "3"]
    assert reconcile_page_numbers(["98", "99", "100", "1", "2", "3", "4"]) \
        == ["98", "99", "100", "1", "2", "3", "4"]


def test_is_plate_leaf_detects_unflagged_planche_body():
    # Real Gomard bug: "Planche XIV."/"Planche XV." plates where the VLM
    # never emitted a FIGURES: block at all (no figure kind == "plate" to
    # signal it), so the figures-only is_plate computation missed them --
    # the plate's own roman numeral ("XV") then got trusted as a genuine
    # folio and rendered as "Page XV". Body-content detection catches
    # what figures.json alone can't.
    assert is_plate_leaf("Planche XV.\n\nCoup touché en botte de septime renversée.")
    assert is_plate_leaf("PLANCHE 7.\nSome caption.")


def test_is_plate_leaf_ignores_ordinary_body_caption():
    # Narrower than _CAPTION_SHAPE_RE on purpose -- "Parade de sixte..."
    # legitimately opens an ordinary text page's body too; only a leaf
    # that IS a numbered plate ("Planche N.") should be excluded from
    # folio trust.
    assert not is_plate_leaf("Parade de sixte sur une attaque de quarte.")
    assert not is_plate_leaf("")


def test_reconcile_plate_leaf_unflagged_by_figures_still_excluded():
    # End-to-end: the exact Gomard idx366/368 shape -- two consecutive
    # plate leaves whose own PAGE_NUMBER reads their plate numeral (14,
    # 15) and whose figures list is empty (VLM never flagged them), each
    # separated by a genuinely blank/unnumbered leaf. Without the body-
    # content fallback, is_plate stays False for both and 14/15 get
    # trusted as real folios.
    parsed = [
        {"page_raw": "", "body": "", "figures": []},
        {"page_raw": "", "body": "Planche XIII.\nCaption.",
         "figures": [{"kind": "plate", "caption": "Planche XIII"}]},
        {"page_raw": "", "body": "", "figures": []},
        {"page_raw": "XIV", "body": "Planche XIV.\nCoup touché.", "figures": []},
        {"page_raw": "", "body": "", "figures": []},
        {"page_raw": "XV", "body": "Planche XV.\nCoup touché.", "figures": []},
    ]
    is_plate = [any(f.get("kind") == "plate" for f in (p.get("figures") or []))
                or is_plate_leaf(p.get("body")) for p in parsed]
    assert is_plate == [False, True, False, True, False, True]
    out = reconcile_page_numbers([p["page_raw"] for p in parsed], is_plate)
    # whatever it renders, it must never be the plate's own bogus roman
    # numeral read as if it were a genuine folio ("Page XIV" / "Page XV")
    assert out[3] not in ("XIV", "14") and out[5] not in ("XV", "15")


def test_reconcile_forces_single_slot_misread():
    # Gomard: ...301, 302, [903 misread], 304, 305... -> 302 and 304 are
    # trusted off their neighbours, so the exact single-slot gap forces 303.
    assert reconcile_page_numbers(
        ["301", "302", "903", "304", "305"]) == ["301", "302", "303", "304", "305"]


def test_reconcile_brackets_uncorroborated():
    out = reconcile_page_numbers(["20", "21", "none", "99"])
    assert out[2].startswith("[") and out[3].startswith("[")


def test_fold_synthesises_plate():
    parsed = [{"header": "", "page_raw": "", "figures": [],
               "body": "FIG. 3. — ARRÊT EN LIGNE HAUTE, EN « RASSEMBLANT »."}]
    _fold_caption_only_body(parsed)
    assert parsed[0]["figures"] == [
        {"kind": "plate",
         "caption": "FIG. 3. — ARRÊT EN LIGNE HAUTE, EN « RASSEMBLANT »."}]
    assert parsed[0]["body"] == ""


def test_fold_no_doubled_caption():
    parsed = [{"header": "", "page_raw": "",
               "figures": [{"kind": "plate",
                            "caption": "Fig. 5. - Prise de fer sur le bras tendu."}],
               "body": ("FIG. 5. — PRISE DE FER SUR LE BRAS TENDU.\n"
                        "1er TEMPS : feinte de liement de seconde.")}]
    _fold_caption_only_body(parsed)
    cap = parsed[0]["figures"][0]["caption"]
    assert cap.count("PRISE DE FER SUR LE BRAS TENDU") == 1, cap
    assert "1er TEMPS" in cap and parsed[0]["body"] == ""


def test_fold_leaves_text_page_alone():
    parsed = [{"header": "", "page_raw": "",
               "figures": [{"kind": "inset", "caption": "Schéma A"}],
               "body": ("Je préconise comme parades sur les attaques au corps le "
                        "contre de sixte, la seconde, la septime haute, la quinte, "
                        "et même la parade de quarte, selon la ligne pointillée.")}]
    _fold_caption_only_body(parsed)
    assert parsed[0]["body"] != ""


def test_strip_leaked_folio_top():
    assert strip_leaked_headmatter("25\nReal body text here.", {"escrime"}) \
        == "Real body text here."


def test_strip_top_keeps_compound_title_block():
    # Real Gomard bug: HEADER natively "DE L'EMPLOI DE LA MAIN GAUCHE.",
    # body opens with the SAME line followed by "COMME MOYEN DE PARADE ET
    # D'OPOSITION." -- together they're ONE two-line printed title ("On
    # the Use of the Left Hand as a Means of Parry and Opposition"), not
    # a stray duplicate. Stripping line 1 as "known headmatter" silently
    # dropped "on the use of the left hand" from the only place the full
    # title was legible (the header bar renders separately, on its own).
    body = "DE L'EMPLOI DE LA MAIN GAUCHE\nCOMME MOYEN DE PARADE ET D'OPOSITION.\n\nL'emploi de la main gauche remonte aux premiers temps."
    out = strip_leaked_headmatter(body, {"de l'emploi de la main gauche"})
    assert out.startswith("DE L'EMPLOI DE LA MAIN GAUCHE\nCOMME MOYEN DE PARADE ET D'OPOSITION.")


def test_strip_keeps_title_vlm_also_reported_as_header():
    # Real Gomard bug (pdf 158 / 164, ~30 more chapter openers): the page
    # prints a small running head AND a large centred title with the same
    # text (scan-confirmed). The VLM reported both; the body copy was
    # stripped as a "leaked header". When the page's OWN HEADER: matches,
    # the body line is the printed title -- keep it.
    body = "DU COUP ET DE LA BOTTE.\n\nLe coup est l'ensemble des mouvements."
    kh = {"du coup et de la botte"}
    assert strip_leaked_headmatter(body, kh, "DU COUP ET DE LA BOTTE.") == body
    # no own header (a real leak into body) -> still stripped
    assert strip_leaked_headmatter(body, kh).startswith("Le coup")


def test_strip_top_still_strips_plain_duplicate():
    # The ordinary case must still work: a known-header duplicate NOT
    # followed by a second title-shaped line is still noise and strips.
    out = strip_leaked_headmatter(
        "INTRODUCTION.\n\nOrdinary prose follows, not a title.", {"introduction"})
    assert out == "Ordinary prose follows, not a title."


def test_strip_tail_capped_at_two():
    assert strip_leaked_headmatter("Body.\nESCRIME\nESCRIME\n5", {"escrime"}) \
        == "Body.\nESCRIME"


def test_strip_tail_catchword_not_a_known_page_header():
    # Real Kirchhoffer example: "ESCRIME." is the BOOK's own overall
    # title (from the title page), never any specific page's running
    # head, so it's never in known_headers and used to slip through --
    # the docstring's own example case, previously not actually caught.
    # It recurs at the foot of each gathering, which is what marks it
    # (tail_catchwords); a one-off short capitals line is content.
    cw = tail_catchwords([{"body": "Texte.\nESCRIME."}, {"body": "Suite.\nESCRIME."},
                          {"body": "Vers.\nPAUL BOURGET"}])
    assert cw == {"escrime"}
    out = strip_leaked_headmatter("Body text continues for a while.\n\nESCRIME.", set(), "", cw)
    assert out == "Body text continues for a while."


def test_strip_tail_keeps_signatures_and_one_off_lines():
    # The 2026-09-18 widening stripped every short capitals tail line: 16
    # real lines over six books. Signatures, title-page lines, a half-title's
    # second line (Gomard scan 9 "DE L'ESCRIME."), "FIN." must survive.
    cw = {"escrime"}
    for tail in ("PAUL BOURGET", "G. JOLLIVET.", "A. SPINNEWYN.", "DE L’ESCRIME.", "FIN.", "PAR"):
        body = "D'une plume qui vaut votre savant fleuret.\n\n" + tail
        assert strip_leaked_headmatter(body, set(), "", cw) == body, tail


def test_strip_tail_catchword_keeps_only_line():
    # Never strip the only line left, even if it looks catchword-shaped --
    # a one-line page could be a legitimate short entry.
    out = strip_leaked_headmatter("ESCRIME.", set())
    assert out == "ESCRIME."


def test_strip_tail_catchword_does_not_eat_real_short_ending():
    # Guard against being too eager: a normal short sentence at the tail
    # (lowercase, more than 2 words) must survive.
    out = strip_leaked_headmatter("Body text continues for a while.\n\nThe end.", set())
    assert out == "Body text continues for a while.\n\nThe end."


def test_leaked_top_header_returns_known_match():
    # Gomard "TABLE DES MATIÈRES." index: a malformed VLM response with no
    # HEADER: field at all puts the running head as body's own first line.
    # Caller must catch this BEFORE strip_leaked_headmatter deletes it --
    # once gone, reconcile_headers()'s later _MAX_GAP-capped gap-fill can
    # miss a page that's one hop past the nearest confirmed anchor (src
    # 334, distance 5 from the nearest confirmed src 329).
    body = "TABLE DES MATIÈRES.\n\nQuelle doit être sa véritable dénomination...... 296"
    assert leaked_top_header(body, {"table des matieres"}) == "TABLE DES MATIÈRES."


def test_leaked_top_header_ignores_bare_number():
    # A leaked folio number must never be promoted into HEADER -- only
    # strip_leaked_headmatter's genuine-known-header branch, never its
    # bare-apparatus-number branch.
    assert leaked_top_header("25\nReal body text.", {"escrime"}) == ""


def test_leaked_top_header_ignores_unconfirmed_line():
    # A first line that isn't in known_headers (not a confirmed running
    # head) must not be promoted -- that's reconcile_headers()'s own,
    # more cautious "looks like a section title" job, not this one's.
    body = "SOME RANDOM CAPS LINE\n\nOrdinary prose follows."
    assert leaked_top_header(body, {"table des matieres"}) == ""


def test_reconcile_headers_one_off_is_trusted():
    # (P-review B) a header seen only once must NOT be demoted -- visual
    # check against the scan (K-review-2 "PARTICULARITÉS" -- src 13) found
    # it sitting in the exact folio+title+rule position of every other
    # running head; it's a real one-page-long section's own running head,
    # not OCR noise. A repeat-count threshold can't distinguish that from
    # noise, so stop demoting on count alone -- trust whatever HEADER:
    # olmOCR-2 reported.
    parsed = [
        {"header": "DES PARADES", "body": "a", "figures": []},
        {"header": "DES PARADES", "body": "b", "figures": []},
        {"header": "PARTICULARITÉS", "body": "c", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "PARTICULARITÉS" and parsed[2]["body"] == "c"
    assert parsed[0]["header"] == "DES PARADES"      # repeated -> kept


def test_reconcile_headers_no_fill_on_compound_title_opener():
    # Real Prévost bug (pdf 132): a part-opener leaf ("QUATRIÈME PARTIE" /
    # "DE LA RIPOSTE") prints no running head -- scan-confirmed. The lift
    # step already recognised the two-line title block and left it in
    # body, but the gap-fill then copied the neighbours' running head onto
    # it. Same on Gomard pdf 339 ("TABLEAU EXPLICATIF" / "DES PLANCHES.").
    H = "THÉORIE PRATIQUE DE L'ESCRIME."
    parsed = [
        {"header": H, "body": "a", "figures": []},
        {"header": H, "body": "b", "figures": []},
        {"header": "", "body": "QUATRIÈME PARTIE\n\nDE LA RIPOSTE\n\nOn nomme riposte le coup.",
         "figures": []},
        {"header": H, "body": "c", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == ""
    assert parsed[2]["body"].startswith("QUATRIÈME PARTIE")


def test_reconcile_headers_no_fill_on_demoted_title_leaf():
    # Real Prévost bug (pdf 14): the half-title "L'Escrime et le Duel" is
    # correctly demoted from HEADER into body, then the gap-fill gave the
    # leaf a neighbouring half-title's "BIBLIOTHEQUE DU SPORT" header.
    B = "BIBLIOTHEQUE DU SPORT"
    parsed = [
        {"header": B, "body": "x", "figures": []},
        {"header": B, "body": "y", "figures": []},
        {"header": "L'Escrime et le Duel", "body": "", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "" and parsed[2]["body"] == "L'Escrime et le Duel"


def test_reconcile_headers_lifts_confirmed_from_body():
    parsed = [
        {"header": "DES CONTRES", "body": "x", "figures": []},
        {"header": "DES CONTRES", "body": "y", "figures": []},
        {"header": "", "body": "DES CONTRES\n\nLe contre se fait ...", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "DES CONTRES"
    assert not parsed[2]["body"].startswith("DES CONTRES")


def test_reconcile_headers_promotes_unconfirmed_section_opener():
    # (P-review-3) TERMES TECHNIQUES / PARADES ET RIPOSTES / RÈGLEMENTS
    # style: the model reads HEADER: none on EVERY page of the section
    # (never confirms it as a header anywhere), but the body still opens
    # with it as a standalone, short, all-caps line every time. Promote
    # anyway -- confirmed against the actual scan for two of these.
    parsed = [
        {"header": "FLEURET", "body": "x", "figures": []},
        {"header": "FLEURET", "body": "y", "figures": []},
        {"header": "",
         "body": "TERMES TECHNIQUES\n\nCoup droit. — Attaque simple.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "TERMES TECHNIQUES"


def test_reconcile_headers_demotes_known_compound_title_block():
    # Real Gomard example, one of the few instances in the narrow, named
    # exception list (_KNOWN_COMPOUND_TITLE_BLOCKS) -- NOT a general
    # shape rule, after that general version wrongly demoted a genuine
    # book-wide running head on >=20 Prévost pages (see the test below).
    # The model reads "HEADER: LISTE DES OUVRAGES" NATIVELY on the
    # bibliography section's OPENING page, whose body opens with a
    # second title-shaped line, "CONSULTÉS PAR L'AUTEUR." Visual check
    # against the scan: this is one big two-line title block printed
    # within the body area, not a running head -- the section's genuine
    # small running head (just "LISTE DES OUVRAGES", confirmed by
    # repetition) only starts on the SECOND page, where the body opens
    # with ordinary prose instead of a second title line.
    parsed = [
        {"header": "LISTE DES OUVRAGES",
         "body": "CONSULTÉS PAR L'AUTEUR.\n\nDi Antonio Manciolino, Bolognese.",
         "figures": []},
        {"header": "LISTE DES OUVRAGES",
         "body": "Didier, gentilhomme provençal, dédié à la majesté du Roy.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[0]["header"] == ""


def test_reconcile_headers_does_not_demote_unlisted_running_head():
    # Real Prévost regression: a BOOK-WIDE running head ("THÉORIE
    # PRATIQUE DE L'ESCRIME.", confirmed 69x across the whole book) is
    # structurally IDENTICAL by text shape to the genuine Gomard bug
    # above -- native header, followed by a different title-shaped body
    # line -- every time a new chapter opens under it. The general
    # version of the demotion (shape alone, no exception list) wrongly
    # stripped this real running head on >20 pages. Only a name on the
    # narrow list may be demoted; everything else, no matter how well it
    # matches the shape, must be left alone.
    parsed = [
        {"header": "THÉORIE PRATIQUE DE L'ESCRIME.",
         "body": "DE LA MANIÈRE DE SE REPLACER\nDANS LA PREMIÈRE POSITION\n\n"
                  "Jadis on appelait ces mouvements autrement.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[0]["header"] == "THÉORIE PRATIQUE DE L'ESCRIME."


def test_reconcile_headers_keeps_header_when_body_echoes_it():
    # Real Prévost src 21 example -- must NOT be caught by the demotion
    # above. The header carries the title and the body repeats it
    # verbatim before its own subtitle ("DE LA MANIÈRE DE SE RELEVER." /
    # body: "DE LA MANIÈRE DE SE RELEVER" then "OU DE SE REPLACER EN
    # GARDE"). Already confirmed as a deliberately-fine book convention
    # ("header and a body title both is fine if that's what the book
    # does") -- the Gomard demotion is specifically for a header plus a
    # DIFFERENT second title line, not an echo of the header itself.
    parsed = [
        {"header": "DE LA MANIÈRE DE SE RELEVER.",
         "body": "DE LA MANIÈRE DE SE RELEVER\n\nOU DE SE REPLACER EN GARDE\n\n"
                  "Replier le bras droit, relever la main gauche.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[0]["header"] == "DE LA MANIÈRE DE SE RELEVER."


def test_reconcile_headers_demotes_part_title_from_header():
    # Real Prévost example: "TROISIÈME PARTIE" is the ONE part-division
    # title (out of six in the book) the model natively classified into
    # HEADER: instead of BODY_TEXT: like every other occurrence
    # (PREMIÈRE/DEUXIÈME/QUATRIÈME/CINQUIÈME/SIXIÈME PARTIE, all five
    # natively in body). A part title is body text in this book,
    # regardless of what follows it -- unconditional demotion, unlike
    # the compound-title-block rule above (which requires a second
    # title-shaped body line).
    parsed = [
        {"header": "TROISIÈME PARTIE",
         "body": "DES DIFFÉRENTES MANIÈRES\nDE TROMPER LES PARADES SIMPLES\n\n"
                  "Étant engagé en quarte.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[0]["header"] == ""
    assert parsed[0]["body"].startswith("TROISIÈME PARTIE\n\nDES DIFFÉRENTES")


def test_reconcile_headers_strips_leaked_folio_glued_to_header():
    # Real Gomard bug: a malformed-VLM-response page (no scaffold at all)
    # whose body opens with "26: INTRODUCTION." -- the leaked printed
    # folio glued straight onto the header text with a colon, no space.
    # The whole line is title-shaped (letters-only uppercase ratio
    # ignores the digits/colon) so it gets lifted as one unit, folio
    # prefix and all. Only strips when what's left is itself confirmed.
    parsed = (
        [{"header": "INTRODUCTION.", "body": "p" + str(i), "figures": []}
         for i in range(3)]
        + [{"header": "26: INTRODUCTION.", "body": "prose.", "figures": []}]
    )
    reconcile_headers(parsed)
    assert parsed[3]["header"] == "INTRODUCTION."


def test_reconcile_headers_leaked_folio_strip_requires_confirmed_remainder():
    # Must not fire on an ordinary heading that happens to start with a
    # number for some unrelated reason -- only when what's left IS a
    # confirmed header.
    parsed = [{"header": "3 MUSKETEERS RETURN", "body": "prose.", "figures": []}]
    reconcile_headers(parsed)
    assert parsed[0]["header"] == "3 MUSKETEERS RETURN"


def test_reconcile_headers_does_not_promote_glossary_headword():
    # A mixed-case "Headword. — definition" opening line -- even if it's
    # the first thing on the page -- is NOT a section title, so the
    # promotion path must never turn the glossary text ITSELF into a
    # header value (would misfile every glossary entry that happens to
    # start a page as a running head). It may still legitimately inherit
    # the surrounding confirmed "FLEURET" via the separate nearest-
    # confirmed-header gap fill -- that's a different, correct mechanism
    # (real book pages don't go headerless just because a glossary entry
    # happens to open them).
    parsed = [
        {"header": "FLEURET", "body": "x", "figures": []},
        {"header": "FLEURET", "body": "y", "figures": []},
        {"header": "",
         "body": "Croisé. — Parade qui consiste à s'emparer du fer.",
         "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "FLEURET"


def test_reconcile_headers_reorders_swapped_two_part():
    # Kirchhoffer "FLEURET / LA MISE EN GARDE" plate run: some leaves read
    # the two-part head order-swapped and without the tab
    # ("LA MISE EN GARDE FLEURET" instead of "FLEURET\tLA MISE EN
    # GARDE"). FLEURET is confirmed (repeats dozens of times) elsewhere
    # in the book. 2026-10-07 review, scans 16/17: the book PRINTS the
    # halves on alternate sides (left-hand pages "LA MISE EN GARDE ...
    # FLEURET"), so the head is split at the root but keeps its order.
    parsed = (
        [{"header": "FLEURET", "body": "p" + str(i), "figures": []} for i in range(4)]
        + [{"header": "FLEURET\tLA MISE EN GARDE", "body": "", "figures": []},
           {"header": "LA MISE EN GARDE FLEURET", "body": "", "figures": []}]
    )
    reconcile_headers(parsed)
    assert parsed[4]["header"] == "FLEURET\tLA MISE EN GARDE"
    assert parsed[5]["header"] == "LA MISE EN GARDE\tFLEURET"


def test_reconcile_headers_reorders_even_when_swap_repeats_identically():
    # The actual Kirchhoffer bug: "LA MISE EN GARDE FLEURET" is read the
    # SAME (wrong) way on >=2 leaves, so it satisfies its OWN count>=2
    # confirmation threshold as an accidental standalone root -- which
    # used to skip the reorder check entirely (it looked "confirmed").
    parsed = (
        [{"header": "FLEURET", "body": "p" + str(i), "figures": []} for i in range(6)]
        + [{"header": "LA MISE EN GARDE FLEURET", "body": "", "figures": []},
           {"header": "LA MISE EN GARDE FLEURET", "body": "", "figures": []}]
    )
    reconcile_headers(parsed)
    # split at the root, in the printed order (see the test above)
    assert parsed[6]["header"] == "LA MISE EN GARDE\tFLEURET"
    assert parsed[7]["header"] == "LA MISE EN GARDE\tFLEURET"


def test_reconcile_headers_swap_reorder_skips_bare_title_leaf():
    # Real Prévost bug: a half-title page's own body-less HEADER is the
    # book's OWN title, "L'Escrime et le Duel" -- coincidentally ending
    # in "le Duel", which the book's UNRELATED later duel chapter uses as
    # its own confirmed running head ("LE DUEL."). The old reorder check
    # had no way to tell that apart from a genuine swapped running head
    # (Kirchhoffer FLEURET, above) and produced a nonsense reversed split
    # ("LE DUEL." / "L'Escrime et"). The leftover chunk here isn't
    # header-shaped (lowercase "et", apostrophe-elided "L'Escrime") --
    # reject the reorder, and since there's no body under it either and
    # the whole phrase isn't itself confirmed, it's a title-only leaf:
    # route it to body untouched instead of leaving it as a header. The
    # confirmed "LE DUEL." run sits far away (a later chapter, well
    # outside _MAX_GAP) -- as it does in the real book -- so the later
    # gap-fill pass can't re-inherit it back onto the title leaf.
    parsed = (
        [{"header": "L'Escrime et le Duel", "body": "", "figures": []}]
        + [{"header": "", "body": "front matter " + str(i), "figures": []}
           for i in range(10)]
        + [{"header": "LE DUEL.", "body": "p" + str(i), "figures": []} for i in range(3)]
    )
    reconcile_headers(parsed)
    assert parsed[0]["header"] == ""
    assert parsed[0]["body"] == "L'Escrime et le Duel"


def test_reconcile_headers_clears_gap_filled_header_on_split_title_page():
    # Real Prévost bug: the book's own confirmed running head appears
    # split across the top TWO lines of body on its opening page ("page
    # [1]" -- native HEADER: none), followed by the chapter's own title
    # on a third line. Gap-fill (from the confirmed neighbour just after
    # it) fills the header anyway, producing a small running-head bar
    # duplicating the book's own grand opening title. Only the two split
    # lines TOGETHER reconstruct the confirmed root -- clear the header.
    # Body uses a curly apostrophe, the confirmed header a straight one
    # (both real, page-to-page OCR variance) -- must still match.
    parsed = (
        [{"header": "", "body": "THÉORIE PRATIQUE\nDE L’ESCRIME\n\nL'HISTOIRE DE L'ESCRIME\n\nprose.",
          "figures": []}]
        + [{"header": "THÉORIE PRATIQUE DE L'ESCRIME.", "body": "p" + str(i), "figures": []}
           for i in range(3)]
    )
    reconcile_headers(parsed)
    assert parsed[0]["header"] == ""
    assert parsed[0]["body"].startswith("THÉORIE PRATIQUE\nDE L’ESCRIME")


def test_reconcile_headers_split_title_guard_ignores_ordinary_chapter_opener():
    # Must NOT fire on the extremely common ordinary case: a real running
    # head plus a genuinely different, unrelated two-line chapter title
    # -- only an EXACT reconstruction of the confirmed root triggers it.
    parsed = (
        [{"header": "THÉORIE PRATIQUE DE L'ESCRIME.",
          "body": "DE LA RIPOSTE\nET DE LA CONTRE-RIPOSTE\n\nprose.", "figures": []}]
        + [{"header": "THÉORIE PRATIQUE DE L'ESCRIME.", "body": "p" + str(i), "figures": []}
           for i in range(3)]
    )
    reconcile_headers(parsed)
    assert parsed[0]["header"] == "THÉORIE PRATIQUE DE L'ESCRIME."


def test_reconcile_headers_sandwich_interpolation():
    # A single page with no header at all, and nothing in its body to
    # lift, sandwiched between two pages that both already carry the
    # same confirmed header -> inherits it (Kirchhoffer ÉPÉE src 27/30,
    # Gomard PRÉFACE. src 13 -- an isolated single-page OCR miss inside
    # an otherwise heavily-confirmed run).
    parsed = [
        {"header": "ÉPÉE", "body": "a", "figures": []},
        {"header": "ÉPÉE", "body": "b", "figures": []},
        {"header": "", "body": "continues mid-sentence, no title here", "figures": []},
        {"header": "ÉPÉE", "body": "d", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == "ÉPÉE"


def test_reconcile_headers_sandwich_interpolation_needs_agreement():
    # Neighbours disagree (one of them is itself a one-off subsection
    # opener, not the parent section's running head) -> the strict
    # sandwich rule (both neighbours must already agree) correctly
    # declines. This is the real Kirchhoffer src 30 shape: sandwiched
    # between "PARADES ET RIPOSTES" and "CONTRE LE BRAS TENDU", each a
    # one-page interlude read natively on exactly one page, neither
    # independently confirmed. Visual check against the scan showed src
    # 30's real header reverts to the parent "ÉPÉE" -- caught by a
    # separate, later mechanism (nearest-CONFIRMED-header search, not
    # this strict immediate-neighbour rule), which is why the page ends
    # up with a header at all despite this rule declining.
    parsed = [
        {"header": "ÉPÉE", "body": "a0", "figures": []},
        {"header": "ÉPÉE", "body": "a1", "figures": []},   # ÉPÉE confirmed
        {"header": "PARADES ET RIPOSTES", "body": "b", "figures": []},
        {"header": "", "body": "continues mid-sentence, no title here", "figures": []},
        {"header": "CONTRE LE BRAS TENDU", "body": "d", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[3]["header"] == "ÉPÉE"   # nearest-confirmed fallback, not the strict sandwich rule


def test_reconcile_headers_gap_fill_prefers_nearer_confirmed():
    # When the nearest-confirmed search could reach a confirmed header in
    # either direction, it takes whichever is CLOSER -- here the backward
    # confirmed root ("FLEURET") is 2 pages off (behind a one-off), while
    # the forward confirmed root ("ÉPÉE") is only 1 page off.
    parsed = [
        {"header": "FLEURET", "body": "a0", "figures": []},
        {"header": "FLEURET", "body": "a1", "figures": []},   # FLEURET confirmed, 2 away
        {"header": "ONE-OFF INTERLUDE", "body": "b", "figures": []},
        {"header": "", "body": "gap", "figures": []},
        {"header": "ÉPÉE", "body": "c0", "figures": []},
        {"header": "ÉPÉE", "body": "c1", "figures": []},   # ÉPÉE confirmed, 1 away
    ]
    reconcile_headers(parsed)
    assert parsed[3]["header"] == "ÉPÉE"


def test_reconcile_headers_gap_fill_does_not_cascade():
    # Real Gomard bug: a genuine confirmed header ("TABLE DES MATIÈRES.")
    # near a long run of otherwise-blank plate leaves propagated across
    # the ENTIRE ~54-page run, far past the intended gap cap, because the
    # search used to look at LIVE (already gap-filled) neighbours -- once
    # page N got wrongly filled, page N+4 could reach page N as if it
    # were a genuine anchor, chaining indefinitely. The fix searches from
    # a fixed snapshot of the ORIGINAL confirmed headers only, so a fill
    # never feeds another fill. Build a run of 10 blank pages after one
    # confirmed header -- only the first _MAX_GAP (4) should fill.
    parsed = (
        [{"header": "TABLE DES MATIÈRES.", "body": "a0", "figures": []},
         {"header": "TABLE DES MATIÈRES.", "body": "a1", "figures": []}]  # confirmed
        + [{"header": "", "body": f"blank{i}", "figures": []} for i in range(10)]
    )
    reconcile_headers(parsed)
    filled = [i for i, p in enumerate(parsed) if (p.get("header") or "").strip()]
    # indices 0,1 are the originals; only within _MAX_GAP (4) of index 1
    # should fill (indices 2-5), never marching further down the run
    assert filled == [0, 1, 2, 3, 4, 5], filled
    for i in range(6, 12):
        assert parsed[i]["header"] == "", (i, parsed[i]["header"])


def test_reconcile_headers_skips_genuinely_blank_leaf():
    # Real Prévost example: several leaves before "PREMIÈRE PARTIE"
    # begins are genuinely blank in the scan -- no header, no body text,
    # no figure, just faint digitisation specks (confirmed by rendering
    # the actual page). Unlike a plate page (no body text, but IS a real
    # printed page that typically still carries the running head), a
    # truly blank leaf has nothing printed on it at all -- neither
    # sandwich interpolation nor the nearest-confirmed gap fill should
    # ever assign it a header.
    parsed = [
        {"header": "ÉPÉE", "body": "a0", "figures": []},
        {"header": "ÉPÉE", "body": "a1", "figures": []},   # confirmed
        {"header": "", "body": "", "figures": []},          # genuinely blank leaf
        {"header": "ÉPÉE", "body": "c0", "figures": []},
        {"header": "ÉPÉE", "body": "c1", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == ""


def test_reconcile_headers_skips_blank_leaf_with_literal_none_body():
    # The real Prévost bug: body isn't an empty string at this stage, it's
    # the literal raw VLM sentinel "none" (from "BODY_TEXT: none"),
    # un-cleaned until later in the pipeline -- a blank check looking
    # only for an empty string missed it entirely, and the page still
    # got a header assigned.
    parsed = [
        {"header": "ÉPÉE", "body": "a0", "figures": []},
        {"header": "ÉPÉE", "body": "a1", "figures": []},   # confirmed
        {"header": "", "body": "none", "figures": []},      # genuinely blank leaf
        {"header": "ÉPÉE", "body": "c0", "figures": []},
        {"header": "ÉPÉE", "body": "c1", "figures": []},
    ]
    reconcile_headers(parsed)
    assert parsed[2]["header"] == ""


def test_fold_caption_header_into_figure():
    parsed = [{"header": "PARADE DE TIERCE.", "body": "",
               "figures": [{"kind": "plate", "caption": ""}]}]
    fold_caption_header_into_figure(parsed)
    assert parsed[0]["header"] == ""
    assert parsed[0]["figures"][0]["caption"] == "PARADE DE TIERCE"


def test_fold_caption_header_keeps_real_running_head():
    parsed = [{"header": "DES PARADES", "body": "long body " * 40,
               "figures": [{"kind": "inset", "caption": "Fig. 3"}]}]
    fold_caption_header_into_figure(parsed)
    assert parsed[0]["header"] == "DES PARADES"


def test_fold_caption_header_into_body_when_no_figure_flagged():
    # Real Gomard example: the VLM missed flagging the illustration
    # entirely (no FIGURES: block at all), so the existing fold-into-
    # caption path (which requires a figure already present) never ran,
    # leaving "Planche V." stuck as a running head. A plate-number header
    # reads as a caption either way -- review feedback: put it in body,
    # not the header bar, regardless of whether a figure got flagged.
    parsed = [{"header": "Planche V.",
               "body": "Coup tiré en botte de prime paré par la prime.",
               "figures": []}]
    fold_caption_header_into_figure(parsed)
    assert parsed[0]["header"] == ""
    assert parsed[0]["body"].startswith("Planche V.\n\nCoup tiré")


def test_drop_scan_apparatus():
    parsed = [{"header": "Insufficient contrast", "body": "", "figures": []},
              {"header": "Bibliothèque Larousse 15720", "body": "", "figures": []}]
    drop_scan_apparatus(parsed)
    assert parsed[0]["header"] == "" and parsed[1]["header"] == ""


def test_parse_two_part_header():
    raw = "PAGE_NUMBER: 53\nHEADER: SABRE     ATTACK AND PARRY\nBODY_TEXT:\ntext"
    assert parse_vlm_response(raw)["header"] == "SABRE\tATTACK AND PARRY"


def test_reconcile_headers_two_part_root_survives():
    # SABRE is a running head on many pages; each per-page right half is
    # unique. Keying the count on the whole "SABRE\tX" string demoted every
    # plate-page header (batch-2 regression). Key on the LEFT root instead.
    parsed = (
        [{"header": "SABRE", "body": "p" + str(i), "figures": []} for i in range(4)]
        + [{"header": "SABRE\tCORPS A CORPS", "body": "", "figures": []},
           {"header": "SABRE\tCOUP D'ARRÊT", "body": "", "figures": []},
           {"header": "DES CONTRES", "body": "one-off", "figures": []}]
    )
    reconcile_headers(parsed)
    assert parsed[4]["header"] == "SABRE\tCORPS A CORPS"   # kept (root repeats)
    assert parsed[5]["header"] == "SABRE\tCOUP D'ARRÊT"    # kept
    assert parsed[6]["header"] == "DES CONTRES" and parsed[6]["body"] == "one-off"


def test_reconcile_page_numbers_blanks_seesaw_run():
    # 16 .. (5 unnumbered leaves) .. 17 : more leaves than the folio gap
    # -> blank them, don't fabricate [17][18][19][20][13].
    out = reconcile_page_numbers(["16", "", "", "", "", "", "17"])
    assert out[0] == "16" and out[-1] == "17"
    assert out[1:-1] == ["", "", "", "", ""]


def test_capitalize_definition_entries():
    assert _capitalize_definition_entries(
        "<i>riposte</i>. — The riposte is the blow after the parry.") \
        == "<i>Riposte</i>. — The riposte is the blow after the parry."
    assert _capitalize_definition_entries(
        "coup d'arrêt. — A stop hit.") == "Coup d'arrêt. — A stop hit."
    # a long lead-in before ". —" is a sentence, not a headword: leave it
    src = "he parried and then, after a pause. — well, it happened."
    assert _capitalize_definition_entries(src) == src


def test_clean_caption_strips_model_note():
    got = _clean_caption(
        "STOP-THRUST TO THE CHEST. (NOTE: THERE APPEARS TO BE AN ERROR IN "
        "THE ORIGINAL TEXT, AS THE PHRASE IS AMBIGUOUS.) GIVEN THE CRITICAL "
        "RULES, THE TRANSLATION SHOULD ADHERE TO THE TEXT, THUS: STOP-THRUST.")
    assert got == "STOP-THRUST TO THE CHEST."


def test_recover_plate_caption_from_fig_line():
    parsed = [{"page_raw": "24", "header": "", "figures": [],
               "body": "Fig. 1. — LA GARDE D'ÉPÉE. — Professor Bouché."}]
    recover_plate_captions(parsed)
    assert parsed[0]["figures"] and parsed[0]["figures"][0]["kind"] == "plate"
    assert "LA GARDE" in parsed[0]["figures"][0]["caption"]
    assert parsed[0]["body"] == ""


def test_recover_plate_caption_skips_duplicate_of_neighbour():
    parsed = [
        {"page_raw": "42", "header": "", "body": "",
         "figures": [{"kind": "plate", "caption": "Fig. 1. — LA GARDE D'ÉPÉE. — Professor Bouché."}]},
        {"page_raw": "24", "header": "", "figures": [],
         "body": "Fig. 1. — LA GARDE D'ÉPÉE. — Professor Bouché."},
    ]
    recover_plate_captions(parsed)
    assert parsed[1]["figures"] == []          # neighbour already has it
    assert parsed[1]["body"] != ""


def test_recover_plate_caption_borrows_from_short_neighbour():
    parsed = [
        {"page_raw": "", "header": "", "figures": [], "body": "Parade de quarte."},
        {"page_raw": "", "header": "PARADE DE SECONDE.", "body": "",
         "figures": [{"kind": "plate", "caption": ""}]},
    ]
    recover_plate_captions(parsed)
    assert parsed[1]["figures"][0]["caption"] == "Parade de quarte."


def test_recover_plate_caption_guard_skips_long_prose_neighbour():
    # (P-review, Prévost pdf 56) a neighbour whose body is a full
    # paragraph of prose that merely OPENS with a caption-shaped
    # sub-heading must not donate that line as if it were a plate's own
    # caption -- it produced "PARADE DE SECONDE — Parade de quarte"
    # instead of just "Parade de seconde", merging an unrelated parry's
    # inline sub-heading into this plate's caption. Only a genuinely
    # short, caption-only neighbour page (previous test) may donate.
    long_body = (
        "Parade de quarte. Placer la main à gauche, le pouce en dessus, "
        "le coude près du corps, la pointe à gauche, à la hauteur des "
        "yeux et légèrement en dehors de la ligne, en appuyant sur le "
        "fer de l'adversaire, sans quoi la parade serait incomplète et "
        "manquerait totalement de sécurité pour le tireur qui l'exécute, "
        "ce qui serait fort regrettable pour un débutant en escrime.")
    assert len(long_body.split()) > 40
    parsed = [
        {"page_raw": "", "header": "", "figures": [], "body": long_body},
        {"page_raw": "", "header": "PARADE DE SECONDE.", "body": "",
         "figures": [{"kind": "plate", "caption": ""}]},
    ]
    recover_plate_captions(parsed)
    assert parsed[1]["figures"][0]["caption"] == ""


def test_repair_source_ocr_misreads_consultes_pas_par():
    # 'PAR' (by) misread as 'PAS' (not) -- Gomard's bibliography running
    # head, which the translator then faithfully rendered as a false
    # negation ("NOT consulted by the author"). Case-preserving: the
    # running head is ALL CAPS, only the one word swaps.
    parsed = [{"header": "CONSULTÉS PAS L'AUTEUR.", "body": "royale de Paris."}]
    repair_source_ocr_misreads(parsed)
    assert parsed[0]["header"] == "CONSULTÉS PAR L'AUTEUR."
    # a real sentence using "pas" as a negation elsewhere is untouched
    parsed2 = [{"header": "", "body": "Il ne pare pas l'attaque."}]
    repair_source_ocr_misreads(parsed2)
    assert parsed2[0]["body"] == "Il ne pare pas l'attaque."


def test_repair_source_ocr_misreads_plonche_planche():
    # Real Gomard example: "Plonche XIX." (A/O misread) translates as
    # "Plunge XIX." since it's not a real French word -- the translator
    # treats it as one anyway. Every other correctly-spelled "Planche N."
    # header in the same book translates fine; this is a one-leaf miss.
    parsed = [{"header": "Plonche XIX.", "body": "x"}]
    repair_source_ocr_misreads(parsed)
    assert parsed[0]["header"] == "Planche XIX."


def test_repair_source_ocr_misreads_glossary_headwords():
    # 2026-10-13: glossary headwords are kept in the original in the
    # English, so their misreads show; each checked against the scan
    parsed = [{"header": "", "body": "Rompire la mesure. — S'éloigner.\nS'écraiser, se dit d'un tireur"},
              {"header": "", "body": "Frave, è lo sviluppo alternativo\nla Frave del libro"}]
    repair_source_ocr_misreads(parsed)
    assert parsed[0]["body"] == "Rompre la mesure. — S'éloigner.\nS'écraser, se dit d'un tireur"
    assert parsed[1]["body"] == "Frase, è lo sviluppo alternativo\nla Frave del libro"


def test_phrase_repairs_translated_by():
    assert _phrase_repairs("Translated by Prévost and Jollivet") \
        == "By Prévost and Jollivet"
    # a real sentence is untouched
    assert _phrase_repairs("Translated by hand, the manuscript survives.") \
        == "Translated by hand, the manuscript survives."


def test_fix_known_garbles_thust_slash_plank():
    # Real Gomard bugs (batch-2 pass 8): repeatable model misspelling
    # "THUST" (headers and body), the glossary's "thrust/hit" copied
    # verbatim, and planche -> "plank" (carpentry) instead of plate.
    assert fix_known_garbles("CHOICE OF THE THUST") == "CHOICE OF THE THRUST"
    assert fix_known_garbles("simple thusts drawn") == "simple thrusts drawn"
    assert fix_known_garbles("FOR SIMPLE THROUGHS DRAWN") == "FOR SIMPLE THRUSTS DRAWN"
    assert fix_known_garbles("OF THE BLOW AND THE THRUST/HIT.") \
        == "OF THE BLOW AND THE THRUST."
    assert fix_known_garbles("PLANKS.\n\nPLANK I.", "DES PLANCHES.\n\nPLANCHE Ier.") \
        == "PLATES.\n\nPLATE I."
    # no "planche" in the source -> a real plank is left alone
    assert fix_known_garbles("a plank of oak", "une planche") != "a plank of oak"
    assert fix_known_garbles("a plank of oak", "une poutre") == "a plank of oak"
    # "thrust" itself untouched
    assert fix_known_garbles("the straight thrust") == "the straight thrust"


def test_harmonize_body_title_with_header():
    # Real Prévost bug (src 21 + "OF/ON THE COUNTER-RIPOSTE"): header and
    # body title translated independently, different wording. And Gomard
    # pdf 158/164: a body title restored to extracted.txt after the page
    # was translated -> translation has no title line; insert it.
    import json, tempfile, os
    SEP = "\n\x1e\n"
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/intermediate")
        ex = ["PAGE_NUMBER: 21\nHEADER: DE LA MANIÈRE DE SE RELEVER.\nBODY_TEXT:\n"
              "DE LA MANIÈRE DE SE RELEVER.\n\nReplier le bras droit.",
              "PAGE_NUMBER: 140\nHEADER: DU COUP ET DE LA BOTTE.\nBODY_TEXT:\n"
              "DU COUP ET DE LA BOTTE.\n\nLe coup est l'ensemble des mouvements.",
              "PAGE_NUMBER: 141\nHEADER: DU COUP ET DE LA BOTTE.\nBODY_TEXT:\n"
              "Suite du texte."]
        tr = ["METHOD OF STANDING UP.\n\nFold the right arm.",
              "The thrust is the set of movements of the attack. It is long.",
              "Continuation of the text."]
        open(f"{d}/intermediate/extracted.txt", "w").write(SEP.join(ex))
        open(f"{d}/intermediate/translation.txt", "w").write(SEP.join(tr))
        json.dump({"DE LA MANIÈRE DE SE RELEVER.": "ON THE WAY OF RISING TO ONE'S FEET.",
                   "DU COUP ET DE LA BOTTE.": "OF THE THRUST AND THE HIT."},
                  open(f"{d}/intermediate/headers.json", "w"))
        assert harmonize_titles_with_headers(d) == 2
        out = open(f"{d}/intermediate/translation.txt").read().split("\x1e")
        assert out[0].strip().startswith("ON THE WAY OF RISING TO ONE'S FEET.\n\nFold")
        assert out[1].strip().startswith("OF THE THRUST AND THE HIT.\n\nThe thrust is")
        assert out[2].strip() == "Continuation of the text."      # no body title -> untouched
        assert harmonize_titles_with_headers(d) == 0             # idempotent


def test_two_column_lesson_drawn_as_a_table():
    # Barbasetti's «Esempi» (A | B), Masiello's master | pupil: the OCR reads
    # one column after the other, so the English gave each fencer's lines in
    # turn. Rebuilt from the scan's positions as a table, rows as printed
    import importlib, re
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz           # the real library: runs in the image
    except ImportError:
        return
    C = importlib.import_module("_columns")
    doc = fitz.open()
    pg = doc.new_page(width=500, height=800)
    put = lambda x, y, t: pg.insert_text((x, y), t, fontsize=9)
    put(210, 100, "IX. ESEMPIO")
    put(60, 130, "Sta in una posizione qualunque"); put(290, 130, "Sta in linea")
    put(290, 150, "Cerca indovinare la parata che va ad eseguire")
    put(60, 175, "Interrompe le azioni di finta cambiando le parate")
    put(210, 210, "X. ESEMPIO")
    put(60, 240, "Sta in una posizione qualunque"); put(290, 240, "Sta in atteggiamento d'attacco")
    put(290, 260, "Lancia la botta con proposito deliberato di parare")
    put(60, 285, "Para e risponde con la massima velocità sulla linea")
    pg.draw_line((270, 120), (270, 300), width=0.8)          # the column rule the book prints
    boxes = [["text", 0.9, [0.11, 0.15, 0.48, 0.23]], ["text", 0.9, [0.57, 0.15, 0.95, 0.2]],
             ["text", 0.9, [0.11, 0.29, 0.48, 0.37]], ["text", 0.9, [0.57, 0.29, 0.95, 0.34]],
             ["section_header", 0.8, [0.41, 0.11, 0.56, 0.13]], ["section_header", 0.8, [0.41, 0.25, 0.56, 0.27]]]
    src = ("Sta in una posizione qualunque\nInterrompe le azioni di finta cambiando le parate\n"
           "Sta in una posizione qualunque\nPara e risponde con la massima velocità sulla linea\n"
           "IX. ESEMPIO\nSta in linea\nCerca indovinare la parata che va ad eseguire\n"
           "X. ESEMPIO\nSta in atteggiamento d'attacco\nLancia la botta con proposito deliberato di parare")
    en = ("Stands in any position\nInterrupts the feint actions by changing the parries\n"
          "Stands in any position\nParries and ripostes with the greatest speed on the line\n"
          "IX. EXAMPLE\nStands in line\nSeeks to guess the parry that the opponent is going to execute\n"
          "X. EXAMPLE\nStands in attitude of attack\nLaunches the thrust with the deliberate purpose of parrying")
    out = C.column_tables(en, src, pg, boxes)
    # the columns' widths as printed: the left from where its lines start
    # (0.12) to the rule (0.54), the right from the rule to its lines' end
    assert out.count('\x00TABLE<table data-split="0.49">') == 2, (C.SKIP, out)
    assert out.count("IX. EXAMPLE") == 1 and out.index("IX. EXAMPLE") < out.index("X. EXAMPLE")
    first = re.search(r"<table[^>]*>(.*?)</table>", out).group(1)
    assert first.startswith("<tr><td>Stands in any position</td><td>Stands in line</td></tr>"), first
    assert "<tr><td></td><td>Seeks to guess" in first             # B's next line before A's, as printed
    assert first.index("Seeks to guess") < first.index("Interrupts the feint")
    # a list of names in two columns (Blengini pdf 134): left as it is
    names = en.replace("Stands in any position", "ALBERTO MARCHIONNI").replace("Stands in line", "LICURGO CAVALLI")
    names = re.sub(r"(?m)^(?!IX|X\.).{20,}$", "GAETANO SIMONETTA", names)
    assert C.column_tables(names, src, pg, boxes) == names
    # line counts that differ: left as it is
    assert C.column_tables(en + "\nOne more line.", src, pg, boxes) == en + "\nOne more line."


def test_two_column_lesson_labels_and_page_turn():
    # Masiello pdf 599-600 (2026-11-13): «Maestro.» / «Allievo.» each centred
    # over its column on one line (the text layer's box for «Maestro.» runs
    # far past the word); «Si eseguisce … in due tempi:» spaced across both
    # columns; and a table run on from the page before, one line on a side
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz           # the real library: runs in the image
    except ImportError:
        return
    C = importlib.import_module("_columns")
    boxes = [["text", 0.9, [0.11, 0.38, 0.40, 0.41]], ["text", 0.9, [0.57, 0.38, 0.95, 0.43]],
             ["text", 0.9, [0.11, 0.45, 0.40, 0.48]], ["text", 0.9, [0.57, 0.45, 0.95, 0.50]]]
    doc = fitz.open()
    pg = doc.new_page(width=500, height=800)
    put = lambda x, y, t: pg.insert_text((x, y), t, fontsize=9)
    put(60, 270, "Si eseguisce"); put(290, 270, "in due tempi:")
    put(100, 290, "Maestro."); put(340, 290, "Allievo.")
    put(60, 315, "Legherà di terza."); put(290, 315, "Dalla guardia di terza svincolerà il ferro")
    put(290, 335, "e accennerà una sciabolata di coupé.")
    put(60, 370, "Parerà sesta."); put(290, 370, "Evitando la parata colpirà l'avversario")
    put(290, 390, "alla guancia destra od al fianco.")
    src = ("Si eseguisce in due tempi:\nMAESTRO.\nLegherà di terza.\nParerà sesta.\nALLIEVO.\n"
           "Dalla guardia di terza svincolerà il ferro e accennerà una sciabolata di coupé.\n"
           "Evitando la parata colpirà l'avversario alla guancia destra od al fianco.")
    en = ("It is executed in two tempi:\nMAESTRO.\nHe will engage in terza.\nHe will parry sesta.\nSTUDENT.\n"
          "From the guard of terza he will disengage his blade and indicate a cut of coupé.\n"
          "Avoiding the parry he will hit the opponent on the right cheek or on the flank.")
    out = C.column_tables(en, src, pg, boxes)
    # the intro above the table, the labels its header row
    assert "<tr><th>MAESTRO.</th><th>STUDENT.</th></tr>" in out, (C.SKIP, out)
    assert out.index("It is executed in two tempi:") < out.index("<table")
    assert "<tr><td>He will engage in terza.</td><td>From the guard" in out, out
    assert "<tr><td>He will parry sesta.</td><td>Avoiding the parry" in out, out
    # the next page opens in the table: one Maestro line beside two of the pupil's
    doc2 = fitz.open()
    p2 = doc2.new_page(width=500, height=800)
    put2 = lambda x, y, t: p2.insert_text((x, y), t, fontsize=9)
    put2(290, 90, "quarta, svincolerà il proprio ferro da quello avverso.")
    put2(60, 115, "Parerà quinta."); put2(290, 115, "Eviterà il contatto del ferro nemico e colpirà")
    put2(290, 135, "l'avversario alla guancia sinistra o al petto.")
    put2(60, 200, "Tutte le azioni già accennate possono risolversi al braccio, e non occorre avanzare la gamba.")
    b2 = [["text", 0.9, [0.11, 0.125, 0.40, 0.15]], ["text", 0.9, [0.57, 0.10, 0.95, 0.135]],
          ["text", 0.9, [0.57, 0.13, 0.95, 0.18]], ["text", 0.9, [0.11, 0.23, 0.95, 0.26]]]
    src2 = ("quarta, svincolerà il proprio ferro da quello avverso.\nParerà quinta.\n"
            "Eviterà il contatto del ferro nemico e colpirà l'avversario alla guancia sinistra o al petto.\n"
            "Tutte le azioni già accennate possono risolversi al braccio, e non occorre avanzare la gamba.")
    en2 = ("quarta, he will disengage his blade from the opponent's.\nHe will parry quinta.\n"
           "He will avoid the contact of the enemy blade and hit the opponent on the left cheek or the chest.\n"
           "All the feint actions already indicated can be resolved to the arm, and one need not advance the leg.")
    out2 = C.column_tables(en2, src2, p2, b2)
    assert "<tr><td>He will parry quinta.</td><td>He will avoid" in out2, (C.SKIP, out2)
    # a page whose passage does not open it keeps the two-lines-a-side rule
    en3 = "A paragraph of running text opens this page and is set across it.\n" + en2
    src3 = "Un paragrafo di testo corrente apre questa pagina ed è composto per tutta la sua larghezza.\n" + src2
    p2.insert_text((60, 60), "Un paragrafo di testo corrente apre questa pagina ed è composto per tutta la sua larghezza.", fontsize=9)
    assert C.column_tables(en3, src3, p2, b2 + [["text", 0.9, [0.11, 0.06, 0.95, 0.08]]]) == en3


def test_two_column_lesson_without_text_layer_from_the_boxes():
    # Masiello's foil (a photographed copy, no text layer): each source line
    # is one layout box; the OCR read some pages one column then the other,
    # some row by row (foil pdf 81, 82). Either way the same table
    import importlib, re
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz
    except ImportError:
        return
    C = importlib.import_module("_columns")
    pg = fitz.open().new_page(width=500, height=800)          # no words on it
    boxes = [["section_header", 0.7, [0.352, 0.128, 0.801, 0.174]], ["text", 0.96, [0.245, 0.201, 0.909, 0.241]],
             ["text", 0.92, [0.268, 0.27, 0.442, 0.291]], ["text", 0.97, [0.588, 0.272, 0.912, 0.427]],
             ["text", 0.91, [0.27, 0.43, 0.48, 0.448]], ["text", 0.96, [0.591, 0.434, 0.912, 0.5]],
             ["text", 0.85, [0.588, 0.272, 0.912, 0.427]]]                        # a box given twice
    h = "§ 47. — Finta di cavazione in dentro e cavazione al fianco."
    i = "Si eseguisce in due tempi dal legamento di terza dell’avversario:"
    l1, l2 = "Legherà di terza.", "Parerà mezzocerchio."
    r1 = ("Fingerà una cavazione al petto, in dentro, inclinando leggermente il corpo in avanti, battendo "
          "contemporaneamente il piede destro, ed avvicinando la punta della propria spada al petto dell’avversario.")
    r2 = "Eseguirà immediatamente la cavazione al fianco, evitando la parata di mezzocerchio."
    E = {h: "§ 47. — Feint of <i>cavazione</i> on the inside and <i>cavazione</i> to the flank.",
         i: "It is executed in two tempi from the engagement of <i>terza</i> of the opponent:",
         l1: "Engage in <i>terza</i>.", l2: "Parry half-circle.",
         r1: ("Indicate a <i>cavazione</i> to the chest, on the inside, inclining the body slightly forward, stamping "
              "the right foot at the same time, and bringing the point of his own sword to the chest of the opponent."),
         r2: "He will immediately execute the <i>cavazione</i> to the flank, avoiding the parry of half-circle."}
    for order in ([h, i, l1, l2, r1, r2], [h, i, l1, r1, l2, r2]):
        out = C.column_tables("\n".join(E[k] for k in order), "\n".join(order), pg, boxes)
        rows = re.findall(r"<tr>(.*?)</tr>", out)
        assert len(rows) == 2 and rows[0].startswith("<td>Engage in <i>terza</i>.</td><td>Indicate"), (C.SKIP, out)
        assert rows[1].startswith("<td>Parry half-circle.</td><td>He will immediately"), rows
        # no rule on this page: set just before the right column (0.583)
        assert 'data-split="0.49"' in out and out.index("§ 47.") < out.index("It is executed") < out.index("\x00TABLE")
    # a line the boxes do not account for: left as it is
    en = "\n".join(E[k] for k in (h, i, l1, l2, r1, r2)) + "\nOne more line."
    assert C.column_tables(en, "\n".join((h, i, l1, l2, r1, r2, "Un'altra riga.")), pg, boxes) == en


def test_table_at_the_foot_of_a_sheet_goes_to_the_next():
    # a table that did not fit in the space left on a sheet was skipped --
    # the text after it went on without it (Barbasetti pdf 119: the II and
    # III «Esercizi» lost). With the column's top given, it comes back for
    # the next sheet; one too big for any sheet is still skipped
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz
    except ImportError:
        return
    R = importlib.import_module("_render")
    rows = "".join(f"<tr><td>Parries quarta {k}</td><td>Threatens a straight thrust {k}</td></tr>" for k in range(12))
    tab = R.Line(table=f"<table>{rows}</table>")
    after = R.layout("III. EXERCISE.", 400, 10)
    pg = fitz.open().new_page(width=612, height=792)
    left, _ = R.draw(pg, (50, 700, 450, 760), [tab] + after, 10, fresh_top=50)
    assert left and left[0].table, "the table must come back for the next sheet"
    left, _ = R.draw(pg, (50, 700, 450, 760), [tab] + after, 10)
    assert not left or not left[0].table          # step 4's behaviour, unchanged
    huge = R.Line(table="<table>" + rows * 40 + "</table>")
    left, _ = R.draw(pg, (50, 700, 450, 760), [huge], 10, fresh_top=50)
    assert not left                               # too big for any sheet: skipped as before


def test_untranslated_table_drawn_from_its_scan_box():
    # Kirchhoffer pdf 75: the order of bouts the OCR could not read was left
    # out of the English-only PDF altogether; it is drawn from the scan,
    # cropped to its own box (the scoring table above has English)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    R = importlib.import_module("_render")
    boxes = [["table", 0.66, [0.21, 0.446, 0.878, 0.816]], ["picture", 0.75, [0.21, 0.446, 0.878, 0.816]],
             ["table", 0.52, [0.198, 0.115, 0.863, 0.409]], ["table", 0.3, [0.1, 0.9, 0.2, 0.95]]]
    assert R.untranslated_table_crops(boxes, ["<table>…</table>", None]) == [(0.446, 0.816, 0.21, 0.878)]
    assert R.untranslated_table_crops(boxes, ["<table>…</table>", "<table>…</table>"]) == []
    assert len(R.untranslated_table_crops(boxes, [])) == 2


def test_heading_levels_parts_and_chapters_set_larger():
    # parts and chapters were one more body-size line; they are set larger
    # (roman capitals, as the books print them), a chapter's own title with
    # it, centred even in a book that sets its other headings flush left
    # (Danet «CHAPITRE II. / DE LA MARCHE.»); a numbered section under a
    # chapter stays a section (Barbasetti «14. Inviti»)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return
    R = importlib.import_module("_render")
    lv = R.heading_level
    assert [lv(t) for t in ("FIRST PART", "PART II.", "BOOK III", "SEVENTH CHAPTER.", "CHAPTER IV.", "PREFACE.")] == [1, 1, 1, 2, 2, 2]
    assert [lv(t) for t in ("§ 47. — Feint of cavazione", "OF THE COUNTERS", "PARTS OF THE SWORD", "Part of the blade")] == [3, 3, 3, 3]
    prose = "To march toward one's opponent, or, which is the same, to close the measure, is to step forward."
    lines = lambda t, c: [ln for ln in R.layout(t, 400, 10, paras="indented", centre=c) if not ln.gap]
    out = lines(f"CHAPTER II.\n\x04OF THE MARCH.\n\n{prose}", False)
    assert [round(ln.scale, 2) for ln in out[:2]] == [1.2, 1.2] and out[0].indent > 100 and out[1].indent > 100, out
    assert out[2].scale == 1.0
    out = lines(f"PART II.\n\nCHAPTER III.\n\n14. Invitations\n\n{prose}", True)
    assert [ln.scale for ln in out[:3]] == [1.45, 1.2, 1.0], [ln.scale for ln in out]
    # a part line's height is its size's
    assert abs(R.measure(out[:1], 10) - 10 * 1.28 * 1.45) < 0.01


def test_bold_section_headings_a_per_book_setting():
    # [book] bold_headings: a book that prints its section headings in bold
    # (Masiello 1887 «§ 4. — Posizione normale.») gets them in bold, the
    # number label in roman as printed; parts / chapters and other books as
    # before (user 2026-11-07, card lay-heading-levels B)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    R = importlib.import_module("_render")
    assert R.bold_title([("§ 4. — Normal ", 0), ("position", 1), (".", 0)]) == \
        [("§ 4. — ", 0), ("Normal ", 2), ("position", 3), (".", 2)]
    assert R.bold_title([("OF THE COUNTERS", 0)]) == [("OF THE COUNTERS", 2)]
    assert R._face(3) == R.BOLD_ITALIC and R._face(2) == R.BOLD and R._face(1) == R.ITALIC
    text = "SECOND CHAPTER\n\n§ 4. — Normal position.\n\nHe turns the right flank toward the part where the opponent stands, placing the feet."
    heads = lambda: [ln for ln in R.layout(text, 400, 10, paras="indented", centre=True) if not ln.gap][:2]
    try:
        R.BOLD_SECTIONS = True
        ch, sec = heads()
        assert not any(i & 2 for _, i in ch.spans)                       # the chapter: roman
        assert [i for t, i in sec.spans if t.strip()][0] == 0 and sec.spans[-1][1] & 2
        # a long section heading with its text right under it: a heading too
        long = ("§ 54. — Straight feint on the outside, feint of <i>cavazione</i> on the inside and "
                "<i>cavazione</i> on the outside.\nIt is executed in three tempi from the invitation of quarta:")
        out = [ln for ln in R.layout(long, 400, 10, paras="indented", centre=True) if not ln.gap]
        assert out[0].indent > 0 and out[0].spans[-1][1] & 2 and not any(i & 2 for _, i in out[-1].spans)
    finally:
        R.BOLD_SECTIONS = False
    ch, sec = heads()
    assert not any(i & 2 for _, i in sec.spans)                          # unset: as before


def test_two_column_table_keeps_the_printed_widths_at_most():
    # a lesson table (_columns) keeps the columns' widths as the book prints
    # them; the master's short commands are not squeezed by the pupil's
    # long lines (Masiello foil pdf 82: «Engage in / terza.» broke)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz
    except ImportError:
        return
    R = importlib.import_module("_render")
    long = "He will immediately execute the cavazione to the flank, avoiding the parry of half-circle, " * 3
    def first_col(tag, left="Engage in terza."):
        pg = fitz.open().new_page(width=600, height=800)
        R.draw_table(pg, (100, 100, 500, 700), f"{tag}<tr><td>{left}</td><td>{long}</td></tr></table>")
        lines = {round(w["bbox"][1]) for b in pg.get_text("dict")["blocks"] for l in b.get("lines", [])
                 for w in [l] if l["bbox"][0] < 100 + 5 and "terza" in "".join(sp["text"] for sp in l["spans"])}
        return min(r["rect"].width for r in pg.get_drawings() if r["rect"].width > 1), lines
    # the short command keeps its line, and the column is only as wide as it
    # (plus an em): at the printed split it stood far from the pupil's text
    # (Masiello 1887 / foil / sabre lesson tables, user 2026-11-07)
    w, lines = first_col('<table data-split="0.40">')
    assert 55 < w < 90 and len(lines) <= 1
    # a left column of long text is capped at the printed split
    assert abs(first_col('<table data-split="0.40">', long)[0] - 160) < 0.5
    assert first_col("<table>")[0] < 120                # no split: by content, as before


def test_contents_page_column_label_set_over_the_numbers():
    # Kirchhoffer pdf 105, Gomard pdf 330, Lafaugère, Saint-Martin: the
    # «Pages.» heading over the page numbers was a stray flush-left line, or
    # the OCR gave it as the first entry's page number («Note n° 2 ……
    # Pages.», Cordelois pdf 400) and no number showed
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    rows = ["Pages.", "FOIL, by Kirchhoffer...... 5", "Note no. 2 ...... Pages.", "Practice...... 8",
            "» IV. Method of executing the feints . . . » same page",
            "Part I. — Position of the blade and the body . . . . . . page."]
    try:
        R = importlib.import_module("_render")
        out = [l for l in R._layout_toc(rows, 400, 10, True) if not l.gap]
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    text = lambda l: "".join(t for t, _ in l.spans)
    assert text(out[0]) == "Pages." and out[0].indent > 350 and not out[0].tail
    assert text(out[1]) == "FOIL, by Kirchhoffer" and out[1].tail == "5"
    assert text(out[2]) == "Pages." and out[2].indent > 350
    assert text(out[3]) == "Note no. 2" and not out[3].tail          # not "Note no." with page 2
    same = next(l for l in out if "same" in text(l) or "same" in l.tail)
    assert same.indent < 50                                          # «» same page» is a reference, not a label
    assert not any(text(l) == "page." for l in out)                  # Tiboldi's inline «pag.» stays in its line


def test_a_lettered_list_item_is_not_centred_by_chance():
    # Masiello pdf 374 / 628 «c) le parate, che essa azione potrà ingannare;»
    # and Barbasetti pdf 114 «f) Finta di filo. …» sat midway by chance; the
    # other items start at the same place, flush. A lettered heading the
    # book centres (Barbasetti pdf 66 «a) Cambiamento da prima in seconda»)
    # stays centred.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    long_ = "x" * 60
    lines = [(100, 10 + 12 * k, f"{long_} ligne {k} du texte", 500) for k in range(4)]
    lines += [(160, 60, "a) la posizione in cui si possono trovare le due spade", 500),
              (160, 72, "b) l'azione che converrà eseguire;", 380),
              (160, 84, "c) le parate, che essa azione potrà ingannare;", 440),
              (100, 96, f"{long_} fine", 500)]
    rows = [l[2] for l in lines]
    assert T.centred_rows(rows, lines, 600) == set()
    lines = [(100, 10 + 12 * k, f"{long_} ligne {k} du texte", 500) for k in range(4)]
    lines += [(220, 60, "a) Cambiamento da prima", 380), (100, 72, f"{long_} fine", 500)]
    rows = [l[2] for l in lines]
    assert T.centred_rows(rows, lines, 600) == {4}


def test_lesson_rows_matched_on_their_whole_opening():
    # Masiello pdf 292: the page's first row «Fingerà una cavazione al petto,
    # in dentro, …» (moved here from the page before: not printed here) took
    # §48's printed «Fingerà una cavazione al fianco,» on its first 15
    # letters and every row after it moved up one; the OCR's two rows of one
    # reply («… al fianco, / inclinando …») made two table rows.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    src = ["Fingerà una cavazione al petto, in dentro, inclinando leggermente",
           "Legherà di mezzocerchio.", "Fingerà una cavazione al fianco,",
           "inclinando leggermente il corpo in avanti, battendo il piede destro.",
           "Parerà seconda.", "Eseguirà immediatamente la cavazione al petto, evitando la parata di seconda."]
    rows = ["He will feint a cavazione to the chest, on the inside, inclining slightly",
            "He will engage in half-circle.", "He will feint a cavazione to the flank,",
            "inclining the body slightly forward, stamping the right foot.",
            "He will parry seconda.", "He will immediately execute the cavazione to the chest, avoiding the parry of seconda."]
    lines = [(100, 60, "Si eseguisce in due tempi dal legamento di mezzocerchio dell'avversario:", 500),
             (100, 100, "Legherà di mezzocerchio.", 200), (260, 100, "Fingerà una cavazione al fianco,", 450),
             (260, 112, "inclinando leggermente il corpo in avanti, battendo", 450),
             (100, 136, "Parerà seconda.", 180), (260, 136, "Eseguirà immediatamente la cavazione al petto, evitando", 450)]
    found = T.lesson_columns(rows, src, lines, 600)
    assert len(found) == 1 and found[0][:2] == (1, 6), found
    html = found[0][2]
    assert html.count("<tr>") == 2, html
    assert "<td>He will engage in half-circle.</td><td>He will feint a cavazione to the flank, inclining the body" in html, html


def test_lesson_row_tie_goes_to_the_whole_line():
    # Masiello pdf 292: the carried-over «Fingerà una cavazione al petto, in
    # dentro, …» (not printed here) tied with §49's own one-line «Fingerà una
    # cavazione al petto,» and took its line: §49 was no table. A line
    # printed more than once still goes to its rows top to bottom (pdf 313:
    # three «Come seconda finta, accennerà»).
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    src = ["Fingerà una cavazione al petto, in dentro, inclinando leggermente il corpo",
           "Legherà di seconda.", "Fingerà una cavazione al petto,",
           "inclinando leggermente il corpo in avanti, battendo il piede destro.",
           "Parerà mezzocerchio o terza.", "Eseguirà immediatamente la cavazione al fianco, evitando la parata."]
    rows = ["He will feint a cavazione to the chest, on the inside, inclining the body",
            "He will engage in seconda.", "He will feint a cavazione to the chest,",
            "inclining the body slightly forward, stamping the right foot.",
            "He will parry half-circle or terza.", "He will immediately execute the cavazione to the flank, avoiding the parry."]
    lines = [(100, 60, "Si eseguisce in due tempi dal legamento di seconda dell'avversario:", 500),
             (100, 100, "Legherà di seconda.", 190), (260, 100, "Fingerà una cavazione al petto,", 450),
             (260, 112, "inclinando leggermente il corpo in avanti, battendo", 450),
             (100, 136, "Parerà mezzocerchio o terza.", 220), (260, 136, "Eseguirà immediatamente la cavazione al fianco,", 450)]
    found = T.lesson_columns(rows, src, lines, 600)
    assert len(found) == 1 and found[0][:2] == (1, 6), found
    assert "<td>He will engage in seconda.</td><td>He will feint a cavazione to the chest, inclining" in found[0][2], found
    src = ["Inviterà di terza.", "Parerà quarta semplice.", "Accennerà la botta dritta al petto, come prima finta.",
           "Come seconda finta, accennerà la cavazione dalla parte opposta, cioè al petto in fuori.",
           "§ 90. — Finta dritta al fianco.",
           "Inviterà di seconda.", "Parerà mezzocerchio semplice.", "Accennerà la botta dritta al fianco, come prima finta.",
           "Come seconda finta, accennerà"]
    rows = ["He will invite in terza.", "He will parry simple quarta.", "He will indicate the straight thrust to the chest, as the first feint.",
            "As the second feint, he will indicate the cavazione from the opposite side, to the chest on the outside.",
            "§ 90. — Straight feint to the flank.",
            "He will invite in seconda.", "He will parry simple half-circle.", "He will indicate the straight thrust to the flank, as the first feint.",
            "As the second feint, he will indicate"]
    lines = [(100, 100, "Inviterà di terza.", 180), (260, 100, "Accennerà la botta dritta al petto,", 450),
             (100, 130, "Parerà quarta semplice.", 200), (260, 130, "Come seconda finta, accennerà", 450),
             (100, 170, "§ 90. — Finta dritta al fianco.", 500),
             (100, 200, "Inviterà di seconda.", 185), (260, 200, "Accennerà la botta dritta al fianco,", 450),
             (100, 230, "Parerà mezzocerchio semplice.", 230), (260, 230, "Come seconda finta, accennerà", 450)]
    found = T.lesson_columns(rows, src, lines, 600)
    assert found and "<td>He will parry simple quarta.</td><td>As the second feint" in found[0][2], found


def test_margin_note_copied_into_the_body_and_lines_started_in_the_margin():
    # Gomard pdf 195: the OCR read the margin note twice (⟦MARGIN: Elles ne
    # conviennent …⟧ and a body row); the English has it once, so the rows
    # never paired (or paired one off). Gomard pdf 281 / 295: a paragraph's
    # first line run on from its margin note («Du salut du mur. Le salut …»)
    # starts in the margin -- not a flush paragraph.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    A = [(108, 100, "Le mur est un exercice qui consiste à tirer une", 340),
         (95, 113, "certaine quantité de dégagements sur son adver", 340),
         (95, 126, "saire. Ces dégagements doivent être parés.", 250),
         (70, 139, "Du salut du mur. Le salut du mur est celui qui précède le mur", 340),
         (95, 152, "tiré par chacun des deux adversaires, et ainsi de suite jusqu'au", 340),
         (95, 165, "bout de la ligne qui continue encore un peu.", 260),
         (108, 178, "Les deux premiers se nomment saluts du mur, le dernier", 340),
         (95, 191, "salut de l'assaut, un peu plus compliqué.", 230)]
    rows = ["Le mur est un exercice qui consiste à tirer", "⟦MARGIN: Du salut du mur.⟧",
            "Le salut du mur est celui qui précède le mur", "Les deux premiers se nomment saluts"]
    assert T.row_places(rows, A, 380) == ["indent", None, None, "indent"], T.row_places(rows, A, 380)
    B = A[:3] + [(32, 139, "Quelques tireurs ont une telle habitude du re", 340),
                 (95, 152, "doublement, que leur attaque n'est pas sérieuse", 340),
                 (95, 165, "et qu'ils ne la font que pour arriver.", 230)] + A[6:]
    rows = ["Le mur est un exercice qui consiste à tirer", "Quelques tireurs ont une telle habitude",
            "Les deux premiers se nomment saluts"]
    assert T.row_places(rows, B, 380) == ["indent", None, "indent"], T.row_places(rows, B, 380)
    try:
        import fitz
        doc = fitz.open()
        pg = doc.new_page(width=380, height=600)
    except Exception:                                # noqa: BLE001 -- no PyMuPDF here (host)
        return
    for x, y, t in [(45, 100, "Beaucoup de maîtres ont proscrit cette manière de parer"),
                    (30, 113, "comme moins sûre que l'autre. Il est certain que cette parade"),
                    (30, 126, "ne convient que sur un coup jugé; car, si elle est trompée, elle"),
                    (30, 139, "donne plus de difficulté pour revenir à une autre parade."),
                    (45, 152, "Les moyens de parade dans chacune des quatre lignes se présentent"),
                    (30, 165, "sous deux formes différentes: la pronation et la supination de la"),
                    (30, 178, "main, que nous allons maintenant décrire."),
                    (45, 191, "Les deux parades affectées à chaque ligne, et dont la première"),
                    (30, 204, "est la plus simple, se nomment parades simples.")]:
        pg.insert_text((x, y), t, fontsize=9)
    src = "\n".join(["⟦MARGIN: Elles ne conviennent que sur des coups jugés.⟧", "Elles ne conviennent que sur des coups jugés.",
                     "Beaucoup de maîtres ont proscrit cette manière de parer comme moins sûre que l'autre. Il est certain que cette parade ne convient que sur un coup jugé; car, si elle est trompée, elle donne plus de difficulté pour revenir à une autre parade.",
                     "Les moyens de parade dans chacune des quatre lignes se présentent sous deux formes différentes: la pronation et la supination de la main, que nous allons maintenant décrire.",
                     "Les deux parades affectées à chaque ligne, et dont la première est la plus simple, se nomment parades simples."])
    en = "\n\n".join(["⟦MARGIN: They are suitable only against judged thrusts.⟧",
                      "Many masters have proscribed this manner of parrying as less sure than the other.",
                      "The means of parrying in each of the four lines present themselves in two different forms.",
                      "The two parries assigned to each line are named simple parries."])
    out = T.apply(en, src, pg)
    assert "\x03The means of parrying" in out and "\x03The two parries" in out, repr(out)


def test_lesson_table_past_margin_copies_and_without_a_full_line():
    # Masiello pdf 581: the OCR's two margin copies «⟦MARGIN: Parerà
    # seconda.⟧» cut §56's run; pdf 582: no line runs the full width (the
    # widest is a § heading), so the replies were never narrow. Both: tables.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    src = ["§ 56. — Finta puntata dritta al fianco.", "Inviterà di prima o di quinta.", "Parerà seconda.",
           "Dalla guardia di seconda inclinerà leggermente ma energicamente il tronco in avanti.",
           "⟦MARGIN: Parerà seconda.⟧", "⟦MARGIN: Parerà seconda.⟧",
           "Evitando il contatto della sciabola dell'avversario vibrerà istantaneamente una puntata."]
    rows = ["§ 56. — Feint of straight thrust to the flank.", "He will invite in prima or quinta.", "He will parry seconda.",
            "From the guard of seconda he will incline the trunk slightly but energetically forward.",
            "⟦MARGIN: He will parry seconda.⟧", "⟦MARGIN: He will parry seconda.⟧",
            "Avoiding the contact of the opponent's saber he will deliver instantaneously a thrust."]
    lines = [(90, 80, "§ 56. — Finta puntata dritta al fianco.", 290),
             (44, 120, "Inviterà di prima o di quinta.", 170), (200, 122, "Dalla guardia di seconda in-", 325),
             (200, 135, "clinerà leggermente ma ener-", 325),
             (43, 209, "Parerà seconda.", 108), (200, 211, "Evitando il contatto della scia-", 325)]
    found = T.lesson_columns(rows, src, lines, 380)
    assert len(found) == 1 and found[0][:2] == (1, 7), found
    assert "<td>He will parry seconda.</td><td>Avoiding the contact" in found[0][2], found
    assert "MARGIN" not in found[0][2], found


def test_chapter_heading_under_a_matching_running_head_is_text():
    # Gomard pdf 127: the running head «110 DU DÉVELOPPEMENT.» repeats the
    # heading the page opens with; both lines in capitals were skipped as
    # heads, and the heading row took the first paragraph's indent. The
    # second such line is the heading itself.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    para = [(112, 143, "Le développement est l’extension donnée à la", 347),
            (99, 157, "garde pour porter un coup à l’adversaire, et l’at", 343),
            (100, 172, "teindre aussi loin que le permet la taille du tireur", 347)]
    rows = ["DU DÉVELOPPEMENT.", "Le développement est l’extension donnée à la garde pour porter un coup"]
    lines = [(100, 55, "110 DU DÉVELOPPEMENT.", 270), (163, 98, "nu DÉVELOPPEMENT.", 285)] + para
    assert T._body(lines, rows)[0][2] == "nu DÉVELOPPEMENT."
    # a running head alone, the page opening on text: skipped as before
    lines = [(100, 55, "110 DU DÉVELOPPEMENT.", 270)] + para
    assert T._body(lines, rows[1:])[0][2].startswith("Le développement")


def test_a_margin_note_repeated_on_its_page_is_a_misread_label():
    # Masiello pdf 581: the margin step read «Parerà seconda.» -- the label of
    # §56's and §57's second rows -- as two margin notes; the labels went
    # from the text as their echoes and the notes were drawn in the margin
    R = _render_mod()
    if R is None:
        return
    t = ("He will invite in <i>prima</i>.\nHe will parry <i>seconda</i>.\n\nFrom the guard.\n\n"
         "⟦MARGIN: He will parry <i>seconda</i>.⟧\n\n⟦MARGIN: He will parry <i>seconda</i>.⟧\n\nAvoiding the contact.")
    assert R.drop_margin_echoes(t) == ("He will invite in <i>prima</i>.\nHe will parry <i>seconda</i>.\n\n"
                                       "From the guard.\n\nAvoiding the contact.")
    # one note, its words also a body line close by: the body copy goes, as before
    t = "The gliding or glide.\n⟦MARGIN: The gliding or glide.⟧\nIt is done thus."
    assert R.drop_margin_echoes(t) == "⟦MARGIN: The gliding or glide.⟧\nIt is done thus."


def test_a_line_the_page_repeats_goes_to_its_copies_in_order():
    # Masiello pdf 592: «Si eseguisce in due tempi:» under each of three §§,
    # printed once across the page and twice spaced over both columns
    # («Si eseguisce in due | tempi:»): the first copy went to the second
    # §, the others to wrong lines -- the line showed twice under § 83.
    # Rows repeated under several §§ had the same fault (Masiello pdf 313:
    # §89's first feint was §91's; Barbasetti pdf 119 above / below swapped)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        C = importlib.import_module("_columns")
    except ImportError:
        return
    vis = [(0.15, "F", "§ 83. — Finta cavazione in dentro e coupé", 0.1, 0.9),
           (0.19, "L", "Si eseguisce in due", 0.1, 0.4), (0.19, "R", "tempi:", 0.5, 0.6),
           (0.22, "L", "Legherà di terza.", 0.1, 0.3),
           (0.36, "F", "§ 84. — Finta cavazione in fuori e cavazione", 0.1, 0.9),
           (0.42, "F", "Si eseguisce in due tempi:", 0.1, 0.5),
           (0.45, "L", "Legherà di quarta.", 0.1, 0.3),
           (0.67, "F", "§ 85. — Finta cavazione in fuori e coupé in dentro", 0.1, 0.9),
           (0.70, "L", "Si eseguisce in due", 0.1, 0.4), (0.70, "R", "tempi", 0.5, 0.6),
           (0.74, "L", "Legherà di quarta.", 0.1, 0.3)]
    src = ["§ 83. — Finta cavazione in dentro e coupé in fuori.", "Si eseguisce in due tempi:", "Legherà di terza.",
           "§ 84. — Finta cavazione in fuori e cavazione in dentro.", "Si eseguisce in due tempi:", "Legherà di quarta.",
           "§ 85. — Finta cavazione in fuori e coupé in dentro.", "Si eseguisce in due tempi:", "Legherà di quarta."]
    pos = C.place(src, vis, 0.0, 1.0)
    assert [round(pos[k][0], 2) for k in (1, 4, 7)] == [0.19, 0.42, 0.70], pos


def test_a_reply_line_in_lowercase_continues_its_cell():
    # Masiello pdf 312: «Come seconda finta, accennerà la cavazion dalla parte
    # opposta, / cioè al petto, in dentro.» -- the OCR's two rows of one
    # reply were two table rows, the second with an empty label. A column's
    # head («A. | B.», Barbasetti pdf 148) takes nothing.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        C = importlib.import_module("_columns")
    except ImportError:
        return
    en = ["He will invite in quarta.", "He will parry simple terza.",
          "He will indicate the straight thrust to the chest, as first feint.",
          "As second feint, he will indicate the cavazione from the opposite side,",
          "that is to the chest, on the inside."]
    pos = [(0.20, "L"), (0.30, "L"), (0.20, "R"), (0.30, "R"), (0.32, "R")]
    res = C.build(en, pos, 0.5, 0.0, 1.0)
    assert res is not None
    html = "".join(res[2])
    assert html.count("<tr>") == 2, html
    assert "opposite side, that is to the chest, on the inside." in html, html


def test_title_page_in_capitals_and_the_display_key():
    # Joseph-Renaud's colophon (pdf 311) and Masiello's dedication (pdf 10):
    # one block in capitals of 30+ words, centred line by line in print, was
    # set as text. Gomard's title page (pdf 12) has a 33-word block of the
    # author's titles in ordinary case: [pages.11] display = true.
    R = _render_mod()
    if R is None:
        return
    colophon = "\n".join(["FINISHED PRINTING", "ON THE TWENTY-FIRST OF JULY NINETEEN HUNDRED TWENTY-EIGHT",
                          "ON THE PRESSES OF A. DESVAGES", "MASTER-PRINTER IN ROUEN", "FOR LÉON DELEVOYE",
                          "PUBLISHER", "DIRECTOR OF THE INTERNATIONAL REVIEW", "“FENCING AND SHOOTING”",
                          "104, RUE JEANNE-D'ARC", "ROUEN"])
    assert R.display_page(colophon, "[284]")
    prose = "Heading\n\n" + " ".join(["The text of an ordinary page goes on."] * 6)
    assert not R.display_page(prose, "[5]")
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    O = importlib.import_module("_overrides")
    assert O.display_pages({"pages": {11: {"display": True}, 12: {"note": "x"}}}) == {11}


def test_contents_title_in_ordinary_case_centred():
    # Kirchhoffer pdf 104: «Table of Contents.» (the book's «Table des
    # Matières.», centred) was set flush left -- only capitals counted as a
    # heading. Other short lines of a contents keep the book's place
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    rows = ["Table of Contents.", "", "FOIL, by Kirchhoffer...... 5", "Practice...... 8", "Hygiene...... 7"]
    try:
        R = importlib.import_module("_render")
        out = [l for l in R._layout_toc(rows, 400, 10, True) if not l.gap]
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    assert out[0].indent > 100 and out[1].indent == 0
    assert R._layout_toc(rows, 400, 10, False)[0].indent == 0          # a book that does not centre
    rows[0] = "Direct counter-ripostes."                               # Jacob-André's lesson summary
    assert R._layout_toc(rows, 400, 10, True)[0].indent == 0


def test_picture_just_short_of_the_foot_drawn_smaller():
    # Danet pdf 127: the ornament the book prints at the page's foot missed
    # the sheet by 5 pt and went alone onto the next one
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    assert R.fit_on_sheet(500, 300, 188, 16, 736) == (300, 188)       # fits
    w, h = R.fit_on_sheet(537, 300, 188, 16, 736)                   # 5 pt short
    assert abs(h - 183) < 0.01 and abs(w - 300 * 183 / 188) < 0.01
    assert R.fit_on_sheet(560, 300, 188, 16, 736) is None             # 28 pt short: next sheet


def test_rotation_plan_book_rule_and_page_lists():
    # Gomard's one-word file keeps meaning "every figure page, clockwise";
    # books whose plates face different ways (Prévost, Baudry) list pages,
    # and a listed page wins over the book rule.
    import importlib
    import tempfile
    sys.path.insert(0, str(_PIPELINE))
    r = importlib.import_module("_render")
    with tempfile.TemporaryDirectory() as t:
        folder = f"{t}/demo_1900_x_translated"
        import os
        os.makedirs(folder)
        f = f"{folder}/demo_1900_x.rotate"
        open(f, "w").write("cw\n")
        assert r.rotation_plan(folder) == (("plates", 270), {})
        assert r.load_rotate(folder) == ("plates", 270)
        open(f, "w").write("all:ccw\n")
        assert r.rotation_plan(folder) == (("all", 90), {})
        open(f, "w").write("# Prévost\ncw: 35, 39, 55-57\nccw: 241   # the hall photo\n")
        book, pages = r.rotation_plan(folder)
        assert book is None
        assert pages == {34: 270, 38: 270, 54: 270, 55: 270, 56: 270, 240: 90}
        open(f, "w").write("cw\nccw: 10\n")
        assert r.rotation_plan(folder) == (("plates", 270), {9: 90})


def test_sideways_plates_found_from_boxes_and_text_layer():
    # plates printed sideways were embedded as they lie unless the book had
    # a hand-made .rotate list (Masiello 1887's 46 plates, André's); found
    # from the layout boxes and the text layer, a listed page and none:
    # winning, a book rule's direction kept (Gomard's Plate IX)
    import importlib, json, os, tempfile
    sys.path.insert(0, str(_PIPELINE))
    L = importlib.import_module("_layout")
    r = importlib.import_module("_render")
    pic = ["picture", 0.9, [0.13, 0.3, 0.9, 0.76]]
    # Masiello scan 197: the caption a tall box at the picture's right edge
    masiello = {"w": 864, "h": 1398, "boxes": [pic, ["caption", 0.32, [0.87, 0.45, 0.9, 0.59]]]}
    assert L.plate_boxes_say(masiello) == "cw"
    left = {"w": 864, "h": 1398, "boxes": [pic, ["caption", 0.5, [0.1, 0.45, 0.14, 0.59]]]}
    assert L.plate_boxes_say(left) == "ccw"
    # a caption under it: upright (Saint-Martin's bookplate); a corner label
    # is not a caption (Florio scan 243); a title over it and a caption under
    # it, both sideways: can't tell (Gomard)
    assert L.plate_boxes_say({"w": 864, "h": 1398, "boxes": [pic, ["caption", 0.5, [0.4, 0.77, 0.6, 0.79]]]}) == "upright"
    assert L.plate_boxes_say({"w": 864, "h": 1398, "boxes": [pic, ["text", 0.5, [0.87, 0.31, 0.9, 0.4]]]}) == "unknown"
    # the caption inside the picture's box, level at its foot (Robaglia scan 85)
    robaglia = {"w": 900, "h": 1400, "boxes": [["picture", 0.88, [0.05, 0.04, 0.94, 0.9]], ["text", 0.53, [0.43, 0.85, 0.89, 0.89]],
                                               ["text", 0.39, [0.06, 0.57, 0.08, 0.66]]]}
    assert L.plate_boxes_say(robaglia) == "upright"
    both = {"w": 864, "h": 1398, "boxes": [pic, ["caption", 0.5, [0.1, 0.45, 0.14, 0.59]],
                                           ["caption", 0.5, [0.87, 0.45, 0.9, 0.59]]]}
    assert L.plate_boxes_say(both) == "sideways"
    assert L.plate_boxes_say({"w": 864, "h": 1398, "boxes": [["text", 0.9, [0.1, 0.1, 0.9, 0.9]]]}) == "none"
    try:
        import pymupdf
    except ImportError:
        return
    def page(rot, words):
        pg = pymupdf.open().new_page(width=400, height=600)
        pg.insert_text((200, 400), words, fontsize=10, rotate=rot)
        return pg
    assert L.plate_text_says(page(90, "DEUXIEME POSITION la garde")) == "cw"      # runs up
    assert L.plate_text_says(page(270, "Parata di seconda")) == "ccw"
    assert L.plate_text_says(page(0, "Parata di seconda")) == "across"
    assert L.plate_text_says(page(270, ".êEË à \\IÎ ïaïni-&lſ")) == "none"         # hatching read as junk
    # a sideways caption read word by word as level lines (André scan 47)
    pg = pymupdf.open().new_page(width=400, height=600)
    pg.insert_text((300, 200), "Parade", fontsize=10)
    pg.insert_text((300, 300), "prime", fontsize=10)
    assert L.plate_text_says(pg) == "none"
    pg.insert_text((50, 500), "Parade de prime haute", fontsize=10)
    assert L.plate_text_says(pg) == "across"
    with tempfile.TemporaryDirectory() as t:
        books, folder = f"{t}/books", f"{t}/demo_1900_x_translated"
        os.makedirs(f"{folder}/intermediate"); os.makedirs(books)
        json.dump({"pages": {"4": masiello, "6": left, "8": both}},
                  open(f"{folder}/intermediate/layout.json", "w"))
        assert L.sideways_plates(folder, books) == {4: "cw", 6: "ccw", 8: "sideways"}
        orig = L.sideways_plates
        L.sideways_plates = lambda f_, b_="/data/books": orig(f_, books)
        try:
            assert r.rotation_plan(folder) == (None, {4: 270, 6: 90})
            f = f"{folder}/demo_1900_x.rotate"
            open(f, "w").write("cw\n")                      # the book's direction wins
            assert r.rotation_plan(folder) == (("plates", 270), {4: 270, 6: 270, 8: 270})
            open(f, "w").write("ccw: 5\nnone: 7\n")         # a listed page, a page kept as scanned
            assert r.rotation_plan(folder) == (None, {4: 90, 6: 0})
            open(f, "w").write("auto: off\n")
            assert r.rotation_plan(folder) == (None, {})
        finally:
            L.sideways_plates = orig


def test_book_fix_applies_to_every_page_before_the_page_fixes():
    # [[book_fix]]: one book-wide wording change (Gomard «coup» -> thrust,
    # 2026-11-09) instead of a [[fix]] per page. It runs first, and a page
    # fix written in the old wording still finds its text; one that matches
    # nowhere is reported (page 0)
    import importlib, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    O = importlib.import_module("_overrides")
    pages = ["The <i>coup</i> is the action.", "A simple <i>coup</i>, a parried <i>coup</i>.", "Nothing here."]
    ov = {"fix": [{"scan": 1, "find": "The <i>coup</i> is the action.", "replace": "The <i>coup</i> is the mechanical action."}],
          "book_fix": [{"find": "<i>coup</i>", "replace": "thrust"}], "table_fix": [], "pages": {}}
    applied, missing = O.apply_fixes(pages, ov)
    assert pages == ["The thrust is the mechanical action.", "A simple thrust, a parried thrust.", "Nothing here."], pages
    assert missing == []
    again = list(pages)                       # a second run changes nothing, reports nothing
    assert O.apply_fixes(again, ov) == (0, []) and again == pages
    ov2 = dict(ov, book_fix=[{"find": "<i>botte</i>", "replace": "finish"}], fix=[])
    assert O.apply_fixes(list(pages), ov2)[1] == [0]
    with tempfile.TemporaryDirectory() as t:
        open(f"{t}/demo_1900_x.overrides.toml", "w").write('[[book_fix]]\nscan = 3\nfind = "a"\nreplace = "b"\n')
        try:
            O.load("demo_1900_x", t)
            assert False, "a [[book_fix]] with a scan must be refused"
        except O.OverridesError:
            pass
        open(f"{t}/demo_1900_x.overrides.toml", "w").write('[[book_fix]]\nfind = "a"\nreplace = "b"\n')
        assert O.load("demo_1900_x", t)["book_fix"] == [{"find": "a", "replace": "b"}]
        # a replace that contains its find would add its text again on every run
        open(f"{t}/demo_1900_x.overrides.toml", "w").write('[[book_fix]]\nfind = "coup"\nreplace = "coup (thrust)"\n')
        try:
            O.load("demo_1900_x", t)
            assert False, "a [[book_fix]] whose replace contains its find must be refused"
        except O.OverridesError:
            pass


def test_english_quotes_house_rule():
    # «guillemets» left by the model become English quotes (~290 pairs in 22
    # books, 2026-11-09); the per-line style, ditto marks, an empty pair and
    # a quotation that runs on are left as printed; a fix written with « »
    # still finds the converted text
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_tx_terms")
    O = importlib.import_module("_overrides")
    q = T.english_quotes
    assert q("completing the « grip » of the thumb") == "completing the \u201cgrip\u201d of the thumb"
    assert q("Grisier says that « in the high lines one must have the hand higher, » and") \
        == "Grisier says that \u201cin the high lines one must have the hand higher,\u201d and"
    assert q("« The first line\n« the second line »") == "« The first line\n« the second line »"   # per-line style
    tail = "Il dit: « la parade de quarte\n« se fait ainsi » et puis."      # one per-line mark, on line 2
    assert q(tail) == tail
    assert q("Quarte | »\nTierce | »") == "Quarte | »\nTierce | »"                                  # ditto marks
    assert q("in single combats. «\n» He, he says") == "in single combats. «\n» He, he says"
    runs_on = "« This science had, like every other, its infancy and » its manhood; and"
    assert q(runs_on) == runs_on                                                            # Marchionni pdf 27
    assert "\u201c" in T.house_italics("the « opening » open")
    pages = ["it is dangerous to let the slightest \u201copening\u201d open."]
    ov = {"fix": [{"scan": 1, "find": "slightest « opening » open", "replace": "slightest « opening » show"}],
          "book_fix": [], "table_fix": [], "pages": {}}
    assert O.apply_fixes(pages, ov) == (1, []) and pages[0].endswith("\u201copening\u201d show.")


def test_title_page_one_block_level_with_the_first_printed_block():
    # Barbasetti pdf 3: the English sets author and title as one block of two
    # lines, the detector reads two blocks; the block count didn't match, so
    # the title sat at the top of the column instead of half-way down
    import importlib, json, os, tempfile
    sys.path.insert(0, str(_PIPELINE))
    L = importlib.import_module("_layout")
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(f"{t}/intermediate")
        boxes = [["picture", 0.93, [0.22, 0.0, 0.92, 0.38]], ["text", 0.73, [0.21, 0.47, 0.5, 0.49]],
                 ["title", 0.54, [0.12, 0.52, 0.59, 0.56]]]
        json.dump({"pages": {"1": {"w": 800, "h": 1200, "boxes": boxes}}}, open(f"{t}/intermediate/layout.json", "w"))
        assert L.block_places(t, 1, 1) is None                    # two blocks, one paragraph: no match
        places = L.block_places(t, 1, 1, as_one=True)
        assert places and abs(places[0][0] - 0.47) < 0.001
        assert L.block_places(t, 1, 2) and L.block_places(t, 1, 2, as_one=True) == L.block_places(t, 1, 2)


def test_title_with_figure_reference_set_as_heading():
    # Barbasetti pdf 73-74 (reviewer note): «Parata di Seconda / (Fig. 30)»
    # was plain flush-left text -- the reference line kept the title from
    # standing alone; title and reference are set together, centred, with
    # or without a blank line before the text
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return
    R = importlib.import_module("_render")
    for t in ("Opening paragraph of running text that ends here.\n\nParry of <i>Seconda</i>\n(Fig. 30)\n\na) Starting from the invitation of prima.",
              "Opening paragraph of running text that ends here.\n\nParry of <i>terza</i>\n(Fig. 31)\na) Starting from the invitation of seconda."):
        out = [ln for ln in R.layout(t, 400, 10, paras="indented", centre=True) if not ln.gap]
        head = [ln for ln in out if "".join(x for x, _ in ln.spans).startswith(("Parry", "(Fig"))]
        assert len(head) == 2 and all(ln.indent > 100 for ln in head), [(ln.indent, ln.spans) for ln in out]


def test_word_split_at_page_turn_joined_from_a_lower_line():
    # Masiello 1887 pdf 581/582: «… al fianco dell'avversario bat-» | the next
    # page opens with the master's column («Parerà seconda.») and the word's
    # second half is on line 2 («tendo simultaneamente …»): joined when the
    # whole word is one the book uses; a lowercase line that makes no known
    # word is left alone
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    X = importlib.import_module("_ocr_text")
    pages = [{"body": "battendo il piede a terra."},
             {"body": "accennerà una puntata al fianco dell'avversario bat-"},
             {"body": "Parerà seconda.\ntendo simultaneamente il piede destro a terra."}]
    X.dehyphenate_across_pages(pages)
    assert pages[1]["body"].endswith("dell'avversario battendo"), pages[1]
    assert pages[2]["body"] == "Parerà seconda.\nsimultaneamente il piede destro a terra.", pages[2]
    pages = [{"body": "testo qualunque."}, {"body": "una parola spez-"}, {"body": "Parerà seconda.\nzata male qui."}]
    X.dehyphenate_across_pages(pages)
    assert pages[1]["body"] == "una parola spez-"              # «spezzata» is not in the book: left alone
    pages = [{"body": "una parte."}, {"body": "e la stoccata un-"}, {"body": "Parerà prima.\na stoccata va."}]
    X.dehyphenate_across_pages(pages)
    assert pages[1]["body"] == "e la stoccata un-"             # «a» is a word, not the word's end


def test_sentence_running_on_into_a_capital_joined():
    # a sentence split at a page break whose next page opens with a capital
    # (a name, a capitalised term) was left in two fragments; joined only
    # when the page stops on a word no sentence ends on and the next page
    # opens with running text (23 joins on 162 breaks, none wrong, 2026-11-09)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    X = importlib.import_module("_ocr_text")
    ok = X._capital_runs_on
    assert ok("Loin toutefois que cet Art soit encore aujourd'hui dans l'enfance par rapport à la",
              "Théorie, comme l'avance le sieur Angelo,")                                     # Danet pdf 26
    assert not ok("ebbero già figurate stupende storie, quando Leon",
                  "Battista Alberti dettò i precetti della pittura")   # a name after a name: left (not a word no sentence ends on)
    assert not ok("che i dilettanti di scherma vogliano approfittarne in", "Scuola C. A. Blengini")   # caption
    assert not ok("il faut que la pointe soit à quelques centimètres de sa",
                  "Le mur (position après avoir dégagé dessus).")                           # plate caption
    assert not ok("si muoveranno sulla posizione della Guarda, al passo che",
                  "Osservazioni sul legarsi l'arme alla mano, sul di-\nsarmo, sulla ridura")  # heading
    assert not ok("ragioni e motivi in nessun modo sostenibili",
                  "Dico che la scuola di Milano fu chiusa, che la nuova scuola")            # a lost full stop
    pages = [{"body": "Il y a trois temps de mesure.\n\nOn les exécute sur l'Arrêt de pied ferme, la Marche & la", "page_raw": "1"},
             {"body": "Retraite : mais malgré cette quantité de Bottes qui fait tout le fondement de la Science, on n'en connaît que peu.\n\nQuestion suivante sur un autre sujet.", "page_raw": "2"}]
    assert X.join_split_sentences(pages) == 1
    assert "Marche & la Retraite" in pages[0]["body"] + pages[1]["body"]


def _load_overrides_module():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    return importlib.import_module("_overrides")



def test_caption_capital_after_dash_follows_french():
    # The model lowercased every caption segment after a dash (Baudry
    # "Fig. 2. — classical guard ...", Gomard "Plate VIII. — a thrust ...").
    assert match_dash_caps("Fig. 2. — Garde classique vue de face.",
                           "Fig. 2. — classical guard seen from the front.") \
        == "Fig. 2. — Classical guard seen from the front."
    assert match_dash_caps("Fig. 6.—La fente.", "Fig. 6.—the lunge.") == "Fig. 6.—The lunge."
    # several segments; an italic first word
    assert match_dash_caps("Planche I. — Première position. — Deuxième position.",
                           "Plate I. — first position. — <i>second</i> position.") \
        == "Plate I. — First position. — <i>Second</i> position."
    # French lowercase after the dash, or the segment counts differ: unchanged
    assert match_dash_caps("Fig. 1 — coup droit", "Fig. 1 — straight thrust") == "Fig. 1 — straight thrust"
    assert match_dash_caps("Fig. 1. — A. — B.", "Fig. 1. — a") == "Fig. 1. — a"


def test_read_heads_stand_in_for_a_missing_header_field():
    # 2026-09-29: on pages whose OCR reply had no HEADER field, the head
    # read from the detector's box is used (LaMarche scan 51 "L'Épée.",
    # left empty by the fill; Kirchhoffer 49 "OFFENSIVE", where the fill
    # copied the facing "ÉPÉE"). Folios and plate labels are skipped; a
    # near-miss takes the book's own spelling ("Applicatians").
    raws = ["PAGE_NUMBER: 25\nHEADER: Applications de la Leçon.\nBODY_TEXT:\nx",
            "PAGE_NUMBER: 30\nBODY_TEXT:\nEn général",        # no HEADER field
            "PAGE_NUMBER: 27\nBODY_TEXT:\nloin.",
            "PAGE_NUMBER: 28\nBODY_TEXT:\ntaires",
            "PAGE_NUMBER: 29\nBODY_TEXT:\nplate",
            "PAGE_NUMBER: 31\nBODY_TEXT:\ny",
            "PAGE_NUMBER: 32\nHEADER: none\nBODY_TEXT:\nz",
            "PAGE_NUMBER: 33\nHEADER: none\nBODY_TEXT:\nz"]
    parsed = [{"header": "Applications de la Leçon."}, {"header": ""}, {"header": ""},
              {"header": ""}, {"header": ""}, {"header": ""}, {"header": ""}, {"header": ""}]
    read = {"1": {"text": "L'Épée."}, "2": {"text": "27 OFFENSIVE"}, "3": {"text": "28"},
            "4": {"text": "Pl. 3."}, "5": {"text": "Applicatians de la Leçon."},
            "6": {"text": "DU CHANGEMENT D'ENGAGEMENT."}, "7": {"text": "ZBZ"}}
    # a plate label with its number ("Pl. 14") is still a plate label
    read["4"] = {"text": "Pl. 14"}
    assert apply_read_heads(parsed, raws, read) == 4
    assert parsed[1]["header"] == "L'Épée."
    assert parsed[2]["header"] == "OFFENSIVE"                 # folio stripped
    assert parsed[3]["header"] == "" and parsed[4]["header"] == ""   # folio only / plate label
    assert parsed[5]["header"] == "Applications de la Leçon."  # the book's own spelling
    # since 2026-12-31 "none" is read again where the detector sees a head
    # (André 143, Danet 261, Gomard 151), and the reading counts
    # -- but not one word no other page has: a number misread (Lafaugère 372)
    assert parsed[6]["header"] == "DU CHANGEMENT D'ENGAGEMENT."
    assert parsed[7]["header"] == ""
    # the head already sits at the top of the body (Jacob 111; with its folio,
    # Gomard 42; over a chapter title, Danet 261): moved up, not duplicated
    for body, head, rest in (("\nPREMIÈRE LEÇON.\n\nDégagez à la main", "PREMIÈRE LEÇON.", "Dégagez à la main"),
                             ("\n26: INTRODUCTION.\n\nLes armes", "INTRODUCTION.", "Les armes"),
                             ("DES ARMES.\n\nCHAPITRE V.\nDES PASSES.", "DES ARMES.", "CHAPITRE V.\nDES PASSES.")):
        p2 = [{"header": head, "body": "x"}, {"header": "", "body": body}]
        assert apply_read_heads(p2, ["HEADER: " + head + "\nBODY_TEXT:\nx", "BODY_TEXT:\n" + body],
                                {"1": {"text": head}}) == 1
        assert p2[1] == {"header": head, "body": rest}, p2
        # on the section's first page the line is its title: left to the usual promotion
        p2 = [{"header": "", "body": body}]
        assert apply_read_heads(p2, ["BODY_TEXT:\n" + body], {"0": {"text": head}}) == 0
    # exact match takes the book's usual punctuation (LaMarche 113 "L'Épée")
    # ... the MOST common spelling, not the first met (LaMarche's title page
    # prints "L'ÉPÉE" once, every page after "L'Épée.")
    p3 = [{"header": "L'ÉPÉE"}, {"header": "L'Épée."}, {"header": "L'Épée."}, {"header": "", "body": "x"}]
    r3 = ["HEADER: L'ÉPÉE\nBODY_TEXT:\ny", "HEADER: L'Épée.\nBODY_TEXT:\ny",
          "HEADER: L'Épée.\nBODY_TEXT:\ny", "BODY_TEXT:\nx"]
    assert apply_read_heads(p3, r3, {"3": {"text": "L'Épée"}}) == 1
    assert p3[3]["header"] == "L'Épée."


def test_second_reading_keeps_a_chapter_numeral():
    # 2026-12-31: «CHAPITRE IV» lost its numeral as a roman page number, then
    # took the book's «CHAPITRE V» (André, 40 pages); «11» is «II»; «XIIII» is
    # no numeral. The page number beside a head still goes.
    from _ocr_heads import _read_head_text
    from _margins import number_only
    assert _read_head_text("CHAPITRE IV") == "CHAPITRE IV" and _read_head_text("CHAPITRE 11") == "CHAPITRE II"
    assert _read_head_text("27 OFFENSIVE") == "OFFENSIVE" and _read_head_text("PRÉFACE. xvij") == "PRÉFACE."
    assert all(number_only(t) for t in ("— 50 —", "xvij", "-- g --", "324·")) and not number_only("LE DUEL.")
    raws = ["HEADER: CHAPITRE V\nBODY_TEXT:\nx"] * 6 + ["BODY_TEXT:\ny", "BODY_TEXT:\nz"]
    parsed = [{"header": "CHAPITRE V", "body": "x"} for _ in range(6)] + [{"header": "", "body": "y"}, {"header": "", "body": "z"}]
    apply_read_heads(parsed, raws, {"6": {"text": "CHAPITRE IV"}, "7": {"text": "CHAPITRE XIIII"}})
    assert parsed[6]["header"] == "CHAPITRE IV" and parsed[7]["header"] == ""


def test_head_box_is_not_the_page_number_box():
    # Grisier scan 309: number and head both 0.86 -- the wide one is the head
    from _margins import head_boxes
    page = {"boxes": [["page_header", 0.86, [0.776, 0.09, 0.81, 0.115]], ["page_header", 0.86, [0.363, 0.091, 0.61, 0.104]],
                      ["page_header", 0.7, [0.1, 0.17, 0.9, 0.19]]]}           # a title further down is not
    assert head_boxes(page) == [[0.363, 0.091, 0.61, 0.104]]


def test_heads_the_detector_does_not_see_are_titles():
    # 2026-12-31, 34 books: repeated nearby = a head (Bruno's table heads,
    # misread or not); else a title (Edom, Cloutier); alone on the page = a
    # half-title (Grisier «LE DUEL.»). A head the reviewer set is left.
    from _ocr_heads import settle_disputed_heads
    page = lambda h, b, n="": {"header": h, "body": b, "page_raw": n}
    P = [page("(Segue Quarto Quadro)", "a"), page("(Segue Quadro Quadro)", "b"), page("(Segue Quarto Quadro)", "c"),
         page("ACTIONS SUR LE FER", "d"), page("Enveloppement", "L'enveloppement représente"), page("ACTIONS SUR LE FER", "e"),
         page("LE DUEL.", ""), page("§. 11.", "La Picca"), page("", "x"), page("§. 12.", "L'Allabarda")]
    settle_disputed_heads(P, {0, 1, 2, 4, 6, 7, 9}, skip={7})
    assert [p["header"] for p in P[:3]] == ["(Segue Quarto Quadro)", "(Segue Quadro Quadro)", "(Segue Quarto Quadro)"]
    assert P[4]["header"] == "" and P[4]["body"] == "Enveloppement\n\nL'enveloppement représente"
    assert P[6]["header"] == "" and P[6]["body"] == "LE DUEL."
    assert P[7]["header"] == "§. 11." and P[9]["body"] == "§. 12.\n\nL'Allabarda"
    # the title the body already has is not set twice, over however many lines
    P = [page("CONSEILS POUR LE DUEL", "CONSEILS\nPOUR LE DUEL\n\nAvec")]
    settle_disputed_heads(P, {0})
    assert P[0]["body"] == "CONSEILS\nPOUR LE DUEL\n\nAvec"


def test_chapter_numeral_read_as_page_number():
    # Vigeant: «III» over «PREMIÈRES ARMES» was in no translation
    from _ocr_heads import chapter_numerals
    page = lambda n, b: {"header": "", "body": b, "page_raw": n}
    P = [page("34", "texte"), page("III", "PREMIÈRES ARMES\n\nLe coup"), page("36", "texte")]
    assert chapter_numerals(P) == 1 and P[1]["body"].startswith("III\n\nPREMIÈRES") and P[1]["page_raw"] == ""
    # «I» is the printed page 1 (Girard 8); the title has its own number (Marchionni 206)
    for P in ([page("I", "MANIERE DE MONTER\n\nLa"), page("2", "texte")],
              [page("VIII", "CAPITOLO IX.\n\nDelle Accademie"), page("191", "texte")]):
        assert chapter_numerals(P) == 0


def test_text_run_into_the_running_head():
    # Danet 130, 218: the page's first line was read into the head and was in
    # no translation; Danet 260 has the word twice
    from _ocr_heads import split_head_and_text
    P = [{"header": "L'ART", "body": "x"} for _ in range(6)]
    P += [{"header": "L'ART donner de préférence le titre de Parade de Seconde.", "body": "Autre."},
          {"header": "L'ART de l'épée,", "body": "de l'épée, les voltes"}, {"header": "L'ART PARADE DE TIERCE", "body": "y"}]
    assert split_head_and_text(P) == 2
    assert P[6] == {"header": "L'ART", "body": "donner de préférence le titre de Parade de Seconde.\nAutre."}
    assert P[7]["body"] == "de l'épée, les voltes" and P[8]["header"] == "L'ART PARADE DE TIERCE"
    # further lines of the HEADER field are text; a plate's label is not
    r = parse_vlm_response("PAGE_NUMBER: 130\nHEADER: L'ART de Tierce, & ripostez Quarte sur les Armes, comme dessus:\n"
                           "En rompant la mesure, la même chose.\n\nBODY_TEXT:\nDégagement")
    assert r["body"] == "En rompant la mesure, la même chose.\n\nDégagement"


def test_small_letter_head_in_a_book_of_capital_heads():
    # Cloutier's chapter titles, André 215; not a misread head (Grisier 407)
    from _ocr_heads import title_head_verdicts
    H = ["DEUX ÉCOLES D'ARMES"] * 40 + ["Calamité nécessaire.", "Deux écoles d'armis", "Fig. 73. — Fac-simile du procès"]
    assert title_head_verdicts(H, ["x"] * len(H)) == {40: "move"}
    # the same chapter number in two parts of the book: two titles (Grisier 145, 566)
    H = ["CHAPITRE III."] + ["LE DUEL."] * 20 + ["CHAPITRE III."]
    assert set(title_head_verdicts(H, ["x"] * len(H))) == {0, 21}


def test_note_broken_in_a_word_joins_its_own_second_half():
    # Florio 13, Marchionni 172, 176, Masiello 1902 saber 55: the next page's
    # text begins lowercase too, and "Scien-" + "benchè" were glued
    P = [{"body": "Testo.\n\n(2) … come feci nella Scien-"},
         {"body": "benchè conobbero le figure.\n\nza della scherma, perchè inutili. Le figure sono utili."},
         {"body": "La Scienza benchè antica"}]
    dehyphenate_across_pages(P)
    assert P[0]["body"].endswith("nella Scienza della scherma, perchè inutili.")
    assert P[1]["body"].startswith("benchè conobbero") and P[1]["body"].endswith("Le figure sono utili.")
    # an ordinal's stop ends no sentence («2. e Je croise …», Danet 217)
    from _ocr_text import _not_after_title
    t = "vite.\n2. e Je croise votre lame"
    assert not _not_after_title(t, re.search(r"(?<=2)\.", t)) and _not_after_title(t, re.search(r"\.", t))


def test_note_goes_on_under_the_next_page_text():
    # Cordelois 288, Masiello 1887 343: joined only where one paragraph fits
    from _ocr_text import join_split_notes
    note = "Texte.\n\n² Le maître devra toujours"
    P = [{"body": note}, {"body": "— Parez quarte.\n\nlui indiquer d'avance la parade.\n\n³ Autre note."}]
    assert join_split_notes(P) == 0                       # «²» opens no note block on its own
    note = "Texte (1).\n\n(1) Le maître devra toujours"
    P = [{"body": note}, {"body": "— Parez quarte.\n\nlui indiquer d'avance la parade.\n\n(1) Autre note."}]
    assert join_split_notes(P) == 1
    assert P[0]["body"].endswith("devra toujours lui indiquer d'avance la parade.")
    assert P[1]["body"] == "— Parez quarte.\n\n(1) Autre note."
    for nxt in ("Il pare.\n\nlui indiquer.\n\nde tierce.",               # two that could be it
                "il pare.\n\nlui indiquer.", "Il pare.\n\nlui.\n\nA.\n\nB.\n\nC."):   # text runs on; mid-page
        P = [{"body": note}, {"body": nxt}]
        assert join_split_notes(P) == 0, nxt


def test_quoted_sentences_left_in_their_language():
    from _tx_checks import quotations_left
    assert quotations_left("He says: “Unguibus et pugnis, dein fustibus atque ita porro.” Then he goes on.")[0][1] == "Latin"
    assert quotations_left("« Ma di leggier poi langue e si reprime.")[0][1] == "Italian"
    assert quotations_left("Les Athéniens sont les premiers qui ont donné ce jeu.")[0][1] == "French"
    for ok in ("The <i>riposte</i> is made from the parry of <i>quarta bassa</i>, and it is quick.",
               "Cloutier, de La Croix, de Chambrier, Dauchez de Beaubert, de Chauvigny.",
               "He cites <i>De arte gladiatoria et de usu eius</i> (On the Gladiator's Art) twice.",
               "[Accedunt excerptiones chronologicæ ad usum scholarum]"):
        assert quotations_left(ok) == [], ok


def test_quotation_left_is_asked_for_on_its_own():
    import _translate as T
    page = ("Gladiators had two rewards: “missio ad victos, rudis ad victores est.” These were the wooden "
            "sword and the release from the arena.")
    seen, keep, cut = [], T.translate_with_llama, T.LAST_CUT
    T.LAST_CUT = False
    try:
        T.translate_with_llama = lambda p, **k: seen.append(p) or "Release to the defeated, the wooden sword to the victors."
        got = []
        out = T.translate_quotations_left(page.replace("Gladiators had two rewards: ", "Gladiators had two rewards.\n"),
                                          "Al vinto «missio ad victos», ora vedi.", got)
        assert "“Release to the defeated, the wooden sword to the victors.”<fn>Latin in the original</fn>" in out, out
        assert "Al vinto" in seen[0] and got[0][0] == "Latin"
        # a reply that is no translation leaves the words for the review report
        T.translate_with_llama = lambda p, **k: "missio ad victos, rudis ad victores est."
        same = "He says.\nmissio ad victos, rudis ad victores est."
        assert T.translate_quotations_left(same, "x") == same
    finally:
        T.translate_with_llama, T.LAST_CUT = keep, cut


def test_host_tools_import_without_pymupdf():
    # PyMuPDF is in the container only; a module the host tools import
    # (keep_english, edit_page, repoint_fixes) must not need it (2026-12-31)
    import subprocess
    code = ("import sys; sys.modules['fitz'] = None; sys.path.insert(0, %r); "
            "import keep_english, edit_page, repoint_fixes, apply_review" % str(Path(__file__).resolve().parent.parent / "pipeline"))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]


def test_caption_case_no_capital_after_italic_term():
    # Sentence case capitalised the word after every kept (italic) term:
    # Baudry Fig. 7 "... to avoid the <i>riposte</i> Is hit on the arm",
    # La Boëssière "<i>Riposte</i> Of prime". Only the caption's start.
    src = "Fig. 7. — Le tireur qui reste fendu pour éviter la riposte est touché au bras."
    out = match_case(src, "Fig. 7. — The fencer who remains in the lunge to avoid the <i>riposte</i> is hit on the arm.")
    assert "<i>riposte</i> is hit" in out and out.startswith("Fig. 7.")
    out = match_case("Riposte de prime avec opposition de la main gauche.",
                     "<i>Riposte</i> of prime with opposition of the left hand.")
    assert out == "<i>Riposte</i> of prime with opposition of the left hand."
    # still capitalises the start, and all-caps / title case are unchanged
    assert match_case("La fente.", "the lunge.") == "The lunge."
    assert match_case("PARADE DE TIERCE", "Parry of <i>tierce</i>") == "PARRY OF <i>TIERCE</i>"

def test_overrides_caption_decisions():
    # An engraved caption the OCR misread (La Boëssière Pl. 4 read "Coup de
    # lance") is corrected in the overrides file: the corrected caption
    # replaces the OCR's, its stale English is dropped so step 2 translates
    # it, a page with no figure recorded gets one, a caption_en decision
    # wins, and re-applying changes nothing.
    ov = _load_overrides_module()
    o = {"headers": {}, "terms": {}, "fix": [], "pages": {
        346: {"caption": "Coup de tierce, 3e coup paré dans la même position en tierce."},
        362: {"caption": "Coup de tems pris en quarte sur les armes."},
        96: {"caption": "Fig. 3. — Épée à pointe d'arrêt.", "figure": "inset"},
        376: {"caption_en": "Plate 19. Riposte of prime with opposition of the left hand."}}}
    fmap = {"345": [{"kind": "plate", "caption": "Coup de lance 3e coup", "caption_en": "Lance hit."}],
            "375": [{"kind": "plate", "caption": "Pl. 49.", "caption_en": "Pl. 49."}]}
    changed, need = ov.apply_captions(fmap, o)
    assert changed == 4
    assert fmap["95"][0]["kind"] == "inset"          # a missed figure on a text page
    assert fmap["345"][0]["caption"].startswith("Coup de tierce") and "caption_en" not in fmap["345"][0]
    assert fmap["345"][0]["decided"] is True
    assert fmap["361"] == [{"kind": "plate", "caption": "Coup de tems pris en quarte sur les armes.", "decided": True}]
    assert fmap["375"][0]["caption_en"].startswith("Plate 19.")
    assert need == [96, 346, 362]                   # still to be translated
    fmap["345"][0]["caption_en"] = "Tierce attack, ..."
    assert ov.apply_captions(fmap, o)[0] == 0        # idempotent, English kept
    assert fmap["345"][0]["caption_en"] == "Tierce attack, ..."


def test_overrides_fix_prepend_is_idempotent_and_case_insensitive():
    # A decision recorded once must apply cleanly on every run: re-applying
    # never duplicates, and a retranslation that already produced the line
    # in another case ("PLATE V") counts as present.
    ov = _load_overrides_module()
    o = {"headers": {}, "terms": {}, "pages": {}, "fix": [{"scan": 1, "prepend": "Plate V."}]}
    tr = ["Thrust made in a lunge.", "x"]
    assert ov.apply_fixes(tr, o) == (1, [])
    assert tr[0] == "Plate V.\n\nThrust made in a lunge."
    assert ov.apply_fixes(tr, o) == (0, [])                 # idempotent
    tr2 = ["PLATE V\n\nThrust made in a lunge.", "x"]
    assert ov.apply_fixes(tr2, o) == (0, []) and tr2[0].startswith("PLATE V\n")


def test_overrides_fix_addition_is_idempotent_and_heals_copies():
    # A replace that contains its own find grew one copy per run
    # (Kirchhoffer scan 80 "from back to back to back to", LaMarche scan 4
    # "THE THE ... ÉPÉE", Jacob-André scan 45 "words::", 2026-11-05).
    ov = _load_overrides_module()
    o = {"headers": {}, "terms": {}, "pages": {},
         "fix": [{"scan": 1, "find": "deliver the cut from", "replace": "deliver the cut from back to"},
                 {"scan": 2, "find": "ÉPÉE\nBY", "replace": "THE ÉPÉE\nBY"},
                 {"scan": 3, "find": "fateful words", "replace": "fateful words:"}]}
    tr = ["One can also deliver the cut from\n", "ÉPÉE\nBY\nLA MARCHE", "these fateful words\n"]
    assert ov.apply_fixes(tr, o) == (3, [])
    once = list(tr)
    assert once == ["One can also deliver the cut from back to\n", "THE ÉPÉE\nBY\nLA MARCHE",
                    "these fateful words:\n"], once
    assert ov.apply_fixes(tr, o) == (0, []) and tr == once     # second run: no change
    stacked = ["One can also deliver the cut from back to back to back to\n",
               "THE THE THE THE ÉPÉE\nBY\nLA MARCHE", "these fateful words::\n"]
    ov.apply_fixes(stacked, o)
    assert stacked == once, stacked                             # copies collapse to one


def test_overrides_fix_find_reports_obsolete():
    ov = _load_overrides_module()
    o = {"headers": {}, "terms": {}, "pages": {},
         "fix": [{"scan": 1, "find": "ON THE REMISE", "replace": "OF THE REMISE"},
                 {"scan": 2, "find": "gone", "replace": "new"}]}
    tr = ["title ON THE REMISE", "retranslated text"]
    applied, missing = ov.apply_fixes(tr, o)
    assert (applied, missing) == (1, [2]) and tr[0] == "title OF THE REMISE"
    assert ov.apply_fixes(tr, o) == (0, [2])                # already applied: silent


def test_overrides_table_fix():
    # Masiello 1887 scan 709: a table cell said "transport of quarta" where
    # the scan prints «trasporto di terza». Table English lives in
    # tables.json, which [[fix]] never reached; [[table_fix]] edits it,
    # re-applying changes nothing, a vanished find is reported.
    ov = _load_overrides_module()
    o = {"headers": {}, "terms": {}, "pages": {}, "fix": [], "table_fix": [
        {"scan": 709, "find": "transport of <i>quarta</i>", "replace": "transport of <i>terza</i>"},
        {"scan": 2, "find": "gone", "replace": "new"}]}
    tmap = {"708": {"src": ["<table>…</table>"], "en": [None, "<td>transport of <i>quarta</i></td>"]},
            "1": {"src": ["x"], "en": ["<td>retranslated</td>"]}}
    assert ov.apply_table_fixes(tmap, o) == (1, [2])
    assert tmap["708"]["en"][1] == "<td>transport of <i>terza</i></td>"
    assert ov.apply_table_fixes(tmap, o) == (0, [2])        # already applied: silent


def test_overrides_extraction_wins_and_validation():
    # Gomard scan 314/315: two adjacent 9->0 misreads the reconciler can't
    # catch -- the recorded decision must win over reconciliation.
    import tempfile, os
    ov = _load_overrides_module()
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/b.overrides.toml", "w").write(
            '[pages.2]\npage_number = "298"\nheader = ""\n')
        o = ov.load("b", d)
        parsed = [{"header": "A"}, {"header": "DU DESARMEMENT."}]
        nums = ov.apply_extraction(parsed, ["207", "208"], o)
        assert nums == ["207", "298"] and parsed[1]["header"] == ""
        open(f"{d}/c.overrides.toml", "w").write('[pages.3]\npagenumber = "1"\n')
        try:
            ov.load("c", d); assert False, "typo key must be rejected"
        except ov.OverridesError:
            pass
        try:
            ov.apply_extraction([{}], ["1"], ov.load("b", d)); assert False, "past end"
        except ov.OverridesError:
            pass
    assert ov.load("missing", "/nonexistent")["pages"] == {}


def test_overrides_parse_page_spec():
    ov = _load_overrides_module()
    assert ov.parse_page_spec("12,40-42, 12") == [12, 40, 41, 42]
    for bad in ("12-", "a", "42-40"):
        try:
            ov.parse_page_spec(bad); assert False, bad
        except ov.OverridesError:
            pass


def _layout_mod():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    return importlib.import_module("_layout")


def test_layout_running_head_decisions():
    # Box shapes from real pages (label, score, [x0, y0, x1, y1] fractions).
    L = _layout_mod()
    band = (0.087, 0.114, 0.031)                       # Gomard's running-head position
    head = {"boxes": [["page_header", 0.91, [0.09, 0.090, 0.74, 0.100]],
                      ["text", 0.98, [0.08, 0.12, 0.74, 0.90]]]}
    assert L.running_head(head, band, vlm_header=True)[:2] == (True, False)
    # Gomard scan 271: the detector merged the running head into the first
    # paragraph box, which starts at the running-head position; olmOCR saw it.
    merged = {"boxes": [["text", 0.98, [0.08, 0.092, 0.74, 0.302]]]}
    assert L.running_head(merged, band, vlm_header=True)[:2] == (True, False)
    # Gomard scan 349: a sideways plate caption -- tall and narrow, not a head
    rotated = {"boxes": [["picture", 0.94, [0.12, 0.164, 0.86, 0.766]],
                         ["page_header", 0.55, [0.89, 0.191, 0.92, 0.741]]]}
    assert L.running_head(rotated, band, vlm_header=False)[:2] == (False, False)
    # Gomard scan 39, INTRODUCTION: title only, text starts well below the band
    opener = {"boxes": [["section_header", 0.85, [0.35, 0.21, 0.65, 0.23]],
                        ["text", 0.98, [0.08, 0.35, 0.74, 0.90]]]}
    assert L.running_head(opener, band, vlm_header=False)[:2] == (False, False)
    # the OCR claims a head the geometry doesn't show -> unsure, flagged
    assert L.running_head(opener, band, vlm_header=True)[:2] == (False, True)
    # band from confident heads; too few -> None
    pages = [head] * 12
    b = L.header_band(pages)
    assert b and b[0] < 0.095 < b[1]
    assert L.header_band([head] * 3) is None


def test_caps_line_split_word_and_tac_au_tac():
    # Real Qwen3.8 output (Gomard scan 239, translation model test): an
    # all-caps heading word reassembled in mixed case, and the idiom "du tac
    # au tac" rendered word for word.
    assert fix_known_garbles("RIPostes AFTER THE PARRIES OF THE HIGH LINES.") \
        == "RIPOSTES AFTER THE PARRIES OF THE HIGH LINES."
    assert fix_known_garbles("RIPPOSTES AFTER THE PARRIES") == "RIPOSTES AFTER THE PARRIES"
    # the full run: back to capitals at the end (scan 244), and "at the"
    # (scans 242, 246)
    assert fix_known_garbles("RIPostES <i>TAC-AU-TAC</i>.") == "RIPOSTES <i>TAC-AU-TAC</i>."
    assert fix_known_garbles("RIPOSTES AT THE <i>TAC-AU-TAC</i>.") == "RIPOSTES <i>TAC-AU-TAC</i>."
    assert fix_known_garbles("the speed of the <i>tac-au-tac</i>") == "the speed of the <i>tac-au-tac</i>"
    assert fix_known_garbles("je ne parle pas du tac au tac qui est foudroyant") \
        == "je ne parle pas du tac au tac qui est foudroyant"
    # ordinary prose is left alone (McDonald-style names, sentence case)
    assert fix_known_garbles("He met McDonald at the salle.") == "He met McDonald at the salle."
    src = "RIPOSTES DU TAC AU TAC."
    out = enforce_kept_terms("RIPOSTES FROM THE TAC TO THE TAC.", src)
    assert out == "<i>RIPOSTES</i> <i>TAC-AU-TAC</i>.", out   # riposte italic in every form (2026-10-31)
    # the older output's "ripostes of the tac-au-tac" (Prévost) reads the same way
    assert enforce_kept_terms("such as the ripostes of the tac au tac", "du tac au tac") \
        == "such as the <i>ripostes</i> <i>tac-au-tac</i>"
    assert "<i>tac-au-tac</i>" in enforce_kept_terms("a riposte du tac au tac follows", "du tac au tac")
    # Qwen3.8 left the French article: "the du tac-au-tac riposte"
    assert enforce_kept_terms("The du <i>tac-au-tac</i> <i>riposte</i> is", "du tac au tac") \
        == "The <i>tac-au-tac</i> <i>riposte</i> is"


def test_margin_notes_detect_and_copy_check():
    # Gomard scan 61 (detector boxes, as fractions): main column 0.07-0.75,
    # three shoulder notes at x 0.75-0.93. The first filter used the
    # book-wide median column edge (0.78) and missed all three -- pages
    # alternate left/right, so each page's own column must be used.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    M = importlib.import_module("_margins")
    page = {"boxes": [
        ["page_header", 0.89, [0.72, 0.09, 0.75, 0.11]],
        ["text", 0.98, [0.07, 0.12, 0.75, 0.65]],
        ["text", 0.91, [0.75, 0.18, 0.93, 0.23]],
        ["text", 0.92, [0.75, 0.41, 0.92, 0.48]],
        ["text", 0.98, [0.07, 0.65, 0.74, 0.82]],
        ["text", 0.92, [0.75, 0.66, 0.92, 0.68]],
        ["picture", 0.79, [0.62, 0.96, 0.82, 0.98]]]}
    notes = M.detect_notes(page)
    assert [round(n[1], 2) for n in notes] == [0.18, 0.41, 0.66]
    # the OCR model's pasted copy of a note is recognised, real prose isn't
    assert M._is_copy("Il reconnaît trois gardes principales.", "Il reconnaît trois gardes principales.")
    assert not M._is_copy("Giganti a fait faire un grand pas à l'escrime, et il mérite que son "
                          "nom soit placé à côté de ceux d'Agrippa.", "Progrès dus à Giganti.")
    # a chapter title shares all its few words with a longer note on the
    # page but is not a copy of it (Gomard scans 156 / 236 -- one-sided
    # overlap deleted 14 titles)
    assert not M._is_copy("DE LA RIPOSTE.", "Valeur de la riposte.")
    assert not M._is_copy("DU COUP ET DE LA BOTTE.",
                          "Pour définir une attaque, il faut nommer le coup et la botte.")


def test_margin_notes_duplicate_year_box_and_tie_break():
    # Gomard scans 37/38/60/72 (bibliography): the detector also boxed a
    # note's year line on its own -- "1778." inside "1778. Nicolas Demeuse.",
    # "1786." just above "1786. Encyclopédie méthodique." -- so the year came
    # out as a second note. And on scan 37 "1801. Bertrand." sits by the
    # line "trand, maître d'armes. Paris, an IX", whose words tie with the
    # page's first entry ("maître en fait d'armes. Londres"): the tie goes to
    # the entry at/after the previous note's, not the first on the page.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    M = importlib.import_module("_margins")
    notes = [{"box": [0.773, 0.232, 0.929, 0.255], "text": "1778. Nicolas Demeuse."},
             {"box": [0.829, 0.232, 0.876, 0.242], "text": "1778."},
             {"box": [0.828, 0.268, 0.875, 0.279], "text": "1786."},
             {"box": [0.765, 0.278, 0.939, 0.306], "text": "1786. Encyclopédie méthodique."},
             {"box": [0.13, 0.337, 0.176, 0.347], "text": "1841."},
             {"box": [0.08, 0.337, 0.222, 0.361], "text": "1841. Freidrich Köthe."},
             {"box": [0.108, 0.404, 0.196, 0.429], "text": "1841. Lafaugère."}]
    assert [n["text"] for n in M._dedupe(notes)] == [
        "1778. Nicolas Demeuse.", "1786. Encyclopédie méthodique.",
        "1841. Freidrich Köthe.", "1841. Lafaugère."]

    class Page:                                   # just what anchor() reads
        rect = type("R", (), {"width": 100.0, "height": 100.0})()
        def get_text(self, kind):
            return [(x, 31.0, x + 8, 33.0, w) for x, w in
                    ((10, "trand,"), (20, "maître"), (30, "d’armes."), (40, "Paris,"), (50, "an"))]
    paras = ["royale de Paris et maître en fait d'armes. Londres.",
             "La théorie pratique de l'Escrime pour la pointe seule.",
             "Encyclopédie méthodique. Paris, 1786.",
             "L'escrime appliquée à l'art militaire, par le citoyen Bertrand, "
             "maître d'armes. Paris, an ix."]
    box = [0.81, 0.31, 0.89, 0.33]
    assert M.anchor(Page(), {"boxes": []}, box, paras)[0] == 0          # no earlier note
    assert M.anchor(Page(), {"boxes": []}, box, paras, after=2)[0] == 3
    # sentence position: the same answer whatever order a set iterates in
    import subprocess
    code = ("import sys; sys.path.insert(0, %r); import _margins as M; "
            "print(M._position('Voici la garde du maître. Puis les lames se croisent.', "
            "['garde', 'lames']))" % str(Path(M.__file__).parent))
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env={**__import__("os").environ, "PYTHONHASHSEED": str(s)}).stdout
            for s in range(6)}
    assert len(outs) == 1, outs


def test_margin_note_renders_as_note_line():
    # ⟦MARGIN: …⟧ must never be drawn as raw brackets: it becomes a note line
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        lines = R.layout("⟦MARGIN: Riposting at a lost tempo.⟧\n\nThe <i>riposte</i> follows.",
                         300, 10)
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    notes = [l for l in lines if getattr(l, "note", False)]
    assert notes and "⟦" not in "".join(t for l in lines for t, _ in l.spans)


def test_boundary_strips_trailing_hyphen():
    assert match_boundary_punctuation("the move was per-", "le mouvement fut par-") \
        == "the move was per"


def test_interrupted_translation_resumes_with_state():
    # A whole-book run saves after every page; a crash or cancel resumes
    # after the last saved page with the footnote state it had then. Saved
    # pages whose source changed since invalidate the save; later pages
    # changing don't (they weren't translated yet).
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        Path(d, "intermediate").mkdir()
        fps = ["a", "b", "c", "d"]
        st = {"fn_seen": {"feinte"}, "footnoted_seen": {"coulé"}, "fn_state": {"open": True}}
        stamps = [["cbd42c1", "2026-09-29"], ["cbd42c1", "2026-09-30"]]
        save_partial(d, fps, ["p1", "p2"], ["Qwen3.8", "Qwen3.8"], st, stamps)
        done, models, st2, stamps2 = load_partial(d, fps)
        assert done == ["p1", "p2"] and models == ["Qwen3.8", "Qwen3.8"]
        assert st2 == st and stamps2 == stamps
        assert load_partial(d, ["a", "b", "c", "CHANGED"]) is not None
        assert load_partial(d, ["a", "CHANGED", "c", "d"]) is None
        assert load_partial(d, ["a", "b", "c"]) is None          # page count changed
        Path(d, "intermediate", "translation.partial.json").write_text("{trunc")
        assert load_partial(d, fps) is None


def test_interrupted_ocr_resumes_and_rereads_failed_pages():
    # An OCR run saves the raw responses after every page; a rerun reuses
    # them, reads failed pages again, and ignores the save if the scan's
    # page count or crop changed.
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        crop = (0.0, 0.05, 0.0, 0.0)
        save_ocr_partial(d, 5, crop, ["PAGE_NUMBER: 1", "[VLM Error: timeout]", "BODY_TEXT: x"])
        assert load_ocr_partial(d, 5, crop) == ["PAGE_NUMBER: 1", None, "BODY_TEXT: x"]
        assert load_ocr_partial(d, 6, crop) == []                 # different scan
        assert load_ocr_partial(d, 5, (0.0, 0.0, 0.0, 0.0)) == []  # crop changed
        save_ocr_partial(d, 5, crop, [])                         # "in progress" marker
        assert load_ocr_partial(d, 5, crop) == []
        Path(d, "raw_ocr.partial.json").write_text("{trunc")
        assert load_ocr_partial(d, 5, crop) == []


def test_reconcile_headers_respects_layout_no_head():
    # Stage 2 (layout detector): on a page the detector is sure prints no
    # running head, the parse must not lift a body title into the header
    # (Prévost scan 203 "HISTORIQUE DU SALUT", set a third down the page)
    # nor carry a neighbour's head onto it (Prévost plate scans 35/39/...:
    # "THÉORIE PRATIQUE DE L'ESCRIME." inherited onto photo plates).
    def pages():
        return [{"header": "THÉORIE PRATIQUE DE L'ESCRIME.", "body": "La garde est la position."},
                {"header": "", "body": "", "figures": [{"kind": "plate"}]},
                {"header": "THÉORIE PRATIQUE DE L'ESCRIME.", "body": "Le coup droit est simple."},
                {"header": "", "body": "HISTORIQUE DU SALUT\n\nDe tout temps il a été d'usage."},
                {"header": "THÉORIE PRATIQUE DE L'ESCRIME.", "body": "Le salut se fait ainsi."}]
    old = pages(); reconcile_headers(old)
    # without layout the title is lifted into the header; the plate stays
    # headless either way now -- this book's plates print no running head
    assert old[3]["header"] == "HISTORIQUE DU SALUT" and old[1]["header"] == ""
    new = pages(); reconcile_headers(new, {1, 3})
    assert new[1]["header"] == "" and new[3]["header"] == ""
    assert new[3]["body"].startswith("HISTORIQUE DU SALUT")
    assert new[0]["header"] == old[0]["header"]                               # others untouched


def test_review_report_coup_blow_check_skips_non_fencing_blows():
    # After the coup -> attack retranslation, 58 "blow" flags survived; most
    # were right: hammer blows (La Boëssière mounting chapter), "blows and
    # wounds" (coups et blessures, Prévost/Jacob), a coup sec on the blade
    # (Spinnewyn x9), a bull's horn (Vauresmont). Real misses still flag.
    import importlib
    import re
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    rx = re.compile(Q.TERM_RULES[0][1], re.I)
    for ok in ("a few light blows of the hammer", "the effect of the hammer blow",
               "the Penal Code on blows and wounds", "strike the blade with a sharp blow",
               "a furious blow of the horn", "end with a sharp blow on the opponent's blade",
               "the effect of a blow with a stick", "very violent hits, real stick blows, without",
               "he throws himself onto the point"):
        assert not rx.search(ok), ok
    for bad in ("Blows called: threaten-disengage", "on the parried blow",
                "THE CUTTING BLOW", "the simple throws"):
        assert rx.search(bad), bad


def test_review_report_lost_title_check():
    # Added after 14 Gomard chapter titles vanished (margin-note copy check)
    # and the review report couldn't see it. Real shapes from Gomard.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    raw = "\nDE LA RIPOSTE.\n\nLa riposte est l'attaque qui suit la parade.\n"
    good_en = "ON THE <i>RIPOSTE</i>.\n\nThe <i>riposte</i> is the attack that follows the parry."
    # printed twice (running head + title): the header alone doesn't count,
    # and a margin note repeating its words ("Valeur de la riposte.") neither
    lost = "\nLa riposte est l'attaque qui suit la parade.\n\n⟦MARGIN: Valeur de la riposte.⟧\n"
    assert Q.title_issues(raw, "DE LA RIPOSTE.", lost, good_en, "DE LA RIPOSTE.")
    kept = "\nDE LA RIPOSTE.\n\nLa riposte est l'attaque qui suit la parade.\n"
    assert not Q.title_issues(raw, "DE LA RIPOSTE.", kept, good_en, "DE LA RIPOSTE.")
    # words shared across a sentence are not the title ("... de la retraite")
    assert Q.title_issues("\nDE LA RETRAITE.\n\nLa retraite.\n", "DE LA RETRAITE.",
                          "\nL'action de se remettre de la retraite.\n", "Retreat.", "DE LA RETRAITE.")
    # a plate label moved into the figure caption is not lost
    assert not Q.title_issues("\nPlanche III.\n\n", "", "\n", "", "", "Planche III. Salut")
    # a plate label joined to its caption on one line (Gomard pdf 350) is the title
    assert not Q.title_issues("\nPlanche V.\n\nCoup tiré en botte de prime\n", "",
                              "\nPlanche V.\n\nCoup tiré en botte de prime\n",
                              "Plate V. — Attack finished in a thrust in prime, parried by prime", "")
    # body title lowercased into the translation (Spinnewyn "preface")
    assert Q.title_issues("\nPRÉFACE\n\npublier ce livre\n", "", "\nPRÉFACE\n\npublier ce livre\n",
                          "preface\n\npublished with the precious collaboration", "")
    assert Q.lead_title("Du dégagement.\n\nLe dégagement est l'action") == "Du dégagement."
    assert Q.lead_title("Le dégagement est l'action de faire\npasser la pointe") == ""


def test_parry_name_cut_short_in_caps_caption():
    # Kirchhoffer scan 31 "PARADE DE QUINTE." came back "PARRY OF QUINT." on
    # two separate translations; the snap-back keeps the caption's capitals.
    assert fix_parry_names("PARRY OF QUINT.", "PARADE DE QUINTE.") == "PARRY OF QUINTE."
    assert fix_parry_names("parry of seventh", "parade de septime") == "parry of septime"
    assert fix_parry_names("A quint is five cards", "parade de quarte") == "A quint is five cards"


def test_page_numbers_roman_front_matter_and_blank_pages():
    # Jacob scans 13-24: roman front matter the OCR half-normalised to
    # arabic ("1, 2, 3, iv, 5, VI, 7, VIII, IX, 10, XI") -> all roman; the
    # main text restarts at 1 and stays arabic.
    raws = ["1", "2", "3", "iv", "5", "VI", "7", "VIII", "IX", "10", "XI", "12",
            "1", "2", "3", "4", "5", "6"]
    out = reconcile_page_numbers(raws, [False] * len(raws), ["texte"] * len(raws))
    assert out[:12] == ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"], out
    assert out[12:] == ["1", "2", "3", "4", "5", "6"], out
    # Spinnewyn scans 8-9: blank pages the OCR gave "10", "11" -- not trusted
    raws = ["10", "11", "8", "9", "10", "11", "12"]
    bodies = ["", "none", "texte", "texte", "texte", "texte", "texte"]
    out = reconcile_page_numbers(raws, [False] * 7, bodies)
    assert out[:2] != ["10", "11"] and all(not x or x.startswith("[") for x in out[:2]), out
    assert out[2:] == ["8", "9", "10", "11", "12"], out


def test_text_page_with_figures_not_folded_into_a_plate():
    # Spinnewyn scans 57 / 101 (the long-standing "56/100" bug): a text
    # page with two figures set in it, body opening mid-sentence. It was
    # folded whole into one "plate caption", which cost the page its folio
    # and turned its running head into a body title. A real plate page
    # (Gomard "Planche III.") still folds.
    text = {"header": "LE RASSEMBLEMENT", "figures": [], "body":
            "temps la main gauche dans le rang (fig. 16).\n\nFig. 16. — Premier mouvement du "
            "rassemblement.\n\nFig. 17. — Deuxième mouvement du rassemblement.\n\nRapporter "
            "ensuite et aussitôt le talon droit contre le talon gauche (fig 17)."}
    plate = {"header": "", "figures": [], "body": "Planche XVII.\n\nParade de Quarte en pointe volante."}
    pages = [text, plate]
    recover_plate_captions(pages)
    assert not pages[0]["figures"] and pages[0]["body"].startswith("temps la main")
    assert pages[1]["figures"] and pages[1]["body"] == ""


def test_page_numbers_shown_only_when_printed():
    # Gomard scan 39 (INTRODUCTION, p. 23 unprinted): OCR invented "1"
    out = reconcile_page_numbers(["21", "22", "1", "24", "25"])
    assert out[2] == "[23]", out
    # a real misread of a printed folio still shows (Prévost 198 read "108")
    assert reconcile_page_numbers(["196", "197", "108", "199"])[2] == "198"
    # roman front matter: arabic junk never becomes a shown roman page
    out = reconcile_page_numbers(["xvi", "xvii", "12", "xix", "xx"], None, ["t"] * 5)
    assert out[2].startswith("["), out
    # a malformed OCR reply (no PAGE_NUMBER field) says nothing: keep the
    # sequence value shown (Jacob scan 77 prints 29, reply omitted it) --
    # but an explicit "none" / invented number stays hidden
    out = reconcile_page_numbers(["27", "28", "", "30"], answered=[True, True, False, True])
    assert out == ["27", "28", "29", "30"], out
    out = reconcile_page_numbers(["27", "28", "none", "30"], answered=[True, True, True, True])
    assert out[2] == "[29]", out
    # old-style roman ending in j (La Boëssière "xij", "viiij")
    out = reconcile_page_numbers(["x", "xj", "xij", "xiij", "xiiij"], None, ["t"] * 5)
    assert out == ["x", "xi", "xii", "xiii", "xiv"], out


def test_kept_term_takes_capitals_in_capital_lines():
    from _rules import TX
    c = TX["caps_kept_terms"]
    assert c("OF THE <i>épée</i> OR THE FOIL.") == "OF THE <i>ÉPÉE</i> OR THE FOIL."
    assert c("PRAISE OF THE <i>épée</i>.") == "PRAISE OF THE <i>ÉPÉE</i>."
    assert c("MONTE-CARLO TOURNAMENT. (An <i>épée</i> bout.)") == "MONTE-CARLO TOURNAMENT. (An <i>épée</i> bout.)"
    assert c("THE <i>épée</i> is the oldest weapon") == "THE <i>épée</i> is the oldest weapon"
    assert c("Duel of the Duke.\n\n<i>épée</i>\n\nThe history", "Duel du duc.\n\nÉPÉE\n\nL'histoire") \
        == "Duel of the Duke.\n\n<i>ÉPÉE</i>\n\nThe history"
    assert c("Royale.\n\n<i>épée</i>\n\nThe history", "Royale.\n\nÉpée\n\nL'histoire") \
        == "Royale.\n\n<i>Épée</i>\n\nThe history"
    assert c("with the <i>épée</i>\n\n<i>épée</i>", "avec l'épée") == "with the <i>épée</i>\n\n<i>épée</i>"


def test_margin_false_notes_dropped():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    M = importlib.import_module("_margins")
    prose = "mot " * 80
    notes = [{"box": [0.8, 0.1, 0.9, 0.12], "text": t} for t in ("309", "ibid.", "Pag.", "36.141 6", "1843.")]
    assert [n["text"] for n in M._drop_false_notes(notes, prose)] == ["1843."]
    short = [{"box": [0.8, 0.1, 0.9, 0.12], "text": t} for t in
             ("Chez", "L'ÉCONOMIE", "Sous l'influence de ce même préjugé, que")]
    assert [n["text"] for n in M._drop_false_notes(short, "SE TROUVE chez M. La Boëssière")] \
        == ["Sous l'influence de ce même préjugé, que"]
    over = [{"box": [0.07, 0.244, 0.24, 0.274], "text": "1828. Encyclopédie moderne 1831"},
            {"box": [0.08, 0.268, 0.22, 0.29], "text": "1834. Heinrich Kiemann."}]
    assert M._trim_overlapping_year(over)[0]["text"] == "1828. Encyclopédie moderne"


def test_stamp_lines_removed_not_the_page():
    # Jacob scan 10: printed edition notice above a library stamp -- keep it
    p = [{"header": "", "figures": [], "body":
          "IL A ÉTÉ TIRÉ À PART :\n\nCent exemplaires sur papier du Japon numérotés à la presse "
          "(1 à 100).\n\nN° d'entrée ... NIG...20238.\nINSTITUT NATIONAL DU SPORT\n"
          "ET DE L'ÉDUCATION PHYSIQUE\nClassement ....L.R....JAC a"},
         # Spinnewyn scan 174: a stamp and nothing else
         {"header": "", "figures": [], "body": "INSTITUT NATIONAL DES SPORTS\nInventaire général :\nBibliothèque Centrale :"},
         # Jacob scan 9: stamp filed as the running head
         {"header": "INSTITUT NATIONAL DES SPORTS", "figures": [], "body": "LE\nJEU DE L'ÉPÉE"},
         # a prose page that mentions sous-officiers keeps its sentence
         {"header": "", "figures": [], "body": "Les sous-officiers de l'école de Joinville apprennent l'escrime "
          "à l'épée avec une méthode très complète et suivie par tous les élèves de la salle."}]
    drop_scan_apparatus(p)
    assert p[0]["body"].startswith("IL A ÉTÉ TIRÉ À PART") and "INSTITUT" not in p[0]["body"] \
        and "Classement" not in p[0]["body"], p[0]["body"]
    assert p[1]["body"] == ""
    assert p[2]["header"] == "" and "JEU DE L'ÉPÉE" in p[2]["body"]
    assert p[3]["body"].startswith("Les sous-officiers")


def test_image_description_becomes_plate():
    from _rules import drop_image_descriptions
    p = [{"body": "[The page contains a black and white illustration of a person in fencing attire, "
                  "holding a sword.]", "figures": []},
         {"body": "[Voir la planche ci-contre] La garde est la position.", "figures": []}]
    drop_image_descriptions(p)
    assert p[0]["body"] == "" and p[0]["figures"] == [{"kind": "plate", "caption": ""}]
    assert p[1]["body"].startswith("[Voir")


def test_small_repairs_commas_and_name_particles():
    assert fix_known_garbles("the arm,, extended") == "the arm, extended"
    assert fix_known_garbles("LETTER-PREFACE FROM MR. A. OF LA FORGE") == "LETTER-PREFACE FROM MR. A. DE LA FORGE"
    assert fix_known_garbles("Count F. of L'Angle-Beaumanoir") == "Count F. de L'Angle-Beaumanoir"
    assert fix_known_garbles("the art of La Boëssière's school") == "the art of La Boëssière's school"


def test_plate_pages_filled_only_if_the_books_plates_carry_heads():
    H = "THÉORIE PRATIQUE DE L'ESCRIME."
    def book(plate_head):
        ps = []
        for k in range(12):
            if k % 3 == 1:
                ps.append({"header": H if plate_head else "", "body": "", "figures": [{"kind": "plate"}]})
            else:
                ps.append({"header": H, "body": "Texte de la page."})
        ps[4]["header"] = ""                      # a plate the OCR gave no head
        return ps
    a = book(False); reconcile_headers(a); assert a[4]["header"] == ""   # Prévost: plates print none
    b = book(True);  reconcile_headers(b); assert b[4]["header"] == H    # Kirchhoffer: they do


def test_plate_label_joined_with_caption():
    assert fix_known_garbles("PLATE V.\n\nBlow delivered as a thrust in prime\nThe blades are crossed.") \
        == "PLATE V. — Blow delivered as a thrust in prime\nThe blades are crossed."
    long = "PLATE II.\n\nFirst paragraph.\n\nSecond paragraph.\n\nThird paragraph."
    assert fix_known_garbles(long) == long            # a text page is left alone


def test_caption_not_borrowed_from_a_neighbouring_plate():
    # Gomard Planche 1re (engraved captions unread) got Planche II's caption
    pages = [{"header": "", "body": "Planche 1re.", "figures": [{"kind": "plate", "caption": ""}]},
             {"header": "Planche II.", "body": "Troisième Position, ou la garde.", "figures": []}]
    recover_plate_captions(pages)
    assert pages[0]["figures"][0]["caption"] == ""


def _cover_module():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        return importlib.import_module("_cover")
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return None


def test_cover_translation_line_single_run():
    # a book translated in one run: revision and date, no page counts
    C = _cover_module()
    if C is None:
        return
    line = C.provenance_line(["Q", "-", "Q"], [["cbd42c1", "2026-09-30"], None,
                                               ["cbd42c1", "2026-09-30"]])
    assert line == "Translated with FencingManualTranslator cbd42c1, September 30, 2026", line


def test_cover_translation_line_partial_retranslation():
    # a partial retranslation must not re-date the whole book: each
    # revision keeps its own pages and dates; pages from before the record
    # existed say "not recorded", never a guessed revision
    C = _cover_module()
    if C is None:
        return
    models = ["Q"] * 6
    stamps = [["54806ab", "2026-09-29"], ["54806ab", "2026-09-30"],
              ["cbd42c1", "2026-10-02"], None, None, None]
    line = C.provenance_line(models, stamps)
    assert line == ("Translated with FencingManualTranslator: "
                    "54806ab, September 29–30, 2026 (2 pages); "
                    "cbd42c1, October 2, 2026 (1 page); not recorded (3 pages)"), line
    assert C.provenance_line(["Q", "Q"], []) == \
        "Translated with FencingManualTranslator (revision and date not recorded)"


def test_cover_translation_line_filled_in_date_range():
    # pages stamped afterwards from the evidence carry a date range and no
    # revision: shown as the dates alone, never "not recorded"
    C = _cover_module()
    if C is None:
        return
    fill = ["", "2026-09-25", "2026-09-29"]
    assert C.provenance_line(["Q", "Q"], [fill, fill]) == \
        "Translated with FencingManualTranslator, September 25–29, 2026"
    assert C.provenance_line(["Q", "Q", "Q"], [fill, fill, ["cbd42c1", "2026-10-02"]]) == (
        "Translated with FencingManualTranslator: September 25–29, 2026 (2 pages); "
        "cbd42c1, October 2, 2026 (1 page)")

def test_cover_date_range_formats():
    C = _cover_module()
    if C is None:
        return
    assert C._date_range(["2026-09-26", "2026-10-02"]) == "September 26 – October 2, 2026"
    assert C._date_range(["2025-12-30", "2026-01-02"]) == "December 30, 2025 – January 2, 2026"


def test_save_fingerprints_stamps_only_retranslated_pages():
    # --pages retranslation stamps just those pages; the others keep theirs
    import tempfile, json
    from _rules import TX
    with tempfile.TemporaryDirectory() as d:
        Path(d, "intermediate").mkdir()
        Path(d, "intermediate", "translated_from.json").write_text(json.dumps(
            {"version": 1, "pages": ["a", "b", "c"], "models": ["Q", "Q", "Q"],
             "stamps": [["old1234", "2026-09-26"], None, None]}))
        TX["_RUN_STAMP"] = ["new5678", "2026-10-02"]
        TX["save_fingerprints"](d, ["a", "B", "c"], translated=[2])
        rec = json.loads(Path(d, "intermediate", "translated_from.json").read_text())
        assert rec["stamps"] == [["old1234", "2026-09-26"], ["new5678", "2026-10-02"], None]
        TX["_RUN_STAMP"] = None


def test_italian_cat2_new_terms_translated_and_noted_once():
    # post-OCR survey terms (2026-09-30): a bare Italian word left in the
    # English becomes its rendering, with one "Italian: <singular>" note
    # per book; "di striscio" wins over bare "striscio"
    from _rules import TX
    seen = set()
    out = TX["enforce_footnoted_terms"]("A feint volante, then two feints volanti.", seen, lang="Italian")
    assert "volant" not in out.replace("Italian: volante", ""), out
    assert out.count("off the blade") == 2 and out.count("<fn>Italian: volante</fn>") == 1, out
    out = TX["enforce_footnoted_terms"]("He hits di striscio.", seen, lang="Italian")
    assert out == "He hits grazing<fn>Italian: striscio</fn>.", out
    out = TX["enforce_footnoted_terms"]("The controazioni of seconda.", seen, lang="Italian")
    assert out == "The counter-actions<fn>Italian: controazione</fn> of seconda.", out


def test_italian_prompt_carries_survey_terms():
    from _rules import TX
    p = TX["prompt_for_language"]("Italian")
    for t in ("<i>coupé</i>", "picchio, picco → beat", "controazione → counter-action",
              "mezzocerchio → half-circle", "mezzo contro", "pancia → belly",
              "off the blade", "write <i>fianconata</i>"):
        assert t in p, t
    assert "picchio" not in TX["prompt_for_language"]("French")


def test_italian_kept_terms_backstop():
    # Italian sample 2026-09-30: Bruno "An sforzo is called..." left bare,
    # Masiello 1902 heading "OF THE RIPONSES" (DELLE RISPOSTE)
    from _rules import TX
    out = TX["enforce_kept_terms"]("The sforzo and the simple sforzi.", lang="Italian")
    assert out == "The <i>sforzo</i> and the simple <i>sforzi</i>.", out
    out = TX["enforce_kept_terms"]("OF THE <i>RIPONSES</i> FROM THE FINAL PARRY", lang="Italian")
    assert "RIPOSTES" in out and "RIPONSES" not in out, out


def test_multiline_prepend_idempotent_and_heals_copies():
    # Jacob scan 49: a two-line prepend compared only the first line, so
    # every overrides run stacked another copy (six by 2026-09-30)
    import _overrides
    fx = {"fix": [{"scan": 1, "prepend": "THE GAME OF THE ÉPÉE\n\nINTRODUCTION"}], "pages": {}}
    pages = ["Are there two kinds of fencing? Yes."]
    _overrides.apply_fixes(pages, fx)
    once = pages[0]
    assert once == "THE GAME OF THE ÉPÉE\n\nINTRODUCTION\n\nAre there two kinds of fencing? Yes.", once
    _overrides.apply_fixes(pages, fx)
    assert pages[0] == once, pages[0]                   # second run: no change
    stacked = ["THE GAME OF THE ÉPÉE\n\nINTRODUCTION\n\n" * 3 + "Are there two kinds of fencing? Yes."]
    _overrides.apply_fixes(stacked, fx)
    assert stacked[0] == once, stacked[0]               # copies collapse to one
    one = {"fix": [{"scan": 1, "prepend": "Plate V."}], "pages": {}}
    pl = ["PLATE V — caption text"]
    _overrides.apply_fixes(pl, one)
    assert pl[0] == "PLATE V — caption text", pl[0]      # single-line: unchanged behaviour


def test_markdown_italics_rendered_markers_untouched():
    # Vauresmont pdf 64: "*Inside line*" printed with its asterisks
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        f = R.markdown_italics
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    assert f("the weapon. — *Inside line*: the quarte") == "the weapon. — <i>Inside line</i>: the quarte"
    assert f("*<i>Reprise</i>.* — Duration") == "<i>Reprise.</i> — Duration"
    assert f("the authors of *Renée Mauperin* put") == "the authors of <i>Renée Mauperin</i> put"
    for keep in ("parry of quarte (*).", "   * In the bout", "* * *", "*", "th the skill* one may"):
        assert f(keep) == keep, keep


def test_dehyphenate_across_page_past_footnote_and_margin():
    # Kirchhoffer scan 12: "se mé-" then the author's footnote, "fier" on
    # the next page (translated "smell of" as two fragments)
    pages = [{"body": "tout le visage. Il faudra se mé-\n\n(1) Cette appellation vient du vieux français."},
             {"body": "fier de certains masques de prix modéré."}]
    dehyphenate_across_pages(pages)
    assert pages[0]["body"] == "tout le visage. Il faudra se méfier\n\n(1) Cette appellation vient du vieux français.", pages[0]
    assert pages[1]["body"] == "de certains masques de prix modéré.", pages[1]
    # a margin note opening the next page is stepped over, kept
    pages = [{"body": "en dedans, en pro-"},
             {"body": "⟦MARGIN: La quinte.⟧\n\nnation, la pointe en dessus."}]
    dehyphenate_across_pages(pages)
    assert pages[0]["body"] == "en dedans, en pronation,", pages[0]
    assert pages[1]["body"] == "⟦MARGIN: La quinte.⟧\n\nla pointe en dessus.", pages[1]


def test_dehyphenate_plain_join_not_cut_by_numbered_paragraph():
    # LaMarche scan 117: a "1." paragraph mid-page must not be taken for a
    # footnote block -- the page still ends "mar-" and joins as before
    pages = [{"body": "Premier point.\n\n1. Un apprentissage sévère et qui doit être mar-"},
             {"body": "qué, même dès les premières leçons."}]
    dehyphenate_across_pages(pages)
    assert pages[0]["body"].endswith("doit être marqué,"), pages[0]
    assert pages[1]["body"] == "même dès les premières leçons.", pages[1]


def test_prose_indent_flush_left_structure_kept():
    # LaMarche pp. 14-16: the OCR indents some paragraphs and not others;
    # drills / braced groups / numbered lists keep their indent
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        lines = R.layout("    You will therefore be moderate, my little man; but there are two things for the defense of which\n"
                         "Go straight { high\n      inside } on the hand, the arm.\n"
                         "    3° Of a guard or solid steel cup, of a diameter of 0.12 approximately\n"
                         "    Break.", 2000, 10)
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    first = lambda k: next(l for l in lines if not l.gap and "".join(t for t, _ in l.spans).strip().startswith(k))
    assert first("You will").indent == 0
    assert not any("".join(t for t, _ in l.spans).startswith(" ") for l in lines if not l.gap)
    assert first("inside").indent > 0
    assert first("3°").indent > 0
    assert first("Break").indent > 0


def test_review_report_italian_rules_only_on_italian_books():
    # Italian glossary checks (2026-09-30). A French book has its own
    # "volant" (LaMarche's garde volante) and quotes Italian titles (Gomard's
    # bibliography): the Italian list must not reach it.
    import importlib
    import re
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    rule = {r[2]: r for r in Q.TERM_RULES_IT}
    assert all(r[2] not in rule for r in Q.TERM_RULES)
    src, wrong, _ = rule["volante → off the blade"]
    assert re.search(src, "una finta volante", re.I)
    assert re.search(wrong, "a flying feint", re.I)
    assert not re.search(wrong, "the flying <i>cartoccio</i>", re.I)       # Florio §65
    assert not re.search(wrong, "at least in the flying actions on the blade.", re.I)  # Barbasetti 90
    assert re.search(wrong, "when the flying double feints are executed", re.I)        # Barbasetti 124
    assert not re.search(wrong, "the first to speak of the flying point.", re.I)       # Masiello 1887 129
    src, wrong, _ = rule["misura → measure"]
    assert re.search(src, "fuori misura", re.I)
    assert not re.search(src, "la distanza ... fuori misura", re.I)         # the book says distance
    assert Q.still_french("Di Antonio Manciolino, Bolognese, opera nova, dove sono tutti "
                          "li documenti e vantaggi che si ponno avere nel mestier de l'armi")
    assert not Q.still_french("The hit must reach the target before the opponent has "
                              "completed his action, in the line of the parry.")


def test_split_check_skips_flush_right_spread_titles():
    # Masiello 1887 synoptic tables (2026-11-17): «II. — Compound actions» is
    # set flush right on the left page and «of two tempi.» opens the right
    # one -- a title printed across the spread, not a split sentence. The
    # check flagged all 72 such pages once the \x06 mark went in.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    spread = ["\n\x06II. — Compound actions\n\n[[TABLE]]\n", "\nof two tempi.\n\n[[TABLE]]\n"]
    assert Q.page_turn_splits(spread) == []
    prose = ["\nwould have the form of a wave 18 mm long\n", "\nand descends from the brain\n"]
    assert [i for i, _, _ in Q.page_turn_splits(prose)] == [0]
    # Lafaugère's tables of feints (2026-12-27): a page opening on a ditto
    # line is kept there by step 1, not a split
    ditto = ["\nThe same three feints and the disengagement,\nidem and the cut-over,\n",
             "\nid. and the seconde,\nid. and the turn,\n"]
    assert Q.page_turn_splits(ditto) == []


def test_fix_status_flags_fixes_that_refire_every_run():
    # Joseph-Renaud scan 172 (2026-11-17): a note fix ending on "will “",
    # then a fix "will “" -> "will “lodge” you,": each apply_overrides run
    # added one more notes block (11 in all), reported only as "pending".
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    base = {"book_fix": [], "pages": {}, "table_fix": [], "headers": {}, "terms": {}}
    chained = dict(base, fix=[
        {"scan": 1, "find": "will “", "replace": "will “\n\n___FOOTNOTES___\n†1 French: x"},
        {"scan": 1, "find": "will “", "replace": "will “lodge” you,"}])
    assert Q.fix_status(["A will “\n"], chained, True) == [(1, "on this page", "loops")]
    folded = dict(base, fix=[
        {"scan": 1, "find": "will “", "replace": "will “lodge” you,\n\n___FOOTNOTES___\n†1 French: x"}])
    assert Q.fix_status(["A will “lodge” you,\n\n___FOOTNOTES___\n†1 French: x"], folded, True) == []
    assert Q.fix_status(["A will “\n"], folded, True) == [(1, "on this page", "pending")]


def test_page_context_off_by_default_and_body_only():
    # PAGE_CONTEXT (experimental): off unless asked for; when on, the
    # previous page's last words and the next page's first words, from
    # the body only (no running head, footnotes or margin notes)
    from _rules import TX
    assert TX["PAGE_CONTEXT"] is False
    assert TX["page_context_block"]({"context": {"prev": "x", "next": "y"}}) == ""
    pages = ["PAGE_NUMBER: 6\nHEADER: FLEURET\nBODY_TEXT:\nprotéger tout le visage. Il faudra se mé-\n\n(1) Cette appellation vient du vieux français.",
             "PAGE_NUMBER: 7\nHEADER: ENTRAINEMENT\nBODY_TEXT:\n⟦MARGIN: Les masques.⟧\n\nfier de certains masques de prix modéré.",
             ""]
    c = TX["neighbour_context"](pages, 1)
    assert c["prev"].endswith("Il faudra se mé-") and "appellation" not in c["prev"] and "FLEURET" not in c["prev"], c
    assert c["next"] == "", c
    c0 = TX["neighbour_context"](pages, 0)
    assert c0["prev"] == "" and c0["next"].startswith("fier de certains") and "MARGIN" not in c0["next"], c0
    TX["PAGE_CONTEXT"] = True
    try:
        blk = TX["page_context_block"]({"context": c})
        assert "do NOT translate" in blk and "se mé-" in blk and blk.endswith("\n\n")
        assert TX["page_context_block"]({"context": {"prev": "", "next": ""}}) == ""
    finally:
        TX["PAGE_CONTEXT"] = False


def test_join_split_sentences_moves_shorter_fragment():
    # Spinnewyn 101/102: "Bien" | "fermer alors la ligne..." was translated
    # "Well" / "then close"; the 1-word start moves onto the next page
    pages = [{"body": "un seul instant le contact de l'épée adverse. Bien"},
             {"body": "fermer alors la ligne de quarte et diriger la pointe en pleine poitrine.\n\nOBSERVATION"}]
    assert join_split_sentences(pages) == 1
    assert pages[0]["body"] == "un seul instant le contact de l'épée adverse."
    assert pages[1]["body"].startswith("Bien fermer alors la ligne de quarte"), pages[1]
    # the end is shorter: it comes back, before page 1's footnote block
    pages = [{"body": "Le soir même je parlais de ce jeune prévôt à mon vieux professeur, qui\n\n(1) Grisier."},
             {"body": "m'aimait tendrement. Il résista longtemps à mes prières répétées."}]
    join_split_sentences(pages)
    assert pages[0]["body"] == "Le soir même je parlais de ce jeune prévôt à mon vieux professeur, qui m'aimait tendrement.\n\n(1) Grisier.", pages[0]
    assert pages[1]["body"] == "Il résista longtemps à mes prières répétées.", pages[1]


def test_join_split_sentences_across_plate_and_margin_never_empties():
    # one plate page between the halves; a margin note opening the next
    # page stays first
    pages = [{"body": "Le coup droit se fait en allongeant le bras, la main"},
             {"body": ""},
             {"body": "⟦MARGIN: Coup droit.⟧\n\nhaute, et en se fendant aussitôt. La suite vient ensuite."}]
    assert join_split_sentences(pages) == 1
    assert pages[0]["body"] == "Le coup droit se fait en allongeant le bras, la main haute, et en se fendant aussitôt.", pages[0]
    assert pages[2]["body"] == "⟦MARGIN: Coup droit.⟧\n\nLa suite vient ensuite.", pages[2]
    # moving the end back would empty page 2: the start goes forward
    pages = [{"body": "Première phrase complète. Et la suite de cette longue phrase qui continue"},
             {"body": "ici."}]
    join_split_sentences(pages)
    assert pages[0]["body"] == "Première phrase complète.", pages
    assert pages[1]["body"] == "Et la suite de cette longue phrase qui continue ici.", pages


def test_join_split_sentences_rejoins_broken_word_without_hyphen():
    # Barbasetti 75: "il ferro av-" | "versario." became "av-versario"
    pages = [{"body": "Il colpo è robusto, specialmente quando non incontrano il ferro av-"},
             {"body": "⟦MARGIN: Nota.⟧\n\nversario. Poi segue il resto della pagina con altro testo."}]
    join_split_sentences(pages)
    assert pages[0]["body"].endswith("il ferro avversario."), pages[0]


def test_join_split_sentences_past_long_footnote_and_prose_ellipsis():
    # Florio 20/21: a footnote of several paragraphs (quotation, reference,
    # comment) after the split; Florio 52: "abbattimenti.... in voler" is
    # prose with an ellipsis, not a contents line
    pages = [{"body": "una diversa loro velocità effetti\n\n(1) Arma antiqua manus.\n\nLucrez. De rer. nat. lib. v.\n\nRilevasi da questa citazione."},
             {"body": "producevano più o meno vantaggiosi. Formò varie serie di movimenti."}]
    assert join_split_sentences(pages) == 1
    assert pages[0]["body"].startswith("una diversa loro velocità effetti producevano più o meno vantaggiosi.\n\n(1) Arma"), pages[0]
    pages = [{"body": "in fare abbattimenti.... in voler essere insomma Cavaliere"},
             {"body": "errante di tutto punto. Il resto della pagina segue qui."}]
    assert join_split_sentences(pages) == 1


def test_join_split_sentences_semicolon_does_not_end_sentence():
    # Jacob 26/27: stopping at "lui dis-je;" left "il deviendrait" on the
    # next page, apart from the prévôt it refers to
    pages = [{"body": "C'était vous. — Vous devriez bien prendre ce petit prévôt,"},
             {"body": "lui dis-je; entre vos mains, il deviendrait incomparable. Grisier résista longtemps."}]
    join_split_sentences(pages)
    whole = "Vous devriez bien prendre ce petit prévôt, lui dis-je; entre vos mains, il deviendrait incomparable."
    assert any(whole in p["body"] for p in pages), pages        # one page has it all


def test_join_split_sentences_leaves_complete_pages_contents_and_capitals():
    for a, b in (("Une phrase finie.", "suite en minuscule."),           # complete page
                 ("Le croisé . . . . . . . . 72", "parades . . . 73"),  # contents
                 ("Et la parade", "Quarte. Un titre en capitale.")):    # next starts upper
        pages = [{"body": a}, {"body": b}]
        assert join_split_sentences(pages) == 0 and pages == [{"body": a}, {"body": b}], (a, b)


def test_join_split_sentences_leaves_ditto_table_lines():
    # Lafaugère pp. 211/212 (2026-12-27): a table of «id.» lines runs across
    # the page break; the «id.» opening p. 212 is no sentence's end and stays
    for a, b in (("Les trois mêmes feintes et le dégagement,\nidem et le coupé,",
                  "id. et la seconde,\nid. et le tour,\nid. et le liement."),
                 ("Les trois mêmes feintes et le dégagement,",
                  "idem        et le coupé,\nid. et la seconde,")):
        pages = [{"body": a}, {"body": b}]
        assert join_split_sentences(pages) == 0 and pages == [{"body": a}, {"body": b}], (a, b)


def test_folio_witness_only_confirms_never_hides():
    # strip-read test pages (2026-10-01): Vauresmont 117 unread by the OCR,
    # La Boëssière xiij/xvj misread; a gathering mark "13", "NONE" on a
    # printed page and a misread "vij" must change nothing
    nums = ["xii", "[13]", "xiv", "[16]", "[8]", "90", "[193]", "[117]", "[150]"]
    strips = {"2": "xiii", "4": "xvi", "5": "vij", "6": "NONE", "7": "13", "8": "117", "9": "NONE"}
    assert apply_folio_witness(nums, strips) == ["xii", "xiii", "xiv", "xvi", "[8]", "90", "[193]", "117", "[150]"]
    assert apply_folio_witness(["XII", "[13]"], {"2": "xiii"}) == ["XII", "XIII"]     # neighbours' case
    # an unnumbered page inside a consistent run (Vauresmont 116, _, 118):
    # the run predicts 117; the strip read must agree. Without a run on both
    # sides, or with a gap that doesn't add up, nothing is shown.
    assert apply_folio_witness(["116", "", "118"], {"2": "117"}) == ["116", "117", "118"]
    assert apply_folio_witness(["116", "", "[118]"], {"2": "117"}) == ["116", "", "[118]"]
    assert apply_folio_witness(["116", "", "120"], {"2": "117"}) == ["116", "", "120"]
    # per-margin readings [top, bottom] (2026-10-09): either margin naming
    # the number confirms it (Jacob-André scan 14 "II"); a chapter number,
    # date or shelf mark in a margin (evals/folio_choice_test.py) and a
    # one-stroke misread ("XIII" for XII) change nothing
    assert apply_folio_witness(["I", "[2]", "[3]"], {"2": ["II", "NONE"], "3": ["NONE", "NONE"]}) == ["I", "II", "[3]"]
    assert apply_folio_witness(["XI", "[12]", "[81]", "[12]"],
                               {"2": ["XIII", "NONE"], "3": ["VIII", "NONE"], "4": ["1883", "267"]}) \
        == ["XI", "[12]", "[81]", "[12]"]
    assert apply_folio_witness(["449", "[450]"], {"2": ["NONE", "450"]}) == ["449", "450"]


def test_plain_math_from_ocr_latex():
    # Masiello's mechanics (~245 places): the OCR writes labelled points and
    # symbols as LaTeX; plain printed text instead, unknown forms left alone
    pages = [{"body": r"il braccio di leva sarà \( PF \), come nel caso; \( T = \frac{1}{2} M V^2 \) e \( \omega'_2 \)"},
             {"body": r"si ha \( \frac{1}{2} M V'_i{}^2 \) e \( \int_0^1 x dx \)"}]
    plain_math(pages)
    assert pages[0]["body"] == "il braccio di leva sarà PF, come nel caso; T = 1/2 M V² e ω'₂", pages[0]
    assert pages[1]["body"].startswith("si ha 1/2 M V'ᵢ² e "), pages[1]
    assert r"\( \int_0^1 x dx \)" in pages[1]["body"]           # no faithful plain form: kept


def test_join_split_sentences_past_section_break_and_quote_marks():
    # LaMarche 43/44: a "* * *" section break is not a footnote marker -- it
    # used to hide the split at the foot of the page
    pages = [{"body": "Premier paragraphe.\n\n* * *\n\nLa surface doit être lisse.\n"
                      "Enfin nous pensons qu'on doit renoncer absolument"},
             {"body": "aux coquilles dont les bords sont relevés. Dans l'attaque, la pointe glisse."}]
    assert join_split_sentences(pages) == 1
    assert "renoncer absolument aux coquilles dont les bords sont relevés." in pages[0]["body"] \
        or pages[1]["body"].startswith("Enfin nous pensons"), pages
    # a real "* " footnote still closes the running text
    pages = [{"body": "Le texte finit ici.\n\n* Note de l'auteur sans point"},
             {"body": "suite qui ne continue rien."}]
    assert join_split_sentences(pages) == 0
    # Gomard 44/45: a quotation running on opens the next page with "«"
    pages = [{"body": "puis la troisième; et enfin la dernière, portant"},
             {"body": "« la main à droite, en dedans vers le genou, sera « la quatrième. Telles sont les gardes."}]
    assert join_split_sentences(pages) == 1
    joined = pages[0]["body"] + " | " + pages[1]["body"]
    assert "portant la main à droite" in joined, joined


def test_report_running_head_spellings():
    # Masiello: one head read three ways; reported once, the reviewer picks
    # the spelling (the commoner can be the misreading: Barbasetti)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    where = {"FERDINANDO MASIELLO": [3, 5], "FERDINANDO MASIEMLO": [7], "FERDINANDO MASIello": [9],
             "INTRODUCTION": [11], "INTRODUCTION.": [12],             # punctuation only
             "CAPITOLO QUARTO": [13], "CAPITOLO QUINTO": [14],         # different chapters
             "CHAPITRE II": [15], "CHAPITRE III": [16],
             "LUIGI BARBASSETTI": [17], "LUIGI BARBASETTI": [18]}
    hmap = {"LUIGI BARBASSETTI": "LUIGI BARBASETTI", "LUIGI BARBASETTI": "LUIGI BARBASETTI"}
    out = Q.head_variants(where, hmap)                                 # Barbasetti: decided
    assert len(out) == 1 and "3 spellings" in out[0][2] and out[0][1] == 7, out


def test_report_point_cut_and_cutting_blow():
    # Gomard pdf 43 / Vauresmont pdf 115: coup de pointe came out "point cut",
    # coup de taille "cutting blow"
    import importlib, re
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    def hits(rules, fr, en):
        return [r for f, w, r in rules if re.search(f, fr, re.I) and re.search(w, en, re.I)]
    assert "coup de pointe → thrust" in hits(Q.TERM_RULES, "Feinte de coup de pointe", "Feint of a point cut")
    assert not hits(Q.TERM_RULES, "Feinte de coup de pointe", "Feint of a thrust")
    assert "coup de taille → cut" in hits(Q.TERM_RULES, "de coup de taille", "of a cutting blow")
    assert "colpo di punta → thrust" in hits(Q.TERM_RULES_IT, "colpo di punta", "a point cut")
    # Gomard scan 264, Jacob-André scan 56: plain tendre came out "stiffly";
    # the slang tendre la perche (Kirchhoffer scan 60) is the one place it belongs
    stiff = "tendre → extend; stiffly only for tendre la perche / la broche"
    assert stiff in hits(Q.TERM_RULES, "apprendre à tendre le fer sur les attaques",
                         "to stick the arm out stiffly on the attacks")
    assert stiff in hits(Q.TERM_RULES, "ceux-ci tendent le bras à tout propos", "stick the arm out stiffly")
    assert not hits(Q.TERM_RULES, "au lieu de lui tendre simplement la perche", "sticking the arm out stiffly")
    assert not hits(Q.TERM_RULES, "tendre le bras", "extend the arm")


def test_report_text_marks():
    # 2026-11-05, from the decision-page review: marks in the English that
    # no check saw. Real shapes; the false alarms each guard is a real page.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    kinds = lambda src, t: [(lv, k) for lv, k, d in Q.text_marks(src, t)]
    row = "cavazione, cut to the head, to the inside face, to the chest, to the belly"
    src_row = "cavazione, sciabolata alla testa, alla figura interna, al petto, alla pancia"
    # a paragraph doubled by a [[fix]] that ran twice; Masiello 1887 scan 683
    # repeats a table row in the source too -- not flagged
    assert (Q.CHECK, "repeated") in kinds("Una riga sola qui.", f"{row}\n\n{row}\n")
    assert not kinds(f"{src_row}\n\n{src_row}", f"{row}\n\n{row}")
    # translator's notes: a mark in the author's own footnote counts (Masiello scan 56)
    ok = "the army.(1) And\n___FOOTNOTES___\n†1 Latin in the original\n(1) “He himself” (Aurel. Victor. c. 33).†1"
    assert not kinds("", ok)
    assert (Q.CHECK, "note") in kinds("", "the army. And\n___FOOTNOTES___\n†1 Latin in the original")
    assert (Q.CHECK, "note") in kinds("", "the army†2. And")
    # Prévost-Jollivet scan 140 (". If one remains"), Edom scan 217 ("; he has");
    # an ellipsis and a brace table row are fine (Blengini 84, Lambertini 105)
    assert (Q.CHECK, "punctuation") in kinds("", "parry quarte.\n. If one remains in the lunge")
    assert (Q.CHECK, "punctuation") in kinds("", "; he has the choice among an infinity")
    assert not kinds("", ". . . His valor\n, from below — , or <i>montante</i> }")
    assert (Q.NOTE, "punctuation") in kinds("", "the end.\n»\nNext")   # Gomard scan 41
    # guillemets read as bullets (Prévost-Jollivet scan 217); a bulleted list is fine
    assert (Q.CHECK, "punctuation") in kinds("", "formula alone: • At your service, sir. •")
    assert not kinds("", "   • Across the plain of\n   • Between two unequal")
    # the OCR's "(!)" for note (1); an author's "(!)" with no note is real (Edom scan 273)
    assert (Q.CHECK, "note") in kinds("", "the guard (!) is\n___FOOTNOTES___\n(1) See page 3.")
    assert not kinds("", "and... practical fencing (!) counts")
    # line-end hyphen kept (Baudry scan 170); "pre- and post-" is fine
    assert (Q.CHECK, "wording") in kinds("", "the supple- ness of the wrist")
    assert not kinds("", "first- and second-intention attacks")


def test_report_name_variants():
    # the author's name misread by the OCR (2026-11-05: Masiello 1887
    # "Mosiello" scan 9, Prévost-Jollivet "JOLIVET" scan 9, Kirchhoffer
    # "LeCuyer"); common words near a name stay quiet (prevent, March)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    tr = ["by Ferdinando MASIELLO", "Masiello says", "as Mosiello writes", "Masiello again",
          "Camille Prévost and G. JOLIVET", "Jollivet, Jollivet", "to prevent it. March",
          "march on", "Léon LeCuyer", "Lecuyer, Lecuyer"]
    got = {(s, d.split("'")[1]) for s, lv, d in Q.name_variants(
        {"author": "Ferdinando Masiello / Camille Prévost & G. Jollivet / Lécuyer"}, tr)}
    assert got == {(3, "Mosiello"), (5, "JOLIVET"), (9, "LeCuyer")}, got
    # meta.json misspelt, the book right (Vauresmont): not flagged
    assert not Q.name_variants({"author": "Vauremont"}, ["VAURESMONT", "Vauresmont"])


def test_report_english_only_issues():
    # Kirchhoffer pdf 52 "Diagram A" printed as caption and as text; André
    # scan 53 "Fig. 41" between 10 and 12; "Fig. 56bis" is not a misread. A
    # plate page whose text is only the caption prints it once (Masiello 1887
    # scan 201): not flagged
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    long = "The diagram below shows the eight parries and the lines they close. " * 2
    tr = [f"{long}\nDiagram A\n{long}", "", "", "", "", "", "[[TABLE]]\nprose"]
    figs = {"0": [{"kind": "inset", "caption": "Schéma A", "caption_en": "Diagram A"}],
            "1": [{"caption": "Fig. 10.", "caption_en": "Fig. 10. — Quarte."}],
            "2": [{"caption": "Fig. 41.", "caption_en": "Fig. 41. — Parry of quarte."}],
            "3": [{"caption": "Fig. 12.", "caption_en": "Fig. 12. — Tierce."}],
            "4": [{"caption": "Fig. 12 bis", "caption_en": "Fig. 12 bis (top)"}],
            "5": [{"caption": "Fig. 13.", "caption_en": "Fig. 13. — Sixte."}],
            "7": [{"kind": "plate", "caption": "Spada in linea", "caption_en": "Sword in line"}]}
    tr += ["Sword in line."]
    got = {(s, lv, k) for s, lv, k, d in Q.english_only_issues(tr, figs, {"6": {"en": [None]}})}
    assert got == {(1, Q.NOTE, "caption"), (3, Q.CHECK, "caption"), (7, Q.CHECK, "table")}, got


def test_review_page_answers_to_fixes():
    # The local review page (review_page.py) saves books/<stem>.review;
    # apply_review.py writes its find / replace answers as [[fix]] entries,
    # once, and skips a find that isn't on the page (the way approved
    # answers went missing before, 2026-11-05).
    import importlib, os, tempfile
    sys.path.insert(0, str(_PIPELINE))
    A = importlib.import_module("apply_review")
    O = _load_overrides_module()
    try:
        Q = importlib.import_module("quality_report")
        x = {"scan": 3, "kind": "punctuation", "detail": "a line starts with '.'"}
        assert Q.card_id(x) == Q.card_id(dict(x)) and Q.card_id(x) != Q.card_id(dict(x, scan=4))
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        pass
    with tempfile.TemporaryDirectory() as d:
        books, proc = f"{d}/books", f"{d}/processed"
        os.makedirs(books)
        os.makedirs(f"{proc}/x_1900_y_translated/intermediate")
        with open(f"{proc}/x_1900_y_translated/intermediate/translation.txt", "w") as fh:
            fh.write("\x1e".join(["one", "two", "parry quarte.\n. If one remains", "four"]))
        with open(f"{books}/x_1900_y.overrides.toml", "w") as fh:
            fh.write('[terms]\n"coup" = "attack"\n')
        with open(f"{books}/x_1900_y.review", "w") as fh:
            fh.write('[[card]]\nid = "aaaaaaaaaa"\nscan = 3\npdf = 4\nkind = "punctuation"\n'
                     'issue = "a line starts with \'.\'"\nanswer = "fix"\n'
                     'find = "quarte.\\n. If"\nreplace = "quarte.\\nIf"\n\n'
                     '[[card]]\nid = "bbbbbbbbbb"\nscan = 2\nkind = "name"\nissue = "x"\n'
                     'answer = "fix"\nfind = "not there"\nreplace = "y"\n\n'
                     '[[card]]\nid = "cccccccccc"\nscan = 1\nkind = "note"\nissue = "x"\nanswer = "fine"\n')
        got = O.load_review("x_1900_y", books)
        assert set(got) == {"aaaaaaaaaa", "bbbbbbbbbb", "cccccccccc"}
        todo, skipped = A.plan("x_1900_y", books, proc)
        assert [k for k, a in todo] == ["aaaaaaaaaa"] and [k for k, s, w in skipped] == ["bbbbbbbbbb"]
        A.write("x_1900_y", todo, books)
        ov = O.load("x_1900_y", books)
        assert ov["terms"] == {"coup": "attack"}
        assert [(f["scan"], f["find"], f["replace"]) for f in ov["fix"]] == [(3, "quarte.\n. If", "quarte.\nIf")]
        assert A.plan("x_1900_y", books, proc)[0] == []             # written once
        assert O.review_fixes_missing(got, ov) == [(2, "bbbbbbbbbb", "not there")]
        # answers from another review tool (--answers) merge into the same
        # file: a new card is added, the same card id takes the new answer,
        # the other cards stay, and the file still loads
        n = A.merge_answers("x_1900_y", [
            {"stem": "x_1900_y", "id": "bbbbbbbbbb", "scan": 2, "kind": "name", "issue": "x",
             "answer": "fine", "find": "", "note": 'said "fine"\nfrom the page'},
            {"stem": "x_1900_y", "id": "dddddddddd", "scan": 4, "pdf": 5, "kind": "override",
             "issue": "x", "answer": "fix", "find": "four", "replace": "4"}], books)
        got = O.load_review("x_1900_y", books)
        assert n == 2 and set(got) == {"aaaaaaaaaa", "bbbbbbbbbb", "cccccccccc", "dddddddddd"}
        assert got["bbbbbbbbbb"]["answer"] == "fine" and "find" not in got["bbbbbbbbbb"]
        assert got["bbbbbbbbbb"]["note"] == 'said "fine"\nfrom the page'
        assert got["aaaaaaaaaa"]["find"] == "quarte.\n. If" and got["dddddddddd"]["pdf"] == 5
        assert A.merge_answers("x_1900_y", [{"id": "dddddddddd", "scan": 4, "pdf": 5, "kind": "override",
                                             "issue": "x", "answer": "fix", "find": "four", "replace": "4"}], books) == 0
        assert [k for k, a in A.plan("x_1900_y", books, proc)[0]] == ["dddddddddd"]


def test_report_fix_status():
    # 2026-11-05: 21 approved answers were missing from the text and step 2's
    # "[[fix]] not found" warning had been ignored for weeks. The report
    # lists each fix whose text is gone; a fix taken back by a later one
    # (Jacob-André scan 141) is not "pending".
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    ov = {"headers": {}, "terms": {}, "pages": {}, "table_fix": [], "fix": [
        {"scan": 1, "find": "deliver a cut directly", "replace": "deliver a hit directly"},
        {"scan": 2, "find": "halfway,", "replace": "with a half-lunge,"},
        {"scan": 2, "find": "with a half-lunge,", "replace": "halfway,"},
        {"scan": 3, "find": "old words", "replace": "new words"},
        {"scan": 4, "find": "gone", "replace": "here"}]}
    tr = ["deliver an attack directly", "disengage to the hand halfway, I",
          "the old words", "already here", "x"]
    got = {(s, st) for s, w, st in Q.fix_status(tr, ov, True)}
    assert got == {(1, "not found"), (3, "pending"), (2, "taken back")}, got
    assert not Q.fix_status(tr, ov, True, edited={1, 2, 3}) or \
        {st for s, w, st in Q.fix_status(tr, ov, True, edited={1, 2, 3})} == {"taken back"}


def test_report_meaning_check_rules():
    # 2026-11-02, from the Masiello 1887 / Barbasetti meaning checks: glossary
    # rules the model broke, words kept in Italian, false friends, Latin left
    # as printed, misread plate captions. Each case is the real page.
    import importlib, re
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    def hits(rules, fr, en):
        return [r for f, w, r in rules if re.search(f, fr, re.I) and re.search(w, en, re.I)]
    IT = Q.TERM_RULES_IT
    # Masiello pdf 322 / 585: tempo counting movements came out "time"
    assert "tempo counting movements → tempo" in hits(IT, "al primo tempo si eseguirà", "on the first time it will")
    assert "tempo counting movements → tempo" in hits(IT, "eseguita in due tempi", "It is executed in two times:")
    assert not hits(IT, "per la prima volta", "for the first time")
    # pdf 541 / 575: slancio of the rear foot -> drive
    assert "slancio → drive" in hits(IT, "collo slancio del piede sinistro", "with the thrust of the left foot back")
    # pdf 451: col destro / col mancino; Florio scan 137 "grip ... with the left hand" is right
    cm = "col destro / col mancino → against a right-hander / left-hander"
    assert cm in hits(IT, "che col destro terminerebbe", "which with the right hand would end at the chest")
    assert not hits(IT, "col mancino feriscono da fuori", "they grip the sword with the left hand; in the defenses")
    # pdf 472: the edge, not "the cut"; Blengini scan 51 "delivering the cut to the right of" is a cut
    assert "taglio → edge" in hits(IT, "col taglio a destra", "and the cut to the right;")
    assert not hits(IT, "col taglio in su, vibrando", "delivering the cut to the right of the opponent")
    assert "tocco di cambiamento → <i>tocco</i> of change" in hits(IT, "tocco di cambiamento", "a change beat")
    assert "andare a vuoto → miss" in hits(IT, "vanno a vuoto", "especially those of thrust, go to waste")
    # pdf 544 / 648: Italian kept in italics
    assert "a fondo / affondo → lunge" in hits(Q.ITALIC_RULES_IT, "slanciarsi a-fondo", "to drive into the <i>affondo</i>")
    assert "puntata → thrust" in hits(Q.ITALIC_RULES_IT, "puntata", "<i>puntata</i> to the chest")
    # false friends: Masiello pdf 98, 725, 360; arme blanche (Grisier scan 160)
    ff = lambda fr, en: Q.false_friends(fr, en)
    assert ff("fanali", "the lanterns of the street")
    assert ff("per soggezione", "whether from subjection or")
    assert ff("scoprire la stessa parte", "puts to discover the same part of the target")
    assert not ff("per scoprire se para", "to discover whether he parries simply")
    assert ff("l'arme blanche", "the white weapon")
    assert not ff("il valore", "an artistic value")
    # Latin left as printed (Masiello pdf 39) -- not an English line quoting one word
    assert Q.latin_lines("Armorum tractandorum meditatio militibus est tradita.")
    assert Q.latin_lines("Munera nunc edunt, et verso pollice vulgi")
    assert not Q.latin_lines("He wrote that the art is et cetera, and the rest of it is lost.")
    # misread plate captions (Masiello scan 231, 499): a word near a common book word
    ex = ["BODY_TEXT:\n" + "Il legamento di seconda. La parata di quarta. " * 3]
    figs = {"230": [{"kind": "plate", "caption": "Segamento di seconda"}],
            "498": [{"kind": "plate", "caption": "Pavata di terra"}],
            "500": [{"kind": "plate", "caption": "Parata di quarta"}],
            "502": [{"kind": "plate", "caption": "Segamento di prima", "decided": True}]}
    got = {(s, w, like) for s, c, w, like in Q.caption_misreads(figs, ex)}
    assert got == {(231, "Segamento", "legamento"), (499, "Pavata", "parata")}, got


def test_italian_low_high_at_render():
    # 2026-10-12: "quarta bassa" -> "low quarta" (reviewer); Masiello 1887 had
    # it three ways. Applied when the PDF is drawn.
    import os, re
    src = open(str(_PIPELINE / "_render.py"),
               encoding="utf-8").read()
    ns = {"re": re}
    exec(src[src.index("_IT_LINE_LOW_HIGH = "):src.index("def markdown_italics")], ns)
    f = ns["italian_low_high"]
    assert f("parry of <i>quarta bassa</i>; the arm") == "parry of low <i>quarta</i>; the arm"
    assert f("parry of <i>quarta</i> bassa in the following manner") == "parry of low <i>quarta</i> in the following manner"
    assert f("OF THE <i>FIANCONATA</i> OF <i>QUARTA</i> BASSA.") == "OF THE <i>FIANCONATA</i> OF LOW <i>QUARTA</i>."
    assert f("<i>Terza bassa</i>: the hand") == "Low <i>terza</i>: the hand"
    assert f("from <i>prima alta</i>") == "from high <i>prima</i>"
    assert f("parry of low <i>quarta</i>") == "parry of low <i>quarta</i>"          # already right
    assert f("<i>quarte basse</i>") == "<i>quarte basse</i>"                       # French, untouched
    assert f("the <i>quarta</i> balestra") == "the <i>quarta</i> balestra"


def test_italian_line_numerals_at_render():
    # 2026-10-13: Barbasetti's "3a-in-4a", "3<sup>a</sup>-in-4<sup>a</sup>",
    # "2nd-in-3rd", Bruno's "4ª bassa" left as numerals (prompt: line names).
    # French drill positions and equation references are left alone.
    import os, re
    src = open(str(_PIPELINE / "_render.py"),
               encoding="utf-8").read()
    ns = {"re": re}
    exec(src[src.index("_IT_N = "):src.index("def markdown_italics")], ns)
    f, lh = ns["italian_line_numerals"], ns["italian_low_high"]
    assert f("turning the fist in 3<sup>a</sup>-in-4<sup>a</sup>.") == "turning the fist in <i>terza</i>-in-<i>quarta</i>."
    assert f("turning the fist in 3^a-in-4^a and") == "turning the fist in <i>terza</i>-in-<i>quarta</i> and"
    assert f("3a-in-4a — take an intermediate position") == "<i>terza</i>-in-<i>quarta</i> — take an intermediate position"
    assert f("into the 2nd-in-3rd position") == "into the <i>seconda</i>-in-<i>terza</i> position"
    assert f("with the fist in 2a, and then") == "with the fist in <i>seconda</i>, and then"
    assert lh(f("parry of 4ª bassa, feint")) == "parry of low <i>quarta</i>, feint"
    for keep in ("(See the 5th position.)", "From equation (2.a) we have", "(book I, day 1.a)",
                 "part 4a, where", "see fig. 4a", "the 4th position"):
        assert f(keep) == keep, keep


def test_line_names_italic_at_render():
    # 2026-10-11: the French lines / parries are italic like riposte, applied when the
    # PDF is drawn (_render.line_name_italics) -- the model left ~95% roman. "prime"
    # only as the fencing term, "octave" not as verse; already-italic text untouched.
    import os, re
    src = open(str(_PIPELINE / "_render.py"),
               encoding="utf-8").read()
    ns = {"re": re}
    exec(src[src.index("_LINE_NAMES = "):src.index("def markdown_italics")], ns)
    f = ns["line_name_italics"]
    assert f("parry of quarte and sixte") == "parry of <i>quarte</i> and <i>sixte</i>"
    assert f("<i>PARRY OF QUARTE</i>") == "<i>PARRY OF QUARTE</i>"          # an italic running head
    assert f("<i>contre de quarte</i> then quarte") == "<i>contre de quarte</i> then <i>quarte</i>"
    assert f("prime, seconde, tierce") == "<i>prime</i>, <i>seconde</i>, <i>tierce</i>"
    assert f("to our prime, seconde") == "to our <i>prime</i>, <i>seconde</i>"  # Gomard
    assert f("already a little past his prime, and") == "already a little past his prime, and"  # Prévost 1886
    assert f("of prime importance") == "of prime importance"
    assert f("the quartes") == "the <i>quarte</i>s"
    assert f("a counter-quarte; tierce-prime") == "a counter-<i>quarte</i>; <i>tierce</i>-<i>prime</i>"
    assert f("SIXTE.") == "<i>SIXTE</i>."
    assert f("sung in such beautiful octaves by Poliziano") == "sung in such beautiful octaves by Poliziano"
    assert f("The octave is formed from right to left") == "The <i>octave</i> is formed from right to left"
    assert f("in quarta and terza") == "in quarta and terza"                  # Italian lines: the model's job


def test_prompt_translates_closely():
    # 2026-10-11: rule 0 (closeness to the author's words, with its three guards) is in
    # the prompt shared by French and Italian -- the reviewer prefers literal to paraphrase.
    import os
    p = open(str(_PIPELINE / "translation_prompt.txt"),
             encoding="utf-8").read()
    assert "0. Translate closely" in p and "avvertenza → note" in p and "thrust by <i>cavazione</i>" in p
    assert "rule 0 never overrides rules 2-3" in p and "into clear, modern English" not in p
    assert p.index("0. Translate closely") < p.index("1. Translate EVERYTHING") < p.index("2. KEEP")


def test_first_try_at_temperature_zero():
    # 2026-10-10: the first try (and the single-shot heading / table / oversized
    # calls, which use the default) runs at temperature 0 -- repeatable wording,
    # scored no worse than 0.3 against published translations. Retries stay hotter.
    import inspect
    from _rules import TX
    assert TX["FIRST_TRY_TEMPERATURE"] == 0.0
    assert inspect.signature(TX["translate_with_llama"]).parameters["temperature"].default == 0.0
    import os
    src = open(str(_PIPELINE / "_translate.py"),
               encoding="utf-8").read()
    page = src[src.index("def translate_page("):]
    assert "temp = FIRST_TRY_TEMPERATURE" in page and "temp = 0.3 + 0.25 * attempt" in page


def test_line_name_swap_rejected():
    # 2026-10-11: a try that names the wrong line is rejected (retried hotter).
    # Swaps from real pages; and correct pages that must pass: an ordinal
    # seconde, old spellings (quarté, septième), Italian 3.ª and a lost space.
    from _rules import TX
    f = TX["line_names_swapped"]
    # Kirchhoffer scan 52: quarte -> tierce
    src = ("Défaut plus grave, la riposte droite après quarte expose fort à la remise. "
           "quarte a valu plus de remises; si on sent une parade, quarte, par exemple, "
           "riposter. Contre de tierce.")
    bad = ("the straight <i>riposte</i> after tierce exposes one greatly to the <i>remise</i>. "
           "tierce has brought more remises; if one feels a parry, tierce for example, "
           "to riposte. Counter of tierce.")
    assert f(bad, src) == "quarte -> tierce", f(bad, src)
    assert f(bad.replace("tierce", "quarte").replace("Counter of quarte", "Counter of tierce"), src) == ""
    # Joseph-Renaud scan 178: sixte -> septime
    assert f("then come in septime forward; take a counter in septime, two counters in septime",
             "puis venez en sixte en avant; reprendre un contre de sixte, deux contres de sixte; "
             "parez septime") == "sixte -> septime"
    # Spinnewyn scan 65: "la ligne de seconde ou de sixte basse" -> "high sixte or low quarte"
    assert f("The line of high <i>sixte</i> or low <i>quarte</i>. The line of high <i>prime</i> or <i>quarte</i>",
             "La ligne de seconde ou de sixte basse. La ligne de prime ou de quarte haute") \
        == "seconde -> quarte"
    # correct pages
    assert f("The second. After the parry of quarte, feint.",
             "La seconde. Il faut, après la parade de quarte, feindre") == ""      # Lafaugère 68
    assert f("the line of quarte and the line of tierce; hand of tierce, hand of quarte",
             "la ligne de quarté et la ligne de tierce; main de tierce, main de quarté") == ""  # Gomard 87
    assert f("The name of septime given for the first time. <i>septime</i> or demi-cercle",
             "Le nom de septième donné pour la première fois. septième ou demi-cercle") == ""  # Gomard 82
    from functools import partial
    f = partial(TX["line_names_swapped"], lang="Italian")
    assert f("in the attack of <i>terza</i>; a glide in <i>terza</i>",
             "nell'attacco di 3.ª; un filo di spada in 3.ª") == ""                # Enrichetti 111
    assert f("ON THE FIRST EXIT; counter-action of <i>terza</i>, transport in <i>terza</i>",
             "SULLA PRIMA USCITA; controazione diterza, trasporto in terza") == ""  # Masiello 381
    assert f("parry of <i>terza</i>, then <i>terza</i>", "parata di quarta, poi quarta") \
        == "names terza (not in the source)"
    import os
    page = open(str(_PIPELINE / "_translate.py"),
                encoding="utf-8").read()
    page = page[page.index("def _mark_tables("):]   # translate_page and its helpers
    assert "line_names_swapped(candidate, clean_text, lang=BOOK_LANG)" in page


def test_maestro_kept_everywhere_in_italian():
    # 2026-10-11 (reviewer): Maestro every time in an Italian book -- the literal
    # prompt wrote "master" in prose (Masiello scan 434). Capped at the source's
    # count; the verb and French books are untouched.
    from functools import partial
    from _rules import TX
    f = partial(TX["enforce_maestro"], lang="Italian")
    src = "Sarà bene che il maestro faccia eseguire... fra allievo e maestro. I maestri italiani."
    out = f("It will be well that the master have them executed... between student and master. "
            "The Italian masters.", src)
    # in the book's case (reviewer, 2026-10-18)
    assert out == ("It will be well that the <i>maestro</i> have them executed... between student and "
                   "<i>maestro</i>. The Italian <i>maestri</i>."), out
    assert f("the <i>Maestro</i> and the master, to master it", "il maestro e il maestro") == \
        "the <i>maestro</i> and the <i>maestro</i>, to master it"
    assert f("the master and the master", "il maestro e il padrone") == "the <i>maestro</i> and the master"
    assert f("the master Parise", "il Maestro Parise") == "the <i>Maestro</i> Parise"
    assert f("MASTER PARISE", "MAESTRO PARISE") == "<i>MAESTRO</i> PARISE"
    assert f("the master", "nessuno") == "the master"
    assert TX["enforce_maestro"]("the fencing master", "le maestro") == "the fencing master"


def test_third_language_quotation_note():
    # 2026-10-11 (reviewer, option a): a French quotation in an Italian book is
    # translated, with "French in the original" -- Barbasetti scans 35-36 had
    # them left in French. The note survives pull_footnotes, once per quotation.
    from _rules import TX
    out, n = TX["pull_footnotes"]('He wrote: "fencing is the trade of cowards!"<fn>French in the original</fn> '
                                  'And: "a mediocre skill"<fn>French in the original</fn>.', "", set())
    assert n == 0 and "French in the original" not in out and "<fn>" not in out, out  # French book
    out, n = TX["pull_footnotes"]('He wrote: "fencing is the trade of cowards!"<fn>French in the original</fn> '
                                  'And: "a mediocre skill"<fn>French in the original</fn>.', "", set(),
                                  lang="Italian")
    assert n == 2 and out.count("French in the original") == 2 and "<fn>" not in out, out
    p = TX["prompt_for_language"]("Italian")
    assert "a quotation in a third language" in p and "<i>manrovesci</i> is not \"reversals\"" in p
    assert "Maestro, every time" in p and "manrovescio (manrovesci)" in p
    assert "a quotation in a third language" in TX["prompt_for_language"]("French")


def test_french_elision_before_fencing_restored():
    # Masiello scan 133: "Histoire de l'escrime" quoted as it stands came out
    # "Histoire de l'fencing" (the always-translate list, then this repair);
    # English never writes l'/d' before "fencing"
    from _rules import TX
    f = lambda t: TX["fix_known_garbles"](TX["apply_always_translate"](t))
    assert f("author of the Histoire de l'escrime") == "author of the Histoire de l'escrime"
    assert f("dans l’escrime, l'expose") == "dans l’escrime, l'expose"
    assert f("Traité d'Escrime pratique") == "Traité d'Escrime pratique"
    assert f("TRAITÉ D'ESCRIME") == "TRAITÉ D'ESCRIME"
    assert f("the art of escrime") == "the art of fencing"


def test_always_translate_leaves_french_titles():
    # Masiello scans 113, 128: "le maniement du fleuret" -> "du foil", "Escrime
    # pratique" -> "Fencing pratique" inside French titles kept as written
    from _rules import TX
    f = TX["apply_always_translate"]
    assert f("L'exercice des armes ou le maniement du fleuret, 1676") == \
        "L'exercice des armes ou le maniement du fleuret, 1676"
    assert f("his Escrime pratique spoke") == "his Escrime pratique spoke"
    assert f("the escrime of the time, a fleuret") == "the fencing of the time, a foil"


def test_rapier_not_riposte():
    # Prévost-Jollivet scan 21: "l'épée ou la rapière avait pour auxiliaire la
    # dague" -> "the épée or the <i>riposte</i> had as its auxiliary the dagger"
    from _rules import TX
    f = TX["restore_rapier"]
    src = "l'épée ou la rapière avait pour auxiliaire la dague. Il riposte droit."
    assert f("the <i>épée</i> or the <i>riposte</i> had the dagger. He <i>ripostes</i> straight.", src) == \
        "the <i>épée</i> or the rapier had the dagger. He <i>ripostes</i> straight."
    # counts don't match: left alone
    assert f("the <i>riposte</i> and the <i>riposte</i>", "la rapière") == "the <i>riposte</i> and the <i>riposte</i>"
    assert f("a <i>riposte</i>", "une riposte") == "a <i>riposte</i>"


def test_epee_as_blade_in_set_phrases():
    # Prévost-Jollivet pdf 79-84, 162, 320 (2026-10-13): "attaques à l'épée"
    # kept as "attacks with the épée" despite the glossary, headings too
    from _rules import TX
    f = TX["restore_blade_phrases"]
    src = "DES ATTAQUES À L'ÉPÉE. Les attaques à l'épée sont… en absence d'épée… joindre l'épée"
    assert f("OF ATTACKS WITH THE <i>ÉPÉE</i>.", src) == "OF ATTACKS ON THE BLADE."
    assert f("The attacks on the <i>épée</i> are", src) == "The attacks on the blade are"
    assert f("in absence of <i>épée</i>", src) == "in absence of blade"
    assert f("to join the <i>épée</i>", src) == "to join the blade"
    # Gomard's glossary pairs the two words: "Donner l'épée ou le fer"
    assert f("To give the <i>épée</i> or the blade", "Donner l'épée ou le fer") == "To give the <i>épée</i> or the blade"
    # not where the French has no such phrase: the weapon stays the épée
    assert f("an attack with the <i>épée</i>", "une attaque avec l'épée") == "an attack with the <i>épée</i>"


def test_reprise_not_re_attack():
    # Joseph-Renaud scan 226: "c'est une reprise d'attaque" -> "this is a
    # re-attack" (and scan 158, Kirchhoffer scan 23)
    from _rules import TX
    f = TX["restore_reprise"]
    assert f("this is a re-attack... If I had parried", "c'est une reprise d'attaque... Si j'avais paré") == \
        "this is a <i>reprise</i> of attack... If I had parried"
    assert f("Re-attacks are rare.", "Les reprises d’attaque sont rares.") == "<i>Reprises</i> of attack are rare."
    # no more than the source has; verbs and other books left alone
    assert f("a re-attack and a re-attack", "une reprise d'attaque") == "a <i>reprise</i> of attack and a re-attack"
    assert f("he re-attacked", "il reprit l'attaque") == "he re-attacked"
    assert f("a re-attack", "una ripresa d'attacco") == "a re-attack"


def test_line_swap_retry_names_the_lines():
    # the retry after a swapped line is told which lines the source names
    import os
    page = open(str(_PIPELINE / "_translate.py"),
                encoding="utf-8").read()
    page = page[page.index("def _mark_tables("):]   # translate_page and its helpers
    assert '{line_hint}' in page and "line_hint = (" in page
    assert page.index("line_hint = \"\"") < page.index("for attempt in range(3):")


def test_translation_waits_out_a_server_outage():
    # 2026-10-02: the GPU system lost power and 33 pages were kept untranslated
    # within minutes. Remote mode now waits for the server and resends; a
    # server that answers but errors still uses up the attempts (no endless loop).
    import types, requests as real
    from _rules import TX
    saved = {k: TX[k] for k in ("requests", "bc", "time")}
    calls = {"post": 0, "health": 0}
    state = {"down_posts": 2, "health_down": 2}

    class Resp:
        def __init__(self, code, body=None):
            self.status_code, self._b = code, body
        def json(self):
            return self._b
    ok = Resp(200, {"choices": [{"message": {"content": "The thrust."}}], "model": "m.gguf"})

    def post(*a, **k):
        calls["post"] += 1
        if state["down_posts"]:
            state["down_posts"] -= 1
            raise real.ConnectionError("refused")
        return ok
    def get(*a, **k):
        calls["health"] += 1
        if state["health_down"]:
            state["health_down"] -= 1
            raise real.ConnectionError("refused")
        return Resp(200)
    fake_req = types.SimpleNamespace(post=post, get=get, ConnectionError=real.ConnectionError,
                                     exceptions=real.exceptions, RequestException=real.RequestException)
    fake_bc = types.SimpleNamespace(is_remote=lambda: True, translate_base_url=lambda: "http://x",
                                    auth_headers=lambda: {})
    import time as _t
    fake_time = types.SimpleNamespace(sleep=lambda s: None, time=_t.time, strftime=_t.strftime)
    try:
        TX.update(requests=fake_req, bc=fake_bc, time=fake_time)
        # down for two requests (health down twice, then up): waited, then translated
        assert TX["translate_with_llama"]("p") == "The thrust.", calls
        # a server that answers /health but keeps failing: 3 attempts, then None
        state["down_posts"] = 99
        calls["post"] = 0
        assert TX["translate_with_llama"]("p") is None and calls["post"] == 3, calls
        # local mode never waits
        fake_bc.is_remote = lambda: False
        state["down_posts"], calls["post"] = 99, 0
        assert TX["translate_with_llama"]("p") is None and calls["post"] == 3
    finally:
        TX.update(saved)


def test_cut_off_reply_is_rejected():
    # 2026-10-12: the context window filled and long pages stopped mid-sentence
    # (finish_reason "length"); the reply is marked and translate_page retries it
    import types, os
    from _rules import TX
    saved = {k: TX[k] for k in ("requests", "bc")}
    class Resp:
        status_code = 200
        def __init__(self, fin):
            self.fin = fin
        def json(self):
            return {"choices": [{"message": {"content": "The thrust of"}, "finish_reason": self.fin}]}
    fin = {"v": "length"}
    fake_req = types.SimpleNamespace(post=lambda *a, **k: Resp(fin["v"]))
    fake_bc = types.SimpleNamespace(is_remote=lambda: True, auth_headers=lambda: {})
    try:
        TX.update(requests=fake_req, bc=fake_bc)
        assert TX["translate_with_llama"]("p") == "The thrust of" and TX["LAST_CUT"] is True
        fin["v"] = "stop"
        TX["translate_with_llama"]("p")
        assert TX["LAST_CUT"] is False
    finally:
        TX.update(saved)
    page = open(str(_PIPELINE / "_translate.py"),
                encoding="utf-8").read()
    page = page[page.index("def _mark_tables("):]   # translate_page and its helpers
    assert page.index("if LAST_CUT:") < page.index('("too short"')
    # a cut reply is rejected before any other check
    saved = TX["LAST_CUT"]
    try:
        TX["LAST_CUT"] = True
        assert TX["_check_reply"]("The thrust of", "La botte de", 0, 3)[1][0] == "cut off (out of room)"
        TX["LAST_CUT"] = False
        assert TX["_check_reply"]("The thrust of", "La botte de", 0, 3)[1] is None
    finally:
        TX["LAST_CUT"] = saved


def test_progress_speed_is_the_whole_run():
    # 2026-10-12, Masiello: 18 skipped table pages in a row made the last-10
    # speed 2,251 pages/h and the ETA 9 minutes, with ~4 hours left
    import importlib, json, os, tempfile, time as _t
    sys.path.insert(0, str(_PIPELINE))
    P = importlib.import_module("_progress")
    d = tempfile.mkdtemp()
    saved = (P.DIR, P.time.time)
    clock = [1000.0]
    try:
        P.DIR, P.time.time = d, lambda: clock[0]
        P.start("b", "translation", 100)
        for i in range(10):                      # 10 real pages, 40 s each
            clock[0] += 40; P.page(i)
        P.waiting(True); clock[0] += 600; P.waiting(False, since=clock[0] - 600)   # GPU away 10 min
        for i in range(18):                      # 18 skipped pages, 0.5 s each
            clock[0] += 0.5; P.page(10 + i)
        p = json.load(open(os.path.join(d, "progress.json")))
        assert p["sec_per_page"] == round(409 / 28, 1), p          # (400 + 9) s / 28 pages
        assert p["eta_minutes"] == round(72 * 409 / 28 / 60), p
        P.finish("stopped")
    finally:
        P.DIR, P.time.time = saved


def test_stop_point_is_pointe_d_arret():
    # Joseph-Renaud pdf 46: "pointes d'arrêt" (the device) -> "stop-points"
    from _rules import TX
    f = TX["enforce_kept_terms"]
    assert f("with stop-points on the épées", "") == "with <i>pointes d'arrêt</i> on the épées"
    assert f("Stop-point. — Small point", "") == "<i>Pointe d'arrêt</i>. — Small point"


def test_double_and_reverse_double_kept_italic():
    # Prévost-Jollivet pdf 125: "D'un doublé dessus dédoublé dehors" -- kept
    # in French and italic, like riposte (reviewer, 2026-10-13)
    from _rules import TX
    f = TX["enforce_kept_terms"]
    out = f("Against a doublé over, dédoublé outside", "D'un doublé dessus dédoublé dehors")
    assert out == "Against a <i>doublé</i> over, <i>dédoublé</i> outside", out
    assert f("two doublés", "deux doublés") == "two <i>doublés</i>"


def test_glossary_headword_left_in_french():
    # prompt rule 7b (2026-10-13): a book's own glossary keeps its French
    # headword, then the English in parentheses -- the footnoted-term backstop
    # must not turn "<i>Caver</i> (to angle)" into "angle (to angle)"
    from _rules import TX
    f = TX["enforce_footnoted_terms"]
    t = "<i>Caver</i> (to angle); this is to seek to strike"
    assert f(t, set()) == t
    assert "angle" in f("by caver the opponent", set())
    g = TX["apply_always_translate"]
    assert g("<i>Escrime</i> (fencing). — The art") == "<i>Escrime</i> (fencing). — The art"
    assert g("<i>Fleuret</i> (foil). — The weapon") == "<i>Fleuret</i> (foil). — The weapon"


def test_froissement_of_pride_is_not_a_graze():
    # Jacob pdf 254, 287: "froissement d'amour-propre" (hurt pride) became
    # "graze" with a "French: froissement" note
    from _rules import TX
    f = TX["enforce_footnoted_terms"]
    out = f("a froissement d'amour-propre", set())
    assert "graze" not in out and "froissement d'amour-propre" in out
    assert "graze" in f("by a froissement of the blade", set())


def test_table_marker_never_sent_as_heading():
    # 2026-10-12, Masiello 1887: the all-caps "[[TABLE]]" line looked like a
    # one-word French heading, went to the model and came back "TABLE" or
    # nothing -- 9 tables lost. Markers are left alone, and a try that drops
    # one is retried.
    import os
    from _rules import TX
    saved = TX["translate_with_llama"]
    def boom(*a, **k):
        raise AssertionError("model called for a marker line")
    try:
        TX["translate_with_llama"] = boom
        f = TX["retranslate_stray_french_headings"]
        for t in ("of two tempi.\n\n[[TABLE]]\n\nwho should", "[Empty page]", "⟦MARGIN: Fig. 3⟧"):
            assert f(t) == t
    finally:
        TX["translate_with_llama"] = saved
    page = open(str(_PIPELINE / "_translate.py"),
                encoding="utf-8").read()
    page = page[page.index("def _mark_tables("):]   # translate_page and its helpers
    assert 'candidate.count("[[TABLE]]") < clean_text.count("[[TABLE]]")' in page

    # 2026-10-13: a dropped marker goes back where the source has it
    r = TX["restore_table_markers"]
    src = "[[TABLE]]\n\n(1) If the parry of seconda… (2) The action in tempo…"
    assert r("(1) If the parry… (2) The action…", src).startswith("[[TABLE]]\n\n(1)")
    src = "SCORING TABLE.\n\n[[TABLE]]\n\nORDER OF BOUTS.\n\n[[TABLE]]"
    assert r("SCORING TABLE.\n\nORDER OF BOUTS.", src) == "SCORING TABLE.\n\n[[TABLE]]\n\nORDER OF BOUTS.\n\n[[TABLE]]"
    assert r("SCORING TABLE.\n\nORDER OF BOUTS.\n\n[[TABLE]]", src) == "SCORING TABLE.\n\n[[TABLE]]\n\nORDER OF BOUTS.\n\n[[TABLE]]"
    assert r("text\n\n[[TABLE]]", "text\n\n[[TABLE]]") == "text\n\n[[TABLE]]"


def test_cover_page_counts_singular():
    # "87c136a, October 2, 2026 (1 pages)" on Gomard's cover, 2026-10-02
    C = _cover_module()
    assert C._pages(1) == "1 page" and C._pages(2) == "2 pages"


def test_cover_dates_first_published_and_edition():
    # the cover places each book in time: first appearance, plus the scan's
    # edition when it is a later one (Jacob's scan is the 1896 fifth edition)
    C = _cover_module()
    assert C._dates({"year_first": "1845"}) == ["1845", ""]
    assert C._dates({"year": "1845"}) == ["1845", ""]                     # old field still read
    assert C._dates({"year_first": "1887", "year_edition": "1896", "edition": "fifth",
                     "publisher": "Paul Ollendorff, Paris"}) == \
        ["First published 1887", "This edition: fifth, Paul Ollendorff, Paris, 1896"]
    assert C._dates({"year_first": "1887", "year_edition": "1902", "edition": "second",
                     "first_as": "La scherma italiana"})[0] == "First published 1887 (as La scherma italiana)"
    assert C._dates({"year_first": "1847", "edition": "second", "publisher": "Garnier"}) == \
        ["1847", "This edition: second, Garnier"]



def test_no_running_heads_setting():
    # Florio / Bruno / Lambertini print only a page number at the top; the
    # layout detector calls it a running head (185 / 156 / 27 false flags,
    # and Florio's chapter title "CAPO II." carried onto 22 pages). The
    # reviewer's [book] running_heads = false takes the detector's
    # page_header boxes out of the running-head decision.
    import tempfile
    ov = _load_overrides_module()
    L = _layout_mod()
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/b.overrides.toml", "w").write("[book]\nrunning_heads = false\n")
        assert ov.load("b", d)["book"] == {"running_heads": False}
        assert L.no_running_heads("/data/processed/b_translated", d)
        assert not L.no_running_heads("/data/processed/c_translated", d)   # no file
        for bad in ('[book]\nrunning_heads = "no"\n', "[book]\nrunningheads = false\n"):
            open(f"{d}/c.overrides.toml", "w").write(bad)
            try:
                ov.load("c", d); assert False, bad
            except ov.OverridesError:
                pass
    assert ov.load("missing", "/nonexistent")["book"] == {}


def test_strip_fieldless_folio_on_no_head_page():
    # Bruno scan 196 / Lambertini 118: the OCR reply had no fields and the
    # page number came out as the first body line, on a page the detector
    # says prints no running head -- the line blocked the sentence join.
    assert strip_fieldless_folio("194\n\nposizione di partenza, compiendo", "194\n\nposizione") \
        == "posizione di partenza, compiendo"
    # a reply WITH fields answered the page-number question: body kept
    assert strip_fieldless_folio("194\nx", "PAGE_NUMBER: none\nBODY_TEXT:\n194\nx") == "194\nx"
    # a roman section number (Marchionni 9) and a year (LaMarche 14, the
    # dedication's "1898") are content
    assert strip_fieldless_folio("III.\n\nDel duello", "III.") == "III.\n\nDel duello"
    assert strip_fieldless_folio("1898\n\nA mon grand Georges", "1898") == "1898\n\nA mon grand Georges"


def test_report_spots_page_number_taken_for_running_head():
    # Measured 2026-10-05: on small header boxes the OCR reads no head on
    # 86-94% of pages in the page-number-only books, at most 66% (LaMarche)
    # in books with real running heads.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    folio = ["page_header", 0.9, [0.47, 0.067, 0.50, 0.082]]          # Bruno "19"
    page = {"w": 1000, "h": 1600, "boxes": [folio]}
    none_ = "PAGE_NUMBER: 19\nHEADER: none\nBODY_TEXT:\nx"
    head = "PAGE_NUMBER: 19\nHEADER: PARTE II.\nBODY_TEXT:\nx"
    assert Q.folio_shaped_heads([page] * 30, [none_] * 27 + [head] * 3) == (27, 30)
    assert Q.folio_shaped_heads([page] * 30, [none_] * 20 + [head] * 10) == ()   # 67%
    assert Q.folio_shaped_heads([page] * 10, [none_] * 10) == ()                 # too few
    wide = {"w": 1000, "h": 1600, "boxes": [["page_header", 0.9, [0.2, 0.06, 0.8, 0.08]]]}
    assert Q.folio_shaped_heads([wide] * 30, [none_] * 30) == ()


def _books_mod():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    return importlib.import_module("_books")


def test_books_named_or_all_and_final_lock():
    # 2026-10-05: no script runs on "every book" by default any more, and a
    # book marked [book] final = true is left alone without --unlock.
    import os, tempfile
    B = _books_mod()
    with tempfile.TemporaryDirectory() as d:
        B.PROCESSED, B.BOOKS = f"{d}/processed", f"{d}/books"
        for stem in ("a_1900_x", "b_1901_y"):
            os.makedirs(f"{d}/processed/{stem}_translated")
            os.makedirs(f"{d}/books", exist_ok=True)
            open(f"{d}/books/{stem}.pdf", "w").close()
        open(f"{d}/books/b_1901_y.overrides.toml", "w").write("[book]\nfinal = true\n")
        os.environ.pop("PDF_ONLY", None)
        for argv in ([], ["--unlock"]):
            try:
                B.select(argv, "usage", books_dir=f"{d}/books"); assert False, "no books named"
            except SystemExit as e:
                assert e.code == 2
        assert B.select(["a_1900_x"], "u", books_dir=f"{d}/books") == ["a_1900_x"]
        assert B.select(["--all"], "u", books_dir=f"{d}/books") == ["a_1900_x"]      # b is final
        assert B.select(["--all", "--unlock"], "u", books_dir=f"{d}/books") == ["a_1900_x", "b_1901_y"]
        assert B.select(["b_1901_y"], "u", writes=False, books_dir=f"{d}/books") == ["b_1901_y"]
        assert B.select(["--all"], "u", source="pdf", books_dir=f"{d}/books") == ["a_1900_x"]
        try:
            B.select(["b_1901_y"], "u", books_dir=f"{d}/books"); assert False, "final, named"
        except SystemExit as e:
            assert e.code == 1
        try:
            B.select(["nope"], "u", books_dir=f"{d}/books"); assert False, "unknown book"
        except SystemExit:
            pass
        os.environ["PDF_ONLY"] = "a_1900_x"                     # the older form still works
        try:
            assert B.select([], "u", books_dir=f"{d}/books") == ["a_1900_x"]
        finally:
            del os.environ["PDF_ONLY"]
        # a folder (reprocess_extracted.py, scratch copies) is taken as given
        f = f"{d}/elsewhere/a_1900_x_translated"
        assert B.select([f], "u", books_dir=f"{d}/books") == [f]
        # 2026-12-28: a book moved to books/_skip is out of --all and of a
        # writing run, named or not, unless --with-skipped; reading takes it named
        os.makedirs(f"{d}/processed/c_1902_z_translated")
        os.makedirs(f"{d}/books/_skip")
        open(f"{d}/books/_skip/c_1902_z.pdf", "w").close()
        bd = f"{d}/books"
        assert B.select(["--all"], "u", books_dir=bd) == ["a_1900_x"]
        assert B.select(["--all", "--with-skipped"], "u", books_dir=bd) == ["a_1900_x", "c_1902_z"]
        assert B.select(["c_1902_z"], "u", writes=False, books_dir=bd) == ["c_1902_z"]
        assert B.select(["c_1902_z", "--with-skipped"], "u", books_dir=bd) == ["c_1902_z"]
        try:
            B.select(["c_1902_z"], "u", books_dir=bd); assert False, "skipped, named"
        except SystemExit as e:
            assert e.code == 1
        try:
            B.check_unlocked("c_1902_z", [], bd); assert False, "skipped, one book"
        except SystemExit:
            pass
        B.check_unlocked("c_1902_z", ["--with-skipped"], bd)
        assert B.stem_of(f) == "a_1900_x" and B.folder_of(f) == f


def test_hand_edits_replace_the_page_and_count_on_the_cover():
    # edit_page.py writes books/<stem>.edits/scan-NNNN.txt; the English
    # below the rule replaces the page on every run; the cover counts the
    # pages a person changed ([[fix]] + edits).
    import os, tempfile
    ov = _load_overrides_module()
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/b.edits")
        text = ov.edit_file_text("b", 2, "abc123", "Old <i>English</i>\n\n---\nrule-like line kept",
                                 original="CAPO II.\n\nDella guardia del corpo.")
        assert "#   Della guardia del corpo." in text
        open(f"{d}/b.edits/scan-0002.txt", "w").write(text.replace("Old", "New"))
        e = ov.load_edits("b", d)
        assert e == {2: {"text": "New <i>English</i>\n\n---\nrule-like line kept", "source": "abc123"}}
        tr = ["p1", "machine p2"]
        assert ov.apply_edits(tr, e) == 1 and tr[1].startswith("New") and ov.apply_edits(tr, e) == 0
        open(f"{d}/b.overrides.toml", "w").write('[[fix]]\nscan = 1\nfind = "a"\nreplace = "b"\n'
                                                 '[[fix]]\nscan = 2\nfind = "c"\nreplace = "d"\n')
        assert ov.hand_corrected_pages("b", d) == [1, 2]
        open(f"{d}/b.edits/scan-0003.txt", "w").write("no rule line")
        try:
            ov.load_edits("b", d); assert False, "an edit without its rule line"
        except ov.OverridesError:
            pass
    assert ov.load_edits("missing", "/nonexistent") == {}


def test_page_break_keeps_a_compound_hyphen():
    # La Boëssière "contre-" | "dégagement" became "contredégagement"; Jacob
    # "procès-verbal", Masiello Sciabola "scapolo-omerale" the same. The book
    # prints them hyphenated elsewhere -> the hyphen stays. A line-break
    # split ("av-" | "versario") is joined; so is one whose stray hyphenated
    # form is outnumbered by the whole word (Bruno "scia-bola" once,
    # "sciabola" everywhere).
    def run(pages):
        parsed = [{"body": b} for b in pages]
        dehyphenate_across_pages(parsed)
        return parsed[0]["body"]
    assert run(["suivre du contre-", "dégagement et de tous.", "le contre-dégagement."]) \
        .endswith("du contre-dégagement")
    assert run(["contre son av-", "versario. Ensuite.", "l'avversario."]).endswith("son avversario.")
    assert run(["la scia-", "bola dritta.", "scia-bola; sciabola, sciabola."]).endswith("la sciabola")
    p = [{"body": "il faut faire suivre du contre-"}, {"body": "dégagement et de tous les coups."},
         {"body": "Le contre-dégagement se fait."}]
    join_split_sentences(p)
    assert "contre-dégagement" in p[0]["body"] + p[1]["body"]


def test_french_title_keeps_escrime():
    # Joseph-Renaud scan 35 "Traité d'Fencing pratique", Barbasetti
    # "(Bibliographie de l'Fencing)": a French title half translated
    fix = _rules_mod_fix()
    assert fix("his Traité d'Fencing pratique") == "his Traité d'Escrime pratique"
    assert fix("(Bibliographie de l’Fencing).") == "(Bibliographie de l’Escrime)."
    assert fix("Fencing and the duel; the art of fencing") == "Fencing and the duel; the art of fencing"
    # Kirchhoffer: "Parades." came out "Parrhes." three times
    assert fix("Parrhes. — How to take them. Principal parrhes.") == "Parries. — How to take them. Principal parries."


def _rules_mod_fix():
    from _rules import TX
    return TX["fix_known_garbles"]


def test_render_paragraph_indent_and_star_divider():
    # Joseph-Renaud pdf 54: paragraphs separated by single line breaks ran
    # together; a paragraph after a finished sentence now starts indented.
    # Lists, capital headings and lines after a colon are left flush; a line
    # of stars ("★★", the OCR's section divider) is drawn as a centred divider
    # (reviewer, 2026-10-18; it was left out from 2026-10-06).
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        R._font("times-roman")              # a stand-in fitz on the host fails here
    except Exception:                       # needs PyMuPDF: runs in the image
        return
    ind = lambda text: [round(l.indent) for l in R.layout(text, 400, 9) if not l.gap]
    assert ind("He will return to guard.\nNo attacks yet.") == [0, round(9 * R.PARA_INDENT_EM)]
    assert ind("For example:\nfor the challenge, loss of office;") == [0, 0]
    assert ind("The lesson ends.\nCHAPTER II") == [0, 0]
    assert ind("The lesson ends.\n1° Lunge.\n2° Recover.") == [0, 0, 0]
    assert ind("Orchid, Dancer\nThe Golden Waltz") == [0, 0]
    star = [l for l in R.layout("First part.\n\n★★\n\nSecond part.", 400, 9) if not l.gap]
    assert len(star) == 3 and "*" in "".join(t for t, _ in star[1].spans) and star[1].indent > 100


def test_header_map_covers_two_part_heads_either_way_round():
    # Kirchhoffer prints "LA MISE EN GARDE / FLEURET" on left-hand pages:
    # the reversed head reuses the stored English, halves swapped
    import importlib, json, tempfile
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    with tempfile.TemporaryDirectory() as d:
        json.dump({"FLEURET\tLA MISE EN GARDE": "FOIL\tON-GUARD POSITION", "ESCRIME.": "FENCING."},
                  open(f"{d}/headers.json", "w"))
        h = R.header_map(d)
        assert h["LA MISE EN GARDE\tFLEURET"] == "ON-GUARD POSITION\tFOIL"
        assert h["ESCRIME."] == "FENCING." and len(h) == 3


def test_refusal_ready_to_translate():
    # Rossi gold run: the whole reply on a near-empty page was the model
    # asking for text -- it must count as "nothing translated"
    from _rules import TX
    is_ref = TX["looks_like_refusal"]
    assert is_ref("I am ready to translate the text. Please provide the source text")
    assert is_ref("Please provide the source text you would like translated.")
    assert not is_ref("I am ready, said the fencer, to translate theory into practice.")


def test_verify_captions_verdicts():
    # 2026-10-07: the second, caption-only reading confirms a recorded caption
    # when one of its readings (or its lines joined) names the same caption
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    V = importlib.import_module("verify_captions")
    # Masiello Sciabola scan 32: a description vs the printed caption
    assert V.verdicts(["Immagine di una mano impugnando una sciabola in posizione normale"],
                      ["Modo normale d'impugnare la sciabola."]) == ["unconfirmed"]
    assert V.verdicts(["Two fencers demonstrating a half-circle movement"], []) == ["unconfirmed"]
    # Tiboldi scan 44: printed, read again with small differences
    assert V.verdicts(["Fig. 20. — Diagramma delle parate semplici orizzontali."],
                      ["Fig. 20. - Diagramma delle parate semplici orizzontali"]) == ["printed"]
    # Edom scan 39: the labels of one figure, read one per line
    assert V.verdicts(["Prime — Tierce — Seconde — Quinte"], ["Prime", "Tierce", "Seconde", "Quinte"]) == ["printed"]
    assert V.verdicts(["Fig. 3. — Épée à pointe d'arrêt.", "Fig. 4. — Le masque."],
                      ["Fig. 3. Épée à pointe", "Fig. 4. — Le masque."]) == ["printed", "printed"]
    assert V._lines("NONE") == [] and V._lines("Fig. 1.\nFig. 2.") == ["Fig. 1.", "Fig. 2."]
    # where to read: caption boxes; around a recorded picture with none
    page = {"boxes": [["picture", 0.96, [0.2, 0.4, 0.4, 0.7]], ["caption", 0.7, [0.26, 0.72, 0.37, 0.74]],
                      ["caption", 0.5, [0.26, 0.72, 0.37, 0.74]]]}
    assert V.regions(page, True) == [("caption", (0.26, 0.72, 0.37, 0.74))]
    assert V.regions({"boxes": [["picture", 0.9, [0.2, 0.4, 0.4, 0.7]]]}, True)[0][0] == "around picture"
    assert V.regions({"boxes": [["text", 0.9, [0, 0, 1, 1]]]}, False) == []


def test_caption_descriptions_dropped_and_junk_cleaned():
    # 2026-10-07: step 1 sometimes recorded the OCR model's description of a
    # picture as its caption, or left its prompt / an image tag on a caption
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    for d in ("Two fencers demonstrating a parry and counterattack",          # Barbasetti
              "Due fencers demonstrating the fourth parry",
              "Immagine di una mano impugnando una sciabola in posizione normale",  # Masiello
              "Diagram showing a triangle with labeled points P, F', and F",
              "Figure 1: A drawing of a person in a fencing stance",          # Robaglia
              "A man in a fencing stance with his right leg forward and left leg back"):
        assert R.describes_picture(d), d
    for c in ("Fig. 55. — Figure théorique. — Montrant que dans la fente",   # Dubois: printed
              "Molinello di testa a sinistra", "Le gant", "Veste. Masque.",
              "PREMIER MOUVEMENT DE LA MISE EN GARDE.",
              "Fig. 87. — Application de notre technique par deux de mes élèves",
              "Due schermatori in posizione di legamento"):   # ambiguous: kept, not guessed
        assert not R.describes_picture(c), c
    assert R.clean_caption("Fig. 11 -- the picture is essentially the whole page (little or no running text)") == "Fig. 11"
    assert R.clean_caption("FIG. 35. Velocimetro schermistico Rossi. — ![Vel") == "FIG. 35. Velocimetro schermistico Rossi."
    assert R.clean_caption("bassa. — ![x](a.png) — (1) Chiamasi") == "bassa. — (1) Chiamasi"
    assert R.figure_caption({"caption": "Two fencers demonstrating a parry", "caption_en": "Two fencers…"}) == ""
    assert R.figure_caption({"caption": "Two fencers demonstrating x", "decided": True}) == "Two fencers demonstrating x"
    assert R.figure_caption({"caption": "Le gant", "caption_en": "The glove"}) == "The glove"


def test_join_across_an_honorific():
    # Jacob 25/26: "... qui m'en diminueront le poids, MM." | "Anatole de La
    # Forge et Ranc. A trois ..." -- "MM." is not a full stop; 13 such breaks
    # in 11 books (Baudry 61 "nous dit M." | "Lafaugère ...")
    p = [{"body": "si je ne le partageais avec deux hommes qui m'en diminueront le poids, MM."},
         {"body": "Anatole de La Forge et Ranc.\nA trois on peut faire ce que seul on n'oserait pas."}]
    assert join_split_sentences(p) == 1
    assert "MM. Anatole de La Forge et Ranc." in p[0]["body"] + p[1]["body"]
    # a real sentence end before a capital is still left alone
    p = [{"body": "Il tirait au corps."}, {"body": "Anatole arriva."}]
    assert join_split_sentences(p) == 0
    # a plate's caption line is not a sentence start (Masiello 1887 pdf 448)
    p = [{"page_raw": "none", "body": "Destro e mancino cavazione al fianco"}, {"body": ""},
         {"page_raw": "367", "body": "tutte quelle azioni che col destro finirebbero al petto sopra, anche col mancino."}]
    assert join_split_sentences(p) == 0
    assert p[0]["body"] == "Destro e mancino cavazione al fianco"
    # nor a plate's list of labels (Masiello 1887 pdf 462, the saber's parts)
    labels = "Sciabola montata\nModo d'impugnare la sciabola\nForte\nMedio\nDebole\nGhiera\nCoccia"
    p = [{"page_raw": "none", "body": labels}, {"body": ""},
         {"page_raw": "379", "body": "taglio verso la punta e comprende la quarta parte della lama;\nle scannellature."}]
    assert join_split_sentences(p) == 0 and p[0]["body"] == labels


def test_cited_titles_original_first():
    # Owner, 2026-12-31: a cited work keeps its own title, in italics, with
    # the English in parentheses. The model writes either order.
    import _pagekind as pk
    src = ("Le capitaine Coste, dans son livre Fleurets rompus, le dit. L'ouvrage est intitulé « Traité "
           "de la science des armes ». Voir la Bibliographie de l'Escrime (page 64) et le mot ferrailleur.")
    f = pk.titles_original_first
    good = "in his book <i>Fleurets rompus</i> (Broken Foils), says so"
    assert f("in his book <i>Broken Foils</i> [Fleurets rompus], says so", src) == good
    assert f("in his book <i>Fleurets rompus</i> [Broken Foils], says so", src) == good
    assert f(good, src) == good
    # in quotation marks (André pdf 394)
    assert f("entitled “Treatise on the Science of Arms [Traité de la science des armes]”", src) == \
        "entitled “<i>Traité de la science des armes</i>” (Treatise on the Science of Arms)"
    # inside parentheses: square brackets (Barbasetti pdf 26)
    assert f("(<i>Bibliography of Fencing</i> [Bibliographie de l'Escrime], page 64)", src) == \
        "(<i>Bibliographie de l'Escrime</i> [Bibliography of Fencing], page 64)"
    assert f("(<i>Bibliographie de l'Escrime</i> (Bibliography of Fencing), page 64)", src) == \
        "(<i>Bibliographie de l'Escrime</i> [Bibliography of Fencing], page 64)"
    # a word discussed as a word, a title the page doesn't print, a title
    # with no sure beginning: left as they are
    for t in ("the word <i>ferrailleur</i> [brawler]", "<i>Yellow Book</i> [Livre Jaune]",
              "in his book Broken Foils [Fleurets rompus], says so"):
        assert f(t, src) == t, t
    # the term passes stay out of an original title ("Traité d'Fencing"),
    # the same title alone further on included; a kept term is no title
    t = "<i>Bibliographie de l'Escrime</i> (Bibliography of Fencing). See <i>Bibliographie de l'Escrime</i>. <i>Riposte</i> (a term)"
    m, saved = pk.mask_titles(t, src)
    assert "Escrime" not in m and "<i>Riposte</i>" in m, m
    assert pk.unmask_titles(m, saved) == t


def test_misread_running_heads_take_the_right_heads_english():
    # Masiello 1902 "MASIEMLO" (28 pages), Grisier "CAUSEBIE": the book's own
    # text says which spelling is a word; the page count does not
    # (Barbasetti: BARBASSETTI on 63 pages, right on 11)
    from _ocr_heads import misread_heads as M
    text = "La scherma di fioretto. Luigi Barbasetti. Quarto e quinto quadro. Causerie. Préface en forme de"
    heads = {"LUIGI BARBASSETTI": 63, "LUIGI BARBASETTI": 11, "LA SCHERMA DI FIORETTO": 58,
             "LA SCHERMA DI FIORETTTO": 34, "QUADRO QUARTO": 5, "QUADRO QUINTO": 4,
             "PRÉFACE EN FORME DE CAUSERIE,": 19, "PRÉFACE EN FORME DE CAUSIRIF,": 1}
    assert M(heads, text) == {"LUIGI BARBASSETTI": "LUIGI BARBASETTI",
                              "LA SCHERMA DI FIORETTTO": "LA SCHERMA DI FIORETTO",
                              "PRÉFACE EN FORME DE CAUSIRIF,": "PRÉFACE EN FORME DE CAUSERIE,"}
    # different numbers; a short unknown word: two heads, or no evidence
    assert M({"FIGURES DU CHAPITRE II": 3, "FIGURSE DU CHAPITRE III": 1}, "figures du chapitre") == {}
    assert M({"LE DUEL.": 17, "LE DUOL.": 1}, "le duel") == {}
    # either apostrophe: one head
    assert M({"MANUEL D'ESCRIME": 205, "MANUEL D\u2019ESCRIME": 4}, "manuel d'escrime") == \
        {"MANUEL D\u2019ESCRIME": "MANUEL D'ESCRIME"}


def test_caption_keeps_names_and_sentence_starts():
    # 2026-12-31: 303 of 755 reviewed captions would have been lowered on a
    # retranslation, and some were in the PDFs ("Mr. louis Mérignac",
    # "Scuola c. a. blengini")
    from _tx_case import match_case as C
    for src, en in (
            ("FIG. 1. — M. Louis Mérignac. — Position de la garde.", "FIG. 1. — Mr. Louis Mérignac. — On-guard position."),
            ("Scuola C. A. Blengini. — (Posizione in prima figura N. 2).",
             "Scuola C. A. Blengini. — (Position in <i>prima</i> figure N. 2)."),
            ("Fig. 11. — La garde de La Touche. (Dessin de P. Chaigneau", "Fig. 11. — The guard of La Touche. (Drawing by P. Chaigneau"),
            ("Feinte de ventre pour porter le coup de gorge. Les points marquent la feinte.",
             "Feint of the belly hit to deliver the throat hit. The points mark the feint."),
            ("2e Position — la garde.", "2nd Position — the guard."),
            ("Pl. 6. — Tierce haute — SECONDE DES MODERNES", "Pl. 6. — High Tierce — SECONDE OF THE MODERNS"),
            ("Fig. 52. — Rapière, lame espagnole. (Musée de Cluny).", "Fig. 52. — Rapier, Spanish blade. (Cluny Museum).")):
        assert C(src, en) == en, C(src, en)
    # the model's own capitals still go
    assert C("Position de la garde de tierce.", "Position Of The Guard Of Tierce.") == "Position of the guard of tierce."


def test_notes_on_a_page_kept_after_failed_tries():
    # Bruno pdf 33, 153, 194: a page kept with the low-confidence banner had
    # its notes left raw in the text
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        T = importlib.import_module("_translate")
    except (OSError, ImportError, SystemExit):
        return
    out = T._fallback("He makes a bind<fn>It. legamento</fn>.", "Fa un legamento.", 30,
                      lambda t: (t.replace("<fn>It. legamento</fn>", "†1") + "\n\n___FOOTNOTES___\n†1 Italian: legamento", 1))
    assert out.startswith("[low-confidence translation") and "<fn>" not in out and "†1 Italian" in out, out


def test_italian_rules_checked_in_code():
    # line names: adjective in English, before the name (Masiello 1887, Blengini pdf 77)
    from _tx_terms import apply_always_translate as A
    assert A("the <i>fianconata</i> of <i>quarta</i> bassa, could") == "the <i>fianconata</i> of low <i>quarta</i>, could"
    assert A("or <i>quarta bassa</i>") == "or low <i>quarta</i>"
    assert A("OF THE <i>FIANCONATA</i> OF <i>QUARTA</i> BASSA.") == "OF THE <i>FIANCONATA</i> OF LOW <i>QUARTA</i>."
    assert A("ends.\n<i>Terza</i> bassa is") == "ends.\nLow <i>terza</i> is"
    assert A("«parata di quarta bassa»") == "«parata di quarta bassa»"
    # the future as printed (owner, 2026-11-12)
    from _tx_checks import future_lost as F
    src = "Legherà di terza. Alzerà il braccio, sposterà il ferro e prenderà la posizione."
    assert F(src, "He engages in terza. He raises the arm, moves the blade and takes the position.")
    assert not F(src, "He will engage in terza. He will raise the arm, will move the blade and take the position.")
    # «se / quando» + future is a present in English; dovrà / potrà are must / can; «però» is no verb
    assert not F("Se avanzerà, quando retrocederà, si dovrà parare; però potrà ferire.", "If he advances, when he retreats, one must parry.")
    # "4ª" is a line name, not "4th"; a numbered part or class is one
    import _glossary_table as G
    t = next(x for x in G.load("Italian") if x["id"] == "line-numerals")
    assert G.forbidden_found(t, "attacked in 4th and in 3rd, with low 4th.")
    assert not G.forbidden_found(t, "the exercises of the 2nd and 3rd part; the figure of the 4th plate; the 5th lesson")


def test_report_lists_a_picture_the_english_only_pdf_leaves_out():
    # Tiboldi pdf 6 (a labelled figure rated 0.59), Girard pdf 40 (a folded
    # plate rated 0.74 on a page of 26 words); not a stamp, a box of text, a
    # table page, or a picture that is drawn
    import json, tempfile
    import _layout as L
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "intermediate").mkdir()
        text = ["text", 0.9, [0.1, 0.6, 0.9, 0.9]]
        pages = [[["picture", 0.59, [0.16, 0.26, 0.85, 0.37]], text],
                 [["picture", 0.74, [0.11, 0.03, 0.88, 0.55]]],
                 [["picture", 0.60, [0.4, 0.3, 0.55, 0.4]], text],
                 [["picture", 0.60, [0.1, 0.58, 0.9, 0.92]], text],
                 [["picture", 0.95, [0.16, 0.26, 0.85, 0.37]], text]]
        (Path(d) / "intermediate" / "layout.json").write_text(json.dumps(
            {"model": "t", "pages": {str(n): {"w": 100, "h": 150, "boxes": b} for n, b in enumerate(pages)}}))
        prose = "La lama si compone di due parti principali. " * 30
        doubt = lambda i, t: [round(s, 2) for _, s in L.pictures_in_doubt(d, i, t, False)]
        assert doubt(0, prose + "\nFig. 2. — Impugnatura.") == [0.59]
        assert doubt(1, "Dixiéme Planche. " * 12) == [0.74]
        assert doubt(2, prose) == [] and doubt(3, prose + "\nFig. 3.") == [] and doubt(4, prose + "\nFig. 3.") == []
        assert doubt(0, prose + "\nFig. 2.\n<table><tr><td>a</td></tr></table>") == []


def test_glossary_and_bibliography_pages():
    # 2026-10-13: prompt rule 7b (a glossary keeps its headword) and the
    # book-title line were followed on some pages, not others. Glossary and
    # bibliography pages are found per book; code completes what the model
    # left out.
    import _pagekind as pk
    g1 = ("Haut. — Expression qui sert à désigner les lignes au-dessus de la main.\n"
          "Invité. — Mouvement de la lame, ayant pour effet d'ouvrir une ligne.\n"
          "Justesse. — Précision du tireur qui touche l'adversaire à l'endroit voulu.")
    g2 = ("Mesure. — Être à portée de l'adversaire quand il attaque.\n"
          "Opposition. — Parade sans choc apparent, qui écarte le fer ennemi.\n"
          "Pointer. — (Sabre.) Porter le coup de pointe ou en faire la menace.")
    # the list's last page: two entries carrying the order on (Gomard pdf 113)
    g3 = ("- Se relever, c'est se mettre en garde après le coup porté.\n"
          "- Tourné du poignet. Ce mot n'est pas encore admis par les dictionnaires.\n"
          "Voir à la table générale pour les termes techniques suivants.")
    # run-in section headings: same shape, not alphabetical (Kirchhoffer pdf 24)
    heads = ("Battement. — Choc sec donné sur la lame de l'adversaire.\n"
             "Pression. — Action de presser la lame de l'adversaire.\n"
             "Froissé. — Glissement vif et fort le long du fer ennemi.")
    # an alphabetical list of names (Lambertini): no definitions
    names = ("Engel Leone maestro d'armi — Torino\nEnrichetti Cesare maestro d'armi — Parma\n"
             "Fangarezzi Giuseppe prof. di scherma — Odessa")
    bib = ("L'Art des armes, par Danet. Paris, 1766.\n"
           "Il vero Maneggio di spada, d'Alessandro Senesio. In Bologna, 1660.\n"
           "L'Exercice des armes ou le maniement du fleuret, par le Perche du Coudray. Paris, 1676.\n"
           "Les vrays Principes de l'espée seule, par Philibert de La Touche. Paris, 1670.")
    prose = "Il tirait au corps. On dit qu'il était fort.\nEn 1766 parut un livre."
    kinds = pk.book_page_kinds([prose, g1, g2, g3, heads, heads, names, names, bib, prose])
    assert kinds == {1: "glossary", 2: "glossary", 3: "glossary", 8: "bibliography"}, kinds
    assert pk.book_page_kinds([prose, g1, prose]) == {}       # one page is not enough

    en = ("High. — Expression used to designate the lines above the hand.\n"
          "Invitation. — Movement of the blade whose effect is to open a line.\n"
          "<i>Justesse</i> (accuracy). — The fencer's precision in touching.")
    assert pk.complete_glossary(en, g1).split("\n") == [
        "<i>Haut</i> (high). — Expression used to designate the lines above the hand.",
        "<i>Invité</i> (invitation). — Movement of the blade whose effect is to open a line.",
        "<i>Justesse</i> (accuracy). — The fencer's precision in touching."]
    # same word in both, a headword with its own comma, a kept term in the English
    src = ("Opposition. — Parade sans choc apparent, qui écarte le fer ennemi.\n"
           "Etre croisé, se croiser, se dit d'un tireur qui porte le pied trop à gauche.\n"
           "Coup jugé ; se dit d'une attaque prévue dans tous ses mouvements.")
    en = ("Opposition. — Parry without apparent shock, which deflects the blade.\n"
          "To be crossed, to cross, is said of a fencer who carries the foot too far left.\n"
          "<i>Coup</i> judged; said of an attack foreseen in all its movements.")
    assert pk.complete_glossary(en, src).split("\n") == [
        "<i>Opposition</i>. — Parry without apparent shock, which deflects the blade.",
        "<i>Etre croisé, se croiser</i> (to be crossed, to cross), is said of a fencer who carries the foot too far left.",
        "<i>Coup jugé</i> (<i>coup</i> judged); said of an attack foreseen in all its movements."]
    # lines not one for one: left as it is
    assert pk.complete_glossary("High. — Expression used.", g1) == "High. — Expression used."

    en = ("The Art of Arms, by Danet. Paris, 1766.\n"
          "The true handling of the sword [Il vero Maneggio di spada], by Alessandro Senesio. In Bologna, 1660.\n"
          "The exercise of arms or the handling of the foil, by le Perche du Coudray. Paris, 1676.\n"
          "The true principles of the épée alone, by Philibert de La Touche. Paris, 1670.")
    out = pk.complete_bibliography(en, bib).split("\n")
    # the original first, its English in parentheses (owner, 2026-12-31;
    # before that the other way round: "The Art of Arms [L'Art des armes]")
    assert out[0] == "<i>L'Art des armes</i> (The Art of Arms), by Danet. Paris, 1766."
    assert out[1] == ("<i>Il vero Maneggio di spada</i> (The true handling of the sword), "
                      "by Alessandro Senesio. In Bologna, 1660.")
    assert out[2] == ("<i>L'Exercice des armes ou le maniement du fleuret</i> (The exercise of arms "
                      "or the handling of the foil), by le Perche du Coudray. Paris, 1676.")
    assert pk.complete_bibliography("\n".join(out), bib).split("\n") == out      # already there
    # years out of step: left as it is
    assert pk.complete_bibliography(en.replace("1676", "1677"), bib) == en.replace("1676", "1677")

    # 2026-10-13 GPU test: an entry over two lines; "by" opening a line;
    # "by way of dialogue" is not the author
    src = ("Nouveau traité de l'art des armes,\npar Nicolas Demeuse. Liège, 1778.\n"
           "Lo Schermo, nel quale per via di dialogo si discorre, d'Angelo Viggiani. In Venetia, 1575.")
    en = ("New Treatise on the Art of Arms\nby Nicolas Demeuse. Liège, 1778.\n"
          "The Fencing, in which, by way of dialogue, there is discourse, of Angelo Viggiani. In Venice, 1575.")
    assert pk.complete_bibliography(en, src).split("\n") == [
        "<i>Nouveau traité de l'art des armes</i> (New Treatise on the Art of Arms)",
        "by Nicolas Demeuse. Liège, 1778.", en.split("\n")[2]]

    # the model's own half-italic headword; the headword is safe from the term passes
    src = ("Coup jugé. C'est lorsqu'on a prévu le coup de son adversaire.\n"
           "Écraser le fer. Trop appuyer sur l'arme de l'adversaire quand on attaque.\n"
           "Écraser (s'). Trop plier sur les jarrets en garde, défaut commun.")
    en = ("<i>Coup</i> jugé (judged hit). It is when one has foreseen the hit of one's adversary.\n"
          "<i>Écraser le fer</i> (to crush the blade). To press too hard on the weapon of the adversary.\n"
          "<i>Écraser</i> (to crush). To bend too much on the back of the knees.")
    out = pk.complete_glossary(en, src)
    assert out.startswith("<i>Coup jugé</i> (judged hit). It is"), out
    masked, saved = pk.mask_headwords(out)
    assert "fer" not in masked.split("\n")[1].split("(")[0]
    assert pk.unmask_headwords(masked, saved) == out


def test_quotation_left_untranslated():
    # Masiello 1887 pdf 73: a French quotation kept in French, noted
    # "French in the original" -- the note is for a translated quotation
    from _rules import TX
    f = TX["quotation_left_untranslated"]
    assert f("with a <i>fendente</i>.\nSans le bouter d'estocq ou hachier.<fn>French in the original</fn>\nAnd")
    assert f("Vigeant writes: « L'impulsion qu'il donna à son art »<fn>French in the original</fn>.")
    assert not f("Mérignac writes that \"Viggiani is the first author who admits several thrusts.\" "
                 "<fn>French in the original</fn>")
    assert not f("as Vigeant says: « Far from it »<fn>French in the original</fn>")   # too short to judge
    assert not f("Sans le bouter d'estocq ou hachier.")                             # no note


def test_untranslated_paragraph_is_found():
    # 2026-10-14: whole paragraphs left in another language, flagged only by
    # the review report afterwards -- now retried in step 2
    from _rules import TX
    f = TX["untranslated_paragraph"]
    assert f("Some text.\n\n(*) Voluntaria omnis et gratuita opera pugnantium fuit; nam ad hoc "
             "non cogebantur, sed sponte sua et ex animo")[1] == "Latin"         # Marchionni pdf 34
    assert f("» Dispense ma valeur d'un combat inegal;\n» Trop peu d'honneur pour moi suivrait "
             "cette victoire, et le vainqueur")[1] == "French"                    # Florio pdf 55
    assert f("Non schivar, non parar, non ritirarsi\nVoglion costor, nè qui destrezza ha parte; "
             "che la spada del destro è per la gloria")[1] == "Italian"           # Blengini pdf 82 (verse)
    # English with kept terms, notes and bracketed original titles is fine
    assert f("The <i>riposte</i> of <i>quarte</i> is made in the line of the engagement.") is None
    assert f("The Art of Arms [L'art des armes, ou la manière la plus certaine de se servir de l'épée], "
             "by Danet. Paris, 1766.") is None
    assert f("<i>Haut</i> (high). — Expression used to designate the lines above the hand.") is None


def test_colpo_diritto_is_a_straight_thrust():
    # Marchionni 1847: «colpo diritto» -> "straight hit" 120 of 142 times,
    # rule line or not (2026-10-14)
    from _rules import TX
    from functools import partial
    f = partial(TX["restore_straight_thrust"], lang="Italian")
    src = "§ 1. Colpo diritto nella linea alta di dentro. Si tira il colpo diritto."
    assert f("§ 1. Straight hit in the inside high line. One delivers the straight hit.", src) == \
        "§ 1. Straight thrust in the inside high line. One delivers the straight thrust."
    assert f("STRAIGHT HITS", "COLPI DIRITTI") == "STRAIGHT THRUSTS"
    # only as many as the source has; none without it
    assert f("a straight hit, then a straight hit", "un colpo dritto") == "a straight thrust, then a straight hit"
    assert f("a straight hit", "una botta") == "a straight hit"
    assert TX["restore_straight_thrust"]("a straight hit", "un colpo diritto", lang="French") == "a straight hit"


def test_kept_term_takes_the_books_case():
    # Kirchhoffer scan 74 «(Fleuret — Épée — Sabre.)» (reviewer, 2026-10-18:
    # case matches the book, no exceptions); Lambertini «in Quarta»
    from _rules import TX
    f = TX["source_case_kept_terms"]
    assert f("(Foil — <i>épée</i> — Saber.)", "(Fleuret — Épée — Sabre.)") == "(Foil — <i>Épée</i> — Saber.)"
    assert f("one parries in <i>quarta</i>.", "si para di Quarta.") == "one parries in <i>Quarta</i>."
    # the book lowercase, the English capitalised mid-sentence
    assert f("such as the <i>Schwerdt</i> (1)", "comme le schwerdt (1)") == "such as the <i>schwerdt</i> (1)"
    # a capital at a sentence start is grammar: neither side counts it
    assert f("then the <i>riposte</i>.", "Riposte du tac au tac.") == "then the <i>riposte</i>."
    assert f("<i>Riposte</i> at once.", "puis la riposte.") == "<i>Riposte</i> at once."
    # a capitals heading in the book doesn't set the word's case in the text
    src = "DELLA RISPOSTA DI CAVAZIONE.\nUna cavazione al petto."
    assert f("OF THE <i>CAVAZIONE</i> RIPOSTE.\nA <i>cavazione</i> to the chest.", src) == \
        "OF THE <i>CAVAZIONE</i> RIPOSTE.\nA <i>cavazione</i> to the chest."
    # the book uses both cases: paired in order inside one paragraph only
    assert f("in <i>quarta</i> then <i>quarta</i>", "di Quarta poi di quarta") == "in <i>Quarta</i> then <i>quarta</i>"
    assert f("in <i>quarta</i>\nthen <i>quarta</i>\nx", "di Quarta poi di quarta") == "in <i>quarta</i>\nthen <i>quarta</i>\nx"
    # a term opening its line as the book's line does, capitalised (Gomard scan 113)
    assert f("Engagement.\n<i>épée</i>.\nFoible.", "Engagement.\nÉpée.\nFaible.") == \
        "Engagement.\n<i>Épée</i>.\nFoible."
    assert f("<i>riposte</i> follows.", "la riposte suit.") == "<i>riposte</i> follows."
    # Maestro too (reviewer, 2026-10-18: follow the book)
    assert f("I became a fencing <i>Maestro</i>.", "divenni maestro d'armi.") == "I became a fencing <i>maestro</i>."


def test_capitals_line_stays_in_capitals():
    # reviewer, 2026-10-18: case matches the book. "PREMIÈRE PARTIE." came
    # out "First Part." (5 books), "ALLIEVO." "Student." (Masiello)
    from _rules import TX
    f = TX["source_caps_lines"]
    assert f("First Part.\n\nThe lunge is made.", "PREMIÈRE PARTIE.\n\nOn se fend.") == \
        "FIRST PART.\n\nThe lunge is made."
    # a word the book prints in small letters keeps its case
    assert f("By Dr. W. Hamstrong.", "PAR LE Dr. W. HAMSTRONG.") == "BY Dr. W. HAMSTRONG."
    # kept terms stay tagged; a stray "<" is not a tag (Gomard scan 245)
    assert f("<ripostes by simple <i>coups</i>.", "RIPOSTES PAR COUPS SIMPLES.") == \
        "<RIPOSTES BY SIMPLE <i>COUPS</i>."
    assert f("ripostes by simple <i>coups</i>.", "RIPOSTES PAR COUPS SIMPLES.") == \
        "RIPOSTES BY SIMPLE <i>COUPS</i>."
    # paragraphs that don't line up one for one: nothing (Florio scan 81)
    assert f("Northern fencing.", "III. SCHERMA SETTENTRIONALE.\nLa scherma.") == "Northern fencing."
    # a long English line against a short heading: shifted, left alone
    assert f("Nevertheless, French fencing has merits arising from the nature of the people.",
             "SCHERMA ITALIANA.") == \
        "Nevertheless, French fencing has merits arising from the nature of the people."
    # an empty-page placeholder is not a heading
    assert f("[Empty page]", "TAV. III") == "[Empty page]"


def test_sentence_case_heading_stays_in_sentence_case():
    # owner card gen-heading-case, 2026-12-26: a heading the book sets in
    # sentence case is not capitals in the English (Saint-Martin «Du
    # battement d'épée.», Gomard pdf 166 «Du dégagement.», Masiello 1887
    # pdf 62 «La cavalleria.»; scans checked)
    from _rules import TX
    f = TX["source_sentence_lines"]
    assert f("OF THE DISENGAGEMENT.\n\nThe disengagement is the action.",
             "Du dégagement.\n\nLe dégagement est l'action.") == \
        "Of the disengagement.\n\nThe disengagement is the action."
    assert f("CHIVALRY\n\nThe new events.", "La cavalleria.\n\nI nuovi avvenimenti.") == \
        "Chivalry\n\nThe new events."
    # a word the page's English capitalises mid-sentence keeps its capital;
    # a kept term keeps its tags (Saint-Martin scan 143, Masiello 1902 § 28)
    assert f("OF THE BEATS IN TIERCE TO THRUST SECONDE.\n\nThe beats are made in Tierce, and in Seconde.",
             "Des battemens de Tierce pour tirer Seconde.\n\nLes battemens se font de Tierce et de Seconde.") == \
        "Of the beats in Tierce to thrust Seconde.\n\nThe beats are made in Tierce, and in Seconde."
    assert f("§ 28. — OF THE <i>CAVAZIONI</i>.\n\nOne makes them.", "§ 28. — Delle cavazioni.\n\nSi eseguiscono.") == \
        "§ 28. — Of the <i>cavazioni</i>.\n\nOne makes them."
    # a roman numeral stays (Danet scan 344)
    assert f("V. OF THE NINE THRUSTS OF THE ARMS,\n\nText.", "V. Des neuf bottes des armes,\n\nTexte.") == \
        "V. Of the nine thrusts of the arms,\n\nText."
    assert f("N. 78. — OF THE INVITATIONS.\n\nText.", "N. 78. — Degli inviti.\n\nTesto.") == \
        "N. 78. — Of the invitations.\n\nText."           # Bruno pdf 106
    # the page's signature gives no mid-sentence capitals (Masiello 1902
    # scan 74: "§ 31. — Of The straight feint." from "MASIELLO, <i>The Fencing…")
    assert f("§ 31. — OF THE STRAIGHT FEINT.\n\nThe feint.\n\nMASIELLO, <i>The Fencing of the Foil</i>.",
             "§ 31. — Della finta dritta.\n\nLa finta.\n\nMASIELLO, La scherma di fioretto.") == \
        "§ 31. — Of the straight feint.\n\nThe feint.\n\nMASIELLO, <i>The Fencing of the Foil</i>."
    # not touched: a Title Case line (Barbasetti «Parte Prima.»: _heading_title_case's),
    # a book's signature line (Masiello «MASIELLO, La scherma di sciabola.»),
    # a line the book prints in capitals, paragraphs that don't pair one for one
    assert f("FIRST PART.\n\nText.", "Parte Prima.\n\nTesto.") == "FIRST PART.\n\nText."
    assert f("MASIELLO, THE SABER FENCING.\n\nText.", "Masiello, La scherma di sciabola.\n\nTesto.") == \
        "MASIELLO, THE SABER FENCING.\n\nText."
    assert f("FIRST PART.\n\nText.", "PREMIÈRE PARTIE.\n\nTexte.") == "FIRST PART.\n\nText."
    assert f("OF THE DISENGAGEMENT.", "Du dégagement.\n\nLe dégagement.") == "OF THE DISENGAGEMENT."


def test_paragraph_style_layout():
    # reviewer, 2026-10-18: one paragraph style per book. The OCR marks
    # paragraphs at random (Kirchhoffer pdf 13); structure keeps its own lines.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        R._font("times-roman")
    except Exception:                        # needs PyMuPDF: runs in the image
        return
    lay = lambda text, **k: [("GAP" if l.gap else round(l.indent)) for l in
                             R.layout(text, 2000, 9, paras="indented", **k)]
    para = round(9 * R.PARA_INDENT_EM)
    long1 = "First long paragraph of running text that goes on and on and ends here."
    # stray blank line between two paragraphs dropped; both indented
    assert lay(long1 + "\n\nThe weapon. To practise fencing one uses a weapon called a foil, as here.") == [para, para]
    # a short run-in list item after a paragraph is a paragraph too
    assert lay(long1 + "\n  The thumb guard, of leather or padded cloth;") == [para, para]
    # a run-in section title keeps its space
    assert lay(long1 + "\n\nL'épée. — Tous les assauts sérieux s'exécutent à la pointe d'arrêt.") == [para, "GAP", para]
    # dialogue / drill lines: structure, untouched
    assert lay("Maestro:\nHolds the weapon in the high line\n\nI. TEMPO") == [0, 0, "GAP", 0]
    # a page opening mid-sentence: no indent
    assert lay("of the adversary, who then has to parry in quarte and return to his guard.") == [0]
    # ... nor one the scan's text layer shows running on (_textlayer.CONT, pdf 14)
    assert lay("\x02" + long1 + "\n" + long1) == [0, para]
    # a long numbered paragraph is a paragraph (Joseph-Renaud pdf 8)
    assert lay(long1 + "\n\n4° The right arm must be almost completely extended, as we shall see.") == [para, para]
    # the gap after a line ending ":" stays (Gomard scan 229)
    assert lay("Coups deceiving the half-counter of octave, the septime and the quarte:\n\n"
               "Feint of the disengagement of septime; f. of the counter-disengagement.") == [para, "GAP", para]
    # a heading in capitals is centred when the book centres them
    assert lay("LES CONTRE-TEMPS", centre=True)[0] > 100
    assert lay("LES CONTRE-TEMPS") == [0]
    # a page's last line cut off mid-sentence is not a heading (Prévost-Jollivet pdf 210)
    assert lay(long1 + "\n\nThis first movement consists in taking a pace forward, in", centre=True)[-1] < 100


def test_render_line_helpers():
    # pure helpers of the paragraph layout (2026-10-18)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    # a sentence the OCR broke at a printed line end is put back together
    assert R._rejoin("Saber bouts, in the fencing hall,\nare less subject to conventions.") == \
        ["Saber bouts, in the fencing hall, are less subject to conventions."]
    assert R._rejoin("{ Feint of the disengagement of sixte;\nf. of the counter") == \
        ["{ Feint of the disengagement of sixte;", "f. of the counter"]
    assert R._rejoin("He returns to guard.\nthen") == ["He returns to guard.", "then"]
    assert R._heading_line("LES CONTRE-TEMPS") and not R._heading_line("THE POMMEL ...... 26")
    assert R._RUN_IN.match("L'épée. — Tous") and R._RUN_IN.match("Tactique générale. — Nous")
    assert not R._RUN_IN.match("The fencer who attacks must either take the blade — or disturb")


def test_page_side_from_neighbours():
    # reviewer, 2026-10-18: number and head in the book's places. A page
    # without a read number takes its side from the nearest one (pages alternate)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    L = importlib.import_module("_layout")
    plan = {"odd": {"folio": ("top", "L"), "head": "R"}, "even": {"folio": ("top", "R"), "head": "L"}}
    folios = ["21", "22", "[23]", "24", ""]
    assert L.page_side(plan, folios, 0)["folio"] == ("top", "L")     # Kirchhoffer: odd on the left
    assert L.page_side(plan, folios, 2)["folio"] == ("top", "L")     # [23] -> odd
    assert L.page_side(plan, folios, 4)["folio"] == ("top", "L")     # after 24 -> odd
    assert L.page_side(None, folios, 0) is None
    # 2026-11-14: a roman folio sets the side too (Jacob-André preface "V")
    roman = ["I", "II", "III", "IV", "V"] + [""] * 20 + ["1"]
    assert L.page_side(plan, roman, 4)["folio"] == ("top", "L")      # V -> odd
    assert L.page_side(plan, roman, 3)["folio"] == ("top", "R")      # IV -> even
    assert L.page_side(plan, roman, 5)["folio"] == ("top", "R")      # after V -> even
    assert L._slot([0, 0, [0.12, 0, 0.15, 0]]) == "L" and L._slot([0, 0, [0.4, 0, 0.55, 0]]) == "C"


def test_divider_restored_from_source():
    # reviewer, 2026-10-18: the book's section divider (Joseph-Renaud's ⁂,
    # read as "**") is kept -- put back where the source has it, only when the
    # English has the source's lines one for one
    from _rules import TX
    f = TX["restore_dividers"]
    src = "First paragraph.\nSecond paragraph.\n**\nThird paragraph."
    assert f("First.\nSecond.\nThird.", src) == "First.\nSecond.\n\n[[DIVIDER]]\n\nThird."
    assert f("First.\nSecond and third.", src) == "First.\nSecond and third."     # lines don't match
    assert f("First.\nSecond.", "First.\nSecond.") == "First.\nSecond."
    assert f("First.\n___FOOTNOTES___\n(1) n", "A.\n* * *") == "First.\n___FOOTNOTES___\n(1) n"


def test_lesson_paired_into_two_columns():
    # reviewer, 2026-10-18: Barbasetti's lessons are two columns -- master left,
    # pupil's numbered steps right -- and read as alternating actions; the OCR
    # gives them as two blocks. Paired back only when the counts match.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    rows = ["<i>Maestro</i>:", "Holds the weapon on the high line", "Executes a parry of change", "",
            "Student:", "I. TIME", "Takes the blade", "II. TEMPO", "Circles inside to the lunge.", "", "Next."]
    out = R._pair_lesson(rows)
    assert out[0].startswith("\x00TABLE") and out[1:] == ["", "Next."]
    assert out[0].count("<tr>") == 3 and "Holds the weapon" in out[0] and "Circles inside" in out[0]
    # one master line against two steps: left as it is
    rows2 = ["Holds the weapon on the high line", "", "I. TIME", "Takes the blade", "II. TEMPO", "Circles."]
    assert R._pair_lesson(rows2) == rows2


def test_lesson_step_label_stays_tempo():
    # Barbasetti: "I. TEMPO" came out "I. TIME" 38 of 86 times (reviewer, 2026-10-18: Tempo)
    from _rules import TX
    f = TX["fix_known_garbles"]
    assert f("I. TIME\nTakes the blade\nII. TEMPO", "I. TEMPO\nPrende il ferro\nII. TEMPO") == \
        "I. TEMPO\nTakes the blade\nII. TEMPO"
    assert f("I. TIME", "Prima volta") == "I. TIME"


def test_translated_tables_placed_at_markers():
    # reviewer, 2026-10-18: translated tables in the text where the book has them
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    text = "Intro.\n\n[[TABLE]]\n\nAfter."
    out, ok = R.place_tables(text, {"en": ["<table>A</table>", "<table>B</table>"]})
    assert ok and out == "Intro.\n\n\x00TABLE<table>A</table>\n\x00TABLE<table>B</table>\n\nAfter."
    # a table the OCR read as headings only (null): the marker stays, for the pointer
    out, ok = R.place_tables(text, {"en": [None]})
    assert not ok and out == text
    assert R.place_tables(text, None) == (text, False)
    # one marker, a translated table and one without (Kirchhoffer scan 74)
    out, ok = R.place_tables(text, {"en": ["<table>A</table>", None, None]})
    assert not ok and out == "Intro.\n\n\x00TABLE<table>A</table>\n[[TABLE]]\n\nAfter."   # one pointer for both
    assert R.place_tables("No table.", None) == ("No table.", True)


def test_table_number_cells_or_and():
    # Bruno 1891: "3. o 1. e 2." -- a cell of numbers is never sent to the
    # model (no word), so its Italian or / and stayed (2026-10-18)
    from _rules import TX
    f = TX["number_cells_or_and"]
    assert f("<tr><td>3. o 1. e 2.</td><td>3.</td><td>1. o 3. o caduta</td></tr>") == \
        "<tr><td>3. or 1. and 2.</td><td>3.</td><td>1. o 3. o caduta</td></tr>"


def test_false_friends_flagged():
    # 2026-10-19: Kirchhoffer pdf 63 «ignoraient» -> "ignored" (did not know);
    # Gomard «il ignore la riposte»; Danet «exemples sensibles» -> "sensible"
    import importlib, os
    if not os.path.exists("/app/translation_prompt.txt"):   # the report module needs the image
        return
    sys.path.insert(0, str(_PIPELINE))
    f = importlib.import_module("quality_report").false_friends
    assert f("les champions ignoraient la patience", "the champions ignored the patience")
    assert f("par des exemples sensibles", "through sensible examples")
    assert not f("les champions ignoraient la patience", "the champions knew nothing of the patience")
    assert not f("ayant demandé réparation", "having demanded reparation")


def test_lost_negations_counted():
    # 2026-10-19: a lost "not" (Kirchhoffer pdf 87); notes count on both sides
    # (Marchionni scan 107 opens with a footnote's end, moved to the notes);
    # «ne ... guère» -> "seldom" and Italian "non ... che" ("only") are no loss
    from _rules import TX
    f = TX["lost_negations"]                 # step 2's retry gate; the report uses the same
    pad = " word" * 40
    assert f("Nous ne cesserons de le répéter. Il ne faut jamais rompre.", "We shall cease to repeat it. One must break." + pad, False) == 2
    assert f("Ils ne sont guère provoqués et ne provoquent guère.", "They are seldom challenged and seldom challenge." + pad, False) == 0
    assert f("non rappresenta che una leva; non può consistere che in questo", "it is only a lever" + pad, True) == 0
    assert f("Le tireur ne peut se perfectionner que par le fait.", "The fencer can only improve by practice." + pad, False) == 0
    # 2026-12-21: «ne ... plus que» = "now only" (Joseph-Renaud pdf 79); «ne ... plus» alone,
    # or with a «que» past a stop, stays a negation; «quarte» is no «que»
    assert f("vous ne cherchez plus à en donner qu'un seul. Le premier n'est plus que la préparation.",
             "you now seek to give only one. The first is now only the preparation." + pad, False) == 0
    assert f("Je ne vous parle plus. Que faites-vous? Il ne pare plus en quarte.",
             "I speak to you. What are you doing? He parries in quarte." + pad, False) == 2
    # real "no longer" with a «que» close by: a conjunction, a comma, «qu'il» (JR, Grisier, Gomard)
    assert f("Le maître ne lui dit plus ce qu'il doit faire. Il ne peut plus vous frapper, tandis qu'il "
             "vous est facile de l'assaillir. Nous n'avons plus cette lourde épée qu'il fallait tenir.",
             "The master tells him what to do. He can strike you, whereas it is easy. We have the heavy sword." + pad,
             False) == 3
    assert f("de ne plus recommencer. Tel n'est pas notre avis.", "to begin again. Such is our view." + pad, False) == 2
    assert f("Rien n'est plus facile que de confondre ces deux opérations.",
             "Nothing is easier than confusing these two operations." + pad, False) == 0
    assert f("Rien n'est plus facile que de confondre ces deux opérations.",
             "It is easier to confuse these two operations." + pad, False) == 1


def test_lost_footnote_is_noticed():
    # Marchionni 1847 pdf 34 (2026-10-14): the retry for three Latin notes
    # dropped all three; Florio pdf 44 lost (4) and (5)
    from _rules import TX
    f = TX["note_bodies"]
    src = ("text (1) more text.\n\n(1) Voluntaria omnis et gratuita opera pugnantium fuit.\n"
           "(**) De principatu civitatis, quam Ibeum vocabant, ambigentes.")
    assert f(src) == 2
    assert f("text (1) more text.") == 0                        # a call is not a note
    assert f("(1), ma siccome non può darsi difesa") == 0        # nor a call opening a line
    # a finished page: notes gathered in the block, one after another, one in italics
    assert f("text (1) more.\n___FOOTNOTES___\n(1) Abridged Collection. (2) <i>Estramaçon</i>, "
             "cutting saber. (3) <i>Estocade</i>, hit given with the point.") == 3


def _run_plain() -> int:
    fns = sorted((n, f) for n, f in globals().items()
                 if n.startswith("test_") and callable(f))
    fails = 0
    for name, fn in fns:
        try:
            fn()
            print(f"  ok   {name}")
        except AssertionError as e:
            fails += 1
            print(f"  FAIL {name}: {e}")
        except Exception as e:  # noqa: BLE001
            fails += 1
            print(f"  ERR  {name}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - fails}/{len(fns)} passed")
    return 1 if fails else 0


def test_lesson_table_from_columns():
    # format review, 2026-10-22: Masiello sets lessons as tables of paragraphs,
    # Maestro | Allievo side by side; the OCR reads one column after the other.
    # Rebuilt from where each paragraph starts on the scan (pdf 286, its pieces)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    src = ["Maestro.", "Invito di quarta.", "Parata terza.", "Allievo.",
           "Inclinato leggermente un poco il tronco in avanti, e battendo contemporaneamente il piede",
           "Evitando il contatto del ferro avversario, eseguirà la cavazione al fianco",
           "Si eseguisce in due tempi dall'invito di quarta dell'avversario:"]
    rows = ["Maestro.", "Invites in quarta.", "Parries terza.", "Student.",
            "Inclining the trunk slightly forward, and stamping the right foot on the ground at the same time, he will simulate a straight thrust",
            "Avoiding the contact of the enemy's sword, he will execute the cavazione to the flank as prescribed",
            "It is executed in two tempi from the invitation of quarta of the opponent:"]
    lines = [(85, 73, "Maestro.", 130), (200, 73, "Allievo.", 250),
             (90, 90, "Invito di quarta.", 150), (190, 90, "Inclinato leggermente un poco il", 333),
             (190, 103, "tronco in avanti, e battendo", 333), (90, 150, "Parata terza.", 140),
             (190, 150, "Evitando il contatto del ferro av-", 333), (190, 163, "versario, eseguirà la cavazione", 333),
             (63, 200, "Si eseguisce in due tempi dall'invito di quarta dell'av-", 336)]
    found = T.lesson_columns(rows, src, lines, 400)
    assert len(found) == 1
    a, z, html = found[0]
    assert (a, z) == (0, 6)
    assert html.count("<tr>") == 3 and "<td>Invites in quarta.</td><td>Inclining" in html and "<th>Maestro.</th>" in html
    # one column only (a drill's short lines): no table
    assert T.lesson_columns(["A short command.", "Another command.", "A third one here."],
                            ["Un ordre court.", "Un autre ordre.", "Un troisième ici."],
                            [(90, 90, "Un ordre court.", 150), (90, 110, "Un autre ordre.", 150), (90, 130, "Un troisième ici.", 150)], 400) == []


def test_columns_lesson_and_contents():
    # format review, 2026-10-22: Barbasetti's Maestro/Allievo lessons came out one
    # column after the other in the side-by-side (its aligned layout splits at the
    # blank line between them, pdf 133); its two-column contents were read across
    # the columns, out of order (pdf 9)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        R._font("times-roman")
    except Exception:
        return
    t = ("<i>Maestro</i>:\nInvites or engages in <i>terza</i>\nParries <i>quarta</i>\n\n"
         "Student:\nI. TEMPO\nThreatens the thrust inside\nII. TEMPO\nThreatens the cavazione outside\n\n"
         "To apply this double feint, one presumes a tendency in the opponent to use such parries.")
    blocks = R.lesson_glue(t).split("\n\n")
    assert len(blocks) == 2 and R._pair_lesson(R._rejoin(blocks[0]))[0].startswith("\x00TABLE")
    assert R.lesson_glue("A heading\n\nMaestro:\nParries") == "A heading\n\nMaestro:\nParries"
    # a blank line between every line of the lesson (pdf 141); the next lesson's heading stays apart
    t2 = ("III. EXAMPLE\n\n<i>Maestro</i>:\n\nStands with the blade engaged\n\nAs if feinted, parries quarta\n\n"
          "Student:\n\nI. TEMPO\nWithdraws the weapon\n\nII. TEMPO\nRe-extends the arm.\n\nIV. EXAMPLE\n\nHe stands in line")
    g = R.lesson_glue(t2)
    assert "\n\nIV. EXAMPLE\n\n" in g and "\x00TABLE" in R._pair_lesson(R._rejoin(g.split("\n\nIV.")[0]))[2]
    toc = ("49. Circlings . . . Page 119 | 53. Feints . . . . Page 124\n"
           "50. Feint Circling » 121 | 54. Beat and Circling . . » 126\n51. Feint . . » 122 |")
    order = [re.match(r"\d+", "".join(x[0] for x in l.spans)).group(0)
             for l in R.layout(toc, 400, 9, paras="indented", toc=True) if l.spans and l.spans[0][0][:1].isdigit()]
    assert order == ["49", "50", "51", "53", "54"]
    # rows the OCR didn't keep in pairs (Barbasetti pdf 7): number order
    toc2 = ("5. Guard . . . . . Page 37\n6. Target . . . . » 39 | 10. Step back . . . . Page 41\n"
            "11. Lunge . . . . . » 42\n7. Line of offense . . . » 39 | 12. From the Lunge . » 43")
    order = [re.match(r"\d+", "".join(x[0] for x in l.spans)).group(0)
             for l in R.layout(toc2, 400, 9, paras="indented", toc=True) if l.spans and l.spans[0][0][:1].isdigit()]
    assert order == ["5", "6", "7", "10", "11", "12"]


def test_picture_caption_and_ornaments_from_layout():
    # format review, 2026-10-22: a wide caption right under a picture (Kirchhoffer
    # pdf 12) is drawn centred and level with it; a small centred mark between
    # paragraphs is a divider (Joseph-Renaud's ⁂) -- boxes from the real pages
    import json, os, tempfile
    L = _layout_mod()
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(f"{t}/intermediate")
        pages = {"0": {"boxes": [["picture", 0.95, [0.24, 0.10, 0.70, 0.46]], ["caption", 0.69, [0.27, 0.47, 0.67, 0.50]],
                                 ["text", 0.9, [0.13, 0.55, 0.70, 0.90]]]},
                 "1": {"boxes": [["picture", 0.97, [0.09, 0.41, 0.68, 0.60]], ["caption", 0.86, [0.36, 0.63, 0.42, 0.64]],
                                 ["text", 0.9, [0.09, 0.65, 0.68, 0.90]]]},
                 "2": {"boxes": [["text", 0.9, [0.30, 0.20, 0.85, 0.32]], ["picture", 0.56, [0.558, 0.539, 0.586, 0.554]],
                                 ["text", 0.9, [0.30, 0.57, 0.85, 0.80]]]}}
        json.dump({"pages": pages}, open(f"{t}/intermediate/layout.json", "w"))
        assert L.picture_caption(t, 0) == (0.47, 0.50)
        assert L.picture_caption(t, 1) is None          # Barbasetti's «(Fig. 32)»: too narrow to be a caption block
        assert L.ornaments(t, 2) == [0.546]


def test_glossary_hanging_indents():
    # format review, 2026-10-22: Prévost-Jollivet's glossary (pdf 315-317) is set
    # with hanging indents -- entry flush, the lines after it indented
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    lines = [(100, 100, "Coup d'arrêt. L'expression en donne la signification par elle-même:", 900),
             (125, 120, "c'est faire une attaque simple sur la marche de l'adversaire pour", 900),
             (125, 140, "l'arrêter quand il attaque en marchant.", 600),
             (100, 160, "Coup jugé. C'est lorsqu'on a prévu le coup de son adversaire.", 860),
             (100, 180, "Couvrir (se), ou prendre l'opposition. C'est, lorsqu'on attaque ou", 900),
             (125, 200, "qu'on riposte, se garantir le corps, autant que possible, en fermant", 900),
             (125, 220, "la ligne où l'on tire, c'est-à-dire en portant la main qui tient", 900),
             (125, 240, "l'arme à la limite de la ligne.", 500),
             (100, 260, "Croiser (se), être croisé. Pour un droitier, c'est, étant en garde ou", 900),
             (125, 280, "fendu, avoir le pied droit trop à gauche, et n'avoir pas.", 700)]
    kinds, places = T.profile(lines, 1000)
    assert places.count("hanging") == 4 and kinds[1] == kinds[2] == "run"
    rows = ["Coup d'arrêt. L'expression en donne", "Coup jugé. C'est lorsqu'on a prévu",
            "Couvrir (se), ou prendre l'opposition", "Croiser (se), être croisé. Pour un droitier"]
    assert T.row_places(rows, lines, 1000) == ["hanging"] * 4
    try:
        R = importlib.import_module("_render")
        R._font("times-roman")
    except Exception:
        return
    out = R.layout("\x05Coup jugé. " + "It is when one has foreseen the hit of the adversary, and so on. " * 3,
                   200, 9, paras="indented")
    assert out[0].indent == 0 and all(l.indent > 0 for l in out[1:])


def test_divider_put_back_from_layout():
    # format review, 2026-10-22: Joseph-Renaud's ⁂ is dropped by the OCR on
    # about half its pages; the layout detector boxes it between paragraphs
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    class Page:
        class rect:
            width, height = 1000, 1000
        def __init__(self, lines): self.lines = lines
        def get_text(self, kind, flags=0):
            return {"blocks": [{"lines": [{"bbox": (x0, y, x1, y + 12), "spans": [{"text": t}]}
                                          for x0, y, t, x1 in self.lines]}]}
    lines = [(270, 100, "difficile, soit parfaitement exécuté, et sans aucune hésitation de", 900),
             (230, 120, "la part de l'élève qui doit suivre la leçon avec la plus grande", 900),
             (230, 140, "attention jusqu'au bout.", 500),
             (270, 200, "Dérober est fort difficile. Certes, on apprend aussi vite à dérober", 900),
             (230, 220, "que l'on apprend à parer quand on a bien compris le mouvement.", 900)]
    src = "difficile, soit parfaitement exécuté, et sans aucune\nDérober est fort difficile. Certes, on apprend"
    eng = ("difficult, be perfectly executed, and without any hesitation on the part of the pupil until the end.\n"
           "To evade is very difficult. Certainly, one learns to evade as quickly as one learns to parry.")
    out = T.apply(eng, src, Page(lines), ornaments=[0.17])
    assert T.DIVIDER in out and out.index(T.DIVIDER) < out.index("To evade")
    # the divider stays a line of its own, never behind a row mark (pdf 141)
    assert any(l == T.DIVIDER for l in out.split("\n"))
    # an ornament under the page's last line ends the section (pdf 72); not on a short page
    six = lines + [(230, 240, "et la fin de cette leçon qui doit se faire avec le plus grand soin.", 800)]
    end = T.apply(eng, src, Page(six), ornaments=[0.30])
    assert end.rstrip().endswith(T.DIVIDER)
    assert not T.apply(eng, src, Page(lines[:3]), ornaments=[0.30]).rstrip().endswith(T.DIVIDER)
    # a word on that height (a heading's «ET») is text, not an ornament
    assert T.DIVIDER not in T.apply(eng, src, Page(lines + [(560, 165, "ET", 590)]), ornaments=[0.17])


def test_english_quotation_marks():
    # reviewer, 2026-10-22: English quotation marks, not guillemets; a lone »
    # is a ditto mark; per-line « (Gomard, Barbasetti) and the OCR's • for it
    # (Prévost-Jollivet pdf 237: came out as a bulleted list) go
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    q = R.english_quotes
    assert q("called « of the foil » which") == "called “of the foil” which"
    assert q('the "wall" said "go"') == "the “wall” said “go”"
    assert q("4th  » wide imperfect defensive;") == "4th  » wide imperfect defensive;"
    assert q("b) « third », »   »   »   on the inside") == "b) “third”, »   »   »   on the inside"
    assert q("after the examination\n« approved, with patents") == "after the examination\napproved, with patents"
    assert q("closing from before. » Then") == "closing from before.” Then"
    assert q("terms:\n• The employment of the left hand\n• of fencing. We have seen\n• frequently to parry.»") == \
        "terms:\n“The employment of the left hand\nof fencing. We have seen\nfrequently to parry.”"
    assert q("• First item;\n• Second item;\n• Third item.") == "• First item;\n• Second item;\n• Third item."
    t = '\x00TABLE<table><tr><th colspan="13">Fencers</th></tr></table>'     # table HTML untouched (pdf 75)
    assert q('A "word"\n' + t) == "A “word”\n" + t


def test_margin_note_echoes_dropped():
    # format review, 2026-10-22: Gomard's margin notes also read into the running
    # text appeared twice (pdf 310, 65); a short lesson cell the margin step took
    # for a note is real text and stays (Masiello pdf 581)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    g = ("He speaks of the riposte in an indirect manner.\nThe reprise named and used for the first time.\n\n"
         "⟦MARGIN: He speaks of the riposte in an indirect manner.⟧\n\nriposte, but in an indirect manner.\n\n"
         "⟦MARGIN: indirect. The reprise named and used for the first time.⟧\n\nHe knows the reprises.")
    out = R.drop_margin_echoes(g)
    assert out.count("He speaks of the riposte") == 1 and out.count("The reprise named") == 1
    m = ("Invites in prima or quinta.\nParries seconda.\n\nFrom the guard of seconda he will incline the trunk.\n\n"
         "⟦MARGIN: Parries seconda.⟧\n\n⟦MARGIN: Parries seconda.⟧\n\nAvoiding the contact he will deliver.")
    # the text keeps the cell; the note repeated on the page is a misread
    # label and goes (2026-11-17: the cell had become "He will parry
    # seconda.", 4 words, and went as the notes' echo)
    assert R.drop_margin_echoes(m).count("Parries seconda.") == 1 and "MARGIN" not in R.drop_margin_echoes(m)


def test_footnote_runs_split():
    # format review, 2026-10-22: the translation runs several author's notes
    # into one line; each is its own note (Kirchhoffer pdf 26, Prévost-Jollivet pdf 210)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
    except ImportError:
        return
    f = R.split_note_run
    assert f("(1) Too often, alas! the jurors are not chosen. (2) The regulation is the same.") == [
        "(1) Too often, alas! the jurors are not chosen.", "(2) The regulation is the same."]
    assert f("(1) F. MASIELLO. Op. cit. (2) F. MASIELLO. Op. cit.") == ["(1) F. MASIELLO. Op. cit.", "(2) F. MASIELLO. Op. cit."]
    assert f("1. Drafted by the Academy. 2. The name wall, see p. 3. Then.") == [
        "1. Drafted by the Academy.", "2. The name wall, see p. 3. Then."]
    assert f("(1) Measures 2 metres (3) wide.") == ["(1) Measures 2 metres (3) wide."]     # not next in sequence
    assert f("†1 French: riposte") == ["†1 French: riposte"]
    assert R.split_footnotes("Body.\n___FOOTNOTES___\n(1) A. (2) B.")[1] == ["(1) A.", "(2) B."]


def test_text_layer_paragraph_starts():
    # reviewer, 2026-10-21: the OCR's line breaks made new paragraphs beside a
    # drop capital (Kirchhoffer pdf 12) and at the top of a page that runs on
    # (pdf 14, a hyphenated word carried its line over). The scan's text
    # layer shows the printed indents. (start, y, text, end) from the real pages.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    unmark = lambda t: t.replace("\x03", "").replace("\x04", "")      # the row marks are the layout's business
    W = 1024
    # scan 11: three lines round the drop capital L, then an indented paragraph
    lines = [(212, 1012, "ESCRIME au fleuret étant classée parmi les exercices vio-", 843),
             (212, 1039, "lents, il ne faudra pas l'enseigner aux enfants trop jeunes.", 843),
             (212, 1065, "Jusqu'à l'âge de douze ans, il sera préférable de leur", 846),
             (149, 1092, "faire exécuter les mouvements de « gymnastique de chambre »,", 843),
             (150, 1119, "appelés encore « gymnastique suédoise ».", 599),
             (173, 1146, "Les exercices de force (poids, haltères, etc.) et les exercices", 848),
             (151, 1171, "aux agrès devront être pratiquée modérément, dans la crainte", 848),
             (150, 1199, "des déformations du corps.", 444)]
    rows = ["L'ESCRIME au fleuret étant classée parmi les exercices violents, il ne faudra pas l'enseigner aux enfants trop jeunes.",
            "Jusqu'à l'âge de douze ans, il sera préférable de leur faire exécuter les mouvements",
            "Les exercices de force (poids, haltères, etc.) et les exercices aux agrès devront être pratiqués modérément."]
    opens, joins = T.hints(rows, lines, W)
    assert joins == [False, True, False] and opens is False
    # scan 13: running head and folio, then a first line at the margin
    lines = [(141, 160, "1", 153), (590, 150, "ENTRAINEMENT", 841),
             (144, 212, "fier de certains masques de prix modéré que l'on trouve dans le", 838),
             (144, 239, "commerce, principalement dans les bazars, qui n'offrent pas", 839),
             (145, 266, "toujours toutes les garanties de solidité nécessaire. Il sera égale-", 840),
             (146, 346, "treillis métallique;", 300),
             (170, 372, "Un gant rembourré avec crispin souple ou dur, de manière à", 842),
             (148, 400, "amortir le choc dans les rencontres de garde qui peuvent se", 843)]
    rows = ["Il faudra se méfier de certains masques de prix modéré", "Un gant rembourré avec crispin souple ou dur"]
    opens, joins = T.hints(rows, lines, W)
    assert opens is True and joins == [False, False]
    # scan 12: a page opening with an indented line; one-line list items in a row stay starts
    lines = [(229, 210, "Pour les futurs jeunes escrimeurs, les meilleurs exercices à", 871),
             (207, 236, "pratiquer seront : la marche, la course, la natation, la danse,", 872),
             (210, 263, "tation en un mot, tous les exercices dits « de souplesse ».", 801),
             (237, 492, "Le garde-pouce, en cuir ou en étoffe rembourrée;", 730),
             (238, 519, "La poignée, en bois garni de fil d'étoffe, de caoutchouc ou", 878),
             (216, 544, "encore de filigrane et de différentes grosseurs ;", 701)]
    rows = ["Pour les futurs jeunes escrimeurs, les meilleurs", "Le garde-pouce, en cuir ou en étoffe rembourrée;",
            "La poignée, en bois garni de fil d'étoffe"]
    opens, joins = T.hints(rows, lines, W)
    assert opens is False and joins == [False, False, False]
    # Joseph-Renaud scan 45: one-line dialogue paragraphs indented 4 %, one under
    # the other -- the line above ends short, so each is its own paragraph
    lines = [(231, 100, "que je ne vous touche pas. En effet, mon attaque fait une ligne", 790),
             (233, 120, "brisée et votre contre-attaque fait une ligne droite; grâce au coup que", 791),
             (231, 140, "je reçois, il m'est impossible de vous atteindre, vous le voyez.", 700),
             (275, 160, "« Donc, travaillons cette défensive !...", 520),
             (275, 180, "« Sur mon coup en cavant dessus à l'avant-bras, contre-atta-", 790),
             (231, 200, "quez à l'avant-bras ! Non, ne baissez pas la main... Vous voyez,", 791)]
    rows = ["que je ne vous touche pas. En effet", "« Donc, travaillons cette défensive", "« Sur mon coup en cavant dessus"]
    assert T.hints(rows, lines, 1000) == (True, [False, False, False])
    # Kirchhoffer pdf 24: «Pression. —» under the one-line «Battement. —»;
    # the layer pads the short line's end to the margin, but both start at
    # the page's indent, so each is its own paragraph
    lines = [(151, 180, "Battement. — Frapper le fer ennemi d'un petit coup sec et net.", 823),
             (153, 207, "Pression. — Appuyer assez fortement et sans saccade sur le", 825),
             (129, 237, "fer ennemi. Froissé. — Frapper violemment", 827),
             (131, 289, "sur le fer ennemi. Le froissé peut être employé", 829),
             (132, 318, "désarmer l'adversaire,", 368),
             (156, 342, "Coulé. — Glisser le long et en appuyant sur le fer", 829),
             (133, 373, "ennemi.", 219)]
    rows = ["Battement. — Frapper le fer ennemi", "Pression. — Appuyer assez fortement", "Coulé. — Glisser le long et en appuyant"]
    assert T.hints(rows, lines, W)[1] == [False, False, False]
    # Masiello 1887 pdf 128 (Internet Archive layer): line starts scattered off
    # the printed ones -- not trusted, nothing changes
    lines = [(35, 78, "tutti, molto più che le condizioni dell'Italia eran", 321),
             (96, 89, "revolissime allo sviluppo progressivo della nostra sche", 321),
             (58, 102, "ma. Ma come sempre tanto presumettero da non curarsi", 321),
             (35, 118, "affatto degli altri, da non badare se in Italia si", 321),
             (36, 133, "e si fosse scritto: la grande nazione ci credeva im", 323),
             (36, 146, "e cadaveri. E fu grave errore.", 195),
             (48, 169, "La cosa appare evidente dall'esame dei loro trattati.", 321),
             (49, 184, "Dall'opera del Labat passano non pochi anni, prima", 323),
             (35, 199, "che si abbia un nuovo trattato d'importanza, poiché", 323),
             (62, 214, "cini, si può vedere già usata in Italia prima e rif", 322),
             (36, 229, "in moltissimi trattati.", 144)]
    rows = ["La cosa appare evidente dall'esame dei loro trattati.", "Dall'opera del Labat passano non pochi anni"]
    assert T.hints(rows, lines, 382) == (None, [False, False])
    # no text layer to speak of: nothing changes
    assert T.hints(rows, [], W) == (None, [False, False])
    # apply() on a page whose OCR kept the printed lines (Joseph-Renaud pdf 53):
    # running-on rows are joined -- but never after a word split by a hyphen
    # (it read "Then- after"; left as it was)
    class Page:
        class rect: width = 1000
        def __init__(self, lines): self.lines = lines
        def get_text(self, kind, flags=0):
            return {"blocks": [{"lines": [{"bbox": (x0, y, x1, y + 12), "spans": [{"text": t}]}
                                          for x0, y, t, x1 in self.lines]}]}
    pg = Page([(308, 100, "Vous faites donc, sans les annoncer de la voix, des prises lentes,", 928),
               (266, 120, "larges, visibles, en toutes les lignes. Vous veillez à ce que chaque", 929),
               (265, 140, "faciles à dérober... mettez-y plus de vitesse, plus d'imprévu... En-", 920),
               (265, 160, "suite exécutez-les en marchant... l'élève les dérobera en rompant", 929),
               (266, 180, "pied droit ou du pied gauche), et au contact du fer, pas avant !...", 600),
               (307, 200, "Puis, en rompant un peu davantage, l'élève dérobera à l'avant-", 929)])
    src = "\n".join(l[2] for l in pg.lines)
    eng = ("You therefore make, without announcing them by the voice, slow takings of the blade,\n"
           "wide, visible, in all the lines. You see to it that each evasion is perfectly executed\n"
           "easy to evade... put more speed, more unexpectedness into them... Then-\n"
           "after execute them in advancing... the pupil will evade them in breaking ground\n"
           "with the right foot or the left foot, and at the contact of the blade, not before!...\n"
           "Then, in breaking ground a little more, the pupil will evade to the fore-")
    # Kirchhoffer pdf 13: no space in print before «Le vêtement de l'escrimeur. —»,
    # so the OCR's blank line goes; a gap the layer shows is never added
    rows = ["être molle ; 2° ne pas être trop fine du bout; 3° ne pas être trop",
            "lourde au talon.", "Le vêtement de l'escrimeur. — Une veste d'armes"]
    lines = [(221, 748, "elle doit remplir les conditions suivantes : 1° être flexible sans", 884),
             (221, 774, "être molle ; 2° ne pas être trop fine du bout; 3° ne pas être trop", 884),
             (221, 800, "lourde au talon.", 385),
             (244, 826, "Le vêtement de l'escrimeur. — Une veste d'armes, généralement", 886),
             (222, 851, "en coutil blanc ou de couleur claire, doublée de toile à voile, afin", 885),
             (223, 876, "d'empêcher les lames cassées de pénétrer. En salle d'armes, il", 884)]
    assert T.spacing(rows, lines) == [None, False, False]      # row 0 is the first text line: nothing above to measure
    assert T.spacing(rows, lines[:3] + [(244, 852, lines[3][2], 886)] + lines[4:])[2] is True
    pg13 = Page(lines)
    eng13 = ("not to be too thin at the tip; 3° not to be too heavy at the heel, said of a blade in general.\n\n"
             "The clothing of the fencer. — A fencing jacket, generally of white cotton, lined.")
    assert unmark(T.apply(eng13, "\n".join(["elle doit remplir les conditions suivantes : 1° être flexible sans",
                                      "Le vêtement de l'escrimeur. — Une veste d'armes"]), pg13)) == T.CONT + eng13.replace("\n\n", "\n")
    assert unmark(T.apply(eng, src, pg)).split("\n") == [
        "You therefore make, without announcing them by the voice, slow takings of the blade, "
        "wide, visible, in all the lines. You see to it that each evasion is perfectly executed "
        "easy to evade... put more speed, more unexpectedness into them... Then-",
        "after execute them in advancing... the pupil will evade them in breaking ground "
        "with the right foot or the left foot, and at the contact of the blade, not before!...",
        "Then, in breaking ground a little more, the pupil will evade to the fore-"]


def test_display_pages_centred():
    """A title page, half-title, plate title: no printed page number and a
    few short blocks -- centred, its OCR "running head" taken as its title
    (Kirchhoffer pdf 6, 10). A numbered page, a contents page or a page of
    running text is not one."""
    from _render import display_page
    title = "FOIL, by Kirchhoffer\n<i>ÉPÉE</i>, by J. Joseph-Renaud\n\n48 ENGRAVINGS\n\nLarousse Library"
    assert display_page(title, "[3]") and display_page(title, "") and display_page(title, "none")
    assert not display_page(title, "12")
    assert not display_page("[Empty page]", "")
    assert not display_page("[[TABLE]]", "")
    assert not display_page(" ".join(["word"] * 40), "")
    assert not display_page("\n\n".join(["Line"] * 9), "")


def test_line_names_plain():
    """A French book's line names are stored plain -- the PDF draws them all
    italic (test_line_names_italic_at_render) -- so a [[fix]] matches however
    the model wrote them (Joseph-Renaud had 111 italic, 1,585 plain). Kept
    terms around them stay italic; Italian lines are left alone."""
    assert plain_line_names("a <i>barré</i> in <i>octave</i>, <i>Sixtes</i>") == "a <i>barré</i> in octave, Sixtes"
    assert plain_line_names("PARRY OF <i>QUARTE</i>") == "PARRY OF QUARTE"
    assert plain_line_names("low <i>quarta</i> and <i>quarta bassa</i>") == "low <i>quarta</i> and <i>quarta bassa</i>"
    assert enforce_kept_terms("parry <i>tierce</i> and riposte") == "parry tierce and <i>riposte</i>"
    # riposte / remise italic in every form, the English verb too (reviewer,
    # 2026-10-31; Kirchhoffer "has remised", JR "<i>riposted</i>" and "riposted")
    assert house_italics("he has remised, riposting; RIPOSTES and <i>ripostes</i>") \
        == "he has <i>remised</i>, <i>riposting</i>; <i>RIPOSTES</i> and <i>ripostes</i>"
    assert house_italics("a counter-riposte; the premises; « <i>remise</i> »; the riposter") \
        == "a counter-<i>riposte</i>; the premises; \u201c<i>remise</i>\u201d; the riposter"   # English quotes since 2026-11-09
    assert house_italics("<i>quarte</i> then <i>quarta</i>", french=False) == "<i>quarte</i> then <i>quarta</i>"
    # «bourrer» / «larder» are footnoted terms (reviewer, 2026-10-31): ram, jab,
    # first use noted "French: bourrer" (Joseph-Renaud pdf 88, 61)
    seen = set()
    out = enforce_footnoted_terms("he attacks en bourrant, then another bourrade", seen)
    assert out == "he attacks by ramming<fn>French: bourrer</fn>, then another ramming thrust<fn>French: bourrade</fn>", out
    assert enforce_footnoted_terms("a fencer who will bourrer", seen) == "a fencer who will ram"
    assert enforce_footnoted_terms("the bourreau's axe", set()) == "the bourreau's axe"


def test_footnoted_terms_questionnaire():
    """Terms questionnaire, 2026-10-31: slang and fencer types translated with
    a first-use note. «picoteur» etc. have a backstop; «se loger», «s'enferrer»
    ... are ordinary words elsewhere, so only the model's own note is accepted
    (canonical form, curly apostrophe too). Italian: camminando, forconatore."""
    from _rules import TX
    seen = set()
    assert enforce_footnoted_terms("against picoteurs and a picoteur", seen) \
        == "against prickers<fn>French: picoteur</fn> and a pricker"
    body, n = pull_footnotes("to lodge yourself<fn>Fr. vous loger</fn>, he runs onto the point<fn>Fr. s\u2019enferrer</fn>; "
                             "a <i>lodging</i><fn>Fr. loger</fn>; a hint<fn>Fr. indice</fn>", "", set())
    assert n == 2 and body.endswith("___FOOTNOTES___\n†1 French: se loger\n†2 French: s'enferrer"), body
    assert "a hint;" not in body and "a hint" in body
    body, n = pull_footnotes("straight thrust advancing<fn>It. camminando</fn>", "", set(), lang="Italian")
    assert n == 1 and body.endswith("†1 Italian: camminando"), body
    assert TX["enforce_footnoted_terms"]("un forconatore", set(), lang="Italian") == \
        "un pitchforker<fn>Italian: forconatore</fn>"


def test_place_tables_hand_written_table():
    # Gomard scan 159 (pdf 161): the four-lines table written as HTML in a
    # hand edit is drawn as a table; [[TABLE]] markers still take tables.json
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        R = importlib.import_module("_render")
        f = R.place_tables
    except (TypeError, AttributeError, ImportError):   # needs real PyMuPDF (in the image)
        return
    tb = "<table><tr><th>Outside-high line.</th></tr><tr><td>The <i>tierce</i></td></tr></table>"
    text, ok = f("the four lines:\n\n" + tb + "\n\n1° There are four", None)
    assert ok and "\n\x00TABLE" + tb + "\n" in text, text
    text, ok = f("before\n[[TABLE]]\nafter", {"en": ["<table><tr><td>x</td></tr></table>"]})
    assert ok and text == "before\n\x00TABLE<table><tr><td>x</td></tr></table>\nafter", text
    assert f("a <table> mentioned in a sentence", None) == ("a <table> mentioned in a sentence", True)


def test_plate_frame_box_not_a_second_picture():
    # Kirchhoffer pdf 17: the detector boxes the photo (0.76) and the printed
    # frame round it (0.60); on a page with no text both passed 0.6, and the
    # framed page was drawn again, without its caption, on a sheet of its own
    import json, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    import _layout
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/intermediate")
        def run(boxes):
            json.dump({"pages": {"0": {"boxes": boxes}}}, open(f"{d}/intermediate/layout.json", "w"))
            _layout._LAY_CACHE.pop(d, None)
            return _layout.pictures(d, 0, score=0.6)
        photo, frame = (0.29, 0.21, 0.74, 0.7), (0.17, 0.13, 0.86, 0.85)
        assert run([["picture", 0.76, list(photo)], ["picture", 0.6, list(frame)]]) == [photo]
        # Tiboldi pdf 7: a whole figure (sword and arm) round its stronger
        # hand box, which touches its edge -- both stay, the figure is not cut
        fig, hand = (0.15, 0.53, 0.88, 0.6), (0.52, 0.535, 0.88, 0.59)
        assert fig in run([["picture", 0.9, list(hand)], ["picture", 0.7, list(fig)]])
        # a plate of several figures boxed whole, one figure boxed alone: the plate stays
        assert (0.1, 0.1, 0.9, 0.9) in run([["picture", 0.9, [0.15, 0.15, 0.4, 0.4]], ["picture", 0.7, [0.1, 0.1, 0.9, 0.9]]])


def test_pictures_file_kept_line_ignored():
    # decoration_sheet.py writes "kept:" (reviewed, kept); step 3 reads only
    # "decoration:" and "drop:" from books/<stem>.pictures
    import importlib, os, tempfile
    sys.path.insert(0, str(_PIPELINE))
    try:
        L = importlib.import_module("_layout")
    except ImportError:
        return
    with tempfile.TemporaryDirectory() as d:
        folder = os.path.join(d, "zz_test_book_translated")
        os.makedirs(folder)
        open(os.path.join(folder, "zz_test_book.pictures"), "w").write(
            "# comment\ndrop: 3.1, 17, 20-21\nkept: 5.2, 7.1\n")
        off, drop = L.picture_rules(folder)
    assert not off and drop == {(2, 1), (16, 0), (19, 0), (20, 0)}, drop


def test_translate_gold_passes_book_language():
    # evals/translate_gold.py calls the term / note rules itself; without
    # lang= they default to French, so an Italian gold book got the French
    # term lists and "French:" note labels (2026-11-06, after the rules
    # stopped reading BOOK_LANG)
    import ast
    src = (Path(__file__).resolve().parent / "translate_gold.py").read_text(encoding="utf-8")
    calls = [c for c in ast.walk(ast.parse(src)) if isinstance(c, ast.Call)
             and isinstance(c.func, ast.Name)
             and c.func.id in ("enforce_terms", "enforce_footnoted", "pull_footnotes")]
    assert len(calls) == 4, len(calls)
    missing = [c.lineno for c in calls if "lang" not in {k.arg for k in c.keywords}]
    assert not missing, f"no lang= on lines {missing}"

def test_retranslate_reads_notes_in_book_language():
    # retranslate_pages() rebuilt the notes already given from "French:"
    # lines only, so a redone page of an Italian book repeated an
    # "Italian: legamento" note given on another page (Masiello fioretto /
    # sciabola carry such repeats, 2026-11-06)
    from _rules import TX
    notes_already_given = TX["notes_already_given"]
    tr = ["a bind†1\n\n___FOOTNOTES___\n†1 Italian: legamento",
          "redone page",
          "a glide†1\n\n___FOOTNOTES___\n†1 Italian: filo"]
    st = notes_already_given(tr, [2, 3], "Italian")
    assert st["fn_seen"] == {"legamento"} and st["footnoted_seen"] == {"legamento"}, st
    assert notes_already_given(tr, [], "French")["fn_seen"] == set()
    fr = ["une liement†1\n\n___FOOTNOTES___\n†1 French: liement"]
    assert notes_already_given(fr, [], "French")["fn_seen"] == {"liement"}


def test_report_lists_repeated_term_notes():
    # a footnoted term's note is given once per book; the review report lists
    # a later page that repeats it (Masiello 1902 fioretto had 14 such notes on
    # 10 pages, sciabola 3, from retranslated pages, 2026-11-06). Accents and
    # case don't make a different note; "Latin in the original" is not a
    # term note and repeats freely.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    tr = ["a bind†1\n\n___FOOTNOTES___\n†1 Italian: legamento",
          "Latin†1\n\n___FOOTNOTES___\n†1 Latin in the original",
          "a glide†1, a bind†2\n\n___FOOTNOTES___\n†1 Italian: filo\n†2 Italian: Legamento",
          "Latin†1\n\n___FOOTNOTES___\n†1 Latin in the original",
          "no notes"]
    assert Q.repeated_notes(tr) == [(3, "2", "Italian", "Legamento", 1)], Q.repeated_notes(tr)
    assert Q.repeated_notes(["dérobement†1\n\n___FOOTNOTES___\n†1 French: dérobement",
                             "†1 French: derobement"]) == [(2, "1", "French", "derobement", 1)]


def test_title_page_and_open_reference_leave_sentence_open():
    # English-only PDF: a title page's imprint line never runs on (Kirchhoffer
    # pdf 12: the next page's picture waited behind its caption), and a last
    # line with an unclosed "(" does (Barbasetti pdf 92: "(see fig." / "47);",
    # Fig. 44 was drawn inside the reference), 2026-11-06
    sys.path.insert(0, str(_PIPELINE))
    import _render
    imprint = "Larousse Library\nParis. - 13-17, rue Montparnasse"
    assert _render.page_left_open(imprint) and not _render.page_left_open(imprint, centred=True)
    assert _render.page_left_open("the necessary opposition (see fig.")
    assert _render.page_left_open("(vedi fig.")
    assert not _render.page_left_open("the parry (fig. 30). Then the riposte.")
    assert not _render.page_left_open("Of the parries (see fig. 3).")
    assert _render.page_left_open("and the arm", runs_on=False)
    assert not _render.page_left_open("It ends here.", runs_on=False)


def test_leave_out_setting():
    # general rule 3 (2026-11-06): [pages.N] leave_out = true keeps a page's
    # library / digitiser text (bookplate, Google's notice) out of both PDFs;
    # translation.txt is untouched, so taking the setting out brings it back
    import tempfile
    sys.path.insert(0, str(_PIPELINE))
    import _overrides, _render
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/b.overrides.toml", "w").write('[pages.2]\nleave_out = true\n[pages.3]\nnote = "x"\n')
        ov = _overrides.load("b", d)
        assert _overrides.left_out_pages(ov) == [2]
        tr = ["title", "BOSTON PUBLIC LIBRARY", "text"]
        assert _render.apply_left_out(tr, "b", d) == ["title", _render.LEFT_OUT, "text"]
        assert tr[1] == "BOSTON PUBLIC LIBRARY"
        open(f"{d}/c.overrides.toml", "w").write('[pages.2]\nleave_out = 1\n')   # text is allowed since 2026-11-19
        try:
            _overrides.load("c", d)
            assert False, "a leave_out that is neither true/false nor text must be refused"
        except _overrides.OverridesError:
            pass


def test_caption_line_in_text_found_by_its_place():
    # general rule 2 (2026-11-06): a picture's printed caption the OCR also set
    # in the text («Schéma A.», Kirchhoffer pdf 52) is found where the scan's
    # text layer prints it -- inside the caption box under the picture -- and
    # matched to the English paragraph at the same place. A heading elsewhere
    # with the same words (Barbasetti «Parata di Seconda») is not a caption.
    import json, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz           # the real library: runs in the image
    except ImportError:
        return
    import _layout
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/intermediate")
        boxes = [["picture", 0.98, [0.2, 0.3, 0.7, 0.55]], ["caption", 0.82, [0.4, 0.57, 0.5, 0.59]],
                 ["section_header", 0.8, [0.35, 0.70, 0.6, 0.72]]]
        json.dump({"pages": {"0": {"boxes": boxes}}}, open(f"{d}/intermediate/layout.json", "w"))
        doc = fitz.open()
        pg = doc.new_page(width=400, height=1000)
        pg.insert_text((60, 100), "Une phrase qui continue la page.", fontsize=9)
        pg.insert_text((165, 583), "Schéma A.", fontsize=9)
        pg.insert_text((150, 713), "Parata di Seconda", fontsize=9)
        src = "Une phrase qui continue la page.\n\n![Schéma A.](x.png)\n\nSchéma A.\n\nParata di Seconda\n\nLa suite du texte."
        en = "A sentence that continues the page.\n\nDiagram A.\n\nParry of seconda\n\nThe rest of the text."
        assert _layout.caption_paras(en, src, pg, d, 0, [boxes[0][2]]) == {0: (1,)}
        # the paragraph counts differ: no match, nothing moved
        assert _layout.caption_paras(en + "\n\nMore.", src, pg, d, 0, [boxes[0][2]]) == {}
    # a two-line caption (Blengini pdf 56): the credit in the caption box, the
    # description under it inside the detector's larger caption box, its layer
    # garbled («{Posizione … N. i6)») -- both paragraphs are the caption
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/intermediate")
        boxes = [["picture", 0.95, [0.27, 0.25, 0.77, 0.83]], ["caption", 0.77, [0.42, 0.834, 0.64, 0.853]],
                 ["caption", 0.45, [0.217, 0.834, 0.867, 0.891]]]
        json.dump({"pages": {"0": {"boxes": boxes}}}, open(f"{d}/intermediate/layout.json", "w"))
        doc = fitz.open()
        pg = doc.new_page(width=400, height=1000)
        pg.insert_text((90, 150), "Questa parata serve altresi. (Vedi la presente fig. N. 16).", fontsize=9)
        pg.insert_text((170, 848), "Scuola C. A. Blengini", fontsize=9)
        pg.insert_text((90, 885), "{Posizione della Parata di Fianco destro N. i6).", fontsize=9)
        src = ("Questa parata serve altresi. (Vedi la presente fig. N. 16).\n\nScuola C. A. Blengini"
               "\n\n(Posizione della Parata di Fianco destro fig. N. 16).")
        en = ("This parry also serves. (See the present fig. N. 16).\n\nScuola C. A. Blengini"
              "\n\n(Position of the parry of the right flank fig. N. 16).")
        assert _layout.caption_paras(en, src, pg, d, 0, [boxes[0][2]]) == {0: (1, 2)}
        # no larger caption box: the credit alone
        json.dump({"pages": {"0": {"boxes": boxes[:2]}}}, open(f"{d}/intermediate/layout.json", "w"))
        _layout._LAY_CACHE.pop(d, None)
        assert _layout.caption_paras(en, src, pg, d, 0, [boxes[0][2]]) == {0: (1,)}
        # the description in a caption box of its own right under the credit (pdf 58)
        json.dump({"pages": {"0": {"boxes": boxes[:2] + [["caption", 0.66, [0.21, 0.859, 0.854, 0.889]]]}}},
                  open(f"{d}/intermediate/layout.json", "w"))
        _layout._LAY_CACHE.pop(d, None)
        assert _layout.caption_paras(en, src, pg, d, 0, [boxes[0][2]]) == {0: (1, 2)}
        # the next paragraph the rest of a sentence (a small letter): not the
        # caption's (Prévost-Jollivet pdf 218 «puts the adversary at his mercy»)
        low = lambda t: t.replace("(Posizione", "posizione").replace("(Position", "position")
        assert _layout.caption_paras(low(en), low(src), pg, d, 0, [boxes[0][2]]) == {0: (1,)}
        # both lines one paragraph in the OCR, the credit misread («Blengiui»)
        pg.add_redact_annot(fitz.Rect(0, 830, 400, 860)); pg.apply_redactions()
        pg.insert_text((170, 848), "Scuola C. A. Blengiui", fontsize=9)
        one = lambda t: t.replace("Blengini\n\n(", "Blengini\n(")
        assert _layout.caption_paras(one(en), one(src), pg, d, 0, [boxes[0][2]]) == {0: (1,)}

def test_note_paragraphs_set_in_note_type_join_the_note():
    # general rule 1 (2026-11-06): a book's note runs over more than one
    # paragraph, or on to the next page; the parts with no "(N)" of their own
    # stayed in the English as text (Masiello pdf 210: «Questa è fra le
    # guardie» mid-sentence; pdf 212: eight paragraphs under three lines).
    # The scan's smaller note type finds them. A section heading ends a note
    # (Florio pdf 199), the printer's signature is no note (Masiello 1902
    # sciabola pdf 13), and a page whose type sizes overlap is left alone
    # (Barbasetti's text layer).
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz           # the real library: runs in the image
    except ImportError:
        return
    import _note_continuations as N

    def page(rows):
        doc = fitz.open()
        pg = doc.new_page(width=400, height=800)
        for y, size, text in rows:
            pg.insert_text((40, y), text, fontsize=size)
        return pg
    body = [(100, 11, "La prima riga del testo della pagina"), (115, 11, "la seconda riga del testo stesso"),
            (130, 11, "la terza riga del testo che continua")]
    # a note's second paragraph, after its "(1)"
    pg = page(body + [(500, 7, "(1) Il centro di gravita dee giacere"), (510, 7, "tra le due ossa dette femori"),
                      (540, 7, "Questa fra le guardie la migliore")])
    src = ("La prima riga del testo della pagina la seconda riga del testo stesso la terza riga del testo che continua"
           "\n\n(1) Il centro di gravita dee giacere tra le due ossa dette femori.\n\nQuesta fra le guardie la migliore.")
    en = "The first line of the page's text, the second, the third\n\nThis is among the guards the best.\n\n___FOOTNOTES___\n(1) The center of gravity must lie between the femurs.\n"
    out = N.move_into_notes(en, src, pg)
    assert out and "(1) The center of gravity must lie between the femurs. This is among the guards the best." in out, out
    assert out.partition("___FOOTNOTES___")[0].strip() == "The first line of the page's text, the second, the third"
    # a heading after the note is the text again
    src_h = src + "\n\n§ 341. Differenza tra la lezione e l'assalto."
    en_h = en.replace("\n\n___FOOTNOTES___", "\n\n§ 341. Difference between the lesson and the bout.\n\n___FOOTNOTES___")
    pg_h = page(body + [(500, 7, "(1) Il centro di gravita dee giacere"), (510, 7, "tra le due ossa dette femori"),
                        (540, 7, "Questa fra le guardie la migliore"), (560, 7, "341 Differenza tra la lezione")])
    out = N.move_into_notes(en_h, src_h, pg_h)
    assert out and "§ 341. Difference" in out.partition("___FOOTNOTES___")[0], out
    # the printer's signature at the foot stays where it is
    src_s = src + "\n\nMASIELLO, La scherma di sciabola."
    en_s = en.replace("\n\n___FOOTNOTES___", "\n\nMASIELLO, Saber Fencing.\n\n___FOOTNOTES___")
    pg_s = page(body + [(500, 7, "(1) Il centro di gravita dee giacere"), (510, 7, "tra le due ossa dette femori"),
                        (540, 7, "Questa fra le guardie la migliore"), (580, 7, "MASIELLO La scherma di sciabola")])
    out = N.move_into_notes(en_s, src_s, pg_s)
    assert out and "MASIELLO, Saber Fencing." in out.partition("___FOOTNOTES___")[0], out
    # carried over from the last page, whose note breaks off mid-sentence
    pg_c = page(body + [(300, 7, "per la lunghezza di due piedi con due"), (310, 7, "battute comprendendo in ogni battuta")])
    src_c = ("La prima riga del testo della pagina la seconda riga del testo stesso la terza riga del testo che continua"
             "\n\nper la lunghezza di due piedi con due battute.")
    en_c = "The first line of the page's text, the second, the third\n\nfor the length of two feet, with two stamps."
    prev_open = "text\n\n___FOOTNOTES___\n(1) Parise establishes: B) the right foot brought forward on the line,\n"
    out = N.move_into_notes(en_c, src_c, pg_c, prev_open)
    assert out and "___FOOTNOTES___\n… for the length of two feet, with two stamps." in out, out
    assert N.move_into_notes(en_c, src_c, pg_c, prev_open.replace("line,", "line.")) is None   # it did not break off
    # overlapping sizes (text 8-10 pt, notes 6-8 pt): nothing moves
    pg_n = page([(100, 10, "La prima riga del testo della pagina"), (115, 8, "la seconda riga del testo stesso"),
                 (130, 10, "la terza riga del testo che continua"), (145, 9, "una riga ancora del testo"),
                 (300, 8, "per la lunghezza di due piedi con due"), (310, 7, "battute comprendendo in ogni battuta")])
    assert N.move_into_notes(en_c, src_c, pg_n, prev_open) is None



def test_marked_notes_move_out_of_the_text():
    # card gen-step2-note-labels (2026-12-30): a note marked «¹», «(*)», «*»
    # stayed in the English as text (Cordelois pdf 38, Marchionni 1847).
    sys.path.insert(0, str(_PIPELINE))
    import _note_continuations as N
    for s in ("¹ En escrime", "(*) Vedi", "* Sed nihil", "** Par", "*) Il"):
        assert N._MARKED.match(s), s
    # an italic word, an ornament, a catalogue entry, a "(1)" note (step 2's own)
    for s in ("*Threat.* — Attack", "* * * en ne bougeant", "*ABRIDGED HISTORY", "(1) Vedi"):
        assert not N._MARKED.match(s), s
    try:
        import pymupdf as fitz           # the real library: runs in the image
    except ImportError:
        return

    def page(rows):
        pg = fitz.open().new_page(width=400, height=800)
        for y, size, text in rows:
            pg.insert_text((40, y), text, fontsize=size)
        page.docs.append(pg.parent)
        return pg
    page.docs = []
    body = [(100, 11, "La premiere ligne du texte de la page"), (115, 11, "la seconde ligne du meme texte"),
            (130, 11, "la troisieme ligne qui continue")]
    note = [(500, 7, "1 En escrime on a la main tournee"), (510, 7, "en tierce lorsque les ongles"),
            (530, 7, "2 Voyez la position de la garde")]
    src = ("La premiere ligne du texte de la page la seconde ligne du meme texte la troisieme ligne qui continue"
           "\n\n¹ En escrime on a la main tournee en tierce lorsque les ongles.\n² Voyez la position de la garde.")
    en = ("The first line of the page's text¹, the second, the third²"
          "\n\n¹ In fencing the hand is turned in tierce when the nails.\n² See the position of the guard.")
    out = N.move_into_notes(en, src, page(body + note))
    assert out and out.partition(N.FN_HEADER)[0].strip() == "The first line of the page's text¹, the second, the third²"
    assert out.partition(N.FN_HEADER)[2].strip().split("\n") == [
        "¹ In fencing the hand is turned in tierce when the nails.", "² See the position of the guard."], out
    # a second run changes nothing
    assert N.move_into_notes(out, src, page(body + note)) is None
    # the same lines in the text's type (a catalogue's «* …»): text
    assert N.move_into_notes(en, src, page(body + [(y, 11, x) for y, _, x in note])) is None
    # no text layer (Marchionni 1847): the detector's footnote box decides
    assert N.move_into_notes(en, src, page([]), "", foot_box=True) == out
    assert N.move_into_notes(en, src, page([])) is None
    # ... but never with text after the note (the OCR's order is not the page's)
    assert N.move_into_notes(en + "\n\nMore text here.", src + "\n\nEncore du texte ici.", page([]),
                             "", foot_box=True) is None


def test_numbered_list_in_text_type_is_not_notes():
    # card gen-step2-note-labels: step 2 filed drill lines and hall rules
    # («1. … 2. …» at the foot, Danet pdf 177, Enrichetti pdf 128) as notes.
    sys.path.insert(0, str(_PIPELINE))
    import _note_continuations as N
    from _tx_notes import extract_source_footnotes
    t = "The text of the page.\n\n1. The first thing to do here.\n\n2. The second thing to do."
    assert "___FOOTNOTES___" in extract_source_footnotes(t, {})              # Prévost's notes
    assert extract_source_footnotes(t, {}, numbered_is_text=True) == t
    # a "(1)" note is a note whatever the type
    assert "___FOOTNOTES___" in extract_source_footnotes("Text.\n\n(1) A note.", {}, numbered_is_text=True)
    try:
        import pymupdf as fitz
    except ImportError:
        return
    docs = []

    def page(size, mark=""):
        d = fitz.open(); docs.append(d)
        pg = d.new_page(width=400, height=800)
        for y, s, x in [(100, 11, "La premiere ligne du texte" + mark), (115, 11, "la seconde ligne du texte"),
                        (130, 11, "la troisieme ligne du texte"), (145, 11, "la quatrieme ligne du texte"),
                        (500, size, "1. Je degage et tire quarte"), (515, size, "2. Je degage et tire tierce")]:
            pg.insert_text((40, y), x, fontsize=s)
        return pg
    src = ("La premiere ligne du texte la seconde ligne du texte la troisieme ligne du texte la quatrieme ligne"
           "\n\n1. Je degage et tire quarte.\n\n2. Je degage et tire tierce.")
    assert N.numbered_run_in_text_type(src, page(11)) is True
    assert N.numbered_run_in_text_type(src, page(8)) is False
    # the text refers to it, though its type is the text's (Prévost-Jollivet pdf 201)
    assert N.numbered_run_in_text_type(src, page(11, "¹")) is False
    assert N.numbered_run_in_text_type(src.replace("texte la seconde", "texte¹ la seconde"), page(11)) is False


def test_decided_caption_in_parentheses_is_the_label_line():
    """Barbasetti pdf 74: the book prints «(Fig. 30)» under the picture (with
    «(Fig. 31)» under the heading below it, a reference). The decided caption
    "(Fig. 30)" makes that line the picture's label, parentheses kept; the
    heading's «(Fig. 31)» stays in the text; with no such decision the
    pattern is the plain «Fig. N» one."""
    import _layout
    en = "high.\n\n(Fig. 30)\n\nParry of <i>Terza</i>\n(Fig. 31)\na) Starting\n\nFig. 29"
    pat = _layout.label_lines([{"kind": "inset", "caption": "(Fig. 30)", "decided": True, "caption_en": "(Fig. 30)"}])
    assert pat.findall(en) == ["(Fig. 30)", "Fig. 29"], pat.findall(en)
    assert "(Fig. 31)" in pat.sub("", en) and "(Fig. 30)" not in pat.sub("", en)
    assert _layout.label_lines([{"caption_en": "(Fig. 30)"}]).findall(en) == ["Fig. 29"]   # not decided
    assert _layout.label_lines([]).findall(en) == ["Fig. 29"]


def test_printed_label_keeps_its_parentheses():
    """A picture's printed label is drawn as the book prints it: «(Fig. 30)»
    under the Barbasetti pdf 74 picture keeps its parentheses (they were
    stripped); «Fig. 29» stays bare."""
    import _layout, _textlayer
    class R: width, height = 100.0, 100.0
    class Pg: rect = R()
    old_cb, old_pp = _layout.caption_box, _textlayer.page_pieces
    try:
        _layout.caption_box = lambda folder, i, box: (0.3, 0.5, 0.7, 0.55)
        for printed in ("(Fig. 30)", "Fig. 29", "(Fig. 12.)"):
            _textlayer.page_pieces = lambda page, p=printed: [(40.0, 52.0, p, 60.0)]
            assert _layout.printed_label("f", 0, (0.2, 0.1, 0.8, 0.5), Pg()) == printed
    finally:
        _layout.caption_box, _textlayer.page_pieces = old_cb, old_pp


def test_kept_term_in_a_heading_takes_the_case_of_the_books_heading():
    """Case as printed, line by line for short lines (2026-11-10). Barbasetti
    pdf 74: «Parata di Terza» was "Parry of <i>terza</i>" (the picture tag's
    «Terza» and the text's «terza» made the page-wide count ambiguous).
    Edom pdf 10: «& l’Épée» after an elision. Not: a term opening the book's
    heading (Masiello «§ 151. — Rimessa semplice.»), a term after a sentence
    start (Enrichetti «6. Id. fianconata»), a sentence paired with a heading
    (Edom scan 254)."""
    from _tx_case import source_case_kept_terms as K
    src = ("![Parata di Terza](Fig. 30)\n\nParata di Terza\n(Fig. 31)\na) Partendo dall’invito di seconda.\n"
           "Quando si vuole applicare la parata di terza dall’invito di seconda, questo dovrà essere basso.")
    en = ("Fig. 30\n\nParry of <i>terza</i>\n(Fig. 31)\na) Starting from the invitation of <i>seconda</i>.\n"
          "When one wants to apply the parry of <i>terza</i> from the invitation of <i>seconda</i>, this must be low.")
    out = K(en, src)
    assert "Parry of <i>Terza</i>\n" in out and "the parry of <i>terza</i> from" in out, out
    assert K("and the <i>épée</i>", "& l’Épée") == "and the <i>Épée</i>"
    assert K("§ 151. — Simple <i>rimessa</i>.", "§ 151. — Rimessa semplice.") == "§ 151. — Simple <i>rimessa</i>."
    assert K("6. Same. <i>Fianconata</i> and thrust in <i>terza</i>.", "6. Id. fianconata e botta in 3.a") == \
        "6. Same. <i>Fianconata</i> and thrust in <i>terza</i>."
    from _tx_case import _heading_case_kept_terms as H
    sent = "<i>Temps</i> and <i>arrêt</i> are generally confused and used interchangeably."
    assert H(sent, "Temps, Arrêt et Contre-Temps") == sent
    assert H("in <i>quarta</i> then <i>quarta</i>", "di Quarta poi di quarta") == "in <i>Quarta</i> then <i>quarta</i>"


def test_plain_words_and_title_case_lines_follow_the_print():
    """Case as printed for words the English shares with the book and for
    lines the book sets in Title Case (reviewer, 2026-11-10). Danet prints
    the guards «Quarte», «Prime» always capitalised; a plain word is only
    raised (English «Provençal» stays); not an elided «All'», a false
    friend («Come» = how), an ordinal «1st», a list letter «b)», an
    elision «d'Oro», the book's particles («Palais des Arts»)."""
    from _tx_case import source_case_kept_terms as K, _heading_title_case as T
    src = "Feinte de Quarte, tirez Prime.\nOn pare Quarte, & l'on riposte."
    assert K("Feint in quarte, thrust in prime.\nOne parries quarte, and ripostes.", src) == \
        "Feint in Quarte, thrust in Prime.\nOne parries Quarte, and ripostes."
    assert K("a Provençal gentleman", "un gentilhomme provençal") == "a Provençal gentleman"
    assert K("free in all his movements.", "All'entrare del Maestro nella Sala") == "free in all his movements."
    assert K("how have come out so many", "dirà: Come mai sono usciti") == "how have come out so many"
    # Title Case lines (Barbasetti «Quarta di Cambiamento», Danet «Reprise sur le Dégagement.»)
    src_t = "Quarta di Cambiamento\nTesto della pagina che continua qui con molte parole e altre ancora."
    assert T("Change of <i>quarta</i>\nThe page's text going on here with many words and more besides.", src_t) \
        .startswith("Change of <i>Quarta</i>\n")
    assert T("<i>Reprise</i> on the disengagement.", "Reprise sur le Dégagement.") == "<i>Reprise</i> on the Disengagement."
    assert T("Library of the Palais des Arts", "Biblioth. du Palais des Arts") == "Library of the Palais des Arts"
    assert T("1st position or guard, b) the rest", "1a Posizione o Guardia, b) Il Resto") == "1st Position or Guard, b) the Rest"
    assert T("La Lupa d'Oro", "La Lupa d'Oro") == "La Lupa d'Oro"
    assert T("Fatigue him. Irritate him.", "Fatiguez-le. Énervez-le.") == "Fatigue him. Irritate him."


def test_repoint_fixes_follows_later_changes_only():
    """pipeline/repoint_fixes.py: a fix a later fix rewrote, or a case rule
    raised a letter in, gets its replace set to the page's wording; one whose
    result is gone (a retranslation) is left alone and counted unresolved."""
    import os, tempfile, importlib, shutil
    import _pageio
    rp = importlib.import_module("repoint_fixes")
    d = tempfile.mkdtemp()
    try:
        os.makedirs(f"{d}/books"); os.makedirs(f"{d}/processed/x_translated/intermediate")
        toml = ('[[fix]]\nscan = 1\nfind = "Paris, are only"\nreplace = "Paris, are but"\n'
                '[[fix]]\nscan = 1\nfind = "are but"\nreplace = "are nothing but"\n'
                '[[fix]]\nscan = 1\nfind = "high parry of prime"\nreplace = "parry of high prime"\n'
                '[[fix]]\nscan = 1\nfind = "old words"\nreplace = "new words"\n')
        open(f"{d}/books/x.overrides.toml", "w").write(toml)
        page = "In Paris, are nothing but works. The parry of high Prime. Other words."
        open(f"{d}/processed/x_translated/intermediate/translation.txt", "w").write(_pageio.join_pages([page]))
        rp.BOOKS, rp.PROCESSED = f"{d}/books", f"{d}/processed"
        assert rp.repoint("x", write=True) == (2, 1)
        out = open(f"{d}/books/x.overrides.toml").read()
        assert 'replace = "Paris, are nothing but"' in out and 'replace = "parry of high Prime"' in out
        assert 'replace = "new words"' in out                     # unresolved: untouched
        assert os.path.exists(f"{d}/processed/x_translated/intermediate/overrides.before-repoint.toml")
    finally:
        shutil.rmtree(d)


def test_prompt_keeps_institution_names():
    """User, 2026-11-10: names of societies, schools, clubs, academies and
    journals stay in the book's language (Cloutier "French Fencing" for the
    society «L'Escrime française», Joseph-Renaud "French Fencing School")."""
    p = open(str(_PIPELINE / "translation_prompt.txt"), encoding="utf-8").read()
    assert "society, school, club, academy or journal stays in the book's language" in p
    assert "the Accademia Nazionale in Naples" in p


def test_pictures_file_adds_a_picture_the_detector_missed():
    """books/<stem>.pictures "add: <scan> x0,y0,x1,y1": a picture the layout
    detector never boxed (Masiello pdf 164, a faint line drawing) is drawn
    like a detected one; other pages are untouched."""
    import os, tempfile, shutil
    import _layout
    d = tempfile.mkdtemp()
    try:
        f = f"{d}/zz_1900_test_translated"
        os.makedirs(f"{f}/intermediate")
        open(f"{f}/zz_1900_test.pictures", "w").write("drop: 5\nadd: 163 0.07,0.28,0.88,0.35  # the lever\n")
        assert _layout.added_pictures(f) == {162: [(0.07, 0.28, 0.88, 0.35)]}
        assert _layout.pictures(f, 162) == [(0.07, 0.28, 0.88, 0.35)]
        assert _layout.pictures(f, 161) == []
        assert _layout.picture_rules(f) == (False, {(4, 0)})
        # "drop: 5" is the whole page: left out even when the OCR recorded a plate
        # on it (the plate behind showing through a blank leaf: Robaglia pdf 81-99);
        # "drop: 5.1" is one picture of it, and leaves the page's plate alone
        assert _layout.page_dropped({(4, 0)}, 4) and not _layout.page_dropped({(4, 0)}, 5)
        assert not _layout.page_dropped({(4, 1)}, 4)
        # a hand box replaces the detector's box it mostly covers (Gomard pdf 347)
        import json as _json
        _json.dump({"pages": {"7": {"boxes": [["picture", 0.9, [0.12, 0.05, 0.82, 0.99]]]}}},
                   open(f"{f}/intermediate/layout.json", "w"))
        open(f"{f}/zz_1900_test.pictures", "a").write("add: 8 0.165,0.05,0.75,0.99\n")
        _layout._LAY_CACHE.pop(f, None)
        assert _layout.pictures(f, 7, 0.6) == [(0.165, 0.05, 0.75, 0.99)]
    finally:
        shutil.rmtree(d)


def test_table_rows_rebuilt_from_the_scan():
    """pipeline/table_from_scan.py (Masiello 1887's synoptic tables): rows
    from the text layer between the printed column rules, a new item at the
    cell's left edge, an indented line going on with the item above, a speck
    dropped, a lone "0" read as «o»; a page that can't give the row count
    asked for is left alone."""
    try:
        import pymupdf as fitz, numpy  # noqa: F401
    except ImportError:
        return                                   # the image has them; the host may not
    if not callable(getattr(fitz, "open", None)):
        return
    import table_from_scan as TS
    doc = fitz.open()
    pg = doc.new_page(width=400, height=300)
    for x in (150, 270):
        pg.draw_line((x, 40), (x, 260), width=1.2)
    pg.draw_line((20, 40), (380, 40), width=1.2)
    pg.draw_line((20, 62), (380, 62), width=1.2)
    for x, y, t in [(25, 55, "Risposte"), (160, 55, "Primo"), (280, 55, "Secondo"),
                    (25, 90, "filo, cavazione al petto"), (35, 100, "sopra"), (25, 110, "botta dritta"),
                    (160, 90, "arresto al fianco"), (280, 90, "passata sotto 0 controazione"),
                    (25, 160, "filo, o cavazione"), (160, 160, "inquartata ."), (280, 160, "inquartata")]:
        pg.insert_text((x, y), t, fontsize=8)
    head = "<table><tr><th>R</th><th>P</th><th>S</th></tr><tr><td>x</td><td>y</td><td>z</td></tr></table>"
    rows, why = TS.rebuild(pg, head, 2)
    assert rows, why
    rows = [[TS.tidy(c, {}) for c in r] for r in rows]
    assert rows[0] == ["filo, cavazione al petto sopra<br>botta dritta", "arresto al fianco",
                       "passata sotto o controazione"], rows[0]
    assert rows[1] == ["filo, o cavazione", "inquartata", "inquartata"], rows[1]
    assert TS.rebuild(pg, head, 5)[0] == []      # no spacing gives 5 rows: left alone
    # specks the digitiser's layer reads as text (Masiello pdf 414)
    assert TS.tidy("botta dritta, filo, -fianconata di quarta<br>i botta dritta, filo", {}) == \
        "botta dritta, filo, fianconata di quarta<br>botta dritta, filo"


def test_table_from_scan_retries_askew_rules_and_missed_dashes():
    """table_from_scan, tried again only when a page fails (2026-11-14,
    Masiello pdf 382, 390, 420): column rules that drift a few pixels over
    the table (an askew scan) are still found, slice by slice; a cell the
    text layer left empty where the book prints «—» takes the dash; a cell
    with words or nothing in it is not a dash."""
    try:
        import pymupdf as fitz, numpy as np
    except ImportError:
        return                                   # the image has them; the host may not
    if not callable(getattr(fitz, "open", None)):
        return
    import table_from_scan as TS
    g = np.full((400, 300), 220, dtype=np.uint8)
    for y in range(400):                         # two rules, each drifting 9 px
        for x0 in (100, 200):
            g[y, x0 + y * 9 // 400] = 40
    g[::7, 20:90] = 120                          # text-like stripes in the first column
    assert len(TS.column_rules(g, 0, 400)) < 2   # no single pixel column dark long enough
    assert [abs(a - b) <= 6 for a, b in zip(TS.column_rules_tilted(g, 0, 400), (104, 204))] == [True, True]
    cell = np.full((40, 120), 220, dtype=np.uint8)
    cell[20:22, 50:72] = 30                      # a printed dash
    assert TS.is_dash(cell, 0, 0, 120, 40, 12.5)
    words = cell.copy()
    words[12:24, 10:100] = 30                    # a word, not a dash
    assert not TS.is_dash(words, 0, 0, 120, 40, 12.5)
    assert not TS.is_dash(np.full((40, 120), 220, dtype=np.uint8), 0, 0, 120, 40, 12.5)
    # a whole page: the second row's last cell holds only a drawn dash
    doc = fitz.open()
    pg = doc.new_page(width=400, height=300)
    for x in (150, 270):
        pg.draw_line((x, 40), (x, 260), width=1.2)
    pg.draw_line((20, 40), (380, 40), width=1.2)
    pg.draw_line((20, 62), (380, 62), width=1.2)
    for x, y, t in [(25, 55, "Risposte"), (160, 55, "Primo"), (280, 55, "Secondo"),
                    (25, 90, "filo, cavazione al petto"), (160, 90, "arresto al fianco"), (280, 90, "inquartata"),
                    (25, 160, "filo, o cavazione"), (160, 160, "inquartata")]:
        pg.insert_text((x, y), t, fontsize=8)
    pg.draw_line((285, 157), (297, 157), width=0.8)   # inside the column the words span
    head = "<table><tr><th>R</th><th>P</th><th>S</th></tr><tr><td>x</td><td>y</td><td>z</td></tr></table>"
    rows, why = TS.rebuild(pg, head, 2)
    assert rows, why
    assert rows[1][2] == "—", rows[1]
    assert rows[0] == ["filo, cavazione al petto", "arresto al fianco", "inquartata"], rows[0]


def test_book_text_size_ladder_and_setting():
    """[book] text_size (2026-11-14): the side-by-side body size for a book,
    every page trying it first and a point less at a time to 7 -- a book
    left unset keeps 9, 8, 7 exactly; the setting is a number from 9 to 13
    in half points."""
    import _render, _overrides, tempfile, os, shutil
    assert _render.size_ladder(9) == (9, 8, 7)
    assert _render.size_ladder(12) == (12, 11, 10, 9, 8, 7)
    assert _render.size_ladder(10.5) == (10.5, 10, 9, 8, 7)
    d = tempfile.mkdtemp()
    try:
        for val, ok in (("12", True), ("10.5", True), ("8", False), ("14", False), ("10.3", False),
                        ('"12"', False), ("true", False)):
            open(os.path.join(d, "x_1900_t.overrides.toml"), "w").write(f"[book]\ntext_size = {val}\n")
            try:
                got = _overrides.load("x_1900_t", d)["book"].get("text_size")
                assert ok and got == float(val), (val, got)
            except _overrides.OverridesError:
                assert not ok, val
        os.environ.pop("FMT_TEXT_SIZE", None)
        open(os.path.join(d, "x_1900_t.overrides.toml"), "w").write("[book]\ntext_size = 11\n")
        assert _render.book_text_size("x_1900_t", d) == 11
        os.remove(os.path.join(d, "x_1900_t.overrides.toml"))
        assert _render.book_text_size("x_1900_t", d) == 9
    finally:
        shutil.rmtree(d)


def test_word_list_in_printed_columns():
    """[pages.N] columns (2026-11-14, Gomard pdf 113-114): the page's closing
    list of terms as an n-column table without rules -- the printed rows
    where the OCR kept them (entries 2+ spaces apart), else the entries one
    column after the other; the prose above stays as it is."""
    import _columns, _overrides, tempfile, os, shutil
    prose = "See the general table for the following technical terms, whose explanation is found in the course of the work."
    rows = prose + "\n\nAbsence of blade.    Contraction.    Cut-over.\n<i>Appel</i>.      Counter.      <i>Croisé</i>.\nChange of <i>épée</i>.   Simple thrust."
    out = _columns.word_list(rows, 3)
    assert out.startswith(prose) and 'data-plain="1"' in out
    assert "<tr><td>Absence of blade.</td><td>Contraction.</td><td>Cut-over.</td></tr>" in out
    assert "<td>Simple thrust.</td><td>&nbsp;</td></tr>" in out
    one = "\n".join(f"Term {k}." for k in range(1, 8))          # 7 entries: columns of 3, 3, 1
    out = _columns.word_list(one, 3)
    assert out.startswith("\x00TABLE") and "<tr><td>Term 1.</td><td>Term 4.</td><td>Term 7.</td></tr>" in out
    assert "<tr><td>Term 3.</td><td>Term 6.</td><td>&nbsp;</td></tr>" in out
    assert _columns.word_list(prose + "\n\nOne.\nTwo.", 3) == prose + "\n\nOne.\nTwo."     # too few: as it is
    assert _columns.word_list("A.  B.  C.  D.\nE.\nF.", 3) == "A.  B.  C.  D.\nE.\nF."     # 4 in a row
    d = tempfile.mkdtemp()
    try:
        for val, ok in (("3", True), ("2", True), ("5", False), ("true", False), ('"3"', False)):
            open(os.path.join(d, "x_1900_t.overrides.toml"), "w").write(f"[pages.12]\ncolumns = {val}\n")
            try:
                got = _overrides.list_columns(_overrides.load("x_1900_t", d))
                assert ok and got == {12: int(val)}, (val, got)
            except _overrides.OverridesError:
                assert not ok, val
    finally:
        shutil.rmtree(d)


def test_table_heading_row_in_small_capitals_not_a_body_row():
    """table_from_scan.heading_band: the headings set in small capitals come
    through the text layer in lower case and misread («Risposte che tossono
    eseguirsi dalla tarata finale», Masiello pdf 392, 662) -- they are the
    header, not the table's first row; a real row is not."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return                                   # the image has it; the host may not
    import table_from_scan as TS
    head = ['<tr><th rowspan="2">RISPOSTE CHE POSSONO ESEGUIRSI DALLA PARATA FINALE</th>'
            '<th colspan="2">USCITE IN TEMPO</th></tr>', "<tr><th>AL PRIMO TEMPO</th><th>AL SECONDO TEMPO</th></tr>"]
    assert TS.heading_band("Risposte che tossono eseguirsi dalla tarata finale Uscite AL PRIMO TEMPO in temto".split(), head)
    assert not TS.heading_band("filo, cavazione al petto sopra, o trasporto in quarta cavazione al fianco inquartata (1)".split(), head)
    # pdf 662: the first heading left empty by the OCR, the others still match
    head2 = ['<tr><th rowspan="2"> </th><th colspan="2">USCITA IN TEMPO</th>'
             "<th>CONTROTEMPO SULL' USCITA AL PRIMO TEMPO</th></tr>",
             "<tr><th>AL PRIMO TEMPO</th><th>AL SECONDO TEMPO</th><th></th></tr>"]
    assert TS.heading_band("Risposte che possono eseguirsi dalla parata finale al primo tempo secondo tempo "
                           "sull' uscita al primo tempo".split(), head2)
    assert not TS.heading_band("cavazione, sciabolata alla testa, al petto, al braccio arresto in dentro "
                               "braccio in fuori braccio in dentro".split(), head2)


def test_table_cell_line_breaks_kept_for_translation():
    """_translate._cell_lines: a cell's printed line breaks go to the model as
    " <br> " (Masiello's riposte lists «filo, o cavazione al fianco<br>botta
    dritta, ...» ran together in English, every book's tables, 2026-11-10);
    tags inside a line are dropped as before."""
    import _translate as T
    assert T._cell_lines("filo, o cavazione al fianco<br>botta dritta, <i>filo</i>") == \
        "filo, o cavazione al fianco <br> botta dritta, filo"
    assert T._cell_lines("La prime<br/>ou<BR>la septime") == "La prime <br> ou <br> la septime"
    assert T._cell_lines("inquartata (1)") == T._cell_text("inquartata (1)")
    assert T._cell_lines("<br>seconda<br> ") == "seconda"


def test_table_cells_same_text_same_english_across_pages():
    """_translate.harmonize_table_cells: the same printed cell reads the same
    on every page, like the running heads (Masiello 1887: «PARATE CHE
    INGANNA» came back "PARRIES THAT HE / IT DECEIVES" page by page,
    2026-11-10). A [[table_fix]]'s English wins over the most common one;
    the case as printed and a different text are left alone."""
    import _translate as T
    tb = lambda h, d: f"<table><tr><th>{h}</th></tr><tr><td>{d}</td></tr></table>"
    t = {"0": {"src": [tb("PARATE CHE INGANNA", "braccio sopra")], "en": [tb("PARRIES THAT IT DECEIVES", "arm above")]},
         "1": {"src": [tb("PARATE CHE INGANNA", "braccio sopra")], "en": [tb("PARRIES THAT IT DECEIVES", "Arm above")]},
         "2": {"src": [tb("PARATE CHE INGANNA", "Braccio sopra")], "en": [tb("PARRIES THAT HE DECEIVES", "Arm above")]},
         "3": {"src": [tb("L' ATTACCANTE", "id.")], "en": [tb("THE ATTACKER", "id.")]},
         "4": {"src": [tb("L’ATTACCANTE", "id.")], "en": [tb("THE ATTACKING FENCER", "id.")]},
         "5": {"src": [tb("L'ATTACCANTE", "1. o 2.")], "en": [tb("THE ATTACKER", "1. or 2.")]},
         "6": {"src": [tb("x", "y")], "en": [None]}}
    fixes = [{"scan": 3, "find": "IT", "replace": "PARRIES THAT HE DECEIVES"}]
    assert T.harmonize_table_cells(t, fixes) == 4
    heads = [t[k]["en"][0] for k in "012"]
    assert all("PARRIES THAT HE DECEIVES" in h for h in heads)          # the fixed wording, 1 page of 3
    assert "<td>arm above</td>" in t["1"]["en"][0] and "<td>Arm above</td>" in t["2"]["en"][0]
    assert "THE ATTACKER</th>" in t["4"]["en"][0]                        # apostrophe spacing ignored
    assert t["6"]["en"] == [None]
    assert T.harmonize_table_cells(t, fixes) == 0
    # a fix written with the cell's tags still counts as the decision
    t = {"0": {"src": [tb("DA CUI PARTE", "x")], "en": [tb("FROM WHICH IT STARTS", "x")]},
         "1": {"src": [tb("DA CUI PARTE", "x")], "en": [tb("FROM WHICH IT STARTS", "x")]},
         "2": {"src": [tb("DA CUI PARTE", "x")], "en": [tb("FROM WHICH IT DEPARTS", "x")]}}
    T.harmonize_table_cells(t, [{"scan": 3, "find": "?", "replace": "<th>FROM WHICH IT DEPARTS</th>"}])
    assert all("<th>FROM WHICH IT DEPARTS</th>" in t[k]["en"][0] for k in "012")


def test_page_setting_picture_after():
    """[pages.N] picture_after = "<words>": the page's picture goes after the
    paragraph holding those words (Prévost-Jollivet pdf 53, 290: printed
    inside a paragraph, no caption line in the text to mark the place)."""
    import os, tempfile, shutil
    import _overrides
    d = tempfile.mkdtemp()
    try:
        open(f"{d}/zz.overrides.toml", "w").write('[pages.52]\npicture_after = "The first numerical name"\n')
        ov = _overrides.load("zz", d)
        assert _overrides.picture_places(ov) == {52: "The first numerical name"}
    finally:
        shutil.rmtree(d)


def test_ocr_fix_corrects_the_source_before_parsing():
    """[[ocr_fix]]: a known OCR misreading is corrected in the page's OCR
    reply before it is parsed (Bruno: «inden-tro» split at a line end, read
    as «indietro», 11 table pages, 2026-11-10); raw_ocr.txt is never changed,
    a find no longer in its page is reported, a page already right is not."""
    import os, tempfile, shutil
    import _overrides
    d = tempfile.mkdtemp()
    try:
        open(f"{d}/zz.overrides.toml", "w").write(
            '[[ocr_fix]]\nscan = 2\nfind = "Al braccio indietro."\nreplace = "Al braccio indentro."\n'
            '[[ocr_fix]]\nscan = 3\nfind = "al petto indietro"\nreplace = "al petto indentro"\n'
            '[[ocr_fix]]\nscan = 1\nfind = "zzz"\nreplace = "yyy"\n')
        ov = _overrides.load("zz", d)
        pages = ["BODY_TEXT:\nnothing here", "<td>Al braccio indietro.</td><td>Al braccio indietro.</td>",
                 "<td>al petto indentro</td>"]
        applied, missing = _overrides.apply_ocr_fixes(pages, ov)
        assert pages[1] == "<td>Al braccio indentro.</td><td>Al braccio indentro.</td>"
        assert applied == 1 and missing == [1]          # scan 3 already reads the correction
        open(f"{d}/zz.overrides.toml", "w").write('[[ocr_fix]]\nscan = 2\nfind = "x"\n')
        try:
            _overrides.load("zz", d)
            assert False, "an ocr_fix without replace must not load"
        except _overrides.OverridesError:
            pass
    finally:
        shutil.rmtree(d)


def test_page_fingerprint_ignores_table_text():
    """The page fingerprint covers what the page translation reads: a table is
    its [[TABLE]] marker, so a corrected table cell does not mark the page's
    running text for retranslation; a change in the running text still does.
    A stored record of the old kind moves to the new one only for pages it
    still matches (2026-11-10)."""
    import os, json, tempfile, shutil
    import _translate as T
    page = "PAGE_NUMBER: 3\nHEADER: none\nBODY_TEXT:\nDalla guardia di terza.\n<table><tr><td>Al braccio indietro.</td></tr></table>"
    fixed = page.replace("indietro", "indentro")
    assert T.page_fingerprint(page) == T.page_fingerprint(fixed)
    assert T._fingerprint_v1(page) != T._fingerprint_v1(fixed)
    assert T.page_fingerprint(page) != T.page_fingerprint(page.replace("terza", "quarta"))
    assert T.fingerprint_matches(T._fingerprint_v1(fixed), fixed)
    assert T.fingerprint_matches(T.page_fingerprint(page), fixed)
    d = tempfile.mkdtemp()
    try:
        os.makedirs(f"{d}/intermediate")
        other = page.replace("terza", "quarta")
        rec = {"version": 1, "pages": [T._fingerprint_v1(page), T._fingerprint_v1(page)],
               "models": ["m", "m"], "stamps": [None, None]}
        json.dump(rec, open(f"{d}/intermediate/translated_from.json", "w"))
        got = T.load_fingerprints(d, [page, other])     # page 2 changed since it was translated
        assert got[0] == T.page_fingerprint(page)
        assert got[1] == T._fingerprint_v1(page) and got[1] != T.page_fingerprint(other)
        assert json.load(open(f"{d}/intermediate/translated_from.json"))["version"] == 2
    finally:
        shutil.rmtree(d)


def test_table_pass_sends_only_changed_cells():
    """translate_tables: a page whose tables changed keeps the book's English
    for every cell whose source text is unchanged (fixes included) and sends
    only the changed cells to the model (2026-11-10: a corrected cell must
    not reword the rest of the page)."""
    import os, json, tempfile, shutil
    import _translate as T, _pageio
    tb = lambda a, b: f"<table><tr><th>PARATA FINALE</th></tr><tr><td>{a}</td></tr><tr><td>{b}</td></tr></table>"
    d = tempfile.mkdtemp()
    sent, keep = [], T.translate_with_llama
    try:
        os.makedirs(f"{d}/intermediate")
        old, new = tb("Al braccio indietro.", "Al braccio infuori."), tb("Al braccio indentro.", "Al braccio infuori.")
        open(f"{d}/intermediate/extracted.txt", "w").write(_pageio.join_pages([f"BODY_TEXT:\n{new}"]))
        json.dump({"0": {"src": [old], "en": [tb("To the arm back.", "To the arm outside (fixed).").replace(
            "PARATA FINALE", "FINAL PARRY")], "br": True}}, open(f"{d}/intermediate/tables.json", "w"))

        def fake(prompt, *a, **k):
            sent.append(prompt)
            return "1. To the arm on the inside."
        T.translate_with_llama = fake
        assert T.translate_tables(d) == 1
        en = json.load(open(f"{d}/intermediate/tables.json"))["0"]["en"][0]
        assert len(sent) == 1 and "1. Al braccio indentro." in sent[0] and "infuori" not in sent[0].split("Text to translate:")[-1]
        assert "<td>To the arm on the inside.</td>" in en and "To the arm outside (fixed)." in en and "FINAL PARRY" in en
    finally:
        T.translate_with_llama = keep
        shutil.rmtree(d)

def test_a_books_kept_term_is_not_translated_back():
    """Joseph-Renaud's [terms] keep «barré» ("<i>barré</i>"); the footnoted-terms
    list says barré → bar, and the code turned the model's <i>barré</i> back
    into "bar" with a note (16 hand fixes). The book's term wins; other books
    and other terms are as before."""
    import _tx_terms as X
    line = "Against the <i>barré</i> of seconde; the <i>barrés</i> and a liement."
    try:
        X.set_book_terms({"barré": "<i>barré</i>", "fausse attaque": "false attack",
                          "flèche": "<i>flèche</i> -- the kept term, not arrow"})
        got = X.enforce_footnoted_terms(line, set(), lang="French")
        assert "<i>barré</i> of seconde" in got and "<i>barrés</i>" in got and "bar<fn>" not in got
        assert "bind<fn>French: liement</fn>" in got                      # the list's other terms still apply
        assert X._BOOK_KEPT == {"barré", "flèche"}                        # "false attack" is a translation, not a kept word
        X.set_book_terms({})
        back = X.enforce_footnoted_terms(line, set(), lang="French")
        assert "the bar of seconde" in back and "the bars<fn>French: barré</fn>" in back
    finally:
        X.set_book_terms({})


def test_a_page_kept_from_a_cut_off_reply_is_recorded():
    """A reply that ran out of room on every try is kept with a banner; the
    page is also recorded in cut_off.json, which outlives the banner
    (Prévost-Jollivet pdf 237, 2026-11-09). A later complete translation, or
    a page that fails for another reason, is not recorded."""
    import json, os, shutil, tempfile
    import _translate as T
    page = "PAGE_NUMBER: 12\nHEADER: none\nBODY_TEXT:\n" + " ".join(["Le tireur attaque et son adversaire pare."] * 12)
    full = " ".join(["The fencer attacks and his opponent parries."] * 12)
    keep, keep_cut = T.translate_with_llama, T.LAST_CUT
    d = tempfile.mkdtemp()
    os.makedirs(f"{d}/intermediate")
    st = lambda: {"fn_seen": set(), "footnoted_seen": set(), "fn_state": {}}

    def model(text, cut):
        def fake(prompt, *a, **k):
            T.LAST_CUT = cut
            return text
        return fake
    try:
        s = st()
        T.translate_with_llama = model(full[:200], True)
        out = T.translate_page(page, 12, 20, s)
        assert out.startswith("[low-confidence translation") and s["page_cut"] is True
        T.record_cut_off(d, 12, s["page_cut"])
        assert list(json.load(open(f"{d}/intermediate/cut_off.json"))) == ["12"]
        s = st()
        T.translate_with_llama = model(full, False)
        out = T.translate_page(page, 12, 20, s)
        assert not out.startswith("[") and s["page_cut"] is False
        T.record_cut_off(d, 12, s["page_cut"])
        assert json.load(open(f"{d}/intermediate/cut_off.json")) == {}
        s = st()
        s["page_cut"] = True                                              # left over from the page before
        assert T.translate_page("", 13, 20, s) == "" and s["page_cut"] is False
    finally:
        T.translate_with_llama, T.LAST_CUT = keep, keep_cut
        shutil.rmtree(d)


def test_a_page_too_long_for_the_whole_prompt_gets_the_page_prompt():
    """The French prompt + a page over ~250 words no longer fits the 8,192
    window (2026-11-11: 34 of 68 French test pages cut off). A page that
    fits gets the whole prompt, word for word as before; one that does not
    gets the page prompt (its own term entries, after the examples); and a
    reply cut off under the whole prompt is retried with the page prompt.
    (2026-12-25: the short page went from 12 sentences to 5 when the French
    prompt grew past the point where ~610 characters still fit.)"""
    # (2026-12-28: step 2 sends the targeted prompt by default; this is the
    # TRANSLATION_PROMPT=whole path. The whole French prompt no longer fits
    # any page, so three layout blocks are taken out to test the rule.)
    import _translate as T
    import _prompt_blocks as PB
    keep = (T.translate_with_llama, T.LAST_CUT, T.PROMPT_TEMPLATE, T.BOOK_LANG, T.TARGETED_PROMPT)
    T.BOOK_LANG, T.TARGETED_PROMPT = "French", False
    whole = T.prompt_for_language("French")
    for b in PB.load():
        if b["id"] in ("glossary-list", "fr-example-caps-headings", "layout-drills"):
            a, z = PB.span(whole, b)
            whole = whole[:a] + whole[z:]
    T.PROMPT_TEMPLATE = whole + "\n\nBOOK-SPECIFIC TERMS -- for this book these override the lists above:\n   - flèche → <i>flèche</i>"
    sent = []
    st = lambda: {"fn_seen": set(), "footnoted_seen": set(), "fn_state": {}}
    sentence = "Le tireur fait un battement et son adversaire pare."
    page = lambda n: "PAGE_NUMBER: 12\nHEADER: none\nBODY_TEXT:\n" + " ".join([sentence] * n)
    english = lambda n: " ".join(["The fencer makes a beat and his opponent parries."] * n)

    def model(n, cut_first=False):
        def fake(prompt, *a, **k):
            sent.append(prompt)
            T.LAST_CUT = cut_first and len(sent) == 1
            return english(n)
        return fake
    try:
        assert T.prompt_fits(T.PROMPT_TEMPLATE, " ".join([sentence] * 5)) and not T.prompt_fits(T.PROMPT_TEMPLATE, " ".join([sentence] * 60))
        T.translate_with_llama = model(5)                      # a short page: the whole prompt
        assert not T.translate_page(page(5), 12, 20, st()).startswith("[")
        assert sent[0].startswith(T.PROMPT_TEMPLATE) and "TERMS ON THIS PAGE" not in sent[0]
        del sent[:]
        T.translate_with_llama = model(60)                     # a long page: the page prompt
        assert not T.translate_page(page(60), 12, 20, st()).startswith("[")
        p = sent[0]
        assert "TERMS ON THIS PAGE" in p and "battement → beat" in p and "soie (of a blade)" not in p
        assert "KEEP in the original language" in p and "flèche → <i>flèche</i>" in p      # rule 2 and the book's terms stay
        assert len(p) < len(T.PROMPT_TEMPLATE) + len(page(60)) - 8000
        del sent[:]
        T.translate_with_llama = model(5, cut_first=True)     # the estimate was wrong: cut, then the page prompt
        s = st()
        assert not T.translate_page(page(5), 12, 20, s).startswith("[") and s["page_cut"] is False
        assert len(sent) == 2 and "TERMS ON THIS PAGE" not in sent[0] and "TERMS ON THIS PAGE" in sent[1]
    finally:
        T.translate_with_llama, T.LAST_CUT, T.PROMPT_TEMPLATE, T.BOOK_LANG, T.TARGETED_PROMPT = keep


def test_a_checked_term_rule_is_asked_again_once():
    """A table entry set to check = "retry" (colpo: never "blow"): the reply
    that breaks it is asked once more with the rule named. If the retry
    mends it, the retry is the page; if not -- or if the retries fail other
    checks -- the first try's wording stays, without a low-confidence
    banner, and the page is recorded for the review report."""
    import json, os, shutil, tempfile
    import _translate as T
    keep = (T.translate_with_llama, T.LAST_CUT, T.PROMPT_TEMPLATE, T.BOOK_LANG, dict(T.BOOK_TERMS))
    T.BOOK_LANG, T.BOOK_TERMS = "Italian", {}
    T.PROMPT_TEMPLATE = T.prompt_for_language("Italian")
    page = "PAGE_NUMBER: 12\nHEADER: none\nBODY_TEXT:\n" + " ".join(
        ["Il colpo deve giungere al bersaglio prima che l'avversario abbia compiuto la sua azione."] * 6)
    bad = " ".join(["The blow must reach the target before the opponent has completed his action."] * 6)
    good = bad.replace("blow", "hit")
    sent = []
    st = lambda: {"fn_seen": set(), "footnoted_seen": set(), "fn_state": {}}

    def model(*replies):
        def fake(prompt, *a, **k):
            sent.append(prompt)
            T.LAST_CUT = False
            return replies[min(len(sent), len(replies)) - 1]
        return fake
    try:
        T.translate_with_llama = model(bad, good)              # the retry mends it
        s = st()
        out = T.translate_page(page, 12, 20, s)
        assert "hit" in out and "blow" not in out and s["term_left"] == [] and len(sent) == 2
        assert 'do not write "blow" for it' in sent[1] and "«colpo»" in sent[1] and "NEVER \"blow\"" in sent[1]
        del sent[:]
        T.translate_with_llama = model(bad, bad.replace("must", "has to"))     # the retry does no better
        s = st()
        out = T.translate_page(page, 12, 20, s)
        assert "blow must" in out and not out.startswith("[") and len(sent) == 2
        assert s["term_left"] == ['«colpo» written "blow"']
        del sent[:]
        T.translate_with_llama = model(bad, "Blow.", "Blow.")                  # the retries fail other checks
        s = st()
        out = T.translate_page(page, 12, 20, s)
        assert "blow must" in out and not out.startswith("[") and len(sent) == 3 and s["term_left"]
        del sent[:]
        T.BOOK_TERMS = {"colpo": "blow -- this author's own word"}             # the book decides otherwise
        T.translate_with_llama = model(bad)
        s = st()
        assert "blow must" in T.translate_page(page, 12, 20, s) and len(sent) == 1 and s["term_left"] == []
        d = tempfile.mkdtemp()
        os.makedirs(f"{d}/intermediate")
        try:
            T.record_term_left(d, 12, ['«colpo» written "blow"'])
            assert json.load(open(f"{d}/intermediate/term_checks.json")) == {"12": ['«colpo» written "blow"']}
            T.record_term_left(d, 12, [])
            assert json.load(open(f"{d}/intermediate/term_checks.json")) == {}
        finally:
            shutil.rmtree(d)
    finally:
        T.translate_with_llama, T.LAST_CUT, T.PROMPT_TEMPLATE, T.BOOK_LANG = keep[:4]
        T.BOOK_TERMS = keep[4]


def _render_mod():
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return None
    return importlib.import_module("_render")


def test_closing_signature_set_flush_right():
    # owner, 2026-11-16: «signatures flush right as printed» -- a short line
    # of names set well in from the margin and ending at the text's right,
    # after a paragraph's end (Masiello pdf 179 «F. Corso.», Prévost-Jollivet
    # pdf 205, Jacob-André's prefaces); a garbled layer is matched by
    # likeness (Kirchhoffer «KWClillOFFEH.»); never a plate head, «Pag.» or
    # a lesson's «I. TEMPO»
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    nl = T._name_like
    assert nl("F.  Corso.") and nl("PAUL DE CASSAGNAC.") and nl("L'ACADÉMIE D'ARMES .") and nl("L'Autore.")
    assert not nl("Pag.") and not nl("PLATE XVII.") and not nl("I. TEMPO") and not nl("ciando filo sopra")
    assert not nl("Il colpo vibrato immediatamente dopo")
    long_ = "x" * 40
    lines = [(100, 10 + 12 * k, f"{long_} riga {k} del testo,", 500) for k in range(5)]
    lines += [(100, 70, "della  articolazione  del  polso.", 300), (400, 82, "F.  Corso.", 480),
              (100, 94, "Del tocco e dello sforzo di spada nel testo seguente", 500)]
    rows = [l[2] for l in lines]
    assert T.signature_rows(rows, lines, 600) == {6}
    lines[6] = (130, 82, "F.  Corso.", 210)                       # at the margin: a line of text
    assert T.signature_rows(rows, lines, 600) == set()
    lines[6] = (400, 82, "KWClillOFFEH.", 480)
    rows[6] = "KIRCHHOFFER."
    assert T.signature_rows(rows, lines, 600) == {6}
    R = _render_mod()
    if R is None:
        return
    out = [ln for ln in R.layout("He ended his letter.\n\x06F. Corso.", 400, 10, paras="indented") if not ln.gap]
    w = R.line_width(out[-1], 10)
    assert abs(out[-1].indent + w - 400) < 0.5 and out[0].indent < 50, [(l.indent, w) for l in out]


def test_curly_apostrophes_and_whole_word_italics_at_draw_time():
    # owner, 2026-11-16: ’ everywhere in the PDFs (not in translation.txt or
    # the fixes); an ending glued to an italic word goes inside the italics
    # («<i>épée</i>s» -> «<i>épées</i>», Jacob-André pdf 251)
    R = _render_mod()
    if R is None:
        return
    c = R.curly_apostrophes
    assert c("l'arme") == "l’arme" and c("the fencers' guard") == "the fencers’ guard"
    assert c("'tis said 'well'") == "‘tis said ‘well’" and c("<i>épée</i>'s point") == "<i>épée</i>’s point"
    assert c('<table data-x="1"><td>d\'Alembert</td>') == '<table data-x="1"><td>d’Alembert</td>'
    w = R.whole_word_italics
    assert w("the <i>épée</i>s, nor") == "the <i>épées</i>, nor" and w("<i>riposte</i>d, sim") == "<i>riposted</i>, sim"
    assert w("<i>coup</i> s") == "<i>coup</i> s" and w("<i>A</i>2") == "<i>A</i>2"
    text = "".join(t for ln in R.layout("It is the <i>épée</i>s' point.", 400, 10) for t, _ in ln.spans)
    assert "épées’" in text and "'" not in text, text


def test_a_letters_opening_page_is_not_a_title_page():
    # Jacob-André pdf 42: «MY DEAR JACOB,» and the letter under it -- set as
    # text like the letter's other pages; a closing formula on a dedication
    # («SIR, / OF YOUR IMPERIAL MAJESTY,», Grisier pdf 12) stays a display page
    R = _render_mod()
    if R is None:
        return
    letter = ("LETTER-PREFACE BY MR. A. DE LA FORGE\n\nMY DEAR JACOB,\n\nYou do me the honor of asking me for a preface "
              "for the book you are about to publish on the game of the épée.\n\nThat is pushing humility a little far.")
    assert R.display_page(letter, "[29]") is False
    dedication = "With which I have the honor to be,\n\nSIR,\n\nOF YOUR IMPERIAL MAJESTY,\n\nThe very humble servant,\n\nA. GRISIER."
    assert R.display_page(dedication, "[11]") is True


def test_a_name_inside_a_block_of_capitals_is_set_with_it():
    # Masiello pdf 10: «THE FRIEND AND MAESTRO Ferdinando Masiello» between
    # centred capitals -- centred and bold like them (owner, 2026-11-16);
    # not a catalogue line with words in lower case (Lafaugère pdf 379)
    R = _render_mod()
    if R is None:
        return
    rows = ["THIS TRIBUTE OF AFFECTION", "THE FRIEND AND <i>MAESTRO</i> Ferdinando Masiello", "WITH A SINCERE MIND CONSECRATES"]
    assert R._in_caps_block(rows, 1)
    assert not R._in_caps_block(["TREATISE ON FENCING.", "USE OF THE LOGARITHMIC RULE, or calculating rule. In-18. 25 c.",
                                 "MANUAL OF GYMNASTICS."], 1)
    out = [ln for ln in R.layout("\n".join(rows), 400, 10, paras="indented", centre=True) if not ln.gap]
    # set as a heading like the lines round it: centred, same size (bold where
    # the book's headings are, [book] bold_headings -- Masiello)
    assert len(out) == 3 and out[1].indent > 20 and out[1].scale == out[0].scale, [(l.indent, l.scale) for l in out]
    plain = [ln for ln in R.layout("Some running text of the page here that goes on.\n" + rows[1] + "\nMore text.", 400, 10,
                                   paras="indented", centre=True) if not ln.gap]
    assert all(ln.indent < 20 for ln in plain), [l.indent for l in plain]


def test_an_indented_sentence_after_a_colon_is_a_quotation():
    # Masiello pdf 67: «…the most feared offense:» then the indented verse
    # «He would rather be dead than called a coward.» -- kept at its indent in
    # body weight like the verse above, not a bold centred title (owner,
    # 2026-11-16); a short head after a colon («Parry of seconde.») unchanged
    R = _render_mod()
    if R is None:
        return
    text = ("To be valiant and brave is the law of all knights; the stigma of coward is the most feared offense:\n\n"
            "    He would rather be dead than called a coward.\n")
    out = [ln for ln in R.layout(text, 400, 10, paras="indented", centre=True) if not ln.gap]
    assert not out[-1].bold and out[-1].scale == 1.0 and out[-1].indent > 0, (out[-1].indent, out[-1].bold)


def test_section_breaks_drawn_as_the_book_marks_them():
    # owner, 2026-11-16: stars where the book prints a mark ([[DIVIDER]]),
    # space only where it leaves space ([[BREAK]], Jacob-André pdf 56), a
    # short rule where it prints one ([[RULE]], pdf 208)
    R = _render_mod()
    if R is None:
        return
    a = "He had reached the end of it. " * 3
    b = "From all time, Jacob had had the idea. " * 3
    def body(mark):
        return R.layout(f"{a}\n\n{mark}\n\n{b}", 400, 10, paras="indented")
    marks = lambda ls: [" ".join(t for t, _ in ln.spans) for ln in ls if not ln.gap and len(ln.spans) == 1 and len(ln.spans[0][0]) < 20]
    assert marks(body("[[DIVIDER]]")) == ["*      *      *"]
    assert marks(body("[[RULE]]")) == ["—————"]
    brk = body("[[BREAK]]")
    assert marks(brk) == [] and sum(ln.gap for ln in brk) >= 1
    assert not any("[[" in t for ln in brk for t, _ in ln.spans)
    # a text-layer row mark on the marker line (\x03, Jacob-André pdf 56 printed
    # «[[BREAK]]» as text) is still the marker
    assert not any("[[" in t for ln in R.layout(f"{a}\n\n\x03[[BREAK]]\n\x03{b}", 400, 10, paras="indented") for t, _ in ln.spans)
    import importlib
    T = importlib.import_module("_textlayer")
    assert T.BREAK in T.MARKS and T.RULE in T.MARKS and T.DIVIDER in T.MARKS


def test_a_picture_box_is_cut_at_a_printed_line_it_takes_in():
    # owner, 2026-11-16: a picture's box that takes in a line of the text --
    # the line runs across the box's top and on past its side -- is cut
    # below it; words inside the drawing, or text beside a vignette
    # (Prévost 1886 pdf 41), leave the box as it is
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    L = importlib.import_module("_layout")
    class Rect:
        width, height = 1000.0, 1000.0
    class Page:
        rect = Rect()
        def __init__(self, words): self.words = words
        def get_text(self, kind): return self.words
    line = [(100, 300, 300, 312, "classement", 1, 0, 0), (310, 300, 900, 312, "des tireurs dans la poule", 1, 0, 1)]
    box = (0.40, 0.30, 0.80, 0.50)
    assert L.clip_at_text(box, Page(line))[1] > 0.312
    inside = [(450, 302, 700, 312, "SOUS-OFFICIERS ESCRIME", 2, 0, 0)]
    assert L.clip_at_text(box, Page(inside)) == box
    beside = [(650, 300, 950, 312, "E goût des armes se transmet", 3, 0, 0)]
    assert L.clip_at_text(box, Page(beside)) == box
    assert L.clip_at_text(box, None) == box
    # a line just above the box whose letters' feet the box takes in (the
    # layer's line box stops short of them: Kirchhoffer pdf 103)
    above = [(100, 285, 900, 299, "vainqueur. A la fin de chaque poule", 4, 0, 0)]
    assert 0.299 < L.clip_at_text(box, Page(above))[1] < 0.31
    far = [(100, 250, 900, 264, "a line well above the picture", 5, 0, 0)]
    assert L.clip_at_text(box, Page(far)) == box


def test_collapse_runs_keeps_a_row_of_identical_table_cells():
    # Masiello 1887 pdf 412-434: a lesson table's row of «—» / «(2)» cells,
    # one a line, was cut to two by the repeated-line rule and the cells
    # after it moved into the wrong columns (page sweep 2026-11-15). A
    # runaway loop (30+ identical lines) is still cut; plain text as before
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    c = importlib.import_module("_ocr_parse").collapse_runs
    row = "<tr>\n" + "    <td>—</td>\n" * 6 + "</tr>\n"
    assert c(row) == row
    assert c("x line\n" * 6) == "x line\nx line\n"
    assert c("  <td></td>\n" * 40).count("\n") == 2


def test_a_running_heads_printed_stop_on_every_page():
    # page sweep 2026-11-15: the OCR drops a head's closing full stop on some
    # pages («LE JEU DE L'ÉPÉE» for «LE JEU DE L'ÉPÉE.», Jacob-André pdf 69;
    # Gomard «INTRODUCTION»); where the stopped form is on 2+ pages and a
    # quarter of them, every page gets it. A head never printed with a stop,
    # or seen stopped once, is left alone
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    H = importlib.import_module("_ocr_heads")
    pages = [{"header": h} for h in ["LE JEU DE L'ÉPÉE.", "LE JEU DE L'ÉPÉE", "LE JEU DE L'ÉPÉE.", "LE JEU DE L'ÉPÉE,",
                                     "INTRODUCTION", "INTRODUCTION", "INTRODUCTION.", "PRÉFACE", ""]]
    assert H.head_stops(pages) == 2
    assert [p["header"] for p in pages] == ["LE JEU DE L'ÉPÉE."] * 4 + ["INTRODUCTION", "INTRODUCTION", "INTRODUCTION.", "PRÉFACE", ""]


def test_a_word_split_over_spans_is_never_broken_at_the_span_edge():
    # «<i>terza</i>-in-<i>quarta</i>», «(<i>seconda</i>», «“<i>flanconnade</i>”»:
    # the pieces of one word in different spans go to the next line together
    # (page sweep 2026-11-15: Barbasetti, Masiello pdf 46, Joseph-Renaud)
    R = _render_mod()
    if R is None:
        return
    for word in ("<i>terza</i>-in-<i>quarta</i>", "(<i>seconda</i>-in-<i>terza</i>)", "“<i>flanconnade</i>”"):
        for n in range(30, 60):
            text = "word " * n + word + " end"
            for ln in R.layout(text, 300, 10):
                joined = "".join(t for t, _ in ln.spans)
                if not joined.strip():
                    continue
                assert not joined.rstrip().endswith(("(", "“", "terza")) or joined.rstrip().endswith("quarta"), joined
                assert not joined.lstrip().startswith(("-in-", ")", "”", "flanconnade")), joined


def test_a_row_the_book_centres_is_centred():
    # page sweep 2026-11-15: headings the book centres were set as body lines
    # where the text layer marked them as a paragraph start (Gomard, PJ, JA,
    # JR). _textlayer.centred_rows finds rows whose printed lines all sit
    # centred and start neither at the margin nor at the paragraph indent;
    # the renderer centres them -- a heading if it reads as a title
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    long_ = "x" * 60
    lines = [(100, 10, "DE L'ENGAGEMENT.", 300)] if False else []
    lines += [(100, 10 + 12 * k, f"{long_} ligne {k} du texte", 500) for k in range(4)]
    lines += [(220, 70, "Parade de prime.", 380), (125, 82, "Placer la main vis-à-vis l'épaule gauche, les ongles", 500),
              (100, 94, f"{long_} encore", 500), (125, 106, "Ne pas la confondre avec la septime !", 400)]
    rows = [l[2] for l in lines]
    assert T.centred_rows(rows, lines, 600) == {4}
    R = _render_mod()
    if R is None:
        return
    out = [ln for ln in R.layout("Some text of the page that runs on and on here.\n\x07Parry of prime.\n\x03Place the hand.",
                                 400, 10, paras="indented") if not ln.gap]
    w = R.line_width(out[1], 10, )
    assert abs(out[1].indent - (400 - w) / 2) < 1, (out[1].indent, w)


def test_items_of_one_list_are_set_alike():
    # page sweep 2026-11-15 (Masiello pdf 93, 454; Prévost-Jollivet 1°-5°):
    # list items of one run take the mark and indent most of them have
    R = _render_mod()
    if R is None:
        return
    rows = ["\x031° The arm.", "2° The leg.", "\x033° The body.", "\x034° The head.", "Plain text after."]
    assert R.even_lists(rows) == ["\x031° The arm.", "\x032° The leg.", "\x033° The body.", "\x034° The head.", "Plain text after."]
    two = ["1° a.", "\x032° b."]
    assert R.even_lists(two) == two                      # too short a run to judge
    split = ["\x031° a.", "2° b.", "\x043° c.", "4° d."]
    assert R.even_lists(split) == split                  # no clear majority


def test_each_paragraph_of_a_quotation_opens_with_a_mark():
    # Joseph-Renaud's dialogues open every paragraph with «; English opens
    # each paragraph of a quotation again (page sweep 2026-11-15). A verse
    # line opened with « (old books, Gomard) stays without one
    R = _render_mod()
    if R is None:
        return
    prose = ("« Engage in high septime while advancing and press a little more than usual on my blade.\n"
             "« You feel that I answer clearly in sixte: disengage inside at the biceps. »")
    out = R.english_quotes(prose).split("\n")
    assert out[0].startswith("“") and out[1].startswith("“") and out[1].endswith("”"), out
    verse = "« In this treatise on arms the exercise;\n« All that of a fine art you would put to use, »"
    assert not R.english_quotes(verse).split("\n")[1].startswith("“")


def test_page_sweep_render_fixes_2026_11_16():
    # page sweep 2026-11-15: hanging lines of notes and contents rows wrapped
    # to the space they have (Gomard pdf 32, Jacob-André pdf 324); a heading
    # the margin note repeats is kept (Gomard pdf 173); a line with a «;»
    # clause or a «1°» item is not a title (Masiello pdf 736, Gomard pdf 67)
    R = _render_mod()
    if R is None:
        return
    ls = R.footnote_lines(["(1) " + "word " * 80], 300, 8)
    assert max(l.indent + R.line_width(l, 8) for l in ls[1:]) <= 300
    row = "    On-guard position. — Hold. — " + "Attacks on the nearest part. — " * 8
    ls = R._layout_toc([row], 400, 10, False)
    assert max(l.indent + R.line_width(l, 10) for l in ls if not l.gap) <= 400
    text = "\nOf the engagement of quarte.\n\n⟦MARGIN: Of the engagement of quarte; how it is taken.⟧\n\nThe engagement is made thus."
    assert "Of the engagement of quarte." in R.drop_margin_echoes(text).split("\n")
    echo = "Some text here.\n⟦MARGIN: The gliding or glide.⟧\nThe gliding or glide.\nMore text."
    assert "The gliding or glide." not in R.drop_margin_echoes(echo).split("\n")
    assert not R._title_line("Azione (action); it indicates any operation, both offensive and defensive.")
    assert not R._title_line("1° The straight thrust of quinte.")
    assert R._title_line("2° The Sixte and Its Counter.") and R._title_line("Synoptic charts.")
    # a future tense is a sentence: Masiello pdf 291, Joseph-Renaud pdf 142
    assert not R._title_line("He will engage in terza.")
    assert not R._title_line("The professor will show the pupil all these times.")


def test_column_passages_keep_reading_order_and_lists_stay_text():
    # Masiello pdf 592: three identical «Si eseguisce in due tempi:» intros --
    # each goes to the copy below the line placed before it in its column,
    # not the first on the page; pdf 611: a list set to one side is not a
    # two-column table (page sweep 2026-11-15)
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    C = importlib.import_module("_columns")
    vis = [(0.10, "F", "Si eseguisce in due tempi:", 0.2, 0.8), (0.12, "L", "Ingaggerà di terza.", 0.1, 0.4),
           (0.30, "F", "Si eseguisce in due tempi:", 0.2, 0.8), (0.32, "L", "Ingaggerà di quarta.", 0.1, 0.4)]
    pos = C.place(["Ingaggerà di terza.", "Si eseguisce in due tempi:", "Ingaggerà di quarta."], vis, 0.0, 1.0)
    assert pos[1][0] == 0.30, pos


def test_chapter_summary_centred_where_the_book_sets_it():
    # [book] chapter_summaries = "centred" (Masiello 1887 pdf 435): the topics
    # under a chapter heading centred in small type; off, as before
    R = _render_mod()
    if R is None:
        return
    text = "NINTH CHAPTER\n\nConventional exercises. — Practice bout. — Bout.\n\n§ 164. — Conventional exercises."
    keep = R.CENTRED_SUMMARIES
    try:
        R.CENTRED_SUMMARIES = True
        ls = [l for l in R.layout(text, 400, 10, paras="indented", centre=True) if not l.gap]
        assert ls[1].scale < 1 and ls[1].indent > 20, [(l.scale, l.indent) for l in ls]
        R.CENTRED_SUMMARIES = False
        ls = [l for l in R.layout(text, 400, 10, paras="indented", centre=True) if not l.gap]
        assert ls[1].scale == 1.0
    finally:
        R.CENTRED_SUMMARIES = keep
    assert not R._summary_row("1. — NOMENCLATURE OF THE ITALIAN FOIL.") and R._summary_row("Invitations. — Engagements. — Parries.")


def test_a_capital_heading_keeps_its_space_above():
    # Joseph-Renaud «SECOND EXERCISE»: the text layer's spacing step never
    # takes away the blank line above a heading in capitals
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_textlayer")
    assert T._caps_head("SECOND EXERCISE") and T._caps_head("\x03ONE-TWO DECEIVED <i>DISENGAGED</i>")
    assert not T._caps_head("He extends the arm.") and not T._caps_head("§ 4.")


def test_book_wide_report_items_take_a_fine_answer():
    # Kirchhoffer «dérobement»: a book-wide item answered "fine" on the
    # review page was listed again on every report; Gomard's «botte» split
    # (coup → thrust is a different word) likewise
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        Q = importlib.import_module("quality_report")
    except (OSError, ImportError, SystemExit):   # reads /app paths: runs in the image
        return
    book = {"scan": 0, "level": "BOOK", "kind": "first-use note", "detail": "«dérobement» is on 4 pages"}
    terms = {"scan": 0, "level": "TERMS", "kind": "botte (de quarte …)", "detail": {"finish": [53], "thrust": [81]}}
    page = {"scan": 5, "level": Q.CHECK, "kind": "split", "detail": "x"}
    other = {"scan": 0, "level": "BOOK", "kind": "kept term", "detail": "3 words"}
    answers = {Q.card_id(x): {"answer": "fine"} for x in (book, terms, page)}
    Q.accept_answered([book, terms, page, other], answers)
    assert [x["level"] for x in (book, terms, page)] == [Q.ACCEPTED] * 3
    assert other["level"] == "BOOK"                          # unanswered: still listed


def test_review_file_keeps_its_pointer_to_earlier_reviews():
    # books/<stem>.review [history]: where the book's reviews before the
    # review page are (Markdown checklists, the Decisions page's history);
    # read for the page, which writes it back on every save (2026-11-18)
    import importlib, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    O = importlib.import_module("_overrides")
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "x.review"), "w", encoding="utf-8").write(
            '[history]\nearlier = ["a.md -- ## X"]\n\n[[card]]\nid = "1"\nanswer = "fine"\n')
        assert O.load_review_history("x", d) == ["a.md -- ## X"]
        assert list(O.load_review("x", d)) == ["1"]          # cards read as before
        assert O.load_review_history("y", d) == []


def test_left_out_page_says_what_it_is():
    # Gomard pdf 8: the author's handwritten inscription was labelled a
    # library / digitiser notice; leave_out may say what the page is
    import importlib, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    O = importlib.import_module("_overrides")
    R = importlib.import_module("_render")
    assert R.left_out_label("handwritten inscription") == "[handwritten inscription, not translated]"
    assert R.left_out_label("bookseller's stamp") == "[bookseller’s stamp, not translated]"
    assert R.left_out_label(None) == R.LEFT_OUT
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "x.overrides.toml"), "w", encoding="utf-8").write(
            '[pages.7]\nleave_out = "handwritten inscription"\n\n[pages.2]\nleave_out = true\n')
        ov = O.load("x", d)
        assert O.left_out_pages(ov) == [2, 7]
        assert O.left_out_labels(ov) == {7: "handwritten inscription"}
        open(os.path.join(d, "y.overrides.toml"), "w", encoding="utf-8").write('[pages.7]\nleave_out = ""\n')
        try:
            O.load("y", d)
            assert False, "an empty leave_out passed"
        except O.OverridesError:
            pass


def test_chapter_title_filed_as_running_head():
    # 2026-11-21 sweep (32 pages, 9 books, checked on the scans): the OCR
    # model filed a page's chapter title in HEADER, so it was in no
    # translation. Danet scan 153 «CHAPITRE IX. DE L'APPEL.» (the real head
    # «DES ARMES.» dropped); Marchionni 42 «CAPITOLO III» opens a chapter.
    # But André prints the chapter as its running head: scan 133's
    # «CHAPITRE X» heads the page after the chapter's opening (132), and 479
    # is a misprinted «CHAPITRE XXVIII» among «CHAPITRE XXV» heads.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    H = importlib.import_module("_ocr_heads")
    V = H.title_head_verdicts
    # Danet: alternating «L'ART» / «DES ARMES.», the chapter title in HEADER
    heads = ["L'ART", "DES ARMES.", "L'ART", "", "", "CHAPITRE IX.\tDE L'APPEL.", "L'ART", "DES ARMES."]
    bodies = ["5° Engagez l'épée de Tierce ; je tire Quarte", "En marchant, la même chose.", "x", "",
              "VILLE DE LYON", "FAIRE un appel à son Adversaire , c'est tâcher", "3. Appel de Quarte", "y"]
    assert V(heads, bodies) == {5: "move"}
    parsed = [{"header": h, "body": b} for h, b in zip(heads, bodies)]
    assert H.title_heads_to_body(parsed) == {5}
    assert parsed[5]["header"] == "" and parsed[5]["body"].startswith("CHAPITRE IX.\nDE L'APPEL.\n\nFAIRE un appel")
    # the reviewer's answer wins: a running head after all
    parsed = [{"header": h, "body": b} for h, b in zip(heads, bodies)]
    assert H.title_heads_to_body(parsed, {5: False}) == set() and parsed[5]["header"].startswith("CHAPITRE IX.")
    # a head the reviewer set is left alone, unless the page is also answered
    # (Danet 153: head_is_title = true and header = "DES ARMES.")
    parsed = [{"header": h, "body": b} for h, b in zip(heads, bodies)]
    assert H.title_heads_to_body(parsed, {}, {5}) == set()
    assert H.title_heads_to_body(parsed, {5: True}, {5}) == {5} and parsed[5]["body"].startswith("CHAPITRE IX.")
    # Marchionni 42: no running head on the page; a mention 11 pages back
    # (contents) is not the chapter's opening
    heads = ["", "CENNI STORICI DELLA SCHERMA."] * 3 + ["", "CAPITOLO III", ""]
    bodies = ["x"] * 6 + ["fine del capitolo", "CENNI STORICI SU' MODERNI TRATTATISTI DI SCHERMA\n\n§. 1. Io non credo", "y"]
    assert V(heads, bodies) == {7: "move"}
    # André 133: the chapter's opening page (132) prints the title in its text
    heads = ["CHAPITRE IX", "MANUEL D'ESCRIME", "CHAPITRE IX", "", "CHAPITRE X", "MANUEL D'ESCRIME", ""]
    bodies = ["a", "b", "Malgré la connaissance", "CHAPITRE X\n\nLA REMISE", "Tout en étant plus pratique", "c", "CHAPITRE XI"]
    assert V(heads, bodies) == {}
    # André 479: inside a run of «CHAPITRE XXV» heads -- unsure, left as the head
    heads = ["CHAPITRE XXV", "MANUEL D'ESCRIME", "CHAPITRE XXVIII", "MANUEL D'ESCRIME", "CHAPITRE XXV"]
    bodies = ["a", "b", "— Le concurrent qui ne se trouve pas", "c", "d"]
    assert V(heads, bodies) == {2: "run"}
    parsed = [{"header": h, "body": b} for h, b in zip(heads, bodies)]
    assert H.title_heads_to_body(parsed) == set() and parsed[2]["header"] == "CHAPITRE XXVIII"


def test_title_head_answer_written_as_page_setting():
    # a "title head" card (quality_report: a chapter title kept as a running
    # head, unsure) answered "It is the page's title" -> [pages.N]
    # head_is_title = true, into the page's own table when it has one
    import importlib, os, tempfile
    sys.path.insert(0, str(_PIPELINE))
    A = importlib.import_module("apply_review")
    O = _load_overrides_module()
    with tempfile.TemporaryDirectory() as d:
        books, proc = f"{d}/books", f"{d}/processed"
        os.makedirs(books)
        with open(f"{books}/x_1900_y.overrides.toml", "w") as fh:
            fh.write('[pages.344]\npage_number = "328"\n\n[pages.12]\nheader = ""\n')
        with open(f"{books}/x_1900_y.review", "w") as fh:
            fh.write('[[card]]\nid = "aaaaaaaaaa"\nscan = 344\nkind = "title head"\nissue = "x"\nanswer = "fix"\n\n'
                     '[[card]]\nid = "bbbbbbbbbb"\nscan = 479\nkind = "title head"\nissue = "x"\nanswer = "fix"\n\n'
                     '[[card]]\nid = "cccccccccc"\nscan = 133\nkind = "title head"\nissue = "x"\nanswer = "fine"\n')
        todo, skipped = A.plan("x_1900_y", books, proc)
        assert sorted(k for k, a in todo) == ["aaaaaaaaaa", "bbbbbbbbbb"] and skipped == []
        A.write("x_1900_y", todo, books)
        ov = O.load("x_1900_y", books)
        assert O.head_decisions(ov) == {343: True, 478: True}
        assert ov["pages"][344]["page_number"] == "328"
        assert A.plan("x_1900_y", books, proc)[0] == []             # written once


def test_heading_number_kept_as_printed():
    # owner 2026-11-21: a numbered heading is a straight translation -- an
    # ordinal stays ordinal (before the noun), a numeral stays the numeral,
    # a cardinal stays cardinal. Masiello 1902 fioretto scan 30 «CAPITOLO
    # SECONDO» came out "CHAPTER TWO"; Barbasetti scan 108 «PARTE III.»
    # "PART THREE."; scan 152 «PARTE V.» "FIFTH PART."; Descalzi 76
    # «Articolo Terzo» "Article Three"
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    H = importlib.import_module("_tx_structure").heading_numbers
    assert H("CHAPTER TWO\n\nNormal position. — Line of direction.",
             "CAPITOLO SECONDO\n\nPosizione normale. — Linea di direzione.") \
        == "SECOND CHAPTER\n\nNormal position. — Line of direction."
    assert H("PART THREE.\n\nOF THE SWORD", "PARTE III.\n\nDELLA SPADA") == "PART III.\n\nOF THE SWORD"
    assert H("FIFTH PART.", "PARTE V.") == "PART V."
    assert H("Article Three\nStraight thrust.", "Articolo Terzo\nBotta diritta.") == "Third Article\nStraight thrust."
    assert H("CHAPTER ONE.", "CHAPITRE PREMIER.") == "FIRST CHAPTER."
    assert H("Lesson Two", "Leçon deux") == "Lesson Two"                       # cardinal kept
    assert H("CHAPTER IX.\nOF THE APPEL.", "CHAPITRE IX.\nDE L'APPEL.") == "CHAPTER IX.\nOF THE APPEL."
    # left alone: the counts differ (a contents page), or no such heading
    assert H("CHAPTER TWO ... 12\nCHAPTER THREE ... 30", "CAPITOLO SECONDO ... 12") \
        == "CHAPTER TWO ... 12\nCHAPTER THREE ... 30"
    assert H("In the second chapter we saw", "Nel capitolo secondo vedemmo") == "In the second chapter we saw"


def test_one_off_head_moved_in_book_without_running_heads():
    # [book] running_heads = false (2026-11-21, 34 pages in 7 books checked
    # on the scans): any one-off line the OCR filed as the head is the
    # page's own -- Girard «DEUXIE'ME COUP DE QUARTE COUPE'.», Enrichetti
    # «Prefazione», Lambertini's dedication. Not a short token (Lambertini
    # 78 «6S», a misread page number; Enrichetti's glossary letters), nor a
    # head on several pages (Bruno «(Segue Primo Quadro Sinottico)»).
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    V = importlib.import_module("_ocr_heads").title_head_verdicts
    heads = ["", "DEUXIE'ME COUP DE QUARTE COUPE'.", "", "Prefazione", "", "6S", "", "E"]
    bodies = ["a", "Epée engagée de quarte", "b", "Ora che volgono", "c", "in guardia", "d", "Effetto"]
    assert V(heads, bodies) == {}                                       # title words only
    assert V(heads, bodies, any_line=True) == {1: "move", 3: "move"}
    seg = ["(Segue Primo Quadro Sinottico)"] * 3
    assert V(seg, ["x", "y", "z"], any_line=True) == {}


def test_sentence_joined_across_plate_caption_moved_from_head():
    # Girard (prints no running heads; head_is_title on its plates): scan
    # 14's caption «… 1re planche.» moved from HEADER into the text, so the
    # plate was no longer an empty page and the sentence «… & que le talon
    # regarde» | «l'œil du soulier …» (scans 13/15) was left split. Scan 49
    # is a plate the OCR gave the next page's number (29). A text page with
    # a moved title (scan 38, numbered) is not stepped over.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    X = importlib.import_module("_ocr_text")

    def pages(mid):
        return [{"page_raw": "6", "header": "", "body": "X.\nQue le bout du pied droit soit en ligne, & que le talon regarde"},
                mid,
                {"page_raw": "7", "header": "", "body": "l'œil du soulier en dedans du pied gauche.\n\nXI.\nEnfin le pied gauche."}]
    caption = {"page_raw": "", "header": "", "body": "Figure de deux hommes dans la Garde Expliquée.\n1re planche."}
    p = pages(dict(caption))
    assert X.join_split_sentences(p, frozenset({1})) == 1
    assert p[0]["body"].endswith("& que le talon regarde l'œil du soulier en dedans du pied gauche.")
    assert p[2]["body"].startswith("XI.") and p[1]["body"] == caption["body"]
    # numbered by the OCR, but marked a plate
    p = pages(dict(caption, page_raw="29", figures=[{"kind": "plate"}]))
    assert X.join_split_sentences(p, frozenset({1})) == 1
    # not a moved head: unchanged behaviour (no join over a page with text)
    p = pages(dict(caption))
    assert X.join_split_sentences(p) == 0
    # a numbered text page whose title was moved is not stepped over
    p = pages({"page_raw": "22", "header": "", "body": "DEUXIE'ME COUP DE QUARTE COUPE'.\n\nEpée engagée de quarte."})
    assert X.join_split_sentences(p, frozenset({1})) == 0


def test_early_reading_guide_only_for_books_before_1800():
    # The early reading guide (pipeline/early_reading_fr.toml, 2026-11-22,
    # from the Girard 1740 meaning review): a book printed before 1800 gets
    # it, a later one never does -- its prompt stays byte for byte as before.
    # [book] reading = "early" / "modern" overrides the year.
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    R = importlib.import_module("_reading")
    nb = "/nonexistent"
    assert R.is_early("girard_1740_armes", {}, nb) and R.is_early("danet_1766_armes", {}, nb)
    for stem in ("saintmartin_1804_vraisprincipes", "gomard_1845_theorie", "kirchhoffer-etal_1911_escrime"):
        assert not R.is_early(stem, {}, nb), stem
    assert R.is_early("laboessiere_1818_armes", {"reading": "early"}, nb)
    assert not R.is_early("girard_1740_armes", {"reading": "modern"}, nb)
    assert not R.is_early("nobook", {}, nb)                     # no year: modern
    notes = R.load("French")
    assert notes and R.load("Italian") == []                   # no Italian guide yet
    page = "Je fais une feinte de quarte au dedans des armes, la main tournée de quarte."
    assert R.block([], page) == ("", [])                       # a modern book: nothing added


def test_early_reading_notes_fire_on_their_constructions():
    # Each note goes only to pages with its construction (the window is
    # nearly full: Girard pages already use the page prompt).
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    R = importlib.import_module("_reading")
    notes = R.load("French")
    ids = lambda t: [n["id"] for n in R.for_page(notes, t)]
    # Girard pdf 96: «ou» = «où»; «je fais tirer» = I thrust
    t = "je fais tirer le coup de tierce sans dégager, ou venant à la parade & à riposter de tierce"
    assert {"ou-ou", "je-fais"} <= set(ids(t))
    assert "je-fais" not in ids("je fais une feinte de quarte")          # a feint is made: no note
    assert "ne-expletive" in ids("crainte qu'elle ne vous offensé")      # Girard pdf 63
    assert "se-remettre" in ids("obliger le tireur à se remettre sur tous les coups")   # Danet pdf 161
    assert "long-s" in ids("la longueur de deux femelles & demie")       # Girard pdf 234
    assert ids("Le coup droit est une attaque simple.") == []
    txt, sent = R.block(notes, "crainte qu'il ne pare")
    assert sent == ["ne-expletive"] and txt.startswith("READING EARLY FRENCH") and txt.endswith("\n\n")


def test_book_term_check_names_the_broken_rule():
    # [[term_check]] (2026-11-22): a book's [terms] entry is checked like a
    # term-table rule; on a page whose source has the word, a forbidden
    # English rendering asks the model once more with the book's rule named.
    from _rules import TX
    TX["BOOK_CHECKS"], TX["BOOK_TERMS"] = (
        [{"source": ["Pointeur"], "never": ["Pointer", "Thruster"], "term": "Pointeur"}],
        {"Pointeur": "<i>pointeur</i> (kept)"})
    try:
        f = TX["book_check_findings"]("The Pointer in the guard", "Le Pointeur dans la Garde")
        assert len(f) == 1 and "This book's rule: <i>pointeur</i>" in f[0][1]
        assert TX["book_check_findings"]("The <i>pointeur</i> in the guard", "Le Pointeur dans la Garde") == []
        assert TX["book_check_findings"]("The Pointer", "Le tireur") == []     # word not on the page
        assert TX["book_check_findings"]("point-pointer", "Le Pointeur") == []  # part of another word
    finally:
        TX["BOOK_CHECKS"], TX["BOOK_TERMS"] = [], {}


def test_overrides_reading_and_term_check_validated():
    import importlib, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    O = importlib.import_module("_overrides")
    d = tempfile.mkdtemp()
    def load(body):
        open(os.path.join(d, "x_1740_y.overrides.toml"), "w").write(body)
        return O.load("x_1740_y", d)
    ov = load('[book]\nreading = "early"\n[terms]\n"Pointeur" = "kept"\n'
              '[[term_check]]\nsource = ["Pointeur"]\nnever = ["Pointer"]\nterm = "Pointeur"\n')
    assert ov["book"]["reading"] == "early" and ov["term_check"][0]["never"] == ["Pointer"]
    for bad in ('[book]\nreading = "old"\n', '[[term_check]]\nsource = "Pointeur"\nnever = ["Pointer"]\n',
                '[[term_check]]\nsource = ["P"]\nnever = ["Q"]\nterm = "missing"\n'):
        try:
            load(bad)
        except O.OverridesError:
            continue
        raise AssertionError(bad)


def test_kept_term_italic_only_where_the_source_has_it():
    # A kept term's italics say "the author's word". Girard's «coup repris»
    # rendered "reprise" (user, 2026-11-22) and André's «reprenez sixte»
    # are the translator's English: roman. The term table's source forms
    # plus italic_source decide (old spellings, verb forms, OCR): «risposte»,
    # an unaccented «Double» heading, Italian «cava» still give italics.
    # riposte / remise stay italic in every form (house rule).
    from _rules import TX
    f = TX["enforce_kept_terms"]
    assert f("the reprise in tierce", "redoubler du coup repris de tierce") == "the reprise in tierce"
    assert f("the reprise in tierce", "la reprise de tierce") == "the <i>reprise</i> in tierce"
    assert f("the reprise in tierce", "") == "the <i>reprise</i> in tierce"          # no source: as before
    assert f("a doublé", "Double.") == "a <i>doublé</i>"                              # unaccented heading
    assert f("a volte", "voltez subtilement") == "a <i>volte</i>"
    assert f("the riposte", "il faut recommencer") == "the <i>riposte</i>"          # house rule
    assert f("the cavazione", "cavate di quarta", lang="Italian") == "the <i>cavazione</i>"
    assert f("the cavazione", "parate di quarta", lang="Italian") == "the cavazione"
    # the model's own italics come off too where the source lacks the word
    assert f("the <i>reprise</i> in tierce", "redoubler du coup repris") == "the reprise in tierce"
    assert f("<i>REPRISES</i> IN QUARTE", "COUPS REPRIS") == "REPRISES IN QUARTE"
    assert f("the <i>reprise</i>", "la reprise") == "the <i>reprise</i>"


def test_text_sent_alone_gets_a_prompt_that_fits():
    # Girard 1740 (2026-11-22): its 49 [terms] made the whole prompt 9,093
    # tokens of an 8,192 window. Pages fell back to the page prompt; the
    # captions (and running heads, tables, stray headings) always sent the
    # whole prompt, the server refused every one, and 74 captions stayed in
    # French. prompt_for() picks the page prompt for them too.
    # (2026-12-28: the TRANSLATION_PROMPT=whole path; tested on the Italian
    # prompt, as the whole French prompt no longer fits the window.)
    from _rules import TX
    keep = (TX["PROMPT_TEMPLATE"], TX["TARGETED_PROMPT"], TX["BOOK_LANG"])
    try:
        TX["TARGETED_PROMPT"], TX["BOOK_LANG"] = False, "Italian"
        TX["PROMPT_TEMPLATE"] = TX["prompt_for_language"]("Italian")
        assert TX["prompt_for"]("Colpo di terza alta.") is TX["PROMPT_TEMPLATE"]   # fits: whole prompt
        TX["PROMPT_TEMPLATE"] = TX["PROMPT_TEMPLATE"] + "\n- padding term → padding" * 1500
        short = TX["prompt_for"]("Colpo di terza alta.")
        assert short is not TX["PROMPT_TEMPLATE"] and len(short) < len(TX["PROMPT_TEMPLATE"])
    finally:
        TX["PROMPT_TEMPLATE"], TX["TARGETED_PROMPT"], TX["BOOK_LANG"] = keep


def test_book_terms_sent_only_on_pages_that_have_them():
    # A book's [terms] are the prompt's last block; each page gets only the
    # terms whose French is on it (2026-11-22: Girard's 49 terms, 1,588
    # tokens, went on every page). A key's alternatives ("/", ","), remarks
    # in brackets dropped; words in any order; long words by their stem
    # (Girard «frapez» for «frapper du pied»); a key naming no French: always.
    from _rules import TX
    import _overrides as O
    keep = (TX["BOOK_TERMS"], TX["BOOK_ADDENDUM"])
    terms = {"hanche cavée": "hip hollowed", "frapper du pied": "stamp", "hausse-col": "gorget",
             "POSEZ-VOUS / REPOSEZ-VOUS SUR VOS ARMES": "REST ON YOUR ARMS", "(drill)": "always"}
    try:
        TX["BOOK_TERMS"], TX["BOOK_ADDENDUM"] = terms, O.terms_addendum({"terms": terms})
        pt = TX["page_terms"]
        assert set(pt("la hanche droite bien cavée")) == {"hanche cavée", "(drill)"}
        assert "frapper du pied" in pt("vous frapez du pied droit")
        assert "hausse-col" in pt("à la hauteur du hausse-col")
        assert "POSEZ-VOUS / REPOSEZ-VOUS SUR VOS ARMES" in pt("REPOSEZ-VOUS SUR VOS ARMES, deux temps.")
        base = "RULES\n\nText to translate:"
        t = TX["with_page_terms"](base + TX["BOOK_ADDENDUM"], "la hanche cavée")
        assert t.startswith(base) and "hip hollowed" in t and "gorget" not in t
        TX["BOOK_TERMS"], TX["BOOK_ADDENDUM"] = {}, ""
        assert TX["with_page_terms"](base, "la hanche cavée") == base        # no [terms]: unchanged
    finally:
        TX["BOOK_TERMS"], TX["BOOK_ADDENDUM"] = keep


def test_book_term_check_replace_mends_what_the_retry_did_not():
    # Girard 1740 (2026-11-22): «Esponton» → "Sponton" on 12 pages despite
    # the term and a retry naming it. A [[term_check]] with `replace` puts
    # the book's word in, case and plural as written, after the retry.
    from _rules import TX
    keep = (TX["BOOK_CHECKS"], TX["BOOK_TERMS"])
    try:
        TX["BOOK_CHECKS"] = [{"source": ["Esponton"], "never": ["Sponton"], "replace": "spontoon"}]
        TX["BOOK_TERMS"] = {}
        r = TX["book_check_repair"]
        assert r("The Sponton held high. THE SPONTONS. sponton.", "l'Esponton") == \
            "The Spontoon held high. THE SPONTOONS. spontoon."
        assert r("The Sponton", "le fusil") == "The Sponton"                 # source word absent: untouched
        TX["BOOK_CHECKS"] = [{"source": ["Esponton"], "never": ["Sponton"]}]
        assert r("The Sponton", "l'Esponton") == "The Sponton"               # no replace: check only
    finally:
        TX["BOOK_CHECKS"], TX["BOOK_TERMS"] = keep


def test_retranslated_pages_get_their_captions_retranslated():
    # A page run kept the captions' English from the book's first run
    # (La Boëssière, Lafaugère: full retranslation, old captions,
    # 2026-11-23). The captions on the pages just translated are redone;
    # the others stay; a caption whose English the reviewer set is kept.
    import json, os, tempfile
    from _rules import TX
    O = TX["_overrides"]
    d = tempfile.mkdtemp(); folder = os.path.join(d, "x_1800_y_translated")
    os.makedirs(os.path.join(folder, "intermediate"))
    figs = {"0": [{"kind": "plate", "caption": "Parade de quarte.", "caption_en": "OLD one"}],
            "1": [{"kind": "plate", "caption": "Parade de tierce.", "caption_en": "OLD two"}],
            "2": [{"kind": "plate", "caption": "Parade de sixte.", "caption_en": "Set by the reviewer"}]}
    fp = os.path.join(folder, "intermediate", "figures.json")
    json.dump(figs, open(fp, "w"))
    keep = (TX["translate_with_llama"], O.load, TX["PROMPT_TEMPLATE"])
    empty = {"book": {}, "headers": {}, "terms": {}, "fix": [], "table_fix": [], "book_fix": [],
             "ocr_fix": [], "term_check": [],
             "pages": {3: {"caption_en": "Set by the reviewer"}}}
    try:
        TX["translate_with_llama"] = lambda prompt, temperature=0.3: "Parry of tierce."
        O.load = lambda stem, books_dir="/data/books": empty
        TX["PROMPT_TEMPLATE"] = TX["prompt_for_language"]("French")
        TX["translate_figure_captions"](folder, scans={2, 3})
        out = json.load(open(fp))
        assert out["0"][0]["caption_en"] == "OLD one"                 # page not retranslated
        assert out["1"][0]["caption_en"] == "Parry of tierce."        # page 2 retranslated
        assert out["2"][0]["caption_en"] == "Set by the reviewer"     # reviewer's English kept
    finally:
        TX["translate_with_llama"], O.load, TX["PROMPT_TEMPLATE"] = keep


def test_societe_kept_in_a_french_society_name():
    """User, 2026-12-24 (card fr-societe): «Société» opening a society name
    kept in French stays "Société" (rule 4b). The always-translate list made
    "Société d'Encouragement de l'Escrime" into "Society d'Encouragement…"
    (Cloutier, Lamarche, Vauresmont, Spinnewyn, Baudry); the model's own
    "Society d'…" is put back too. A society named in English stays."""
    for src, want in [
        ("the Société d'Encouragement de l'Escrime", "the Société d'Encouragement de l'Escrime"),
        ("the Société d’Escrime à l’épée de Paris", "the Société d’Escrime à l’épée de Paris"),
        ("the Society d'Encouragement de l'Escrime", "the Société d'Encouragement de l'Escrime"),
        ("THE SOCIETY D'ENCOURAGEMENT", "THE SOCIÉTÉ D'ENCOURAGEMENT"),
        ("the Society l' “Escrime française”", "the Société l' “Escrime française”"),
        ("the société was founded", "the society was founded"),
        ("the Society for the Encouragement of Fencing", "the Society for the Encouragement of Fencing"),
        ("the committee of the Society, that", "the committee of the Society, that"),
    ]:
        assert apply_always_translate(src) == want, (src, apply_always_translate(src))


def test_a_fix_note_is_numbered_in_the_pdfs():
    """2026-12-24: a [[fix]]'s "<fn>…</fn>" printed as raw tags in the PDFs
    (Joseph-Renaud pdf 238, Lambertini pdf 71, about 50 notes in 19 books):
    step 2 numbers notes, but fixes come after it. The PDFs now turn it into
    a † mark and a note line, the page's marks numbered in reading order;
    the book's own "(1)" notes stay after them. A page without one is
    unchanged."""
    import _render
    FN = _render.FN_HEADER
    # an inline note before the page's existing †1: renumbered in order
    page = f"A word<fn>Translator's note: the print reads “x”.</fn> and a glide†1 here.\n\n{FN}\n†1 Italian: filo\n(1) See § 9."
    assert _render.inline_notes(page) == (
        f"A word†1 and a glide†2 here.\n\n{FN}\n†1 Translator's note: the print reads “x”.\n†2 Italian: filo\n(1) See § 9.")
    # no notes block yet: one is made
    assert _render.inline_notes("Flying parries<fn>Italian: volante</fn>. Those") == (
        f"Flying parries†1. Those\n\n{FN}\n†1 Italian: volante")
    # a page with no inline note is left exactly as it is
    plain = f"text†1\n\n{FN}\n†1 French: à-propos"
    assert _render.inline_notes(plain) == plain


def test_book_terms_quiet_the_glossary_wording_check():
    """2026-12-24: Marchionni's [terms] make the «volante» parries "flying";
    the review report still said "'flying' against the glossary (volante ->
    off the blade)" on every such page (about 40 false items with
    Descalzi's circles). A book's [terms] outranks the glossary: the check
    stays quiet where a term's source form is on the page and its English
    has the flagged word. Without such a term it still fires."""
    import quality_report as qr
    src = "§ 65. Parate volanti. Si chiamano così quelle parate"
    t = "§ 65. Flying parries. Those parries are so called"
    saved = qr._book_terms, qr._rules
    try:
        qr._rules = qr.TERM_RULES_IT
        qr._book_terms = []
        assert any("against the glossary" in d for _, k, d in qr.translation_issues(src, t) if k == "wording")
        qr._book_terms = [("parate volanti", "flying parries")]
        assert not any("against the glossary" in d for _, k, d in qr.translation_issues(src, t) if k == "wording")
    finally:
        qr._book_terms, qr._rules = saved


def test_a_fix_on_a_hand_edited_page_is_reported():
    """2026-12-24: 53 [[fix]]es sat on hand-edited pages (books/<stem>.edits/),
    where they never apply -- the edit replaces the page -- and nothing said
    so. The review report now lists such a fix, unless the edit file already
    has its wording (as written or with the italics rules) or the deletion
    is already made. Pages without an edit file are not touched."""
    import quality_report as qr
    ov = {"fix": [
        {"scan": 5, "find": "Engages in quarte", "replace": "Engages in quarta"},
        {"scan": 5, "find": "second tempo", "replace": "second time"},
        {"scan": 5, "find": "old margin\n", "replace": ""},
        {"scan": 5, "find": "A.\nEngagement of quarta", "replace": "A.\nEngages in quarta"},
        {"scan": 6, "find": "x", "replace": "y"},
    ]}
    # the edit file holds the words in table cells: line-by-line still finds them
    edits = {5: {"text": "<td>A.</td><td>Engages in quarta</td> then second tempo.", "source": ""}}
    got = [(s, f["replace"]) for s, f in qr.hidden_fixes(ov, edits, False)]
    assert got == [(5, "second time")], got
    assert qr.hidden_fixes({"fix": []}, edits, False) == []


def test_keep_english_settles_a_corrected_source():
    """2026-12-25: an [[ocr_fix]] on a page whose English a [[fix]] already
    put right made the page count as changed (translated_from.json), so the
    next step-2 run would have retranslated it -- 21 such pages sat unlisted
    in six books. keep_english.changed_pages() finds them; keeping a page
    records the corrected source's fingerprint, after which it is no longer
    changed. Unchanged pages are never listed."""
    import keep_english as ke
    import _translate as tx
    old = "BODY_TEXT:\nLe tireur avance commissando."
    new = "BODY_TEXT:\nLe tireur avance camminando."
    same = "BODY_TEXT:\nRien ne change."
    fps = [tx.page_fingerprint(old), tx.page_fingerprint(same)]
    assert ke.changed_pages([new, same], fps) == [1]
    fps[0] = tx.page_fingerprint(new)
    assert ke.changed_pages([new, same], fps) == []
    assert ke.spec([3, 4, 5, 9, 11, 12]) == "3-5,9,11-12"


def test_american_spelling_at_draw_time():
    """2026-12-25 (owner: "I want American English"): about 300 British forms
    in 22 books. The PDFs convert a fixed word list where text is drawn;
    words that only look British (exercise, treatise, remise), kept terms
    in italics, titles in [brackets], «quotes» and the society «Le Sabre"
    stay as written; case is kept."""
    import _spelling as sp
    import _render as R
    f = sp.american_spelling
    assert f("The Honour of the duellists, in the centre; HONOUR.") == \
        "The Honor of the duelists, in the center; HONOR."
    assert f("he practised a skilful defence, travelling") == "he practiced a skillful defense, traveling"
    assert f("exercise surprise treatise remise advise emphasis") == "exercise surprise treatise remise advise emphasis"
    assert f("the <i>sabre</i> and the sabre [Le Sabre de Paris] «centre»") == \
        "the <i>sabre</i> and the saber [Le Sabre de Paris] «centre»"
    assert f('the Society "Le Sabre"') == 'the Society "Le Sabre"'
    assert f("Grey Musketeers, grey colour") == "Grey Musketeers, gray color"
    assert f('<td class="centre">favour</td>') == '<td class="centre">favor</td>'
    assert R.typeset("the fencer's honour") == "the fencer’s honor"
    # 2026-12-30: forms the list lacked, and a long «quotation» in English
    # (Grisier pdf 146), where only a quoted source word stays as written
    assert f("two storeys; the armoury; Draughtsman, MOULDER; ploughshares") == \
        "two stories; the armory; Draftsman, MOLDER; plowshares"
    assert f("« until a means has been found of saving a man's honour »") == \
        "« until a means has been found of saving a man's honor »"
    assert f("the word «honour» of the <i>centre</i>") == "the word «honour» of the <i>centre</i>"


def test_glossary_in_capitals_is_a_glossary():
    """2026-12-25 (report triage, card gen-report-false-alarms (c)): Prévost
    1886 prints its glossary headwords in capitals («ÉCRASER LE FER; trop
    appuyer…», scans 50-55); headwords in capitals were all taken for
    headings, so the pages were not a glossary and the report listed the
    headwords as kept terms. A ";" or "," opening the definition marks an
    entry; a heading in capitals still is none."""
    import _pagekind as pk
    page = ("ÉBRANLER, EMBALLER; c'est entraîner l'adversaire à prendre des parades incohérentes.\n"
            "S'ÉBRANLER; c'est perdre la tête et se laisser ébranler par l'adversaire.\n"
            "ÉCRASER LE FER; trop appuyer sur l'arme de l'adversaire en tout temps.\n"
            "ÉPÉE ET FLEURET; l'épée est une arme triangulaire, longue de 83 centimètres.\n")
    assert [h for _, h, _ in pk.glossary_entries(page)] == \
        ["ÉBRANLER, EMBALLER", "S'ÉBRANLER", "ÉCRASER LE FER", "ÉPÉE ET FLEURET"]
    assert pk.glossary_entries("DES PARADES. — Il y a plusieurs sortes de parades en escrime.\n") == []
    assert pk.glossary_entries("CHAPITRE PREMIER — de la garde et de la position du corps\n") == []
    assert sorted(pk.book_page_kinds([page, page.replace("ÉPÉE", "FENTE")])) == [0, 1]

def test_note_count_reads_a_note_opening_with_an_ellipsis():
    """2026-12-25 (card gen-report-false-alarms (h)): Florio pdf 28 has its
    three notes in the English, but «(2) “.... his Knights» opens with a
    quote and an ellipsis, so the count found two and the report said a
    footnote was missing."""
    import quality_report as Q
    src = "Testo (1) e (2) e (3).\n\n(1) Macedo juxta arma.\n(2) ..... i suoi Cavalieri.\n(3) Questo duello."
    en = ("Text (1) and (2) and (3).\n\n___FOOTNOTES___\n(1) “The Macedonian had taken arms.” lib. xi. "
          "(2) “.... his Knights (of Yabda).” lib. ii. (3) This duel is reported by Livy.")
    assert not [d for _, k, d in Q.translation_issues(src, en) if "footnote of the source" in d]
    gone = en.replace("(3) This duel is reported by Livy.", "")
    assert [d for _, k, d in Q.translation_issues(src, gone) if "footnote of the source" in d]

def test_stop_hit_of_a_coup_d_arret_is_not_a_temps_d_arret_error():
    """2026-12-25 (card gen-report-false-alarms (g)): "stop-hit" is forbidden
    for «temps d'arrêt» (a pause) but is the English of «coup d'arrêt»; André
    pdf 78/79 and Lamarche pdf 153 have both, rightly rendered, and were
    flagged (and retried by step 2). Excused only while the coups d'arrêt
    account for every "stop-hit"."""
    import _glossary_table as G
    fr = G.load("French")
    src = "marquer un léger temps d'arrêt, qui ne doit pas être confondu avec le coup d'arrêt."
    ok = "to mark a slight pause, which must not be confused with the stop-hit."
    bad = "to mark a slight stop-hit, which must not be confused with the stop-hit."
    ids = lambda en: [t["id"] for t, _ in G.findings(fr, src, en)]
    assert "temps-d-arret" not in ids(ok)
    assert "temps-d-arret" in ids(bad)
    assert "temps-d-arret" in [t["id"] for t, _ in G.findings(fr, "un temps d'arrêt", "a stop-hit")]


def test_term_items_rechecked_against_the_current_english():
    """2026-12-25 (card gen-report-false-alarms (d)): the report listed the
    term items step 2 recorded even after the English was mended (Grisier pdf
    601 «tac au tac» "missing" beside <i>tac-au-tac</i>)."""
    import _glossary_table as G
    import quality_report as Q
    fr = G.load("French")
    src = "Des ripostes du tac au tac et du temps d'arrêt."
    left = ["«tac au tac» kept in French is missing", "«temps d'arrêt» written \"stop-hit\""]
    assert Q.term_items_left(left, src, "Of <i>tac-au-tac</i> ripostes and of the pause.", fr, {}) == []
    assert Q.term_items_left(left, src, "Of quick ripostes and of the stop-hit.", fr, {}) == left
    assert Q.term_items_left(["«x» written \"y\" (book term)"], src, "", fr, {}) == ["«x» written \"y\" (book term)"]

def test_plate_label_carried_by_its_caption_is_not_a_lost_title():
    """2026-12-25 (card gen-report-false-alarms (f)): a plate page whose OCR
    body is only its label («TAV.III») and whose label went to the caption
    setting ("Tav. III" → "Plate III") was listed as a body title lost in
    translation (Bruno 10 plates, Descalzi 6, two with the numeral misread).
    A real title the English lost is still listed."""
    import quality_report as Q
    lost = lambda body, cap: [d for _, k, d in Q.title_issues(body, "", body, "[Empty page]", "", cap)
                              if "not a heading" in d]
    assert lost("TAV.III\n", "Tav. III") == []
    assert lost("TAV-XIV V X . V A T\n", "Tav. XIV") == []
    assert lost("TAV. XIV.\n", "TAV. XXIX. — Puntata in prima contro la sciabola.") == []
    assert lost("TAV. XIV.\n", "") != []
    assert lost("DELLA GUARDIA.\n", "Tav. III") != []

def test_title_restored_by_a_fix_is_not_lost():
    """2026-12-25 (card gen-report-false-alarms (b)): the "title lost" check
    reads the source, so a [[fix]] that put the lost title back in the
    English did not clear it (Vigeant pdf 11 «CET OUVRAGE A ÉTÉ TIRÉ")."""
    import quality_report as Q
    raw = "\nCET OUVRAGE A ÉTÉ TIRÉ\n\nà quatre cent quatre-vingts exemplaires numérotés :\n"
    ex = "\nà quatre cent quatre-vingts exemplaires numérotés :\n"
    lost = lambda en: [d for _, k, d in Q.title_issues(raw, "", ex, en) if "lost it" in d]
    assert lost("THIS WORK HAS BEEN PRINTED\nin four hundred and eighty numbered copies:") == []
    assert lost("in four hundred and eighty numbered copies:") != []

def test_caption_already_printed_as_page_text_is_not_unrecorded():
    """2026-12-25 (card gen-report-false-alarms (a)): "caption printed here
    but not recorded" where the caption is a line of the page text, which
    the PDFs print under the picture already -- even when the caption
    reading misread it (Vauresmont «Primo.» for «Prime.») or gave only a
    plate's labels (Enrichetti plate VI «N. 1»). A caption the text lacks
    is still listed."""
    import quality_report as Q
    assert Q.caption_in_text(["Primo.", "Secondo."], "\nPrime.\n\nSeconde.\n")
    assert Q.caption_in_text(["Parade de quarto."], "sans changer\n\nParade de quarte.\n\nde ligne")
    assert Q.caption_in_text(["TAVOLA VI.\nN. 1\nN. 2"],
                             "TAVOLA VI.\n\nN.1 Fioretto montato alla Napoletana.\nN.2 Fioretto alla Francese.")
    assert not Q.caption_in_text(["Planche III. Le salut."], "Le salut se fait en trois temps.\n")
    assert not Q.caption_in_text(["BRITISH MUSEUM"], "PRÉFACE\n\nLe livre que voici")
    assert not Q.caption_in_text([], "anything")

def test_tiny_page_box_renders_at_full_model_size():
    """2026-12-25 (card gen-step1-code-fixes (1)): step 1 rendered every
    page at 300 dpi, so Marchionni-Errichetti's 69 x 104 pt page boxes gave
    the OCR a 288 x 434 px picture of a 575 x 870 px scan and it invented
    text. A page under 1000 px at 300 dpi now renders at the model's full
    size; every other page keeps 300 dpi exactly."""
    from types import SimpleNamespace as R
    try:
        import _ocr
    except ImportError:                 # needs the image's libraries
        return
    assert _ocr.ocr_zoom(R(width=420.0, height=640.0)) == 300 / 72
    z = _ocr.ocr_zoom(R(width=69.0, height=104.0))
    assert round(104 * z) == _ocr.VLM_MAX_DIMENSION

def test_contents_entry_is_not_a_leaked_folio_and_head():
    """2026-12-25 (card gen-step1-code-fixes (2)): «AVANT-PROPOS. ...... 5»,
    the first contents line, looks like a leaked running head + page number,
    so step 1 took it out of the body (the head slot already held «TABLE DES
    MATIÈRES.») and the line was lost (Robaglia scan 75, Vigeant scan 17). A
    dot leader marks a contents entry; a real leak still moves."""
    from _ocr_heads import salvage_leaked_folio_header
    p = [{"header": "TABLE DES MATIÈRES.", "page_raw": "",
          "body": "AVANT-PROPOS. ...... 5\n\nPREMIÈRE PARTIE.\nDes exercices du corps ...... 9"}]
    salvage_leaked_folio_header(p, {"avant-propos"})
    assert p[0]["body"].startswith("AVANT-PROPOS. ...... 5")
    q = [{"header": "", "page_raw": "", "body": "246 DES ATTAQUES SUR PRÉPARATIONS.\nLe texte suit."}]
    salvage_leaked_folio_header(q, {"des attaques sur preparations"})
    assert q[0]["header"] == "DES ATTAQUES SUR PRÉPARATIONS" and q[0]["page_raw"] == "246"
    assert q[0]["body"] == "Le texte suit."

def test_gallica_logo_and_library_stamp_are_no_running_head():
    """2026-12-25 (card gen-step1-code-fixes (3)): the "Gallica" logo on
    Gallica's cover / conditions pages and an English library stamp ("THE
    LIBRARY", "BOSTON PUBLIC LIBRARY") were read as running heads and set
    right page by page with [pages.N] header = "" in about 12 books. A
    publisher's series title («BIBLIOTHÈQUE DU SPORT») is left alone."""
    from _ocr_cleanup import drop_scan_apparatus
    pages = [{"header": h, "body": "Some real text of the page that goes on for a while."}
             for h in ("Gallica", "THE LIBRARY", "BOSTON PUBLIC LIBRARY", "BIBLIOTHÈQUE DU SPORT", "DE L'ESCRIME")]
    drop_scan_apparatus(pages)
    assert [p["header"] for p in pages] == ["", "", "", "BIBLIOTHÈQUE DU SPORT", "DE L'ESCRIME"]

def test_kept_term_plural_in_i_of_a_word_in_io():
    """2026-12-25 (card enr-raddoppi-plural): Enrichetti's <i>raddoppi</i>
    (plural of the kept term <i>raddoppio</i>) was listed as "not a kept
    term": the check tried "raddoppo", never "raddoppio"."""
    import quality_report as Q
    assert "raddoppio" in Q.kept_term_stems("raddoppi")
    assert "sforzo" in Q.kept_term_stems("sforzi")
    assert "croisé" in Q.kept_term_stems("croisés")
    assert "appuntata" in Q.kept_term_stems("appuntate")

def test_prompt_blocks_are_found_in_their_prompts():
    """2026-12-28 (targeted prompt): each block of prompt_blocks.toml is
    found once in every prompt it is for. A block not found is sent (never
    dropped), so a prompt edit that moves its words must mend the table."""
    import _prompt_blocks as PB
    import _translate as T
    prompts = {l: T.prompt_for_language(l) for l in ("French", "Italian")}
    for b in PB.load():
        for lang in prompts:
            if PB.applies(b, lang):
                assert PB.span(prompts[lang], b), f"{b['id']} not found in the {lang} prompt"

def test_targeted_prompt_sends_only_the_rules_a_page_needs():
    """2026-12-28: the targeted prompt leaves out the rules tied to words or
    a layout the page does not have, keeps the ones it has, and always
    keeps the rules every page needs (negation, case, one page of a longer
    work, output only)."""
    import _prompt_blocks as PB
    import _translate as T
    p = T.prompt_for_language("French")
    prose = "Le tireur fait un battement et son adversaire pare. " * 6
    cut = PB.cut(p, "French", prose)
    for rule in ("7. PRESERVE LAYOUT", "7b. A LIST IN WHICH", "10. MARGIN NOTES", "German: Ausfallen",
                 "Cherchez l'épée", "These manuals use many short ALL-CAPS", "4b. Names"):
        assert rule not in cut, rule
    for rule in ("ne … que / non … che", "expletive ne", "4c. LETTER CASE", "5b. This is ONE PAGE",
                 "6. Output ONLY", "9. NO translator commentary", "EVERYTHING ELSE is translated",
                 "riposte, remise, reprise"):
        assert rule in cut, rule
    assert "sentiment du fer, moulinet (plural" in cut                # list items cut cleanly
    drill = "Engagez.\nDoublez { dessus\n         dedans\n         dessous.\nRompez.\n"
    assert "7. PRESERVE LAYOUT" in PB.cut(p, "French", drill)
    assert "Cherchez l'épée" in PB.cut(p, "French", drill)
    assert "10. MARGIN NOTES" in PB.cut(p, "French", prose + "\n⟦MARGIN: Note.⟧")
    assert "doublé and dédoublé" in PB.cut(p, "French", prose + " Il double.")
    assert "4b. Names" in PB.cut(p, "French", "M. de La Forge pare.")
    assert "bretteur, spadassin" not in cut
    assert "bretteur, spadassin" in PB.cut(p, "French", prose + " Un bretteur.")
    it = T.prompt_for_language("Italian")
    cut_it = PB.cut(it, "Italian", "Il tiratore para di terza e tira la botta. " * 6)
    assert "risposta, risposte" not in cut_it and "Maestro, every time" in cut_it
    assert "risposta, risposte" in PB.cut(it, "Italian", "Parata e risposta.")

def test_step_2_sends_the_targeted_prompt_unless_whole_is_asked():
    """2026-12-28: the targeted prompt is step 2's default (same quality as
    the whole prompt on 97 reviewed pages, room for new rules);
    TRANSLATION_PROMPT=whole goes back to the whole prompt where it fits."""
    import _translate as T
    import os
    if os.environ.get("TRANSLATION_PROMPT", "targeted").lower() != "whole":
        assert T.TARGETED_PROMPT is True

def test_distinct_figures_drops_copies_of_one_record():
    """2026-12-29: step 1 sometimes records one picture twice (André scans
    26 and 377, Vauresmont 115); the English-only PDF printed the caption
    twice. Copies go (the decided one wins); two pictures sharing a label but
    captioned apart stay (Dubois scan 104)."""
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return
    R = importlib.import_module("_render")
    D = R.distinct_figures
    v = [{"caption": "Attaque au ventre, esquive et riposte à la tête"},
         {"caption": "Attaque au ventre, esquive et riposte à la tête."}]
    assert len(D(v)) == 1
    a = [{"caption": "Fig. 42. — Tiré de Tristan et Iseult (Man. Fr. XIVe siècle) Bibl. Nat.", "decided": True},
         {"caption": "Fig. 42. — Tiré de Tristan et Iseult (Man. Fr. XIV\\textsuperscript{e} siècle) Bibl. Nat. 21."}]
    assert D(a) == a[:1]
    assert D(list(reversed(a))) == a[:1]
    d = [{"caption": "BADIGEON (le duel dans les 24 heures)."}, {"caption": "Fig. 56bis (en haut)"},
         {"caption": "Fig. 56bis (en bas)"}]
    assert D(d) == d
    assert D([{"caption": ""}, {"caption": ""}]) == [{"caption": ""}, {"caption": ""}]


def test_figure_number_check_skips_a_doubled_record():
    """2026-12-30: André scan 377 has two records of its one Fig. 42 picture;
    once scan 378 got its Fig. 43 / 44 captions the report read the numbers
    42, 42, 43 and flagged a misread. The check reads the records the PDF
    prints (distinct_figures), so the copy is not a second Fig. 42; a real
    out-of-order number is still flagged."""
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return
    import quality_report as Q
    cap = "Fig. 42. — Tiré de Tristan et Iseult (Man. Fr. XIVe siècle) Bibl. Nat."
    en = "Fig. 42. — Taken from <i>Tristan et Iseult</i> (Man. Fr., 14th century) Bibl. Nat."
    figs = {"375": [{"caption": "Fig. 41.", "caption_en": "Fig. 41."}],
            "376": [{"caption": cap, "caption_en": en, "decided": True}, {"caption": cap, "caption_en": en}],
            "377": [{"caption": "Fig. 43.", "caption_en": "Fig. 43."}, {"caption": "Fig. 44.", "caption_en": "Fig. 44."}]}
    tr = [""] * 380
    assert not [x for x in Q.english_only_issues(tr, figs, {}) if x[2] == "caption"]
    figs["376"] = [{"caption": "Fig. 47.", "caption_en": "Fig. 47."}]
    assert [x for x in Q.english_only_issues(tr, figs, {}) if x[2] == "caption"]

def test_caption_line_note_skips_a_line_step_3_takes_for_the_caption():
    """2026-12-30: Masiello 1902 saber pdf 97 -- «Cut to the inside face.» is
    a line of the text and the plate's caption; step 3 takes the line for the
    caption (caption_paras) and draws it once, but the report noted that it
    "may print twice". The note now asks the same question step 3 does; a
    line step 3 does not take still gets the note, and with no scan to ask
    the answer is no."""
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401  (_render needs it)
    except ImportError:
        return
    import quality_report as Q
    body = ("§ 41. — Straight cut to the inside face.\n\nThe straight cut to the inside face is delivered "
            "in one tempo only and from the following positions, which are listed below in order:\n\n"
            "Cut to the inside face.\n\n    a) from one's own invitation of terza or from one's own parry.")
    tr = [""] * 96 + [body]
    figs = {"96": [{"kind": "inset", "caption": "Sciabolata alla figura interna", "caption_en": "Cut to the inside face"}]}
    notes = lambda f: [x for x in Q.english_only_issues(tr, figs, {}, f) if x[2] == "caption"]
    assert notes(None) and notes(lambda i, c: False)
    assert not notes(lambda i, c: i == 96 and c == "Cut to the inside face")
    assert Q.caption_drawn_once("/nonexistent", tr, [""] * 97, figs, 96, "Cut to the inside face") is False

def test_bold_section_heading_where_the_text_layer_placed_the_row():
    """2026-12-29: in a bold_headings book a «§ N. — Title.» line the scan's
    text layer placed (centre, indent, flush) was set as plain running text
    (Masiello 1902 saber § 34, § 42, § 150; Masiello 1887 § 26, § 41, § 165).
    It is a heading like the unplaced ones; a row set flush right is not."""
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    R = importlib.import_module("_render")
    body = "\nThe lunge is executed in one tempo from the guard, extending the arm."
    try:
        R.BOLD_SECTIONS = True
        for mark in ("\x07", "\x03", "\x04"):
            out = [ln for ln in R.layout(mark + "§ 34. — Lunge with the drive of the left foot back." + body,
                                         400, 10, paras="indented", centre=True) if not ln.gap]
            assert out[0].spans[-1][1] & 2, mark                          # bold title
            assert not any(i & 2 for _, i in out[-1].spans)              # its text: roman
    finally:
        R.BOLD_SECTIONS = False


def test_caption_match_takes_the_closest_paragraph():
    """2026-12-29: the § heading over a picture read like its caption
    («§ 27. — Molinello di testa a destra.» over «Molinello di testa a
    destra.», Masiello 1902 saber pdf 69) and, coming first, was taken for
    it: the heading was drawn as the caption and the caption line stayed in
    the text. The closest paragraph is the caption."""
    import json, tempfile, os
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf as fitz
    except ImportError:
        return
    import _layout
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/intermediate")
        boxes = [["picture", 0.96, [0.25, 0.46, 0.79, 0.72]], ["caption", 0.8, [0.35, 0.73, 0.57, 0.74]]]
        json.dump({"pages": {"0": {"boxes": boxes}}}, open(f"{d}/intermediate/layout.json", "w"))
        doc = fitz.open()
        pg = doc.new_page(width=400, height=1000)
        pg.insert_text((90, 360), "§ 27. — Molinello di testa a destra.", fontsize=9)
        pg.insert_text((140, 737), "Molinello di testa a destra.", fontsize=9)
        src = ("§ 27. — Molinello di testa a destra.\n\nDalla parata di quarta in due tempi:\n\n"
               "![Molinello di testa a destra](x.png)\n\nMolinello di testa a destra.\n\n1.º si aumenterà la supinazione.")
        en = ("§ 27. — <i>Molinello</i> of the head to the right.\n\nFrom the parry of quarta in two tempi:\n\n"
              "<i>Molinello</i> of the head to the right.\n\n1.º the supination will be increased.")
        assert _layout.caption_paras(en, src, pg, d, 0, [boxes[0][2]]) == {0: (2,)}


def test_caption_copies_in_margin_notes_and_label_lines_go():
    """2026-12-29: a picture's caption the OCR also set as a margin note or a
    «Fig. N. — …» line was drawn again beside the caption under the picture
    (Tiboldi pdf 41, André pdf 27). A heading that only reads like a caption
    stays: the book may print both."""
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    R = importlib.import_module("_render")
    t = ("⟦MARGIN: Fig. 17. — Parry of <i>terza</i>.⟧\n\n⟦MARGIN: Fig. 16. — Parry of <i>quarta</i>.⟧\n\n"
         "65. — REQUIREMENTS.\n\nFor the parry …\n\nFig. 16. — Parry of <i>quarta</i>.\n\n"
         "Fig. 17. — Parry of <i>terza</i>.\n___FOOTNOTES___\n(1) A note.")
    assert R.drop_caption_copies(t, ["Parry of <i>terza</i>.", "Parry of <i>quarta</i>."]) == \
        "65. — REQUIREMENTS.\n\nFor the parry …\n___FOOTNOTES___\n(1) A note."
    a = "⟦MARGIN: Fig. 4. — Mr. Camille Prévost. — Position of the lunge.⟧\n\nTo break ground"
    assert R.drop_caption_copies(a, ["Fig. 4. — Mr. Camille Prévost. — Position of the lunge."]) == "To break ground"
    h = "The Guard.\n\nOne stands thus."
    assert R.drop_caption_copies(h, ["The Guard."]) == h
    assert R.drop_caption_copies(t, []) == t
    # the copy with the figure label is the printed caption: it replaces
    # step 1's unlabelled one (André pdf 31)
    lab = {}
    e = "Text.\n\nFig. 6. — The engagement. Engagement in quarte (1).\n\nMore."
    assert R.drop_caption_copies(e, ["The engagement. engagement in quarte (1)."], lab) == "Text.\n\nMore."
    assert lab == {0: "Fig. 6. — The engagement. Engagement in quarte (1)."}
    lab = {}
    R.drop_caption_copies(t, ["Parry of <i>quarta</i>.", "Parry of <i>terza</i>."], lab)
    assert lab == {0: "Fig. 16. — Parry of <i>quarta</i>.", 1: "Fig. 17. — Parry of <i>terza</i>."}


def test_page_with_two_captioned_pictures_takes_a_caption_list():
    """2026-12-29: [pages.N] caption sets the page's first picture only, so a
    page with two captioned pictures printed the second wrong (Vauresmont
    pdf 57: the mask under "Jacket. Mask."; André pdf 379: Fig. 44 without
    its label). [pages.N] captions / captions_en set each picture in reading
    order; records are added when step 1 recorded fewer."""
    sys.path.insert(0, str(_PIPELINE))
    import _overrides as O
    fm = {"55": [{"kind": "inset", "caption": "Veste.", "decided": True, "caption_en": "Jacket."},
                 {"kind": "plate", "caption": "Veste. Masque.", "caption_en": "Jacket. Mask."}],
          "377": []}
    ov = {"pages": {56: {"captions": ["Veste.", "Masque."], "captions_en": ["Jacket.", "Mask."]},
                    378: {"captions": ["Fig. 43.", "Fig. 44."]}}}
    changed, need = O.apply_captions(fm, ov)
    assert [f["caption"] for f in fm["55"]] == ["Veste.", "Masque."]
    assert [f["caption_en"] for f in fm["55"]] == ["Jacket.", "Mask."]
    assert all(f["decided"] for f in fm["55"] + fm["377"])
    assert [f["caption"] for f in fm["377"]] == ["Fig. 43.", "Fig. 44."]
    assert need == [378]            # no English given: step 2 translates them
    assert O.apply_captions(fm, {"pages": {56: ov["pages"][56]}}) == (0, [])


def test_report_names_a_note_whose_mark_is_missing():
    """2026-12-30: a note no text calls passed unseen: the mark lost in
    translation (Cordelois pdf 98 «riposter¹»), missed or misread by the OCR
    (Descalzi pdf 34 "(1)" read as "(4)")."""
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    import quality_report as Q
    F = "\n\n___FOOTNOTES___\n"
    lost = lambda tr, extra=None: [(i, k) for i, k, _ in Q.notes_without_mark(tr, extra)]
    assert lost(["Parry to riposte by a cut-over." + F + "\u00b9 The riposte is an attack."]) == [(0, "1")]
    assert lost(["Parry to riposte\u00b9 by a cut-over." + F + "\u00b9 The riposte is an attack."]) == []
    assert lost(["The King of Sardinia (4), superior (2)." + F + "(1) A Count. (2) See Plate 2."]) == [(0, "1")]
    # notes run on in one line; a reference with a number inside a note is no note
    assert Q.book_notes("(1) See \u00a7 7. (2) Note 5 (on page 13). (3) End.") == \
        [("1", "See \u00a7 7. (2) Note 5 (on page 13). (3) End."), ("2", "Note 5 (on page 13). (3) End."), ("3", "End.")]
    assert lost(["Great cuts, of the thrusts (3), wood (1)." + F + "(1) Travels. (2) Saber. (3) Thrust."]) == [(0, "2")]
    # notes set "1. ...", "1 ..." or "\u00b9. ..." (Edom, Jacob, Cordelois pdf 279)
    assert lost(["105 centimeters\u00b9;" + F + "\u00b9. The grip."]) == []
    assert lost(["Change the engagement 1, parry." + F + "1 I always recommend."]) == [(0, "1")]
    # called in the page's table, or in another note
    assert lost(["[[TABLE]]" + F + "(1) Firm-footed."], {0: "<td>feint (1)</td>"}) == []
    assert lost(["Text (1)." + F + "(1) Tancredi (*), stronger.\n(*) See Tasso."]) == []
    # a joined sentence takes its mark to the page before, over a blank page,
    # and through a run of pages (Florio pdf 49-51); the page at fault is named
    run = ["Barbarian (1).", "Enemies (1)." + F + "(1) Travels.", "Forms." + F + "(1) Murat."]
    assert lost(run) == []
    assert lost([run[0], "[Empty page]", run[2]]) == []
    assert lost(["None." + F + "(1) A.", "One (1)." + F + "(1) B.", "Two (1)." + F + "(1) C."]) == [(0, "1")]



def test_split_sentence_joined_over_a_marked_note():
    """2026-12-30: a sentence split over the page turn stayed in halves when
    the page's note was marked "\u00b9" or "(*)" instead of "(1)": Cordelois
    pdf 251 \u00abaux habi-\u00bb | \u00abtudes contract\u00e9es\u00bb, 27 of its pages."""
    import importlib
    sys.path.insert(0, str(_PIPELINE))
    T = importlib.import_module("_ocr_text")
    for mark in ("(1)", "\u00b9", "(*)", "*)", "*"):
        p = [{"body": f"Answer.\n\nIt depends on the habi-\n\n{mark} See page 110.", "page_raw": "1"},
             {"body": "tudes contracted in bouts, often repeated. The next one.", "page_raw": "2"}]
        assert T.join_split_sentences(p) == 1, mark
        assert "habitudes contracted" in p[0]["body"] + p[1]["body"], (mark, p)
        assert p[0]["body"].endswith(f"{mark} See page 110."), (mark, p)
    # a "* * *" break is no note
    assert not T._FOOTNOTE_BLOCK.search("Text.\n\n* * * more")


def test_report_names_a_note_left_in_the_text():
    """2026-12-30: Florio's notes "(a)", Marchionni pdf 300 and Andr\u00e9 pdf 298
    printed in the text; and a line of text filed as the rest of a note
    (Grisier pdf 492), or the rest of a note whose beginning is in the text."""
    sys.path.insert(0, str(_PIPELINE))
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    import quality_report as Q
    F = "\n\n___FOOTNOTES___\n"
    left = lambda t: [k for _, k, _ in Q.notes_in_text([t])]
    assert left("SECOND TABLE (a)\n\nText.\n\n(a) The reader will understand.") == ["a"]
    assert left("Cut over the point (1) from terza.\n(1) Vulgarly called <i>Coup\u00e9</i>.") == ["1"]
    # a numbered list nothing calls; letters of a figure at a line's head; a catalogue
    assert left("Three rules:\n(1) First.\n(2) Second.") == []
    assert left("Feint to the Flank (d), hit\n(d), and in guard parry.") == []
    assert left("Titles marked * are in print.\n* COLLECTION of buildings.") == []
    carried = lambda tr: [i for i, _ in Q.carried_without_note(tr)]
    assert carried(["The skilled masters.", "We do not." + F + "\u2026 followed the theories (1)."]) == [1]
    assert carried(["Text (1)." + F + "(1) A note that runs", "[Empty page]", "Text." + F + "\u2026 on."]) == []


def test_report_names_a_table_the_ocr_read_wrongly():
    """2026-12-30: Edom pdf 376 printed "mais quarte," some 700 times in a
    table cell; some fifty right-hand pages of Masiello's 1902 synoptic tables
    had lost or merged rows the numbered left-hand page still had; none was
    in the review report."""
    sys.path.insert(0, str(_PIPELINE))
    import quality_report as Q
    row = lambda *c: "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"
    tab = lambda *r: "<table><tr><th>No.</th></tr>" + "".join(r) + "</table>"
    left = lambda ns: tab(*(row(n, "<i>terza</i>") for n in ns))
    right = lambda n: tab(*(row("cut to the head", "arm above") for _ in range(n)))
    T = "[[TABLE]]"
    f = lambda tr, **en: Q.table_faults(tr, {k[1:]: {"en": [v]} for k, v in en.items()})
    assert f([T, T], p0=left(range(14, 20)), p1=right(6)) == []
    assert [i for i, _ in f([T, T], p0=left(range(14, 20)), p1=right(4))] == [1]
    # the page edit is what counts, not the table it replaced
    assert f([T, right(6)], p0=left(range(14, 20)), p1=right(4)) == []
    # a table two pages on, or under running text of its own numbering: no pair
    assert f([T, "Text.", T], p0=left(range(1, 7)), p2=right(3)) == []
    assert [i for i, _ in f([T], p0=left([242, 243, 214, 245, 246, 247]))] == [0]
    assert f([T], p0=left([3, 9, 1, 12, 7, 5])) == []           # scores, not row numbers
    assert [i for i, _ in f([T], p0=tab(row("a", "but quarte, " * 30)))] == [0]
    assert f([T], p0=tab(row("to the arm, to the head, to the arm, to the flank"))) == []


if __name__ == "__main__":
    sys.exit(_run_plain())
