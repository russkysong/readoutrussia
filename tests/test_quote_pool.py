"""Quote-pool consistency scan (audit_quote_pool) + the per-digest quote audit.

audit_quote_pool.scan_digest / scan_corpus: repeat_quote, quote_gloss_drift,
gloss_reused — the corpus-level consistency check (audit-method §4.8).
audit_quotes.audit / rate: per-digest verified-quote rate from cached sources.
"""
import gzip
import json
from pathlib import Path

from scripts.check.audit_quote_pool import scan_corpus, scan_digest, write_report
from scripts.check.audit_quotes import audit, rate

Q1 = "Мы готовы к диалогу, но только на равноправной основе."
G1 = "We are ready for dialogue, but only on an equal footing."
Q2 = "Спецоперация идёт по плану."
G2 = "The special operation is going to plan."


def _item(i: str, quotes: list[list[str]]) -> dict:
    return {"id": i, "title": "", "themes": [], "quotes": quotes}


def test_repeat_quote_is_flagged_when_the_same_gloss_is_used_twice():
    rows = scan_digest(_item("a", [[Q1, G1], [Q2, G2], [Q1, G1]]))
    assert [r["code"] for r in rows] == ["repeat_quote"]
    assert rows[0]["where"] == "intra" and rows[0]["file"] == "a"
    assert Q1 in rows[0]["detail"]


def test_same_quote_with_a_different_gloss_is_drift_not_repeat():
    rows = scan_digest(_item("a", [[Q1, G1], [Q1, "We are ready for dialogue, on equal terms."]]))
    assert [r["code"] for r in rows] == ["quote_gloss_drift"]


def test_gloss_case_and_punctuation_only_differences_are_not_drift():
    # A repeat with a case/punctuation-only gloss variation is still a repeat.
    rows = scan_digest(_item("a", [[Q1, G1], [Q1, G1.lower().replace(",", "")]]))
    assert [r["code"] for r in rows] == ["repeat_quote"]


def test_gloss_with_a_real_word_change_is_drift_not_repeat():
    rows = scan_digest(_item("a", [[Q1, G1], [Q1, "We are ready for dialogue, on equal terms."]]))
    assert [r["code"] for r in rows] == ["quote_gloss_drift"]


def test_quotes_without_an_english_gloss_are_ignored():
    rows = scan_digest(_item("a", [[Q1, ""], [Q1, None], [Q2, G2]]))
    assert not rows


def test_cross_digest_drift_names_the_other_gloss():
    rows = scan_corpus([_item("a", [[Q1, G1]]), _item("b", [[Q1, "We are ready, on equal terms."]])])
    drift = {(r["file"], r["detail"]) for r in rows if r["code"] == "quote_gloss_drift"}
    assert drift == {("a", "also: We are ready, on equal terms."),
                     ("b", f"also: {G1}")}


def test_one_gloss_for_two_different_quotes_is_reuse_not_drift():
    rows = scan_corpus([_item("a", [[Q1, G1], [Q2, G1]])])
    assert [r["code"] for r in rows] == ["gloss_reused", "gloss_reused"]
    assert all(r["file"] == "a" for r in rows)


def test_gloss_reused_row_names_the_other_quote_not_itself():
    # Intra-digest pair: each row names the partner's Russian quote, so the
    # first row (Q1) must name Q2 and not itself.
    rows = scan_corpus([_item("a", [[Q1, G1], [Q2, G1]])])
    details = [r["detail"] for r in rows]
    assert details == [f"same English gloss as quote first seen in {Q2[:60]}",
                       f"same English gloss as quote first seen in {Q1[:60]}"]
    # Cross-digest pair: each row names the partner digest's id.
    rows = scan_corpus([_item("a", [[Q1, G1]]), _item("b", [[Q2, G1]])])
    detail = {r["file"]: r["detail"] for r in rows}
    assert detail == {"a": "same English gloss as quote first seen in b",
                      "b": "same English gloss as quote first seen in a"}


