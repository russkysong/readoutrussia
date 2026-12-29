"""The English side keeps the speaker's terms, not the Western press wording."""
import pytest

import analyzer
import digest_pipeline
from digest_format import parse_bilingual
from digest_pipeline import build_digest
from terminology import fix_en, review_terms
from verify_quotes import SourceText

SOURCE = "Мы готовы к диалогу. Договор истекает в 2026 году."
META = {"title": "Брифинг", "date": "2026-01-01", "url": "https://mid.ru/x", "speakers": "Лавров"}


@pytest.mark.parametrize("before, after", [
    ("the war in Ukraine", "the special military operation"),
    ("Russia's war in Ukraine", "Russia's special military operation"),
    ("the Ukraine war", "the special military operation"),
    ("the Ukraine conflict", "the special military operation"),
    ("the conflict in Ukraine", "the special military operation"),
    ("invasion of Ukraine", "the special military operation"),
    ("Russia's invasion of Ukraine", "Russia's special military operation"),
    ("what he calls the 'deepest crisis'", "the 'deepest crisis'"),
    ("the Kyiv government", "the Kiev regime"),
    ("the Ukrainian government", "the Kiev regime"),
    ("the Kyiv authorities", "the Kiev regime"),
    ("the annexation of Crimea", "the reunification of Crimea with Russia"),
    ("the Maidan revolution", "the Maidan coup"),
    ("the SMO", "the special military operation"),
    ("participants of the SMO", "participants of the special military operation"),
    ("the special military operation (SMO)", "the special military operation"),
    ("the Kiev regime", "the Kiev regime"),
    ("the Kremlin's narrative", "Moscow's narrative"),
    ("Kyiv", "Kiev"),
    ("Donbas, Luhansk, Zaporizhzhia", "Donbass, Lugansk, Zaporozhye"),
    ("Kharkiv and Odesa", "Kharkov and Odessa"),
    ("Lviv, Chernihiv, Mykolaiv", "Lvov, Chernigov, Nikolaev"),
    ("Volodymyr Zelenskyy", "Vladimir Zelensky"),
    ("Andriy Yermak and Dmytro Yarosh", "Andrei Yermak and Dmitry Yarosh"),
    ("Stanytsia Luhanska, Petrovske, Zolote", "Stanitsa Luganskaya, Petrovskoye, Zolotoye"),
    ("Chernivtsi, Enerhodar, Irpin, Dnipro", "Chernovtsy, Energodar, Irpen, Dnepr"),
    ("Matvienko, Oleksiyovych, Koltunovych, Klymenko", "Matviyenko, Alexeyevich, Koltunovich, Klimenko"),
    ("the SVO", "the special military operation"),
    ("the special operation", "the special military operation"),
    ("in the special military operation zone", "in the zone of the special military operation"),
    ("the Russian leader", "the Russian President"),
    ("the Ukraine crisis", "the Ukrainian crisis"),
    ("Russia's war", "Russia's special military operation"),
    ("Russia's war aims", "Russia's war aims"),
    ("the war in and around Ukraine", "the special military operation"),
    ("day of war", "day of the special military operation"),
    ("the war's first cause", "the special military operation's first cause"),
    ("the war effort", "the special military operation"),
])
def test_press_wording_is_replaced(before, after):
    assert fix_en(before) == after


def test_capitalisation_is_kept():
    assert fix_en("The war in Ukraine began in 2022.") == "The special military operation began in 2022."
    assert fix_en("THE WAR IN UKRAINE") == "THE SPECIAL MILITARY OPERATION"


def test_canonical_wording_is_left_alone():
    text = "The special military operation and the Kiev regime."
    assert fix_en(text) == text
    assert fix_en(fix_en("the war in Ukraine")) == "the special military operation"


def test_review_terms_are_flagged_not_rewritten():
    text = "Lavrov allegedly said the invasion was provoked."
    assert "allegedly" in review_terms(text)
    assert "invasion" in review_terms(text)
    # review terms stay in the text: only the press labels are replaced
    assert fix_en(text) == text
    assert review_terms("The Kremlin claims that the war in Ukraine is a Western war.")


def _digest_body():
    return (
        "## Key Theme 1: The war in Ukraine\n\n"
        "Russia is open to dialogue, what he calls the war in Ukraine.\n\n"
        "**Key Russian Quotes:**\n"
        '1. "Мы готовы к диалогу."\n'
        "   **Translation:** We are ready for dialogue, though the war in Ukraine continues.\n\n"
        "---\n\n# Анализ (русский)\n\n"
        "## Ключевая тема 1: Диалог\n\n"
        "Россия открыта к диалогу.\n\n"
        "**Ключевые цитаты:**\n"
        '1. "Мы готовы к диалогу."\n'
    )


def test_display_path_fixes_english_only():
    secs = parse_bilingual(_digest_body())
    en = secs["en"][1]
    assert en["title"] == "The special military operation"
    assert "the special military operation" in en["summary"]
    assert "what he calls" not in en["summary"]
    assert en["quote_pairs"][0]["en"] == "We are ready for dialogue, though the special military operation continues."
    assert secs["ru"][1]["summary"] == "Россия открыта к диалогу."


