# 04 — Final accuracy plan for Kohra Desk, with test results

Final planner and tester agent, Fri 18 Dec 2026. Every number below comes from code in
`research/experiments/` that I ran in this sandbox on real IEM METAR and Open-Meteo data. Where a test could
not be run, I say so. The team's own code and data were not available, so all comparisons are against **my
rebuilt baseline**, scored on the same nights and folds.

---

## 1. Executive summary

**The rebuilt baseline matches the brief closely.** The baseline is logistic regression on Open-Meteo
`best_match` day-ahead (`_previous_day1`) night means of T, Td, RH, wind and cloud. It was trained on winter
2024-25 and tested on winter 2025-26, leaving one airport out at a time (LOAO). The test set has 509
airport-nights and 113 dense-fog nights; the brief had 421 nights and 114 fog nights.

| | Watch POD | Watch FAR | Likely POD | Likely FAR |
|---|---|---|---|---|
| Brief (team model) | 82% | 46% | 62% | 33% |
| My rebuild | 90% [84-95] | 50% [44-57] | 57% | 30% |

The per-airport pattern also matches the brief. Delhi is 86/45 here against 86/42 in the brief; Patna is the
worst (62/64 here, 54/63 in the brief); Jaipur has the highest FAR (72% here, 67% in the brief).
Persistence-only scores 49/44, against 55/45 in the brief.

**The best tested model is the "R compact" logistic regression, a 9-feature model.** It keeps the day-ahead
forecast T, Td, RH and cloud, and adds the **18:00 IST observed METAR at the airport**: dew-point depression,
wind, 3-hour spread trend and visibility. It also adds **last night's observed minimum visibility**. Results:

| Test | Model | Watch POD | Watch FAR | Watch CSI | Brier | AUC |
|---|---|---|---|---|---|---|
| Brief's protocol (train 24-25, test 25-26, LOAO) | baseline | 0.90 | 0.50 | 0.47 | 0.109 | 0.89 |
| | **R compact** | **0.88** | **0.42** | **0.54** | 0.106 | 0.91 |
| | difference, paired bootstrap 95% CI | −0.02 [−0.07, +0.03] | **−0.085 [−0.135, −0.040]** | **+0.069 [+0.021, +0.118]** | −0.004 [−0.014, +0.006] | |
| Two-way pooled (also train 25-26 → test 24-25), 995 nights, 201 fog | baseline | 0.80 | 0.48 | 0.46 | 0.104 | 0.89 |
| | **R compact** | **0.82** | **0.42** | **0.52** | **0.097** | 0.91 |
| | difference, 95% CI | +0.02 [−0.03, +0.07] | **−0.059 [−0.095, −0.025]** | **+0.053 [+0.018, +0.089]** | **−0.007 [−0.013, −0.001]** | |

**What this means:** at the Watch level we keep the same POD and **cut false alarms by about 6-9 points of
FAR**, and the CSI gain is outside bootstrap noise in both tests. The gain is mostly a FAR cut. At Likely
(0.60) **no model gave a significant gain**: CSI differences sat between −0.05 and +0.02, all inside noise.
With only one training winter, the fixed 0.60 cut-off caught only 23-57% of fog nights across my tests.

**Tested, with no gain or a loss:**
- Derived radiation-fog features (min T−Td, hours with RH≥95, cooling, night wind/cloud).
- ECMWF instead of `best_match`: worse.
- GFS: much worse. Its night RH at Delhi averages 35%, so it is too dry.
- Platt or isotonic calibration: tiny or no gain.
- 13 training winters for the METAR-only model: no significant gain.
- Gradient boosting: no gain.

**Replay nights (Delhi held out of training):**
- 30 Dec 2025 hit: 0.76 → 0.84.
- 4 Jan 2026 false alarm: 0.67 → 0.48. It drops from Likely to Watch but stays above Watch.
- 16 Dec 2025: 0.03 → 0.10. Delhi did not have dense fog that night (minimum 595 m), and Agra had no METAR
  that night, so the Mathura miss **cannot be tested with airport truth**.

---

## 2. Results tables

