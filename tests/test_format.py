#!/usr/bin/env python3
"""Format genre + meeting counterpart (country) detection."""
from analyzer import detect_format, detect_counterpart
from app import _load_index, app
from collections import Counter


def test_detect_format_examples():
    assert detect_format("Совместная пресс-конференция С.Лаврова и К.Траоре", display_title="Joint Press Conference, Niamey") == "meeting"
    assert detect_format("С.Лавров и М.Лукаш, Мапуту", display_title="Joint Press Conference, Maputo") == "meeting"
    assert detect_format(
        "Встреча с выпускниками военных вузов",
        "putin_briefing",
        "Meeting with military university graduates",
    ) == "briefing"  # domestic, not Meeting
    assert detect_format("Интервью С.Лаврова телеканалу") == "interview"
    assert detect_format("Ответы на вопросы СМИ", "lavrov_qa") == "qa"
    assert detect_format("Брифинг М.Захаровой, Москва") == "briefing"
    # Direct Line / «Итоги года» is its own format, not Q&A (owner, 2026-12-13)
    assert detect_format("Итоги года с Владимиром Путиным", "putin_direct_line") == "direct_line"
    assert detect_format("Прямая линия с Владимиром Путиным") == "direct_line"
    assert detect_format("«Итоги года с Владимиром Путиным» 2026", "putin_briefing") == "direct_line"


def test_detect_category_direct_line():
    from analyzer import detect_category
    assert detect_category("Итоги года с Владимиром Путиным", channel_slug="kremlin") == "putin_direct_line"
    assert detect_category("Прямая линия с Владимиром Путиным") == "putin_direct_line"
    # other Kremlin year-end titles are not the Direct Line
    assert detect_category("Итоги года с Президентом России", channel_slug="kremlin") != "putin_direct_line"
    assert detect_format("Вступительное слово Министра") == "briefing"
    assert detect_format(
        "Африканская поездка С.Лаврова: короткие выступления",
        display_title="Lavrov Africa trip — short appearances",
    ) == "meeting"
    assert detect_format(
        "Вступительное слово ... в ходе переговоров с М",
        display_title="Opening Remarks by FM Lavrov at Negotiations with FM of Madagascar A. Ndiaye",
    ) == "meeting"


def test_detect_counterpart():
    assert detect_counterpart(
        "Совместная пресс-конференция С.Лаврова и Х.Фидана",
        "Joint Press Conference of Sergey Lavrov and Hakan Fidan, Moscow",
    ) == "Turkey"
    assert detect_counterpart(
        "Совместная пресс-конференция С.Лаврова и М.Рыженкова, Минск",
        "Belarus-Russia Foreign Policy Coordination",
    ) == "Belarus"
    assert detect_counterpart(
        "Африканская поездка С.Лаврова",
        "Lavrov Africa trip — short appearances",
    ) == "Africa"
    assert detect_counterpart(
        "Встреча с выпускниками военных вузов",
        "Meeting with military university graduates",
    ) == ""
    # multi-topic keywords must not invent a counterpart
    assert detect_counterpart(
        "Брифинг М.Захаровой",
        "Zakharova briefing",
        ["Ukraine", "NATO"],
    ) == ""
    # bilateral pair pattern
    assert detect_counterpart("", "Bilateral Russia-Turkey Relations") == "Turkey"
    # city / FM name needles
    assert detect_counterpart(
        "Совместная пресс-конференция С.В.Лаврова и Э.Бизиманы, Бужумбура",
        "Joint press conference of Sergey Lavrov and Albert Shingiro, Bujumbura, 10 July 2026",
    ) == "Burundi"
    # Cyril (Сирилом) must not steal Syria from South Africa
    assert detect_counterpart(
        "Беседа с Президентом ЮАР Сирилом Рамафозой, 11 сентября 2026 года",
        "Meeting with President of South Africa Cyril Ramaphosa, 11 September 2026",
    ) == "South Africa"
    assert detect_counterpart(
        "Беседа с Президентом Сирии",
        "Meeting with the President of Syria",
    ) == "Syria"
    assert detect_counterpart(
        "Совместная пресс-конференция С.Лаврова и Ф.Микдада",
        "Lavrov and Mikdad, Damascus",
    ) == "Syria"


def test_index_meeting_has_counterpart():
    items = _load_index()
    assert items
    assert all("format" in i and "counterpart" in i for i in items)
    c = Counter(i["format"] for i in items)
    assert c["meeting"] > 0
    assert c["briefing"] > 0
    meetings = [i for i in items if i["format"] == "meeting"]
    with_cp = [i for i in meetings if i["counterpart"]]
    print("format counts", dict(c))
    print("meetings with counterpart", len(with_cp), "/", len(meetings))
    print("top counterparts", Counter(i["counterpart"] for i in with_cp).most_common(12))
    # most diplomatic bilaterals should resolve a country
    assert len(with_cp) >= len(meetings) * 0.6
    # domestic graduates should not be meeting
    for i in items:
        if "выпускник" in i["title"].lower() or "graduates" in (i.get("display_title") or "").lower():
            assert i["format"] != "meeting", i["title"]


def test_dashboard_format_and_country_filters():
    r = app.test_client().get("/youtube/")
    assert r.status_code == 200
    html = r.data.decode()
    assert 'id="fmt-row"' in html
    assert 'data-fmt="meeting"' in html
    assert "setFmt" in html
    assert "FMT_LABELS" in html
    assert 'id="country-select"' in html
    assert "setCountry" in html
    assert "Any country or bloc" in html
    # List cards hydrate from compact index (not embedded in HTML shell)
    idx = app.test_client().get("/digests-index-youtube.json")
    assert idx.status_code == 200
    data = idx.get_json()
    assert any(i.get("counterpart") for i in data["items"] if i.get("format") == "meeting")
    assert any(i.get("format") == "meeting" for i in data["items"])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("PASS")


def test_press_conferences_are_qa_unless_joint_with_counterpart():
    from analyzer import detect_format
    # owner, 2026-11-24: a press conference is Q&A
    assert detect_format("Пресс-конференция по итогам визита в Китай", "putin_briefing") == "qa"
    assert detect_format("Пресс-конференция С.Лаврова по итогам 21-го саммита ВАС, Манила, 17 ноября 2026 года",
                         "lavrov_briefing") == "qa"
    assert detect_format("Ежегодная пресс-конференция С.Лаврова по итогам года", "lavrov_briefing") == "qa"
    # joint presser with a resolvable foreign counterpart stays Meeting
    assert detect_format("Совместная пресс-конференция С.Лаврова и Министра иностранных дел Индии",
                         "lavrov_briefing") == "meeting"
