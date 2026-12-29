"""One validation contract for bilingual digests, shared by every write path.

Used by analyzer.analyze_transcript (normal + long-transcript generation) and
scripts/bilingual_audit.py (archive audit).

Severities:
  block  — the digest must not be accepted / published as-is
  review — screening signal for a human
Structural checks screen for correspondence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from digest_format import _EN_THEME, _RU_THEME, parse_bilingual, split_language_sections
from terminology import review_terms
from verify_quotes import BLOCKING_STATUSES, SourceText, _ellipsis_positions, match_quote, norm, numbers as _numbers

ELLIPSIS_RE = re.compile(r"\.\.\.|…")
EDITORIAL_OMISSION_RE = re.compile(r"[(\[]\s*(?:\.\.\.|…)\s*[)\]]")
TEMPLATE_PLACEHOLDER_RE = re.compile(
    r"\[(?:Theme Title|Название темы|Full original Russian sentence|Полная оригинальная цитата"
    r"|Plain English of that sentence[^\]]*|150[–-]200[^\]]*|Journalist's question[^\]]*"
    r"|Speaker's direct answer[^\]]*|Вопрос журналиста[^\]]*|Ответ оратора[^\]]*)\]"
    r"|^\s*\d+\.\s*[\"«]\s*(?:\.\.\.|…)\s*[\"»]\s*$"
    r"|^\s*\*\*(?:Q|A|В|О|Translation):\*\*\s*(?:\.\.\.|…)\s*$",
    re.M,
)
CJK_RE = re.compile(r"[一-鿿぀-ヿ]")
LATIN_WORD_RE = re.compile(r"\b[A-Za-z]{4,}\b")
# Leftover prompt codes (Q1, К9, K99): a digit right after Q/K in either
# alphabet. "Q1" in a template leak is the model echoing the prompt, not prose.
_STRAY_CODE_RE = re.compile(r"(?<![A-Za-zА-Яа-яЁё])[QKК][0-9]{1,3}(?![A-Za-zА-Яа-яЁё0-9])")
# A run of Cyrillic words — enough context to tell a parenthetical gloss
# ("договороспособность") from a leaked sentence.
_CYR_RUN_RE = re.compile(r"[А-Яа-яЁё]+(?:[»«\s,–—-][А-Яа-яЁё]+)*")


@dataclass
class Issue:
    code: str
    severity: str
    where: str = ""
    detail: str = ""


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    quotes: list[dict] = field(default_factory=list)  # per-quote verification records

    def add(self, code: str, severity: str, where: str = "", detail: str = "") -> None:
        self.issues.append(Issue(code, severity, where, detail))

    @property
    def blocking(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "block"]

    def summary(self) -> str:
        return "; ".join(f"{i.code}@{i.where}" if i.where else i.code for i in self.blocking[:12])


class ContractViolation(RuntimeError):
    def __init__(self, origin: str, report: Report):
        self.report = report
        super().__init__(f"{origin}: bilingual contract failed — {report.summary()}")


def _check_scripts(text: str, ru_part: str, report: Report) -> None:
    if CJK_RE.search(text):
        report.add("cjk_text", "block")
    latin = LATIN_WORD_RE.search(re.sub(r"https?://\S+", "", ru_part))
    if latin:
        report.add("latin_in_russian", "review", "RU", latin.group(0))


def _check_structure(secs: dict, report: Report) -> None:
    en, ru = secs["en"], secs["ru"]
    if not en:
        report.add("missing_en_section", "block")
    if not ru:
        report.add("missing_ru_section", "block")
    for lang, themes in (("EN", en), ("RU", ru)):
        if themes and sorted(themes) != list(range(1, len(themes) + 1)):
            report.add("theme_numbering", "block", lang, f"numbers={sorted(themes)[:12]}")
    for n in sorted(set(en) - set(ru)):
        if ru:
            report.add("unmatched_theme", "block", f"EN {n}", en[n]["title"][:80])
    for n in sorted(set(ru) - set(en)):
        if en:
            report.add("unmatched_theme", "block", f"RU {n}", ru[n]["title"][:80])


def _check_theme_pair(n: int, te: dict, tr: dict, report: Report) -> None:
    where = f"theme {n}"
    if not te["summary"]:
        report.add("empty_summary", "block", f"EN {n}")
    if not tr["summary"]:
        report.add("empty_summary", "block", f"RU {n}")
    if ([t["role"] for t in te["exchange_turns"]]
            != [t["role"] for t in tr["exchange_turns"]]):
        report.add("exchange_mismatch", "block", where,
                   "exchange present in " + ("EN only" if te["exchange"] else "RU only"))
    pairs = te["quote_pairs"]
    for p in pairs:
        if not p["en"]:
            report.add("untranslated_quote", "block", where, p["ru"][:80])
    def selection(q: str) -> tuple:
        return norm(q), _numbers(q, language="ru"), _ellipsis_positions(q)
    en_side = [selection(p["ru"]) for p in pairs]
    ru_side = [selection(q) for q in tr["ru_quotes"]]
    if en_side != ru_side:
        report.add("quote_selection_mismatch", "block", where,
                   f"EN section quotes={len(en_side)} RU section quotes={len(ru_side)}")
    for qi, p in enumerate(pairs, 1):
        if not p["en"]:
            continue
        if len(ELLIPSIS_RE.findall(p["ru"])) != len(ELLIPSIS_RE.findall(p["en"])):
            report.add("gloss_ellipsis_mismatch", "review", where, p["ru"][:80])
        if len(p["ru"]) > 80 and len(p["en"]) < 0.5 * len(p["ru"]):
            report.add("gloss_too_thin", "review", where,
                       f"EN gloss {len(p['en'])} chars vs RU {len(p['ru'])}: {p['ru'][:60]}")
        gloss = p["en"].strip()
        if len(gloss) < 40:
            letters = [c for c in gloss if c.isalpha()]
            cyr = sum(1 for c in letters if "А" <= c.upper() <= "Я" or c.upper() == "Ё")
            # A short gloss that is mostly Cyrillic is a speaker label left
            # untranslated ("(А.В.Новак)"), not a translation. Latin proper
            # nouns like "(al-Jubeir)" are labels too — but they are the
            # accepted convention, so only the Cyrillic side flags.
            if letters and cyr / len(letters) > 0.6:
                report.add("gloss_cyrillic_label", "review", f"{where} quote {qi}",
                           p["en"].strip())
        if _numbers(p["ru"], language="ru") != _numbers(p["en"]):
            report.add("number_mismatch", "review", where,
                       f"quote RU={_numbers(p['ru'], language='ru')} EN={_numbers(p['en'])}")
    if _numbers(te["summary"]) != _numbers(tr["summary"], language="ru"):
        report.add("number_mismatch", "review", where,
                   f"summary RU={_numbers(tr['summary'], language='ru')[:8]} EN={_numbers(te['summary'])[:8]}")


_TERM_PAIRS: list[tuple[re.Pattern, re.Pattern]] = [
    (re.compile(r"специальн\w*\s+военн\w*\s+операци|(?<![А-Яа-яЁё])СВО(?![А-Яа-яЁё])|спецопераци", re.I),
     re.compile(r"special military operation|special operation|\bSMO\b|\bSVO\b", re.I)),
    (re.compile(r"коллективн\w*\s+Запад", re.I),
     re.compile(r"collective[\s\u2010-\u2015-]*West", re.I)),
    (re.compile(r"киевск\w*\s+режим", re.I),
     # Qualifier-tolerant: "Kiev coup regime" still carries киевский режим.
     # Widened only on regime (measured 2/30 misses cleared); a side/
     # authorities carry list measured 0/30 and stays on the worklist.
     re.compile(r"(?:Kiev|Kyiv)[^.\n]{0,40}?regime", re.I)),
    (re.compile(r"многополярн\w*", re.I),
     re.compile(r"multi[\s\u2010-\u2015-]?polar", re.I)),
    (re.compile(r"неонацист\w*|неофашист\w*", re.I),
     re.compile(r"neo[\s\u2010-\u2015-]?nazi|neo[\s\u2010-\u2015-]?fascist|neofascist", re.I)),
]


def _check_english(secs: dict, report: Report) -> None:
    """Leak screen for the English side: prompt codes, template markers, stray Cyrillic.

    Scans each EN theme's prose (title, summary, exchange), not its quote region:
    the RU quote text inside the EN section is Russian by design.
    """
    for n in sorted(secs["en"]):
        t = secs["en"][n]
        prose = "\n".join([t.get("title") or "", t.get("summary") or "",
                           t.get("exchange") or ""])
        where = f"EN {n}"
        for m in _STRAY_CODE_RE.finditer(prose):
            report.add("en_stray_code", "block", where, m.group(0))
        for m in re.finditer(r"(?<!\*\*)Translation:", prose):
            report.add("en_template_leak", "block", where, m.group(0))
        for m in re.finditer(r"^\s*>", prose, re.M):
            report.add("en_template_leak", "block", where, "blockquote marker")
        for m in _CYR_RUN_RE.finditer(prose):
            report.add("en_cyrillic", "review", where, m.group(0)[:40])


def _check_term_pairs(secs: dict, report: Report) -> None:
    """Flag a theme whose Russian carries an official term the English drops."""
    for n in sorted(set(secs["en"]) & set(secs["ru"])):
        ru_t, en_t = secs["ru"][n], secs["en"][n]
        ru_text = "\n".join(
            [ru_t.get("title") or "", ru_t.get("summary") or "", ru_t.get("exchange") or ""]
            + [p["ru"] for p in ru_t.get("quote_pairs", [])] + list(ru_t.get("ru_quotes", []))
        )
        en_text = "\n".join(
            [en_t.get("title") or "", en_t.get("summary") or "", en_t.get("exchange") or ""]
            + [p["en"] for p in en_t.get("quote_pairs", [])]
        )
        for ru_re, en_re in _TERM_PAIRS:
            m = ru_re.search(ru_text)
            if m and not en_re.search(en_text):
                report.add("term_not_carried", "review", f"EN {n}",
                           f"{m.group(0)} — English lacks it")


def _check_quotes(secs: dict, sources: list[SourceText], report: Report) -> None:
    seen: set[str] = set()
    items = [(f"EN {n}", p["ru"]) for n, t in secs["en"].items() for p in t["quote_pairs"]]
    items += [(f"RU {n}", q) for n, t in secs["ru"].items() for q in t["ru_quotes"]]
    for where, q in items:
        key = q
        if key in seen:
            continue
        seen.add(key)
        m = match_quote(q, sources)
        report.quotes.append({
            "where": where, "quote": q, "status": m.status, "tier": m.tier,
            "locator": m.locator, "coverage": m.coverage, "occurrences": m.occurrences,
            "added_ellipses": m.added_ellipses, "sentence_bounded": m.sentence_bounded,
            "detail": m.detail,
        })
        if m.status in BLOCKING_STATUSES:
            report.add(f"quote_{m.status}", "block", where, f"coverage={m.coverage} {q[:60]}")
        elif m.status == "too_short":
            report.add("quote_too_short", "review", where, f"coverage={m.coverage} {q[:60]}")
        elif m.status == "verified":
            if m.added_ellipses:
                report.add("ellipsis_not_in_source", "block", where, q[:80])
            if m.sentence_bounded is False:
                report.add("quote_fragment", "block", where, q[:80])


def validate_digest(body: str, sources: list[SourceText] | None = None, *,
                    require_sources: bool = False) -> Report:
    """Check one digest body (frontmatter stripped or not) against the contract."""
    report = Report()
    for m in EDITORIAL_OMISSION_RE.finditer(body):
        report.add("editorial_omission_marker", "block", "", m.group(0))
    for m in TEMPLATE_PLACEHOLDER_RE.finditer(body):
        report.add("template_placeholder", "block", "", m.group(0).strip()[:60])
    _check_scripts(body, split_language_sections(body)[1], report)
    secs = parse_bilingual(body, clean=False)
    _check_structure(secs, report)
    _check_english(secs, report)
    en_part, ru_part = split_language_sections(body)
    for term in review_terms(en_part):
        report.add("western_wording", "review", "EN", term)
    for lang, part, pattern in (("EN", en_part, _EN_THEME), ("RU", ru_part, _RU_THEME)):
        ids = [int(m.group(1)) for m in pattern.finditer(part)]
        if ids != list(range(1, len(ids) + 1)):
            report.add("theme_numbering", "block", lang, f"numbers={ids[:12]}")
    for n in sorted(set(secs["en"]) & set(secs["ru"])):
        _check_theme_pair(n, secs["en"][n], secs["ru"][n], report)
    _check_term_pairs(secs, report)
    sources = [s for s in (sources or []) if s.norm]
    if sources:
        _check_quotes(secs, sources, report)
    elif require_sources:
        report.add("no_source", "block", "", "no cached Russian source to verify quotations")
    return report


def check_russian_quotes(ru_part: str, sources: list[SourceText]) -> Report:
    """Verify only the Russian section's quotations (used before translation)."""
    report = Report()
    _check_scripts(ru_part, ru_part, report)
    ru = parse_bilingual("# Анализ (русский)\n\n" + _strip_heading(ru_part), clean=False)["ru"]
    if not ru:
        report.add("missing_ru_section", "block")
    _check_quotes({"en": {}, "ru": ru}, sources, report)
    return report


