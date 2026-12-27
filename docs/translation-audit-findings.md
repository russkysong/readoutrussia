# Translation and pipeline audit: readoutrussia

**Site:** https://readoutrussia.russkysong.com/ · **Repo:** https://github.com/russkysong/readoutrussia
**Audit date:** 28 December 2026 · **Corpus state:** 777 digests (sitemap), 776 pages fetched

## Summary

The English is faithful and keeps the speaker's terminology. I found no systematic "liberal" rewording: loaded Russian terms stay intact, the English hedges slightly *less* than the Russian, and numbers are not altered. The real problems are QA, not ideology — about 9% of digests carry an **independently written English summary rather than a translation** of the Russian, a handful of quotes are plainly mistranslated, and the validation contract never inspects the English text, so template leaks and Cyrillic fragments have shipped.

## 1. How the English is produced

The current pipeline (`digest_pipeline.py`, `pipeline: ru-first-v1`) works in this order:

1. A language model writes a **Russian** digest from the transcript (`PROMPT_RU`).
2. Code checks every Russian quotation **verbatim** against the saved source text (`verify_quotes.py`). A quote that cannot be located blocks the build.
3. A language model **translates the finished Russian digest** into English (`PROMPT_EN_TRANSLATE`). Quotations are passed by `[Qn]` id; code re-inserts the verified Russian and pairs it with the model's English gloss. The translator never sees the transcript.
4. `bilingual_contract.enforce` checks **structure only**: theme numbers and order, quote ids per theme, same Q/A roles. Number parity and ellipsis parity are recorded as *review* flags, not blocking.

Consequences:

- The Russian quotations are machine-verified. **The English is never verified for meaning** — not the quote glosses, not the summaries.
- The English is a translation of a *model-written Russian summary*, so any slip in the Russian summary is carried into the English.
- The prompts hard-code the house voice (`PERSPECTIVE_EN` in `digest_pipeline.py`, duplicated in the legacy `analyzer.py` prompt): "special military operation" not "invasion", the speaker's terms rendered straight, no "claims that" / "propaganda" / scare quotes, keep "so-called" only where the speaker uses `так называемый`.
- The corpus mixes generations. The README states the current method was used for 142 of 777 summaries; the rest were made by earlier versions. Any divergence below is partly explained by that, but the site presents every digest as parallel text.

## 2. What the corpus shows

Measured over 776 digests: **20,354 quote pairs** and **15,793 theme-summary pairs**.

| Check | Result |
|---|---|
| `специальная военная операция` → "special military operation" | 89 of 93 quotes (the other 4 are shortened glosses) |
| `киевский режим` → "Kyiv regime" | 260 of 274 summary instances (+11 "Kiev regime") |
| `так называемый` → "so-called" (quotes) | 242 Russian vs 248 English — 1:1 |
| `якобы` → hedging (summaries) | 115 Russian vs 47 English ("allegedly") — English hedges **less** |
| `воссоединение` / `освобождение` / `хунта` / `денацификация` | "reunification" / "liberation" / "junta" / "denazification", all kept |
| `нацистский режим`, `неонацист` | "Nazi regime", "neo-Nazi" kept |
| Digits inside quotes | no altered numbers found; only decimal-comma and thousands formatting |
| Negation parity | no dropped negation in 625 candidates (all resolved by contractions, "despite", "without", "nowhere") |
| "invasion", "annexed", "war" | only where the Russian says `вторжение`, `аннексировать`, `война` |
| "Russian regime" / "Putin's regime" | 0 occurrences |

A cross-check with an independent machine translation supports this: for 56% of digests (433 of 774) the site's English recovers ≥80% of a straight MT of the Russian, i.e. it is a close translation. The "house voice" is working; the prompt-level fixes for political vocabulary are effective.

## 3. Findings

### 3.1 About 9% of digests are not translations of the Russian

Google-MT overlap per digest (recall of a straight MT of the Russian in the published English): 433 ≥0.80, 226 at 0.60–0.80, 45 at 0.40–0.60, 50 at 0.20–0.40, 20 below 0.20. That leaves **70 digests where the English is best described as an independent summary**.

- 31 are condensations (English much shorter than Russian),
- 35 are rewrites of similar length (often with editorial commentary absent from the Russian),
- 4 are expansions.

