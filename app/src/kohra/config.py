"""Static configuration: stretches, thresholds and runtime settings read from the environment.

Values that operators may change during the season (seasonal speed caps, feature flags) live in SSM Parameter
Store and are read through :func:`setting`; the defaults below apply when SSM is not configured (tests, local
runs).
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any

VERSION = "1.0.0"


@dataclass(frozen=True)
class Stretch:
    """One section of the Yamuna Expressway (CONTRACT section 1)."""

    id: str
    name: str
    name_hi: str
    km_from: int
    km_to: int
    lat: float
    lon: float
    station: str
    fallback: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Ordered from Greater Noida (km 0) to Agra (km 165); neighbours in the list are adjacent stretches.
STRETCHES: tuple[Stretch, ...] = (
    Stretch("GN", "Greater Noida", "ग्रेटर नोएडा", 0, 35, 28.33, 77.55, "VIDP", None),
    Stretch("JW", "Jewar", "जेवर", 35, 70, 28.08, 77.65, "VIDP", None),
    Stretch("NJ", "Naujheel", "नौझील", 70, 110, 27.82, 77.71, "VIDP", "VIAG"),
    Stretch("MT", "Mathura", "मथुरा", 110, 140, 27.55, 77.78, "VIAG", "VIDP"),
    Stretch("AG", "Agra", "आगरा", 140, 165, 27.30, 77.98, "VIAG", "VIDP"),
)
STRETCH_BY_ID: dict[str, Stretch] = {s.id: s for s in STRETCHES}
STATIONS: tuple[str, ...] = ("VIDP", "VIAG")
# Airports that were never in the training data; stretches scored from them carry "extrapolated: true".
EXTRAPOLATED_STATIONS = frozenset({"VIAG"})

RUNS: tuple[str, ...] = ("1800", "2200", "0000")

# Alert levels (CONTRACT section 6)
WATCH_P = 0.28
LIKELY_P = 0.60
LEVELS = ("CLEAR", "WATCH", "LIKELY", "DEESCALATED")

# Dense fog truth for the scorecard: any report with visibility <= 202 m between 00:00 and 10:00 IST.
DENSE_FOG_M = 202.0

# Feed freshness (P10)
STALE_FEED_MIN = 45.0          # a half-hourly station is stale beyond this age
# How often each airport reports. Delhi reports every 30 minutes; Agra reports hourly at :30 UTC and
# routinely skips the 18:30 UTC (00:00 IST) report, so a fixed 45-minute rule would flag it every night.
REPORT_INTERVAL_MIN: dict[str, float] = {"VIDP": 30.0, "VIAG": 60.0}
STALE_GRACE_MIN = STALE_FEED_MIN - 30.0   # allowed delay beyond the station's own interval
REPORT_MISSING_MIN = 90.0      # the run is tagged "report missing" beyond this age
MIDNIGHT_REPORT_MAX_AGE_MIN = 35.0  # the 00:00 run is retried if Delhi's latest report is older than this

# Safe speed (P8)
REACTION_TIME_S = 2.5
FRICTION_DRY = 0.35
FRICTION_WET_OR_HEAVY = 0.25
STOP_CONVOY_BELOW_M = 50.0
MAX_STEP_KMH = 20
DEFAULT_CAP_CAR = 60
DEFAULT_CAP_HEAVY = 40
# The forecast draft assumes the worst case still handled by a speed number.
DRAFT_VISIBILITY_M = 50.0

PROPOSAL_TIMEOUT_S = 30 * 60

# Defaults for settings that are normally stored in SSM Parameter Store.
_DEFAULTS: dict[str, str] = {
    "speed_cap_car": str(DEFAULT_CAP_CAR),
    "speed_cap_heavy": str(DEFAULT_CAP_HEAVY),
    "bedrock_enabled": "false",
    "polly_enabled": "false",
    "onset_tag_enabled": "false",
}


def env(name: str, default: str | None = None) -> str | None:
    """Read an environment variable, treating an empty string as missing."""
    value = os.environ.get(name)
    return value if value else default


@lru_cache(maxsize=1)
def _ssm_settings() -> dict[str, str]:
    """Load every parameter under ``SETTINGS_PREFIX`` once per Lambda container."""
    prefix = env("SETTINGS_PREFIX")
    if not prefix:
        return {}
    import boto3

    client = boto3.client("ssm")
    out: dict[str, str] = {}
    paginator = client.get_paginator("get_parameters_by_path")
    for page in paginator.paginate(Path=prefix, Recursive=False):
        for p in page["Parameters"]:
            out[p["Name"].rsplit("/", 1)[-1]] = p["Value"]
    return out


def setting(name: str) -> str:
    """Return a setting: SSM value, else environment variable (upper case), else built-in default."""
    try:
        stored = _ssm_settings()
    except Exception:  # SSM unavailable: fall back to safe defaults rather than fail a run
        stored = {}
    if name in stored:
        return stored[name]
    return env(name.upper(), _DEFAULTS.get(name, "")) or ""


def flag(name: str) -> bool:
    """Boolean feature flag (``true``/``1``/``yes`` are on)."""
    return setting(name).strip().lower() in {"true", "1", "yes", "on"}


def int_setting(name: str) -> int:
    """Integer setting with the built-in default when the stored value is not a number."""
    try:
        return int(float(setting(name)))
    except ValueError:
        return int(_DEFAULTS[name])


def speed_caps() -> tuple[int, int]:
    """Seasonal night speed caps (cars, heavy vehicles) in km/h."""
    return int_setting("speed_cap_car"), int_setting("speed_cap_heavy")


def clear_cache() -> None:
    """Forget cached SSM settings (used by tests)."""
    _ssm_settings.cache_clear()


def stale_after_min(station: str) -> float:
    """Age in minutes beyond which a station's latest report counts as stale (45 for Delhi, 75 for Agra)."""
    return REPORT_INTERVAL_MIN.get(station, 30.0) + STALE_GRACE_MIN


def midnight_report_max_age_min(station: str) -> float:
    """Oldest acceptable report for the 00:00 run before the retry is worth running (35 min Delhi, 65 Agra)."""
    return REPORT_INTERVAL_MIN.get(station, 30.0) + (MIDNIGHT_REPORT_MAX_AGE_MIN - 30.0)
