"""Theme-block spans inside digest Markdown, for the repair scripts.

The digest writers read themes through ``digest_format``; the repair scripts
edit the same blocks in place.  These helpers return the character spans of
each ``## Key Theme N:`` / ``## Ключевая тема N:`` heading and of its summary
(the prose before the quote region or Key Exchange), so a repair can replace
the summary without touching quotations, exchanges or the next theme.
"""
from __future__ import annotations

import re

from digest_format import _EXCHANGE, _QUOTE_MARK

THEME_HEAD = re.compile(
    r'^(?P<lead>##\s+(?:Key Theme|Theme|Ключевая тема|Тема)\s+(?P<n>\d+)\s*:[ \t]*)'
    r'(?P<title>[^\n]*)$',
    re.M,
)
# Quote regions that do not start with "**" (bulleted / numbered quote lists).
_QUOTE_START = re.compile(
    r'^\s*(?:[-*]\s+)?(?:\*\*(?:Key Russian Quotes|Russian Quote|Quote|Цитата|Ключевые цитаты)'
    r'|(?:Ключевые цитаты|Цитата|Цитаты)\b|\d+\.\s+["«“])',
    re.M,
)
_MARKERS = (_QUOTE_MARK, _EXCHANGE, _QUOTE_START)


def theme_blocks(part: str) -> list[dict]:
    """[{"n", "title", "title_span", "body_start", "body_end"}] for one language section."""
    ms = list(THEME_HEAD.finditer(part))
    blocks = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(part)
        blocks.append({
            "n": int(m.group("n")),
            "title": m.group("title"),
            "title_span": m.span("title"),
            "body_start": m.end(),
            "body_end": end,
        })
    return blocks


def summary_end(part: str, block: dict) -> int:
    """Offset where the summary of *block* ends (start of exchange or quote region)."""
    body = part[block["body_start"]:block["body_end"]]
    cuts = [m.start() for rx in _MARKERS if (m := rx.search(body))]
    return block["body_start"] + min(cuts) if cuts else block["body_end"]
