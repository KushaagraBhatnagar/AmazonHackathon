# Round 3 results: tests from the improvement reports, block bootstrap, live 2026-27 holdout

Sat 19 Dec 2026. Every number below comes from `research/experiments/round3/` code run on real IEM METAR and
Open-Meteo day-ahead forecasts (`_previous_day1`). Result files are in `research/experiments/data/results/round3/`.

## 1. Short answer

- **No model change passed the adoption rule.** The three production models stay as they are: **v2-1800,
  v2-2200, v2-0000** (refitted in Round 3 from the new feature code; the coefficients are identical to Round 2).
- The new evaluation (stationary block bootstrap, calibration, economic value) and the **live 2026-27 holdout**
  confirm the Round 2 picture: the 00:00 update is the strongest model; the 18:00 plan is useful but misses
  about half of the dense-fog nights in the unseen winter so far.
- **One promising result:** wind direction at 18:00 (M3) raised the 18:00 *Likely* CSI by +0.033 (block 95% CI
  +0.007 to +0.062) with no loss elsewhere, but the declared rule judges the 18:00 run at *Watch*, where it changed
  nothing (+0.002). It is not adopted; it is the first candidate for a prospective test next winter.
- **Onset tag (P2): not adopted.** Pooled over the 6 airports, early-onset fog is still there at 09:00 more often
  (59% vs 47%), but at Delhi (the station for the expressway) the difference goes the other way (39% vs 47%,
  CI crosses zero). The tag would mislead at the station that matters.
- The training/serving gap is closed: the training table is now built with the Lambda's own feature code
  (`app/src/kohra/features.py`) and reproduces the Round 2 table exactly (995/995 nights, 0 mismatches).

## 2. Protocol

Same as Rounds 1-2: logistic regression (median impute → standardise → L2, C = 1), leave-one-airport-out, two-way
(train 2024-25 → test 2025-26 and the reverse), pooled over **995 airport-nights / 201 dense-fog nights** at VIDP,
VILK, VIAR, VIJP, VEPT, VEBN (992 / 200 for the 00:00 target, dense fog 01:00-10:00 IST).

New in Round 3:
- **Stationary block bootstrap** (Politis-Romano) over the time-ordered list of test dates, geometric block
  lengths with a mean of 5 days, 2000 draws; all airports on a date move together. Fog comes in spells of several
  days, so this gives more honest (wider) intervals than resampling single dates. The Round 2 single-date
  bootstrap is reported alongside.
- **Calibration intercept** (calibration-in-the-large) and **slope** (logistic regression of the outcome on
  logit p; 1 is ideal, below 1 means over-confident).
- **Relative Economic Value** (REV, Richardson 2000) for a user whose cost of protecting / loss avoided is 0.28
  (acts at Watch) or 0.60 (acts at Likely). 1 = perfect forecast, 0 = no better than always or never acting.
- **Live holdout**: models trained on 2024-26 scored on nights 15 Nov - 19 Dec 2026, which no model has seen.

**Variants were declared before running** (12 runs, 9 candidates; see `research/experiments/round3/README.md`).
**Adoption rule:** block-bootstrap 95% CI of ΔCSI at the run's relevant level (18:00 → Watch; 22:00 and 00:00 →
Likely) or of ΔBrier on the improving side of zero; no significant POD loss at either level; and not worse on the
live holdout (ΔBrier ≤ +0.002 and ΔCSI ≥ −0.02).

## 3. Results on the archive (pooled two-way LOAO; block-bootstrap 95% CIs)

### 3a. Absolute scores

