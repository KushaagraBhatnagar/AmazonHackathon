# Kohra Desk forecast experiments (rebuilt baseline + ablation)

Everything here was run in the research sandbox on 18 Dec 2026. No team code or data was available, so the
baseline is a rebuild that mirrors the brief (logistic regression on Open-Meteo day-ahead T, Td, RH, wind, cloud;
truth = IEM METAR visibility <= 200 m, 00-10 IST; train winter 2024-25, test 2025-26, leave-one-airport-out).

## Run (Python 3.11+, `pip install numpy pandas scikit-learn`)
Always run with `python3 -I` and pass the data directory as an argument (data stays out of the code directory).

```
python3 -I fetch_iem.py        data                 # IEM METAR, one request per station (VIDP VILK VIAR VIJP VEPT VEBN/VIBN VIAG), 2012-2026
python3 -I fetch_openmeteo.py  data prev            # Previous Runs API, *_previous_day1, best_match + ecmwf_ifs025 + gfs_seamless, 1 request/airport
python3 -I fetch_openmeteo.py  data hist            # Historical Forecast API (optional; all airports except VILK after retries)
python3 -I build_dataset.py    data                 # -> data/nights.csv (one row per airport-night)
python3 -I run_experiments.py  data 2000            # ablation, bootstrap CIs, tuned thresholds -> data/results/
python3 -I extra_checks.py     data 2000            # two-way test, replay nights, Agra check, model JSON export
python3 -I summarize.py        data 2000            # per-airport, reliability, absolute CIs -> data/results/summary.json
```
Fetch scripts cache every response and never re-download. Open-Meteo's shared-IP daily limit (HTTP 429) was hit
repeatedly. After backoff and retries, the Historical-Forecast files arrived for every airport except VILK, but the
VIAG Previous-Runs file never did.
`python3 -I more_winters.py data 2000` tests training on 2022-23 + 2023-24 historical-forecast inputs plus 2024-25.

## Files
- `build_dataset.py`: label, evening (18:00 IST) METAR features, last-night persistence, forecast night features. Leakage rules are in its docstring.
- `run_experiments.py`: all feature/model variants (`EXPS`), LOAO / temporal protocols, Platt/isotonic calibration on training out-of-fold, HistGradientBoosting check, paired date-block bootstrap.
- `extra_checks.py`: reverse-direction and pooled two-way test, METAR-only multi-winter test, Delhi replay nights, Agra vs Delhi co-occurrence, hist-vs-prev comparison, export of `model_recommended.json`.
- `model_recommended.json`: logistic regression (median impute -> standardise -> coefficients) trained on both winters, all 6 airports.
- `data/results/`: `ablation.csv`, `bootstrap_vs_baseline.csv`, `tuned_thresholds.csv`, `twoway_pooled.csv`, `summary.json`, prediction files.

## Definitions
- Night D = 00:00-10:00 IST on date D; season 15 Nov - 15 Feb; kept if >= 8 METAR visibility reports in the window.
- Dense fog = min visibility <= 202 m (IEM gives statute miles; Indian 200 m reports appear as 0.12 mi).
- Evening features use the last METAR in (16:30, 18:00] IST on D-1 and (13:30, 15:00] IST for the 3-h trend. IEM is UTC; IST = UTC+5:30.
- Forecast features = Open-Meteo `*_previous_day1` (previous day's run), local time (timezone=Asia/Kolkata).
- Watch = p >= 0.28, Likely = p >= 0.60 unless "tuned" (chosen on training out-of-fold predictions only).
