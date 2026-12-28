#!/usr/bin/env python3
"""Editorial-marker density: English analyst-voice markers per digest.

Audit finding 3.1: ~70 digests carry an English summary that is an
independent rewrite rather than a translation (the "no shared number"
population), and editorial markers — crucially, notably, framing,
pointedly, explicitly, 'the core irony', 'signature of' — are ~30x more
dense there. Corpus-level audit like the quote-pool scan: count marker
hits per digest over the snapshot, flag digests at or above a threshold
(default 2 hits), and write a ranked worklist. No contract change.

Threshold rationale (measured on docs/audit-snapshot-2026-12-28.json.gz,
7 markers, case-insensitive, theme title + EN summary): >=1 flags 191
digests, >=2 flags 132 — 42 of the audit's 145 no-shared-number digests
(0.32 precision) vs 54 of 191 (0.28 at >=1). The tighter list wins; one
stray "explicitly" is noise, two markers are a voice.

Corpus sources (same pattern as audit_review_flags.py):
  --digests DIR     the pipeline's digests/*.md (default; absent here)
  --snapshot PATH   a docs/audit-snapshot-*.json from crawl_site_corpus.py

    python scripts/check/audit_editorial_markers.py
    python scripts/check/audit_editorial_markers.py --snapshot docs/audit-snapshot-2026-12-28.json.gz
    python scripts/check/audit_editorial_markers.py --threshold 1
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.check.audit_review_flags import _digest_title, _read_text  # noqa: E402

# The audit's marker set (docs/translation-audit-findings.md §3.1) plus the
# two phrases the finding's examples name.
MARKERS = ["crucially", "notably", "framing", "pointedly", "explicitly",
           "the core irony", "signature of"]
_MARKER_RE = [(m, re.compile(rf"\b{re.escape(m)}\b", re.I)) for m in MARKERS]


def scan_digest(item: dict) -> dict:
    """Marker hits for one snapshot digest {id, themes:[{title, en, ru}]}."""
    hits: dict[str, int] = {}
    for theme in item.get("themes", []):
        text = ((theme.get("title") or "") + "\n" + (theme.get("en") or ""))
        for m, rx in _MARKER_RE:
            n = len(rx.findall(text))
            if n:
                hits[m] = hits.get(m, 0) + n
    return {"file": item["id"], "hits": sum(hits.values()), "markers": hits}


def flagged(entries: list[dict], threshold: int) -> list[dict]:
    """Digests at or above the hit threshold."""
    return [e for e in entries if e["hits"] >= threshold]


def write_report(path: Path, entries: list[dict], titles: dict[str, str],
                 generated: str, threshold: int, digests_scanned: int) -> None:
    """Ranked markdown list: id, title, hit count, matched markers."""
    order = sorted(entries, key=lambda e: (-e["hits"], e["file"]))
    lines = [f"# Editorial markers — generated {generated}", ""]
    lines.append(f"{digests_scanned} digests scanned, {len(order)} flagged with >= {threshold} "
                 f"marker hits (markers: {', '.join(MARKERS)}; case-insensitive, "
                 f"theme title + EN summary).")
    for e in order:
        matched = ", ".join(f"{m} x{n}" if n > 1 else m for m, n in sorted(e["markers"].items()))
        lines += ["", f"### {titles.get(e['file']) or e['file']} (`{e['file']}`)", ""]
        lines.append(f"- {e['hits']} hits · {matched}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--digests", type=Path, default=ROOT / "digests")
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="audit-snapshot JSON from crawl_site_corpus.py instead of digests/")
    ap.add_argument("--report", type=Path, default=ROOT / "docs" / "editorial-markers.md",
                    help="markdown ranked list path")
    ap.add_argument("--threshold", type=int, default=2,
                    help="flag digests with >= N marker hits (1 = 191 digests, 2 = 132)")
    args = ap.parse_args()

    titles: dict[str, str] = {}
    if args.snapshot:
        snap = json.loads(_read_text(args.snapshot))
        items = snap["items"]
        titles = {item["id"]: item.get("title") or "" for item in items}
    else:
        from digest_format import parse_bilingual
        items = []
        for p in sorted(args.digests.rglob("*.md")):
            if p.suffix != ".md" or ".pre_" in p.name:
                continue
            secs = parse_bilingual(_read_text(p), clean=False)
            themes = [{"title": t.get("title") or "", "en": t.get("summary") or ""}
                      for t in secs["en"].values()]
            items.append({"id": p.stem, "themes": themes})
            titles[p.stem] = _digest_title(_read_text(p))

    entries = flagged((scan_digest(it) for it in items), args.threshold)
    write_report(args.report, entries, titles, date.today().isoformat(),
                 args.threshold, len(items))

    total = sum(e["hits"] for e in entries)
    by_marker = Counter(m for e in entries for m, n in e["markers"].items() for _ in range(n))
    print(f"{len(items)} digests scanned, {len(entries)} flagged at >= {args.threshold} hits "
          f"({total} hits total).")
    print("marker distribution:", dict(by_marker.most_common()))
    print(f"Full list: {args.report.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())