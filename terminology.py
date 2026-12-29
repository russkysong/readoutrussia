"""Canonical English wording for the terms Russian officials use.

The English side of a digest is written by a language model. Left alone it
falls back on the wording of the Western press — "war in Ukraine", "the
Ukraine conflict", "Kyiv government", "what he calls" — even where the
Russian says специальная военная операция, киевский режим. Place names are
put into the Kremlin's own English spelling (Kiev, Donbass, Lugansk, ...). fix_en() puts the
speaker's terms back. It runs when a digest is written and again when one is
displayed, so older digests read the same way. Russian text is never touched:
quotations stay verbatim.

Terms that are sometimes right and sometimes press usage ("the Kremlin" as a
building, "allegedly", "reportedly", "invasion", "annexation") are not
rewritten; they are returned by review_terms() so a reviewer sees them.
"""
from __future__ import annotations

import re

# The official English rendering of специальная военная операция and the one
# the quotations in the archive were translated with.
SMO = "special military operation"

# More specific patterns first: "Russia's war in Ukraine" must be replaced
# before "war in Ukraine" can match inside it.
_RULES: list[tuple[str, str]] = [
    (r"\bno (?:war|conflict) in Ukraine\b", f"no {SMO}"),
    (r"\b(?:the )?(?:internal|present|current|ongoing|full-scale|large-scale) (?:war|conflict) in Ukraine\b", f"the {SMO}"),
    (r"\bRussia's war in Ukraine\b", f"Russia's {SMO}"),
    (r"\bRussia's war on Ukraine\b", f"Russia's {SMO}"),
    (r"\bRussia's war against Ukraine\b", f"Russia's {SMO}"),
    (r"\bRussia's invasion of Ukraine\b", f"Russia's {SMO}"),
    (rf"\bRussia's war\b(?!\s+(?:aim|aims|role|effort|of aggression))", f"Russia's {SMO}"),
    (r"\bthe war in Ukraine\b", f"the {SMO}"),
    (r"\bwar in Ukraine\b", f"the {SMO}"),
    (r"\bthe Ukraine war\b", f"the {SMO}"),
    (r"\bUkraine war\b", f"the {SMO}"),
    (r"\bthe war against Ukraine\b", f"the {SMO}"),
    (r"\bwar against Ukraine\b", f"the {SMO}"),
    (r"\bthe conflict in Ukraine\b", f"the {SMO}"),
    (r"\bconflict in Ukraine\b", f"the {SMO}"),
    (r"\bthe Ukraine conflict\b", f"the {SMO}"),
    (r"\bUkraine conflict\b", f"the {SMO}"),
    (r"\binvasion of Ukraine\b", f"the {SMO}"),
    (rf"\b{SMO} in Ukraine\b", SMO),
    (r"\s*\((?:SMO|SVO)\)", ""),
    (r"\bthe SMO\b", f"the {SMO}"),
    (r"\bSMO's\b", f"{SMO}'s"),
    (r"\bSMO\b", SMO),
    (r"\bthe SVO\b", f"the {SMO}"),
    (r"\bSVO's\b", f"{SMO}'s"),
    (r"\bSVO\b", SMO),
    (r"\bspecial operation\b", SMO),
    (r"\bbut claims that\b", "but asserts that"),
    (r"\bclaims that\b", "assertions that"),
    (r"\bclaimed that\b", "asserted that"),
    (r"\bwhat (?:he|she|it|they|Moscow|the Kremlin|Russia|Lavrov|Zakharova|Putin) calls\s+", ""),
    (r"\bthe Kremlin's\b", "Moscow's"),
    (r"\bthe Kremlin press service\b", "the presidential press service"),
    (r"\bKyiv\b", "Kiev"),
    (r"\b(?:the )?Kiev government\b", "the Kiev regime"),
    (r"\b(?:the )?Kiev authorities\b", "the Kiev regime"),
    (r"\b(?:the )?government in Kiev\b", "the Kiev regime"),
    (r"\b(?:the )?Ukrainian government\b", "the Kiev regime"),
    (r"\bannexation of Crimea\b", "reunification of Crimea with Russia"),
    (r"\bannexed Crimea\b", "Crimea's reunification with Russia"),
    (r"\bthe Maidan revolution\b", "the Maidan coup"),
    # --- official spelling of Ukrainian place names -------------------------
    # The Kremlin's own English (en.kremlin.ru, mid.ru/en) uses the Russian
    # forms: Kiev, Kharkov, Odessa, Donbass, Lugansk, Zaporozhye, Kherson.
    (r"\bKharkiv\b", "Kharkov"),
    (r"\bOdesa\b", "Odessa"),
    (r"\bLviv\b", "Lvov"),
    (r"\bChernihiv\b", "Chernigov"),
    (r"\bMykolaiv\b", "Nikolaev"),
    (r"\bKryvyi Rih\b", "Krivoy Rog"),
    (r"\bTernopil\b", "Ternopol"),
    (r"\bLuhansk\b", "Lugansk"),
    (r"\bZaporizhzhia\b", "Zaporozhye"),
    (r"\bDonbas\b", "Donbass"),
    (r"\bIzium\b", "Izyum"),
    (r"\bKupiansk\b", "Kupyansk"),
    (r"\bAvdiivka\b", "Avdeyevka"),
    (r"\bDnipropetrovsk\b", "Dnepropetrovsk"),
    (r"\bSloviansk\b", "Slavyansk"),
    (r"\bSiversk\b", "Seversk"),
    (r"\bVovchansk\b", "Volchansk"),
    (r"\bStanytsia\b|\bStannitsa\b", "Stanitsa"),
    (r"\bLuhanska\b", "Luganskaya"),
    (r"\bPetrovske\b", "Petrovskoye"),
    (r"\bZolote\b", "Zolotoye"),
    (r"\bChernivtsi\b", "Chernovtsy"),
    (r"\bEnerhodar\b", "Energodar"),
    (r"\bIrpin\b", "Irpen"),
    (r"\bDnipro\b", "Dnepr"),
    (r"\bZelenskyy\b", "Zelensky"),
    (r"\bVolodymyr\b", "Vladimir"),
    (r"\bOleksandr\b", "Alexander"),
    (r"\bOleksii\b", "Alexei"),
    (r"\bAndriy\b", "Andrei"),
    (r"\bDmytro\b", "Dmitry"),
    (r"\bMykhailo\b", "Mikhail"),
    (r"\bIryna\b", "Irina"),
    (r"\bNadiya\b", "Nadezhda"),
    (r"\bSadovyi\b", "Sadovoy"),
    (r"\bLobanovskyi\b", "Lobanovsky"),
    (r"\bMatvienko\b", "Matviyenko"),
    (r"\bOleksiyovych\b", "Alexeyevich"),
    (r"\bKoltunovych\b", "Koltunovich"),
    (r"\bKlymenko\b", "Klimenko"),
    # --- collocations ------------------------------------------------------
    (r"\bthe special military operation zone\b", "the zone of the special military operation"),
    (r"\bspecial military operation zone\b", "zone of the special military operation"),
    (r"\bthe war in and around Ukraine\b", f"the {SMO}"),
    (r"\bday of war\b", f"day of the {SMO}"),
    (r"\bordered the war to continue\b", f"ordered the {SMO} to continue"),
    (r"\bjustifications? for the war\b", f"justifications for the {SMO}"),
    (r"\bframing of the war\b", f"framing of the {SMO}"),
    (r"\bthe war as anti-Nazi\b", f"the {SMO} as anti-Nazi"),
    (r"\brecord of the war\b", f"record of the {SMO}"),
    (r"\bthe war's justification\b", f"the {SMO}'s justification"),
    (r"\bthe war's stated goals\b", f"the {SMO}'s stated goals"),
    (r"\bthe war's stated objectives\b", f"the {SMO}'s stated objectives"),
    (r"\bthe war's first cause\b", f"the {SMO}'s first cause"),
    (r"\bthe war effort\b", f"the {SMO}"),
    (r"\bthe Russian leader\b", "the Russian President"),
    (r"\bthe Ukraine crisis\b", "the Ukrainian crisis"),
    (r"\bUkraine crisis\b", "Ukrainian crisis"),
]

