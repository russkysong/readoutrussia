"""audit_editorial_markers: threshold filter, ranking and report header."""
from scripts.check.audit_editorial_markers import flagged, scan_digest, write_report


def _item(i: str, *texts: str) -> dict:
    return {"id": i,
            "themes": [{"title": "", "en": t, "ru": "Т."} for t in texts]}


def test_scan_digest_counts_markers_per_marker():
    item = _item("a", "Notably, framing the talks, they noted the framing.")
    e = scan_digest(item)
    assert e["file"] == "a"
    assert e["hits"] == 3
    assert e["markers"] == {"notably": 1, "framing": 2}


def test_scan_digest_does_not_count_markers_in_the_russian_side():
    item = {"id": "a", "themes": [{"title": "", "en": "Plain text.", "ru": "Заметно, подчёркнуто."}]}
    assert scan_digest(item)["hits"] == 0


def test_flagged_applies_the_threshold():
    entries = [{"file": "a", "hits": 2, "markers": {}},
               {"file": "b", "hits": 1, "markers": {}},
               {"file": "c", "hits": 0, "markers": {}}]
    assert [e["file"] for e in flagged(entries, 2)] == ["a"]
    assert [e["file"] for e in flagged(entries, 1)] == ["a", "b"]


def test_write_report_ranks_by_hit_count_and_counts_in_the_header(tmp_path):
    entries = [{"file": "a", "hits": 2, "markers": {"explicitly": 1, "framing": 1}},
               {"file": "b", "hits": 5, "markers": {"notably": 3, "crucially": 2}}]
    path = tmp_path / "m.md"
    write_report(path, entries, {"a": "Digest A", "b": "Digest B"},
                 "2026-12-28", 2, 777)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# Editorial markers — generated 2026-12-28"
    assert "777 digests scanned, 2 flagged with >= 2 marker hits" in lines[2]
    # b has 5 hits: it must come before a.
    assert lines.index("### Digest B (`b`)") < lines.index("### Digest A (`a`)")
    assert "- 5 hits · crucially x2, notably x3" in lines
    assert "- 2 hits · explicitly, framing" in lines


def test_write_report_falls_back_to_the_digest_id_without_a_title(tmp_path):
    entries = [{"file": "x", "hits": 3, "markers": {"framing": 3}}]
    path = tmp_path / "m.md"
    write_report(path, entries, {}, "2026-12-28", 2, 5)
    assert "### x (`x`)" in path.read_text(encoding="utf-8")