"""View model for the position-history page (no Flask; testable on its own).

Only reviewed records are shown by default. Drafts can be previewed locally and
are labelled as drafts. Markers show observations at their dates.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
PILOT_DIR = ROOT / "docs" / "position-history"
DRAFT_LABELS = PILOT_DIR / "arms-control-labels.draft.jsonl"
REVIEWED_LABELS = PILOT_DIR / "arms-control-labels.reviewed.jsonl"
CANDIDATES = ROOT / "output" / "position_history" / "arms_control" / "candidates.jsonl"

REVIEWED_STATES = ("accepted", "corrected")
CHANGE_LABELS = ("wording or emphasis changed", "new condition introduced", "explicit position changed")
MARKER = {
    "first in archive": "first", "reaffirmed": "same", "wording or emphasis changed": "wording",
    "new condition introduced": "condition", "explicit position changed": "changed",
    "evidence insufficient": "unclear",
}
DIMENSION_TITLES = {
    "new_start": "New START", "intermediate_range": "Intermediate-range missiles",
    "missile_defence": "Missile defence", "strategic_dialogue": "Strategic dialogue",
    "nuclear_doctrine": "Nuclear doctrine", "nuclear_testing": "Nuclear testing",
}
CATEGORY_TITLES = {
    "NS-1": "Treaty valued", "NS-2": "Extension prospects", "NS-3": "New systems under the treaty",
    "NS-4": "Resumption and preconditions", "NS-5": "After expiry",
    "IR-1": "Treaty collapse attributed", "IR-2": "Moratorium", "IR-3": "US deployments and response",
    "IR-4": "Russian systems of this class",
    "MD-1": "Missile defence as destabilising", "MD-2": "Response systems",
    "SD-1": "Readiness for dialogue", "SD-2": "Preconditions and linkage",
    "SD-3": "Scope: all factors, third countries", "SD-4": "Outer space",
    "ND-1": "Russian doctrine and use conditions", "ND-2": "Others' doctrines and rhetoric",
    "NT-1": "US testing and the test ban", "NT-2": "Third-country tests",
}
CHART_W, LANE_H, PAD_L, PAD_R, AXIS_H = 760, 30, 210, 16, 26


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8")] if path.exists() else []


def load_records(drafts: bool) -> tuple[list[dict], int]:
    """(records to show, number of drafts still awaiting review)."""
    draft = _read_jsonl(DRAFT_LABELS)
    reviewed = [r for r in _read_jsonl(REVIEWED_LABELS) if r.get("review") in REVIEWED_STATES]
    done = {r["locator"] for r in reviewed}
    pending = sum(1 for r in draft if r["locator"] not in done)
    return (draft if drafts else reviewed), pending


def _year_fraction(date: str) -> float:
    y, m, d = (date + "-01-01").split("-")[:3]
    return int(y) + (int(m) - 1) / 12 + (int(d) - 1) / 365


def build_view(records: list[dict], year_range: tuple[int, int]) -> list[dict]:
    """Per dimension: categories (lanes) with positioned markers and continuity bands."""
    y0, y1 = year_range
    span = max(1, y1 + 1 - y0)

    def x(date: str) -> float:
        return round(PAD_L + (_year_fraction(date) - y0) / span * (CHART_W - PAD_L - PAD_R), 1)

    dims: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in sorted(records, key=lambda r: r["event_date"]):
        dims[r["dimension"]][r["category"]].append(r)

    view = []
    for dim in DIMENSION_TITLES:
        if dim not in dims:
            continue
        lanes = []
        for li, cat in enumerate(sorted(dims[dim])):
            y = AXIS_H + li * LANE_H + LANE_H / 2
            markers, bands = [], []
            for r in dims[dim][cat]:
                markers.append({"id": r["id"], "x": x(r["event_date"]), "y": y,
                                "kind": MARKER.get(r["change_label"], "unclear"),
                                "label": f"{r['event_date']} · {r['change_label']} · {r['proposition_en']}"})
            lanes.append({"code": cat, "title": CATEGORY_TITLES.get(cat, cat), "y": y,
                          "markers": markers, "bands": bands})
        height = AXIS_H + len(lanes) * LANE_H + 6
        ticks = [{"year": yr, "x": x(f"{yr}-01-01")} for yr in range(y0, y1 + 1, 2)]
        view.append({"key": dim, "title": DIMENSION_TITLES[dim], "lanes": lanes,
                     "height": height, "ticks": ticks,
                     "records": [r for cat in sorted(dims[dim]) for r in dims[dim][cat]]})
    return view


def observations(records: list[dict]) -> list[dict]:
    """Change markers only, stated as label summaries (no interpretation)."""
    by_id = {r["id"]: r for r in records}
    out = []
    for r in sorted(records, key=lambda r: r["event_date"]):
        if r["change_label"] in CHANGE_LABELS:
            prev = by_id.get(r.get("compared_with") or "")
            if (not prev or prev["dimension"] != r["dimension"]
                    or prev["event_date"] >= r["event_date"]
                    or r.get("speaker_role") in ("question", "other_participant", "unlabelled")
                    or prev.get("speaker_role") in ("question", "other_participant", "unlabelled")):
                continue
            out.append({"record": r, "previous": prev,
                        "dimension": DIMENSION_TITLES.get(r["dimension"], r["dimension"]),
                        "category": CATEGORY_TITLES.get(r["category"], r["category"])})
    return out


def attach_digest_ids(records: list[dict], index_items: list[dict]) -> None:
    """Set `digest_id` (for /d/<id>) from the candidate's digest path."""
    rel_by_record = {c["locator"]: c["digest"] for c in _read_jsonl(CANDIDATES)}
    id_by_rel = {it["rel"]: it["id"] for it in index_items}
    official_by_rel = {it["rel"]: it.get("official", "") for it in index_items}
    for r in records:
        rel = rel_by_record.get(r["locator"], "")
        r["digest_id"] = id_by_rel.get(rel)
        r["official_url"] = official_by_rel.get(rel, "")


def coverage_by_year(index_items: list[dict]) -> list[dict]:
    """Events per year with an arms-control passage, over all digested events that year."""
    candidates = _read_jsonl(CANDIDATES)
    if not candidates:
        return []
    total: dict[str, set] = defaultdict(set)
    canonical = {it.get("source"): it.get("official") or it.get("source")
                 for it in index_items if it.get("source")}
    for it in index_items:
        rel = it.get("rel", "")
        if rel.endswith("_core.md") or not it.get("date"):
            continue
        total[it["date"][:4]].add(canonical.get(it.get("source")) or rel)
    hit: dict[str, set] = defaultdict(set)
    for c in candidates:
        source = c.get("source_url")
        hit[c["event_date"][:4]].add(canonical.get(source) or source or c["event"])
    years = sorted(y for y in total if y.isdigit())
    peak = max((len(total[y]) for y in years), default=1)
    return [{"year": y, "events": len(total[y]), "with_passage": len(hit.get(y, ())),
             "w_total": round(len(total[y]) / peak * 100, 1),
             "w_hit": round(len(hit.get(y, ())) / peak * 100, 1)} for y in years]