| Run | Model | Watch POD | Watch FAR | Watch CSI | Likely CSI | Brier | AUC | Cal. intercept | Cal. slope | REV 0.28 | REV 0.60 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 18:00 | **reference v2-1800** | 0.82 | 0.42 | 0.52 [0.43, 0.58] | 0.35 [0.25, 0.43] | 0.097 [0.065, 0.130] | 0.909 | −0.09 [−0.40, 0.19] | 0.95 [0.78, 1.20] | 0.59 [0.46, 0.67] | 0.13 [−0.01, 0.26] |
| 18:00 | + pressure, 3 h change (M2) | 0.82 | 0.42 | 0.51 | 0.36 | 0.100 | 0.908 | −0.12 | 0.68 [0.41, 1.10] | 0.59 | 0.11 |
| 18:00 | + wind direction (M3) | 0.82 | 0.42 | 0.52 | 0.38 [0.29, 0.46] | 0.097 | 0.910 | −0.08 | 0.95 | 0.59 | 0.15 [0.01, 0.27] |
| 18:00 | + season sin/cos (M5) | 0.81 | 0.45 | 0.49 | 0.37 | 0.099 | 0.902 | −0.16 | 0.89 | 0.55 | 0.13 |
| 22:00 | **reference v2-2200** | 0.81 | 0.42 | 0.51 [0.41, 0.57] | 0.40 [0.31, 0.46] | 0.095 [0.067, 0.124] | 0.914 | −0.12 [−0.48, 0.21] | 0.80 [0.67, 0.98] | 0.58 [0.43, 0.65] | 0.18 [0.02, 0.30] |
| 22:00 | + pressure, 3 h change (M2) | 0.80 | 0.42 | 0.50 | 0.40 | 0.098 | 0.910 | −0.18 | 0.59 | 0.57 | 0.15 |
| 00:00 | **reference v2-0000** | 0.82 | 0.37 | 0.56 [0.47, 0.62] | 0.54 [0.45, 0.60] | 0.079 [0.055, 0.104] | 0.933 | −0.09 [−0.45, 0.27] | 0.85 [0.73, 1.01] | 0.64 [0.52, 0.71] | 0.42 [0.28, 0.51] |
| 00:00 | V7, C by nested CV (M1) | 0.79 | 0.36 | 0.55 | 0.45 | 0.082 | 0.929 | 0.01 | 1.00 [0.87, 1.21] | 0.62 | 0.34 |
| 00:00 | V7 slim (M1) | 0.82 | 0.38 | 0.55 | 0.54 | 0.078 | 0.935 | −0.14 | 0.86 | 0.62 | 0.42 |
| 00:00 | V7 compact (M1) | 0.81 | 0.37 | 0.55 | 0.53 | 0.077 | 0.937 | −0.12 | 0.84 | 0.62 | 0.41 |

UKMO visibility (M7) was tested only on the 3 airports whose UKMO archive could be downloaded (VIDP, VILK, VIAR:
486 nights, 142 fog), against the reference refitted on the same airports:

| Run | Model (3 airports) | Watch CSI | Likely CSI | Brier | Cal. slope |
|---|---|---|---|---|---|
| 18:00 | reference | 0.562 | 0.430 | 0.131 | 0.84 |
| 18:00 | + UKMO night minimum visibility | 0.555 | 0.445 | 0.131 | 0.82 |
| 22:00 | reference | 0.532 | 0.432 | 0.144 | 0.58 |
| 22:00 | + UKMO night minimum visibility | 0.532 | 0.425 | 0.146 | 0.55 |

### 3b. Paired differences vs the reference (Δ; block-bootstrap 95% CI; single-date bootstrap CI in brackets after)

| Candidate | ΔCSI Watch | ΔCSI Likely | ΔPOD Watch | ΔPOD Likely | ΔBrier | Δ cal. slope |
|---|---|---|---|---|---|---|
| 18:00 + pressure (M2) | −0.003 [−0.020, 0.018] | +0.013 [−0.005, 0.038] | 0.000 | **+0.025 [0.005, 0.052]** | +0.003 [−0.001, 0.009] {0.000, 0.007} | **−0.27 [−0.51, −0.00]** |
| 18:00 + wind direction (M3) | +0.002 [−0.014, 0.022] | **+0.033 [0.007, 0.062]** {0.003, 0.063} | +0.005 | **+0.045 [0.016, 0.077]** | 0.000 [−0.001, 0.002] | +0.00 |
| 18:00 + season (M5) | **−0.029 [−0.065, −0.001]** | +0.019 [−0.020, 0.065] | −0.010 | +0.030 | +0.003 [−0.000, 0.006] | −0.06 |
| 18:00 + UKMO vis (M7, 3 airports) | −0.007 [−0.031, 0.011] | +0.015 [0.000, 0.031] | −0.014 | +0.021 [0.000, 0.043] | −0.001 [−0.003, 0.001] | −0.01 |
| 22:00 + UKMO vis (M7, 3 airports) | 0.000 [−0.013, 0.012] | −0.008 [−0.052, 0.029] | 0.000 | −0.007 | +0.002 [−0.001, 0.005] | **−0.02 [−0.04, −0.00]** |
| 22:00 + pressure (M2) | −0.008 [−0.024, 0.006] | 0.000 [−0.014, 0.018] | −0.010 | +0.010 | +0.003 [−0.000, 0.010] | **−0.22 [−0.39, −0.00]** |
| 00:00 V7, nested-CV C (M1) | −0.009 [−0.025, 0.010] | **−0.085 [−0.134, −0.035]** | −0.035 [−0.069, 0.000] | **−0.100 [−0.160, −0.042]** | +0.003 [0.000, 0.005] | **+0.16 [0.10, 0.23]** |
| 00:00 V7 slim (M1) | −0.011 [−0.039, 0.014] | +0.009 [−0.016, 0.038] | −0.005 | +0.015 | −0.001 [−0.003, 0.001] | +0.02 |
| 00:00 V7 compact (M1) | −0.006 [−0.035, 0.016] | −0.005 [−0.031, 0.021] | −0.015 | 0.000 | −0.002 [−0.005, 0.001] {−0.004, 0.001} | −0.01 |

