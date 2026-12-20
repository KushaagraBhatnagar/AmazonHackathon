"""Fog score from the trained 9-feature logistic regression (research/experiments/model_recommended.json).

Pure standard library, so it runs inside Lambda with no layers.
"""
import json
import math
import os
import pathlib

_MODEL = json.loads((pathlib.Path(__file__).parent / "model.json").read_text())

FEATURES = _MODEL["features"]

# Thresholds chosen out-of-fold on the training winters (see research/04-final-plan.md, section 2c).
WATCH = float(os.environ.get("WATCH_THRESHOLD", _MODEL["thresholds_tuned_oof"]["watch_pod85"]))
LIKELY = float(os.environ.get("LIKELY_THRESHOLD", _MODEL["thresholds_tuned_oof"]["likely_maxcsi"]))


def _label(name, x, station):
    if name == "prev_bm_RH":
        return f"Forecast night humidity {x:.0f}%"
    if name == "prev_bm_T":
        return f"Forecast night temperature {x:.1f} °C"
    if name == "prev_bm_Td":
        return f"Forecast night dew point {x:.1f} °C"
    if name == "prev_bm_CC":
        return f"Forecast night cloud cover {x:.0f}%"
    if name == "o18_dpd":
        return f"Evening temperature–dew point gap {x:.1f} °C at {station}"
    if name == "o18_wind":
        return f"Evening wind {x:.0f} kt at {station}"
    if name == "o_dpd_trend3h":
        return f"Temperature–dew point gap changed {x:+.1f} °C in 3 h at {station}"
    if name == "o18_vis_km":
        return f"Evening visibility {x:.1f} km at {station}"
    if name == "prev_logvis":
        return f"Last night's lowest visibility {10 ** x:.0f} m at {station}"
    return name


def level(p):
    if p >= LIKELY:
        return "LIKELY"
    if p >= WATCH:
        return "WATCH"
    return "CLEAR"


def score(values, station=""):
    """values: dict feature -> float or None. Returns probability, level and the top reasons."""
    total = _MODEL["intercept"]
    parts = []
    missing = []
    for i, name in enumerate(FEATURES):
        x = values.get(name)
        if x is None or (isinstance(x, float) and math.isnan(x)):
            x = _MODEL["impute_median"][i]
            missing.append(name)
        z = (x - _MODEL["mean"][i]) / _MODEL["scale"][i]
        c = _MODEL["coef_standardised"][i] * z
        total += c
        parts.append({"feature": name, "value": round(x, 3), "contribution": round(c, 3),
                      "text": _label(name, x, station), "imputed": name in missing})
    p = 1.0 / (1.0 + math.exp(-total))
    reasons = sorted((q for q in parts if not q["imputed"]), key=lambda q: -abs(q["contribution"]))[:3]
    return {
        "probability": round(p, 3),
        "level": level(p),
        "reasons": [{"text": r["text"], "effect": "raises risk" if r["contribution"] > 0 else "lowers risk",
                     "contribution": r["contribution"]} for r in reasons],
        "features": parts,
        "missing_inputs": missing,
    }
