"""Load the logistic models and score them (CONTRACT sections 5 and 6).

Models are read from the data bucket (``models/model_<run>.json``) so they can be replaced or rolled back with
S3 versioning without a redeploy; the copies bundled with the code are the fallback.
"""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger(__name__)

_HERE = Path(__file__).resolve().parent
# Bundled copies: next to the package in the Lambda artefact, or app/models in the source tree.
BUNDLED_DIRS = (_HERE / "bundled_models", _HERE.parents[1] / "models")
_cache: dict[str, dict[str, Any]] = {}


def model_key(run: str) -> str:
    return f"models/model_{run}.json"


def _load_bundled(run: str) -> dict[str, Any]:
    for folder in BUNDLED_DIRS:
        path = folder / f"model_{run}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"no model file for run {run}")


def load_model(run: str, s3: Any = None, bucket: str | None = None) -> dict[str, Any]:
    """Model for a run: S3 first, bundled copy second; cached for the life of the container."""
    if run in _cache:
        return _cache[run]
    model = None
    if s3 is not None and bucket:
        try:
            body = s3.get_object(Bucket=bucket, Key=model_key(run))["Body"].read()
            model = json.loads(body)
        except Exception as exc:  # missing object or access problem: use the bundled copy
            log.warning("model %s not loaded from S3 (%s); using bundled copy", run, exc)
    model = model or _load_bundled(run)
    _cache[run] = model
    return model


def clear_cache() -> None:
    _cache.clear()


def _display(feature: str, x: float, labels: dict[str, Any]) -> tuple[float, str]:
    """Human value for a reason: log10 visibility is shown in metres."""
    if "logvis" in feature:
        return float(round(10 ** x)), "m"
    return round(x, 2), labels.get("unit", "")


def score(model: dict[str, Any], features: dict[str, Any], n_reasons: int = 3) -> dict[str, Any]:
    """Probability of dense fog, the imputed inputs and the top reasons.

    ``x = value or impute_median; z = (x - mean)/scale; p = 1/(1 + exp(-(intercept + sum(coef*z))))``.
    """
    names = model["features"]
    contributions = []
    missing = []
    total = float(model["intercept"])
    for i, name in enumerate(names):
        value = features.get(name)
        if value is None:
            missing.append(name)
            value = model["impute_median"][i]
        z = (float(value) - model["mean"][i]) / model["scale"][i]
        c = model["coef_standardised"][i] * z
        total += c
        contributions.append((name, float(value), c))
    p = 1.0 / (1.0 + math.exp(-total))

    labels = model.get("feature_labels", {})
    reasons = []
    for name, value, c in sorted(contributions, key=lambda t: abs(t[2]), reverse=True)[:n_reasons]:
        lab = labels.get(name, {})
        shown, unit = _display(name, value, lab)
        reasons.append({
            "feature": name,
            "label": lab.get("en", name),
            "label_hi": lab.get("hi", lab.get("en", name)),
            "value": shown,
            "unit": unit,
            "direction": "raises" if c > 0 else "lowers",
            "contribution": round(c, 3),
            "imputed": name in missing,
        })
    return {"p": p, "top_reasons": reasons, "imputed": missing, "model_version": model.get("version", "")}


def level_for(p: float, earlier_levels: list[str], thresholds: dict[str, float] | None = None) -> str:
    """CLEAR / WATCH / LIKELY, or DEESCALATED when an earlier run that night was WATCH or LIKELY."""
    th = thresholds or {}
    if p >= th.get("likely", config.LIKELY_P):
        return "LIKELY"
    if p >= th.get("watch", config.WATCH_P):
        return "WATCH"
    if any(level in ("WATCH", "LIKELY") for level in earlier_levels):
        return "DEESCALATED"
    return "CLEAR"


def onset_tag(run: str, level: str, dense_before_issue: bool, enabled: bool) -> str | None:
    """Early/late onset tag on the 00:00 run only, and only when the flag is on (validated by the ML track)."""
    if not enabled or run != "0000":
        return None
    if dense_before_issue:
        return "EARLY_ONSET"
    if level in ("WATCH", "LIKELY"):
        return "LATE_ONSET_RISK"
    return None
