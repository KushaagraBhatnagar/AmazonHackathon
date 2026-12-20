# Round 3 experiments: tests from the improvement reports, block bootstrap, live 2026-27 holdout

Run on 19 Dec 2026. Same protocol as rounds 1-2: logistic regression (median impute, standardise, L2), leave-one-
airport-out, two-way (train 2024-25 → test 2025-26 and the reverse), pooled over **995 airport-nights (201
dense-fog nights)** at VIDP VILK VIAR VIJP VEPT VEBN (992 / 200 for the 00:00 target 01-10 IST).

The night table is now built with the production feature code (`app/src/kohra/features.py`), so the Lambda and
training use the same definitions. It reproduces the Round 2 table exactly (995 of 995 rows, 0 mismatches on
every checked feature and both labels; `app/tests/test_features.py` checks a 90-night sample to 1e-6).

## Declared before running

**Variants (12, of which 9 candidates).** References are the current production models.

| Key | Run | Target | Features | Test |
|---|---|---|---|---|
| REF18 | 18:00 | 00-10 | R compact (9) | reference (v2-1800) |
| 18+P | 18:00 | 00-10 | + pressure at 18:00, 3 h pressure change | M2 |
| 18+WD | 18:00 | 00-10 | + wind direction sin/cos at 18:00 | M3 |
| 18+SEAS | 18:00 | 00-10 | + sin/cos(2π·doy/365) | M5 |
| 18+UKMO | 18:00 | 00-10 | + UKMO forecast night minimum visibility | M7 |
| REF22 | 22:00 | 00-10 | R + 22:00 METAR (17) | reference (v2-2200) |
| 22+UKMO | 22:00 | 00-10 | + UKMO visibility | M7 |
| 22+P | 22:00 | 00-10 | + pressure, 3 h change | M2 |
| REF00 | 00:00 | 01-10 | R + 22:00 + 00:00 METAR (25), C = 1 | reference (v2-0000) |
| 00 V7 nestedC | 00:00 | 01-10 | same 25, L2 strength C chosen by time-ordered nested CV | M1 |
| 00 V7 slim | 00:00 | 01-10 | drop the 22:00 mist/fog flags (23) | M1 |
| 00 V7 compact | 00:00 | 01-10 | R + 00:00 snapshot + three 22→00 changes (20) | M1 |

Not testable (logged, not run): **M4** low cloud and **M6** soil moisture 0-1 cm: the Open-Meteo previous-runs
API returns only nulls for `cloud_cover_low_previous_day1` and `soil_moisture_0_to_1cm_previous_day1` (checked in
the downloaded files, all models), so no honest day-ahead training data exists.

**Adoption rule (binding).** A candidate replaces its reference only if
1. the paired **stationary block bootstrap** 95% CI (mean block 5 days, 2000 draws) of ΔCSI at the run's relevant
   level (18:00 → Watch; 22:00 and 00:00 → Likely) **or** of ΔBrier is on the improving side of zero;
2. no significant POD loss (the block CI of ΔPOD at Watch and at Likely is not entirely below zero);
3. it is not worse on the live 2026-27 holdout (training airports with a holdout forecast): ΔBrier ≤ +0.002 and ΔCSI at the relevant
   level ≥ −0.02 (or CSI undefined for both).

## Metrics
Brier, AUC, POD/FAR/CSI at Watch 0.28 and Likely 0.60, calibration intercept (calibration-in-the-large, logit
offset) and slope (logistic regression of the outcome on logit p), Relative Economic Value (Richardson 2000) for
a user with cost/loss ratio 0.28 (acting at Watch) and 0.60 (acting at Likely). CIs: stationary block bootstrap
over dates (all airports on a date move together); the Round 2 i.i.d. date bootstrap is reported alongside.

## Run (Python 3.11+, numpy, pandas, scikit-learn; always `python3 -I`, from `research/experiments/`)
```
python3 -I round3/fetch_round3.py data iem        # METAR with pressure + wind direction, Oct 2024 - Dec 2026
python3 -I round3/fetch_round3.py data prev       # Open-Meteo previous-runs, best_match + ukmo_seamless, 1 call/airport
python3 -I round3/fetch_round3.py data stretch    # stretch midpoints for the replays, 1 call
python3 -I round3/build_round3.py data            # -> data/nights_r3.csv (+ parity check vs nights_r2.csv)
python3 -I round3/run_round3.py data 2000         # -> data/results/round3/*
python3 -I round3/onset_tag.py data               # P2 onset-tag validation
python3 -I round3/final_models.py data            # -> app/models/model_*.json
python3 -I round3/make_replays.py data            # -> app/frontend/data/replays.json
python3 -I round3/make_scorecard.py data          # -> app/frontend/data/scorecard.json
```
Open-Meteo limits a shared IP; the fetcher batches all variables and both models into one request per point,
caches every response and backs off on HTTP 429.

## Files
- `rawdata.py`: readers that turn cached IEM / Open-Meteo files into the CONTRACT input shapes.
- `build_round3.py`, `run_round3.py`, `evalkit.py` (metrics, calibration, REV, both bootstraps), `onset_tag.py`,
  `final_models.py`, `labels.py` (English/Hindi feature labels), `scoring.py`, `make_replays.py`,
  `make_scorecard.py`, `export_v2.py` (first copy of the Round 2 models into `app/models/`).
- Results: `data/results/round3/` (`headline.csv`, `paired_vs_reference.csv`, `holdout_2026_27.csv`,
  `decisions.csv`, `onset_tag.json`, predictions, `run_log.txt`). Write-up: `docs/ROUND3-RESULTS.md`.
