"""English theme artefacts (fix_figures_cited): fact-list tails and the case of
the operation term in headings, in the repair script and at display time."""
from digest_format import parse_bilingual
from scripts.repair.fix_figures_cited import (
    repair_items,
    repair_markdown,
    strip_tail,
)
from terminology import fix_en_heading

TAIL = "The members add over seven trillion dollars beyond the lead over the G7 — an objective trend. Figures cited: 7."


def test_strip_tail_drops_only_the_final_fact_list():
    assert strip_tail(TAIL) == ("The members add over seven trillion dollars beyond the "
                                "lead over the G7 — an objective trend.")
    assert strip_tail("No tail here.") == "No tail here."
    # a mention in the middle of the prose is left alone
    mid = "Figures cited: 7 was the number he gave. The rest of the paragraph stands."
    assert strip_tail(mid) == mid
    assert strip_tail(strip_tail(TAIL)) == strip_tail(TAIL)


def test_snapshot_repair_strips_tails_and_recases_heading():
    items = [{"id": "x", "title": "", "themes": [
        {"n": 1, "title": "1. Diplomacy Reoriented; Special military operation as MFA Task",
         "ru": "И.", "en": TAIL},
        {"n": 2, "title": "2. Special military operation Goals and Work",
         "ru": "И.", "en": "Clean summary."},
    ]}]
    tails, titles = repair_items(items)
    assert (tails, titles) == (1, 1)
    assert items[0]["themes"][0]["en"] == strip_tail(TAIL)
    # heading-initial capital is kept; mid-heading capital is lowered
    assert items[0]["themes"][0]["title"] == ("1. Diplomacy Reoriented; special military "
                                             "operation as MFA Task")
    assert items[0]["themes"][1]["title"] == "2. Special military operation Goals and Work"
    assert repair_items(items) == (0, 0)


def test_fix_en_heading_rules():
    assert fix_en_heading("Support for Families of Special military operation Participants") == \
        "Support for Families of special military operation Participants"
    assert fix_en_heading("Special military operation — liberating historical lands") == \
        "Special military operation — liberating historical lands"
    assert fix_en_heading("Special military operation") == "Special military operation"
    assert fix_en_heading("the war in Ukraine and Special military operation") == \
        "the special military operation and special military operation"


def test_markdown_repair_and_display_agree():
    md = (
        "# Analysis\n\n## Key Theme 1: Diplomacy Reoriented; Special military operation as MFA Task\n\n"
        "An objective trend. Figures cited: 7.\n\n"
        "**Key Russian Quotes:**\n1. \"Цитата\"\n   **Translation:** A quote.\n\n"
        "# Анализ (русский)\n\n## Ключевая тема 1: Заголовок\n\nРезюме.\n"
    )
    new, tails, titles = repair_markdown(md)
    assert (tails, titles) == (1, 1)
    assert "Figures cited" not in new
    assert "Diplomacy Reoriented; special military operation as MFA Task" in new
    assert "Цитата" in new and "**Translation:** A quote." in new
    assert repair_markdown(new) == (new, 0, 0)

    # Display time applies the same two rules to an unrepaired digest.
    sec = parse_bilingual(md)
    assert sec["en"][1]["summary"] == "An objective trend."
    assert sec["en"][1]["title"] == "Diplomacy Reoriented; special military operation as MFA Task"
    assert sec["en"][1]["quote_pairs"][0]["ru"] == "Цитата"