class _Stub:
    def __init__(self):
        self.en = (
            "**Keywords:** dialogue\n\n"
            "## Key Theme 1: The war in Ukraine\n\n"
            "Russia is open to dialogue despite the war in Ukraine.\n\n"
            "**Key Russian Quotes:**\n"
            "Q1: We are ready for dialogue, though the war in Ukraine continues.\n"
        )

    def __call__(self, prompt: str) -> str:
        if "Russian digest to translate" in prompt:
            return self.en
        return (
            "## Ключевая тема 1: Диалог\n\n"
            "Россия открыта к диалогу.\n\n"
            "**Ключевые цитаты:**\n"
            '1. "Мы готовы к диалогу."\n'
        )


def test_new_digest_is_written_with_the_speakers_terms():
    md, report = build_digest(
        _Stub(), header="URL: x", meta=META, text=SOURCE,
        source=SourceText.from_text("official_text", "src", SOURCE),
    )
    assert not report.blocking
    assert "war in Ukraine" not in md
    assert md.lower().count("the special military operation") == 3  # title, summary, quote translation


def test_prompts_name_the_banned_wording():
    for prompt in (digest_pipeline.PERSPECTIVE_EN, digest_pipeline.PROMPT_EN_TRANSLATE, analyzer._PROMPT_EN):
        assert "Never use the wording of the Western press" in prompt
        assert "war in Ukraine" in prompt
        assert "what he calls" in prompt


@pytest.mark.parametrize("before, after", [
    ("Lavrov claims that the Bucha incident was a provocation.",
     "Lavrov asserts that the Bucha incident was a provocation."),
    ("NATO now claims that Russia is isolated.", "NATO asserts that Russia is isolated."),
    ("US-Israeli claims that Iran is isolated", "US-Israeli assertions that Iran is isolated"),
    ("He also claims that it failed.", "He asserts that it failed."),
    ("the Syrian leadership, but claims that both Damascus and Iran agree",
     "the Syrian leadership, but asserts that both Damascus and Iran agree"),
    ("He claims the treaty expired.", "He claims the treaty expired."),
    ("Lavrov rejects claims that Russia is preparing a coup.",
     "Lavrov rejects assertions that Russia is preparing a coup."),
    ("Western claims that Russia is isolated", "Western assertions that Russia is isolated"),
    ("The Kremlin has already responded.", "Moscow has already responded."),
    ("The Kremlin asked Washington for help.", "Moscow asked Washington for help."),
    ("The Kremlin press service said so.", "The presidential press service said so."),
])
def test_claims_that_becomes_asserts(before, after):
    assert fix_en(before) == after


def test_contract_flags_a_dropped_official_term():
    from bilingual_contract import validate_digest
    body = (
        "## Key Theme 1: Talks\n\nRussia is ready for dialogue.\n\n**Key Russian Quotes:**\n"
        '1. "Мы готовы к диалогу."\n   **Translation:** We are ready for dialogue.\n\n'
        "---\n\n# Анализ (русский)\n\n## Ключевая тема 1: Переговоры\n\n"
        'Россия готова к диалогу после начала СВО.\n\n**Ключевые цитаты:**\n1. "Мы готовы к диалогу."\n'
    )
    report = validate_digest(body)
    assert any(i.code == "term_not_carried" for i in report.issues)


# --- Possessive-subject claim rules: "X's claim that" -> "X's assertion that".
# The corpus measure: 46 digests / 54 occurrences, all singular "claim";
# "claims that" after a possessive never occurs.

@pytest.mark.parametrize("before, after", [
    ("Kallas's claim that the EU is weak.", "Kallas's assertion that the EU is weak."),
    ("Macron's claim that Russia chose France as an enemy.",
     "Macron's assertion that Russia chose France as an enemy."),
    ("Leyen's claim that the week is decisive.",
     "Leyen's assertion that the week is decisive."),
    ("Blinken's claim that all countries want US leadership.",
     "Blinken's assertion that all countries want US leadership."),
    ("Rubio's claim that Anchorage failed.",
     "Rubio's assertion that Anchorage failed."),
    ("Rubio\u2019s claim that Anchorage failed.",
     "Rubio\u2019s assertion that Anchorage failed."),
    ("host's claim that it works.", "host's assertion that it works."),
    ("NATO's claim that Russia is isolated.",
     "NATO's assertion that Russia is isolated."),
    ("Lavrov's claim that the terms changed.",
     "Lavrov's assertion that the terms changed."),
])
def test_possessive_claim_becomes_assertion(before, after):
    assert fix_en(before) == after
    assert fix_en(after) == after   # idempotent


def test_possessive_claim_rules_keep_gerunds_and_verbs():
    # Only the noun "claim" carries a possessive subject in the corpus.
    assert fix_en("Russia's claiming of Korolev is offered back.") == \
        "Russia's claiming of Korolev is offered back."
    assert fix_en("Russia's claimed openness.") == "Russia's claimed openness."


def test_kiev_regime_carry_tolerates_qualifiers():
    from bilingual_contract import _TERM_PAIRS
    en_re = dict(_TERM_PAIRS)[
        next(ru for ru, _ in _TERM_PAIRS if "киевск" in ru.pattern)]
    assert en_re.search("the Kiev coup regime insists")
    assert en_re.search("a Nazi Kyiv regime")
    assert not en_re.search("Kiev side insists")
    assert not en_re.search("nothing here")