### 2a. Ablation (train 2024-25 → test 2025-26, LOAO, 509 nights / 113 fog; fixed thresholds Watch 0.28, Likely 0.60)
Source: `experiments/data/results/ablation.csv` and `bootstrap_vs_baseline.csv` (2000 paired bootstrap resamples over
test **dates**, so all airports on a resampled date move together).

| # | Variant | Watch POD / FAR / CSI | Likely POD / FAR / CSI | Brier | AUC | ΔCSI@Watch vs baseline [95% CI] | ΔFAR@Watch [95% CI] |
|---|---|---|---|---|---|---|---|
| B0 | **Baseline**: best_match night means T, Td, RH, W, CC | 0.90 / 0.50 / 0.47 | 0.57 / 0.30 / 0.45 | 0.109 | 0.89 | — | — |
| B0w | Baseline with class_weight=balanced | 0.97 / 0.64 / 0.35 | 0.90 / 0.52 / 0.46 | 0.184 | 0.90 | −0.120 [−0.162, −0.079] | +0.142 [+0.106, +0.184] |
| 1 | + evening 18 IST METAR (vis, T−Td, 3-h trend, wind, BR/HZ/FG/FU flag) | 0.87 / 0.43 / 0.53 | 0.50 / 0.34 / 0.40 | 0.108 | 0.90 | **+0.052 [+0.006, +0.097]** | **−0.073 [−0.118, −0.030]** |
| 1b | + persistence (last night dense flag + log min vis) | 0.86 / 0.46 / 0.50 | 0.52 / 0.31 / 0.42 | 0.107 | 0.90 | +0.026 [−0.015, +0.070] | −0.045 [−0.090, −0.005] |
| 1c | + evening obs + persistence | 0.85 / 0.41 / 0.54 | 0.51 / 0.30 / 0.42 | 0.106 | 0.90 | **+0.062 [+0.011, +0.112]** | **−0.093 [−0.145, −0.045]** |
| **R** | **R compact** (bm T, Td, RH, CC + o18 T−Td, wind, trend, vis + last-night log vis) | **0.88 / 0.42 / 0.54** | 0.51 / 0.33 / 0.41 | 0.106 | 0.91 | **+0.069 [+0.021, +0.118]** | **−0.085 [−0.135, −0.040]** |
| 1d | 1c + observed-minus-forecast T−Td at 18 IST | 0.84 / 0.42 / 0.52 | 0.50 / 0.30 / 0.41 | 0.106 | 0.90 | +0.050 [+0.002, +0.100] | −0.083 [−0.130, −0.039] |
| 2 | + derived forecast features (min T−Td 18-08, hours RH≥95, night wind, cooling 18→min, night cloud) | 0.84 / 0.51 / 0.45 | 0.59 / 0.39 / 0.43 | 0.117 | 0.88 | −0.026 [−0.066, +0.008] | +0.010 [−0.018, +0.041] |
| 2' | derived features only | 0.80 / 0.46 / 0.47 | 0.56 / 0.32 / 0.44 | 0.113 | 0.87 | −0.001 [−0.043, +0.043] | −0.039 [−0.078, −0.005] |
| 3a | ECMWF IFS 0.25 instead of best_match | 0.78 / 0.51 / 0.43 | 0.45 / 0.34 / 0.37 | 0.121 | 0.87 | −0.047 [−0.101, +0.009] | +0.014 [−0.031, +0.059] |
| 3b | GFS instead of best_match | 0.50 / 0.67 / 0.24 | 0.17 / 0.44 / 0.15 | 0.167 | 0.68 | **−0.230 [−0.290, −0.171]** | +0.174 |
| 3d | ECMWF + best_match derived (2-model) | 0.86 / 0.50 / 0.46 | 0.61 / 0.36 / 0.45 | 0.119 | 0.88 | −0.013 [−0.052, +0.025] | 0.000 |
| 4 | Baseline + Platt (fit on training out-of-fold) | 0.88 / 0.48 / 0.49 | 0.50 / 0.30 / 0.42 | 0.108 | 0.89 | +0.013 [−0.006, +0.032] | −0.021 [−0.039, −0.005] |
| 4b | Baseline + isotonic (training OOF) | 0.80 / 0.46 / 0.47 | 0.53 / 0.31 / 0.43 | 0.108 | 0.89 | −0.003 [−0.049, +0.041] | −0.036 |
| C1 | bm raw + derived + obs + persistence | 0.83 / 0.41 / 0.53 | 0.53 / 0.32 / 0.43 | 0.108 | 0.90 | +0.057 [+0.009, +0.108] | −0.095 |
| C1+P | C1 + Platt | 0.77 / 0.40 / 0.51 | 0.42 / 0.29 / 0.36 | 0.108 | 0.90 | +0.037 [−0.020, +0.101] | −0.104 |
| 6 | HistGradientBoosting (depth 3) on C1 features | 0.75 / 0.43 / 0.48 | 0.55 / 0.35 / 0.42 | 0.121 | 0.89 | +0.006 [−0.049, +0.059] | −0.070 |
| — | obs + persistence only (no forecast) | 0.55 / 0.44 / 0.39 | 0.25 / 0.36 / 0.22 | 0.134 | 0.85 | −0.089 | −0.064 |
| — | persistence-only LR | 0.49 / 0.44 / 0.35 | 0.22 / 0.32 / 0.20 | 0.139 | 0.81 | −0.122 | −0.061 |
| 5a | obs + pers only, train 2024-25 | 0.55 / 0.44 / 0.39 | 0.25 / 0.36 / 0.22 | 0.134 | 0.85 | (see 5b) | |
| 5b | obs + pers only, train **13 winters** 2012-13..2024-25 | 0.58 / 0.45 / 0.39 | 0.28 / 0.35 / 0.25 | 0.128 | 0.86 | vs 5a: +0.004 [−0.039, +0.046] | vs 5a: +0.017 |

