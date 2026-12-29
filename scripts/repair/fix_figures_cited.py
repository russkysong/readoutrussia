#!/usr/bin/env python3
"""English theme artefacts: fact-list tails and the operation term's case.

Measured on the 2026-12-28 corpus snapshot (777 digests):

1. ``Figures cited: N.`` / ``Figures cited: 2017, 2018.`` — a number list a
   fact-checker step appended to the English summary (61 themes in 7 digests:
   e.g. "... — an objective trend. Figures cited: 7.").  It is not prose and
   never appears in the Russian summary.  The trailing sentence is dropped;
   a "Figures cited" that is not at the end is left alone.

2. Mid-heading capital in the operation term: "Diplomacy Reoriented; Special
   military operation as MFA Task" against 77 headings that keep the canonical
   lower-case form.  The term is lower-cased when it does not open the heading
   (terminology.fix_en_heading, also applied at display time).

Both are display-time normalisations as well, so a repaired snapshot and an
unrepaired digest read the same.

Usage:
    python scripts/repair/fix_figures_cited.py [--dry-run]
    python scripts/repair/fix_figures_cited.py --snapshot docs/audit-snapshot-2026-12-28.json.gz
    python scripts/repair/fix_figures_cited.py --digests digests/
"""
from __future__ import annotations

import argparse
import gzip
import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from digest_format import _FIGURES_TAIL, split_language_sections  # noqa: E402
from scripts.repair._theme_md import summary_end, theme_blocks  # noqa: E402
from terminology import fix_en_heading  # noqa: E402

SNAPSHOT = REPO_ROOT / "docs" / "audit-snapshot-2026-12-28.json.gz"


def strip_tail(text: str) -> str:
    """Drop a trailing "Figures cited: ..." sentence."""
    if not text:
        return text
    return _FIGURES_TAIL.sub("", text.strip()).strip()


def repair_items(items: list[dict]) -> tuple[int, int]:
    """(tails_stripped, titles_recased) over snapshot items; mutates in place."""
    tails = titles = 0
    for item in items:
        for theme in item.get("themes", []):
            en = theme.get("en", "")
            new = strip_tail(en)
            if new != en:
                theme["en"] = new
                tails += 1
            title = theme.get("title", "")
            new_title = fix_en_heading(title)
            if new_title != title:
                theme["title"] = new_title
                titles += 1
    return tails, titles


def repair_markdown(text: str) -> tuple[str, int, int]:
    """Strip tails and recase headings in the English section; returns (text, tails, titles)."""
    en_part, ru_part = split_language_sections(text)
    edits: list[tuple[int, int, str]] = []
    tails = titles = 0
    for block in theme_blocks(en_part):
        new_title = fix_en_heading(block["title"])
        if new_title != block["title"]:
            edits.append((*block["title_span"], new_title))
            titles += 1
        cut = summary_end(en_part, block)
        summary = en_part[block["body_start"]:cut]
        new_summary = strip_tail(summary)
        if new_summary != summary.strip():
            edits.append((block["body_start"], cut, "\n\n" + new_summary + "\n\n"))
            tails += 1
    if not edits:
        return text, 0, 0
    out = en_part
    for start, end, new in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + new + out[end:]
    return out + ru_part, tails, titles


def repair_digests(root: pathlib.Path, dry_run: bool) -> tuple[int, int, int]:
    files = tails = titles = 0
    for path in sorted(root.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        new, t1, t2 = repair_markdown(text)
        if t1 or t2:
            files += 1
            tails += t1
            titles += t2
            if new != text and not dry_run:
                path.write_text(new, encoding="utf-8")
    return files, tails, titles


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--snapshot", default=None, help="gzip JSON snapshot to repair in place")
    ap.add_argument("--digests", default=None, help="digests/ directory to repair in place")
    args = ap.parse_args()

    if args.digests:
        files, tails, titles = repair_digests(pathlib.Path(args.digests), args.dry_run)
        print(f"files_edited={files} figures_tails={tails} headings_recased={titles}")
        if args.dry_run:
            print("(dry run — nothing written)")
        return 0

    path = pathlib.Path(args.snapshot) if args.snapshot else SNAPSHOT
    snap = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
    tails, titles = repair_items(snap["items"])
    print(f"digests={len(snap['items'])} figures_tails={tails} headings_recased={titles}")
    if args.dry_run:
        print("(dry run — nothing written)")
    elif tails or titles:
        path.write_bytes(gzip.compress(json.dumps(snap, ensure_ascii=False).encode("utf-8")))
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
