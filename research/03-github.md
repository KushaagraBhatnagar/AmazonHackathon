# 03 — GitHub repos for improving the Kohra Desk fog forecast

GitHub-repos agent. Date: Fri 18 Dec 2026.
Scope: public GitHub repositories that can raise POD, cut FAR, improve calibration (or help the product) for the
day-ahead dense-fog forecast (visibility <= 200 m, 00:00-10:00 IST) described in `00-context.md`.

## How this was done

- ~40 `search/repositories` queries and ~12 `search/code` queries (fog prediction, visibility XGBoost/LSTM, METAR
  visibility, fog nowcasting, radiation fog, Delhi fog, INSAT/Himawari/GOES fog, open-meteo, IEM ASOS, python-metar,
  xskillscore, properscoring, pysteps, climetlab, FogLink, kohra, yamuna expressway, road weather, variable speed
  limit, fog highway warning, `"fog stability index"`, `brier_score_loss fog`, `IsotonicRegression fog`,
  `VIDP fog visibility`, `VIDP mesonet asos`, ...).
- 24 repos shallow-cloned to the scratchpad and **read, not run**. Code was read for the top 5 (plus parts of 6 more).
- Star counts and dates come from the GitHub search API on 18 Dec 2026 (`pushed_at` = last push). The `repos/` REST
  endpoint was blocked in this sandbox, so metadata came from `search/repositories` with `repo:` qualifiers.
- The sandbox network blocks IEM, Open-Meteo and NCEI, so I could not re-download data. Statements about data
  coverage are taken from the repos themselves and labelled as such.
- Licence rule: **MIT, Apache-2.0, BSD and CC0 code can be copied with attribution. With no licence, or "licence
  pending", take ideas only and copy no code.** GPL (fogpy) must not be pasted into our codebase.

**The main finding: at least 6 other Winter Hacks 2026 teams are building nearly the same thing** (Delhi/North India
fog + METAR from IEM + Open-Meteo + AWS Lambda). Two of them, `UserAkku/fogline` and `lakshuki63/kohra-alert`, are
MIT-licensed, well built and directly reusable. They are also our closest competition (section 5).

---

## 1. Master table of relevant repos

★ = stars on 18 Dec 2026. "Reuse" = what we can realistically take in 2 days.

### 1a. Fog / visibility forecasting (models and features)