Bold = the block CI excludes zero. The block-bootstrap CIs are similar to or slightly wider than the single-date
ones (for example the 18:00 reference's Watch CSI: block [0.43, 0.58], Round 2 single-date [0.46, 0.57]).

What the table says:
- **M1 (00:00 regularisation).** Nested time-ordered CV picks a stronger penalty (C = 0.03-1 per fold, 0.1 on all
  data). It fixes the over-confidence (slope 0.85 → 1.00) but loses a fifth of the Likely hits (ΔPOD Likely
  −0.10): rejected. "Slim" and "compact" are as good as the reference but not better: no reason to change.
- **M2 (pressure).** No skill gain at either run; it makes the models more over-confident (slope −0.2 to −0.3).
  Rejected. Pressure at Indian airports is reported to 1 hPa and its night-time signal is mostly the daily tide.
- **M3 (wind direction).** The only candidate with a significant gain: Likely CSI +0.033 and Likely POD +0.045 at
  18:00, nothing lost. Not adopted because the declared criterion for the 18:00 run is Watch-level CSI or Brier,
  and both are unchanged; the holdout shows no difference (same hits and false alarms). Worth a prospective test.
- **M5 (season).** Hurts Watch CSI (−0.029, significant) and is worse on the holdout. Rejected.
- **M7 (UKMO visibility).** No gain at 18:00 or 22:00 on the airports where it could be tested. Rejected.
- **M4 (low cloud) and M6 (soil moisture): not testable.** Open-Meteo's previous-runs API returns only empty values
  for `cloud_cover_low_previous_day1` and `soil_moisture_0_to_1cm_previous_day1` (all models), so there is no
  honest day-ahead training data.

## 4. Live holdout: winter 2026-27 (nights 15 Nov - 19 Dec 2026, never used in training)

The Open-Meteo shared-IP daily quota ran out during Round 3, so day-ahead forecasts for the holdout could be
downloaded for **VIDP, VILK, VIAR and VIAG** only (VIJP, VEPT, VEBN: blocked). Training airports with a forecast:
**105 nights, 19 dense-fog nights** (VIAR 15, VILK 4, VIDP 0). Agra (VIAG, never trained on): 30 nights, 1 fog night.

| Run | Model | Watch hits / misses / false alarms | Likely hits / misses / false alarms | Watch CSI | Likely CSI | Brier | AUC |
|---|---|---|---|---|---|---|---|
| 18:00 | v2-1800 | 10 / 9 / 2 | 4 / 15 / 0 | 0.48 | 0.21 | 0.089 | 0.909 |
| 22:00 | v2-2200 | 9 / 10 / 4 | 6 / 13 / 1 | 0.39 | 0.30 | 0.093 | 0.898 |
| 00:00 | v2-0000 (target 01-10) | 10 / 9 / 1 | 7 / 12 / 0 | 0.50 | 0.37 | 0.081 | 0.938 |

- Ranking still holds out of sample (AUC 0.90-0.94), and false alarms are rare, but **about half of the fog
  nights were missed at Watch** (Round 2 archive POD was 0.82). All 4 Lucknow fog nights were missed by every run;
  at Amritsar 10 of 15 were caught. The holdout is small and from one region and one month, so this is a warning,
  not a verdict, but the patrol override remains essential.
- Every candidate scored within ±0.003 Brier of its reference on the holdout; none changed the Watch counts except
  the nested-C model (one more hit, one more false alarm at 00:00).
- **Agra (extrapolated):** the one fog night (17 Dec 2026, 193 m at 07:00 IST) was missed by all three runs;
  the 22:00 run gave 7 false alarms in 30 nights. Agra's hourly reports and local fog regime are different from
  the training airports; this is why its stretches carry the "extrapolated" badge.
- Delhi had no dense fog in the holdout period (35 nights), and no run raised a Watch there.

The control-room scorecard (`app/frontend/data/scorecard.json`) shows these holdout nights for VIDP and VIAG.

## 5. Onset tag validation (P2)

Archive 2012-13 to 2025-26 plus 15 Nov - 18 Dec 2026; nights with dense fog starting between 18:00 and 09:00 IST.
Early onset = first ≤ 202 m report at or before 00:00 (what the 00:00 run sees); persist = dense fog still reported
in 09:00-10:00 IST. Wilson 95% CIs; difference CI by bootstrap over dates.

| Group | Early onset: persists | Late onset: persists | Difference |
|---|---|---|---|
| 6 training airports | 268 / 458 = 0.59 [0.54, 0.63] | 512 / 1082 = 0.47 [0.44, 0.50] | +0.11 [+0.06, +0.17] |
| 6 airports, winters 2024-26 | 45 / 66 = 0.68 | 60 / 128 = 0.47 | +0.21 [+0.08, +0.34] |
| **VIDP (Delhi)** | 27 / 70 = 0.39 [0.28, 0.50] | 124 / 265 = 0.47 [0.41, 0.53] | **−0.08 [−0.21, +0.05]** |
| VIAR | 129 / 176 = 0.73 | 132 / 273 = 0.48 | +0.25 [+0.16, +0.34] |
| VILK | 61 / 114 = 0.54 | 109 / 241 = 0.45 | +0.08 [−0.02, +0.19] |
| VEBN / VEPT / VIJP | 0.56 / 0.38 / 0.57 | 0.50 / 0.39 / 0.67 | CIs cross zero |
| VIAG | 1 / 1 | 0 / 2 | too few nights |

Median time of the last dense report: 09:00 IST after early onset, 08:30 after late onset.
**Verdict: not adopted.** The pooled difference is real but driven mainly by Amritsar; at Delhi, the station
used for the Delhi-side stretches, early fog did not persist longer (the point estimate is the opposite). The
00:00 run therefore returns `onset_tag: null`.

## 6. Final decisions

| Item | Decision | Reason |
|---|---|---|
| M1 V7 nested-CV C | Not adopted | Better calibrated, but Likely CSI −0.085 and Likely POD −0.10 (significant) |
| M1 V7 slim / compact | Not adopted | No significant gain |
| M2 pressure + trend | Not adopted | No gain; calibration slope worse |
| M3 wind direction | Not adopted (candidate for next winter) | Significant Likely gain at 18:00, but no gain on the declared Watch criterion |
| M4 low cloud | Not testable | No `_previous_day1` data |
| M5 seasonal harmonics | Not adopted | Watch CSI −0.029 (significant); worse on holdout |
| M6 soil moisture | Not testable | No `_previous_day1` data |
| M7 UKMO visibility | Not adopted | No gain (tested on 3 airports) |
| M8 block bootstrap, calibration, REV | Adopted in the evaluation | Reported above; REV of the 00:00 run at Likely is 0.42 [0.28, 0.51] vs 0.13 for the 18:00 run |
| M9 live holdout | Done | Section 4 |
| P2 onset tag | Not adopted | Not confirmed at Delhi |

Final models (`app/models/`): **v2-1800, v2-2200, v2-0000**, trained on winters 2024-25 + 2025-26 at the 6
airports; the 2026-27 holdout nights were **not** added to the fit (too few, and kept clean for the scorecard).
Thresholds stay Watch 0.28 / Likely 0.60. The forecast inputs are unchanged (best_match temperature, dew point,
humidity, cloud cover); no new variables are needed.

## 7. Limitations

- The holdout covers 3 of 6 training airports and only five weeks; Delhi had no fog yet. Its CIs would be wide.
- Agra has hourly, gappy reports and was never in training; its scores are extrapolations.
- M7 could only be tested on 3 airports because the forecast download quota ran out; M4 and M6 have no data.
- The replays for 2025-26 use the airport-point forecast (VIDP) for every stretch, because the stretch-midpoint
  downloads were blocked by the same quota; each replay stretch records this in `forecast_point`.
- About 9 candidate comparisons were run; one significant result at the 5% level is close to what chance alone
  would give, which is another reason not to adopt M3 without a prospective test.
