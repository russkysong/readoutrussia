#!/usr/bin/env python3
"""Quote-pool consistency: the same Russian quote must be glossed the same way everywhere.

The audit method's consistency check (translation-audit-method.md §4.8) at
corpus level. A digest is validated against itself, so nothing notices that
the same quotation is translated differently on another page — or that one
English gloss is reused for two different Russian quotes. The quote pool is
the shared asset: 20k+ distinct quotes, many quoted in several digests.

Three codes, all deterministic:
  repeat_quote      the same quote appears twice in one digest (same gloss —
                    filler, not emphasis; a different gloss is quote_gloss_drift)
  quote_gloss_drift the same Russian quote carries different English glosses
                    across the corpus (norm(): case/punctuation-insensitive)
  gloss_reused      one English gloss serves two different Russian quotes —
                    a repeated line or a mispairing; check which

Corpus sources (same pattern as audit_review_flags.py):
  --digests DIR     the pipeline's digests/*.md (default; absent here)
  --snapshot PATH   a docs/audit-snapshot-*.json from crawl_site_corpus.py

Also writes a markdown worklist (--report, default
docs/quote-pool-worklist.md) grouped per digest, sorted by flag count.

    python scripts/check/audit_quote_pool.py
    python scripts/check/audit_quote_pool.py --snapshot docs/audit-snapshot-2026-12-28.json.gz
    python scripts/check/audit_quote_pool.py --top 30
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.check.audit_review_flags import _digest_title, _read_text  # noqa: E402
from verify_quotes import norm  # noqa: E402

OUT = ROOT / "logs" / "quote_pool.tsv"


def scan_digest(item: dict) -> list[dict]:
    """Consistency flags for one snapshot digest {id, quotes:[[ru, en], ...]}."""
    rows = []
    seen: dict[str, str] = {}
    for ru, en in item.get("quotes", []):
        gloss = (en or "").strip()
        if not gloss:
            continue
        key = norm(ru)
        if key in seen:
            code = "repeat_quote" if norm(seen[key]) == norm(gloss) else "quote_gloss_drift"
            rows.append({"file": item["id"], "code": code,
                         "where": "intra", "detail": ru[:80]})
        else:
            seen[key] = gloss
    return rows


def scan_corpus(items: list[dict]) -> list[dict]:
    """Corpus-level flags: drift across digests, and reused glosses."""
    rows: list[dict] = []
    glosses: dict[str, dict[str, str]] = {}   # norm(ru) -> {gloss -> file}
    files_of: dict[str, set[str]] = {}
    for item in items:
        for ru, en in item.get("quotes", []):
            gloss = (en or "").strip()
            if not gloss:
                continue
            key = norm(ru)
            glosses.setdefault(key, {}).setdefault(gloss, item["id"])
            files_of.setdefault(key, set()).add(item["id"])
    for key, variants in glosses.items():
        if len(variants) > 1 and len(files_of[key]) > 1:
            names = sorted(variants)
            for gloss, file in variants.items():
                others = " | ".join(g[:60] for g in names if g != gloss)
                rows.append({"file": file, "code": "quote_gloss_drift",
                             "where": "cross", "detail": f"also: {others}"})
    by_gloss: dict[str, dict[str, tuple[str, str]]] = {}
    for item in items:
        for ru, en in item.get("quotes", []):
            gloss = (en or "").strip()
            if not gloss:
                continue
            by_gloss.setdefault(norm(gloss), {}).setdefault(
                norm(ru), (item["id"], ru))
    for variants in by_gloss.values():
        if len(variants) > 1:
            entries = list(variants.values())
            for i, (file, ru) in enumerate(entries):
                other_file, other_ru = entries[(i + 1) % len(entries)]
                # Each row names its own partner, never itself; when the
                # partner lives in the same digest, name the Russian quote.
                partner = other_file if other_file != file else other_ru[:60]
                rows.append({"file": file, "code": "gloss_reused",
                             "where": "cross",
                             "detail": f"same English gloss as quote first seen in {partner}"})
    return rows


def write_report(path: Path, rows: list[dict], titles: dict[str, str],
                 generated: str) -> None:
    """Group flags by digest into a markdown worklist, most-flagged first.

    Same shape as audit_review_flags.write_report: header with totals and
    generation date, then one section per digest ordered by flag count,
    bullets ``- <code> · <detail>`` (the quote-pool rows carry no position).
    """
    per_file: dict[str, list[dict]] = {}
    for r in rows:
        per_file.setdefault(r["file"], []).append(r)
    order = sorted(per_file, key=lambda f: (-len(per_file[f]), f))
    by_code = Counter(r["code"] for r in rows)
    lines = [f"# Quote-pool worklist — generated {generated}", ""]
    lines.append(f"{len(order)} digests flagged, {len(rows)} flags total: "
                 + ", ".join(f"{code} {by_code[code]}" for code in sorted(by_code)) + ".")
    for f in order:
        file_rows = per_file[f]
        lines += ["", f"### {titles.get(f) or f} (`{f}`)", ""]
        lines += [f"- {r['code']} · {r['detail']}" for r in file_rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=10, help="worst offenders per code")
    ap.add_argument("--digests", type=Path, default=ROOT / "digests")
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="audit-snapshot JSON from crawl_site_corpus.py instead of digests/")
    ap.add_argument("--report", type=Path, default=ROOT / "docs" / "quote-pool-worklist.md",
                    help="markdown worklist path (per-digest, sorted by flag count)")
    args = ap.parse_args()

    titles: dict[str, str] = {}
    if args.snapshot:
        snap = json.loads(_read_text(args.snapshot))
        items = snap["items"]
        titles = {item["id"]: item.get("title") or "" for item in items}
    else:
        from digest_format import extract_quote_pairs, is_live_digest, parse_bilingual
        items = []
        for p in sorted(args.digests.rglob("*.md")):
            if not is_live_digest(p):
                continue
            secs = parse_bilingual(_read_text(p), clean=False)
            quotes = [[q["ru"], q["en"]] for t in secs["en"].values()
                      for q in extract_quote_pairs("\n".join(
                          f'{q["ru"]}\n**Translation:** {q["en"]}' for q in t["quote_pairs"]),
                          clean=False)]
            items.append({"id": p.stem, "quotes": quotes})
            titles[p.stem] = _digest_title(_read_text(p))

    rows: list[dict] = []
    for item in items:
        rows += scan_digest(item)
    rows += scan_corpus(items)

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("file\tcode\twhere\tdetail\n" + "".join(
        f"{r['file']}\t{r['code']}\t{r['where']}\t{r['detail']}\n" for r in rows), encoding="utf-8")
    write_report(args.report, rows, titles, date.today().isoformat())

    by_code = Counter(r["code"] for r in rows)
    by_file = Counter(r["file"] for r in rows)
    print(f"{len(items)} digests scanned, {len(rows)} consistency flag(s): "
          f"repeat_quote {by_code['repeat_quote']}, quote_gloss_drift {by_code['quote_gloss_drift']}, "
          f"gloss_reused {by_code['gloss_reused']} (in {len(by_file)} digests).")
    for code in ("quote_gloss_drift", "gloss_reused", "repeat_quote"):
        hits = Counter(r["file"] for r in rows if r["code"] == code)
        if hits:
            print(f"{code} (worst digests):", dict(hits.most_common(args.top)))
    print(f"Full list: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())