# 05 — Round 2 accuracy results (night updates, neighbours, aerosol, more airports, regional target)

Fri 18 Dec 2026. Every number below comes from `research/experiments/round2/` code that was run here on real IEM METAR,
Open-Meteo day-ahead (`best_match`, `_previous_day1`) and Open-Meteo air-quality (CAMS) data. Protocol is the
same as round 1: logistic regression, leave-one-airport-out (LOAO), two-way (train 2024-25 → test 2025-26 and the
reverse), pooled over **995 airport-nights, 201 dense-fog nights** at VIDP, VILK, VIAR, VIJP, VEPT and VEBN. The
round-1 reference ("R compact", 9 features) reproduces exactly: Watch POD 0.82, FAR 0.42, CSI 0.52.
95% CIs come from 2000 bootstrap resamples of test dates. All airports on a date move together.

---

## 1. Executive summary

**Short answer: the data available to us cannot give a big jump in the 18:00 evening forecast. A night update can.**
- Neighbour airports, aerosol and threshold tuning gave **no gain at 18:00**. Every difference is inside noise.
- More training airports could not be tested. Outside the 6 civil airports we already use, no public archive (IEM
  or NOAA ISD) has night METARs for 2024-26. That includes Agra, Hindon, Gwalior, Bareilly and Chandigarh.
- **The 00:00 IST update is the one large, significant gain.** It reuses the evening inputs and adds the
  22:00 and 00:00 METARs. Its target is dense fog 01:00-10:00. Results:
  - **Likely-level CSI rises from 0.35 to 0.54** (Δ +0.18 [+0.11, +0.26]). Likely FAR falls from 31% to 17%.
  - **Brier score improves by 18%** (0.097 → 0.079, Δ −0.018 [−0.027, −0.009]).
  - **Watch FAR falls by 5 points** (Δ −0.049 [−0.088, −0.007]). The Watch CSI gain is +0.04 [−0.01, +0.09],
    which is borderline.
- **The 22:00 update helps only a little.** Likely CSI rises from 0.35 to 0.40 (Δ +0.048 [−0.007, +0.107]), which
  is not significant.

### Headline table (pooled two-way LOAO; Watch p ≥ 0.28, Likely p ≥ 0.60; [95% CI])

| Issue | Model | Target (IST) | Watch POD | Watch FAR | Watch CSI | Likely POD | Likely FAR | Likely CSI | Brier | AUC |
|---|---|---|---|---|---|---|---|---|---|---|
| 18:00 | R compact (round-1, reference) | 00-10 | 0.82 [0.76-0.87] | 0.42 [0.35-0.48] | 0.52 [0.46-0.57] | 0.42 [0.34-0.50] | 0.32 [0.23-0.40] | 0.35 [0.29-0.42] | 0.097 [0.081-0.111] | 0.909 |
| 18:00 | best new 18:00 variant: R + neighbours | 00-10 | 0.79 [0.72-0.85] | 0.39 [0.33-0.46] | 0.52 [0.46-0.58] | 0.43 [0.35-0.50] | 0.29 [0.20-0.38] | 0.36 [0.30-0.43] | 0.097 [0.082-0.113] | 0.909 |
| 22:00 | update: R + 22:00 METAR | 00-10 | 0.81 [0.75-0.86] | 0.42 [0.36-0.48] | 0.51 [0.45-0.56] | 0.48 [0.41-0.55] | 0.29 [0.22-0.37] | 0.40 [0.34-0.46] | 0.095 [0.079-0.110] | 0.914 |
| 18:00 | R compact, same target as the 00:00 update | 01-10 | 0.81 [0.76-0.87] | 0.42 [0.36-0.48] | 0.52 [0.46-0.57] | 0.42 [0.34-0.50] | 0.31 [0.23-0.39] | 0.35 [0.29-0.42] | 0.097 [0.082-0.112] | 0.909 |
| **00:00** | **update: R + 22:00 + 00:00 METAR** | 01-10 | **0.82 [0.77-0.87]** | **0.37 [0.30-0.43]** | **0.56 [0.50-0.61]** | **0.60 [0.53-0.66]** | **0.17 [0.11-0.23]** | **0.54 [0.48-0.59]** | **0.079 [0.066-0.092]** | **0.933** |

The 00:00 test set has 992 nights and 200 fog nights; 3 nights had too few 01-10 reports.

### Paired differences vs the 18:00 reference on the same nights and target (Δ, [95% CI])