### 2b. Robustness: the same comparison in the other direction (train 2025-26 → test 2024-25, 486 nights / 88 fog)

| Model | Watch POD / FAR / CSI | Likely POD / FAR / CSI | Brier |
|---|---|---|---|
| Baseline | 0.66 / 0.43 / 0.44 | 0.23 / 0.23 / 0.21 | 0.097 |
| 1c (obs + persistence) | 0.68 / 0.41 / 0.46 | 0.31 / 0.25 / 0.28 | 0.091 |
| ΔCSI @Watch | +0.019 [−0.036, +0.075] (noise) | ΔCSI @Likely +0.066 [−0.027, +0.156] (noise) | |

The gain is smaller in this direction. The pooled two-way result in §1 (ΔCSI +0.053 [+0.018, +0.089] for R
compact) is the number to quote. The baseline's POD falls from 0.90 to 0.66 when the training and test winters
swap. That shows **how much fixed thresholds drift between winters when the model is trained on one winter**,
which is a main reason to train on both winters before the demo.

### 2c. Thresholds chosen on training data only (out-of-fold; Watch = highest cut-off with OOF POD ≥ 0.85; Likely = max OOF CSI)

Train 24-25 → test 25-26, LOAO. Source: `tuned_thresholds.csv`.

| Model | Watch cut-off (mean) | Watch POD / FAR / CSI | Likely cut-off (mean) | Likely POD / FAR / CSI |
|---|---|---|---|---|
| Baseline | 0.19 | 0.91 / 0.57 / 0.42 | 0.34 | 0.80 / 0.46 / 0.48 |
| 1c obs + persistence | 0.20 | 0.92 / 0.48 / 0.50 | 0.34 | 0.73 / 0.41 / 0.48 |

- **Watch at matched POD (about 0.92):** FAR falls from 57% to 48%, ΔCSI +0.080 [+0.044, +0.118].
- **Likely:** ΔCSI +0.001 [−0.055, +0.060], which is noise.
- **Recommended model trained on both winters:** LOAO out-of-fold selection gives **Watch 0.22** and
  **Likely 0.38**. On that OOF set (not an independent test), Watch scores POD 0.86 / FAR 0.45 and Likely
  scores POD 0.73 / FAR 0.34 / CSI 0.53.

### 2d. Calibration (reliability, test 2025-26): observed fog frequency in each forecast-probability bin

