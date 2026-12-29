#!/usr/bin/env python3.12
"""Residual template-leak and stray-code repair for the EN themes.

Three measured defect classes (docs/translation-audit-findings.md 3.4):

1. ``"RU" ... Translation: "EN"`` pairs spliced into the English theme
   (29 themes, 2 digests, 56 pairs).  The English gloss is kept, the Russian
   half and the ``Translation:`` label are dropped:
   - bullet shape:   ``*   "RU"\n    *   Translation: "EN"`` -> ``"EN"``
   - guillemet shape: ``*   «RU»\n    Translation: "EN"``   -> ``"EN"``
   - blockquote:     ``> RU\n>\n> Translation: EN``         -> ``EN``
   The RU half is NOT duplicated into the quote pool: in 32a3bec421 both
   glosses already exist as pool quotes, and 6924bbfb1d's RU halves are
   transcript fragments whose verbatim form the summary pipeline does not
   track (the same reason their glosses never trip the quote verifier).

2. Stray theme codes left in the English heading or tail (3 themes):
   ``## К9: ...`` -> ``...``, a trailing ``K99 (in the context of ...)``
   line and a trailing bare ``Q9`` are dropped with their blank line.

3. A Cyrillic homoglyph inside the English word "Quotes"
   (``Quотes`` with a Cyrillic о, 13 themes) -> ``Quotes``.

Idempotent: a second pass reports zeros.

Usage:
    python3.12 scripts/repair/fix_template_leaks.py [--dry-run]
    python3.12 scripts/repair/fix_template_leaks.py --snapshot docs/audit-snapshot-2026-12-28.json.gz
"""
import argparse
import gzip
import json
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

SNAPSHOT = REPO_ROOT / "docs" / "audit-snapshot-2026-12-28.json.gz"

# 1. Translation-pair splices (ru half + label + en gloss) -> en gloss alone.
#    Quoted shapes: "*   "RU"\n    *   Translation: "EN"", "*   «RU»\n
#    Translation: "EN"", bare ""RU"\nTranslation: "EN"".  The label is required
#    in all of them (see _BQ_PAIR_RE for the unquoted blockquote pair).
_PAIR_RE = re.compile(
    r'(?:"[^"\n]{10,}"|\u00ab[^\n]{10,}\u00bb)\n'   # ru half on its own line
    r'[ \t]*(?:\*[ \t]+|>\s*\n[ \t]*>?[ \t]*)?'   # optional bullet or quote marker
    r'Translation:[ \t]*'           # label (required — distinguishes pairs)
    r'(?P<gloss>"[^"\n]{2,}")'      # quoted en gloss
)

# Blockquote shape: unquoted ru paragraph, label, unquoted en gloss.
#   > RU text
#   >
#   > Translation: EN text
_BQ_PAIR_RE = re.compile(
    r'^[ \t]*>[ \t]*(?P<ru>[^\n]{10,})\n'
    r'[ \t]*(?:>[ \t]*\n)?'
    r'[ \t]*>[ \t]*Translation:[ \t]*(?P<gloss>[^\n]+)',
    re.MULTILINE,
)

# 2a. heading code: "## К9: Title" -> "Title"
_HEADING_CODE_RE = re.compile(r"^##\s+[QKК]\d{1,3}:\s*", re.MULTILINE)
# 2b. tail codes: "\n\nK99 (…)" / "\n\nQ9" at the very end
_TAIL_CODE_RE = re.compile(r"\n\s*\n(?:[QKК]\d{1,3}(?:\s*\([^)]*\))?)\s*$")

# 3. Cyrillic homoglyph in "Quотes"
_HOMOGLYPH_RE = re.compile("Quотes")  # Cyrillic o+т inside "Quotes"


def repair_items(items):
    pairs = headings = tails = homoglyphs = 0
    for item in items:
        for theme in item.get("themes", []):
            en = theme.get("en", "")
            new, n = _PAIR_RE.subn(lambda m: m.group("gloss"), en)
            if n:
                en, pairs = new, pairs + n
            new, n = _BQ_PAIR_RE.subn(lambda m: m.group("gloss"), en)
            if n:
                en, pairs = new, pairs + n
            new, n = _HEADING_CODE_RE.subn("", en)
            if n:
                en, headings = new, headings + n
            new, n = _TAIL_CODE_RE.subn("", en)
            if n:
                en, tails = new, tails + n
            new, n = _HOMOGLYPH_RE.subn("Quotes", en)
            if n:
                en, homoglyphs = new, homoglyphs + n
            if en != theme.get("en", ""):
                theme["en"] = en
    return pairs, headings, tails, homoglyphs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--snapshot", default=None,
                    help="gzip JSON snapshot to repair in place")
    args = ap.parse_args()
    path = pathlib.Path(args.snapshot) if args.snapshot else SNAPSHOT

    snap = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
    items = snap["items"]
    pairs, headings, tails, hom = repair_items(items)
    print(f"digests={len(items)} pair_splices={pairs} "
          f"heading_codes={headings} tail_codes={tails} homoglyphs={hom}")
    if not args.dry_run and (pairs or headings or tails or hom):
        path.write_bytes(gzip.compress(
            json.dumps(snap, ensure_ascii=False).encode("utf-8")))
        print(f"wrote {path}")
    elif args.dry_run:
        print("(dry run — nothing written)")


if __name__ == "__main__":
    main()