| Variant | ΔCSI Watch | ΔFAR Watch | ΔPOD Watch | ΔCSI Likely | ΔCSI at OOF-chosen threshold | ΔBrier |
|---|---|---|---|---|---|---|
| 18:00 + neighbours | +0.006 [−0.027, +0.036] | −0.024 [−0.050, +0.002] | −0.030 [−0.074, +0.010] | +0.014 [−0.042, +0.064] | −0.005 [−0.035, +0.023] | +0.001 [−0.003, +0.005] |
| 18:00 + aerosol (PM2.5, AOD, HZ/FU) | −0.011 [−0.034, +0.012] | +0.009 [−0.011, +0.029] | −0.010 [−0.041, +0.021] | +0.004 [−0.035, +0.042] | −0.006 [−0.033, +0.021] | +0.003 [−0.000, +0.006] |
| 18:00 + neighbours + aerosol | −0.006 [−0.037, +0.024] | −0.024 [−0.048, +0.003] | **−0.055 [−0.097, −0.014]** | −0.007 [−0.064, +0.050] | +0.002 [−0.031, +0.036] | +0.004 [−0.001, +0.009] |
| 22:00 update | −0.006 [−0.042, +0.033] | +0.003 [−0.030, +0.035] | −0.010 [−0.057, +0.039] | +0.048 [−0.007, +0.107] | −0.006 [−0.051, +0.043] | −0.002 [−0.009, +0.005] |
| 22:00 update + neighbours | +0.009 [−0.032, +0.050] | −0.019 [−0.053, +0.015] | −0.015 [−0.070, +0.036] | +0.065 [−0.004, +0.130] | +0.010 [−0.035, +0.055] | −0.002 [−0.010, +0.005] |
| 00:00 update (00:00 METAR only) | +0.021 [−0.027, +0.066] | −0.029 [−0.069, +0.011] | −0.005 [−0.064, +0.053] | **+0.165 [+0.101, +0.226]** | +0.013 [−0.046, +0.071] | **−0.018 [−0.027, −0.009]** |
| 00:00 update + neighbours | −0.004 [−0.052, +0.043] | −0.020 [−0.064, +0.027] | −0.045 [−0.102, +0.014] | **+0.139 [+0.072, +0.201]** | +0.012 [−0.040, +0.066] | −0.009 [−0.018, +0.001] |
| **00:00 update, 22:00 + 00:00 METAR** | +0.040 [−0.008, +0.086] | **−0.049 [−0.088, −0.007]** | +0.005 [−0.056, +0.061] | **+0.183 [+0.110, +0.257]** | +0.016 [−0.045, +0.075] | **−0.018 [−0.027, −0.009]** |

**Consistency by test winter (00:00 update with 22:00 + 00:00 METAR, vs 18:00 reference, same target):**
- Likely CSI: 0.27 → 0.47 in 2024-25 and 0.41 → 0.58 in 2025-26.
- Watch CSI: 0.49 → 0.55 and 0.54 → 0.56.
- The Likely gain shows up in both directions.

**Delhi (VIDP) alone, Watch (41 fog nights; per-airport numbers are noisy):** CSI is 0.56 at 18:00 and 0.65 with
the 00:00 update, and FAR falls from 37% to 23%.
**Delhi replay nights:**
- 4 Jan 2026 false alarm: p = 0.48 at 18:00, 0.14 at 22:00, 0.11 at 00:00. The 22:00 update clears it.
- 30 Dec 2025 hit: p = 0.84, then 0.96, then 1.00.
- 16 Dec 2025 (no fog in Delhi): p = 0.10, then 0.07, then 0.03.

---

## 2. What helped and what did not

**1. Night updates. The 00:00 update helped; the 22:00 update helped only a little.**
- The gain comes mostly at the **Likely** level and in **probability quality** (Brier, AUC 0.909 → 0.933). At
  Watch, POD is unchanged and FAR falls by about 5 points.
- **Honesty check: part of the gain comes from fog that had already formed before the issue time.**
  - Of the 200 fog nights (01-10 target), 65 had already shown visibility ≤ 200 m between 18:00 and 00:00.
  - On the other 135 "new onset" nights, the 00:00 update catches fewer fog nights at Watch than the 18:00
    forecast: 0.73 vs 0.76.
  - On the same 135 nights it catches more at Likely: 0.44 vs 0.29.
  - So the update mostly **firms up and de-escalates** the evening call. It does not find many fog nights that the
    evening forecast missed.
- 22:00 update: 36 of 201 fog nights already had fog before 22:00. Watch POD on new-onset nights was 0.77,
  against 0.78 for the 18:00 forecast.
- The 22:00 METAR gives little beyond the 18:00 one. Fog in this region mostly forms after midnight.

**2. Neighbour-airport signal: no gain.**
- What was available: within 450 km, only the other core airports report at night (on average 1-5 neighbours
  per station at 18:00). Amritsar had about 1 neighbour reporting in 2025-26.
- 18:00 results: Watch FAR −2.4 points [−5.0, +0.2] and ΔCSI +0.006. Both are noise.
- At 00:00, adding neighbours made the model slightly worse: Watch POD −0.045 and the Brier score got worse.