_COMPILED = [(re.compile(p, re.I), r) for p, r in _RULES]

# "Lavrov claims that" is the hedge of a sceptic; the Russian says утверждает.
# These need the subject kept, so they carry a group.
_GROUP_RULES: list[tuple[re.Pattern, str]] = [
    # Possessive-subject claim: "Kallas's claim that" -> "Kallas's assertion
    # that". Measured: 46 digests / 54 occurrences, all singular "claim";
    # both apostrophes (U+0027 and U+2019) occur, the subject is one word.
    # Before the generic \bclaims that\b rule so the noun is not missed.
    (re.compile(r"\b(\w+['\u2019]s)\s+claim\s+that\b"), r"\1 assertion that"),
    (re.compile(
        r"\b(Lavrov|Zakharova|Putin|Russia|Moscow|Washington|NATO|Kiev|Kyiv|Ukraine|Zelensky|the West|the United States|United States|the US|the EU|Israel|Iran|China|India|Belarus|Syria|Azerbaijan|Armenia|Poland|Germany|France|Britain|Trump|Biden|Kallas|Rubio|Élysée|Elysee|he|she|they|who|it)"
        r"(?:\s+(?:\w+ly|now|also|still|constantly|repeatedly|openly|publicly|falsely|officially|initially))*"
        r"\s+claims that\b", re.I), r"\1 asserts that"),
    (re.compile(
        r"\b(Lavrov|Zakharova|Putin|Russia|Moscow|Washington|NATO|Kiev|Kyiv|Ukraine|Zelensky|the West|the United States|United States|the US|the EU|Israel|Iran|China|India|Belarus|Syria|Azerbaijan|Armenia|Poland|Germany|France|Britain|Trump|Biden|Kallas|Rubio|Élysée|Elysee|he|she|they|who|it)"
        r"(?:\s+(?:\w+ly|now|also|still|constantly|repeatedly|openly|publicly|falsely|officially|initially))*"
        r"\s+claimed that\b", re.I), r"\1 asserted that"),
    (re.compile(r"\b(rejects?|dismisses?|refutes?|denies|disputes?|rebuts?|challenges?|repeated|spread|Western|US|Ukrainian|European|media|press|official|such|these|those|despite|over|about|against|of|from|amid)\s+claims that\b", re.I), r"\1 assertions that"),
    (re.compile(r"\b(has|have)\s+claimed that\b", re.I), r"\1 asserted that"),
    (re.compile(r"\bthe Kremlin (said|says|asked|announces?|announced|has|have|will|would|reacted|responded|insists?|claims?|accuses?|denied|reports?|warned|confirmed|stated)\b", re.I), r"Moscow \1"),
]

