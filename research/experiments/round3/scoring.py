"""Scoring of a model JSON exactly as CONTRACT section 5 describes (research copy, standard library), plus the
display helpers used by the replay and scorecard generators."""
import json
import math
import pathlib

MODELS = pathlib.Path(__file__).resolve().parents[3] / "app" / "models"
LEVELS = [(0.60, "LIKELY"), (0.28, "WATCH")]


def load_models():
    return {r: json.loads((MODELS / f"model_{r}.json").read_text(encoding="utf-8")) for r in ("1800", "2200", "0000")}


def score(model, feats):
    terms = []
    for i, f in enumerate(model["features"]):
        v = feats.get(f)
        x = model["impute_median"][i] if v is None else v
        z = (x - model["mean"][i]) / model["scale"][i]
        terms.append((f, v, model["coef_standardised"][i] * z))
    eta = model["intercept"] + sum(t[2] for t in terms)
    p = 1 / (1 + math.exp(-eta))
    top = sorted(terms, key=lambda t: -abs(t[2]))[:3]
    reasons = []
    for f, v, c in top:
        lab = model["feature_labels"][f]
        unit, val = lab["unit"], v
        if v is not None and unit == "log10 m":
            unit, val = "m", round(10 ** v)
        elif v is not None:
            val = round(v, 2)
        reasons.append({"feature": f, "label": lab["en"], "label_hi": lab["hi"], "value": val, "unit": unit,
                        "imputed": v is None, "direction": "raises" if c > 0 else "lowers",
                        "contribution": round(c, 2)})
    return p, reasons


def level(p):
    for t, name in LEVELS:
        if p >= t:
            return name
    return "CLEAR"


def stop_distance(v_kmh, f):
    v = v_kmh / 3.6
    return v * 2.5 + v * v / (2 * 9.81 * f)


def safe_speed(vis_m, f, cap):
    """Highest multiple of 5 km/h whose stopping distance (2.5 s reaction, friction f) fits in vis_m, capped."""
    v = 0
    while v + 5 <= cap and stop_distance(v + 5, f) <= vis_m:
        v += 5
    return v
