"""Variable message sign text in three chunks (Hazard / Location / Action), English and Hindi (P6).

Amazon Bedrock (Nova Lite, Converse API) may word the sign for a speed proposal, but every number comes from the
rules: the output is rejected unless the action chunk holds exactly the rule-given speed, the hazard holds no
digits and the location holds only the stretch's kilometre marks. Anything rejected, any error, and every
non-speed mode (stop/convoy, stopped traffic, sensor check) use the fixed templates below.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from . import config
from .config import Stretch

log = logging.getLogger(__name__)

KEYS = ("hazard_en", "location_en", "action_en", "hazard_hi", "location_hi", "action_hi")
MAX_CHUNK = 32
_DIGITS = re.compile(r"\d+")

_FIXED = {  # identical to app/frontend/js/rules.js signFor()
    "STOP_CONVOY": {"hazard_en": "DENSE FOG", "action_en": "STOP/CONVOY",
                    "hazard_hi": "घना कोहरा", "action_hi": "रुकें/काफिले में चलें"},
    "QUEUE_WARNING": {"hazard_en": "STOPPED TRAFFIC IN FOG AHEAD", "action_en": "STOP/CONVOY",
                      "hazard_hi": "आगे कोहरे में रुका यातायात", "action_hi": "रुकें/काफिले में चलें"},
    "SENSOR_CHECK": {"hazard_en": "FOG", "action_en": "DRIVE WITH CARE",
                     "hazard_hi": "कोहरा", "action_hi": "सावधानी से चलें"},
}

SYSTEM_PROMPT = (
    "You write text for a highway variable message sign on the Yamuna Expressway in India. "
    "Return only a JSON object with the keys hazard_en, location_en, action_en, hazard_hi, location_hi, "
    "action_hi. Each value is at most 32 characters. English is upper case. Hindi is in Devanagari script. "
    "Hazard names the danger in two or three words. Location names the place and its kilometre range exactly "
    "as given. Action gives the speed limit using exactly the speed given, followed by KM/H in English and "
    "किमी/घं in Hindi. Do not write any other number anywhere: no distances, times, phone numbers or extra "
    "speeds. Use only ASCII digits."
)


def location(stretch: Stretch) -> tuple[str, str]:
    return (f"{stretch.name.upper()} KM {stretch.km_from}-{stretch.km_to}",
            f"{stretch.name_hi} किमी {stretch.km_from}-{stretch.km_to}")


def template_sign(stretch: Stretch, mode: str, speed_car: int | None) -> dict[str, str]:
    """Deterministic sign text for any mode."""
    loc_en, loc_hi = location(stretch)
    if mode == "SPEED":
        chunks = {"hazard_en": "DENSE FOG", "action_en": f"{speed_car} KM/H",
                  "hazard_hi": "घना कोहरा", "action_hi": f"{speed_car} किमी/घं"}
    else:
        chunks = dict(_FIXED[mode])
    return {**chunks, "location_en": loc_en, "location_hi": loc_hi, "generated_by": "template"}


def validate(sign: dict[str, Any], stretch: Stretch, speed_car: int) -> list[str]:
    """Problems with a generated sign; an empty list means it may be shown."""
    problems = []
    for key in KEYS:
        value = sign.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{key} missing")
            continue
        if len(value) > MAX_CHUNK:
            problems.append(f"{key} longer than {MAX_CHUNK}")
        if any(ch.isdigit() and not ch.isascii() for ch in value):
            problems.append(f"{key} uses non-ASCII digits")
    if problems:
        return problems
    km = {str(stretch.km_from), str(stretch.km_to)}
    for lang in ("en", "hi"):
        if _DIGITS.findall(sign[f"hazard_{lang}"]):
            problems.append(f"hazard_{lang} has a number")
        if not set(_DIGITS.findall(sign[f"location_{lang}"])) <= km:
            problems.append(f"location_{lang} has a number other than the km marks")
        if _DIGITS.findall(sign[f"action_{lang}"]) != [str(speed_car)]:
            problems.append(f"action_{lang} must contain exactly the speed {speed_car}")
    return problems


def _extract_json(text: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in model output")
    return json.loads(match.group(0))


def bedrock_sign(client: Any, model_id: str, stretch: Stretch, speed_car: int) -> dict[str, Any]:
    """Ask Bedrock for the six chunks; returns the raw parsed object (not yet validated)."""
    loc_en, loc_hi = location(stretch)
    facts = {"hazard": "dense fog", "place_en": loc_en, "place_hi": loc_hi, "speed_kmh": speed_car}
    resp = client.converse(
        modelId=model_id,
        system=[{"text": SYSTEM_PROMPT}],
        messages=[{"role": "user", "content": [{"text": json.dumps(facts, ensure_ascii=False)}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.2},
    )
    text = "".join(part.get("text", "") for part in resp["output"]["message"]["content"])
    return _extract_json(text)


def make_sign(stretch: Stretch, mode: str, speed_car: int | None, client: Any = None) -> dict[str, str]:
    """Sign for a proposal: Bedrock wording when enabled and valid, otherwise the template."""
    if mode != "SPEED" or speed_car is None or not config.flag("bedrock_enabled"):
        return template_sign(stretch, mode, speed_car)
    try:
        if client is None:
            import boto3

            client = boto3.client("bedrock-runtime")
        raw = bedrock_sign(client, config.env("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0"),
                           stretch, speed_car)
        sign = {k: str(raw.get(k, "")).strip() for k in KEYS}
        for k in ("hazard_en", "location_en", "action_en"):
            sign[k] = sign[k].upper()
        problems = validate(sign, stretch, speed_car)
        if problems:
            log.warning("generated sign rejected: %s", "; ".join(problems))
            return template_sign(stretch, mode, speed_car)
        return {**sign, "generated_by": "bedrock"}
    except Exception as exc:  # Bedrock unavailable, throttled or not enabled for the account
        log.warning("Bedrock sign generation failed: %s", exc)
        return template_sign(stretch, mode, speed_car)