Example — https://readoutrussia.russkysong.com/d/8530ac2dc4/ (Zakharova briefing, 20 Aug 2026). Theme 1 Russian: "Визит архиепископа Галлахера продолжит двусторонний и международный диалог." English: a 250-character paragraph naming the archbishop, dates, Lavrov's talks and expected agenda. The English was not produced from that Russian.

Related symptoms:

- **10 digests** where the Russian "summary" is a one-line thesis (70–230 chars) while the English is a full 400–700 char paragraph (e.g. `d/8530ac2dc4`, `d/a76285acb2`, `d/0284f0d682`, `d/df8cabd79a`).
- **106 themes in 63 digests** where the Russian and English summaries share no number at all — a strong marker that they were written separately.
- In these digests the English adds an analyst voice the house prompt is meant to suppress: "Crucially", "the core irony", "This framing is a signature of Russian diplomatic outreach", "the militarization of the regional narrative". Editorial-marker density ("framing", "explicitly", "crucially", "notably", "pointedly") is roughly 30× higher in this bucket than in genuine translations. The direction is usually pro-Russian or neutral, but it is the model's own commentary, not the speaker's.

### 3.2 Clear mistranslations

| Digest | Russian | English on site | Should be |
|---|---|---|---|
| [fdd267146d](https://readoutrussia.russkysong.com/d/fdd267146d/) | Это очень сильное признание | This is an outright lie. | "This is a very strong admission" |
| [fdd267146d](https://readoutrussia.russkysong.com/d/fdd267146d/) | Это саморазоблачение | This is an outright lie. | "This is self-exposure" |
| [73b685db1d](https://readoutrussia.russkysong.com/d/73b685db1d/) | Т.Х.Аль Тани: (speaker label) | So-called Al-Tani: | "T.H. Al Thani:" |
| [bb906dc097](https://readoutrussia.russkysong.com/d/bb906dc097/) | иранской аграрной программы | Iranian agrarian program | "Iranian nuclear programme" (source/ASR error carried through) |
| [0ca8f7cd67](https://readoutrussia.russkysong.com/d/0ca8f7cd67/) | (long quote) | (А.В.Новак) | quote translation replaced by a Cyrillic speaker label |
| [e9fd0ca87f](https://readoutrussia.russkysong.com/d/e9fd0ca87f/) | (long quote) | (al-Jubeir) | same |

### 3.3 Fidelity loss inside quote glosses

- **146** English glosses insert an ellipsis the Russian does not have; **67** quotes longer than 80 characters are translated at under 45% of the source length.
- Example — https://readoutrussia.russkysong.com/d/4e80edbd7a/: the Russian quote opens "перемирие, которого опять добивается В.А.Зеленский, хотя бы на 60 дней… для нас неприемлемо" and the English starts at "Any truce was immediately used to pump Ukraine with new weapons…". The key clause (a truce is unacceptable to Russia) is missing from the English quote.
- The contract treats an added ellipsis as a *review* flag ("gloss_ellipsis_mismatch"), so these pass silently.

### 3.4 Template and format leaks (no check inspects the English)

- [6924bbfb1d](https://readoutrussia.russkysong.com/d/6924bbfb1d/): 17 themes carry `> > Translation: "..."` with Russian text inside the English summary.
- [32a3bec421](https://readoutrussia.russkysong.com/d/32a3bec421/): 2 themes splice `"русская цитата" Translation: "..."` into the English summary.
- 29 themes across those two digests contain the literal string `Translation:`; 214 themes in 73 digests contain Cyrillic characters in the English summary (some intentional, some leakage).
- [1556835cfa](https://readoutrussia.russkysong.com/d/1556835cfa/): ships the internal note `*(No suitable quotes in the pool for this theme)*`.
- [a8f287990d](https://readoutrussia.russkysong.com/d/a8f287990d/): stray `Q9`; [909068225a](https://readoutrussia.russkysong.com/d/909068225a/): stray `K99`.

### 3.5 Style and terminology slips

- `SMO` left unexplained in 7 quote glosses and 32 summaries, against the prompt's own rule to write "special military operation".
- Calques: "on Ukraine" for `на Украине` (30 quotes; some are legitimate renderings of `по Украине`), "on the fact that" (28), "worthily" for `достойно` (9), "in the perspective" (4).
- Transliteration drift: Kyiv/Kiev 1,294/119; Donbas/Donbass 210/191; Luhansk/Lugansk 124/39; Zaporozhye/Zaporizhzhia 29/23.
- "claims that" appears in 151 English summaries. In 26 the Russian has no hedged verb (`тезис`, `слухи`) — slightly more skeptical than the source, though "claim" is often a fair rendering of `утверждает`.
- ASR stutters are quoted verbatim and therefore appear in the English ("we will do nothing nothing"); these are transcript artifacts, not translation errors.

## 4. Verdict

- **Terminology and tone: sound.** No evidence of liberal or Western softening; if anything the English carries less hedging than the Russian.
- **Fidelity: good for the majority**, weak where the English is an independent summary (≈9% of digests) and in a small number of quote glosses.
- **The main gap is verification:** the contract verifies the Russian and only the shapes of the English. Nothing would catch a wrong gloss, a dropped clause, or a leaked template string.

## 5. Suggested fixes

1. **In `bilingual_contract.py`**: block or review an English theme body that contains Cyrillic, `> >`, `Translation:`, `[Q` or a leftover code (`Q\d+`, `K\d+`).
2. **Quote-gloss checks**: block when an English gloss adds an ellipsis absent from the Russian, or when `len(en)/len(ru) < 0.5` for quotes over ~80 characters.
3. **Term enforcement on the English**: expand first-use `SMO` to "special military operation", and pin one transliteration per name (Kyiv, Donbas, Luhansk, Zaporizhzhia).
4. **Regenerate the 70 flagged digests** with the current `ru-first-v1` path, or label them as independently written summaries.
5. **Manual corrections**: the six cells in §3.2 and the template leaks in §3.4.
6. **Optional back-translation gate** for new digests: translate the English back to Russian with a local model and flag large divergence from the Russian summary — cheap, and it catches exactly the class of failure in 3.1 and 3.2.

## Scope and method

- Compared the site's own paired texts (Russian summary ↔ English summary, Russian quote ↔ English quote) as published; the underlying Russian transcripts were not re-read sentence by sentence.
- Fetch: sitemap.xml → 776 of 777 digest pages; parsed into pairs; all counts above computed from that set.
- MT overlap: one free translation call per digest on its longest theme (`clients5.google.com/translate_a/t`), token-set recall and Jaccard; treated as a proxy and corroborated by spot checks.
- Numbers in tables are counts of site text, not estimates.

## Appendix: digests whose English least matches its Russian (MT-recall < 0.40)

These 70 are the candidates for an independent English summary (or heavy condensation). Lower recall means the English has less in common with a straight translation of the Russian.

| Digest | Date | Recall | Title |
|---|---|---:|---|
| [c1693871fb](https://readoutrussia.russkysong.com/d/c1693871fb/) | 2013-12-12 | 0.32 | Presidential Address to the Federal Assembly |
| [370dd33af5](https://readoutrussia.russkysong.com/d/370dd33af5/) | 2014-02-14 | 0.38 | Press Conference of Sergey Lavrov and Frank-Walter Steinmeier, Moscow, 1… |
| [256be0e6c1](https://readoutrussia.russkysong.com/d/256be0e6c1/) | 2018-05-03 | 0.39 | Press conference of Sergey Lavrov and Ayman Safadi |
| [b8c564ffd6](https://readoutrussia.russkysong.com/d/b8c564ffd6/) | 2025-08-28 | 0.34 | Lavrov Press Conference Following Talks with Turkmenistan's FM R.O. Meredov |
| [eb48a6e5a0](https://readoutrussia.russkysong.com/d/eb48a6e5a0/) | 2025-09-27 | 0.37 | Foreign Minister Sergey Lavrov's Address to the General Political Debate… |
| [5fa33e1213](https://readoutrussia.russkysong.com/d/5fa33e1213/) | 2025-10-01 | 0.08 | Lavrov's Opening Remarks at Meeting with South Ossetian FM Akhsar Dzhioev |
| [48e1673957](https://readoutrussia.russkysong.com/d/48e1673957/) | 2025-10-07 | 0.25 | Lavrov's Opening Statement at the Meeting with Afghan FM Amir Khan Mutta… |
| [4ba14a87cf](https://readoutrussia.russkysong.com/d/4ba14a87cf/) | 2025-10-08 | 0.32 | Fragment from S.V. Lavrov's Interview for the \"Bridges to the East\" Pr… |
| [6e76c82860](https://readoutrussia.russkysong.com/d/6e76c82860/) | 2025-10-08 | 0.38 | Fragment of S.V. Lavrov's Interview for the \"Bridges to the East\" Project |
| [1eaf8d9b24](https://readoutrussia.russkysong.com/d/1eaf8d9b24/) | 2025-10-09 | 0.31 | Interview of Russian Foreign Minister S.V. Lavrov for the RT Project \"B… |
| [e0ec7019ca](https://readoutrussia.russkysong.com/d/e0ec7019ca/) | 2025-10-13 | 0.21 | Lavrov's Meeting with Arab Media Representatives |
| [b39d1311ae](https://readoutrussia.russkysong.com/d/b39d1311ae/) | 2025-10-16 | 0.25 | Lavrov's Opening Remarks at Talks with Moroccan FM Nasser Bourita |
| [99e38848c6](https://readoutrussia.russkysong.com/d/99e38848c6/) | 2025-10-17 | 0.22 | Video Address by Russian Foreign Minister S.V. Lavrov on the 20th Annive… |
| [3431207afe](https://readoutrussia.russkysong.com/d/3431207afe/) | 2025-10-20 | 0.36 | Foreign Minister Sergey Lavrov's Video Address to the XVII Assembly of t… |
| [ccdbd94e5d](https://readoutrussia.russkysong.com/d/ccdbd94e5d/) | 2025-10-20 | 0.38 | Interview of Russian Foreign Minister Sergey Lavrov for a Documentary Pr… |
| [680e78bb31](https://readoutrussia.russkysong.com/d/680e78bb31/) | 2025-10-21 | 0.19 | Lavrov's Opening Remarks at Talks with Ethiopian FM Gedion Timotheos |
| [d382284897](https://readoutrussia.russkysong.com/d/d382284897/) | 2025-11-16 | 0.21 | Interview of the Minister of Foreign Affairs of the Russian Federation S… |
| [9998b95bb6](https://readoutrussia.russkysong.com/d/9998b95bb6/) | 2025-11-17 | 0.23 | Opening Remarks by Russian Foreign Minister Sergey Lavrov During Talks w… |
| [a918811af2](https://readoutrussia.russkysong.com/d/a918811af2/) | 2025-11-18 | 0.20 | Lavrov's Opening Remarks at Talks with Pakistani FM Ishaq Dar |
| [8e8479d59f](https://readoutrussia.russkysong.com/d/8e8479d59f/) | 2025-11-20 | 0.39 | Fragment from Foreign Minister Sergey Lavrov's Interview for the Documen… |
| [dbf53c1a13](https://readoutrussia.russkysong.com/d/dbf53c1a13/) | 2025-11-20 | 0.24 | Video Address by Russian Foreign Minister S.V. Lavrov to the Organizers… |
| [48bc71a816](https://readoutrussia.russkysong.com/d/48bc71a816/) | 2025-11-25 | 0.39 | Lavrov's Opening Remarks at the Joint Session of the Collegiums of the R… |
| [fdd267146d](https://readoutrussia.russkysong.com/d/fdd267146d/) | 2025-11-25 | 0.27 | Lavrov Interview with the Franco-Russian Dialogue Association YouTube Ch… |
| [856ea024bd](https://readoutrussia.russkysong.com/d/856ea024bd/) | 2025-12-20 | 0.32 | Lavrov Press Conference at the Second Russia–Africa Partnership Forum Mi… |
| [ecbacf7d04](https://readoutrussia.russkysong.com/d/ecbacf7d04/) | 2025-12-20 | 0.36 | Lavrov's Opening Remarks — Talks with South Sudan FM Monday Semaya Kumba |
| [b0cf434f75](https://readoutrussia.russkysong.com/d/b0cf434f75/) | 2025-12-23 | 0.19 | Lavrov's Address to the General Assembly of the Russian Commission for U… |
| [58a966f0e9](https://readoutrussia.russkysong.com/d/58a966f0e9/) | 2025-12-24 | 0.16 | Lavrov's Opening Statement at Talks with Syrian FM al-Shibani |
| [17576a5648](https://readoutrussia.russkysong.com/d/17576a5648/) | 2026-01-07 | 0.04 | Interview of Russian Foreign Minister Sergey Lavrov with Evangelina Berd… |
| [a9be9390ce](https://readoutrussia.russkysong.com/d/a9be9390ce/) | 2026-01-14 | 0.30 | Lavrov Press Conference with Namibian Foreign Minister Ashipala-Musavyi |
| [d1651abae7](https://readoutrussia.russkysong.com/d/d1651abae7/) | 2026-01-14 | 0.33 | Lavrov's Opening Statement at Talks with Namibian Foreign Minister Selma… |
| [4e80edbd7a](https://readoutrussia.russkysong.com/d/4e80edbd7a/) | 2026-01-29 | 0.24 | Interview of the Russian Foreign Minister S.V. Lavrov with Turkish Media… |
| [bdd5650736](https://readoutrussia.russkysong.com/d/bdd5650736/) | 2026-02-02 | 0.21 | Lavrov's Opening Remarks at Talks with CSTO Secretary General T.Sh. Masa… |
| [492b620fbf](https://readoutrussia.russkysong.com/d/492b620fbf/) | 2026-02-05 | 0.11 | Interview of Russian Foreign Minister S.V. Lavrov with RT, Moscow, 5 Feb… |
| [a351612172](https://readoutrussia.russkysong.com/d/a351612172/) | 2026-02-05 | 0.14 | Lavrov's Speech at the Presentation of Perm Krai |
| [2a78480195](https://readoutrussia.russkysong.com/d/2a78480195/) | 2026-02-06 | 0.33 | Lavrov Press Statement and Q&A Following Talks with OSCE Chairperson-in-… |
| [5e05dfb31f](https://readoutrussia.russkysong.com/d/5e05dfb31f/) | 2026-02-06 | 0.25 | Lavrov's Opening Remarks at Talks with the OSCE Chairperson-in-Office (C… |
| [2bad9c3f60](https://readoutrussia.russkysong.com/d/2bad9c3f60/) | 2026-02-09 | 0.12 | Opening Statement by Foreign Minister Lavrov at Meeting with Tanzania's… |
| [6602ac4e78](https://readoutrussia.russkysong.com/d/6602ac4e78/) | 2026-02-09 | 0.28 | Lavrov's Speech at the XV Valdai Middle East Conference |
| [36262d51e8](https://readoutrussia.russkysong.com/d/36262d51e8/) | 2026-03-31 | 0.38 | Address by Minister of Foreign Affairs S.V. Lavrov at the General Assemb… |
| [d73f1f93dc](https://readoutrussia.russkysong.com/d/d73f1f93dc/) | 2026-04-03 | 0.37 | Joint Press Conference of Russian FM Lavrov and Egyptian FM Badr Abdelat… |
| [f1d2eedeb1](https://readoutrussia.russkysong.com/d/f1d2eedeb1/) | 2026-04-03 | 0.21 | Lavrov's Opening Statement at Negotiations with Egyptian FM Abdelatty |
| [0284f0d682](https://readoutrussia.russkysong.com/d/0284f0d682/) | 2026-04-06 | 0.18 | Lavrov's Address at the Russia-Islamic World Strategic Vision Group Meet… |
| [5dade4d045](https://readoutrussia.russkysong.com/d/5dade4d045/) | 2026-04-08 | 0.39 | Lavrov's Address to the Council of Heads of Russian Federation Subjects… |
| [f766366f6c](https://readoutrussia.russkysong.com/d/f766366f6c/) | 2026-04-09 | 0.07 | Lavrov's Remarks at the International Youth Festival Presentation |
| [fa18855bf6](https://readoutrussia.russkysong.com/d/fa18855bf6/) | 2026-04-09 | 0.23 | Lavrov Media Response on Ukraine Contacts |
| [73d46eec13](https://readoutrussia.russkysong.com/d/73d46eec13/) | 2026-05-13 | 0.16 | Lavrov's Video Address to the II CIS International Legal Forum |
| [77d4616970](https://readoutrussia.russkysong.com/d/77d4616970/) | 2026-05-14 | 0.25 | Lavrov's Video Address to the X Forum of Young Diplomats of OIC Countries |
| [cedd13b4ad](https://readoutrussia.russkysong.com/d/cedd13b4ad/) | 2026-05-15 | 0.28 | Lavrov's Speech at the III BRICS Foreign Ministers' Session on Global Go… |
| [9879590585](https://readoutrussia.russkysong.com/d/9879590585/) | 2026-05-22 | 0.35 | Address by Russian Foreign Minister S.V. Lavrov at the Second Internatio… |
| [bc8dfe0f2d](https://readoutrussia.russkysong.com/d/bc8dfe0f2d/) | 2026-05-22 | 0.37 | Lavrov's Speech to the United Russia Commission on International Coopera… |
| [76555625ae](https://readoutrussia.russkysong.com/d/76555625ae/) | 2026-06-05 | 0.32 | Lavrov's Opening Remarks at Meeting with GECF Secretary General Mshelibloi |
| [7c2e7384a1](https://readoutrussia.russkysong.com/d/7c2e7384a1/) | 2026-06-05 | 0.29 | Lavrov's Opening Remarks at Meeting with Milorad Dodik |
| [b8f7d2823e](https://readoutrussia.russkysong.com/d/b8f7d2823e/) | 2026-06-05 | 0.33 | Interview by Russian Foreign Minister S.V. Lavrov to MIC \"Izvestiya,\"… |
| [56eff5ebb2](https://readoutrussia.russkysong.com/d/56eff5ebb2/) | 2026-06-06 | 0.33 | Video Address by Foreign Minister Lavrov on Russian Language Day |
| [57e0435756](https://readoutrussia.russkysong.com/d/57e0435756/) | 2026-06-08 | 0.04 | Press Conference of Russian FM Lavrov with Bangladesh FM Rahman, Moscow,… |
| [8c246fd7ee](https://readoutrussia.russkysong.com/d/8c246fd7ee/) | 2026-06-08 | 0.25 | Lavrov's Opening Remarks at Negotiations with Bangladesh FM H. Rahman |
| [119cbf519f](https://readoutrussia.russkysong.com/d/119cbf519f/) | 2026-06-10 | 0.13 | Lavrov's Speech at the CSTO Foreign Ministers' Council (Expanded Format)… |
| [10a3360226](https://readoutrussia.russkysong.com/d/10a3360226/) | 2026-06-11 | 0.16 | Lavrov's Opening Remarks at Meeting with Bahraini FM Al-Zayani |
| [2be21cf2f2](https://readoutrussia.russkysong.com/d/2be21cf2f2/) | 2026-06-11 | 0.33 | Lavrov's Opening Remarks at Meeting with AU Commissioner Bankole Adeoye |
| [348fce3854](https://readoutrussia.russkysong.com/d/348fce3854/) | 2026-06-15 | 0.07 | Lavrov Press Approach After Talks with Lukashenko, Minsk |
| [7c3df66acf](https://readoutrussia.russkysong.com/d/7c3df66acf/) | 2026-06-15 | 0.14 | Response by Russian Foreign Minister S.V. Lavrov to Media Question, Mins… |
| [9cf44b4e8e](https://readoutrussia.russkysong.com/d/9cf44b4e8e/) | 2026-06-15 | 0.24 | Lavrov's Media Response, Minsk, 15 June 2026 |
| [a59425b4ac](https://readoutrussia.russkysong.com/d/a59425b4ac/) | 2026-06-16 | 0.12 | Opening Statement by Russian FM Lavrov During Talks with Turkish FM Fidan |
| [ac913814b9](https://readoutrussia.russkysong.com/d/ac913814b9/) | 2026-06-16 | 0.24 | Lavrov's Joint Press Conference with Turkish FM Fidan, Moscow, June 16,… |
| [b5861612eb](https://readoutrussia.russkysong.com/d/b5861612eb/) | 2026-06-18 | 0.14 | MFA Russia Spokesperson Briefing by M.V. Zakharova |
| [d1d26ab700](https://readoutrussia.russkysong.com/d/d1d26ab700/) | 2026-06-19 | 0.24 | Lavrov Press Conference with Madagascar FM Ndiaiye — Moscow, June 19, 2026 |
| [a76285acb2](https://readoutrussia.russkysong.com/d/a76285acb2/) | 2026-07-29 | 0.10 | Sergey Lavrov interview with TASS Director General Andrey Kondrashov |
| [8530ac2dc4](https://readoutrussia.russkysong.com/d/8530ac2dc4/) | 2026-08-20 | 0.00 | Briefing by Maria Zakharova, Moscow, 20 August 2026 |
| [a503789f6f](https://readoutrussia.russkysong.com/d/a503789f6f/) | 2026-09-11 | 0.26 | Sergey Lavrov interview with internet project «Сама Меньшова», Moscow, 8… |
| [7a6e61e96e](https://readoutrussia.russkysong.com/d/7a6e61e96e/) | 2026-09-22 | 0.36 | Foreign Minister Sergey Lavrov’s remarks at the 4th Dialogue on Fakes In… |