| Bin | Brief | My baseline | R compact |
|---|---|---|---|
| < 0.1 | 2% | 2% (n=218) | 1% (n=255) |
| 0.1-0.3 | 22% | 9% (n=97) | 16% (n=89) |
| 0.3-0.5 | 26% | 33% (n=70) | 38% (n=53) |
| 0.5-0.7 | 47% | 52% (n=66) | 67% (n=46) |
| ≥ 0.7 | 73% | 74% (n=58) | 68% (n=66) |

My unweighted LR is already roughly calibrated; the two-way pooled reliability is within 0.1 in every bin.
This explains why Platt and isotonic scaling added nothing.

The brief's flat middle bins (22% vs 26%) are worth a check in the team's code. Class weighting
(`class_weight='balanced'`) or resampling would produce this pattern. In my test, `balanced` weights doubled
the Brier score (0.109 → 0.184) and raised Watch FAR to 64%. **If the team's code uses class weights,
removing them is a free fix.**

### 2e. Per airport at Watch (POD / FAR, test 2025-26, LOAO)

| | VIDP | VILK | VIAR | VIJP | VEPT | VEBN |
|---|---|---|---|---|---|---|
| fog nights | 21 | 24 | 39 | 5 | 13 | 11 |
| Baseline | 0.86 / 0.45 | 1.00 / 0.47 | 0.92 / 0.42 | 1.00 / 0.72 | 0.62 / 0.64 | 1.00 / 0.54 |
| R compact | 0.90 / 0.41 | 0.88 / 0.38 | 0.90 / 0.27 | 0.80 / 0.60 | 0.77 / 0.60 | 1.00 / 0.50 |

Each airport has 5-39 fog nights, so any single-airport difference is within noise.

### 2f. Replay nights at Delhi (VIDP; probabilities from LOAO models with Delhi held out)

| Night | Observed min vis | Baseline | 1c obs+pers | **R compact** | ECMWF raw | Evening METAR (18 IST, D-1) |
|---|---|---|---|---|---|---|
| 16 Dec 2025 (Mathura crash) | 595 m (not dense at Delhi) | 0.03 | 0.07 | 0.10 | 0.15 | vis 1.4 km, T−Td 7 °C, spread falling 2 °C in 3 h, wind 2 kt, haze |
| 30 Dec 2025 (hit) | 48 m | 0.76 Likely | 0.80 | **0.84 Likely** | 0.80 | vis 1.1 km, T−Td 4 °C, falling 4 °C, last night dense |
| 4 Jan 2026 (false alarm) | 1 304 m | 0.67 Likely | 0.45 | **0.48 Watch** | 0.74 | vis 2.4 km, T−Td 5 °C, last night not dense |

**Agra (VIAG):**
- No replay is possible. IEM has no Agra METAR for the 2025-26 nights, and the Open-Meteo VIAG request hit the
  daily limit (HTTP 429).
- What IEM does show:
  - Agra reports **hourly in the current winter**: 32 of 32 nights since 15 Nov 2026.
  - **17 Dec 2026 was a dense-fog night at Agra (193 m)**.
  - Winter 2023-24 has patchy data.
- On the 91 Nov-Feb nights where both Agra and Delhi have data:
  - Agra dense fog co-occurred with Delhi dense fog on 12 of 18 Agra fog nights.
  - On 17 of 29 Delhi fog nights, Agra was *not* dense.
  - **So Delhi is only a partial stand-in for the Agra end.**

### 2g. Day-ahead vs stitched short-lead forecasts (Delhi; computed before the other airports' downloads finished)

Comparing Previous Runs `_previous_day1` with the Historical Forecast API over 186 Delhi nights in two winters:
- Single-feature AUC is higher with the short-lead stitched data: ECMWF night RH 0.84 → 0.90, ECMWF min T−Td
  0.81 → 0.88.
- Best_match changes less (0.88 → 0.89).

So **training or reporting on the Historical Forecast API would overstate skill**; Previous Runs is the honest
source. Two further findings:
- GFS night RH at Delhi averages **35%** on fog-season nights (both APIs), which confirms the web agent's warning.
- The Historical Forecast API has best_match and GFS at Delhi back to Nov 2022 and ECMWF IFS 0.25 from winter
  2024-25.

