#!/usr/bin/env python3
"""Snapshot the live corpus (all digest pages) into one JSON file.

The pipeline box owns digests/ (gitignored); the live site exposes every
digest as an HTML fragment at /c/<id>. This script fetches the index plus
each page and writes the structured view the audit scripts consume:

    {"id", "title", "themes": [{"n", "title", "ru", "en"}],
     "quotes": [["ru", "en"], ...]}

    python scripts/devtools/crawl_site_corpus.py [--out PATH] [--limit N]

Resumable: pages already in the output file are skipped unless --force.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bs4 import BeautifulSoup  # noqa: E402

INDEX_URL = "https://readoutrussia.russkysong.com/digests-index.json"
PAGE_URL = "https://readoutrussia.russkysong.com/c/{id}"
UA = "Mozilla/5.0 (compatible; audit-snapshot/1.0)"


def fetch(url: str, retries: int = 3, timeout: int = 30) -> str:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    return ""


def parse_page(html: str) -> dict:
    """One digest fragment -> {"themes": [...], "quotes": [...]}."""
    soup = BeautifulSoup(html, "html.parser")
    themes = []
    for sec in soup.find_all("section", class_="theme"):
        m = sec.get("id", "")
        n = m.rsplit("-", 1)[-1] if m.rsplit("-", 1)[-1].isdigit() else len(themes) + 1
        title_el = sec.find(class_="theme-title")
        ru_el = sec.find("p", class_="s-ru")
        en_el = sec.find("p", class_="s-en")
        themes.append({
            "n": int(n),
            "title": title_el.get_text(" ", strip=True) if title_el else "",
            "ru": ru_el.get_text(" ", strip=True) if ru_el else "",
            "en": en_el.get_text(" ", strip=True) if en_el else "",
        })
    quotes = []
    for qru in soup.find_all("blockquote", class_="q-ru"):
        nxt = qru.find_next_sibling("blockquote", class_="q-en")
        quotes.append([qru.get_text(" ", strip=True),
                       nxt.get_text(" ", strip=True) if nxt else ""])
    return {"themes": themes, "quotes": quotes}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path,
                    default=ROOT / "docs" / "audit-snapshot-2026-12-28.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="refetch existing pages")
    args = ap.parse_args()

    out = args.out
    if out.exists():
        snapshot = json.loads(out.read_text(encoding="utf-8"))
    else:
        snapshot = {"count": 0, "items": []}
    have = {it["id"] for it in snapshot["items"]}

    index = json.loads(fetch(INDEX_URL))
    items = index["items"]
    if args.limit:
        items = items[: args.limit]
    print(f"index: {index['count']} digests; snapshot has {len(have)}; fetching up to {len(items)}")

    fetched = 0
    for meta in items:
        did = meta["id"]
        if did in have and not args.force:
            continue
        try:
            html = fetch(PAGE_URL.format(id=did))
        except Exception as e:
            print(f"  FAIL {did}: {e}", file=sys.stderr)
            continue
        body = parse_page(html)
        snapshot["items"] = [it for it in snapshot["items"] if it["id"] != did]
        snapshot["items"].append({"id": did, "title": meta["title"], **body})
        have.add(did)
        fetched += 1
        if fetched % 50 == 0:
            print(f"  ...{fetched} pages fetched, {len(snapshot['items'])} total")

    snapshot["items"].sort(key=lambda it: it["id"])
    snapshot["count"] = len(snapshot["items"])
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out)
    try:
        out.with_suffix(".json.gz").write_bytes(gzip.compress(
            tmp.read_bytes() if out.suffix == ".json" else tmp.read_bytes(), 6))
    except OSError:
        pass
    print(f"wrote {out} ({len(snapshot['items'])} digests, fetched {fetched} this run)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())