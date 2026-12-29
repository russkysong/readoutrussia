#!/usr/bin/env python3
"""Rewrite press wording in the English side of every digest.

Applies terminology.fix_en ("war in Ukraine" -> "special military operation",
"Kyiv government" -> "the Kiev regime", "what he calls" dropped, ...). The
Russian side is never touched: quotations stay verbatim. Idempotent.

Run from repo root:  python3 scripts/repair/fix_en_terminology.py [--dry-run]

--snapshot PATH repairs an audit snapshot from crawl_site_corpus.py instead
of digests/: every theme title/summary and every quotation gloss is passed
through fix_en, and the repaired snapshot is written back (gzip when the
path ends in .gz). The snapshot is the corpus of record on machines that do
not own digests/, so the audit worklists regenerate from repaired text.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from digest_format import is_live_digest, split_language_sections  # noqa: E402
from terminology import fix_en, fix_en_changes  # noqa: E402

DIGESTS = ROOT / "digests"

# Sentence-initial framing adverbs: a capitalised "Notively, "/"Crucially, "/"Pointedly, "
# at the very start of a theme EN title or EN summary, or right after a sentence end
# (. ! ? , optionally followed by a closing quote). Mid-sentence adverbs stay, and
# all framing usage is untouched. Measured: 32 candidates, all in en theme fields.
_LEAD_MARKERS = re.compile(r"(?<!\w)(Notively|Crucially|Pointedly),\s+")
_SENT_END = re.compile(r'[.!?]["\u201d\u2019)\s]\s*$')


def trim_markers(text: str) -> tuple[str, int]:
    """Drop sentence-initial Notively/Crucially/Pointedly. Returns (text, dropped).

    Only at field start or after a sentence end; the next word is re-capitalized.
    "Pointedly: " (no comma) and mid-sentence uses are left alone. Idempotent.
    Splicing runs right-to-left so earlier match positions stay valid.
    """
    result = text
    dropped = 0
    for m in reversed(list(_LEAD_MARKERS.finditer(text))):
        if m.start() == 0 or _SENT_END.search(result[:m.start()]):
            rest = result[m.end():]
            result = result[:m.start()] + rest[:1].upper() + rest[1:]
            dropped += 1
    return result, dropped


def repair_snapshot_items(items: list[dict]) -> tuple[int, int, int]:
    """Apply fix_en + marker trim to one snapshot's English side, in place.

    Returns (digests changed, replacements, markers dropped). Theme titles and
    summaries are prose the pipeline wrote; quotation glosses are its
    translations of the Russian quotes. Both are house voice, both are
    repaired. The Russian theme text and the Russian quote text are never
    touched.
    """
    changed = replacements = markers = 0
    for item in items:
        touched = False
        for theme in item.get("themes") or []:
            for key in ("title", "en"):
                old = theme.get(key) or ""
                if not old:
                    continue
                new, dropped = trim_markers(old)
                markers += dropped
                new = fix_en(new)   # repairs land idempotently on rerun
                if new != old:
                    theme[key] = new
                    replacements += len(fix_en_changes(old)) + dropped
                    touched = True
        for quote in item.get("quotes") or []:
            if isinstance(quote, (list, tuple)) and len(quote) > 1:
                old = quote[1] or ""
                new = fix_en(old)   # repairs land idempotently on rerun
                if new != old:
                    quote[1] = new
                    replacements += len(fix_en_changes(old))
                    touched = True
        if touched:
            changed += 1
    return changed, replacements, markers


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="audit snapshot JSON (or .gz) from crawl_site_corpus.py "
                         "instead of digests/; the repaired snapshot replaces it")
    args = ap.parse_args()

    if args.snapshot is not None:
        raw = gzip.open(args.snapshot, "rb").read() if args.snapshot.suffix == ".gz" \
            else args.snapshot.read_bytes()
        snap = json.loads(raw.decode("utf-8"))
        changed, replacements, markers = repair_snapshot_items(snap["items"])
        if not args.dry_run:
            data = json.dumps(snap, ensure_ascii=False).encode("utf-8")
            if args.snapshot.suffix == ".gz":
                gzip.open(args.snapshot, "wb").write(data)
            else:
                args.snapshot.write_bytes(data)
        print(f"{changed} of {len(snap['items'])} digests changed, "
              f"{replacements} replacement(s) total ({markers} marker trim(s)"
              + (", dry run)" if args.dry_run else ")"))
        return

    files = changed = replacements = 0
    for path in sorted(DIGESTS.rglob("*.md")):
        if not is_live_digest(path):
            continue
        files += 1
        text = path.read_text(encoding="utf-8")
        en, ru = split_language_sections(text)
        new_en = fix_en(en)
        if new_en == en:
            continue
        changed += 1
        n = len(fix_en_changes(en))
        replacements += n
        print(f"{path.relative_to(ROOT)}: {n} replacement(s)")
        if not args.dry_run:
            path.write_text(new_en + ru, encoding="utf-8")

    print(f"{changed} of {files} digests changed, {replacements} replacement(s) total"
          + (" (dry run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