---

## 3. Final recommended accuracy plan, ranked by measured gain / effort

### Tested here, and it works

| Rank | Change | Measured effect (Watch) | Effort |
|---|---|---|---|
| 1 | **Add 18:00 IST observed METAR features** for the nearest airport: T−Td, wind, 3-h spread trend (18 vs 15 IST), visibility | ΔCSI +0.052 [+0.006, +0.097], ΔFAR −7 pp, alone | 2-3 h (IEM call + 30 lines) |
| 2 | **Add last night's minimum visibility (log10)** as a feature, not only as a comparison baseline | with #1: ΔCSI +0.062-0.069; pooled two-way ΔCSI +0.053 [+0.018, +0.089], ΔFAR −5.9 pp, ΔBrier −0.007 [−0.013, −0.001] | 30 min (same IEM call) |
| 3 | **Keep `best_match` RH/T/Td; never GFS.** ECMWF alone was worse here | GFS: ΔCSI −0.23; ECMWF: −0.047 (noise) to −0.060 (pooled, significant) | 0 h (check the request) |
| 4 | **Do not use class weights / oversampling** (if the current code does) | balanced weights: Brier 0.109 → 0.184, FAR 50% → 64% | 5 min |
| 5 | **Retrain on both winters (2024-25 + 2025-26) and pick Watch/Likely cut-offs on out-of-fold predictions** (gives 0.22 / 0.38 for the recommended model) | Thresholds drift a lot between winters (baseline POD 0.90 vs 0.66 at the fixed 0.28). OOF-chosen Watch gave ΔCSI +0.080 [+0.044, +0.118] at matched POD | 1 h |

### Tested here, no measurable gain (do not spend weekend time on these)
- **Derived radiation-fog features from the forecast** (min T−Td, RH≥95 hours, cooling, night wind/cloud): ΔCSI
  −0.026 (noise), Brier slightly worse. Night means already carry the signal at this sample size.
- **ECMWF + best_match two-model features:** no gain.
- **Platt / isotonic calibration:** the unweighted LR is already calibrated. Platt ΔCSI +0.013 (noise); with the
  richer model it *reduced* POD at fixed cut-offs. Pick thresholds instead.
- **Observed-minus-forecast spread** (bias correction): no extra gain over #1 and #2.
- **Stronger L2 (C=0.1):** worse POD.
- **HistGradientBoosting:** no CSI gain, worse Brier. Keep LR (explainable, Lambda-friendly).
- **13 winters for the METAR-only model:** ΔCSI +0.004 (noise), Brier 0.134 → 0.128.
- **3 winters for the full model** (Historical-Forecast best_match inputs for 2022-23 and 2023-24, plus Previous
  Runs 2024-25; tested on Previous Runs 2025-26, LOAO; `experiments/more_winters.py`; VILK had no historical
  file). These downloads succeeded on a background retry after the first report.
  - R compact: Watch POD/FAR/CSI 0.88/0.42/0.54 → 0.81/0.39/0.53, ΔCSI −0.011 [−0.054, +0.030];
    Brier 0.106 → 0.102 (CI of the Brier change includes 0).
  - Baseline: ΔCSI@Watch +0.026 [−0.014, +0.071].
  - All changes are within noise. Extra winters mostly shift the cut-offs (lower POD) rather than add skill.
    One likely reason is that stitched short-lead inputs are not the same distribution as day-ahead inputs (§2g).

### Untested here but recommended by the research (label as "next step" in the pitch)
1. **More airports:** add IGP airports such as VIGR, VIBY and VICG. More winters from the Historical Forecast API
   were tested and gave no gain (see above). Previous Runs only starts around 2024, so more day-ahead winters
   require archiving from now on.
2. **Aerosol / PM2.5 (CAMS via Open-Meteo Air Quality):** the host was blocked in this sandbox. The physics
   is strong (haze-to-fog), but no paper measured the ML gain.
3. **Rural/urban offset per stretch:** Jewar had 25 dense-fog events vs 15 at IGI in 2023-24 (EGU25-15225,
   abstract). This is the best-documented reason the expressway can fog when the airports do not (the 16 Dec
   type). Apply it as a documented heuristic, not as a trained coefficient.
