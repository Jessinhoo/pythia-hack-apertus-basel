"""Speech-to-text with an open-weights Whisper model (faster-whisper, CTranslate2).

Apertus does not take audio; the CSS case allows open models for STT. Runs
locally on CPU, no audio leaves the machine (sovereign deployability).

    python -m speech.stt ../data/01_basel_frage01.wav

Settings (.env, all optional):
    STT_MODEL      default deepdml/faster-whisper-large-v3-turbo-ct2 (MIT, ~1.6 GB, downloaded once)
    STT_DEVICE     auto | cpu | cuda (default auto)
    STT_COMPUTE    int8 | float16 | float32 (default int8)
    STT_LANGUAGES  allowed languages, comma-separated (default de,fr,it,en,pt,sq,sr,hr,bs,es)
    STT_MODEL_DE   optional second model for German and Swiss German, e.g. a local
                   CTranslate2 conversion of Flix-AI/flix-swissgerman-full (Whisper
                   large-v3 fine-tuned on Swiss German -> Standard German, Apache-2.0).
                   STT_MODEL still detects the language and handles fr/it/en.

Swiss German has no written standard: Whisper writes it as Standard German,
which is what the pipeline needs. Domain words go in as a prompt so that
"Franchise" or "Selbstbehalt" are spelled correctly.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv

from speech import numbers, terms

load_dotenv()

DEFAULT_MODEL = "deepdml/faster-whisper-large-v3-turbo-ct2"

# Upper bound for audio sent from the browser (a spoken question is well below 1 MB).
MAX_AUDIO_BYTES = 10 * 1024 * 1024
AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".ogg", ".flac", ".webm")

# Vocabulary hints per language (not a transcript, only spellings).
PROMPTS = {
    "de": "Krankenkasse, Grundversicherung, Franchise, Selbstbehalt, Prämie, Leistungsabrechnung, CSS, myCSS.",
    "fr": "Assurance-maladie, assurance de base, franchise, quote-part, prime, décompte de prestations, CSS, myCSS.",
    "en": "Health insurance, basic insurance, deductible, Franchise, Selbstbehalt, premium, CSS, myCSS.",
}


def _setting(name: str, default: str) -> str:
    return os.getenv(name) or default


def model_name() -> str:
    return _setting("STT_MODEL", DEFAULT_MODEL)


def german_model_name() -> str | None:
    return os.getenv("STT_MODEL_DE") or None


def allowed_languages() -> list[str]:
    return [code.strip() for code in _setting("STT_LANGUAGES", "de,fr,it,en,pt,sq,sr,hr,bs,es").split(",") if code.strip()]


@lru_cache(maxsize=2)
def _load(name: str) -> Any:
    from faster_whisper import WhisperModel  # heavy import, only when audio is used

    return WhisperModel(
        name,
        device=_setting("STT_DEVICE", "auto"),
        compute_type=_setting("STT_COMPUTE", "int8"),
    )


def _model() -> Any:
    return _load(model_name())


def _pick_language(model: Any, audio: Any, allowed: list[str]) -> tuple[str, float]:
    """Detect the language, restricted to `allowed` (Whisper may guess e.g. 'nl' for dialect)."""
    language, probability, all_probs = model.detect_language(audio)
    if not allowed or language in allowed:
        return language, probability
    ranked = [(code, prob) for code, prob in all_probs if code in allowed]
    return ranked[0] if ranked else (allowed[0], 0.0)


def _decode(path: str, sampling_rate: int = 16000) -> Any:
    """Audio file -> mono float32 numpy array at 16 kHz.

    Own decoder instead of faster_whisper.decode_audio: that one passes
    `metadata_errors` to av.open, which PyAV 16+ no longer accepts.
    """
    import av
    import numpy as np

    resampler = av.AudioResampler(format="s16", layout="mono", rate=sampling_rate)
    chunks = []
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def transcribe(path: str, language: str | None = None) -> dict[str, Any]:
    """Transcribe an audio file (wav, mp3, ...).

    German text gets digits for number words (speech.numbers) and misheard domain terms put back
    (speech.terms, e.g. "Fondskrise" -> "Franchise"); `text_raw` is the model's own output.
    Returns {"text", "text_raw", "terms_fixed", "language", "language_probability", "duration_s",
    "latency_ms", "model"}.
    """
    started = time.perf_counter()
    model = _model()
    audio = _decode(path)
    probability = 1.0
    if language is None:
        language, probability = _pick_language(model, audio, allowed_languages())

    used = model_name()
    if language == "de" and german_model_name():
        # Basel German came out garbled with the general model ("drei Nächte gesehen");
        # the Swiss German fine-tune writes dialect as Standard German.
        used = german_model_name()
        model = _load(used)
    segments, info = model.transcribe(
        audio,
        language=language,
        beam_size=5,
        initial_prompt=PROMPTS.get(language),
        condition_on_previous_text=False,
    )
    raw = " ".join(segment.text.strip() for segment in segments).strip()
    # The Swiss German fine-tune writes "dreihundert Franken"; the pipeline reads digits only.
    if language == "de":
        text = numbers.words_to_digits(raw)
    elif language in ("es", "pt"):
        text = numbers.romance_words_to_digits(raw)
    else:
        text = raw
    fixed: list[str] = []
    if language == "de":
        text, fixed = terms.fix_terms(text)
    return {
        "text": text,
        "text_raw": raw,
        "terms_fixed": fixed,
        "language": language,
        "language_probability": round(float(probability), 3),
        "duration_s": round(float(info.duration), 1),
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "model": used,
    }


def transcribe_bytes(data: bytes, suffix: str = ".wav", language: str | None = None) -> dict[str, Any]:
    """Transcribe audio received as bytes (browser recording or upload).

    The bytes go to a temporary file that is deleted right after decoding:
    voice recordings are personal data and are never kept.
    Raises ValueError for empty, too large or unsupported input.
    """
    if not data:
        raise ValueError("empty audio")
    if len(data) > MAX_AUDIO_BYTES:
        raise ValueError(f"audio larger than {MAX_AUDIO_BYTES // (1024 * 1024)} MB")
    suffix = suffix.lower() if suffix.startswith(".") else f".{suffix.lower()}"
    if suffix not in AUDIO_SUFFIXES:
        raise ValueError(f"unsupported audio type {suffix}")
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(data)
        tmp.flush()
        return transcribe(tmp.name, language)


if __name__ == "__main__":
    import json

    for audio_path in sys.argv[1:]:
        print(json.dumps({"file": audio_path, **transcribe(audio_path)}, ensure_ascii=False))