**3. More training airports: not possible with public data.**
- IEM was fetched for 17 extra stations (VIDD, VIGR, VIBY, VICG, VIDN, VILD, VISP, VIPT, VEGK, VEAB, VIKO, VIBK,
  VIJO, VERB, VIKG, VEKI, VERW). In 2024-26 **none of them** reports through the night (21:00-05:00 IST),
  so none can supply an 18:00 + night-update training row with a full 00-10 label. Examples:
  - VIDD (Safdarjung): 39 reports in all of winter 2024-25.
  - Pantnagar, Ludhiana and Kushinagar: daytime only.
  - Dehradun: 05:30-20:30 IST only, 2024-25 only, and a single dense-fog report all winter.
- NOAA ISD (S3 mirror) for Agra and Ayodhya also has no night reports. Agra (VIAG) has 0 usable nights in both
  test winters.
- So the day-ahead forecast for new stations was not fetched (this saved Open-Meteo quota), and Agra cannot be a
  training or test airport.

**4. Aerosol (CAMS PM2.5, AOD, dust at 18:00; METAR HZ/FU): no gain, slightly worse.** ΔCSI −0.011
[−0.034, +0.012], ΔBrier +0.003 [−0.000, +0.006]. Haze and pollution are high on most winter evenings, so they do
not separate dense-fog nights from other nights once humidity and spread are in the model.

**5a. Regional decision: it looks better, but that is mostly a base-rate effect.**
- Agra has no archive, so the corridor proxy is "dense fog at VIDP **or** VILK". This covers 120 nights with both
  airports reporting; 48 of them were regional fog nights.
- The regional forecast is the larger of the two station probabilities. At Watch it scores CSI 0.72 [0.60, 0.83]
  (POD 0.88, FAR 0.19). Station-level CSI on the same nights is 0.60.
- The regional event happens on 40% of these nights, and CSI rises with base rate. This is not a better model; it
  is an easier question.
- The updates did not improve the regional score: 0.70-0.71.
- Use it only if the product's decision really is corridor-wide ("fog somewhere between Delhi and Agra tonight").

**5b. Threshold chosen to maximise CSI on training out-of-fold predictions: no gain.**
- 18:00: CSI 0.51 (mean threshold 0.32) against 0.52 at the fixed 0.28.
- 00:00: CSI 0.54 (mean threshold 0.41) against 0.56 at 0.28.
- The thresholds chosen on all data, which go into the JSON files, are 0.38 (18:00), 0.40 (22:00) and 0.44 (00:00).
- Keep 0.28/0.60 for continuity.

**Selection optimism.**
- 10 variants were compared on the same nights: 9 declared before the first run, and the "22:00 + 00:00 METAR"
  version of the 00:00 update, added after it.
- The best variant's small extra over the declared 00:00 model (Watch CSI 0.556 vs 0.536) should be treated as
  optimistic.
- The main conclusion does not depend on that choice. The **declared** 00:00 model already gives Likely ΔCSI
  +0.165 [+0.10, +0.23] and ΔBrier −0.018 [−0.027, −0.009]. These lower bounds sit far from zero, and the gain
  appears in both test winters.

---

## 3. Recommended product change

**"Evening plan + night updates".** Keep the 18:00 IST forecast as the plan. Re-score at 22:00, and above all at
00:00 IST, using the latest airport METARs.
- The 00:00 update is what sends or confirms **Likely** alerts. When the update falls below Watch, the product
  shows "**de-escalated**".
- Present the 22:00 run as an early check: "conditions developing / easing". Its own skill gain is not significant.
- The 00:00 update covers 01:00-10:00 IST. That is when most dense fog on the expressway affects traffic.
- Wording for drivers: "18:00 plan: Watch. 00:00 update: Likely, fog expected after 1 am."

---

## 4. Lambda implementation steps

The models are in `research/experiments/round2/model_1800.json`, `model_2200.json` and `model_0000.json`.
- Each is a logistic regression: median impute → standardise → coefficients.
- Each was trained on both winters and all 6 airports.
- Score with `z=(x-mean)/scale; p=1/(1+exp(-(intercept+Σ coef·z)))`, using `impute_median` for any missing input.
- `model_1800.json` has the same features as round 1's `model_recommended.json`.

1. **18:00 IST run** (EventBridge `cron(30 12 * * ? *)`, 12:30 UTC):
   - Open-Meteo `best_match` forecast: night means 00-09 IST of T, Td, RH and total cloud. Cache it in S3.
   - IEM METARs: the last report in (16:30, 18:00] IST, which is ≤ 12:30 UTC, and the last in (13:30, 15:00] IST,
     for the 3-hour spread trend.
   - Last night's minimum visibility, 00-10 IST.
   - Score `model_1800.json`. Store the 18:00 features. The night updates reuse them.