def _strip_heading(md: str) -> str:
    return re.sub(r"^\s*#\s+Анализ \(русский\)\s*\n", "", md.strip())


def check_short_edition(full_body: str, short_body: str) -> Report:
    """A short edition may drop whole optional blocks, never alter what it keeps."""
    report = Report()
    full, short = parse_bilingual(full_body, clean=False), parse_bilingual(short_body, clean=False)
    for lang in ("en", "ru"):
        if sorted(full[lang]) != sorted(short[lang]):
            report.add("edition_theme_mismatch", "block", lang.upper(),
                       f"full={len(full[lang])} short={len(short[lang])}")
        for n in sorted(set(full[lang]) & set(short[lang])):
            f, s = full[lang][n], short[lang][n]
            where = f"{lang.upper()} {n}"
            unit = lambda text: re.sub(r"\s+", " ", text).strip()
            if unit(s["title"]) != unit(f["title"]):
                report.add("edition_title_divergent", "block", where)
            if unit(s["summary"]) != unit(f["summary"]):
                report.add("edition_summary_divergent", "block", where)
            if s["exchange"] and unit(s["exchange"]) != unit(f["exchange"]):
                report.add("edition_exchange_divergent", "block", where)
            full_pairs = {(unit(p["ru"]), unit(p["en"])) for p in f["quote_pairs"]}
            for p in s["quote_pairs"]:
                if (unit(p["ru"]), unit(p["en"])) not in full_pairs:
                    report.add("edition_unit_not_in_full", "block", where, p["ru"][:80])
            full_ru = {unit(q) for q in f["ru_quotes"]}
            for q in s["ru_quotes"]:
                if unit(q) not in full_ru:
                    report.add("edition_unit_not_in_full", "block", where, q[:80])
    return report


def enforce(body: str, sources: list[SourceText] | None, origin: str, *,
            require_sources: bool = True) -> Report:
    """Validate and raise ContractViolation on any blocking issue."""
    report = validate_digest(body, sources, require_sources=require_sources)
    if report.blocking:
        raise ContractViolation(origin, report)
    return report