4. **Night-time re-score with live METARs** (Agra is hourly now) and satellite (INSAT-3D/3DR fog product). This
   is the only route to sudden-onset fog; day-ahead NWP onset error is about 4 h even for 2 km WRF (Pithani
   2020).
5. **Inversion / stability (T925 − T2m):** Previous Runs rejects pressure-level `_previous_day1` (web agent), so
   this needs the Single Runs API or archiving from now on.
6. **Ordinal target** (clear / <1000 m / <200 m) to use moderate-fog nights.

---

## 4. Implementation steps for the AWS pipeline

**Model artefact:** `research/experiments/model_recommended.json` holds the 9 features, imputation medians,
standardisation mean and scale, coefficients, intercept, and both threshold sets. It was trained on 995
airport-nights and 201 fog nights.

Scoring:
```
x_i = value or impute_median_i;  z_i = (x_i - mean_i) / scale_i
p   = 1 / (1 + exp(-(intercept + sum(coef_i * z_i))))
```

Standardised coefficients, which work as the "why this score" text (contribution = coef × z):

| Feature | Coefficient | Meaning |
|---|---|---|
| prev_bm_RH | +1.86 | forecast night RH (best_match, mean 00-09 IST) |
| prev_bm_T | −0.78 | colder nights are foggier |
| o18_dpd | −0.71 | observed T−Td at 18 IST (°C) |
| prev_logvis | −0.45 | log10 of last night's minimum visibility (m, floored at 25) |
| prev_bm_Td | +0.34 | forecast dew point |
| o_dpd_trend3h | −0.16 | spread(18 IST) − spread(15 IST): a falling spread raises risk |
| o18_vis_km | −0.15 | 18 IST visibility, km, capped at 10 |
| o18_wind | −0.12 | 18 IST wind, kt |
| prev_bm_CC | −0.10 | forecast night total cloud cover (%) |

### Fri evening (tonight, ~3 h)
1. Check the current training code for `class_weight`/oversampling and for which Open-Meteo model is requested.
   Make sure GFS is not the source of RH or Td.
2. Add an **IEM fetch at 18:00 IST** in the evening Lambda (EventBridge cron `30 12 * * ? *` = 18:00 IST):
   - `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=VIDP&station=VIAG&data=tmpf&data=dwpf&data=sknt&data=vsby&data=wxcodes&year1=..&month1=..&day1=<yesterday>&year2=..&month2=..&day2=<today+1>&tz=Etc/UTC&format=onlycomma&missing=M&report_type=3&report_type=4`
   - This endpoint was tested here; the live, current-day call was not. It needs one call for all stations.
   - From the result, take the last report at or before 12:30 UTC and the last at or before 09:30 UTC (15 IST),
     plus the minimum visibility 18:30-04:30 UTC of last night.
   - Convert units: °F → °C, statute miles → m (× 1609.344).
   - **Never use reports after 12:30 UTC** for the evening plan.
3. Cache the Open-Meteo response in S3/DynamoDB, one call for all stretch points (comma-separated lat/lon). The
   sandbox's shared IP hit the daily limit after 7 large calls.

### Sat (main build, ~6 h)
4. Port `build_dataset.py`'s feature code into the Lambda. It is about 40 lines of pandas-free Python. Inference
   is pure stdlib (`math.exp`); no SageMaker.
5. Map stretches to stations:
   - Noida/Jewar end → VIDP. VIND (Noida airport) exists in IEM but returned no rows.
   - Mathura/Agra end → VIAG (hourly now), with fallback VIDP.
   - If the 18 IST METAR is missing, use the impute medians and show "evening obs missing" in the explanation.
6. Score per stretch with the forecast at the stretch coordinates and the observed features of its station.
   Label this as an extrapolation from airport training.
7. Use **Watch ≥ 0.22, Likely ≥ 0.38** (OOF-chosen for this model), or keep 0.28/0.60 for continuity. Either
   way, show the probability and the top 3 contributions.
