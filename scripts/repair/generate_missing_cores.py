#!/usr/bin/env python3
"""Generate short _core.md siblings by stripping extended quote blocks.

RU-primary summaries and theme titles stay; **Quote:** / **Translation:**
pairs and exchange stenogram dumps are removed for a short edition.

  python3 scripts/generate_missing_cores.py --dry-run
  python3 scripts/generate_missing_cores.py --apply --limit 100
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from digest_format import _EN_THEME, _RU_THEME, _EXCHANGE, _QUOTE_MARK, is_live_digest

ROOT = Path(__file__).resolve().parents[2]
DIGESTS = ROOT / "digests"

def to_core(text: str) -> str:
    # Drop entire optional regions in either language, including numbered quote
    # blocks and indented glosses. Keep the original summary bytes and headings.
    heads = sorted([*_EN_THEME.finditer(text), *_RU_THEME.finditer(text)], key=lambda m: m.start())
    t = text
    for i in range(len(heads) - 1, -1, -1):
        start = heads[i].end()
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        # A language-section heading is not part of the preceding theme.
        boundary = re.search(r"^#\s|^---\s*$", text[start:end], re.M)
        if boundary:
            end = start + boundary.start()
        block = text[start:end]
        markers = [m.start() for pattern in (_QUOTE_MARK, _EXCHANGE) if (m := pattern.search(block))]
        if markers:
            t = t[:start + min(markers)].rstrip() + "\n\n" + t[end:]
    t = re.sub(r"\n{3,}", "\n\n", t)
    # mark as short edition in frontmatter if present
    if t.startswith("---"):
        end = t.find("\n---", 3)
        if end != -1:
            fm = t[3:end]
            if re.search(r"^edition\s*:", fm, re.M | re.I):
                fm = re.sub(r"^edition\s*:.*$", "edition: short", fm, flags=re.M | re.I)
            else:
                fm = fm.rstrip() + "\nedition: short\n"
            t = "---" + fm + t[end:]
    return t


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    apply = args.apply and not args.dry_run

    fulls = []
    for p in DIGESTS.rglob("*.md"):
        if not is_live_digest(p) or p.name.endswith("_core.md"):
            continue
        if "roundup" in p.name.lower():
            continue
        core = p.with_name(p.stem + "_core.md")
        if core.is_file() or p.with_name(p.stem + "_mfa_core.md").is_file():
            continue
        fulls.append(p)

    print(f"missing cores: {len(fulls)}")
    n = 0
    for p in fulls:
        if args.limit and n >= args.limit:
            break
        n += 1
        core = p.with_name(p.stem + "_core.md")
        print(f"{'APPLY' if apply else 'DRY'}  {core.relative_to(DIGESTS)}")
        if apply:
            core.write_text(to_core(p.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
    print(f"done n={n}")


if __name__ == "__main__":
    main()
