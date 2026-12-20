"""Spoken version of a sign (Amazon Polly), stored in S3 and served with short-lived presigned URLs.

The bilingual Indian voice reads the Hindi text, then the English text. The neural voice is tried first and the
standard voice is the fallback, so a region or account without the neural voice still gets audio.
"""
from __future__ import annotations

import logging
from typing import Any

from . import config

log = logging.getLogger(__name__)

VOICES = (("neural", "Kajal"), ("standard", "Aditi"))
URL_TTL_S = 3600

_SPOKEN = (
    ("KM/H", "kilometres per hour"),
    ("किमी/घं", "किलोमीटर प्रति घंटा"),
    ("किमी", "किलोमीटर"),
    (" KM ", " kilometre "),
    ("-", " to "),
    ("/", " or "),
)


def spoken_text(sign: dict[str, str]) -> str:
    """Hindi then English, with abbreviations written out so the voice reads them naturally."""
    parts = [sign[k] for k in ("hazard_hi", "location_hi", "action_hi", "hazard_en", "location_en",
                               "action_en") if sign.get(k)]
    text = ". ".join(parts) + "."
    for short, long in _SPOKEN:
        text = text.replace(short, long)
    return text


def audio_key(proposal_id: str) -> str:
    return f"audio/{proposal_id}.mp3"


def synthesize(polly: Any, s3: Any, bucket: str, proposal_id: str, sign: dict[str, str]) -> str | None:
    """Create the mp3 and return its S3 key, or None when Polly is off or fails."""
    if not config.flag("polly_enabled"):
        return None
    text = spoken_text(sign)
    for engine, voice in VOICES:
        try:
            resp = polly.synthesize_speech(Text=text, OutputFormat="mp3", VoiceId=voice, Engine=engine,
                                           LanguageCode="hi-IN")
            key = audio_key(proposal_id)
            s3.put_object(Bucket=bucket, Key=key, Body=resp["AudioStream"].read(), ContentType="audio/mpeg")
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
