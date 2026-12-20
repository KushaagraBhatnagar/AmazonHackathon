"""Spoken version of a sign (Amazon Polly), stored in S3 and served with short-lived presigned URLs.

The bilingual Indian voice reads the Hindi text, then the English text. Each part is a separate request in its own
language, because the language also decides how numbers are read ("110" is "ek sau das" or "one hundred ten"). The
neural voice is tried first and the standard voice is the fallback, so a region or account without the neural voice
still gets audio.
"""
from __future__ import annotations

import logging
from typing import Any

from . import config

log = logging.getLogger(__name__)

LANGUAGES = (("hi", "hi-IN"), ("en", "en-IN"))
VOICES = (("neural", "Kajal"), ("standard", "Aditi"))
URL_TTL_S = 3600

_SPOKEN = {
    "en": (("KM/H", "kilometres per hour"), (" KM ", " kilometre "), ("-", " to "), ("/", " or ")),
    "hi": (("किमी/घं", "किलोमीटर प्रति घंटा"), ("किमी", "किलोमीटर"), ("-", " से "), ("/", " या ")),
}


def spoken_text(sign: dict[str, str], lang: str) -> str:
    """One language of the sign ("hi" or "en"), with abbreviations written out so the voice reads them naturally."""
    parts = [sign[k] for k in (f"hazard_{lang}", f"location_{lang}", f"action_{lang}") if sign.get(k)]
    if not parts:
        return ""
    text = ". ".join(parts) + "."
    for short, long in _SPOKEN[lang]:
        text = text.replace(short, long)
    return text


def audio_key(proposal_id: str) -> str:
    return f"audio/{proposal_id}.mp3"


def synthesize(polly: Any, s3: Any, bucket: str, proposal_id: str, sign: dict[str, str]) -> str | None:
    """Create the mp3 and return its S3 key, or None when Polly is off or fails."""
    if not config.flag("polly_enabled"):
        return None
    texts = [(code, text) for lang, code in LANGUAGES if (text := spoken_text(sign, lang))]
    for engine, voice in VOICES:
        try:
            # MP3 is a stream of independent frames, so the two parts can simply follow each other.
            body = b"".join(
                polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId=voice, Engine=engine,
                                        LanguageCode=code)["AudioStream"].read()
                for code, text in texts)
            key = audio_key(proposal_id)
            s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="audio/mpeg")
            return key
        except Exception as exc:
            log.warning("Polly %s/%s failed: %s", engine, voice, exc)
    return None


def presigned_url(s3: Any, bucket: str, key: str | None) -> str | None:
    """Fresh presigned GET URL for a stored audio file."""
    if not key:
        return None
    return s3.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key},
                                     ExpiresIn=URL_TTL_S)
