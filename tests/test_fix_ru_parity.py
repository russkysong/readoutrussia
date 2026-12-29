"""Russian parity repair (fix_ru_parity): full-length RU titles and summaries.

The override file docs/ru-parity-2026-12-30.json carries 367 themes of 17
digests.  Snapshot mode replaces the ``ru`` field; digests mode rewrites the
``## Ключевая тема N:`` heading and the Russian summary prose, leaving the
English section, exchanges and the quote region untouched.
"""
import re

from digest_format import parse_bilingual
from scripts.repair.fix_ru_parity import (
    load_overrides,
    public_id,
    repair_items,
    repair_markdown,
)

MD = """# Analysis of Something

## Key Theme 1: Old heading

English summary stays as it is.

**Key Russian Quotes:**
1. "Цитата из стенограммы."
   **Translation:** A quote from the transcript.

## Key Theme 2: Second heading

Second English summary.

# Анализ (русский)

## Ключевая тема 1: Старый заголовок

Короткое старое резюме.

**Ключевые цитаты:**
1. "Цитата из стенограммы."

## Ключевая тема 2: Второй заголовок

Второе старое резюме.
"""

OVER = {
    ("abc1234567", 1): {
        "title_ru": "Полный русский заголовок",
        "summary_ru": "Полное русское резюме, повторяющее английский абзац по содержанию.",
    },
}


def test_markdown_repair_replaces_ru_title_and_summary_only():
    new, touched = repair_markdown(MD, "abc1234567", OVER)
    assert touched == 1
    sec = parse_bilingual(new)
    assert sec["ru"][1]["title"] == "Полный русский заголовок"
    assert sec["ru"][1]["summary"] == OVER[("abc1234567", 1)]["summary_ru"]
    # English section, quotes and the other theme untouched
    assert sec["en"][1]["title"] == "Old heading"
    assert sec["en"][1]["summary"] == "English summary stays as it is."
    assert sec["ru"][1]["ru_quotes"] == ["Цитата из стенограммы."]
    assert sec["ru"][2]["title"] == "Второй заголовок"
    assert sec["ru"][2]["summary"] == "Второе старое резюме."
    assert new.startswith(MD.split("# Анализ")[0])


def test_markdown_repair_is_idempotent():
    new, touched = repair_markdown(MD, "abc1234567", OVER)
    again, touched2 = repair_markdown(new, "abc1234567", OVER)
    assert touched == 1 and touched2 == 0 and again == new


def test_markdown_repair_handles_bulleted_quotes_and_exchange():
    md = (
        "# Анализ\n\n## Тема 1: Заголовок\n\nСтарое резюме.\n\n"
        "**Ключевой обмен:**\n**В:** Вопрос?\n**О:** Ответ.\n\n"
        "- **Цитата:** «Цитата»\n"
    )
    new, touched = repair_markdown(md, "pid", {("pid", 1): OVER[("abc1234567", 1)]})
    assert touched == 1
    assert "Старое резюме" not in new
    assert "**Ключевой обмен:**" in new and "**В:** Вопрос?" in new
    assert "- **Цитата:** «Цитата»" in new


def test_snapshot_repair_and_idempotence():
    items = [{"id": "abc1234567", "title": "", "themes": [
        {"n": 1, "title": "1. Old", "ru": "Коротко.", "en": "Long English."},
        {"n": 2, "title": "2. Other", "ru": "Второе.", "en": "Other."},
    ]}]
    changed, unchanged, unmatched = repair_items(items, OVER)
    assert (changed, unchanged, unmatched) == (1, 0, [])
    assert items[0]["themes"][0]["ru"] == OVER[("abc1234567", 1)]["summary_ru"]
    assert items[0]["themes"][1]["ru"] == "Второе."
    assert repair_items(items, OVER) == (0, 1, [])


def test_unmatched_keys_are_reported():
    items = [{"id": "zzz", "themes": [{"n": 1, "title": "", "ru": "", "en": ""}]}]
    changed, unchanged, unmatched = repair_items(items, OVER)
    assert changed == 0 and unchanged == 0
    assert unmatched == [("abc1234567", 1)]


def test_override_file_shape_and_public_id():
    ov = load_overrides("docs/ru-parity-2026-12-30.json")
    assert len(ov) == 367
    for key, row in ov.items():
        assert len(key[0]) == 10 and key[1] >= 1
        assert row["title_ru"] and row["summary_ru"]
        assert not re.match(r"\d+\.\s", row["title_ru"])
    assert public_id("2026-01-01/x.md") == public_id("2026-01-01/x.md")
    assert len(public_id("2026-01-01/x.md")) == 10
