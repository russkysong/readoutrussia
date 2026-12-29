"""Diplomatic Broadsheet redesign: markup contracts the browser checks rely on (R1–R16)."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

import app as app_module
from app import app, compute_hot_topics, trend_points

ROOT = Path(__file__).parent.parent
BROADSHEET = (ROOT / "static/css/broadsheet.css").read_text(encoding="utf-8")
TOPICS_CSS = (ROOT / "static/css/topics.css").read_text(encoding="utf-8")


def _soup(path):
    r = app.test_client().get(path)
    assert r.status_code == 200, path
    return BeautifulSoup(r.data.decode(), "html.parser"), r.data.decode()


def _visible_text(soup):
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.get_text(" ")


@pytest.mark.parametrize("path", ["/", "/topics/"])
def test_masthead_wordmark_menu_and_skip_link(path):
    soup, html = _soup(path)
    head = soup.select_one("header.masthead")
    assert head.select_one(".wordmark").get_text(strip=True) == "readoutrussia"
    menu = head.select_one("button.menu-btn")
    assert menu.get_text(strip=True) == "Menu"
    assert menu["aria-expanded"] == "false" and menu["aria-controls"] == "site-menu"
    assert soup.select_one("a.skip-link")["href"] == "#main" and soup.select_one("#main")
    assert soup.select_one('.site-nav a[aria-current="page"]')
    # Site chrome only: summary titles are source text and may say "readout".
    chrome = " ".join(_visible_text(el) for el in soup.select("header.masthead, .utility, footer.site-footer, .tp-lede"))
    assert not re.search(r"\bReadout(\s+Russia)?\b|readout-russia", chrome)
    assert 'href="https://readoutrussia.russkysong.com/' in html or path != "/"
    assert "static.cloudflareinsights.com/beacon.min.js" in html


def test_home_defaults_to_english_titles_and_has_filters_drawer():
    soup, html = _soup("/")
    assert soup.select_one("h1").get_text(strip=True) == "Official Russian statements"
    en = soup.select_one('.lang-toggle .lt[data-lang="en"]')
    ru = soup.select_one('.lang-toggle .lt[data-lang="ru"]')
    assert en["aria-pressed"] == "true" and ru["aria-pressed"] == "false"
    assert "localStorage.getItem('titleLang') === 'ru' ? 'ru' : 'en'" in html

    btn = soup.select_one("#filters-btn")
    assert btn["aria-expanded"] == "false" and btn["aria-controls"] == "filters-drawer"
    drawer = soup.select_one("#filters-drawer")
    assert drawer.has_attr("hidden")
    labels = [p.get_text(strip=True) for p in drawer.select(".drawer-label")]
    assert labels == ["Format", "Country or bloc", "Period", "Length", "Quotes"]
    assert all(b.has_attr("aria-pressed") for b in drawer.select("button.opt"))
    assert drawer.select_one('#country-row .opt[data-country=""]')["aria-pressed"] == "true"
    assert drawer.select_one("#country-select") and drawer.select_one("#famous-filter")
    assert all(b.has_attr("aria-pressed") for b in soup.select("#spk-row .chip"))

    count = soup.select_one("#result-count")
    assert count["aria-live"] == "polite" and re.fullmatch(r"\d+ summaries", count.get_text(strip=True))
    assert soup.select_one("#q")["type"] == "search"


def test_home_history_uses_push_state_and_reads_every_filter_from_the_url():
    _, html = _soup("/")
    assert "history.pushState(" in html and "replaceState" not in html
    assert "addEventListener('popstate'" in html
    for param in ("q", "speaker", "topic", "fmt", "country", "period", "length", "quotes"):
        assert re.search(rf"\b{param}:", html), param
    assert "params.get('fmt')" in html


def test_clear_search_and_clear_filters_are_separate():
    soup, _ = _soup("/")
    assert soup.select_one("#empty-clear-search").get_text(strip=True) == "Clear search"
    assert soup.select_one("#empty-clear-filters").get_text(strip=True) == "Clear filters"
    assert soup.select_one("#clear-filters").has_attr("hidden")


def test_list_rows_keep_source_and_duration_in_separate_slots():
    _, html = _soup("/")
    assert "metaSpan('m-src'" in html and "metaSpan('m-dur'" in html
    assert "-webkit-line-clamp: unset" in BROADSHEET


def test_hot_topics_carry_weekly_series_and_render_as_straight_line_chart(monkeypatch):
    items = [{"date": "2026-07-01", "keywords": ["sanctions"]},
             {"date": "2026-06-20", "keywords": ["sanctions"]},
             {"date": "2026-04-05", "keywords": ["sanctions"]}]
    hot = compute_hot_topics(items, min_count=2)
    assert len(hot[0]["series"]) == 13 and sum(hot[0]["series"]) == 3

    monkeypatch.setattr(app_module, "compute_hot_topics",
                        lambda _items: [{"label": "sanctions", "count": 3, "rising": False,
                                         "series": [0, 1, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 1]}])
    soup, _ = _soup("/")
    row = soup.select_one('.agenda-row[data-topic="sanctions"]')
    # Stored label, not restyled to "Sanctions".
    assert row.select_one(".agenda-row-label").get_text(strip=True) == "sanctions"
    assert row.select_one(".agenda-rank").get_text(strip=True) == "1"
    assert not row.select("svg") and not row.select(".badge-rising")
    # One chart for the panel, not a sparkline per row.
    panel = soup.select_one(".topics-panel")
    assert len(panel.select("svg.trend")) == 1
    svg = panel.select_one(".topics-chart svg.trend")
    assert len(svg.select("polyline")) == 1 and not svg.select("path, circle")
    assert len(svg.select("rect.trend-pt")) == 13
    assert panel.select_one(".chart-cap").get_text(" ", strip=True).startswith("Mentions, sanctions")


def test_home_is_broadsheet_bands_with_full_list_below(monkeypatch):
    monkeypatch.setattr(app_module, "_lead_statement", lambda _item: {
        "id": "abc1234567", "speaker": "Elvira Nabiullina", "date": "2026-12-18", "format": "Q&A",
        "title": "Key rate press conference", "title_ru": "Пресс-конференция", "en": "The rate stays.",
        "ru": "Ставка сохранена.", "n_themes": 6, "domain": "cbr.ru", "duration": "1 h 14 min"})
    soup, _ = _soup("/")
    nav = {a.get_text(strip=True): a["href"] for a in soup.select(".site-nav a")}
    assert nav["Countries and blocs"] == "/topics/#hub-relations" and nav["About"] == "#about"
    assert soup.select_one("footer.site-footer#about")
    assert soup.select_one("header.masthead #masthead-search")
    assert len(soup.select("h1")) == 1

    lead = soup.select_one("article.lead")
    assert [s.get_text(strip=True) for s in lead.select(".lead-meta > *")] == ["Elvira Nabiullina", "18 Dec 2026", "Q&A"]
    assert lead.select_one(".lead-ru-title")["lang"] == "ru"
    assert lead.select_one(".lead-col-ru p")["lang"] == "ru"
    assert lead.select_one(".lead-more").get_text(strip=True) == "Read full 6-theme summary"
    assert [s.get_text(strip=True) for s in lead.select(".lead-slots > span")] == ["Source:cbr.ru", "Duration:1 h 14 min"]

    heads = [h.get_text(strip=True) for h in soup.select(".ledger .band-h")]
    assert heads == ["Latest from each speaker", "Latest bilateral meetings"]
    assert soup.select_one(".all-summaries #sidebar-list #list-more")
    # Metadata sits in separate slots, never chained with middots or pipes.
    for el in soup.select(".lead-meta, .lead-slots, .band-note"):
        assert not re.search(r"[·|]", el.get_text())


def test_lead_excerpt_keeps_source_words():
    text = "**First** sentence here. " + " ".join(f"w{i}" for i in range(80))
    out = app_module._excerpt(text)
    assert out.startswith("First sentence here.") and out.endswith("…")
    assert all(tok in text for tok in out.rstrip("…").split())
    assert app_module._excerpt("Short [linked](https://x.ru) text.") == "Short linked text."


def test_trend_points_draw_every_point_left_to_right():
    pts = trend_points([0, 4, 2])
    assert [x for x, _ in pts] == sorted(x for x, _ in pts) and len(pts) == 3
    assert pts[1][1] < pts[2][1] < pts[0][1]
    assert trend_points([]) == []


def test_duration_and_domain_filters():
    assert app_module._duration("01:23:45") == "1 h 24 min"
    assert app_module._duration("00:12:30") == "13 min"
    assert app_module._duration("00:00:00") == ""
    assert app_module._domain("https://www.kremlin.ru/events/1") == "kremlin.ru"


def _render(template, **kw):
    themes = [{"n": 1, "title_en": "Energy", "title_ru": "Энергетика", "summary_en": "Supplies rose.",
               "summary_ru": "Поставки выросли.", "exchange_mode": "none",
               "quotes": [{"ru": "Поставки газа выросли.", "en": "Gas supplies rose."}],
               "evidence": [{"n": 1, "anchor": "tr-row-0", "start_row": 0, "end_row": 0}]}]
    fm = {"title": "Заявление", "title_en": "Statement", "date": "2026-12-18", "duration": "00:45:00",
          "source": "https://www.youtube.com/watch?v=x", "official": "http://kremlin.ru/events/1"}
    with app.test_request_context("/d/abc"):
        from flask import render_template
        return BeautifulSoup(render_template(template, fm=fm, themes=themes, id="abc", has_transcript=True, **kw),
                             "html.parser")


def test_reader_heading_hierarchy_citations_dates_and_lang():
    page = _render("digest.html")
    heads = [h.name for h in page.find_all(re.compile(r"^h[1-6]$"))]
    assert heads[0] == "h1" and heads[1] == "h2"
    assert page.select_one("h1 .digest-heading-sub")["lang"] == "ru"
    assert page.select_one(".s-ru")["lang"] == "ru" and page.select_one(".theme-title-ru")["lang"] == "ru"
    link = page.select_one(".evidence-footnotes a")
    assert link.get_text(strip=True) == "Transcript passage"
    assert page.select_one(".digest-meta time").get_text(strip=True) == "18 Dec 2026"
    slots = {dt.get_text(strip=True): dd.get_text(strip=True)
             for dt, dd in ((s.dt, s.dd) for s in page.select(".meta-slot"))}
    assert slots["Duration"] == "45 min" and slots["Source"] == "kremlin.ru" and slots["Video"] == "youtube.com"
    assert page.select_one("a.skip-link")["href"] == "#main"

    pane = _render("content.html")
    assert pane.select_one(".digest-heading").name == "h2"
    assert pane.select_one(".theme-title").name == "h3"


def test_topics_hub_is_two_hairline_columns_and_topic_page_has_back_link(monkeypatch):
    import topic_pages as tp

    defn = {"slug": "ai", "title_en": "Artificial intelligence", "title_ru": "Искусственный интеллект",
            "scope_en": "What Russian officials say about AI: rules and the economy.",
            "match": {"title": ["\\bAI\\b"]}, "threads": [{"key": "rules", "en": "Rules", "terms": ["rule"]}]}
    themes = [{"n": 1, "title_en": "AI rules", "title_ru": "Правила ИИ", "summary_en": "", "summary_ru": "",
               "quotes": [{"ru": "Первое.", "en": "First."}]}]
    items = [{"id": "d1", "date": "2026-05-01", "categories": ["putin_x"], "category": "putin_x",
              "format": "briefing", "display_title": "Event", "official": ""}]
    view = tp.build_topic(defn, items, lambda it: (themes, "В.В.Путин"))
    relations = {**view, "slug": "china", "kind": "relations", "title_en": "China", "title_ru": "Китай"}
    monkeypatch.setattr(app_module, "_topic_views",
                        lambda: ({"ai": defn, "china": {**defn, "slug": "china"}}, {"ai": view, "china": relations}))
    hub, _ = _soup("/topics/")
    assert [h.get_text(strip=True) for h in hub.select(".tp-hub-col h2")] == ["Themes", "Countries and regions"]
    assert hub.select_one('.tp-hub-ru[lang="ru"]')

    page, _ = _soup("/topics/ai/")
    assert page.select_one(".tp-back a")["href"] == "/topics/"
    assert page.select_one('h1 .tp-ru-title[lang="ru"]')
    assert re.search(r"Appears in \d+ summar", page.select_one(".tp-facts").get_text())
    assert all(b.has_attr("aria-pressed") for b in page.select(".tp-pill"))


def test_styles_are_square_flat_and_selection_keeps_weight():
    for token in ("#FAF8F4", "#FFFFFF", "#F2EEE6", "#1A1918", "#5C5852", "#8B1E24", "#E2DDD3"):
        assert token in BROADSHEET, token
    assert "border-radius: 0 !important" in BROADSHEET and "box-shadow: none !important" in BROADSHEET
    assert "font-variant-caps: all-small-caps" in BROADSHEET
    for css in (BROADSHEET, TOPICS_CSS):
        assert "gradient(" not in css
        for rule in re.findall(r"\[aria-(?:pressed|current|expanded|selected)[^{]*\{([^}]*)\}", css):
            assert "font-weight" not in rule or "font-weight: 500" in rule
