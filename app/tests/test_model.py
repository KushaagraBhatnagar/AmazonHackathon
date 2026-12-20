"""Model scoring parity with the formula, reasons, levels and the onset tag (CONTRACT sections 5-6)."""
import json
import math

import pytest

from kohra import model

TOY = {
    "version": "toy", "features": ["a", "o00_logvis", "c"],
    "feature_labels": {"a": {"en": "Humidity", "hi": "नमी", "unit": "%"},
                       "o00_logvis": {"en": "Visibility at midnight", "hi": "आधी रात दृश्यता", "unit": "m"}},
    "impute_median": [1.0, 3.0, 0.0], "mean": [0.5, 3.2, 1.0], "scale": [2.0, 0.5, 4.0],
    "coef_standardised": [1.5, -2.0, 0.1], "intercept": -1.0, "thresholds": {"watch": 0.28, "likely": 0.6},
}


def manual(values):
    total = TOY["intercept"]
    for i, v in enumerate(values):
        x = TOY["impute_median"][i] if v is None else v
        total += TOY["coef_standardised"][i] * (x - TOY["mean"][i]) / TOY["scale"][i]
    return 1 / (1 + math.exp(-total))


@pytest.mark.parametrize("values", [(2.0, 2.9, 3.0), (None, None, None), (0.0, 4.0, -2.0)])
def test_score_matches_formula(values):
    out = model.score(TOY, dict(zip(TOY["features"], values)))
    assert out["p"] == pytest.approx(manual(values), rel=1e-12)
    assert out["imputed"] == [f for f, v in zip(TOY["features"], values) if v is None]


def test_reasons_sorted_and_labelled():
    out = model.score(TOY, {"a": 2.0, "o00_logvis": 2.9031, "c": 3.0})
    reasons = out["top_reasons"]
    assert [r["feature"] for r in reasons] == ["o00_logvis", "a", "c"]
    vis = reasons[0]
    assert vis["label"] == "Visibility at midnight" and vis["label_hi"] == "आधी रात दृश्यता"
    assert vis["value"] == 800 and vis["unit"] == "m" and vis["direction"] == "raises"
    assert reasons[1]["direction"] == "raises" and reasons[1]["unit"] == "%"
    assert reasons[2]["label"] == "c"   # no label: falls back to the feature name


@pytest.mark.parametrize("p, earlier, level", [
    (0.1, [], "CLEAR"), (0.28, [], "WATCH"), (0.59, [], "WATCH"), (0.6, [], "LIKELY"),
    (0.1, ["WATCH"], "DEESCALATED"), (0.1, ["LIKELY", "DEESCALATED"], "DEESCALATED"),
    (0.1, ["CLEAR"], "CLEAR"), (0.7, ["WATCH"], "LIKELY"),
])
def test_levels(p, earlier, level):
    assert model.level_for(p, earlier) == level


def test_onset_tag():
    assert model.onset_tag("0000", "LIKELY", True, enabled=True) == "EARLY_ONSET"
    assert model.onset_tag("0000", "WATCH", False, enabled=True) == "LATE_ONSET_RISK"
    assert model.onset_tag("0000", "CLEAR", False, enabled=True) is None
    assert model.onset_tag("2200", "LIKELY", True, enabled=True) is None
    assert model.onset_tag("0000", "LIKELY", True, enabled=False) is None


@pytest.mark.parametrize("run", ["1800", "2200", "0000"])
def test_bundled_models_score(run):
    m = model.load_model(run)
    assert len(m["features"]) == len(m["mean"]) == len(m["scale"]) == len(m["coef_standardised"])
    out = model.score(m, {})
    assert 0 < out["p"] < 1 and len(out["top_reasons"]) == 3


def test_model_loaded_from_s3_first(aws_env):
    aws_env["s3"].put_object(Bucket="kohra-data-test", Key="models/model_1800.json",
                             Body=json.dumps({**TOY, "version": "from-s3"}).encode())
    assert model.load_model("1800", aws_env["s3"], "kohra-data-test")["version"] == "from-s3"


def test_model_falls_back_to_bundled(aws_env):
    m = model.load_model("2200", aws_env["s3"], "kohra-data-test")
    assert "o22_dpd" in m["features"]
