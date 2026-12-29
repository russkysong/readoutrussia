#!/usr/bin/env python3
"""Compare drafted position-history labels with the owner's reviewed labels.

Reviewed file: a copy of the draft where each row's fields are corrected as needed
and `review` is set to "accepted" or "corrected" (rows still "pending" are ignored).
Optional `speaker_correct: false` marks an attribution error.

Agreement here is a quality signal for the drafting, not permission to publish or
to label more records automatically.

  python3 scripts/position_eval.py docs/position-history/arms-control-labels.draft.jsonl \
      docs/position-history/arms-control-labels.reviewed.jsonl
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

CHANGE_LABELS = {"wording or emphasis changed", "new condition introduced", "explicit position changed"}


def _load(path: Path) -> dict[str, dict]:
    return {r["locator"]: r for r in map(json.loads, path.open(encoding="utf-8"))}


def _rate(hits: int, total: int) -> str:
    return f"{hits}/{total} ({hits / total:.0%})" if total else "0/0"


def evaluate(draft: dict[str, dict], reviewed: dict[str, dict]) -> dict:
    rows = [(draft[k], r) for k, r in reviewed.items() if k in draft and r.get("review") in ("accepted", "corrected")]
    report = {}
    for split in ("dev", "heldout"):
        part = [(d, r) for d, r in rows if d["split"] == split]
        by_dim = defaultdict(lambda: [0, 0, 0])
        false_change = missed_change = attribution_errors = 0
        for d, r in part:
            cell = by_dim[r["dimension"]]
            cell[0] += 1
            cell[1] += d["category"] == r["category"]
            cell[2] += d["change_label"] == r["change_label"]
            false_change += d["change_label"] in CHANGE_LABELS and r["change_label"] not in CHANGE_LABELS
            missed_change += d["change_label"] not in CHANGE_LABELS and r["change_label"] in CHANGE_LABELS
            attribution_errors += r.get("speaker_correct") is False or d["speaker"] != r["speaker"]
        n = len(part)
        report[split] = {
            "reviewed": n,
            "dimension_agreement": _rate(sum(d["dimension"] == r["dimension"] for d, r in part), n),
            "category_agreement": _rate(sum(c[1] for c in by_dim.values()), n),
            "change_label_agreement": _rate(sum(c[2] for c in by_dim.values()), n),
            "false_change_detections": false_change,
            "missed_changes": missed_change,
            "attribution_errors": attribution_errors,
            "by_dimension": {k: {"n": v[0], "category": _rate(v[1], v[0]), "change": _rate(v[2], v[0])}
                             for k, v in sorted(by_dim.items())},
        }
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("draft", type=Path)
    ap.add_argument("reviewed", type=Path)
    a = ap.parse_args()
    report = evaluate(_load(a.draft), _load(a.reviewed))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("\nAgreement is a quality signal for the drafting; it does not authorise publishing "
          "or automatic labelling. Held-out results are the ones to judge by.")


if __name__ == "__main__":
    main()
