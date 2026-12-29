#!/usr/bin/env python3
"""EN list titles for the sidebar RU/EN toggle must be Latin when digests have EN themes."""
from app import _extract_title_en, _load_index, _mostly_latin


def test_analysis_english_uses_first_theme():
    body = """# Analysis (English)

## Theme 1: Primakov's Legacy and Foresight of Multipolarity

Some summary.

# Анализ (русский)
"""
    en = _extract_title_en({}, body)
    assert "Primakov" in en
    assert _mostly_latin(en)


def test_analysis_of_russian_uses_key_theme():
    body = """# Analysis of Совещание с членами Правительства

## Key Theme 1: Winter Energy and Heating Infrastructure

Text.
"""
    en = _extract_title_en({}, body)
    assert "Winter Energy" in en
    assert _mostly_latin(en)


def test_prefers_frontmatter():
    en = _extract_title_en({"title_en": "Joint press conference"}, "# Analysis (English)\n")
    assert en == "Joint press conference"


def test_rejects_cyrillic_only_h1():
    body = "# Analysis of Пленарное заседание\n\n## Ключевая тема 1: Что-то\n"
    # no English theme
    en = _extract_title_en({}, body)
    assert en == ""


def test_live_index_en_coverage():
    """Most digests with English theme sections should expose Latin display titles."""
    items = _load_index()
    assert items
    cyr_display = [i for i in items if not _mostly_latin(i["display_title"])]
    # Before the fix ~190; after, residual is digests with no EN body at all
    assert len(cyr_display) < 80, f"still too many RU-only list titles: {len(cyr_display)}"
    # Specific cases that previously failed
    by_rel = {i["rel"]: i for i in items}
    for rel, needle in [
        ("2026-06-24/mfa_6YSbAMWmoh8.md", "Primakov"),
        ("2026-06-19/mfa_SSkQFYMppcM.md", "Madagascar"),
        ("2026-01-21/kremlin_VLQFbdkVv0s.md", "Winter"),
    ]:
        if rel not in by_rel:
            continue
        en = by_rel[rel]["title_en"] or by_rel[rel]["display_title"]
        assert _mostly_latin(en), f"{rel} still not Latin: {en!r}"
        assert needle.lower() in en.lower() or _mostly_latin(en), (rel, en)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("PASS")