| # | Repo | ★ | Last push | Lang | Licence | What it does / model / features | Reported metrics (theirs) | Reuse in 2 days |
|---|---|---|---|---|---|---|---|---|
| 1 | [UserAkku/fogline](https://github.com/UserAkku/fogline) | 0 | 2026-12-18 | Python | MIT | Winter Hacks 2026. Next-morning (04-10 IST) fog probability at VIDP, issued in the evening. **L2 logistic regression (IRLS) + Platt scaling on out-of-fold logits**, 15 features from **observed METAR 14:00-18:00** (spread, spread trend, calm fraction, cloud, evening vis, mist/haze flag, night length, prev morning vis, day of Dec). Exported as JSON, stdlib-only Lambda. Also a "7-morning outlook" that runs the same weights on Open-Meteo. | Test Dec 2025 (31 mornings, base rate 61%): Brier 0.125, BSS +0.49, AUC 0.934. All 7 mornings < 200 m flagged. **Strongest coefficient: evening visibility (-1.56), then mist/haze present (+1.02)**. Live Dec 2026: Brier 0.249, AUC 0.743 ("running hot"). | `core/model.py` (IRLS + Platt + JSON + per-feature contributions), `core/metrics.py` (Brier, BSS, AUC, reliability, threshold), `core/solar.py` (night length), `core/dataset.py` (evening METAR feature builder). |
| 2 | [lakshuki63/kohra-alert](https://github.com/lakshuki63/kohra-alert) | 0 | 2026-12-18 | Python | MIT | Winter Hacks 2026 ("Yamuna Expressway, NH44, NH48"). Hourly fog risk on a route. **Two XGBoost classifiers (<200 m and <1 km)** on 20 Open-Meteo-style features. **Labels: METAR at 19 North-Indian airports, winters 2010-11 to 2025-26 (IEM). Features: ERA5 via Open-Meteo archive** (so they had 16 winters). Isotonic calibration on the validation winter, F2 alert threshold, Optuna. Trees exported to JSON and scored by a ~60-line pure-Python scorer in Lambda. | Test winter 2025-26 (on ERA5 inputs): dense-fog PR-AUC 0.474 (chance 0.056), recall 91%, precision 31%, Brier 0.036. All 16 held-out winters: mean PR-AUC 0.382. **On real day-ahead forecasts (17 Nov-16 Dec 2026): only 30% of dense-fog hours caught, 24% precision.** | `src/kohra/features.py` (20 features, stdlib), `src/kohra/stations.py` (19 airports incl. **VIAG Agra, VIGR Gwalior**, `VEBN`<-`VIBN` alias), `src/kohra/metar.py` (IEM fetch + hourly-min vis), `src/kohra/openmeteo.py` (forecast / previous-runs / archive clients), `ml/train.py` (isotonic, F2 threshold, reliability, XGBoost->JSON export), `src/kohra/model.py` (pure-Python tree scorer). |
| 3 | [AtaSakik/esenboga-fog-nowcasting](https://github.com/AtaSakik/esenboga-fog-nowcasting) | 0 | 2026-12-18 | Python | MIT (LICENSE file; GitHub shows NOASSERTION) | Term project (Ankara Univ.). 21.8 yr of METAR at LTAC. 13 techniques (LR, analog kNN, RF, XGB, LightGBM, CatBoost, **EBM**, MLP, GRU/LSTM/TCN/Transformer, greedy ensemble) for fog 1/3/6 h ahead. SHAP. | Fog CSI 0.729/0.472/0.341 at 1/3/6 h vs persistence 0.652/0.321/0.129; BSS 0.742/0.463/0.317. Live 2026-27: model beats persistence from 2 h on. | **`src/esenboga/metrics.py`** (POD/FAR/CSI/ETS/HSS/PSS/SEDI/bias, Brier + Murphy decomposition, relative economic value, CSI-optimal threshold, **day-block bootstrap**). `features.py` (≈70 METAR features incl. h_since_fog, fog_frac_24h, T_minus_max12h, solar geometry). |
| 4 | [roznet/flyfun-weather](https://github.com/roznet/flyfun-weather) | 8 | 2026-12-17 | Python | MIT | Aviation weather briefing. `analysis/visibility/methods.py` holds visibility parametrisations and fog rules for NWP output. | n/a | **Petterssen Fog Stability Index** `FSI = 2(T2m-T850) + 2(T2m-Td2m) + wind850[kt]`, FSI < 31 means fog likely. **Radiation-fog rule**: night, T-Td <= 1 C, wind < 6 kt, low cloud <= 30%. Gultepe-2006 LWC->vis, RH->vis curves (DWD cubic, haze exp). `fog_tier()` LIKELY/POSSIBLE/NONE logic. |
| 5 | [Yoshiki443/fog_fcst](https://github.com/Yoshiki443/fog_fcst) | 1 | 2023-02-16 | Jupyter | MIT | Narita airport fog with JMA MSM NWP + METAR (RF, DNN, LSTM, elastic net, **under-sampling + bagging**). | Slides only (not in repo). | NWP-derived features: **low-level stability** `LL_STBL1 = dT/dz(1000->975 hPa)`, `LL_STBL2 (975->950)`, **low-level wind shear** `LL_VWS1/2`, `WARMER_RA` (stability x rain, for frontal fog), RH at 1000/975/950/850, 1-h tendencies. Threat-score-optimal cut-off function. |
| 6 | [eapeker/turkey-fog](https://github.com/eapeker/turkey-fog) | 0 | 2026-11-28 | Python | MIT | Night fog at Turkish airports from SEVIRI (incl. **BTD 10.8-3.9 µm**) + ERA5-Land, METAR labels. | Ankara 2023-24: CSI weather-only 0.53, satellite-only 0.42, **satellite+weather 0.75 (POD 0.92, FAR 0.19)**; BTD threshold alone 0.27. "ERA5 says when fog is possible, the satellite says whether it is there." | Evidence that a satellite layer cuts FAR (useful for the *live* product). ERA5 features incl. `t2m_minus_skin` (surface inversion proxy). |
| 7 | [ivyxdeng9394-rgb/fogchaser](https://github.com/ivyxdeng9394-rgb/fogchaser) | 0 | 2026-10-20 | Python | MIT | DC-area fog. XGBoost on ASOS + **HRRR** (dew-point spread, **boundary-layer height, cloud base**, wind, RH), Platt calibration, F2 threshold 0.17, IDW + terrain offset (valley depth, rivers, urban heat island) for a map. | AUC-PR 0.357 (rate 5.4%). ASOS-only 0.174, NBM binary 0.170, rule 0.071. **Adding NWP boundary-layer and cloud-base fields doubled PR-AUC.** | Idea: add `boundary_layer_height` and low cloud from NWP. Terrain/river offset idea for per-stretch adjustment (Yamuna floodplain). |
| 8 | [AleksanderWrobel/fog-prediction-balice](https://github.com/AleksanderWrobel/fog-prediction-balice) | 0 | 2026-12-14 | Jupyter | none | Kraków airport 1-5 h fog, gradient-boosted trees, SYNOP + **PM10**. | (in notebooks) | Ideas only: a detailed feature catalogue (saturation duration, clear-calm hours since sunset, "fog yesterday at the target hour", hours since rain, PM10 as a stagnation/CCN proxy: mean PM10 111 µg/m³ with fog vs 64 without). |
| 9 | [Piyush-T31/WRF_Projects_Fog_forecasting_ML](https://github.com/Piyush-T31/WRF_Projects_Fog_forecasting_ML) | 0 | 2026-03-13 | Python | none | ML post-processing of WRF for 24-h fog. **Trained on 12 yr ERA5, tested on real WRF forecasts.** ExtraTrees best. | F1 +13% / +18% over the WRF liquid-water fog diagnostic. RH and its 1-h lag dominate. | Idea: "train on reanalysis, apply to forecasts" works if recalibrated. ExtraTrees as a robust small-data option. |
| 10 | [conrad-blucher-institute/FogNet](https://github.com/conrad-blucher-institute/FogNet) | 19 | 2024-07-17 | Jupyter | CC0-1.0 | 3D CNN on NAM grids + SST for coastal fog (Kamangir et al. 2021). | In paper. | Too heavy for 2 days. Cite as related work. Their tip: pick the threshold that maximises a skill score, not 0.5. |
| 11 | [Bon99yun/Visibility_Nowcasting](https://github.com/Bon99yun/Visibility_Nowcasting) | 1 | 2026-05-22 | Python | none | Korea visibility from ASOS + air quality; SMOTENC/CTGAN oversampling, LGBM/XGB/FT-Transformer, SHAP (Theor. Appl. Climatol. 2026). | In paper. | Idea: air-pollution features plus imbalance handling. Oversampling is not worth it for us (calibration suffers). |
| 12 | [Anmols243/whiteout](https://github.com/Anmols243/whiteout) | 1 | 2026-12-18 | Python | none ("pending") | Winter Hacks 2026. VIDP vis < 500 m exactly +2 h. Paired evaluation vs calibrated persistence. | BSS 35% vs persistence (95% CI 19-46%). | Ideas only: paired-bootstrap evaluation against persistence and an "abstain" policy when history is missing. |
| 13 | [mangod12/fogline](https://github.com/mangod12/fogline) | 0 | 2026-12-17 | Python | none | Winter Hacks 2026. Delhi->Agra departure planner: route via OSRM sampled every 15 km, Open-Meteo hourly visibility per point, km of route < 200 m per departure time. | n/a | Ideas only: route sampling and the "km under 200 m" metric (close to our per-stretch view). |
| 14 | [pflashgary/fog-forecast](https://github.com/pflashgary/fog-forecast) | 1 | 2022-02-20 | Python | none | Proposal: refine **climatological fog frequency** with the more predictable synoptic NWP signals (MSLP pattern) at 24-120 h. | n/a | Idea: a climatology prior (airport x week-of-season) as a feature/offset. |
| 15 | [yinlb3/visibility-forecast](https://github.com/yinlb3/visibility-forecast) | 2 | 2026-12-15 | Python | MIT | Eastern-China visibility forecast correction (PDF matching), graded verification at < 50/200/500/1000/2000 m (TS/ETS/HSS/TSS). | n/a | Graded verification by visibility band; PDF-matching bias correction of NWP visibility. |
| 16 | [Mayank-art-coder/Aviation-Weather-Forecast-IMD](https://github.com/Mayank-art-coder/Aviation-Weather-Forecast-IMD) | 1 | 2026-12-01 | HTML/Py | none | Mumbai VABB, METAR-only, 6-h forecasts (XGBoost/LSTM/TFT) + RF fog classifier with CalibratedClassifierCV, multi-threshold scan. IMD MWO problem statement. | n/a | Low value for us (Mumbai, nowcast). |
| 17 | [athul551/FogSphere](https://github.com/athul551/FogSphere) | 0 | 2026-12-15 | Python | none | Multi-horizon fog from **NOAA GHCNh** hourly station data, calibrated candidates, bootstrap CIs, OOD withholding. | n/a | Idea: GHCNh/ISD as an extra source of station visibility (may include non-airport IMD synoptic stations; **not verified for Agra/Mathura**). |
| 18 | [mateuszkozlowski/krakow-airport](https://github.com/mateuszkozlowski/krakow-airport) | 0 | 2026-12-17 | TS/Py | none | Kraków airport app; `scripts/train-fog.py` is a research LR/HGB vs persistence Brier gate. | n/a | Ideas only: the "must beat persistence Brier before deploy" gate. |

### 1b. Satellite fog detection

| # | Repo | ★ | Last push | Lang | Licence | What | Reuse |
|---|---|---|---|---|---|---|---|
| 19 | [pytroll/fogpy](https://github.com/pytroll/fogpy) | 22 | 2021-06-25 | Python | **GPL-3.0** | SEVIRI fog/low-stratus. `NightFogLowStratusAlgorithm` (Cermak & Bendix 2007): **BTD = BT10.8 - BT3.9**, thresholds set per satellite-zenith band from the scene histogram, fog confidence range 2 K. Day: cloud, snow, ice, cirrus and water-cloud filters (e.g. ice if BT12.0-BT8.7 < 2.5 K or BT10.8 < 250 K). | Algorithm description only (GPL). Needs a satellite pipeline, so not a 2-day item. |
| 20 | [karan-1700/Fog-Detection-ISRO](https://github.com/karan-1700/Fog-Detection-ISRO) | 3 | 2024-01-05 | Python | MIT | **INSAT-3DR daytime fog over India** (SAC-ISRO internship): dynamic TIR1 temperature threshold (default 270 K) from the histogram, dynamic VIS reflectance threshold, 3x3 TIR std-dev < 2 K homogeneity test. Validated against the operational product, Jan 2021. | Daytime only. Useful for a "fog still present at 08-10 IST?" check. |
| 21 | [anoop9453/insatH5Fog](https://github.com/anoop9453/insatH5Fog) | 0 | 2026-07-29 | Python | none | Reader for **INSAT-3DS L2C FOG HDF5** (`3SIMG_*_L2C_FOG_*.h5`): `FOG` mask plus `FOG_INTENSITY` flags 1-4 = SHALLOW/MODERATE/DENSE/VERY_DENSE, Mercator projection attributes. | Ideas only. Documents the official ISRO/MOSDAC fog product layout. Good for the live product or verification of fog extent over the expressway (needs a MOSDAC account). |
| 22 | [Bruceranyz/...Himawari-8...](https://github.com/Bruceranyz/Develop-ground-fog-detection-algorithm-for-Himawari-8-satellite_over_central_and_eastern_China) | 2 | 2022-08-19 | Python | none | Himawari-8 ground-fog filters (cloud, ice, snow). README sections empty. | Low value. |

### 1c. Highway / product-side

| # | Repo | ★ | Last push | Lang | Licence | What | Reuse |
|---|---|---|---|---|---|---|---|
| 23 | [beastb728/FogLink](https://github.com/beastb728/FogLink) | 0 | 2026-11-11 | Kotlin/Go/JS | MIT | **FogLink (brief ref [14])**: phone-based collision warning. A hard brake or stop broadcasts a Hindi/English spoken warning to phones up to 2 km behind on the same carriageway. Relay in Go, Android app, simulator. | Complementary, not a forecast. Cite as the "last-metre" layer; our forecast decides *when* to arm it. |
| 24 | [usdot-jpo-codehub/Pikalert-Vehicle-Data-Translator-](https://github.com/usdot-jpo-codehub/Pikalert-Vehicle-Data-Translator-) | 1 | 2019-10-10 | JS/C++ | Apache-2.0 | US DOT/NCAR road-weather system (MDSS/EMDSS, connected-vehicle data). | Not inspected in depth. Cite as the reference road-weather architecture. |
| — | Other Winter Hacks 2026 fog projects | 0-1 | Dec 2026 | various | mixed | `Virtuoso-8051/Kohra-Kavach` (phone "invisible brake lights"), `Vaaibhavarora25/kohra-lease` (radiation-fog "dead-man switch"), `Vaaibhavarora25/foggate` (CAT-III airport fog), `Shivamv2209/FogGaurd`, `Yashveer-dev/kohra` (rail junctions), `karthikSuthari/KohraGuard`, `sheikhayaan/KohraConnect`. Older: `Vishwanath-aiml/FogGuard` (MIT), `Ayushkaushik442/Smart-Highway-Safety-System`. | Competitive landscape only (not read in depth). |

No repository was found for "variable speed limit fog" (0 search hits). `kunjanbansal/Adaptive-Variable-speed-limit-System`
(0 ★, C++) turned up under "speed limit visibility" but was not inspected.

### 1d. Libraries and tooling

| Repo | ★ | Last push | Licence | Use for us |
|---|---|---|---|---|
| [akrherz/iem](https://github.com/akrherz/iem) | 197 | 2026-12-17 | MIT | `scripts/asos/iem_scraper_example.py`: canonical IEM ASOS downloader with exponential back-off. India network = `IN__ASOS`. kohra-alert's `metar.py` shows the exact params: `data=vsby, report_type=3&4, format=onlycomma, tz=UTC`. |
| [python-metar/python-metar](https://github.com/python-metar/python-metar) | 310 | 2026-12-09 | NOASSERTION (BSD-style) | Parse raw METAR text for `BR`/`HZ`/`FG`/`MIFG`/`BCFG`/`VV` (vis is in IEM's `vsby` already, but the wx codes matter). |
| [mivek/python-metar-taf-parser](https://github.com/mivek/python-metar-taf-parser) | 68 | 2026-12-15 | MIT | METAR + **TAF** parser. TAF TEMPO/PROB fog groups make a strong extra baseline (Esenboga found TAF and ML complementary). |
| [avwx-rest/avwx-engine](https://github.com/avwx-rest/avwx-engine) | 126 | 2026-11-29 | MIT | Alternative METAR/TAF parser with station data. |
| [Unidata/MetPy](https://github.com/Unidata/MetPy) | 1464 | 2026-12-14 | BSD-3 | `dewpoint_from_relative_humidity`, `potential_temperature`, METAR parsing (`metpy.io.parse_metar_to_dataframe`). Heavy for Lambda; use it only at training time. |
| [open-meteo/python-requests](https://github.com/open-meteo/python-requests) | 56 | 2026-12-15 | MIT | Official client (`openmeteo-requests`). [m0rp43us/openmeteopy](https://github.com/m0rp43us/openmeteopy) (171 ★, MIT) is an alternative. |
| [open-meteo/open-meteo-website](https://github.com/open-meteo/open-meteo-website) (docs source) | — | — | — | From the docs: **Previous Runs API: most models archived from Jan 2024** (GFS T2m from Mar 2021, JMA from 2018), with `_previous_day1..7`. **Historical Forecast API: from ~2022**, and it lists `cloud_cover_low`, `visibility`, `boundary_layer_height`, `soil_temperature_0cm`, `cape`, `lifted_index`. kohra-alert notes that day-ahead archives lack low cloud. **Check which pressure-level variables (T850/T925) are in Previous Runs before relying on them.** |
| [xarray-contrib/xskillscore](https://github.com/xarray-contrib/xskillscore) | 250 | 2026-12-11 | Apache-2.0 | Brier, threshold Brier, reliability, ROC, contingency (`Contingency` class: POD/FAR/CSI/ETS/HSS). Needs xarray, overkill; esenboga `metrics.py` is enough. |
| [properscoring/properscoring](https://github.com/properscoring/properscoring) | 189 | 2023-03-09 | Apache-2.0 | `brier_score`, `crps_ensemble` (CRPS if we ever forecast visibility as a distribution). Installed and cross-checked in the test. |
| [scikit-learn-contrib/imbalanced-learn](https://github.com/scikit-learn-contrib/imbalanced-learn) | 7147 | 2026-06-29 | MIT | `BalancedBaggingClassifier` (Narita repo). Not recommended at 27% base rate; class weights plus calibration are enough. |
| [interpretml/interpret](https://github.com/interpretml/interpret) | 7010 | 2026-12-14 | MIT | **EBM (glass-box GAM)**: competitive with boosting in Esenboga at 1 h. Explainable shape functions per feature, which suits a "must be explainable" rule. |
| [shap/shap](https://github.com/shap/shap) | 25934 | 2026-12-13 | MIT | Explanations for tree models (for LR, coefficient x z-score is enough, as fogline does). |
| [pytroll/satpy](https://github.com/pytroll/satpy) | 1224 | 2026-12-18 | Apache-2.0 | Reader for geostationary data (no INSAT reader in core; INSAT needs h5py). |
| [pySTEPS/pysteps](https://github.com/pySTEPS/pysteps) | 595 | 2026-12-08 | BSD-3 | Precipitation radar nowcasting, **not relevant** to fog. Skip. |
| ecmwf climetlab | — | — | — | Search found only course plugins. Nothing useful for us. Skip. |

---

## 2. Deep dives (top 5): concrete features, thresholds and code to copy

### 2.1 UserAkku/fogline (MIT): evening *observed* METAR is the biggest lever

Setting: issue at 16:00-18:00 IST (`ISSUE_HOUR = 18` in code; README says 16:00), target = min prevailing
visibility 04:00-10:00 IST. This is almost exactly our 6 pm Evening plan.

Feature list (`core/dataset.py`), all computed from **METAR observed 14:00 to the issue hour**:

```
spread_eve        T - Td at issue (C)                 spread_min_eve   min spread 14-18 h
spread_trend      spread(18h) - spread(14h)           temp_eve, dewp_eve
wind_eve (kt)     wind_max_eve                         calm_frac        share of obs with wind <= 3 kt
cloud_oktas_eve   max cloud of evening                 cloud_base_eve   lowest base, ft, capped 12000
vis_eve_km        prevailing vis at issue              impaired_eve     FG/BR/HZ reported at issue
night_hours       24 - daylength(lat 28.56)            prev_morning_km  yesterday 04-10 min vis
dec_day           day of December
```

Standardised coefficients (fog < 1 km): **vis_eve_km -1.56, impaired_eve +1.02**, calm_frac +0.66,
night_hours +0.60, cloud_base_eve +0.47, dewp_eve +0.44, spread_trend +0.41, spread_eve -0.33.
Ablation: persistence alone AUC 0.862. The physics block AUC 0.934. Adding persistence to physics gains nothing.

What to copy:
- `core/model.py`: `fit()` (IRLS, L2), `fit_platt()`, `train()` (Platt fitted on **5-fold out-of-fold logits**),
  `LogisticModel.contributions()` for the "why this score" text, JSON save/load. Stdlib inference fits Lambda.
- `core/metrics.py`: `brier`, `brier_skill`, `auc` (rank-based, stdlib), `reliability`, `best_threshold`
  (maximises (recall + specificity)/2).
- `core/solar.py`: `night_hours(date)` (change LAT per airport or stretch).
- `scripts/train.py` baselines: climatology, persistence, a physics rule (`spread <= a and wind <= b -> 0.9 else 0.1`)
  and `bootstrap_ci`.

Caveats: their test month has a 61% base rate (December only, fog < 1 km), so the scores are not comparable with ours
(27% base rate, < 200 m). Their live-season Brier doubled (0.125 -> 0.249), a warning about one-winter training.

### 2.2 lakshuki63/kohra-alert (MIT): more data (19 airports x 16 winters) and Lambda-friendly XGBoost

Feature list (`src/kohra/features.py`, pure Python, same code at train and serve time). Inputs are hourly Open-Meteo
`temperature_2m, relative_humidity_2m, dew_point_2m, wind_speed_10m, surface_pressure, shortwave_radiation,
precipitation`:

```
temp, rh, dewpoint, dew_depression, wind, pressure, radiation,
temp_change_3h, rh_change_3h, pressure_change_3h, wind_mean_3h,
rh_max_6h, dew_depression_min_6h, radiation_sum_6h, precip_sum_12h,
temp_drop_from_max_12h,              # nocturnal cooling since the day's max
hour_sin, hour_cos, doy_sin, doy_cos
```

Low cloud "was tried and dropped: no skill on held-out winters, and Open-Meteo's archive of day-ahead forecasts does
not have it".

Training recipe (`ml/train.py`): XGBoost `max_depth 6, eta 0.05, subsample 0.8, colsample 0.8, min_child_weight 5,
eval_metric aucpr`, early stopping 150. Then
`IsotonicRegression(y_min=0.001, y_max=0.99, out_of_bounds="clip")` fitted on the **validation winter**, and an
alert threshold = argmax F2 over 0.03..0.94. Rule baseline: `RH >= 95 & wind <= 7 km/h & 22:00-09:00`.
Split: train 2010-11..2023-24, val 2024-25, test 2025-26.

Stations (`src/kohra/stations.py`, coordinates from IEM): VIDP, VILK, VIAR, VICG, VIJP, VEPT, VEBN (alias **VIBN**
for older records), **VIAG (Agra)**, VEGY, **VIGR (Gwalior)**, VEGK, VIPT, **VIBY (Bareilly)**, VEAB, VISP, VIJU,
VIDN, VEKI, VILD. Their `metrics.json` reports **VIAG: 2,664 labelled hours, 97 dense-fog hours, 0 hours in the
2025-26 test winter**. So IEM has *some* Agra METAR, but it is sparse and recent. This contradicts the brief's
"Agra airport has no IEM data" and should be re-checked with a direct IEM query. VIGR has 5,468 hours.

Pure-Python tree scorer (`src/kohra/model.py`): each tree is a list of nodes `[feat, split, yes, no, missing, leaf]`,
and inference sums leaves plus `base_margin` -> sigmoid -> piecewise-linear isotonic map. Parity with XGBoost was
checked to 1e-4 (`ml/train.py: export_booster`).

Lesson: reanalysis-trained skill (recall 91%) **collapsed on real forecasts (30% recall, 24% precision, hourly
dense fog, early season)**. So if we pretrain on ERA5, we **must recalibrate on Previous-Runs day-ahead inputs**
(our 2024-25 winter) and report the forecast-input score, not the ERA5 one.

### 2.3 AtaSakik/esenboga-fog-nowcasting (MIT): verification you can show judges

Copy `src/esenboga/metrics.py` almost verbatim (sklearn + numpy only):
- `categorical_scores(y, yhat)`: hits/FA/misses/CN, **POD, FAR, CSI, POFD, HSS, PSS, ETS, bias, F1, SEDI**
  (SEDI does not collapse for rare events. Ferro & Stephenson 2011).
- `brier_decomposition` (Murphy REL/RES/UNC), `probabilistic_scores` (Brier, LogLoss, ROC-AUC, PR-AUC, BSS vs a
  reference).
- `relative_value(y, yhat, alpha)`: Richardson economic value for cost/loss ratio alpha. Good for a slide: "for a
  control room whose cost of a precaution is 5% of the loss from a crash".
- `best_threshold(y, p, score="CSI")`: threshold chosen **on validation only**.
- `block_bootstrap(stat_fn, arrays, blocks)`: resample whole days. Use `night` as the block. With 421 nights the
  CIs are wide, and showing them is honest.

Feature ideas from `features.py` that carry over to a day-ahead setting: `T_minus_max12h` (cooling),
`dpd_min_6h`, `rh_max_6h`, `wind_mean_3h`, `fog_frac_24h` and **`h_since_fog`** (memory of last night's fog),
`br_frac_6h` (mist fraction), `precip_frac_12h`, solar `h_since_sunset`, `h_to_sunrise`, `night_len_h`.
SHAP: at 6 h, solar cycle (28%) and boundary-layer memory (21%) dominate, which is radiation-fog physics.

### 2.4 roznet/flyfun-weather (MIT): physics rules for a floor and a cross-check

From `analysis/visibility/methods.py`:

```python
FOG_RAD_SPREAD_C = 1.0      # T2m - Td2m <= 1 C
FOG_RAD_WIND_KT  = 6.0      # 10 m wind < 6 kt (~3 m/s)
FOG_RAD_LOW_CLOUD_PCT = 30  # low cloud <= 30 %
FOG_FSI_HIGH = 31.0         # Petterssen FSI below this: high fog likelihood
def fog_stability_index(t2m, td2m, t850, w850_kt):
    return 2.0*(t2m - t850) + 2.0*(t2m - td2m) + w850_kt
```

`fog_tier()`: LIKELY if the model makes fog (derived vis < 1 km), or if the radiation rule plus one other rule fire.
POSSIBLE if any single rule fires, or derived vis 1-5 km with RH >= 95%. Other functions: `vis_gultepe06`
(vis = 1.002 / (LWC x Nd)^0.6473 km, Nd = 100 cm^-3), `vis_rh_haze` (60 km x exp(-2.5 (RH-15)/80)),
`vis_rh_dwd` cubic.

For us: (a) FSI and the radiation rule as **two extra features** for the LR; (b) a **rule-based floor**: if the
radiation rule fires on the forecast for >= N night hours, never show below "Watch". This targets sudden radiation
fog like 16 Dec, where the scores were 0.02-0.27.

### 2.5 Yoshiki443/fog_fcst (MIT): NWP stability features

From `Pre-process.ipynb` (JMA MSM at Narita):
- `LL_STBL1 = Atmospheric_Stability(T1000, Z1000, T975, Z975)` in C/100 m, and `LL_STBL2` for 975->950 hPa:
  **low-level inversion strength**.
- `LL_VWS1/2` = vertical wind shear 1000->975 and 975->950 hPa (kt/1000 ft): shear mixes and stops radiation fog.
- `WARMER_RA` = stability x precipitation (warm-over-cold rain = frontal/advection fog).
- Multi-level RH (1000/975/950/850), RH_SFC, T-Td, 1-h tendencies of P/T/Td, `PRCP_P24HR x time-range` interactions.
- Imbalance: `BalancedBaggingClassifier` + RF (max_depth 3), threshold maximising the Threat Score.

For us: the 2-m-only features cannot see the inversion. `T925 - T2m` (or `T950 - T2m`) and the 925 hPa wind are
cheap to request from Open-Meteo (pressure-level variables; availability in Previous Runs must be checked) and should
help separate fog nights from merely humid nights (the false-alarm problem).

---

## 3. Other ideas seen in repos (short)

- **PM2.5/PM10 as a feature** (Balice: PM10 with fog 111 vs 64 µg/m³ without; Bon99yun: air-quality features).
  The Indo-Gangetic haze/fog link is strong. Open-Meteo has an air-quality API (CAMS); its host was blocked in this
  sandbox, so this was not tested.
- **Satellite removes false alarms** (turkey-fog: FAR 0.19 with satellite vs about 0.5 weather-only). This is for
  the *live* / night-update product, not the 6 pm plan. The INSAT-3DS L2C FOG product (intensity 1-4) is the
  Indian equivalent.
- **Terrain/water offset** for per-stretch risk (fogchaser: valley depth, distance to rivers and wetlands, urban
  heat island in log-odds space). For the Yamuna Expressway: distance to the Yamuna floodplain and canals as a
  small additive log-odds term, labelled as a heuristic.
- **Route view** (mangod12/fogline, kohra-alert): risk at the time a vehicle reaches each stretch.
- **Climatology prior** (pflashgary): airport x fortnight fog frequency as a feature or offset.

---

## 4. Sandbox test (done)

Script: `research/agent-scripts/github/fog_verif_demo.py`, run with `venv/bin/python -I`
(scikit-learn 1.10.0, numpy 2.5.5, properscoring from PyPI, all installed fine, runtime about 60 s).

It runs on **synthetic** data shaped like ours (6 airports x 70 nights = 420 nights, 106 fog). The script:
leave-one-airport-out CV, LR vs monotone `HistGradientBoostingClassifier`, no calibration vs Platt
(`CalibratedClassifierCV`) vs bounded isotonic fitted on **training-fold out-of-fold** predictions, CSI-optimal
threshold chosen on training OOF only, POD/FAR/CSI/ETS/SEDI/Brier/BSS/AUC/PR-AUC, day-block bootstrap CI for CSI,
Murphy decomposition, reliability in the brief's bins, per-airport POD/FAR, an FSI example, and a
`properscoring.brier_score` cross-check (matches sklearn to 1e-12).

Output excerpt (synthetic, so the numbers only prove the pipeline works. The "+obs18" gain is built into the
generator):

```
config                                   POD   FAR   CSI   ETS  SEDI  Brier    BSS   AUC PRAUC  CSI 95% CI
fcst-only logreg platt                  0.73  0.61  0.34  0.16  0.48  0.157  +0.17  0.77  0.50  [0.28,0.40]
fcst-only hgb_mono platt                0.78  0.61  0.35  0.16  0.50  0.162  +0.14  0.75  0.46  [0.29,0.41]
fcst+stab+obs18+persist logreg isotonic 0.83  0.56  0.40  0.22  0.63  0.145  +0.23  0.79  0.54  [0.34,0.46]
fcst+stab+obs18+persist hgb_mono platt  0.78  0.58  0.38  0.19  0.57  0.158  +0.16  0.77  0.48  [0.31,0.44]
Murphy: REL=0.0016 RES=0.0441 UNC=0.1887
Reliability: 0.0-0.1 pred .01 obs .03 | 0.1-0.3 .17/.16 | 0.3-0.5 .37/.37 | 0.5-0.7 .59/.69 | 0.7-1.0 .78/.71
```

Practical takeaways from building it:
1. At about 420 nights, boosted trees did **not** beat LR (as fogline found on real data). Keep LR and spend the
   2 days on features and calibration.
2. Isotonic on about 350 training nights is a little noisy. Platt is at least as good at this size. Use isotonic
   only if training grows (ERA5 or more airports).
3. Always choose the Watch/Likely thresholds on training OOF predictions and report the CI. The CSI interval is
   ±0.06 at this sample size.

---

## 5. Competitive note (Winter Hacks 2026)

Similar submissions seen on GitHub this week: **UserAkku/fogline** (VIDP evening LR, Brier/AUC, AWS SAM),
**lakshuki63/kohra-alert** (19 airports, XGBoost, Yamuna Expressway preset, Hindi/English, SNS alerts),
**Anmols243/whiteout**, **mangod12/fogline** (Delhi->Agra departure planner), **Virtuoso-8051/Kohra-Kavach**,
**Vaaibhavarora25/kohra-lease** and **foggate**, **Yashveer-dev/kohra**, **beastb728/FogLink**.
Kohra Desk is different because it serves the **control room** (officer-approved speed and sign drafts,
stopping-sight-distance logic, patrol positioning, Step Functions human approval), not the traveller. The pitch should
say so, and it can cite their public numbers as context (e.g. "a reanalysis-trained model fell to 30% recall on real
forecasts; ours is validated on archived day-ahead forecasts").

---

## 6. Things I could not verify

- IEM coverage of VIAG/VIGR/VIBY (taken from kohra-alert's `metrics.json`). IEM was blocked here.
- Which Open-Meteo **pressure-level** and `cloud_cover_low` / `boundary_layer_height` fields exist in the
  **Previous Runs** archive (the docs' variable picker lists only surface fields; the Historical Forecast API lists
  more).
- Whether GHCNh/ISD holds visibility for non-airport IMD stations near the expressway (Aligarh, Mathura).
- Code of VedikaAgrawal/neuro-symbolic-runway-visibility-forecaster (IGI) and dhruvindave007/AIrfieldShield was
  not read. `0DhruvHere0/dhundh` and `mamgainchaitanya/DelhiFogPredictionModel` are empty (size 0).

---

## Top 10 reusable things from GitHub for accuracy, ranked by gain/effort for a 2-day hackathon

| Rank | What | Source (licence) | Expected effect | Effort |
|---|---|---|---|---|
| 1 | **Add issue-time observed METAR features** at each airport (17:30/18:00 IST): visibility, FG/BR/HZ flag, T-Td, spread trend 14->18 h, calm fraction, lowest cloud base, prev-morning min vis. In fogline, evening visibility and the mist/haze flag are the two biggest coefficients. We already download IEM METAR. | `UserAkku/fogline core/dataset.py: evening_features` (MIT) | Large: mainly cuts FAR on "humid but clear" nights, and catches nights where haze is already building | 3-4 h |
| 2 | **Proper calibration + threshold choice**: Platt on out-of-fold logits (or bounded isotonic `y_min=0.001, y_max=0.99` once data grows). Pick the Watch/Likely cut-offs on training OOF by CSI or F2, never on the test set. This fixes the flat 0.1-0.5 bins (22% vs 26%). | `fogline core/model.py: train, fit_platt`. `kohra-alert ml/train.py: fit_target, best_threshold` (MIT) | Better calibration (Brier/REL), a clean POD/FAR trade-off at Likely | 1-2 h |
| 3 | **Radiation-fog physics features from the forecast**: `temp_drop_from_max_12h`, `dew_depression_min_6h`, `rh_max_6h`, `wind_mean_3h`, `radiation_sum_6h`, `precip_sum_12h`, `pressure_change_3h`, hour/doy sin/cos, plus `night_hours` and hours since rain. Aggregate over 18:00-06:00. | `lakshuki63/kohra-alert src/kohra/features.py: build_features` (MIT). `fogline core/solar.py` (MIT) | Medium-large: targets sudden radiation fog (16 Dec type) that single-hour 2-m values miss | 2-3 h |
| 4 | **Verification suite and honest CIs**: CSI/ETS/HSS/SEDI/bias, Brier + Murphy decomposition, BSS vs persistence and climatology, relative economic value, night-block bootstrap. Report LOAO per airport. | `AtaSakik/esenboga-fog-nowcasting src/esenboga/metrics.py` (MIT) | No accuracy change, but credible numbers for judges, and it shows which change really helped | 1 h (tested in the sandbox) |
| 5 | **Stability features**: Petterssen FSI (<31), `T925 - T2m` / `T850 - T2m` inversion, 925 hPa wind, low-level shear, plus the radiation rule (night, T-Td <= 1 C, wind < 6 kt, low cloud <= 30%) as a binary feature. | `roznet/flyfun-weather .../visibility/methods.py` (MIT). `Yoshiki443/fog_fcst Pre-process.ipynb` LL_STBL/LL_VWS (MIT) | Medium: separates inversion nights from merely humid nights (FAR). Depends on pressure-level availability in Previous Runs | 2-3 h (+ API check) |
| 6 | **Rule-based floor/tier** so a confident physics setup can never sit at 0.02: if the radiation rule + FSI fire for >= N forecast night hours, raise to at least Watch (shown as a separate, explained trigger). | `flyfun-weather fog_tier()` (MIT) | Raises POD on sudden radiation-fog nights at a small FAR cost. Must be tested on 2025-26 | 1 h |
| 7 | **More stations, including near-corridor ones**: add VIAG Agra, VIGR Gwalior, VIBY Bareilly, VICG, VIPT and handle the `VEBN`/`VIBN` alias. Even sparse Agra data gives a per-stretch sanity check near the Agra end. | `kohra-alert src/kohra/stations.py`, `src/kohra/metar.py: fetch_csv` (MIT). `akrherz/iem iem_scraper_example.py` (MIT) | Medium: more fog nights to train on, and closer to the expressway | 1-2 h (data pull) |
| 8 | **More training winters**: pretrain on the Open-Meteo ERA5 archive (2010-2025) or the Historical Forecast API (2022+), then **recalibrate on Previous-Runs day-ahead 2024-25**. Never report ERA5-input skill as forecast skill (kohra-alert's recall fell from 91% to 30% on real forecasts). | `kohra-alert ml/fetch_data.py`, `openmeteo.py: archive/day_ahead_archive` (MIT). Piyush-T31 approach | Potentially large for stability of the coefficients, but risky (bias shift). Do it only if 1-6 are done | 4-6 h |
| 9 | **Lambda-friendly explainable inference**: LR exported as JSON with per-feature contributions ("why this score"), or, if trees are used, XGBoost exported as JSON node lists + a 60-line scorer + isotonic map. Optionally monotone constraints or EBM for explainable non-linearity. | `fogline core/model.py: LogisticModel` (MIT). `kohra-alert src/kohra/model.py: TreeModel`, `ml/train.py: export_booster` (MIT). `interpretml/interpret` (MIT) | No accuracy change. Keeps the "explainable, no SageMaker endpoint" promise | 1 h |
| 10 | **Night-update / verification layer from satellite + aerosol** (stretch goal): read the INSAT-3DS L2C FOG product (FOG + FOG_INTENSITY 1-4) at 22:00-06:00 to confirm or cancel Watch stretches. Add PM2.5 (CAMS via Open-Meteo air-quality) as a haze/CCN feature. turkey-fog shows satellite cutting FAR from about 0.5 to 0.19 in a nowcast. | `anoop9453/insatH5Fog` (ideas only, no licence). `karan-1700/Fog-Detection-ISRO` (MIT, daytime). `eapeker/turkey-fog` (MIT). fogpy BTD method (GPL, description only) | Potentially large FAR cut for the *live* product. Needs a MOSDAC account and h5py; air-quality host to be allowed | 6 h+ (likely post-hackathon) |
