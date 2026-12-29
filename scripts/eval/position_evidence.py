#!/usr/bin/env python3
"""Candidate evidence records for a position history (no model calls, no digest writes).

Evidence comes from the cached SOURCE texts, not from digest prose: every record is
an exact contiguous passage of a named source with a content hash and character span.
Events are found three ways — topic tags, Russian keyword search over the digests,
and the hybrid bge-m3 retriever in docs/rag (falls back to keywords if Ollama is down).

Records are candidates: `proposition`, `conditions`, `category` and `change`
are filled in at review.

  python3 scripts/position_evidence.py            # arms control (default pilot)
Outputs: output/position_history/arms_control/{candidates.jsonl,coverage.json,coverage.md}
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from verify_quotes import load_sources, norm  # noqa: E402

AUDIT_INVENTORY = ROOT / "output" / "bilingual_audit" / "inventory.jsonl"
OUT = ROOT / "output" / "position_history" / "arms_control"
TOPIC_TAGS = ("new-start", "strategic-stability", "inf-treaty", "nuclear-doctrine", "start-treaty")
RETRIEVAL_QUERIES = (
    "Договор СНВ продление приостановление участия",
    "ракеты средней и меньшей дальности мораторий развертывание",
    "стратегическая стабильность диалог с США контроль над вооружениями",
    "ядерная доктрина применение ядерного оружия",
    "Договор о всеобъемлющем запрещении ядерных испытаний ратификация",
)
RETRIEVAL_K = 40

# Dimension → Russian pattern. A passage may belong to several dimensions.
DIMENSIONS = {
    "new_start": r"СНВ|стратегических наступательных вооружений",
    "intermediate_range": r"ДРСМД|средней и меньшей дальности|ракет\w* средней дальности",
    "nuclear_testing": r"ДВЗЯИ|ядерн\w* испытани|запрещении ядерных испытаний",
    "nuclear_doctrine": r"ядерн\w* доктрин|ядерного сдерживания|применени\w* ядерного оружия",
    "strategic_dialogue": r"стратегическ\w* стабильност|контрол\w* над вооружени|разоружени",
    "missile_defence": r"(?-i:\bПРО\b)|противоракетн",  # case-sensitive: «про» is a preposition
}
DIMENSION_RE = {k: re.compile(v, re.I) for k, v in DIMENSIONS.items()}
ANY_RE = re.compile("|".join(f"(?:{v})" for v in DIMENSIONS.values()), re.I)
SPEAKER_LABEL_RE = re.compile(
    r"(?:^|(?<=[.!?»]\s))\s*((?:[А-ЯЁ]\.\s?){1,2}[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?|Вопрос|Ответ)"
    r"(?:\s*\([^)]*\))?\s*:", re.M)
PRINCIPALS_RE = re.compile(r"Путин|Лавров|Захаров|Песков|Рябков|Медведев|Ушаков|Грушко|Галузин")
CAPTION_WINDOW_WORDS = 60
MAX_PASSAGE_CHARS = 900
PREFIX_INSTITUTION = {"mfa": "MFA of Russia (video)", "midru": "MFA of Russia (mid.ru)",
                      "kremlin": "Kremlin"}


def _events() -> dict[str, dict]:
    """One full digest per event, chosen from the audit inventory."""
    events: dict[str, dict] = {}
    for line in AUDIT_INVENTORY.open(encoding="utf-8"):
        r = json.loads(line)
        if r["edition"] == "full" and r["event"] not in events:
            events[r["event"]] = r
    return events


def _frontmatter_source_and_topics(rel: str) -> tuple[str, str]:
    head = (ROOT / "digests" / rel).read_text(encoding="utf-8", errors="replace")[:4000]
    src = re.search(r'^source:\s*"?([^"\n]+)', head, re.M)
    topics = re.search(r'^topics:\s*(.+)$', head, re.M)
    return (src.group(1).strip() if src else ""), (topics.group(1) if topics else "")


def _found_by(events: dict[str, dict]) -> dict[str, set[str]]:
    found = defaultdict(set)
    for key, r in events.items():
        text = (ROOT / "digests" / r["rel"]).read_text(encoding="utf-8", errors="replace")
        if any(t in text[:4000] for t in TOPIC_TAGS):
            found[key].add("topic_tag")
        ru = text.split("# Анализ (русский)")[-1]
        if ANY_RE.search(ru):
            found[key].add("keyword")
        source_url, _ = _frontmatter_source_and_topics(r["rel"])
        sources = load_sources(source_url, r["rel"])
        if sources and ANY_RE.search(sources[0].raw):
            found[key].add("source_keyword")
    try:
        sys.path.insert(0, str(ROOT / "docs" / "rag"))
        from retriever import Retriever
        retr = Retriever()
        by_rel = {("digests/" + r["rel"]): k for k, r in events.items()}
        for q in RETRIEVAL_QUERIES:
            for _score, hit in retr.retrieve(q, k=RETRIEVAL_K):
                key = by_rel.get(hit.get("digest_relpath", ""))
                if key:
                    found[key].add("retrieval")
    except Exception as exc:  # retrieval is supplementary
        print(f"retrieval unavailable ({exc}); keyword and tag discovery only")
    return found


def _sentences(raw: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for m in re.finditer(r"[.!?…]+[»\")]*(?=\s)|\n+", raw):
        end = m.end()
        if raw[start:end].strip():
            spans.append((start, end))
        start = end
    if raw[start:].strip():
        spans.append((start, len(raw)))
    return spans


def _attribution(raw: str, pos: int) -> tuple[str, str]:
    """(speaker, role) from the last turn label before `pos` (the matched words).

    role: principal | answer (unnamed official answer) | question | other_participant | unlabelled
    """
    labels = [m.group(1) for m in SPEAKER_LABEL_RE.finditer(raw[:pos])]
    if not labels:
        return "unattributed", "unlabelled"
    label = labels[-1]
    if label == "Вопрос":
        return "questioner", "question"
    if label == "Ответ":
        return "unattributed", "answer"
    return label, ("principal" if PRINCIPALS_RE.search(label) else "other_participant")


def _passages(src) -> list[tuple[int, int]]:
    """Contiguous passages around dimension matches: whole sentences for punctuated
    text, fixed word windows for unpunctuated captions."""
    raw = src.raw
    punctuated = raw.count(".") > len(raw) / 400
    out = []
    if punctuated:
        sents = _sentences(raw)
        for i, (s, e) in enumerate(sents):
            if ANY_RE.search(raw[s:e]):
                lo, hi = sents[max(0, i - 1)][0], sents[min(len(sents) - 1, i + 1)][1]
                if hi - lo > MAX_PASSAGE_CHARS:
                    lo, hi = s, e
                out.append((lo, hi))
    else:
        words = [m.span() for m in re.finditer(r"\S+", raw)]
        for m in ANY_RE.finditer(raw):
            idx = next(i for i, (s, e) in enumerate(words) if e > m.start())
            lo_i = max(0, idx - CAPTION_WINDOW_WORDS // 2)
            hi_i = min(len(words) - 1, idx + CAPTION_WINDOW_WORDS // 2)
            out.append((words[lo_i][0], words[hi_i][1]))
    merged: list[list[int]] = []
    for s, e in sorted(out):
        if merged and s <= merged[-1][1] and max(merged[-1][1], e) - merged[-1][0] <= MAX_PASSAGE_CHARS * 2:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged]


def main() -> None:
    if not AUDIT_INVENTORY.exists():
        sys.exit("run scripts/bilingual_audit.py first")
    events = _events()
    found = _found_by(events)
    OUT.mkdir(parents=True, exist_ok=True)
    records, seen_passages = [], set()
    no_source, no_passage = [], []
    for key in sorted(found, key=lambda k: events[k]["date"]):
        r = events[key]
        source_url, topics = _frontmatter_source_and_topics(r["rel"])
        sources = load_sources(source_url, r["rel"])
        if not sources:
            no_source.append(r["rel"])
            continue
        src = sources[0]
        spans = _passages(src)
        if not spans:
            no_passage.append(r["rel"])
            continue
        for s, e in spans:
            passage = re.sub(r"\s+", " ", src.raw[s:e]).strip()
            fingerprint = hashlib.sha1(norm(passage).encode()).hexdigest()[:16]
            if fingerprint in seen_passages:
                continue
            seen_passages.add(fingerprint)
            dims = [d for d, rx in DIMENSION_RE.items() if rx.search(passage)]
            hit = ANY_RE.search(src.raw, s, e)
            speaker, role = _attribution(src.raw, hit.start() if hit else s)
            records.append({
                "id": f"ac-{len(records) + 1:04d}",
                "event": key, "digest": r["rel"], "event_date": r["date"],
                "publication_date": None,
                "institution": PREFIX_INSTITUTION.get(r["prefix"], r["prefix"]),
                "speaker": speaker,
                "speaker_role": role,
                "dimensions": dims,
                "found_by": sorted(found[key]),
                "passage_ru": passage,
                "translation_en": None,
                "source_url": source_url,
                "source_tier": src.tier,
                "locator": f"{Path(src.path).relative_to(ROOT)}@{src.version}:{s}-{e}",
                "verification": "exact source passage",
                "digest_status": r["status"],
                "proposition": None, "conditions": None, "category": None,
                "change_vs_previous": None, "review": "pending",
            })

    with (OUT / "candidates.jsonl").open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    by_year_dim: dict[str, Counter] = defaultdict(Counter)
    for rec in records:
        for d in rec["dimensions"]:
            by_year_dim[rec["event_date"][:4]][d] += 1
    coverage = {
        "events_found": len(found),
        "events_by_discovery": dict(Counter(m for v in found.values() for m in v)),
        "events_found_only_by_retrieval": sum(1 for v in found.values() if v == {"retrieval"}),
        "events_with_passages": len({r["event"] for r in records}),
        "events_without_cached_source": no_source,
        "events_without_matching_passage": len(no_passage),
        "passages": len(records),
        "passages_by_tier": dict(Counter(r["source_tier"] for r in records)),
        "passages_by_institution": dict(Counter(r["institution"] for r in records)),
        "attributed_passages": sum(1 for r in records if r["speaker_role"] == "principal"),
        "passages_by_speaker_role": dict(Counter(r["speaker_role"] for r in records)),
        "passages_by_year_and_dimension": {y: dict(c) for y, c in sorted(by_year_dim.items())},
    }
    (OUT / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=1), encoding="utf-8")
    dims = list(DIMENSIONS)
    md = ["# Arms-control evidence coverage", "",
          f"Events found: {coverage['events_found']} ({coverage['events_by_discovery']}); "
          f"{coverage['events_found_only_by_retrieval']} only by bge-m3 retrieval.",
          f"Candidate passages: {coverage['passages']} from {coverage['events_with_passages']} events; "
          f"{coverage['attributed_passages']} are attributed to a named principal by a turn label "
          f"(roles: {coverage['passages_by_speaker_role']}).",
          f"By source tier: {coverage['passages_by_tier']}", "",
          "Gaps in this table mean the archive holds no matching passage, not that Russia was silent.", "",
          "| year | " + " | ".join(dims) + " |", "|---|" + "---|" * len(dims)]
    for y, c in coverage["passages_by_year_and_dimension"].items():
        md.append(f"| {y} | " + " | ".join(str(c.get(d, "")) for d in dims) + " |")
    (OUT / "coverage.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
