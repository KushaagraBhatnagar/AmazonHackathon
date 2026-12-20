# Kohra Desk: Master Plan for Forecast Accuracy

Winter Hacks 2026 · Team SoftCorner · Written 18 December 2026 · Submission closes Sunday 20 December, midnight IST

This is the one document to read. It explains every version we tested, every approach, every data source and
tool, and why each decision was made. It also gives the final model, the build steps on AWS, the timeline, the
pitch and the limits. Each section points to the detailed reports and code it summarises.

---

## Contents

1. [Summary in one page](#1-summary-in-one-page)
2. [The problem and the product (recap)](#2-the-problem-and-the-product-recap)
3. [How we worked](#3-how-we-worked)
4. [Words and scores used in this document](#4-words-and-scores-used-in-this-document)
5. [Data sources: what each one is and how we used it](#5-data-sources-what-each-one-is-and-how-we-used-it)
6. [Tools and libraries](#6-tools-and-libraries)
7. [How every test was run (the protocol)](#7-how-every-test-was-run-the-protocol)
8. [Version history: every model we tried](#8-version-history-every-model-we-tried)
9. [What worked, what did not, and why](#9-what-worked-what-did-not-and-why)
10. [The final models](#10-the-final-models)
11. [The final product design](#11-the-final-product-design)
12. [Building it on AWS, step by step](#12-building-it-on-aws-step-by-step)
13. [Timeline and roles until Sunday](#13-timeline-and-roles-until-sunday)
14. [Corrections to the original plan PDF](#14-corrections-to-the-original-plan-pdf)
15. [Pitch, demo video and judge questions](#15-pitch-demo-video-and-judge-questions)
16. [Competitors and how we are different](#16-competitors-and-how-we-are-different)
17. [Research to cite](#17-research-to-cite)
18. [Limits and what we must not claim](#18-limits-and-what-we-must-not-claim)
19. [After the hackathon](#19-after-the-hackathon)
20. [File map and how to reproduce](#20-file-map-and-how-to-reproduce)

---

## 1. Summary in one page

**Where we started.** The original plan's model caught 82% of dense-fog nights, but 46% of its alerts were
false. It missed the 16 December 2025 Mathura crash night.

**What we did.** We researched three tracks (papers, web data, GitHub projects). We then rebuilt the model from
real data and ran two rounds of tests: 15+ variants in round 1 and 10 in round 2. Every gain was checked with
bootstrap confidence intervals, so we know which gains are real and which are noise.

**What we found.**

| Version | When it runs | Watch CSI | Watch false alerts | Likely CSI | Likely false alerts | Brier (lower is better) |
|---|---|---|---|---|---|---|
| V1 baseline (rebuild of the original model) | 18:00 | 0.46 | 48% | – | – | 0.104 |
| **V2 "R compact"** (adds the 6 pm airport report and last night's fog) | 18:00 | **0.52** | **42%** | 0.35 | 31% | 0.097 |
| **V7 midnight update** (V2 plus the 22:00 and 00:00 airport reports) | 00:00 | **0.56** | **37%** | **0.54** | **17%** | **0.079** |

All rows: two winters, six airports, each airport left out of training when it is tested. 995 airport-nights,
201 dense-fog nights. The V2 and V7 Likely figures are scored on the same 01:00–10:00 target, so they compare
fairly. V1's Likely figures were scored on a different target in round 1 and are not comparable, so they are
left out of this table (see §8.1).

**Three things to remember:**
1. **The evening forecast (18:00) improved, but only modestly.** Adding the 6 pm airport report and last night's
   visibility cut false alerts from 48% to 42%. CSI went from 0.46 to 0.52 (95% CI of the gain: +0.018 to +0.089).
   This is real, but it is not a big jump. Nothing else we tried improved the 6 pm forecast.
2. **The big gain comes from a midnight update.** Re-scoring at 00:00 with the latest airport reports lifts the
   Likely-level CSI from 0.35 to 0.54 (+0.18, CI +0.11 to +0.26) and halves Likely false alerts (31% → 17%).
   This holds in both test winters.
3. **The product becomes: an 18:00 plan, a 22:00 check and a 00:00 update, plus the live override.** The plan
   prepares the team, the midnight update confirms or cancels, and a live patrol report and an officer's
   approval change the speed. The AWS design needs only two more scheduled runs.

**What did not help (and we can say so openly):** pollution data (PM2.5), neighbouring airports, ECMWF or GFS
forecasts instead of `best_match`, calibration, extra forecast features, more training winters, boosted trees,
class weights. Class weights made things clearly worse.

---

## 2. The problem and the product (recap)

- India recorded 34,266 accidents in fog and mist in 2023, and they killed 14,617 people. Uttar Pradesh had 30% of
  those deaths (MoRTH, Road Accidents in India 2023).
- On 16 December 2025, 13 people died in a fog pile-up near milestone 127 of the Yamuna Expressway, in Mathura.
- Expressways use fixed winter speed caps (for example 60 km/h for cars at night). In 50 m visibility a car at
  60 km/h needs about 82 m to stop, so the cap is too fast in dense fog and needlessly slow on clear nights.

**Kohra Desk** gives highway control rooms:
- an **evening fog plan** for each stretch, with a Watch or Likely level, a draft speed and sign text, and a patrol
  position;
- a **live response**: a patrol or camera reports visibility, the tool works out a safe speed with the
  stopping-distance formula, and the officer approves before any driver sees it.

**Design rule (unchanged):** *the forecast prepares, a live signal activates, an officer approves.* The
forecast never changes a speed limit on its own.

**Safe-speed formula (unchanged):** stopping distance (m) = 0.278 × V × 2.5 + V² ÷ (254 × f), with f = 0.35 for
a dry road and 0.25 for a wet road or heavy vehicles. Below 50 m, follow the existing rule: stop or convoy.
Research supports keeping the "stop/convoy" rule at very low visibility. On the Netherlands A16, posted speed
limits below 35 m visibility were linked to drivers going faster than without a sign (about 60 vs 29 km/h), so
below 50 m a "stop/convoy" message is better than a number.

---

## 3. How we worked

The work ran as research tracks, then a combined plan, then testing:

| Step | What it did | Output |
|---|---|---|
| Research track 1: papers | Read abstracts and excerpts of about 30 papers on fog forecasting, Indian fog, rare-event scoring and fog speed limits | `01-papers.md` |
| Research track 2: web data and solutions | Checked datasets and APIs, ran live data tests, surveyed fog-warning systems in the US, Netherlands, China and India | `02-web-datasets.md` |
| Research track 3: GitHub | Read about 24 repos, including several competing Winter Hacks teams, and tested a scoring script | `03-github.md` |
| Round 1: plan and test | Rebuilt the baseline from real data; tested every idea from the three tracks | `04-final-plan.md`, `experiments/` |
| Round 2: bigger gains | Tested night updates, neighbour airports, pollution data, more airports, regional target | `05-round2-results.md`, `experiments/round2/` |

One honest note: full-text papers could not be opened from our test environment, so the paper findings come
from abstracts and excerpts. Every number in this document comes from code we ran on real data.

---

## 4. Words and scores used in this document

| Term | Meaning in plain words |
|---|---|
| **Dense fog night** | Any airport report with visibility ≤ 200 m between 00:00 and 10:00 IST |
| **METAR** | The standard weather report airports send every 30–60 minutes: visibility, temperature, dew point, wind, weather codes |
| **Weather codes BR / FG / HZ / FU** | Mist / fog / haze / smoke, as written in a METAR |
| **T, Td, T−Td (dew-point depression)** | Air temperature, dew-point temperature, and the gap between them. Fog forms when the gap closes to about 0–1 °C |
| **RH** | Relative humidity |
| **Day-ahead forecast** | A weather model forecast made the day before. We used Open-Meteo's archived "previous day" runs, so tests are honest about what was known in advance |
| **`best_match`** | Open-Meteo's default blend that picks the best model for each place |
| **Watch / Likely** | Our two alert levels. Watch = probability ≥ 0.28, Likely = probability ≥ 0.60 |
| **POD (hit rate)** | Share of fog nights we flagged. "We caught 82%" |
| **FAR (false alarm ratio)** | Share of our alerts that turned out to be clear nights. "42% of alerts were false" |
| **CSI (threat score)** | Hits ÷ (hits + misses + false alarms). One number that punishes both misses and false alarms. 1 is perfect, 0 is useless |
| **Brier score** | Average squared error of the probability. Lower is better. It checks whether "0.7" really means about 7 in 10 |
| **AUC** | How well the score ranks fog nights above clear nights, whatever the threshold. 0.5 = coin toss, 1 = perfect |
| **LOAO (leave-one-airport-out)** | Each airport is tested by a model that never saw it in training. This copies the real situation: the expressway has no training data of its own |
| **Two-way test** | Train on winter 2024-25 and test on 2025-26, then swap. Both results are pooled. This guards against one lucky winter |
| **Bootstrap 95% CI** | We resample the test nights 2,000 times. If the confidence interval of a gain stays above zero, the gain is real; if it crosses zero, it may be noise |
| **Ablation** | Adding or removing one change at a time to see what each change does on its own |

---

## 5. Data sources: what each one is and how we used it

| Source | What it gives | How we used it | Access and licence | Status |
|---|---|---|---|---|
| **Iowa Environmental Mesonet (IEM) ASOS/METAR archive** (`mesonet.agron.iastate.edu`) | Every METAR from Indian airports, back to 2012 for the main ones | **Truth** (was there dense fog?) and **observed features** (6 pm, 10 pm and midnight reports, last night's minimum visibility) | Free, no key | Used, works |
| **Open-Meteo Previous Runs API** (`previous-runs-api.open-meteo.com`) | Archived forecasts as they were issued one day earlier (`_previous_day1`) | **Main forecast inputs**: T, Td, RH, wind, cloud for the night, from `best_match`, ECMWF and GFS | Free, CC BY 4.0, credit Open-Meteo. Shared daily limit: cache every reply | Used, works; archive starts around 2024 |
| **Open-Meteo Historical Forecast API** (`historical-forecast-api.open-meteo.com`) | Stitched short-lead forecasts, back to Nov 2022 | Test of "more training winters" | Same | Used. It overstates skill compared with true day-ahead data, so it is not used for headline numbers |
| **Open-Meteo Air Quality API** (`air-quality-api.open-meteo.com`) | CAMS PM2.5, PM10, aerosol optical depth, dust | Pollution feature test (round 2) | Same | Used: no gain |
| **NOAA ISD global hourly** (NOAA site and AWS S3 mirror) | Hourly station reports | Checked Agra and Ayodhya for night data | Free | Checked: no usable night reports |
| **OpenStreetMap** | Road geometry, rivers and canals | Stretch map in the app; possible fog-hotspot hints near water | ODbL, needs attribution | Not used in the model |
| **MoRTH "Road Accidents in India 2023"** | Fog crash statistics | Problem statement | Official PDF | Used for numbers in §2 |
| **IMD / IITM fog products, MOSDAC INSAT-3D/3DR** | Official fog forecasts and satellite fog maps | Recommended as extra inputs and as demo visuals later | Registration needed for some | Not used (time) |

**Airports used for training and testing:** Delhi (VIDP), Lucknow (VILK), Amritsar (VIAR), Jaipur (VIJP),
Patna (VEPT), Varanasi (VEBN/VIBN). These six report through the night.

**Agra (VIAG):** it reports hourly this winter (32 of 32 nights since 15 Nov 2026; 17 Dec 2026 was dense, 193 m),
but it has almost no data for the 2024-25 and 2025-26 test winters. So it can feed live updates, but it could not
be used for training or testing.

**17 other North-India stations** were checked (Safdarjung, Gwalior, Bareilly, Chandigarh, Dehradun, Ludhiana,
Pantnagar, Kushinagar and others). None reports through the night in 2024–26, so none could be added.

---

## 6. Tools and libraries

| Tool | Used for |
|---|---|
| Python 3, pandas, NumPy | Data download, cleaning, building one row per airport-night |
| scikit-learn `LogisticRegression` | The model (all final versions) |
| scikit-learn `HistGradientBoostingClassifier` | Check whether a boosted-tree model beats logistic regression (it did not) |
| scikit-learn Platt and isotonic calibration | Calibration test (no gain) |
| Paired bootstrap (own code, 2,000 resamples of test dates) | Confidence intervals for every difference |
| curl / IEM and Open-Meteo HTTP APIs | Data fetching, every reply cached to disk |
| JSON model files | Exporting the trained model so AWS Lambda can score it with plain Python (`math.exp`) and no ML library |

---

## 7. How every test was run (the protocol)

1. **Season:** 15 November to 15 February, the fog season. A night is kept only if it has at least 8 visibility
   reports between 00:00 and 10:00 IST.
2. **Label:** dense fog = lowest visibility ≤ 202 m. IEM stores visibility in statute miles, so an Indian "200 m"
   report appears as 0.12 mi = 193 m, and the threshold has a small margin.
3. **No peeking into the future:** a feature is used only if it was available at the issue time. The 18:00 model
   uses reports up to 18:00 IST on the evening before. The 22:00 and 00:00 updates use reports up to their own
   time. IEM is in UTC, and IST = UTC + 5:30; this was checked in code.
4. **Honest forecasts:** forecast inputs are the archived day-ahead runs (`_previous_day1`), not later reanalysis.
   A competing project lost most of its skill because of this mistake (§16).
5. **Leave-one-airport-out:** each airport is scored by a model trained on the other five.
6. **Two-way:** train 2024-25 → test 2025-26, and train 2025-26 → test 2024-25. Both are pooled: 995
   airport-nights, 201 dense-fog nights.
7. **Paired bootstrap:** every variant is compared with its reference on the same nights. All airports on a
   resampled date move together, so the intervals are not too narrow.
8. **Thresholds:** Watch 0.28 and Likely 0.60 for comparability. Tuned thresholds were chosen only on training
   (out-of-fold) predictions, never on the test winter.

---

## 8. Version history: every model we tried

Each version lists what it is, why we tried it, the result and the verdict. Unless stated, results are at the
Watch level.

### 8.0 Original team model (from the plan PDF)

- **What:** a simple logistic regression on day-ahead Open-Meteo T, Td, RH, wind and cloud. Trained on winter
  2024-25, tested on 2025-26, leaving one airport out.
- **Result (team's own test, 421 nights, 114 fog):** caught 82%, 46% false. At Likely: caught 62%, 33% false.
- **Problem:** its calibration table was flat in the middle (22% vs 26%), which suggests class weights or
  resampling in the training code.

### 8.1 V1: rebuilt baseline (reference for round 1)

- **What:** the same idea, rebuilt from scratch: logistic regression on `best_match` night means (00–09 IST) of T,
  Td, RH, wind and cloud.
- **Why:** the team's code was not available, so we needed our own reference to measure every change against.
- **Result:**
  - One-way, the same test as the PDF (509 nights, 113 fog): caught 90%, 50% false, CSI 0.47. Delhi
    86% / 45% (the PDF had 86% / 42%), so the rebuild matches well.
  - Two-way pooled (995 nights): caught 80%, 48% false, CSI 0.46, Brier 0.104.
- **Verdict:** a faithful stand-in for the team's model.

### 8.2 V1w: baseline with class weights (`class_weight='balanced'`)

- **Why:** to check the suspicion from 8.0.
- **Result:** false alerts rose to 64%, CSI fell to 0.35, and the Brier score almost doubled (0.109 → 0.184). The
  CSI loss was −0.12, clearly outside noise.
- **Verdict:** **do not use class weights or oversampling.** If the team's code has them, removing them is a free fix.

### 8.3 Round 1: one change at a time (one-way test, 2024-25 → 2025-26)

| # | Change added to the baseline | Why we tried it | Watch caught / false / CSI | Change in CSI [95% CI] | Verdict |
|---|---|---|---|---|---|
| 1 | **6 pm airport report**: visibility, T−Td, 3-hour change in T−Td, wind, mist/haze/fog flag | All three research tracks ranked it first; weather models are too dry over the Gangetic plain, and the real evening air shows it | 87% / 43% / 0.53 | **+0.052 [+0.006, +0.097]** | **Works** |
| 1b | **Persistence**: was last night foggy, and last night's lowest visibility | Fog often repeats on following nights | 86% / 46% / 0.50 | +0.026 [−0.015, +0.070] | Small alone |
| 1c | 1 + 1b together | | 85% / 41% / 0.54 | **+0.062 [+0.011, +0.112]** | **Works** |
| **R** | **"R compact"**: forecast T, Td, RH, cloud + 6 pm T−Td, wind, 3-h trend, visibility + last night's visibility. 9 inputs | Keep only the useful inputs, so the model is smaller and easier to explain | **88% / 42% / 0.54** | **+0.069 [+0.021, +0.118]** | **Best. Becomes V2** |
| 1d | 1c + "observed minus forecast" gap in T−Td | A humidity correction suggested by the papers | 84% / 42% / 0.52 | +0.050 | No extra gain |
| 2 | Physics features from the forecast: lowest T−Td overnight, hours with RH ≥ 95%, night wind, cooling, night cloud | Radiation-fog physics from the papers and GitHub repos | 84% / 51% / 0.45 | −0.026 (noise) | No gain |
| 3a | ECMWF instead of `best_match` | The web track found GFS far too dry, so ECMWF might be better | 78% / 51% / 0.43 | −0.047 (noise) | Worse |
| 3b | GFS instead of `best_match` | Check | 50% / 67% / 0.24 | **−0.230** | **Much worse: GFS night RH at Delhi averages only 35%** |
| 3d | ECMWF + `best_match` (two models together) | Model agreement as a signal | 86% / 50% / 0.46 | −0.013 | No gain |
| 4 | Platt calibration | Make probabilities more honest | 88% / 48% / 0.49 | +0.013 (noise) | No gain; the model is already calibrated |
| 4b | Isotonic calibration | Same | 80% / 46% / 0.47 | −0.003 | No gain |
| C1 | Everything together (raw + physics + observed + persistence) | Kitchen-sink check | 83% / 41% / 0.53 | +0.057 | No better than R, more complex |
| 6 | Gradient boosting (depth 3) on C1 features | Does a stronger model help? | 75% / 43% / 0.48 | +0.006 | No gain, worse Brier. Keep logistic regression |
| – | Observed reports + persistence only (no forecast at all) | Is the forecast needed? | 55% / 44% / 0.39 | −0.089 | Forecast is needed |
| – | Persistence only | Simplest possible rule | 49% / 44% / 0.35 | −0.122 | Weak |
| 5b | Observed + persistence model trained on **13 winters** (2012–2025) | More data usually helps | 58% / 45% / 0.39 (vs 0.39 with 1 winter) | +0.004 | No gain |

### 8.4 V2: "R compact", the new evening model

- **What:** the 9-input logistic regression from row R above, retrained on both winters.
- **Two-way pooled result:** caught 82%, 42% false, CSI 0.52, Brier 0.097, AUC 0.91.
- **Against V1 on the same nights:** CSI +0.053 [+0.018, +0.089]; false alerts −5.9 points [−9.5, −2.5]; Brier
  −0.007 [−0.013, −0.001]. All three are outside noise.
- **Honest note:** in the reverse direction alone (train 2025-26, test 2024-25) the gain was only +0.019, inside
  noise. The pooled number is the one to quote.

### 8.5 V2t: tuned thresholds

- **What:** Watch and Likely cut-offs chosen on training out-of-fold predictions only.
- **Result:** when the Watch level is matched to catch about 92% of fog nights, false alerts fall from 57% to 48%
  (CSI +0.080 [+0.044, +0.118]). Retrained on both winters, the chosen cut-offs are **Watch 0.22, Likely 0.38**.
- **Round 2 check:** cut-offs that maximise CSI gave no extra gain (0.51 vs 0.52).
- **Verdict:** either keep 0.28/0.60 for continuity, or use 0.22/0.38 and say how they were chosen. Thresholds
  drift a lot between winters when the model is trained on one winter (baseline catch rate was 90% one way and
  66% the other), which is another reason to train on both.

### 8.6 V3: more training winters (2022-23 and 2023-24 added)

- **What:** V2 trained on stitched Historical Forecast inputs for 2022-23 and 2023-24, plus day-ahead 2024-25;
  tested on 2025-26. Lucknow had no historical file.
- **Result:** caught 81%, 39% false, CSI 0.53, against 0.54 with one winter: −0.011 [−0.054, +0.030]. Brier
  0.106 → 0.102, within noise.
- **Why it did not help:** stitched short-lead forecasts are better than real day-ahead forecasts (single-input
  AUC 0.84 → 0.90 for ECMWF RH at Delhi). Mixing them shifts the thresholds instead of adding skill.
- **Verdict:** no gain. The real fix is to start archiving our own day-ahead forecasts every evening.

### 8.7 Round 2: V4 to V8

All compared with V2 on the same nights and folds, two-way pooled.

| Version | What it adds | Why we tried it | Result | Verdict |
|---|---|---|---|---|
| **V4** neighbours at 18:00 | Reports from other airports within 450 km at 18:00: share with visibility ≤ 1 km, lowest visibility, lowest T−Td, share with mist or fog | Fog spreads across the plain, so a foggy neighbour should warn us | CSI +0.006 [−0.027, +0.036]; false alerts −2.4 points (noise) | No gain. Only 1–5 neighbours report at night, too few |
| **V5** pollution | CAMS PM2.5, aerosol optical depth and dust at 18:00, plus METAR haze/smoke codes | Pollution particles help Gangetic-plain fog form | CSI −0.011 [−0.034, +0.012]; Brier slightly worse | No gain. Haze is high on almost every winter evening, so it does not separate fog nights once humidity is known |
| V4 + V5 | Both | | Caught 5.5 points fewer fog nights | Worse |
| **V6** 22:00 update | V2 + the 22:00 report: visibility, T−Td and its change since 18:00, wind, mist and fog flags, cooling since 18:00, lowest visibility since 18:00 | Closer to the fog, the picture is clearer | Watch CSI 0.51; Likely CSI 0.35 → 0.40 (+0.048 [−0.007, +0.107]) | Small, not significant. Most fog here forms after midnight |
| V6 + neighbours | | | Likely +0.065 [−0.004, +0.130] | Not significant |
| **V7a** 00:00 update (declared before the run) | V2 + the 00:00 report | Same idea, closer still | **Likely CSI +0.165 [+0.10, +0.23]**; Brier −0.018 [−0.027, −0.009] | **Works** |
| **V7** 00:00 update, final | V2 + the 22:00 **and** 00:00 reports (the night trajectory) | Use how the night is changing, not just one snapshot | **Watch CSI 0.56, false alerts 37%; Likely CSI 0.54 (+0.183 [+0.110, +0.257]), Likely false alerts 17%; Brier 0.079; AUC 0.933** | **Works. Best model** |
| V7 + neighbours | | | Likely +0.139, but Watch caught 4.5 points fewer | Worse than V7 |
| **V8** regional decision | Alert if Delhi **or** Lucknow will have fog (Agra had no data) | The control room's real question is "fog anywhere on the corridor tonight?" | CSI 0.72 vs 0.60 for single stations on the same 120 nights | Looks better, but only because the event is more common (40% of nights). Not a better model. Use only if the decision really is corridor-wide |
| More airports | 17 extra IEM stations plus NOAA ISD for Agra and Ayodhya | More training data | Could not be tested: none has night reports in 2024–26 | Blocked by data |

**Where the midnight gain comes from (important for honesty):**
- On 65 of the 200 fog nights, visibility had already fallen to ≤ 200 m between 18:00 and 00:00. The update
  sees this.
- On the other 135 "new onset" nights, the midnight update catches about the same share at Watch as the 6 pm
  forecast (73% vs 76%) but many more at Likely (44% vs 29%).
- So the update mostly **confirms or cancels the evening call**. It does not find many fog nights that the
  evening plan missed.
- It works in both test winters: Likely CSI 0.27 → 0.47 in 2024-25 and 0.41 → 0.58 in 2025-26.
- Delhi alone (41 fog nights, noisy): Watch CSI 0.56 → 0.65, false alerts 37% → 23%.

**Selection honesty:** round 2 compared 10 variants on the same nights. The final V7 was added after the first
run. The version declared in advance (V7a) already gives Likely +0.165 with a lower bound far from zero, so the
conclusion does not depend on that choice.

### 8.8 Replay of the three nights in the plan PDF (Delhi; Delhi held out of training)

| Night | What really happened at Delhi | V1 at 18:00 | V2 at 18:00 | V6 at 22:00 | V7 at 00:00 |
|---|---|---|---|---|---|
| 30 Dec 2025 (hit) | 48 m | 0.76 Likely | 0.84 Likely | 0.96 | 1.00 |
| 4 Jan 2026 (false alarm) | 1,304 m, no fog | 0.67 Likely | 0.48 Watch | **0.14 (cleared)** | 0.11 |
| 16 Dec 2025 (Mathura crash) | 595 m, not dense at Delhi | 0.03 | 0.10 | 0.07 | 0.03 |

The 16 Dec night **cannot be tested**: Delhi did not have dense fog, and Agra had no reports that night. Only a
live patrol report, which the product already has, can cover sudden local fog like this.

---

## 9. What worked, what did not, and why

**Worked:**
1. **Observed airport reports.** They show the real air near the ground, and fix the dry bias of weather models
   over the irrigated Gangetic plain (Smith 2024). This is the source of every gain we measured.
2. **Last night's visibility.** Fog repeats on following nights; the persistence-of-visibility finding also
   appears in the 2025 airport-transfer paper.
3. **Updating closer to the fog (00:00).** Day-ahead weather models get fog onset time wrong by hours (about 4 h
   even for a 2 km model, Pithani 2020). Fresh observations beat any day-ahead input.
4. **Keeping logistic regression with no class weights.** It is already calibrated, explainable and tiny.

**Did not work, and the likely reason:**
- **Extra physics features from the forecast:** the night means already carry the same signal, and 200 fog nights
  are too few to learn more.
- **ECMWF / GFS instead of `best_match`:** `best_match` was best here; GFS is far too dry at night.
- **Calibration:** not needed; the model was already calibrated.
- **More winters:** older inputs are a different kind of forecast (stitched short-lead), not true day-ahead data.
- **Boosted trees:** not enough data; they overfit and worsen the Brier score.
- **Pollution:** high on nearly every winter evening, so it adds nothing once humidity is known.
- **Neighbours:** too few airports report through the night.
- **More airports:** no public night data for 2024–26.

**The honest ceiling:** published Delhi studies reach CSI 0.55–0.68, on a single airport with expensive
high-resolution models. Our midnight update reaches 0.56 pooled over six airports tested on airports it never
saw, and 0.65 at Delhi alone. The setups differ, so this is context, not a head-to-head comparison. For the 6 pm
forecast, a bigger jump needs data that does not exist publicly yet (stations on the expressway, archived
day-ahead forecasts over many winters).

---

## 10. The final models

Three JSON files in `research/experiments/round2/`. All are logistic regression trained on both winters and all
six airports. They need no ML library to score:

```
for each feature i:  x_i = value, or impute_median_i if missing
                     z_i = (x_i - mean_i) / scale_i
p = 1 / (1 + exp(-(intercept + sum(coef_i * z_i))))
```

The "top reasons" shown to the officer are the three features with the largest `coef_i × z_i`.

### 10.1 `model_1800.json`: evening plan (V2), 9 inputs, target 00:00–10:00 IST

| Input | Source | Weight | Meaning |
|---|---|---|---|
| `prev_bm_RH` | Open-Meteo `best_match` forecast | +1.86 | Night humidity; the strongest input |
| `prev_bm_T` | forecast | −0.78 | Colder nights are foggier |
| `o18_dpd` | 6 pm METAR | −0.71 | Observed T−Td at 6 pm; a small gap means fog is near |
| `prev_logvis` | last night's METARs | −0.45 | log10 of last night's lowest visibility; low means fog may repeat |
| `prev_bm_Td` | forecast | +0.34 | Forecast dew point |
| `o_dpd_trend3h` | 3 pm and 6 pm METARs | −0.16 | Is the T−Td gap closing since 3 pm? |
| `o18_vis_km` | 6 pm METAR | −0.15 | Evening visibility (capped at 10 km) |
| `o18_wind` | 6 pm METAR | −0.12 | Calm evenings are foggier |
| `prev_bm_CC` | forecast | −0.10 | Clear skies let the ground cool faster |

Intercept −2.98. Weights are on the standardised scale, so they can be compared with each other.

### 10.2 `model_2200.json`: 22:00 check (V6), 17 inputs, target 00:00–10:00 IST

The 9 evening inputs plus: `o22_logvis` (10 pm visibility), `o22_dpd` (10 pm T−Td, weight −1.07, the strongest
new input), `o22_dpd_tr` (T−Td change since 6 pm), `o22_wind`, `o22_br`, `o22_fg` (mist and fog flags),
`o22_cool` (temperature drop since 6 pm, +0.75), `o22_minlogvis` (lowest visibility since 6 pm).

### 10.3 `model_0000.json`: midnight update (V7), 25 inputs, target 01:00–10:00 IST

The 17 inputs above plus the same eight at 00:00: `o00_logvis` (midnight visibility, weight −2.05, by far the
strongest), `o00_dpd` (−0.52), `o00_dpd_tr`, `o00_wind`, `o00_br` (+0.50), `o00_fg` (+0.41), `o00_cool` (+0.85),
`o00_minlogvis` (−0.71).

Because 22:00 and 00:00 inputs are strongly correlated, individual weights in this model are less meaningful
than in the evening model. Use them for "top reasons", but do not read too much into each sign.

### 10.4 Alert levels

| Level | Probability | Used at | Action |
|---|---|---|---|
| Clear | < 0.28 | all runs | Nothing |
| **Watch** | ≥ 0.28 | 18:00, 22:00 | Prepare: brief staff, draft speed and sign, choose patrol position |
| **Likely** | ≥ 0.60 | mainly 00:00 | Pre-position patrol, have sign text ready for approval |
| De-escalated | was Watch/Likely, now < 0.28 | 22:00, 00:00 | Stand down, logged |
| **Live fog** | patrol/camera reports visibility | any time | Safe speed proposal → officer approves → sign |

Alternative cut-offs chosen on training data: 0.22 / 0.38 for the evening model (see §8.5). Pick one set and state
it in the writeup.

---

## 11. The final product design

```
18:00  EVENING PLAN   forecast + 6 pm airport report + last night  → Watch / Likely per stretch
                       (prepares people; never changes a limit)
22:00  NIGHT CHECK    + 10 pm airport report                        → "developing" / "easing"
00:00  MIDNIGHT UPDATE + midnight airport report                    → confirms Likely, or de-escalates
ANY    LIVE RESPONSE  patrol or camera visibility report            → safe speed → officer approves → sign
10:00  SCORECARD      compare the night's alerts with airport truth → hits, misses, false alarms (public)
```

**Stretch to station mapping:**
- Greater Noida and Jewar end → Delhi (VIDP).
- Mathura and Agra end → Agra (VIAG), which reports hourly this winter, with Delhi as fallback.
- Label Agra scores as an extrapolation: Agra was never a training or test airport. In the 91 winter nights
  where both had data, Agra and Delhi agreed on only part of the fog nights (12 of 18 Agra fog nights; Delhi had
  fog on 17 nights when Agra did not), so Delhi is only a partial stand-in.

**Screen changes from the PDF sketch:**
- Show the run time next to each score: "18:00 plan: Watch 0.45 → 00:00 update: Likely 0.81".
- Show the top 3 reasons in plain words, for example "6 pm humidity gap only 2 °C", "last night foggy",
  "visibility down to 800 m by midnight".
- Show "de-escalated" in grey when an update clears a stretch. This is how the 4 Jan false alarm would have been
  handled.
- Keep the scorecard honest: hits, misses and false alarms, including the 16 Dec miss.

---

## 12. Building it on AWS, step by step

The architecture from the PDF stays the same: EventBridge, Lambda, API Gateway, Step Functions (officer
approval), DynamoDB, Bedrock Nova Lite (sign text only), Amplify, SNS. Only two extra schedules are added. Cost
stays under $10.

### 12.1 Schedules (EventBridge Scheduler, times in UTC)

| Run | IST | Cron (UTC) | Notes |
|---|---|---|---|
| Evening plan | 18:00 | `cron(30 12 * * ? *)` | Uses reports up to 12:30 UTC only |
| Night check | 22:00 | `cron(40 16 * * ? *)` | 10 min after 16:30 UTC so the report reaches IEM |
| Midnight update | 00:00 | `cron(40 18 * * ? *)` | Same, for the 18:30 UTC report |
| Scorecard | 10:00 | `cron(30 4 * * ? *)` | Truth from the night's reports |

### 12.2 Lambda: evening plan (18:00)

1. **Forecast:** one Open-Meteo call for all stretch points (comma-separated latitudes and longitudes), model
   pinned to `best_match`, hourly T, Td, RH and total cloud. Take the 00:00–09:00 IST mean for the night. Cache
   the reply in S3 or DynamoDB, because Open-Meteo has a daily limit per IP.
2. **Airport reports:** one IEM call for VIDP and VIAG covering yesterday and today:
   `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=VIDP&station=VIAG&data=tmpf&data=dwpf&data=sknt&data=vsby&data=wxcodes&year1=..&month1=..&day1=<yesterday>&year2=..&month2=..&day2=<tomorrow>&tz=Etc/UTC&format=onlycomma&missing=M&report_type=3&report_type=4`
3. **Features:** the last report at or before 12:30 UTC (18:00 IST) and the last at or before 09:30 UTC
   (15:00 IST) for the trend; last night's lowest visibility between 18:30 and 04:30 UTC. Convert °F → °C and
   miles → metres (× 1609.344). **Never use a report after the issue time.**
4. **Score** with `model_1800.json`. If an input is missing, use its `impute_median` and tag the stretch "evening
   report missing".
5. **Write** to DynamoDB: stretch, run time, probability, level, top 3 reasons, all inputs (the night runs reuse them).
6. **Draft** speed and sign text: the speed from the formula for the worst case still allowed (50 m), the sign
   text from Bedrock. Nothing is sent without approval.

### 12.3 Lambda: night check (22:00) and midnight update (00:00)

1. Load the evening inputs from DynamoDB.
2. One IEM call, with reports up to the issue time only (16:30 UTC or 18:30 UTC). If the exact report is missing,
   use the last one within 1.5 hours; otherwise impute and tag "report missing".
3. Compute: log10 visibility (metres, capped at 10 km, floored at 25 m), T−Td, its change since 18:00, wind,
   mist and fog flags, temperature drop since 18:00, lowest visibility since 18:00.
4. Score with `model_2200.json` or `model_0000.json`.
5. If the level changes, send one SNS notification to the control room ("Mathura: Watch → Likely" or
   "Jewar: de-escalated"). Log every run.

### 12.4 Live response (unchanged from the PDF)

Patrol web form → API Gateway → Lambda → safe-speed formula → Step Functions waits for the officer → approved
sign text and speed → SNS (email in the demo).

### 12.5 Scorecard (10:00)

Fetch the night's reports, mark each stretch's station as dense fog or not, and compare with each run's level.
Store hits, misses and false alarms for the public scorecard.

### 12.6 Archive everything

Store every run's inputs and outputs. This builds the data needed next winter for more training winters and for
checking how late live reports arrive.

---

## 13. Timeline and roles until Sunday

Roles from the PDF: **A** forecast, **B** AWS backend, **C** control-room screen, **D** story and quality.

| When | A: Forecast | B: AWS backend | C: Screen | D: Story and quality |
|---|---|---|---|---|
| **Fri evening** | Check the team code for class weights and for GFS; remove both. Load `model_1800.json` and compare with the team model on the three replay nights | Add the IEM call to the evening Lambda; cache Open-Meteo | Add "top 3 reasons" to the plan table | Update the writeup with §1 and §9 numbers |
| **Sat morning** | Port feature code (about 40 lines, plain Python) for 18:00, 22:00 and 00:00 | Add the 22:00 and 00:00 schedules and Lambdas; SNS on level change | Show run time and score history per stretch; "de-escalated" state | Write the demo script (§15) |
| **Sat afternoon** | Replay 30 Dec, 4 Jan and 16 Dec through all three runs; save screenshots | End-to-end test: plan → update → patrol report → approval → sign | Test with someone outside the team | Record a first video draft |
| **Sat evening** | **Feature freeze** | Fix bugs only | Fix bugs only | Check every number in the writeup against this document |
| **Sun morning** | Score Agra for recent nights against VIAG reports (optional live check) | Budget alert and logs check | Final polish | Record the final video (under 3 minutes) |
| **Sun afternoon** | – | – | – | **Submit early, not at midnight** |

---

## 14. Corrections to the original plan PDF

| PDF says | Correct version |
|---|---|
| "Agra has no data" (IEM) | Agra (VIAG) reports hourly this winter (dense fog on 17 Dec 2026, 193 m), but has almost no data for 2024-25 and 2025-26 |
| Evening plan only | Evening plan + 22:00 check + **00:00 update**; the midnight update gives the big gain |
| Thresholds 0.28 / 0.60, set by hand | Keep them, or use 0.22 / 0.38 chosen on training data; say which and how |
| Open-Meteo, model not stated | Pin `best_match`; never use GFS humidity (too dry at night) |
| Calibration table with flat middle bins | Probably caused by class weights; remove them |
| Report POD and false alerts | Also report CSI, Brier and bootstrap confidence intervals |
| "Research to cite" (3 papers) | Add the papers in §17 |
| Competitors: driver apps and FogLink | At least 6 Winter Hacks teams build a similar fog app; see §16 |

---

## 15. Pitch, demo video and judge questions

### 15.1 Lines we can say

- "Our 6 pm plan prepares the control room; a midnight update confirms or cancels it. On two winters, at
  airports the model never saw, the midnight update raised the Likely threat score from 0.35 to 0.54 and cut
  Likely false alarms from 31% to 17%."
- "Adding the 6 pm airport report and last night's fog cut evening false alarms from 48% to 42% at the same
  catch rate."
- "On 4 January 2026 our 6 pm Delhi forecast was a false alarm. By 10 pm the update had dropped it from 0.48 to
  0.14."
- "We tested pollution data, neighbouring airports, other weather models, calibration and boosted trees, and we
  report that they did not help."
- "Our scores use archived day-ahead forecasts, not reanalysis, so they reflect real use."
- "The model is a small logistic regression that runs inside Lambda, and every alert shows its top reasons. The
  speed comes from a formula, because a safety limit must be explainable."

### 15.2 Demo video (under 3 minutes)

| Time | On screen | Say |
|---|---|---|
| 0:00–0:20 | A 60 km/h sign in fog | 14,617 deaths in fog in 2023. At this cap a car needs 82 m to stop. Tonight you can see 50. |
| 0:20–0:55 | Replay 30 Dec: 18:00 plan, all stretches Likely; 00:00 update climbs to 1.00 | The evening before, the control room knows where to prepare; at midnight the update confirms it. |
| 0:55–1:25 | Replay 4 Jan: 18:00 Watch, 22:00 de-escalated | Forecasts raise false alarms. Our night update cleared this one by 10 pm. |
| 1:25–2:00 | Replay 16 Dec: no alert, then a simulated patrol report of 50 m, the speed, the reason, approval, the sign | Sudden fog can beat any forecast. A patrol report brings up a safe speed, and the officer approves. (Label it "simulated".) |
| 2:00–2:25 | AWS console: schedules, a Step Functions run waiting for approval, DynamoDB log | Where each AWS service does its job. |
| 2:25–2:50 | Scorecard with hits, misses, false alarms | Midnight update: Likely false alarms down from 31% to 17%. We show our misses, which is why a person decides. |

### 15.3 Judge questions

- **Would this have stopped the Mathura crash?** We cannot claim that. No forecast flagged that night, and there
  is no visibility station there. The live patrol report is the part designed for exactly that case.
- **Why not just use the IMD forecast?** It should be another input. IMD says where fog is likely; Kohra Desk
  turns that into a stretch, a speed, a message and an approval.
- **Where is the AI?** A small model scores fog risk from forecasts and live airport reports, and updates it
  through the night. Bedrock writes the sign text. The speed comes from a formula on purpose.
- **Why not a bigger model?** We tested boosted trees: no gain on about 1,000 nights. The simple model is
  calibrated, explainable and runs in Lambda for free.
- **How good is it really?** Midnight update: Watch CSI 0.56, Likely CSI 0.54, on held-out airports and winters,
  with confidence intervals. Published Delhi studies reach 0.55–0.68 on a single airport with expensive models.

---

## 16. Competitors and how we are different

The GitHub research found at least six other Winter Hacks 2026 projects on North-India fog using the same data
(IEM, Open-Meteo, AWS): UserAkku/fogline, lakshuki63/kohra-alert, Anmols243/whiteout, mangod12/fogline,
Virtuoso-8051/Kohra-Kavach, Vaaibhavarora25/kohra-lease and foggate, Yashveer-dev/kohra, beastb728/FogLink.

- **fogline** (MIT licence) also found that the evening airport report is the strongest input. Mention it as
  independent agreement.
- **kohra-alert** reports 91% recall on reanalysis inputs, which fell to 30% on real day-ahead forecasts. Our
  numbers use real day-ahead forecasts throughout.

**How we are different:**
1. A **control-room workflow**, not a driver app: officer approval, explained safe speed, sign drafts, patrol
   position, full log.
2. **Night updates** with measured gains, and de-escalation.
3. **Honest verification:** held-out airports and winters, confidence intervals, misses shown openly.
4. A **live Agra-end check** from the Agra airport feed.

---

## 17. Research to cite

All found by the research tracks. Only abstracts and excerpts were read; say so in the writeup.

| Reference | Why we cite it |
|---|---|
| Pithani et al. 2020, *Weather and Forecasting* 35(2):739–756, doi:10.1175/WAF-D-19-0104.1 | 2 km WRF fog forecasts at Delhi; onset timing error about 4 h; benchmark CSI about 0.6 |
| Parde et al. 2022, *Atmosphere* 13:1608, doi:10.3390/atmos13101608 | 21-member ensemble at Delhi: hit rate 0.95, false alarm 0.43, CSI 0.55 |
| Ghude et al. 2023, *BAMS* 104(5), doi:10.1175/BAMS-D-21-0197.1 | WiFEX, the Winter Fog Experiment at Delhi; rapid evening cooling before fog |
| Kant, Kumar and Jenamani 2025, *Natural Hazards* 121(10), doi:10.1007/s11069-025-07273-5 | Dense fog: T−Td ≤ 1 °C for 75–100% of the time, winds 0–6 kt |
| Smith et al. 2024, *Communications Earth & Environment* 5:141, doi:10.1038/s43247-024-01314-w | Weather models too dry over the irrigated Gangetic plain |
| Pakkattil et al. 2025, EGU25-15225 (conference abstract) | Jewar had 25 dense-fog events vs 15 at Delhi airport in 2023-24: rural fog is heavier |
| Cerda Castillo 2025, arXiv:2510.21819 (preprint) | Airport fog models transfer to new airports; visibility persistence is a top input |
| Kneringer et al. 2019, *Pure and Applied Geophysics*, doi:10.1007/s00024-018-1863-4 | Logistic regression is competitive for low-visibility forecasting |
| Vorndran et al. 2022, *AI for the Earth Systems* 1(2) | Time-ordered validation; random splits inflate fog scores |
| Ferro and Stephenson 2011, *Weather and Forecasting* 26(5):699–713 | Scores for rare events |
| van den Goorbergh et al. 2022 | Rebalancing classes damages calibration (supports removing class weights) |
| Virginia Transportation Research Council, VTRC 19-R6 (I-77 fog speed limits) | Low-visibility crash rates fell after variable speed limits (authors call it preliminary) |
| Data: Iowa Environmental Mesonet; Open-Meteo (CC BY 4.0); CAMS via Open-Meteo; MoRTH Road Accidents in India 2023 | Data credits |

---

## 18. Limits and what we must not claim

**Limits of the tests:**
- The baseline is a rebuild, not the team's exact model. The gains should carry over, but run the scripts on the
  team's own data to confirm.
- Small sample: 201 dense-fog nights over two winters at six airports (41 at Delhi). Single-airport numbers are noise.
- Some selection optimism: about 30 variants in round 1 and 10 in round 2 were compared on the same nights.
- Truth is airport reports, not the expressway. No stretch-level accuracy exists.
- Live report delay is untested. The midnight update assumes the 18:30 UTC report reaches IEM within about
  10 minutes. If it is late, fall back to the previous report. `aviationweather.gov` may be faster but was not tested.
- Training used day-ahead forecasts; live runs will get fresher forecasts, which may shift calibration slightly.
  This makes the test numbers conservative, not optimistic.
- The 00:00 update predicts 01:00–10:00, while the evening plan predicts 00:00–10:00. The comparisons in this
  document use matching windows.

**Do not claim:**
- That we would have prevented or caught the Mathura crash.
- Accuracy for a specific stretch or for Agra.
- A large gain in the 6 pm forecast. The large gain is from the midnight update.
- That the midnight update finds many new fog events. It mostly confirms or cancels the evening call.
- That the regional CSI of 0.72 is a better model. It is an easier question.
- "We are the first." Say "we did not find a tool that combines a fog plan, officer approval and an explained speed".

---

## 19. After the hackathon

1. Archive every evening's day-ahead forecasts and every night's airport reports, starting now. One more winter
   of real day-ahead data is the cleanest way to improve the 6 pm model.
2. Ask expressway authorities or IMD for visibility data from the expressway itself, or from Safdarjung and Agra
   hourly records. Then re-run the neighbour and extra-airport tests.
3. Add the INSAT-3D/3DR night fog product as a live signal for sudden fog.
4. Add a rural correction for stretches away from cities, based on the Jewar finding.
5. Connect road cameras for automatic visibility reports.
6. Have a road-safety expert check the tyre-grip values and the speed step-down between signs.

---

## 20. File map and how to reproduce

| File | What it is |
|---|---|
| `research/MASTER-PLAN.md` | This document |
| `research/00-context.md` | Starting brief used by all research tracks |
| `research/01-papers.md` | Research papers report, about 30 papers |
| `research/02-web-datasets.md` | Datasets, APIs, live tests, operational systems |
| `research/03-github.md` | GitHub repos, competitors, reusable code |
| `research/04-final-plan.md` | Round 1 detailed results |
| `research/05-round2-results.md` | Round 2 detailed results |
| `research/experiments/` | Round 1 code: `fetch_iem.py`, `fetch_openmeteo.py`, `build_dataset.py`, `run_experiments.py`, `extra_checks.py`, `summarize.py`, `more_winters.py`, `model_recommended.json` |
| `research/experiments/round2/` | Round 2 code: `fetch_extra.py`, `build_round2.py`, `run_round2.py`, and the three production models `model_1800.json`, `model_2200.json`, `model_0000.json` |
| `research/experiments/data/nights.csv`, `nights_r2.csv` | One row per airport-night, with all features and labels |
| `research/experiments/data/results/` | Every result table (ablation, bootstrap, two-way, round 2 headline, per airport, per winter, regional) |
| `research/agent-scripts/` | Data-check and scoring scripts from the research tracks |

**To reproduce** (Python 3.11+, `pip install numpy pandas scikit-learn`; run from `research/experiments/`):

```
python3 -I fetch_iem.py        data
python3 -I fetch_openmeteo.py  data prev
python3 -I build_dataset.py    data
python3 -I run_experiments.py  data 2000
python3 -I extra_checks.py     data 2000
python3 -I round2/fetch_extra.py   data aq VIDP,VILK,VIAR,VIJP,VEPT,VEBN,VIAG
python3 -I round2/build_round2.py  data
python3 -I round2/run_round2.py    data 2000
```

Raw downloads (about 100 MB) are not in git; the fetch scripts re-create them and cache every reply. See
`research/experiments/README.md` and `research/experiments/round2/README.md` for details.
