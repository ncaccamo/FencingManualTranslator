# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Nicholas A. Caccamo
"""The targeted prompt (TRANSLATION_PROMPT=targeted): each page gets the
general rules it needs and the term entries whose words are on it.

The page prompt (_glossary_table.page_prompt) already cuts rules 3 / 3b
down to the page's term entries. This module also leaves out the parts of
the other rules that are tied to words or a layout the page does not have
(a drill layout, a glossary page, margin notes, the German kept terms…),
as listed in prompt_blocks.toml. The prompt files are not changed: the
whole prompt is still what step 2 sends by default.

Why (2026-12-28): the French prompt had reached 27,500 characters, the
model was ignoring rules, and a page could add only ~330 characters before
the whole prompt no longer fitted the 8,192 window.
"""
import os
import re
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "prompt_blocks.toml")
_CACHE = {}


def load(path: str = TABLE) -> list:
    if path not in _CACHE:
        with open(path, "rb") as fh:
            blocks = tomllib.load(fh).get("block", [])
        seen = set()
        for b in blocks:
            for k in ("id", "lang", "start", "end", "when"):
                if not b.get(k):
                    raise ValueError(f"{path}: block {b.get('id', '?')} has no {k}")
            if b["id"] in seen:
                raise ValueError(f"{path}: block id {b['id']} twice")
            seen.add(b["id"])
            b["_re"] = re.compile(b["when"])
        _CACHE[path] = blocks
    return _CACHE[path]


def span(prompt: str, block: dict):
    """(start, end) of the block in `prompt`, or None when its start is not
    there exactly once or its end does not follow it."""
    if prompt.count(block["start"]) != 1:
        return None
    i = prompt.index(block["start"])
    j = prompt.find(block["end"], i)
    return None if j < 0 else (i, j + len(block["end"]))


def applies(block: dict, lang: str) -> bool:
    return block["lang"] in ("both", lang)


def unneeded(lang: str, text: str, blocks: list = None) -> list:
    """The blocks of `lang` this page does not need."""
    blocks = load() if blocks is None else blocks
    return [b for b in blocks if applies(b, lang) and not b["_re"].search(text or "")]


def cut(prompt: str, lang: str, text: str, blocks: list = None) -> str:
    """`prompt` without the blocks the page does not need. A block not found
    in the prompt stays in (the test suite flags it)."""
    spans = sorted(s for s in (span(prompt, b) for b in unneeded(lang, text, blocks)) if s)
    out, k = [], 0
    for a, b in spans:
        if a < k:               # overlapping blocks: skip the inner one
            continue
        out.append(prompt[k:a])
        k = b
    out.append(prompt[k:])
    return "".join(out)