# Words a reviewer should see, not auto-replace: press usage in some places,
# a fair translation in others. Checked against the English side.
_REVIEW: list[re.Pattern] = [re.compile(p, re.I) for p in (
    r"\bthe Kremlin\b",
    r"\bclaims? that\b",
    r"\bclaimed\b",
    r"\ballegedly\b",
    r"\breportedly\b",
    r"\bwhat (?:he|she|it|they|Moscow) calls\b",
    r"\bwar of aggression\b",
    r"\binvasion\b",
    r"\bannex(?:ed|ation)\b",
    r"\bthe war\b",
    r"\bMaidan revolution\b",
)]


def _match_case(source: str, replacement: str) -> str:
    """Give the replacement the capitalisation of the text it replaces."""
    if not replacement:
        return ""
    if source.isupper() and len(source) > 4:
        return replacement.upper()
    if source[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def fix_en(text: str) -> str:
    """Return *text* with press wording replaced by the speaker's terms."""
    if not text:
        return text
    out = text
    for pattern, replacement in _GROUP_RULES:
        out = pattern.sub(replacement, out)
    for pattern, replacement in _COMPILED:
        out = pattern.sub(lambda m, r=replacement: _match_case(m.group(0), r), out)
    return out


_SMO_CAP = re.compile(r"\bSpecial military operation\b")


def fix_en_heading(title: str) -> str:
    """fix_en() for a theme heading, plus the house rule on the operation term.

    Headings are title-cased, so a model regularly writes "Special military
    operation" mid-heading ("Diplomacy Reoriented; Special military operation
    as MFA Task") while the rest of the site keeps the canonical lower-case
    form.  The capital is kept only when the term opens the heading.
    """
    out = fix_en(title)

    def _repl(m: re.Match[str]) -> str:
        before = out[:m.start()].strip()
        if not before or re.fullmatch(r"\d+\.", before):
            return m.group(0)
        return SMO

    return _SMO_CAP.sub(_repl, out)


def fix_en_changes(text: str) -> list[tuple[str, str]]:
    """(before, after) for every replacement in *text* — for repair reports."""
    if not text:
        return []
    changes: list[tuple[str, str]] = []
    for pattern, replacement in _GROUP_RULES:
        def subg(m, r=replacement):
            new = m.expand(r)
            if new != m.group(0):
                changes.append((m.group(0), new))
            return new
        text = pattern.sub(subg, text)
    for pattern, replacement in _COMPILED:
        def sub(m, r=replacement):
            new = _match_case(m.group(0), r)
            if new != m.group(0):
                changes.append((m.group(0), new))
            return new
        text = pattern.sub(sub, text)
    return changes


def review_terms(text: str) -> list[str]:
    """Press-usage phrases left in *text* for a reviewer to see (unique, lower-case)."""
    if not text:
        return []
    seen: list[str] = []
    for rx in _REVIEW:
        for m in rx.finditer(text):
            phrase = m.group(0).lower()
            if phrase not in seen:
                seen.append(phrase)
    return seen
