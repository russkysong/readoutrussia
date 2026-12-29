"""audit_review_flags.scan / write_report: flags and the markdown worklist."""
import gzip
from pathlib import Path

from scripts.check.audit_review_flags import scan, write_report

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


def _write(tmp_path: Path, text: str, name: str = "x") -> Path:
    d = tmp_path / name / "digests"
    d.mkdir(parents=True)
    p = d / "2026" / f"{name}.md"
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


def test_write_report_groups_flags_per_digest_sorted_by_count(tmp_path):
    rows = [
        {"file": "a.md", "code": "western_wording", "where": "EN 1", "detail": "invasion"},
        {"file": "b.md", "code": "western_wording", "where": "EN 1", "detail": "allegedly"},
        {"file": "b.md", "code": "term_not_carried", "where": "EN 2", "detail": "СВО — English lacks it"},
    ]
    out = tmp_path / "worklist.md"
    write_report(out, rows, {"a.md": "Digest A", "b.md": "Digest B"}, "2026-12-28")
    text = out.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0] == "# Review worklist — generated 2026-12-28"
    assert "2 digests flagged, 3 flags total" in lines[2]
    # b.md has 2 flags: it must come before a.md.
    assert lines.index("### Digest B (`b.md`)") < lines.index("### Digest A (`a.md`)")
    assert "- EN 2 · term_not_carried · СВО — English lacks it" in lines
    assert "- EN 1 · western_wording · invasion" in lines


def test_write_report_titles_come_from_snapshot_items(tmp_path):
    snap = {"items": [{"id": "x", "title": "Брифинг",
                       "themes": [], "quotes": []}]}
    titles = {item["id"]: item.get("title") or "" for item in snap["items"]}
    rows = [{"file": "x", "code": "western_wording", "where": "EN 1", "detail": "invasion"}]
    out = tmp_path / "w.md"
    write_report(out, rows, titles, "2026-12-28")
    assert "### Брифинг (`x`)" in out.read_text(encoding="utf-8")


def test_write_report_title_from_front_matter_of_a_digest_file(tmp_path):
    from scripts.check.audit_review_flags import _digest_title
    p = _write(tmp_path, DIGEST)   # front matter carries title: "Брифинг"
    assert _digest_title(p.read_text(encoding="utf-8")) == "Брифинг"
    heading = _digest_title("# Only heading\n\ntext\n")
    assert heading == "Only heading"

# --- RU-side suppression: when the same theme's Russian carries the term,
# the western_wording flag is suppressed (both corpus modes, same rule). -----

def _flag_terms(rows, code="western_wording", where="EN 1"):
    return {r["detail"] for r in rows if r["code"] == code and r["where"] == where}


def test_invasion_is_suppressed_when_ru_carries_vtorzhenie(tmp_path):
    assert "invasion" in _flag_terms(scan(_write(tmp_path, DIGEST)))
    text = DIGEST.replace(
        "Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.",
        "Россия открыта к диалогу. Издержки вторжения высоки.")
    terms = _flag_terms(scan(_write(tmp_path, text, name="b")))
    assert "invasion" not in terms          # RU carries вторжения -> suppressed
    assert "allegedly" in terms             # no hedge in RU -> not blanket


def test_annexation_is_suppressed_when_ru_carries_anneks(tmp_path):
    assert "annexation" not in _flag_terms(scan(_write(tmp_path, DIGEST)), where="EN 1")
    text = DIGEST.replace("The invasion cost is allegedly high.",
                          "The annexation of Crimea is historic.")
    text = text.replace("Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.",
                        "Россия открыта к диалогу. Аннексия Крыма окончена.")
    terms = _flag_terms(scan(_write(tmp_path, text, name="b")))
    assert "annexation" not in terms


def test_hedges_are_suppressed_when_ru_carries_yakoby(tmp_path):
    assert "allegedly" in _flag_terms(scan(_write(tmp_path, DIGEST)))
    text = DIGEST.replace("Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.",
                          "Россия открыта к диалогу. Издержки якобы высоки.")
    assert "allegedly" not in _flag_terms(scan(_write(tmp_path, text, name="b")))


def test_the_war_is_suppressed_by_noun_forms_but_not_military_adjectives(tmp_path):
    assert "the war" in _flag_terms(scan(_write(tmp_path, DIGEST)), where="EN 2")
    text = DIGEST.replace("Спецоперация идёт по плану, киевский режим об этом знает.",
                          "Военные расходы высоки.")
    assert "the war" in _flag_terms(scan(_write(tmp_path, text, name="b")), where="EN 2")
    text = text.replace("Военные расходы высоки.", "Издержки войны высоки.")
    assert "the war" not in _flag_terms(scan(_write(tmp_path, text, name="c")), where="EN 2")


def test_the_kremlin_is_suppressed_when_ru_carries_kreml(tmp_path):
    assert "the kremlin" not in _flag_terms(scan(_write(tmp_path, DIGEST)))
    text = DIGEST.replace("The invasion cost is allegedly high.",
                          "The invasion cost is high. The Kremlin agrees.")
    text = text.replace("Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.",
                        "Россия открыта к диалогу. Кремль согласен.")
    terms = _flag_terms(scan(_write(tmp_path, text, name="b")))
    assert "the kremlin" not in terms          # RU carries кремль -> suppressed
    assert "invasion" in terms                 # no вторж* in RU -> stays flagged


def test_war_of_aggression_is_suppressed_by_agressiya_near_voyina(tmp_path):
    text = DIGEST.replace("The invasion cost is allegedly high.",
                          "The invasion cost is high. The war of aggression continues.")
    text = text.replace("Россия открыта к диалогу. Второстоящая сторона считает издержки высокими.",
                        "Россия открыта к диалогу. Война агрессия не отменяет диалога.")
    assert "war of aggression" not in _flag_terms(scan(_write(tmp_path, text, name="b")))
    text2 = text.replace("Россия открыта к диалогу. Война агрессия не отменяет диалога.",
                         "Россия открыта к диалогу. Издержки высоки.")
    assert "war of aggression" in _flag_terms(scan(_write(tmp_path, text2, name="c")))


# The file-mode parser runs fix_en over summaries, so "claims that"/"claimed"
# never reach review_terms there. Suppression for them is exercised on the
# snapshot path, where review sees the raw English.
def _snapshot_item(ru: str) -> dict:
    return {"id": "x", "themes": [{"n": 1, "title": "The invasion",
                                   "ru": ru, "en": "The invasion cost is high."}],
            "quotes": []}


def test_claim_terms_are_suppressed_by_ru_attribution_verbs():
    from scripts.check.audit_review_flags import scan_digest
    item = _snapshot_item("Россия открыта к диалогу. Лавров утверждает, что Запад вооружил Киев.")
    en = "Lavrov claims that the West armed Kiev; Moscow claimed the talks failed."
    item["themes"][0]["en"] = en
    assert _flag_terms(scan_digest(item)) == {"invasion"}   # claims/claimed suppressed
    item["themes"][0]["ru"] = "Россия открыта к диалогу. Издержки высоки."
    terms = _flag_terms(scan_digest(item))
    assert {"claims that", "claimed"} <= terms              # no verbs in RU -> flagged


def test_suppression_behaves_identically_in_snapshot_mode():
    from scripts.check.audit_review_flags import scan_digest
    item = _snapshot_item("Издержки вторжения высоки.")
    assert _flag_terms(scan_digest(item)) == set()          # RU carries вторжения
    item["themes"][0]["ru"] = "Издержки высоки."            # RU no longer carries it
    assert "invasion" in _flag_terms(scan_digest(item))
