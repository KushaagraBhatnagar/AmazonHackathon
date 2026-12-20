# Round 2 experiments: night updates, neighbours, aerosol, more airports, regional target

Run on 18 Dec 2026 in the research sandbox. Same protocol as round 1: logistic regression, leave-one-airport-out,
two-way (train 2024-25, test 2025-26, then the reverse), pooled over 995 airport-nights (201 dense-fog nights)
at VIDP VILK VIAR VIJP VEPT VEBN. Bootstrap = resample test dates (all airports on a date move together), 2000 draws.

## Run (Python 3.11+, `pip install numpy pandas scikit-learn`; always `python3 -I`, data dir as argument)
From `research/experiments/`:
```
curl -s https://mesonet.agron.iastate.edu/geojson/network/IN__ASOS.geojson -o data/iem_meta/IN__ASOS.geojson
python3 -I fetch_iem.py data VIDD,VIGR,VIBY,VICG,VIDN,VILD,VISP,VIPT,VEGK,VEAB,VIKO,VIBK,VIJO,VERB,VIKG,VEKI,VERW 2023
python3 -I round2/fetch_extra.py data aq VIDP,VILK,VIAR,VIJP,VEPT,VEBN,VIAG    # CAMS aerosol, 1 call per airport
python3 -I round2/build_round2.py data          # -> data/nights_r2.csv
python3 -I round2/run_round2.py data 2000       # -> data/results/round2/*, round2/model_*.json
```
`fetch_extra.py data prev <STATIONS>` (Open-Meteo day-ahead for new stations) exists but was **not run**: none of
the extra stations has usable night METARs in 2024-26, so there were no labels to train or test on.
The NOAA ISD mirror (`https://noaa-global-hourly-pds.s3.amazonaws.com/<year>/<USAF><WBAN>.csv`) was checked for
Agra (42260) and Ayodhya (42374); both have no usable night reports (files in `data/isd/`, gitignored).

## Files
- `build_round2.py`: issue-time snapshots at 18:00 / 22:00 (D-1) and 00:00 (D) IST, changes since 18:00, fog
  already seen before the issue time, neighbour features (other IEM stations within 450 km reporting in the last
  1.5 h), CAMS aerosol at 18:00 IST, labels `dense00` (00-10 IST) and `dense01` (01-10 IST). Checks labels and
  18:00 features against round 1 (0 mismatches).
- `run_round2.py`: 10 variants (9 declared before running; the "night trajectory" 00:00 variant was added after
  the first run), paired bootstrap vs the 18:00 R-compact reference on the same target, CSI-optimal threshold
  chosen on training out-of-fold predictions, per-airport, per-winter, regional (VIDP or VILK) decision, JSON export.
- `model_1800.json`, `model_2200.json`, `model_0000.json`: production coefficients, trained on both winters and
  all 6 airports. Scoring: `x = value or impute_median; z = (x-mean)/scale; p = 1/(1+exp(-(intercept + sum(coef*z))))`.
- `data/results/round2/`: `headline.csv` (absolute scores with CIs), `paired_vs_reference.csv`, `per_airport.csv`,
  `per_winter.csv`, `regional.csv`, `predictions.csv`, `run_log.txt`.

## Feature names (all METAR times are IST = UTC + 5:30)
- `oXX_*` with XX = 18, 22, 00: last METAR in (T-1.5 h, T]. `logvis` = log10 of visibility in m (capped 10 km, floor 25 m),
  `dpd` = T-Td (C), `wind` (kt), `br`/`fg`/`hz` = BR / FG / HZ-or-FU present in the weather codes.
- `oXX_dpd_tr` = dpd(T) - dpd(18:00); `oXX_cool` = t(18:00) - t(T); `oXX_minlogvis` = log10 of the lowest visibility
  in (18:00, T].
- `nbXX_*`: neighbours within 450 km: share with vis <= 1000 m, lowest log-vis, lowest T-Td, share with BR or FG.
- `aq_pm25`, `aq_aod`: Open-Meteo air-quality (CAMS) at 18:00 IST D-1.
