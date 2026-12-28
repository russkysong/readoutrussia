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

Writes logs/review_flags.tsv (file, code, where, detail), a markdown
worklist (--report, default docs/review-worklist.md) grouped per digest
and sorted by flag count, and prints one paragraph per code plus the
worst offenders. Read-only: it never rewrites.

Two corpus sources:
  --digests DIR     the pipeline's digests/*.md (default; absent here)
  --snapshot PATH   a docs/audit-snapshot-*.json from
                    scripts/devtools/crawl_site_corpus.py, so the audit
                    runs on any box without the pipeline.

    python scripts/check/audit_review_flags.py            # whole corpus
    python scripts/check/audit_review_flags.py --snapshot docs/audit-snapshot.json
    python scripts/check/audit_review_flags.py --top 30   # per-term detail
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bilingual_contract import _TERM_PAIRS  # noqa: E402
from digest_format import is_live_digest, parse_bilingual  # noqa: E402
from terminology import review_terms  # noqa: E402

OUT = ROOT / "logs" / "review_flags.tsv"


def _read_text(path: Path) -> str:
    """Read a UTF-8 text file, transparently handling a gzip-magic sibling.

    The checked-in snapshot is .json.gz; detect by content so callers pass
    whichever suffix they have.
    """
    if path.read_bytes()[:2] == b"\x1f\x8b":
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            return f.read()
    return path.read_text(encoding="utf-8", errors="replace")


def _theme_text(theme: dict, en: bool) -> str:
    parts = [theme.get("title") or "", theme.get("summary") or "", theme.get("exchange") or ""]
    if en:
        parts += [p["en"] for p in theme.get("quote_pairs", [])]
    else:
        parts += [p["ru"] for p in theme.get("quote_pairs", [])]
        parts += list(theme.get("ru_quotes", []))
    return "\n".join(parts)


def _tnc_text(theme: dict, en: bool) -> str:
    """Term-carrying view: the digest's own prose, not the quotation glosses.

    Quote translations render the quotation's register, so a term appearing
    there is not the English carrying it. Same view as bilingual_contract and
    as the snapshot (whose quotes are not attached to themes).
    """
    return "\n".join([theme.get("title") or "", theme.get("summary") or "",
                      theme.get("exchange") or ""])


def scan_digest(item: dict) -> list[dict]:
    """Review flags for one snapshot digest {id, themes:[{n,title,ru,en}]}."""
    rows = []
    for theme in item["themes"]:
        n = theme["n"]
        en_text = "\n".join([theme.get("title") or "", theme.get("en") or ""])
        for term in review_terms(en_text):
            rows.append({"file": item["id"], "code": "western_wording",
                         "where": f"EN {n}", "detail": term})
        ru_text = "\n".join([theme.get("title") or "", theme.get("ru") or ""])
        for ru_re, en_re in _TERM_PAIRS:
            m = ru_re.search(ru_text)
            if m and not en_re.search(en_text):
                rows.append({"file": item["id"], "code": "term_not_carried",
                             "where": f"EN {n}", "detail": f"{m.group(0)} — English lacks it"})
    return rows


def scan(path: Path, root: Path | None = None) -> list[dict]:
    """Every review flag for one digest .md file, in contract order."""
    text = _read_text(path)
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
            m = ru_re.search(_tnc_text(secs["ru"][n], en=False))
            if m and not en_re.search(_tnc_text(secs["en"][n], en=True)):
                rows.append({"file": str(rel), "code": "term_not_carried",
                             "where": f"EN {n}", "detail": f"{m.group(0)} — English lacks it"})
    return rows


def _digest_title(text: str) -> str:
    """First YAML front-matter title, else first markdown heading, else ""."""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            m = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$',
                          text[3:end], re.M)
            if m:
                return m.group(1).strip()
    m = re.search(r"^#+\s+(.+?)\s*$", text, re.M)
    return m.group(1).strip() if m else ""


def write_report(path: Path, rows: list[dict], titles: dict[str, str],
                 generated: str) -> None:
    """Group flags by digest into a markdown worklist, most-flagged first."""
    per_file: dict[str, list[dict]] = {}
    for r in rows:
        per_file.setdefault(r["file"], []).append(r)
    order = sorted(per_file, key=lambda f: (-len(per_file[f]), f))
    by_code = Counter(r["code"] for r in rows)
    lines = [f"# Review worklist — generated {generated}", ""]
    lines.append(f"{len(order)} digests flagged, {len(rows)} flags total: "
                 + ", ".join(f"{code} {by_code[code]}" for code in sorted(by_code))
                 + ".")
    for f in order:
        file_rows = per_file[f]
        lines += ["", f"### {titles.get(f) or f} (`{f}`)", ""]
        lines += [f"- {r['where']} · {r['code']} · {r['detail']}" for r in file_rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=10, help="worst offenders per code")
    ap.add_argument("--digests", type=Path, default=ROOT / "digests")
    ap.add_argument("--snapshot", type=Path, default=None,
                    help="audit-snapshot JSON from crawl_site_corpus.py instead of digests/")
    ap.add_argument("--report", type=Path, default=ROOT / "docs" / "review-worklist.md",
                    help="markdown worklist path (per-digest, sorted by flag count)")
    args = ap.parse_args()

    if args.snapshot:
        snap = json.loads(_read_text(args.snapshot))
        items = snap["items"]
        rows: list[dict] = []
        for item in items:
            rows += scan_digest(item)
        titles = {item["id"]: item.get("title") or "" for item in items}
        n_files = len(items)
    else:
        files = sorted(p for p in args.digests.rglob("*.md")
                       if is_live_digest(p) and not p.name.endswith("_core.md"))
        rows = []
        titles = {}
        for p in files:
            rows += scan(p, args.digests)
            titles[str(p.relative_to(args.digests))] = _digest_title(_read_text(p))
        n_files = len(files)

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("file\tcode\twhere\tdetail\n" + "".join(
        f"{r['file']}\t{r['code']}\t{r['where']}\t{r['detail']}\n" for r in rows), encoding="utf-8")
    write_report(args.report, rows, titles, date.today().isoformat())

    by_code = Counter(r["code"] for r in rows)
    by_file = Counter(r["file"] for r in rows if r["code"] == "term_not_carried")
    print(f"{n_files} digests scanned, {len(rows)} review flag(s): "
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