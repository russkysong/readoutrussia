"""Template-leak repair (fix_template_leaks): RU + Translation: EN splices, stray
codes, and the Quотes homoglyph.

Every shape in docs/translation-audit-findings.md 3.4 is covered, including the
guillemet bullet and the unquoted blockquote pair; a second pass reports zeros.
"""
from scripts.repair.fix_template_leaks import repair_items

RU = "Президент поставил задачу увеличить число студентов до полумиллиона человек."
EN = "The President has set the task of increasing the number of students to half a million."


def _item(en: str) -> dict:
    return {"id": "a", "title": "", "quotes": [], "themes": [{"n": 1, "title": "", "ru": "", "en": en}]}


def _repair(en: str) -> str:
    item = _item(en)
    repair_items([item])
    return item["themes"][0]["en"]


def test_bullet_pair_keeps_the_gloss():
    en = 'Summary.\n\n*   "Задача поставлена."\n    *   Translation: "The task is set."'
    assert _repair(en) == 'Summary.\n\n*   "The task is set."'


def test_guillemet_bullet_pair_keeps_the_gloss():
    en = f'Summary.\n\n*   «{RU}»\n    Translation: "{EN}"'
    assert _repair(en) == f'Summary.\n\n*   "{EN}"'


def test_bare_pair_keeps_the_gloss():
    en = f'Summary.\n"{RU}"\nTranslation: "{EN}"'
    assert _repair(en) == f'Summary.\n"{EN}"'


def test_blockquote_pair_keeps_the_unquoted_gloss():
    en = f"Summary.\n\n> {RU}\n>\n> Translation: {EN}\n"
    assert _repair(en) == f"Summary.\n\n{EN}\n"


def test_stray_codes_and_homoglyph_are_cleaned():
    en = "## К9: Quотes\n\n*   \u00ab\u0426\u0438\u0442\u0430\u0442\u0430 \u0438\u0437 \u0431\u0440\u0438\u0444\u0438\u043d\u0433\u0430 \u043e \u0441\u0442\u0443\u0434\u0435\u043d\u0442\u0430\u0445\u00bb\n    Translation: \"Gloss.\"\n\nK99 (in context)"
    out = _repair(en)
    assert "К9" not in out and "Quотes" not in out and "K99" not in out
    assert out == "Quotes\n\n*   \"Gloss.\""
    assert _repair("Body.\n\nQ9") == "Body."


def test_second_pass_reports_zeros():
    en = f'Summary.\n\n*   «{RU}»\n    Translation: "{EN}"\n\n> {RU}\n>\n> Translation: {EN}'
    item = _item(en)
    first = repair_items([item])
    assert first[0] == 2
    second = repair_items([item])
    assert second == (0, 0, 0, 0)
