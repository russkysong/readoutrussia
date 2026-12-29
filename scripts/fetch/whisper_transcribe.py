"""Screen for the Whisper transcripts already in .cache_whisper and output/whisper_review.

Whisper itself was removed on 2026-12-28; new speech is transcribed by gigaam_transcribe.py.
whisper_clean.py and the tests still use these limits and checks.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import transcript_view as tv  # noqa: E402

PARAGRAPH_GAP_SECONDS = 1.5
PARAGRAPH_MAX_CHARS = 700
REVIEW_DIR = ROOT / "output" / "whisper_review"  # failed the screen; not shown until reviewed
# Screening only; passing is not proof of accuracy. Low caption agreement can mean bad Whisper
# output (interpreted speech rendered as invented Russian) or bad captions (machine-translated,
# partial captions), so a failure goes to review, never straight to rejection. Agreement is
# measured in both directions: caption recall catches omissions and fragments, Whisper
# precision catches insertions.
MIN_CAPTION_RECALL = 0.6
MIN_WHISPER_PRECISION = 0.6
LENGTH_RATIO_RANGE = (0.75, 1.33)  # Whisper words / caption words
MIN_CYRILLIC_SHARE = 0.9
MAX_UNTRANSCRIBED_GAP_SECONDS = 90  # may be silence or applause, but has to be looked at
# Per-segment decoder signals that mark an interval for listening (Whisper's own fallback limits).
SUSPECT_COMPRESSION_RATIO = 2.4
SUSPECT_AVG_LOGPROB = -1.0
SUSPECT_NO_SPEECH_PROB = 0.6
# No usable captions (none on YouTube, or set aside as defective): agreement cannot be
# measured, so the transcript is screened on its own signals. Gaps and unsure segments are
# allowed up to a small share of the recording (music, applause, breaks in long broadcasts);
# each is still listed in the .json for listening. (2026-12-13)
# Low floor only: bilateral talks are half foreign speech, so the rate is not a quality signal.
NO_CAPTION_MIN_WORDS_PER_MIN = 30
NO_CAPTION_MAX_REPEATED_SHARE = 0.15  # see tv.whisper_repeated_share
NO_CAPTION_MAX_GAP_SHARE = 0.05
NO_CAPTION_MAX_SUSPECT_SHARE = 0.03


def _words(text: str) -> list[str]:
    return re.findall(r"[а-яё0-9]+", text.lower().replace("ё", "е"))


def _trigrams(words: list[str]) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + 3]) for i in range(len(words) - 2)}


def caption_check(vid: str, text: str, audio_seconds: float = 0.0) -> dict:
    """Two-way agreement with the video's own captions, length ratio, filler and repetitions."""
    captions = tv.BACKFILL_DIR / f"{vid}.txt"
    whisper_words = _words(text)
    caption_words = _words(captions.read_text(encoding="utf-8")) if captions.exists() else []
    whisper_grams, caption_grams = _trigrams(whisper_words), _trigrams(caption_words)
    shared = len(whisper_grams & caption_grams)
    recall = shared / max(1, len(caption_grams))
    precision = shared / max(1, len(whisper_grams))
    length_ratio = len(whisper_words) / max(1, len(caption_words))
    letters = re.findall(r"[a-zа-яё]", text.lower())
    cyrillic = sum(1 for c in letters if c >= "а") / max(1, len(letters))
    _, filler, repetitions = tv.mark_whisper_filler(text)
    if not caption_words:
        wpm = len(whisper_words) / max(audio_seconds / 60, 1)
        repeated = tv.whisper_repeated_share(text)
        return {
            "check_version": tv.WHISPER_CHECK_VERSION, "mode": "no_captions",
            "words_per_minute": round(wpm), "cyrillic_share": round(cyrillic, 2),
            "repeated_share": round(repeated, 3), "filler": filler, "repetitions": repetitions,
            "passed": wpm >= NO_CAPTION_MIN_WORDS_PER_MIN and cyrillic >= MIN_CYRILLIC_SHARE
                      and repeated <= NO_CAPTION_MAX_REPEATED_SHARE,
        }
    return {
        "check_version": tv.WHISPER_CHECK_VERSION,
        "caption_recall": round(recall, 2), "whisper_precision": round(precision, 2),
        "length_ratio": round(length_ratio, 2), "cyrillic_share": round(cyrillic, 2),
        "filler": filler, "repetitions": repetitions,
        "passed": bool(caption_words) and recall >= MIN_CAPTION_RECALL
                  and precision >= MIN_WHISPER_PRECISION
                  and LENGTH_RATIO_RANGE[0] <= length_ratio <= LENGTH_RATIO_RANGE[1]
                  and cyrillic >= MIN_CYRILLIC_SHARE and not filler and not repetitions,
    }


def coverage_check(segments: list[dict], audio_seconds: float, strict: bool = True) -> dict:
    """Untranscribed stretches of the recording and segments the decoder itself was unsure of.

    strict=False (no usable captions): pass when gaps and unsure segments stay under a small
    share of the recording instead of requiring none.
    """
    gaps, cursor = [], 0.0
    for seg in segments:
        if seg["text"].strip():
            if seg["start"] - cursor > MAX_UNTRANSCRIBED_GAP_SECONDS:
                gaps.append([round(cursor), round(seg["start"])])
            cursor = max(cursor, seg["end"])
    if audio_seconds - cursor > MAX_UNTRANSCRIBED_GAP_SECONDS:
        gaps.append([round(cursor), round(audio_seconds)])
    suspect = []
    for seg in segments:
        reasons = [name for name, flagged in (
            ("compression_ratio", seg.get("compression_ratio", 0) > SUSPECT_COMPRESSION_RATIO),
            ("avg_logprob", seg.get("avg_logprob", 0) < SUSPECT_AVG_LOGPROB),
            ("no_speech_prob", seg.get("no_speech_prob", 0) > SUSPECT_NO_SPEECH_PROB and seg["text"].strip()),
            ("filler", bool(tv.mark_whisper_filler(seg["text"])[1])),
        ) if flagged]
        if reasons:
            suspect.append({"start": round(seg["start"], 1), "end": round(seg["end"], 1), "reasons": reasons})
    if strict:
        passed = not gaps and not suspect
    else:
        total = max(audio_seconds, 1)
        gap_share = sum(b - a for a, b in gaps) / total
        suspect_share = sum(s["end"] - s["start"] for s in suspect) / total
        passed = gap_share <= NO_CAPTION_MAX_GAP_SHARE and suspect_share <= NO_CAPTION_MAX_SUSPECT_SHARE
    return {"untranscribed_gaps": gaps, "suspect_intervals": suspect, "passed": passed}
