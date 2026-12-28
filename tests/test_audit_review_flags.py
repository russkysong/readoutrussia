"""audit_review_flags.scan: western_wording and term_not_carried per theme."""
import gzip
from pathlib import Path

from scripts.check.audit_review_flags import scan

DIGEST = """\
---
title: "Брифинг"
source: "https://mid.ru/x"
---

## Key Theme 1: Dialogue

Russia is open to dialogue. The invasion cost is allegedly high.

**Key Russian Quotes:**
1. "Мы готовы к диалогу, но только на равноправной основе."
   **Translation:** We are ready for dialogue, but only on an equal footing.

## Key Theme 2: The operation

The war continues.

**Key Russian Quotes:**
1. "Спецоперация идёт по плану."
   **Translation:** The special operation is going to plan.

## Key Theme 3: The regime

The regime continued the offensive.

**Key Russian Quotes:**
1. "Киевский режим продолжил наступление."
   **Translation:** The Kiev regime continued the offensive.

---

# Анализ (русский)

## Ключевая тема 1: Диалог

Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.

**Ключевые цитаты:**
1. "Мы готовы к диалогу, но только на равноправной основе."

## Ключевая тема 2: Операция

Спецоперация идёт по плану, киевский режим об этом знает.

**Ключевые цитаты:**
1. "Спецоперация идёт по плану."

## Ключевая тема 3: Режим

Киевский режим продолжил наступление.

**Ключевые цитаты:**
1. "Киевский режим продолжил наступление."
"""


def _write(tmp_path: Path, text: str) -> Path:
    d = tmp_path / "digests"
    d.mkdir()
    p = d / "2026" / "x.md"
    p.parent.mkdir()
    p.write_text(text, encoding="utf-8")
    return p


def test_scan_flags_press_wording_and_dropped_official_terms(tmp_path):
    p = _write(tmp_path, DIGEST)
    rows = scan(p)
    ww = {(r["where"], r["detail"]) for r in rows if r["code"] == "western_wording"}
    tnc = {(r["where"], r["detail"]) for r in rows if r["code"] == "term_not_carried"}
    assert ("EN 1", "invasion") in ww
    assert ("EN 1", "allegedly") in ww
    # theme 2: RU carries спецоперация + киевский режим; EN prose carries
    # neither — the quotation gloss ("special operation") does not count.
    assert tnc == {("EN 2", "Спецопераци — English lacks it"),
                   ("EN 2", "киевский режим — English lacks it"),
                   ("EN 3", "Киевский режим — English lacks it")}


def test_scan_clean_theme_has_no_flags(tmp_path):
    text = DIGEST.replace("The invasion cost is allegedly high.", "The cost is high.")
    rows = scan(_write(tmp_path, text))
    assert not [r for r in rows if r["code"] == "western_wording" and r["where"] == "EN 1"]


def test_scan_reads_gzipped_snapshots(tmp_path):
    # The checked-in snapshot is .gz; scan detects by content, not suffix.
    d = tmp_path / "snap.json.gz"
    d.write_bytes(gzip.compress(DIGEST.encode("utf-8")))
    rows = scan(d)
    assert any(r["code"] == "western_wording" and r["detail"] == "invasion" for r in rows)