2. **22:00 IST run** (`cron(40 16 * * ? *)`, 16:40 UTC; this gives the 16:30 UTC METAR about 10 min to reach IEM):
   - One IEM call, with reports up to 16:30 UTC (22:00 IST) only. Compute the `o22_*` features:
     - log10 visibility in m (capped 10 km, floor 25 m);
     - T−Td;
     - change in T−Td since 18:00;
     - wind;
     - BR and FG flags;
     - cooling since 18:00;
     - lowest visibility since 18:00.
   - Score `model_2200.json`. Store the `o22_*` features.
3. **00:00 IST run** (`cron(40 18 * * ? *)`, 18:40 UTC):
   - Same as 22:00, with reports up to 18:30 UTC (00:00 IST). Compute the `o00_*` features.
   - Score `model_0000.json`. It uses the 18:00, 22:00 and 00:00 features.
   - Its target window is 01:00-10:00 IST.
4. **Never use a report after the issue time.** The filter is in UTC: issue time in IST minus 5:30.
   - If the exact 22:00 or 00:00 report is missing, use the last one within 1.5 h (training did the same).
   - Otherwise use the impute median and tag the update "obs missing".
5. **Map stretches to stations as in round 1:** VIDP for the Noida/Jewar end, VIAG with fallback VIDP for the
   Agra end.
   - VIAG reports hourly this winter, so it can feed live updates.
   - VIAG was **never** a training or test airport, so its scores are an extrapolation.
6. **Alert logic:**
   - Watch ≥ 0.28 and Likely ≥ 0.60, re-evaluated at each run.
   - Send a push only when the level changes, and log every run.
   - Show the top 3 contributions. At 00:00 these are usually current visibility, cooling since 18:00 and the
     forecast RH.
7. **Archive** every run's inputs and outputs. That gives next winter real live-latency data.

---

## 5. Honest pitch lines

- "Our 6 pm forecast is the plan, and a midnight update firms it up. On two held-out winters at held-out airports,
  the midnight update raised the 'Likely' threat score from 0.35 to 0.54 (95% CI of the gain +0.11 to +0.26).
  Likely false alarms fell from 31% to 17%, and the probability (Brier) error fell by 18%."
- "At the broader Watch level, the evening and midnight runs catch about 82% of dense-fog nights. The midnight run
  cuts Watch false alarms from 42% to 37%."
- "On 4 Jan 2026 our 6 pm Delhi forecast was a false alarm (0.48). By 10 pm the update had dropped it to 0.14."
- "We tested aerosol, neighbour airports and threshold tuning, and report that they did not help."
- Benchmark context: CSI 0.55-0.68 in published single-airport Delhi studies. Our 00:00 update scores 0.56 pooled
  over 6 airports with LOAO, and 0.65 at Delhi alone. The setups differ, so this is context, not a head-to-head.

**Do not claim:**
- That the midnight update finds many new fog events. Most of its gain is on nights where fog or near-fog has
  already started, or in firming up and clearing evening calls.
- A significant gain at 18:00 over round 1.
- Any skill at Agra or on the expressway itself. There is no truth there.
- That the regional CSI of 0.72 is a better model. It is an easier event.

---

## 6. Limitations

- **Small sample:** 201 fog nights over 2 winters at 6 airports, and 41 at Delhi. Per-airport numbers are noise.
- **Live latency is untested.** The 00:00 update assumes the 18:30 UTC METAR reaches IEM before the run.
  - Tests used archived data, so a late report in production means falling back to the 23:30 report.
  - `aviationweather.gov` METAR is a possible faster live source. It was not tested.
- **The target windows differ:** 00-10 IST for 18:00 and 22:00, and 01-10 IST for 00:00. The 00:00 numbers are
  compared with an 18:00 model scored on the same 01-10 target.
- **Selection optimism:** 10 variants on the same nights, one of them added after the first run (see §2).
- **Day-ahead forecast inputs:** training used `_previous_day1`, and live runs will use fresher forecasts (as in
  round 1).
- **Aerosol data:** the CAMS archive values may differ from what the live CAMS forecast shows at 18:00.
- **The expressway itself has no truth:** VIAG, VIAH and VIND have no usable 2024-26 night archive. Neighbour and
  extra-airport ideas were limited by data, not by the method. If the team can get IMD Safdarjung or Agra hourly
  data, those tests should be rerun.
- **Reproduce with:** `research/experiments/round2/README.md`. Results are in
  `research/experiments/data/results/round2/` (`headline.csv`, `paired_vs_reference.csv`, `per_winter.csv`,
  `per_airport.csv`, `regional.csv`, `run_log.txt`).
