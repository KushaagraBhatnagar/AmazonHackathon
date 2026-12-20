# Kohra Desk model files

Three logistic-regression models, one per forecast run. Each file is plain JSON (CONTRACT section 5) and is
scored in AWS Lambda without any ML library.

| File | Version | Issued | Predicts | Features |
|---|---|---|---|---|
| `model_1800.json` | v2-1800 | 18:00 IST on D-1 | dense fog (≤ 200 m) 00:00-10:00 IST on D | 9: day-ahead forecast night means (T, Td, RH, cloud) + 18:00 METAR (T−Td, wind, visibility), 15:00→18:00 T−Td change, last night's lowest visibility |
| `model_2200.json` | v2-2200 | 22:00 IST on D-1 | dense fog 00:00-10:00 IST on D | 17: the 9 above + the 22:00 METAR snapshot and changes since 18:00 |
| `model_0000.json` | v2-0000 | 00:00 IST on D | dense fog 01:00-10:00 IST on D | 25: the 17 above + the 00:00 METAR snapshot and changes since 18:00 |

## Scoring
```
x = value, or impute_median[i] if the value is missing
z = (x - mean[i]) / scale[i]
p = 1 / (1 + exp(-(intercept + sum(coef_standardised[i] * z))))
```
Levels: CLEAR p < 0.28, WATCH p ≥ 0.28, LIKELY p ≥ 0.60. Top reasons: the three largest |coef · z|.
Feature values come from `app/src/kohra/features.py` (the same code built the training table). `feature_labels`
gives English and Hindi labels and units for the screen.

## Inputs
- Forecast: Open-Meteo `best_match` hourly temperature_2m, dew_point_2m, relative_humidity_2m, cloud_cover for
  00:00-09:00 IST of night D, from a run issued the day before (training used `_previous_day1`).
- Observations: METAR visibility, temperature, dew point, wind speed and weather codes for the stretch's station.
No other inputs are needed (no `forecast_requirements` key: Round 3 adopted no new variables).

## Accuracy (`metrics` in each file)
Out-of-sample: pooled two-way leave-one-airport-out on winters 2024-25 and 2025-26 at VIDP, VILK, VIAR, VIJP,
VEPT, VEBN (995 nights, 201 dense-fog nights); 95% CIs from a stationary block bootstrap over dates. Each file also
holds calibration intercept/slope, relative economic value, and the live 2026-27 holdout (nights 15 Nov - 19 Dec
2026, not used in training).

| Run | Watch POD / FAR / CSI | Likely CSI | Brier | Holdout Watch hits / misses / false alarms |
|---|---|---|---|---|
| 18:00 | 0.82 / 0.42 / 0.52 | 0.35 | 0.097 | 10 / 9 / 2 |
| 22:00 | 0.81 / 0.42 / 0.51 | 0.40 | 0.095 | 9 / 10 / 4 |
| 00:00 | 0.82 / 0.37 / 0.56 | 0.54 | 0.079 | 10 / 9 / 1 |

## Provenance
Trained on both winters and all 6 training airports (`n_train`, `n_fog`); the 2026-27 holdout nights were not
added. Round 3 (`research/experiments/round3/`, `docs/ROUND3-RESULTS.md`) tested nine changes and adopted none,
so the coefficients are identical to Round 2 (`research/experiments/round2/model_*.json`); the files were rewritten
by `research/experiments/round3/final_models.py`. Agra (VIAG) was never a training airport: stretches scored from
it are extrapolations.
