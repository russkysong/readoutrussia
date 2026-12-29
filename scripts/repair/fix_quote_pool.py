#!/usr/bin/env python3
"""Repair the quote pool of an audit snapshot: one gloss per Russian quote.

Three deterministic repairs, all on items[].quotes ([[ru, en], ...]):

  (a) dedupe identical [ru, en] pairs within a digest — order-preserving,
      keep the first. Repeats are filler, not emphasis (audit method §4.8).
  (b) one gloss per RU quote: intra-digest keep the first-seen gloss;
      cross-digest keep the gloss of the first occurrence in snapshot order.
      Later variants are rewritten to match.
  (c) drop a truncated RU fragment when a fuller quote in the same digest
      already shares its gloss — a caption cut, not a quotation. Fragments
      and full quotes keep distinct glosses (the genuine ones stay).

The Russian side is never rewritten: only glosses change, fragments drop.
Idempotent; write-back is gzip-magic (not suffix), like the other repairs.

    python3 scripts/repair/fix_quote_pool.py --dry-run --snapshot docs/audit-snapshot-2026-12-28.json.gz
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.check.audit_review_flags import _read_text  # noqa: E402
from verify_quotes import norm  # noqa: E402


def repair_items(items: list[dict]) -> tuple[int, int, int]:
    """Apply (b) gloss unification, (a) dedupe, (c) fragment drop, in place.

    Returns (digests changed, pairs dropped, glosses rewritten). Idempotent:
    a second pass over the result reports all zeros.
    """
    canonical: dict[str, str] = {}   # norm(ru) -> first-seen gloss, snapshot order
    dropped = rewrote = changed = 0
    for item in items:
        touched = False
        quotes = [list(q) if isinstance(q, (list, tuple)) and len(q) >= 2
                  else q for q in (item.get("quotes") or [])]
        # (b): one gloss per RU quote — the first occurrence in snapshot
        # order wins. Runs first so gloss variants of a repeated RU collapse
        # and the repeat then dedupes as an identical pair.
        for pair in quotes:
            if not isinstance(pair, list) or len(pair) < 2 or not (pair[1] or "").strip():
                continue
            key = norm(pair[0])
            canon = canonical.get(key)
            if canon is None:
                canonical[key] = (pair[1] or "").strip()
            elif norm(canon) != norm(pair[1]):
                pair[1] = canon
                rewrote += 1
                touched = True
        # (a): order-preserving dedupe — with glosses unified, a repeated RU
        # key is an identical pair; keep the first.
        seen: set[str] = set()
        kept: list = []
        for pair in quotes:
            key = norm(pair[0]) if isinstance(pair, list) and len(pair) >= 2 else ""
            if key and key in seen:
                dropped += 1          # (a) identical pair
                touched = True
                continue
            if key:
                seen.add(key)
            kept.append(pair)
        quotes = kept
        # (c): drop a truncated RU fragment — a strict prefix of a fuller RU
        # in the same digest that already shares its gloss.
        drop: set[int] = set()
        for i, pair in enumerate(quotes):
            for j, other in enumerate(quotes):
                if i in drop or j in drop or i == j:
                    continue
                a = norm(pair[0]) if isinstance(pair, list) and len(pair) >= 2 else ""
                b = norm(other[0]) if isinstance(other, list) and len(other) >= 2 else ""
                if a and b and a != b and b.startswith(a) \
                        and norm(pair[1] or "") == norm(other[1] or ""):
                    drop.add(i)
                    break
        if drop:
            quotes = [q for i, q in enumerate(quotes) if i not in drop]
            dropped += len(drop)
            touched = True
        item["quotes"] = quotes
        if touched:
            changed += 1
    return changed, dropped, rewrote


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--snapshot", type=Path, required=True)
    args = ap.parse_args()

    snap = json.loads(_read_text(args.snapshot))
    changed, dropped, rewrote = repair_items(snap["items"])
    if not args.dry_run:
        data = json.dumps(snap, ensure_ascii=False).encode("utf-8")
        if args.snapshot.read_bytes()[:2] == b"\x1f\x8b":
            gzip.open(args.snapshot, "wb").write(data)
        else:
            args.snapshot.write_bytes(data)
    print(f"{changed} of {len(snap['items'])} digests changed, {dropped} duplicate/fragment "
          f"pair(s) dropped, {rewrote} gloss(es) rewritten"
          + (" (dry run)" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
