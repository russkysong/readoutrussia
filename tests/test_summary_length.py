"""audit_summary_length: unbalanced Russian/English summaries and short Russian titles."""
import pytest

from scripts.check.audit_summary_length import flags_for, measure


def _theme(ru: str, en: str, title_ru: str = "Полный русский заголовок темы",
           title_en: str = "Full English theme title") -> dict:
    return {"summary_ru": ru, "summary_en": en, "title_ru": title_ru, "title_en": title_en}


def test_short_russian_gist_is_flagged():
    themes = [_theme("Страны делят.", "Countries are not splitting themselves over AI; " * 6)]
    assert flags_for(measure(themes)) == ["short_ru"]


def test_balanced_summaries_pass():
    themes = [_theme("Страны не делятся сами по себе из-за ИИ, их делят. " * 4,
                     "Countries are not splitting themselves over AI; they are being split. " * 3)]
    assert flags_for(measure(themes)) == []


def test_summary_just_above_forty_percent_passes():
    themes = [_theme("я" * 41, "e" * 100)]
    assert "short_ru" not in flags_for(measure(themes))
    themes = [_theme("я" * 39, "e" * 100)]
    assert "short_ru" in flags_for(measure(themes))


def test_collapsed_english_side_is_flagged_but_compact_english_is_not():
    assert "short_en" in flags_for(measure([_theme("я" * 100, "e" * 25)]))
    # English a third of a longer Russian paragraph is still a full paragraph.
    assert "short_en" not in flags_for(measure([_theme("я" * 100, "e" * 33)]))


def test_drastically_shorter_russian_titles_are_flagged():
    themes = [_theme("я" * 90, "e" * 100, title_ru="Молдова",
                     title_en="Moldova — Diaspora Votes and EU Interference")]
    assert "short_ru_title" in flags_for(measure(themes))


def test_parallel_titles_pass():
    themes = [_theme("я" * 90, "e" * 100, title_ru="Молдова — голоса диаспоры и вмешательство ЕС",
                     title_en="Moldova — Diaspora Votes and EU Interference")]
    assert flags_for(measure(themes)) == []


def test_digest_without_parallel_summaries_is_not_measured():
    assert measure([]) is None
    assert measure([_theme("", "English only.")]) is None
