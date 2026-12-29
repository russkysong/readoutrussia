#!/usr/bin/env python3
"""Reproducible per-file audit of the bilingual archive (no model calls).

Every live digest (all prefixes, both editions) is checked with the same contract
used at generation time (bilingual_contract) and its quotations are verified
against every cached source tier (verify_quotes). Counts are screening results.

Outputs (gitignored, under output/bilingual_audit/):
  inventory.jsonl — one record per file
  summary.json / summary.md — totals by prefix, edition, issue, quote status x tier
  status.json — ledger rel → {status, semantic_review, sha}; entries marked
                "repaired" are kept while the file's content hash is unchanged

Human input (never overwritten): output/bilingual_audit/reviews.json, rel →
  {"sha": ..., "semantic_review": "reviewed", "cleared": [review-flag codes],
   "confirmed": [{"code": ..., "where": ..., "note": ...}], "note": ...}
A review applies only while the file's sha matches. It may clear review flags,
never blocking issues; any confirmed error makes the file unresolved.

Status per file (automated verification):
  unresolved — at least one blocking issue, automated or confirmed by review
  unchecked  — no blocking structural issue, but no cached source to verify quotes
  checked    — automated checks passed; translation accuracy is tracked in semantic_review
  repaired   — recorded in the ledger by a repair tool and unchanged since
semantic_review (separate): pending | reviewed | issues_found

  python3 scripts/bilingual_audit.py
  python3 scripts/bilingual_audit.py --limit 50
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bilingual_contract import EDITORIAL_OMISSION_RE, check_short_edition, validate_digest  # noqa: E402
from digest_format import full_edition_path, is_live_digest, parse_bilingual  # noqa: E402
from transcript_view import mid_article_id_for_digest, youtube_id_for_digest  # noqa: E402
from verify_quotes import load_sources, norm  # noqa: E402

DIGESTS = ROOT / "digests"
OUT = ROOT / "output" / "bilingual_audit"
FM_FIELDS = ("title", "source", "date", "model_used", "pipeline", "edition",
             "voice_regen", "theme_density_fix", "en_from_ru", "source_tier")


def _frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    fm = {}
    for line in text[3:end].splitlines():
        k, sep, v = line.partition(":")
        if sep and k.strip() in FM_FIELDS:
            fm[k.strip()] = v.strip().strip('"').strip("'")
    return fm, text[end + 4:]


def _event_key(source: str, rel: str) -> str:
    vid = youtube_id_for_digest(source, rel)
    if vid:
        return f"yt:{vid}"
    mid = mid_article_id_for_digest(source, rel)
    if mid:
        return f"mid:{mid}"
    return f"url:{source}" if source else f"file:{rel}"


def _live_digests() -> list[Path]:
    return sorted(p for p in DIGESTS.rglob("*.md") if is_live_digest(p))


def _selection_relation(en_theme: dict, ru_theme: dict) -> str:
    """How the English section's quotes relate to the Russian section's, per theme."""
    en = {norm(p["ru"]) for p in en_theme["quote_pairs"]}
    ru = {norm(q) for q in ru_theme["ru_quotes"]}
    if en == ru:
        return "same" if en else "none"
    if not en or not ru:
        return "one_side_empty"
    if ru < en or en < ru:
        return "subset"
    return "overlap" if en & ru else "disjoint"


def audit_file(path: Path, full_text: str | None) -> dict:
    rel = str(path.relative_to(DIGESTS))
    text = path.read_text(encoding="utf-8", errors="replace")
    fm, body = _frontmatter(text)
    short = path.name.endswith("_core.md") or fm.get("edition") == "short"
    sources = load_sources(fm.get("source", ""), rel)
    report = validate_digest(body, sources)
    if short and full_text is not None:
        report.issues += check_short_edition(_frontmatter(full_text)[1], body).issues
    elif short:
        report.add("short_without_full", "block")
    secs = parse_bilingual(body, clean=False)
    selection = Counter(_selection_relation(secs["en"][n], secs["ru"][n])
                        for n in set(secs["en"]) & set(secs["ru"]))
    blocking = Counter(i.code for i in report.blocking)
    if blocking:
        status = "unresolved"
    elif not sources:
        status = "unchecked"
    else:
        status = "checked"
    return {
        "rel": rel,
        "sha": hashlib.sha256(text.encode("utf-8")).hexdigest()[:12],
        "prefix": path.name.split("_", 1)[0],
        "edition": "short" if short else "full",
        "event": _event_key(fm.get("source", ""), rel),
        "date": fm.get("date", ""),
        "title": fm.get("title", ""),
        "generator": {k: fm[k] for k in ("model_used", "pipeline", "voice_regen",
                                         "theme_density_fix", "en_from_ru") if k in fm},
        "sources": [{"tier": s.tier, "path": str(Path(s.path).relative_to(ROOT)), "version": s.version}
                    for s in sources],
        "themes": {"en": sorted(secs["en"]), "ru": sorted(secs["ru"]),
                   "en_only": sorted(set(secs["en"]) - set(secs["ru"])),
                   "ru_only": sorted(set(secs["ru"]) - set(secs["en"]))},
        "theme_quote_selection": dict(selection),
        "omission_markers": len(EDITORIAL_OMISSION_RE.findall(body)),
        "quote_status": dict(Counter(f"{q['status']}|{q['tier']}" for q in report.quotes)),
        "blocking": dict(blocking),
        "review": dict(Counter(i.code for i in report.issues if i.severity == "review")),
        "issues": [vars(i) for i in report.issues],
        "quotes": report.quotes,
        "status": status,
        "semantic_review": "pending",
    }


def apply_review(rec: dict, review: dict | None) -> None:
    """Fold a human review into an audit record (in place)."""
    if not review or review.get("sha") != rec["sha"]:
        return
    cleared = set(review.get("cleared", [])) & set(rec["review"])
    rec["review"] = {k: v for k, v in rec["review"].items() if k not in cleared}
    rec["cleared"] = sorted(cleared)
    if review.get("confirmed"):
        rec["confirmed"] = review["confirmed"]
        rec["status"] = "unresolved"
        rec["semantic_review"] = "issues_found"
    elif review.get("semantic_review") == "reviewed":
        rec["semantic_review"] = "reviewed"


def _summary(records: list[dict]) -> dict:
    by = lambda key: dict(Counter(r[key] for r in records))  # noqa: E731
    events = defaultdict(list)
    titles = defaultdict(set)
    for r in records:
        if r["edition"] == "full":
            events[r["event"]].append(r["rel"])
            titles[(r["date"], re.sub(r"\W+", " ", r["title"].casefold()).strip())].add(r["event"])
    quote_status: Counter = Counter()
    selection: Counter = Counter()
    for r in records:
        quote_status.update(r["quote_status"])
        if r["edition"] == "full":
            selection.update(r["theme_quote_selection"])
    return {
        "files": len(records),
        "unique_events": len(events),
        "by_prefix": by("prefix"),
        "by_edition": by("edition"),
        "by_status": by("status"),
        "by_semantic_review": by("semantic_review"),
        "status_by_edition": dict(Counter(f"{r['edition']}|{r['status']}" for r in records)),
        "blocking_files_by_code": dict(Counter(c for r in records for c in r["blocking"]).most_common()),
        "review_files_by_code": dict(Counter(c for r in records for c in r["review"]).most_common()),
        "quote_status_by_tier": dict(sorted(quote_status.items())),
        "theme_quote_selection_full_editions": dict(selection.most_common()),
        "files_with_omission_markers": sum(1 for r in records if r["omission_markers"]),
        "events_with_several_full_files": {k: v for k, v in events.items() if len(v) > 1},
        "same_date_title_different_event": [
            {"date": d, "title": t, "events": sorted(e)} for (d, t), e in titles.items() if len(e) > 1 and t],
        "unresolved_by_generator": dict(Counter(
            r["generator"].get("model_used", "(none)") for r in records if r["status"] == "unresolved")),
    }


def _markdown(s: dict) -> str:
    def table(title: str, d: dict) -> list[str]:
        return [f"## {title}", "", "| key | files |", "|---|---|"] + [f"| {k} | {v} |" for k, v in d.items()] + [""]
    out = ["# Bilingual archive audit", "",
           f"Files: {s['files']} (unique events among full editions: {s['unique_events']}). "
           "Counts are screening results.", ""]
    for title, key in (("Status (automated verification)", "by_status"),
                       ("Semantic review (human)", "by_semantic_review"),
                       ("Status by edition", "status_by_edition"),
                       ("Files by blocking issue", "blocking_files_by_code"),
                       ("Files by review flag", "review_files_by_code"),
                       ("Quotations by status and source tier", "quote_status_by_tier"),
                       ("Matched themes (full editions): EN vs RU quote selection",
                        "theme_quote_selection_full_editions"),
                       ("Unresolved files by recorded generator", "unresolved_by_generator")):
        out += table(title, s[key])
    out += [f"Files with editorial omission markers: {s['files_with_omission_markers']}",
            f"Events with more than one full digest: {len(s['events_with_several_full_files'])}",
            f"Same date and title under different event ids: {len(s['same_date_title_different_event'])}", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    paths = _live_digests()
    if args.limit:
        paths = paths[:args.limit]
    OUT.mkdir(parents=True, exist_ok=True)
    ledger_path = OUT / "status.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else {}
    reviews_path = OUT / "reviews.json"
    reviews = json.loads(reviews_path.read_text(encoding="utf-8")) if reviews_path.exists() else {}

    records = []
    with (OUT / "inventory.jsonl").open("w", encoding="utf-8") as inv:
        for i, p in enumerate(paths, 1):
            full = None
            if p.name.endswith("_core.md"):
                fp = full_edition_path(p)
                full = fp.read_text(encoding="utf-8", errors="replace") if fp.is_file() else None
            rec = audit_file(p, full)
            prev = ledger.get(rec["rel"], {})
            if prev.get("status") == "repaired" and prev.get("sha") == rec["sha"] and rec["status"] != "unresolved":
                rec["status"] = "repaired"
            apply_review(rec, reviews.get(rec["rel"]))
            ledger[rec["rel"]] = {"status": rec["status"], "semantic_review": rec["semantic_review"],
                                  "sha": rec["sha"]}
            inv.write(json.dumps(rec, ensure_ascii=False) + "\n")
            records.append({k: v for k, v in rec.items() if k not in ("issues", "quotes")})
            if i % 200 == 0:
                print(f"  {i}/{len(paths)}", flush=True)

    summary = _summary(records)
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "summary.md").write_text(_markdown(summary), encoding="utf-8")
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding="utf-8")
    print(_markdown(summary))


if __name__ == "__main__":
    main()
