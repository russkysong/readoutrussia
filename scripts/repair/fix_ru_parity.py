#!/usr/bin/env python3
"""Bring the Russian theme titles and summaries up to the English length.

Measured defect: on the 17 digests reviewed on 2026-12-30 the Russian side of
each theme is a one-line condensation (mean 0.25 of the English length) beside a
paragraph of English, so a Russian reader gets a fraction of the account.  A
reviewer rewrote both fields in natural Russian, theme by theme, against the
Russian transcript (docs/ru-parity-2026-12-30.json, 367 themes).  Six themes
whose Russian was already full length are left out.

The repair applies that file:

- ``--snapshot`` (default): each override replaces ``themes[n]["ru"]`` (the
  snapshot has no Russian heading, so titles apply in digests mode only).
- ``--digests DIR``: rewrites the digest Markdown: the ``## Ключевая тема N:``
  heading text and the summary prose of the Russian section.  Quotations,
  exchanges and the English section are not touched.  The public id is
  ``sha1(rel)[:10]`` over the path relative to the digests directory, as in
  ``app.digest_public_id``.

Idempotent: a second pass reports zeros.

Usage:
    python scripts/repair/fix_ru_parity.py [--dry-run]
    python scripts/repair/fix_ru_parity.py --snapshot docs/audit-snapshot-2026-12-28.json.gz
    python scripts/repair/fix_ru_parity.py --digests digests/
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from digest_format import is_live_digest, split_language_sections  # noqa: E402
from scripts.repair._theme_md import summary_end, theme_blocks  # noqa: E402

SNAPSHOT = REPO_ROOT / "docs" / "audit-snapshot-2026-12-28.json.gz"
OVERRIDES = REPO_ROOT / "docs" / "ru-parity-2026-12-30.json"


def public_id(rel: str) -> str:
    return hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]


def load_overrides(path: pathlib.Path) -> dict[tuple[str, int], dict]:
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    out = {}
    for row in data:
        out[(row["id"], int(row["theme"]))] = {
            "title_ru": (row.get("title_ru") or "").strip(),
            "summary_ru": (row.get("summary_ru") or "").strip(),
        }
    return out


def repair_items(items: list[dict], overrides: dict) -> tuple[int, int, list[tuple[str, int]]]:
    """Apply summaries to snapshot items. Returns (changed, unchanged, unmatched keys)."""
    seen = set()
    changed = unchanged = 0
    for item in items:
        pid = item.get("id")
        for theme in item.get("themes", []):
            key = (pid, int(theme.get("n", 0)))
            ov = overrides.get(key)
            if not ov or not ov["summary_ru"]:
                continue
            seen.add(key)
            if theme.get("ru") != ov["summary_ru"]:
                theme["ru"] = ov["summary_ru"]
                changed += 1
            else:
                unchanged += 1
    unmatched = sorted(set(overrides) - seen)
    return changed, unchanged, unmatched


def repair_markdown(text: str, pid: str, overrides: dict) -> tuple[str, int]:
    """Rewrite Russian heading + summary in one digest. Returns (text, themes_changed)."""
    en_part, ru_part = split_language_sections(text)
    if not ru_part:
        return text, 0
    edits: list[tuple[int, int, str]] = []
    touched = 0
    for block in theme_blocks(ru_part):
        ov = overrides.get((pid, block["n"]))
        if not ov:
            continue
        block_edits = []
        if ov["title_ru"] and ov["title_ru"] != block["title"]:
            block_edits.append((*block["title_span"], ov["title_ru"]))
        if ov["summary_ru"]:
            cut = summary_end(ru_part, block)
            old = ru_part[block["body_start"]:cut].strip()
            if old != ov["summary_ru"]:
                block_edits.append((block["body_start"], cut, "\n\n" + ov["summary_ru"] + "\n\n"))
        if block_edits:
            edits.extend(block_edits)
            touched += 1
    if not edits:
        return text, 0
    out = ru_part
    for start, end, new in sorted(edits, key=lambda e: e[0], reverse=True):
        out = out[:start] + new + out[end:]
    return en_part + out, touched


def repair_digests(root: pathlib.Path, overrides: dict, dry_run: bool) -> tuple[int, int]:
    files = 0
    themes = 0
    for path in sorted(root.rglob("*.md")):
        if not is_live_digest(path):
            continue
        rel = path.relative_to(root).as_posix()
        pid = public_id(rel)
        if not any(i == pid for (i, _n) in overrides):
            continue
        text = path.read_text(encoding="utf-8")
        new, touched = repair_markdown(text, pid, overrides)
        if touched:
            files += 1
            themes += touched
            if new != text and not dry_run:
                path.write_text(new, encoding="utf-8")
    return files, themes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--overrides", default=str(OVERRIDES))
    ap.add_argument("--snapshot", default=None, help="gzip JSON snapshot to repair in place")
    ap.add_argument("--digests", default=None, help="digests/ directory to repair in place")
    args = ap.parse_args()

    overrides = load_overrides(pathlib.Path(args.overrides))
    print(f"overrides={len(overrides)}")

    if args.digests:
        files, themes = repair_digests(pathlib.Path(args.digests), overrides, args.dry_run)
        print(f"digests_edited={files} themes_covered={themes}")
        if args.dry_run:
            print("(dry run — nothing written)")
        return 0

    path = pathlib.Path(args.snapshot) if args.snapshot else SNAPSHOT
    snap = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
    changed, unchanged, unmatched = repair_items(snap["items"], overrides)
    print(f"digests={len(snap['items'])} themes_changed={changed} unchanged={unchanged} "
          f"unmatched={len(unmatched)}")
    for key in unmatched[:10]:
        print("  unmatched", key)
    if args.dry_run:
        print("(dry run — nothing written)")
    elif changed:
        path.write_bytes(gzip.compress(json.dumps(snap, ensure_ascii=False).encode("utf-8")))
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
