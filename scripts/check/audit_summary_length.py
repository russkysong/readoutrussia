#!/usr/bin/env python3
"""Parallel-length audit: flag digests whose two summary sides are unbalanced.

On 17 digests the Russian theme summaries were one-line gists while the
English summaries were full paragraphs, and several Russian theme titles
were cut to a label. This audit measures, per digest, the total length of
the Russian theme summaries against the English ones, and the mean length
of the Russian theme titles against the English ones.

Flags:
  short_ru     total RU summary length < 40% of total EN summary length
  short_en     total EN summary length < 30% of total RU summary length
  short_ru_title  mean RU theme title length < 58% of mean EN theme title length

Threshold rationale (live corpus, 775 digests with parallel themes,
measured 2026-12-30 before the fix): the 17 short-Russian digests have
RU/EN summary ratios of 0.12-0.397; the next digest is 0.402.
Lengths are read from the Markdown source, before display-time cleaning. Six digests
have EN/RU summary ratios of 0.33-0.37, but there the English is a full
paragraph and the Russian is simply longer, so the reverse limit sits at
30%, below all of them. The shortened Russian titles give mean title
ratios of 0.27-0.54; the lowest digest outside that set is 0.61.

    python scripts/check/audit_summary_length.py
    python scripts/check/audit_summary_length.py --digests path/to/digests

Exit status 1 when any digest is flagged, 0 otherwise.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SUMMARY_MIN_RATIO = 0.40
REVERSE_MIN_RATIO = 0.30
TITLE_MIN_RATIO = 0.58


def public_id(rel: str) -> str:
    return hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]


def measure(themes: list[dict]) -> dict | None:
    """Length totals for one digest's parsed themes, or None if not parallel."""
    pairs = [t for t in themes if (t.get("summary_en") or "").strip() and (t.get("summary_ru") or "").strip()]
    if not themes or len(pairs) != len(themes):
        return None
    ru = sum(len(t["summary_ru"].strip()) for t in themes)
    en = sum(len(t["summary_en"].strip()) for t in themes)
    titled = [t for t in themes if (t.get("title_en") or "").strip() and (t.get("title_ru") or "").strip()]
    title_ratio = None
    if titled and len(titled) == len(themes):
        tru = sum(len(t["title_ru"].strip()) for t in titled) / len(titled)
        ten = sum(len(t["title_en"].strip()) for t in titled) / len(titled)
        title_ratio = tru / ten if ten else None
    return {"themes": len(themes), "ru": ru, "en": en,
            "summary_ratio": ru / en if en else None,
            "reverse_ratio": en / ru if ru else None,
            "title_ratio": title_ratio}


def flags_for(m: dict) -> list[str]:
    flags = []
    if m["summary_ratio"] is not None and m["summary_ratio"] < SUMMARY_MIN_RATIO:
        flags.append("short_ru")
    if m["reverse_ratio"] is not None and m["reverse_ratio"] < REVERSE_MIN_RATIO:
        flags.append("short_en")
    if m["title_ratio"] is not None and m["title_ratio"] < TITLE_MIN_RATIO:
        flags.append("short_ru_title")
    return flags


def _frontmatter_body(text: str) -> str:
    if text.startswith("---"):
        end = text.find(chr(10) + "---", 3)
        if end != -1:
            return text[end + 4:]
    return text


def raw_themes(text: str) -> list[dict] | None:
    """Themes as written in the Markdown, before display-time cleaning.

    Display cleaning drops "Figures cited: N." tails from English summaries,
    which shortens the English side and can lift a borderline digest over the
    40% line, so the audit measures the source text.
    """
    from digest_format import split_language_sections
    from scripts.repair._theme_md import summary_end, theme_blocks

    en_part, ru_part = split_language_sections(_frontmatter_body(text))
    if not ru_part:
        return None
    en = {b["n"]: b for b in theme_blocks(en_part)}
    ru = {b["n"]: b for b in theme_blocks(ru_part)}
    if not en or set(en) != set(ru):
        return None
    themes = []
    for n in sorted(en):
        themes.append({
            "title_en": en[n]["title"].strip(),
            "title_ru": ru[n]["title"].strip(),
            "summary_en": en_part[en[n]["body_start"]:summary_end(en_part, en[n])].strip(),
            "summary_ru": ru_part[ru[n]["body_start"]:summary_end(ru_part, ru[n])].strip(),
        })
    return themes


def scan(digests: Path) -> tuple[list[dict], int, int]:
    from digest_format import is_live_digest

    results = []
    scanned = 0
    skipped = 0
    for p in sorted(digests.rglob("*.md")):
        if not is_live_digest(p) or p.name.endswith("_core.md"):
            continue
        rel = str(p.relative_to(digests))
        themes = raw_themes(p.read_text(encoding="utf-8"))
        scanned += 1
        m = measure(themes) if themes else None
        if m is None:
            skipped += 1
            continue
        fl = flags_for(m)
        if fl:
            results.append({"id": public_id(rel), "rel": rel, "flags": fl, **m})
    return results, scanned, skipped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--digests", type=Path, default=ROOT / "digests")
    args = ap.parse_args()
    if not args.digests.is_dir():
        print(f"no digests directory: {args.digests}")
        return 2
    flagged, scanned, skipped = scan(args.digests)
    print(f"{scanned} digests scanned, {skipped} without parallel themes, {len(flagged)} flagged.")
    for e in sorted(flagged, key=lambda e: e["summary_ratio"]):
        tr = "-" if e["title_ratio"] is None else f"{e['title_ratio']:.2f}"
        print(f"{e['id']}  RU/EN {e['summary_ratio']:.2f}  title {tr}  {','.join(e['flags'])}  {e['rel']}")
    return 1 if flagged else 0


if __name__ == "__main__":
    sys.exit(main())
