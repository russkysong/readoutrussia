"""One list, shareable filters, plain dates, and the unpublished positions page."""
from pathlib import Path

import app as app_module
import topic_pages
from tests.test_freeze_compile import _ns_from_freeze

ROOT = Path(__file__).resolve().parents[1]
client = app_module.app.test_client()


def test_one_list_without_length_switch():
    html = client.get("/").data.decode()
    assert "setBand" not in html and "band-seg" not in html
    assert "<h1" in html


def test_filters_are_kept_in_the_address():
    html = client.get("/").data.decode()
    for name in ("speaker", "topic", "titles"):
        assert f"params.get('{name}')" in html
    assert "readUrlFilters();\napplyTitleLang();\nbootDigestList();" in html
    topic = (ROOT / "templates/topic.html").read_text(encoding="utf-8")
    assert "{ thread: 'thread', spk: 'speaker', year: 'year' }" in topic


def test_failed_loads_offer_another_try():
    html = client.get("/").data.decode()
    assert "Could not load summaries." in html and "Could not load this summary." in html
    assert html.count("Try again") == 2


def test_day_filter():
    day = app_module.app.jinja_env.filters["day"]
    assert day("2026-12-05") == "5 Dec 2026"
    assert day("") == ""


def test_summary_names_speaker_and_format():
    item = next(i for i in app_module._load_index() if i["category"].startswith("lavrov") and i["format"] == "interview")
    for prefix in ("c", "d"):
        html = client.get(f"/{prefix}/{item['id']}").data.decode()
        meta = html[html.index('<dl class="digest-meta">'):]
        meta = meta[:meta.index("</dl>")]
        assert "Lavrov" in meta and "Interview" in meta


def test_every_digest_has_its_own_english_title():
    for item in app_module._load_index():
        text = (app_module.DIGESTS_DIR / item["rel"]).read_text(encoding="utf-8")
        fm, body = app_module._parse_fm(text)
        headings = "\n".join(line for line in body.splitlines() if not line.startswith("## "))
        assert app_module._extract_title_en(fm, headings), item["rel"]


def test_topic_rows_list_what_is_covered():
    scope = "What Russian officials say about X: a, b and c. Themes are included when they fit."
    assert topic_pages._covers(scope) == "A, b and c."


def test_positions_page_is_dropped_only_while_empty(tmp_path, monkeypatch):
    import shutil

    import position_history
    ns = _ns_from_freeze("_drop_empty_positions")
    ns.update(PUBLIC=tmp_path, shutil=shutil)
    page = tmp_path / "positions" / "arms-control"
    page.mkdir(parents=True)
    monkeypatch.setattr(position_history, "load_records", lambda drafts: ([{"id": 1}], 0))
    ns["_drop_empty_positions"]()
    assert page.is_dir()
    monkeypatch.setattr(position_history, "load_records", lambda drafts: ([], 3))
    ns["_drop_empty_positions"]()
    assert not page.exists()