8. **Live-input mismatch to note:** training used `_previous_day1` (previous day's run). At 18:00 the Lambda will
   normally get the latest run, which has a shorter lead and is somewhat more skilful (§2g). That makes the
   reported test numbers conservative, not optimistic, but it can shift calibration. Log both, and re-fit when a
   season of live runs is archived.

### Sun (verification + pitch, ~4 h)
9. Re-run `run_experiments.py` and `extra_checks.py` on the team's own data, to confirm the gain on their
   feature set. Put the §1 table and the reliability table on one slide.
10. Optional live check: score Agra for the nights since 15 Nov 2026 and compare with VIAG METAR. 17 Dec 2026
    was dense (193 m).
11. Start archiving each evening's forecast (all models) and the 18 IST METARs from now on. This is the dataset
    for next winter.

---

## 5. Corrections to the original plan, and honest pitch lines

**Corrections**
- **"Agra airport has no IEM data" is wrong.** VIAG has patchy winters (2023-24 has the most) and **reports
  hourly this winter** (32 of 32 nights since 15 Nov 2026, dense fog 17 Dec 2026). Use it as the live
  verification point for the Agra end.
- Aligarh (VIAH) and Noida/Jewar (VIND) exist in IEM but returned 0 rows.
- Thresholds 0.28/0.60 were fixed by hand. With one training winter, the Likely level at 0.60 catches only
  23-57% of fog nights across my tests. Recommend OOF-chosen thresholds (0.22 / 0.38 for the new model) and say how
  they were chosen.
- **Data sources:**
  - Pin the Open-Meteo model in the request (best_match tested best here), and never use GFS humidity.
  - Previous Runs `_previous_day1` is the honest training input. The Historical Forecast API inflates skill.
  - Open-Meteo rate limits apply per IP, so cache responses.
- **Verification:** quote CSI and ETS with bootstrap CIs, not only POD/FAR. Per-airport differences (5-39 fog
  nights each) are noise.

**What we can claim (with these tests)**
- "On a held-out airport and a held-out winter, adding the 6 pm airport observation and last night's fog cuts
  false alarms from about 48% to 42% at the same catch rate. The threat score rises from 0.46 to 0.52 (95% CI of
  the gain +0.02 to +0.09; 995 airport-nights, two winters)."
- "The model is a 9-number logistic regression that runs inside Lambda. Every alert shows its top reasons."
- "Our scores use archived day-ahead forecasts, not reanalysis." Contrast this with the reanalysis-trained
  competitor whose recall fell from 91% to 30% on real forecasts (kohra-alert metrics, per the GitHub agent).
- Benchmark context: a 21-member km-scale WRF ensemble at Delhi had FAR 0.43 at 50% probability (Parde 2022,
  abstract). Our ~0.42 FAR at Watch is in that league. Theirs is a single-airport test and ours is leave-one-airport-out;
  say so.

**What we cannot claim**
- That we would have caught the 16 Dec 2025 Mathura fog. No airport truth exists there that night, and Delhi was
  not dense.
- Per-stretch accuracy: there is no truth on the expressway, and the model is trained on airport points.
- That any gain at the Likely level is real (all inside noise).
- That calibration, ECMWF, extra derived features or boosting helped; they did not.

**Competitors found by the GitHub agent and how to differentiate**
- Competitors: UserAkku/fogline (VIDP evening LR), lakshuki63/kohra-alert (19 airports, XGBoost, Yamuna
  preset), Anmols243/whiteout, mangod12/fogline, Virtuoso-8051/Kohra-Kavach, Vaaibhavarora25/kohra-lease and
  foggate, Yashveer-dev/kohra, beastb728/FogLink.
- Differentiators:
  - (a) A control-room workflow: officer-approved speed and sign drafts, stopping-sight-distance logic, Step
    Functions human approval, patrol positioning.
  - (b) Honest verification: LOAO plus a held-out winter, bootstrap CIs, day-ahead archived inputs.
  - (c) A live Agra-end check from VIAG.
- Fogline's evening-METAR finding matches ours; credit it as independent agreement.

---

## 6. Citations for the write-up (all found by the other agents; none read in full here)

| Reference | Use | Access |
|---|---|---|
| Pithani et al. 2020, *Weather Forecasting* 35(2):739-756, doi 10.1175/WAF-D-19-0104.1 | WRF 2 km Delhi benchmark: HR 0.78, CSI 0.6; FAR 0.19 in the abstract but 0.14-0.15 in the body (inconsistent); onset error ~4 h | abstract + excerpts |
| Parde et al. 2022, *Atmosphere* 13:1608, doi 10.3390/atmos13101608 | EPS benchmark: HR 0.95, FAR 0.43, CSI 0.55 | abstract + excerpts |
| Ghude et al. 2023, *BAMS* 104(5), doi 10.1175/BAMS-D-21-0197.1 | WiFEX; rapid evening cooling before onset | abstract + excerpts |
| Kant, Kumar, Jenamani 2025, *Nat. Hazards* 121(10), doi 10.1007/s11069-025-07273-5 | Dense fog: T−Td ≤ 1 °C 75-100% of the time; winds 0-6 kt | abstract |
| Smith et al. 2024, *Commun. Earth Environ.* 5:141, doi 10.1038/s43247-024-01314-w | NWP dry bias over irrigated IGP (supports pinning the NWP source) | abstract |
| Pakkattil et al. 2025, EGU25-15225 | Jewar 25 vs IGI 15 dense-fog events (rural vs urban) | abstract, not peer-reviewed |
| Cerda Castillo 2025, arXiv:2510.21819 | Persistence of observed visibility is a top feature across sites | abstract + excerpts, preprint |
| Kneringer et al. 2019, *PAGEOPH*, doi 10.1007/s00024-018-1863-4 | Logistic regression is competitive for low-visibility forecasting | abstract |
| Vorndran et al. 2022, *AI for the Earth Systems* 1(2) | Time-ordered validation; random CV inflates fog scores | abstract |
| Ferro & Stephenson 2011, *WAF* 26(5):699-713 | Rare-event verification scores (SEDI) | abstract |
| Herman & Schumacher 2016, *WAF* 31(2):467-482, doi 10.1175/WAF-D-15-0108.1 | Statistical post-processing needs long archives | abstract |
| Data: IEM ASOS/METAR archive; Open-Meteo Previous Runs + Historical Forecast APIs (CC BY 4.0) | data sources | tested here |

---

## 7. Limitations of this test

- **The baseline is a rebuild, not the team's model.** Feature definitions (night means of 5 variables), season
  window (15 Nov-15 Feb, ≥ 8 METARs) and test-set size (509 vs 421 nights) differ. The gains are deltas against
  my baseline; they should transfer, but this must be confirmed on the team's code (step 9).
- **Small samples:** 113 fog nights in the main test, 201 in the pooled test. Only the Watch-level CSI/FAR gain
  of the obs+persistence models is outside the 95% bootstrap interval. The one-direction result was +0.069, and
  the reverse direction alone was +0.019 (inside noise). Quote the pooled +0.053 [+0.018, +0.089].
- **Hyper-parameters and feature sets were explored on the same test winter**, so there is some selection
  optimism. About 30 variants were tried. The R compact model was added after seeing that the obs features
  helped. The two-way test reduces this risk but does not remove it.
- **Open-Meteo rate limit (HTTP 429, "daily limit exceeded" on the shared IP)** stopped:
  - The VIAG Previous-Runs forecast, so there is no Agra replay. The Historical-Forecast downloads succeeded
    later on retry for every airport except VILK, and are used in `more_winters.py`.
  The PM2.5 / Air Quality host is blocked in this sandbox.
- **`_previous_day1` timing:** per Open-Meteo, it is the previous day's run. I did not verify run issue times
  hour by hour. Any error makes the inputs older (more conservative), not leakier. Observed features use only
  METARs at or before 18:00 IST on the evening before (UTC → IST +5:30 applied); persistence uses the night
  ending 10:00 IST the same day.
- **Truth is airport METAR**, not the expressway. Visibility in IEM is in statute miles, converted from Indian
  metre reports. 200 m appears as 0.12 mi (193 m); I used a threshold of ≤ 202 m.
- **The Varanasi series** merges the IEM codes VEBN and VIBN. Some Varanasi and Lucknow nights fail the coverage
  rule (VILK has 27 nights in 2024-25).