def test_a_quote_glossed_identically_in_two_digests_is_clean():
    assert not scan_corpus([_item("a", [[Q1, G1]]), _item("b", [[Q1, G1]])])


def test_scan_reads_gzipped_snapshots(tmp_path):
    # Same detection as audit_review_flags: by content, not suffix.
    d = tmp_path / "snap.json.gz"
    payload = {"items": [{"id": "x", "quotes": [[Q1, G1], [Q1, G1]]}]}
    d.write_bytes(gzip.compress(json.dumps(payload, ensure_ascii=False).encode("utf-8")))
    from scripts.check.audit_review_flags import _read_text
    assert scan_digest(json.loads(_read_text(d))["items"][0])[0]["code"] == "repeat_quote"


DIGEST = (
    "---\nsource: \"https://youtu.be/abcdefghijk\"\n---\n\n"
    "## Key Theme 1: Dialogue\n\nSummary.\n\n"
    f'**Key Russian Quotes:**\nQ1: "{G1}"\n   **Translation:** {G1}\n\n'
    "# Анализ (русский)\n\n## Ключевая тема 1: Диалог\n\nРезюме.\n\n"
    f'**Ключевые цитаты:**\n1. "{Q1}"\n'
)


def _write_digest(path: Path) -> Path:
    (path.parent / "2026").mkdir(parents=True, exist_ok=True)
    p = path.parent / "2026" / "abcdefghijk.md"
    p.write_text(DIGEST, encoding="utf-8")
    return path.parent


def test_audit_quotes_rates_each_digest_from_its_cached_source(tmp_path, monkeypatch):
    import scripts.check.audit_quotes as aq
    import transcript_view as tv
    digests = _write_digest(tmp_path / "d")
    # video id "abcdefghijk" resolves via the 11-char stem rule; point the
    # backfill dir at a cached transcript so a source exists.
    (tmp_path / "abcdefghijk.txt").write_text(Q1, encoding="utf-8")
    monkeypatch.setattr(tv, "BACKFILL_DIR", tmp_path)
    rows = aq.audit(digests)
    assert [r["file"] for r in rows] == ["2026/abcdefghijk.md"]
    assert rows[0]["tier"] == "cached_text_unlabelled"   # no caption file on this box
    assert rows[0]["quotes"] == 1 and rows[0]["verified"] == 1
    assert rate(rows[0]) == 1.0


def test_audit_quotes_skips_repair_copies_and_archives(tmp_path):
    import scripts.check.audit_quotes as aq
    digests = _write_digest(tmp_path / "d")
    (digests / "2026" / "abcdefghijk.pre_repair.md").write_text(DIGEST, encoding="utf-8")
    (digests / "archive").mkdir()
    (digests / "archive" / "old.md").write_text(DIGEST, encoding="utf-8")
    assert [r["file"] for r in aq.audit(digests)] == ["2026/abcdefghijk.md"]


def test_write_report_groups_flags_per_digest_sorted_by_count(tmp_path):
    rows = [
        {"file": "a", "code": "repeat_quote", "where": "intra", "detail": Q1},
        {"file": "b", "code": "quote_gloss_drift", "where": "cross", "detail": "also: X"},
        {"file": "b", "code": "gloss_reused", "where": "cross", "detail": "same English gloss as quote first seen in y"},
    ]
    out = tmp_path / "worklist.md"
    write_report(out, rows, {"a": "Digest A", "b": "Digest B"}, "2026-12-28")
    text = out.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0] == "# Quote-pool worklist — generated 2026-12-28"
    assert "2 digests flagged, 3 flags total" in lines[2]
    assert "gloss_reused 1" in lines[2] and "quote_gloss_drift 1" in lines[2]
    assert "repeat_quote 1" in lines[2]
    # b has 2 flags: it must come before a.
    assert lines.index("### Digest B (`b`)") < lines.index("### Digest A (`a`)")
    # Quote-pool bullets carry no position, unlike the review worklist.
    assert "- gloss_reused · same English gloss as quote first seen in y" in lines
    assert "- repeat_quote · " + Q1 in lines


