import json

import position_history as ph
from scripts.eval.position_eval import evaluate


def _row(rid, date, label, compared=None, cat="NS-1", split="heldout", review="pending", speaker="В.Путин"):
    return {"id": rid, "locator": f"src@{rid}", "event_date": date, "split": split, "dimension": "new_start",
            "category": cat, "change_label": label, "compared_with": compared, "proposition_en": "p",
            "speaker": speaker, "review": review}


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def test_only_reviewed_rows_shown_by_default(tmp_path, monkeypatch):
    draft = [_row("a", "2010-01-01", "first in archive"), _row("b", "2012-01-01", "reaffirmed", "a")]
    reviewed = [dict(draft[0], review="accepted"), dict(draft[1], review="pending")]
    monkeypatch.setattr(ph, "DRAFT_LABELS", tmp_path / "d.jsonl")
    monkeypatch.setattr(ph, "REVIEWED_LABELS", tmp_path / "r.jsonl")
    _write(tmp_path / "d.jsonl", draft)
    _write(tmp_path / "r.jsonl", reviewed)
    shown, pending = ph.load_records(drafts=False)
    assert [r["id"] for r in shown] == ["a"] and pending == 1
    assert len(ph.load_records(drafts=True)[0]) == 2


def test_markers_show_changes_without_inventing_continuity():
    rows = [_row("a", "2010-01-01", "first in archive"),
            _row("b", "2012-01-01", "reaffirmed", "a"),
            _row("c", "2014-01-01", "wording or emphasis changed", "b"),
            _row("d", "2016-01-01", "reaffirmed", "a", cat="NS-2")]
    lanes = {l["code"]: l for l in ph.build_view(rows, (2010, 2016))[0]["lanes"]}
    assert lanes["NS-1"]["bands"] == []
    assert lanes["NS-2"]["bands"] == []
    assert [m["kind"] for m in lanes["NS-1"]["markers"]] == ["first", "same", "wording"]
    assert [o["record"]["id"] for o in ph.observations(rows)] == ["c"]


def test_eval_counts_false_changes_and_attribution():
    draft = {r["locator"]: r for r in [_row("a", "2010-01-01", "wording or emphasis changed"),
                                       _row("b", "2011-01-01", "reaffirmed")]}
    reviewed = {"src@a": dict(draft["src@a"], change_label="reaffirmed", review="corrected"),
                "src@b": dict(draft["src@b"], review="accepted", speaker_correct=False)}
    held = evaluate(draft, reviewed)["heldout"]
    assert held["reviewed"] == 2
    assert held["false_change_detections"] == 1
    assert held["attribution_errors"] == 1
    assert held["change_label_agreement"] == "1/2 (50%)"


def test_reaffirmation_does_not_establish_continuity_across_an_archive_gap():
    rows = [_row("a", "2010-01-01", "first in archive"),
            _row("b", "2020-01-01", "reaffirmed", "a")]
    assert ph.build_view(rows, (2010, 2020))[0]["lanes"][0]["bands"] == []


def test_change_observation_requires_comparable_earlier_evidence():
    earlier = _row("a", "2010-01-01", "first in archive")
    later = _row("b", "2012-01-01", "explicit position changed", "a")
    assert ph.observations([later]) == []
    assert ph.observations([dict(earlier, dimension="missile_defence"), later]) == []
    assert ph.observations([dict(earlier, event_date="2013-01-01"), later]) == []


def test_evidence_extraction_keeps_long_runs_instead_of_dropping_them():
    from scripts.eval.position_evidence import _passages
    from verify_quotes import SourceText
    raw = "Договор СНВ продляется. " * 150
    spans = _passages(SourceText.from_text("official_text", "sample", raw))
    assert spans and spans[0][0] == 0 and spans[-1][1] >= len(raw.rstrip())


def test_coverage_deduplicates_official_and_video_representations(monkeypatch):
    monkeypatch.setattr(ph, "_read_jsonl", lambda _: [
        {"event_date": "2020-01-01", "event": "yt:abcdefghijk"}])
    items = [{"date": "2020-01-01", "rel": "mfa_a.md", "source": "https://youtu.be/abcdefghijk", "official": "https://mid.ru/ru/x/123456/"},
             {"date": "2020-01-01", "rel": "midru_a.md", "source": "https://mid.ru/ru/x/123456/"}]
    assert ph.coverage_by_year(items)[0]["events"] == 1


def test_discovery_searches_sources_when_digest_omitted_the_topic(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    import scripts.eval.position_evidence as evidence
    from verify_quotes import SourceText
    (tmp_path / "digests").mkdir()
    (tmp_path / "digests" / "sample.md").write_text('---\nsource: "https://mid.ru/example"\n---\nКраткий текст о сотрудничестве.')
    monkeypatch.setattr(evidence, "ROOT", tmp_path)
    monkeypatch.setattr(evidence, "load_sources", lambda *_: [SourceText.from_text("official_text", "sample", "Договор СНВ продляется.")])
    monkeypatch.setattr(evidence, "RETRIEVAL_QUERIES", ())
    monkeypatch.setitem(sys.modules, "retriever", SimpleNamespace(Retriever=lambda: None))
    found = evidence._found_by({"event": {"rel": "sample.md"}})
    assert "source_keyword" in found["event"]


def test_coverage_section_renders_without_hedges(monkeypatch):
    import app as app_module
    row = {"year": "2024", "events": 3, "with_passage": 1, "w_total": 100.0, "w_hit": 33.3}
    monkeypatch.setattr(ph, "coverage_by_year", lambda items: [row])
    r = app_module.app.test_client().get("/positions/arms-control/")
    assert r.status_code == 200
    html = r.data.decode()
    section = html[html.index('aria-labelledby="cov-h"'):]
    section = section[:section.index("</section>")]
    assert '<h2 id="cov-h">Coverage</h2>' in section
    assert "<th scope=\"row\">2024</th><td>3</td><td>1</td>" in section
    assert "Each evidence record names its source tier." in section
    for hedge in ("uncertainty", "not said", "not all official", "establish continuity", "mis-hear"):
        assert hedge not in section
