"""Build the evening fog plan for all stretches."""
from datetime import datetime

from . import features, model, safety
from .stretches import STATIONS, STRETCHES


def build_plan(now_ist=None, forecast=None, metars=None):
    """forecast/metars can be injected for tests; otherwise they are fetched live."""
    now_ist = now_ist or datetime.now(features.IST)
    night = features.target_night(now_ist)
    errors = []
    if forecast is None:
        try:
            forecast = features.fetch_forecast([(s["lat"], s["lon"]) for s in STRETCHES])
        except Exception as e:  # noqa: BLE001
            errors.append(f"Open-Meteo forecast unavailable: {e}")
            forecast = [None] * len(STRETCHES)
    if metars is None:
        try:
            metars = features.fetch_metars(STATIONS, night)
        except Exception as e:  # noqa: BLE001
            errors.append(f"IEM METAR unavailable: {e}")
            metars = {}

    stretches = []
    for s, om in zip(STRETCHES, forecast):
        values = features.forecast_features(om, night) if om else {}
        station = s["station"] if metars.get(s["station"]) else s["fallback"]
        obs_vals, obs_info = features.obs_features(metars.get(station, []), night, now_ist)
        values.update(obs_vals)
        result = model.score(values, station)
        stretches.append({
            "id": s["id"], "name": s["name"], "km": s["km"], "lat": s["lat"], "lon": s["lon"],
            "station": station, "station_fallback_used": station != s["station"],
            **obs_info, **result,
            "actions": safety.plan_actions(result["level"], s),
        })

    return {
        "night": night.isoformat(),
        "issued_at": now_ist.isoformat(timespec="minutes"),
        "thresholds": {"watch": model.WATCH, "likely": model.LIKELY},
        "stretches": stretches,
        "errors": errors,
        "note": ("Scores come from a logistic regression trained on airport METARs (6 airports, 2 winters). "
                 "Stretch scores are an extrapolation from the nearest airport; no speed is set without an officer."),
    }
