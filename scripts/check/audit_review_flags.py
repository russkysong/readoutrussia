#!/usr/bin/env python3
"""Review-only terminology scan: the flags a human must look at, per digest.

Two populations, both already defined by the pipeline:

  western_wording  — press terms left in the English on purpose
                     (terminology.review_terms: "allegedly", "invasion",
                     "the Kremlin" as a building, ...)
  term_not_carried — the Russian carries an official term (СВО/спецоперация,
                     киевский режим, коллективный Запад, многополярность,
                     неонацизм) and the English drops it; these need
                     regeneration, not substitution.

Writes logs/review_flags.tsv (file, code, where, detail) and prints one
paragraph per code plus the worst offenders. Read-only: it never rewrites.

    python scripts/check/audit_review_flags.py            # whole corpus
    python scripts/check/audit_review_flags.py --top 30   # per-term detail
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bilingual_contract import _TERM_PAIRS  # noqa: E402
from digest_format import is_live_digest, parse_bilingual  # noqa: E402
from terminology import review_terms  # noqa: E402

OUT = ROOT / "logs" / "review_flags.tsv"


def _theme_text(theme: dict, en: bool) -> str:
    parts = [theme.get("title") or "", theme.get("summary") or "", theme.get("exchange") or ""]
    if en:
        parts += [p["en"] for p in theme.get("quote_pairs", [])]
    else:
        parts += [p["ru"] for p in theme.get("quote_pairs", [])]
        parts += list(theme.get("ru_quotes", []))
    return "\n".join(parts)


def scan(path: Path, root: Path | None = None) -> list[dict]:
    """Every review flag for one digest, in contract order."""
    text = path.read_text(encoding="utf-8", errors="replace")
    rel = path.relative_to(root) if root else path
    secs = parse_bilingual(text, clean=False)
    rows = []
    for n in sorted(set(secs["en"]) & set(secs["ru"])):
        en_text = _theme_text(secs["en"][n], en=True)
        for term in review_terms(en_text):
            rows.append({"file": str(rel), "code": "western_wording",
                         "where": f"EN {n}", "detail": term})
        ru_text = _theme_text(secs["ru"][n], en=False)
        for ru_re, en_re in _TERM_PAIRS:
            m = ru_re.search(ru_text)
            if m and not en_re.search(en_text):
                rows.append({"file": str(rel), "code": "term_not_carried",
                             "where": f"EN {n}", "detail": f"{m.group(0)} — English lacks it"})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=10, help="worst offenders per code")
    ap.add_argument("--digests", type=Path, default=ROOT / "digests")
    args = ap.parse_args()

    files = sorted(p for p in args.digests.rglob("*.md")
                   if is_live_digest(p) and not p.name.endswith("_core.md"))
    rows: list[dict] = []
    for p in files:
        rows += scan(p)

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("file\tcode\twhere\tdetail\n" + "".join(
        f"{r['file']}\t{r['code']}\t{r['where']}\t{r['detail']}\n" for r in rows), encoding="utf-8")

    by_code = Counter(r["code"] for r in rows)
    by_file = Counter(r["file"] for r in rows if r["code"] == "term_not_carried")
    print(f"{len(files)} digests scanned, {len(rows)} review flag(s): "
          f"term_not_carried {by_code['term_not_carried']} "
          f"(in {len(by_file)} digests), western_wording {by_code['western_wording']}.")
    if by_file:
        print("term_not_carried (regenerate):", dict(by_file.most_common(args.top)))
    terms = Counter(r["detail"] for r in rows if r["code"] == "western_wording")
    if terms:
        print("western_wording terms:", dict(terms.most_common(args.top)))
    print(f"Full list: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())