def test_write_report_titles_come_from_snapshot_items(tmp_path):
    titles = {"x": "Пресс-конференция"}
    rows = [{"file": "x", "code": "repeat_quote", "where": "intra", "detail": Q1}]
    out = tmp_path / "w.md"
    write_report(out, rows, titles, "2026-12-28")
    assert "### Пресс-конференция (`x`)" in out.read_text(encoding="utf-8")


def test_write_report_falls_back_to_the_digest_id_without_a_title(tmp_path):
    rows = [{"file": "x", "code": "gloss_reused", "where": "cross", "detail": "same gloss as b"}]
    out = tmp_path / "w.md"
    write_report(out, rows, {}, "2026-12-28")   # snapshot item with no title
    assert "### x (`x`)" in out.read_text(encoding="utf-8")

# --- fix_quote_pool.repair_items: dedupe, gloss unification, fragment drop.

from scripts.repair.fix_quote_pool import repair_items


def test_repair_dedupes_identical_pairs_keeping_the_first():
    item = _item("a", [[Q1, G1], [Q2, G2], [Q1, G1]])
    changed, dropped, rewrote = repair_items([item])
    assert (changed, dropped, rewrote) == (1, 1, 0)
    assert item["quotes"] == [[Q1, G1], [Q2, G2]]


def test_repair_dedupe_keeps_a_repeat_whose_gloss_differs():
    # Same RU, different gloss: unified to the first gloss (b), then the
    # repeat becomes an identical pair and is dropped (a).
    item = _item("a", [[Q1, G1], [Q2, G2], [Q1, "We are ready for dialogue, on equal terms."]])
    changed, dropped, rewrote = repair_items([item])
    assert (changed, dropped, rewrote) == (1, 1, 1)
    assert item["quotes"] == [[Q1, G1], [Q2, G2]]


def test_repair_unifies_gloss_to_the_first_occurrence_in_snapshot_order():
    items = [_item("a", [[Q1, G1]]),
             _item("b", [[Q1, "We are ready, on equal terms."]])]
    changed, dropped, rewrote = repair_items(items)
    assert (changed, dropped, rewrote) == (1, 0, 1)
    assert items[1]["quotes"] == [[Q1, G1]]


def test_repair_drops_a_truncated_fragment_sharing_a_full_quote_gloss():
    short = "Недавно в"
    full = "Недавно в Ankara прошёл концерт."
    item = _item("a", [[short, G1], [full, G1]])
    changed, dropped, rewrote = repair_items([item])
    assert (changed, dropped, rewrote) == (1, 1, 0)
    assert item["quotes"] == [[full, G1]]


def test_repair_keeps_a_fragment_whose_gloss_differs_from_the_full_quote():
    short = "Недавно в"
    item = _item("a", [[short, "A ceremonial concert"], ["Недавно в Ankara прошёл концерт.", G1]])
    changed, dropped, rewrote = repair_items([item])
    assert (changed, dropped, rewrote) == (0, 0, 0)
    assert item["quotes"] == [[short, "A ceremonial concert"],
                              ["Недавно в Ankara прошёл концерт.", G1]]


def test_repair_is_idempotent():
    items = [_item("a", [[Q1, G1], [Q2, G2], [Q1, G1], [Q1, "Another gloss."]])]
    assert repair_items(items) == (1, 2, 1)
    first = json.loads(json.dumps(items[0]))
    assert repair_items(items) == (0, 0, 0)
    assert items[0] == first


def test_repair_dry_run_leaves_a_gzipped_snapshot_untouched(tmp_path):
    from scripts.repair.fix_quote_pool import main as qp_main
    import sys as _sys
    p = tmp_path / "snap.json.gz"
    payload = {"items": [_item("a", [[Q1, G1], [Q1, G1]])]}
    before = gzip.compress(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    p.write_bytes(before)
    old_argv = _sys.argv
    _sys.argv = ["fix_quote_pool.py", "--dry-run", "--snapshot", str(p)]
    try:
        assert qp_main() == 0
    finally:
        _sys.argv = old_argv
    assert p.read_bytes() == before
