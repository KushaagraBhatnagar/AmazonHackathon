"""Safe-speed rules for live fog reports (P3, P4, P5, P8).

Kept identical to the browser copy in app/frontend/js/rules.js (tests/test_safety.py checks shared cases).

Stopping distance (m) = 0.278 x V x 2.5 + V^2 / (254 x f), with f = 0.35 for cars on a dry road and 0.25 for a
wet road or heavy vehicles. The safe speed is the highest multiple of 5 km/h whose stopping distance fits in the
reported visibility, capped by the seasonal night limit. Below 50 m the sign shows stop/convoy, not a number.
"""
from __future__ import annotations

import math
from typing import Any

from . import config

FOG_AHEAD_EN = "FOG AHEAD - SLOW DOWN"
FOG_AHEAD_HI = "आगे कोहरा - धीमे चलें"


def stopping_distance(speed_kmh: float, friction: float) -> float:
    """Reaction distance plus braking distance, in metres."""
    return 0.278 * speed_kmh * config.REACTION_TIME_S + speed_kmh ** 2 / (254.0 * friction)


def max_safe_speed(visibility_m: float, friction: float) -> int:
    """Highest speed, rounded down to 5 km/h, whose stopping distance is within the visibility."""
    a = 1.0 / (254.0 * friction)
    b = 0.278 * config.REACTION_TIME_S
    exact = (-b + math.sqrt(b * b + 4 * a * visibility_m)) / (2 * a)
    speed = int(exact // 5) * 5
    while speed > 0 and stopping_distance(speed, friction) > visibility_m + 1e-9:
        speed -= 5
    return max(speed, 0)


def car_friction(road: str) -> float:
    return config.FRICTION_DRY if road == "dry" else config.FRICTION_WET_OR_HEAVY


def classify(visibility_m: float, queue_ahead: bool, source: str) -> str:
    """Mode of a report. A camera reading of exactly 0 m is treated as a fault until a patrol confirms it."""
    if source == "camera" and visibility_m == 0:
        return "SENSOR_CHECK"
    if queue_ahead:
        return "QUEUE_WARNING"
    if visibility_m < config.STOP_CONVOY_BELOW_M:
        return "STOP_CONVOY"
    return "SPEED"


def safe_speeds(visibility_m: float, road: str, caps: tuple[int, int]) -> tuple[int, int]:
    """(car, heavy) safe speeds for a visibility, capped by the seasonal limits."""
    car = min(max_safe_speed(visibility_m, car_friction(road)), caps[0])
    heavy = min(max_safe_speed(visibility_m, config.FRICTION_WET_OR_HEAVY), caps[1])
    return car, heavy


def step_down(stretch_id: str, speed_car: int, speed_heavy: int,
              caps: tuple[int, int]) -> list[dict[str, Any]]:
    """Neighbouring stretches, in both directions, so that adjacent limits differ by at most 20 km/h.

    Walking away from the foggy stretch, each stretch gets the previous limit + 20 (capped). The walk stops at
    the first stretch that is back at the seasonal cap; that stretch still gets the "FOG AHEAD" warning.
    """
    ids = [s.id for s in config.STRETCHES]
    centre = ids.index(stretch_id)
    out: list[dict[str, Any]] = []
    for direction in (-1, 1):
        car, heavy = speed_car, speed_heavy
        i = centre + direction
        while 0 <= i < len(ids):
            car = min(car + config.MAX_STEP_KMH, caps[0])
            heavy = min(heavy + config.MAX_STEP_KMH, caps[1])
            out.append({"stretch_id": ids[i], "speed_car": car, "speed_heavy": heavy,
                        "text_en": FOG_AHEAD_EN, "text_hi": FOG_AHEAD_HI})
            if (car, heavy) == caps:
                break
            i += direction
    return sorted(out, key=lambda step: ids.index(step["stretch_id"]))


def propose(stretch_id: str, visibility_m: float, road: str, queue_ahead: bool, source: str,
            caps: tuple[int, int] | None = None) -> dict[str, Any]:
    """Rule-based part of a proposal: mode, speeds, explanation and step-down."""
    cap_car, cap_heavy = caps or config.speed_caps()
    mode = classify(visibility_m, queue_ahead, source)
    result: dict[str, Any] = {
        "mode": mode,
        "sensor_fault": mode == "SENSOR_CHECK",
        "speed_car": None,
        "speed_heavy": None,
        "seasonal_cap_car": cap_car,
        "seasonal_cap_heavy": cap_heavy,
        "reason": {"stop_dist_at_speed_m": None,
                   "stop_dist_at_cap_m": round(stopping_distance(cap_car, car_friction(road))),
                   "visibility_m": visibility_m},
        "step_down": [],
    }
    if mode == "SENSOR_CHECK":
        return result
    if mode == "SPEED":
        car, heavy = safe_speeds(visibility_m, road, (cap_car, cap_heavy))
        result.update(speed_car=car, speed_heavy=heavy)
        result["reason"]["stop_dist_at_speed_m"] = round(stopping_distance(car, car_friction(road)))
        result["step_down"] = step_down(stretch_id, car, heavy, (cap_car, cap_heavy))
    else:  # STOP_CONVOY or QUEUE_WARNING: traffic is stopping on this stretch
        result["step_down"] = step_down(stretch_id, 0, 0, (cap_car, cap_heavy))
    return result
