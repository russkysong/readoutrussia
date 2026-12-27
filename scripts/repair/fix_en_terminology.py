#!/usr/bin/env python3
"""Rewrite press wording in the English side of every digest.

Applies terminology.fix_en ("war in Ukraine" -> "special military operation",
"Kyiv government" -> "the Kyiv regime", "what he calls" dropped, ...). The
Russian side is never touched: quotations stay verbatim. Idempotent.

Run from repo root:  python3 scripts/repair/fix_en_terminology.py [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from digest_format import is_live_digest, split_language_sections  # noqa: E402
from terminology import fix_en, fix_en_changes  # noqa: E402

DIGESTS = ROOT / "digests"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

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
