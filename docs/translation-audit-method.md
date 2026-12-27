# Auditing the English against the Russian

The site's rule is that the Russian text is primary and the English is there to help you read it. An audit applies that rule: it asks whether a reader who does not read Russian gets the account the Russian gives — the same statements, in the speaker's terms, with nothing added and nothing lost.

Two questions are outside an audit: whether the account is true, and whether it agrees with how the press elsewhere reports it. The Russian text is the reference.

## 1. What is being checked

- The current pipeline (`ru-first-v1`) writes the Russian summary first, checks every Russian quotation against the saved source text (a verbatim check, see `verify_quotes.py`), and then has a model translate the Russian summary into English.
- In the English section, the Russian quotations are carried over unchanged and paired with the translator's English. The translator does not see the transcript.
- `bilingual_contract.py` checks structure: theme numbers and order, quotation ids, the question and answer roles. Number and ellipsis parity are recorded as review flags. Nothing checks the meaning of the English.
- So an audit has three objects: the English translation of each quotation, the English summary of each theme, and whether the English text is a translation at all.

## 2. Four tests of fidelity

All four are relative to the Russian of the same page.

| Test | Question | A failure looks like |
|---|---|---|
| What is said | Are the statements the same? | a different subject or agent, a changed number or date, a lost negation, condition or reservation, a demand turned into a possibility |
| The speaker's frame | Is it said in the speaker's terms? | an added "claims that" or "allegedly", an added "so-called", analyst commentary ("crucially", "the irony", "this framing"), "what he calls", the speaker's label replaced by another ("the war in Ukraine" for `специальная военная операция`, "Kyiv government" for `киевский режим`), a verb softened (`настаивает` no longer "insists") |
| Completeness | Does the English carry the same content? | the English is shorter than the Russian, a clause or number is missing, or the English adds material the Russian does not have |
| Same text | Are these the same themes? | English themes that do not correspond to the Russian ones; an independently written summary; a one-line Russian theme beside a paragraph of English |

A translation that follows the Russian literally is correct even where the Russian sounds one-sided to a reader elsewhere. Rendering "специальная военная операция" as "special military operation" and "киевский режим" as "Kyiv regime" is the rule of the site, not a slant.

## 3. What counts as bias

The question "is the English slanted?" is a question about asymmetry between the two language versions. Bias is a difference that repeats in one direction: hedging the Russian does not have, a term swapped, a qualifier dropped, an evaluative word added. It can run either way, towards or against the speaker, so count both directions before calling it a pattern.

Because the prompts fix the official terms and forbid analyst distance, a finding of slant is most often a failure to follow the prompt rather than a property of the model. Say which it is.

## 4. Checks, in order

1. **Terms.** For each loaded term (`специальная военная операция`, `киевский режим`, `коллективный Запад`, `так называемый`, `воссоединение`, `освобождение`, `хунта`, `денацификация`), count occurrences on both sides and list the exceptions. Also list acronyms left unexplained in the English (`SMO`) and names with more than one transliteration (Kyiv/Kiev, Donbas/Donbass).
2. **Hedging, both directions.** Count the English hedge words against their Russian sources (`якобы`, `так называемый`, `утверждает`). English hedging less than the Russian is evidence against added skepticism; more is the beginning of a finding. Check the reporting verbs one by one: Russian `настаивает` should stay "insists", not turn into "claims", "argues" or "frames"; a low "insists" rate against the Russian is a systematic softening.
3. **Numbers.** Normalise thousands separators and decimal commas before comparing, or most mismatches are formatting. Then look for digits that appear on one side only.
4. **Negation and modality.** Flag Russian negations with no negative in the English and clear the false positives (contractions, "despite", "without", "never", "nowhere"). Check demands, prohibitions and conditionals separately from plain statements.
5. **Coverage.** Compare lengths pair by pair. A translated quotation under about 45 per cent of the source length has dropped clauses; a theme whose Russian is one sentence and whose English is a paragraph is not a translation of it.
6. **Is it a translation at all?** Translate each digest's longest Russian theme with a machine translator, then measure how much of that translation appears in the published English. High overlap means the English tracks the Russian; low overlap means it was written separately. Treat the measure as a screen and confirm the edges by reading the pairs.
7. **Leakage.** Look for Cyrillic in the English, raw template text (`> >`, `Translation:`, `[Q`), internal notes and stray codes.
8. **Consistency.** The same English sentence used for two different Russian quotations is either a repeated line or a mispairing; check which.

## 5. Whole corpus, not a sample

The site is small enough to check in full: read `sitemap.xml`, fetch every digest page, and pair the two languages with the page's own markup. Report how many pages were fetched against the number in the sitemap. A handful of quotations cannot separate a model's habit from an outlier.

## 6. The report

- Verdict first, in the site's own terms: can a reader rely on the English for the account?
- Then how the English is produced and what the code checks — the gap between the two is where defects live.
- Findings grouped by the four tests, each with counts and a page to open.
- Separate: wrong meaning, frame drift, lost content, texts that are not translations, format leaks, style.
- Say at the top what was compared (the site's Russian against the site's English) and what was not (the transcript against the summary).

## 7. Limits

- The audit compares the site's Russian with the site's English. Whether the Russian summary is fair to the transcript is a different question, covered only for quotations by the verbatim check.
- The Russian summaries are themselves written by a model and gloss over detail. The English is measured against that Russian, not against the transcript.
- The machine-translation comparison is a screen for "translated or not". It is not a score of fidelity and should never be quoted as one.
