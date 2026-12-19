# Kohra Desk: Final Build Plan (19 December 2026)

This plan merges four inputs:
- the Master Plan (`research/MASTER-PLAN.md`, rounds 1 and 2);
- *Deep Full-Text Research Review & Improvements Report* ("Improvements PDF");
- *Comprehensive Research Results & Accuracy Improvement Report* ("Research PDF": 31 airports, live 2026-27
  holdout, aviationweather.gov latency);
- *Associated GitHub & GitLab Repositories* ("Repo PDF").

**Rule for every item:** adopt a change only if it improves accuracy, safety or operations in a way we can show.
Model changes must pass a paired block-bootstrap test (95% CI of the gain above zero on CSI or Brier, with no
significant POD loss) **and** must not get worse on the unseen live winter 2026-27 (15 Nov – 18 Dec 2026).
Everything else is logged as "tested, not adopted" or "skipped, with reason".

---

## 1. Decisions, item by item

### 1a. Zero-retrain product and safety upgrades (adopt: clear value, no accuracy risk)

| # | Item | Source | Decision | Why |
|---|---|---|---|---|
| P1 | aviationweather.gov JSON as the primary live METAR feed, IEM as fallback, 10-minute retry | Improvements 0.5; Research PDF: 10.5 min measured latency | **Adopt** | Reduces the risk that the 00:00 update runs without the midnight report; the update's gain depends on that report |
| P2 | Early-onset vs late-onset tag on the 00:00 run | Improvements 0.1 (Boutle 2018) | **Adopt if it validates**: check on the archive that early-onset nights persist past 09:00 more often than late-onset nights | Zero model change, but the tag should only appear if the archive confirms it |
| P3 | One-tap "stopped traffic / queue ahead" in the patrol form, which switches the sign to a stopped-traffic warning | Improvements 0.2 (VTRC 19-R6: post-VSL fog crashes were secondary rear-end pile-ups) | **Adopt** | Safety; prevents secondary pile-ups |
| P4 | Step-down cap: at most 20 km/h between adjacent stretches, plus an upstream "FOG AHEAD – SLOW DOWN" stretch | Improvements 0.3 (VTRC, A16) | **Adopt** | Sudden large drops hurt credibility and cause hard braking |
| P5 | Sensor-fault check: a camera or sensor reading of exactly 0 m is treated as a fault until confirmed; a patrol "<50 m" is real | Improvements 0.3 (VTRC discards 0 ft readings) | **Adopt** | Prevents a glitch from setting a stop |
| P6 | Sign text in three chunks (Hazard / Location / Action), Hindi and English; Bedrock writes words only; numbers come from rules and are checked | Improvements 0.4 | **Adopt** | Readable in 2 seconds; no hallucinated numbers |
| P7 | Keep thresholds Watch 0.28 / Likely 0.60; report 0.22 / 0.38 only as a sensitivity check; justify with cost-loss (REV) | Improvements 2.3C, Research PDF §12 | **Adopt** | Both reports agree; Likely at 0.60 protects against warning fatigue |
| P8 | Stopping-distance formula unchanged (f = 0.35 dry, 0.25 wet or heavy; 2.5 s reaction); below 50 m stop or convoy | VTRC (AASHTO a = 3.4 m/s² ≈ f 0.348) | **Keep** | Independently confirmed |
| P9 | "Station extrapolation" badge on stretches scored from an airport that was never in training (Agra) | Research PDF §13 | **Adopt** | Honesty in the screen |
| P10 | Data-freshness alert when an airport is late for its own reporting interval (Delhi 45 min, Agra 75 min, because Agra reports hourly); "report missing" tag when the latest report is older than 90 minutes | Research PDF §13 | **Adopt** | Operational safety |
| P11 | Never use Meteostat (it silently mixes in forecasts) | Research PDF §6.2 | **Adopt** (we never used it) | Data hygiene |

### 1b. Model changes (test first; adopt only if they pass the rule above)

| # | Candidate | Source | Plan |
|---|---|---|---|
| M1 | V7 regularisation: L2 strength chosen by time-ordered nested CV; "V7 slim" (drop duplicate 22:00 mist/fog flags) and "V7 compact" (V2 + 00:00 snapshot + three 22→00 deltas) | Improvements 2.3A (V7 has only 8 events per variable) | Test. Adopt the variant with the best calibration slope if Brier and CSI do not get worse |
| M2 | Surface pressure at 18:00 and its 3-hour trend (METAR altimeter) | Improvements 2.2 (Cerda Castillo 2025b: top SHAP feature at Delhi) | Test |
| M3 | Wind direction sin/cos at 18:00 (METAR) | Improvements 2.2 | Test |
| M4 | Low cloud cover instead of total cloud (Open-Meteo `cloud_cover_low`) | Improvements 2.2 | Test |
| M5 | Seasonal harmonics sin/cos(2π·doy/365) | Improvements 2.2 (Baran & Baran 2024) | Test |
| M6 | Soil moisture 0–1 cm (Open-Meteo) | Improvements 2.2 | Test if the archive has it for `_previous_day1`; otherwise log as untestable |
| M7 | UKMO direct visibility (`ukmo_seamless` `visibility_previous_day1`) at 18:00 and 22:00 | Research PDF (Likely CSI +0.03 at 22:00, exploratory) | Test |
| M8 | Stationary block bootstrap, calibration intercept and slope, REV at both thresholds | Improvements 2.3B/C | **Adopt** in the evaluation code |
| M9 | Live winter 2026-27 holdout (15 Nov – 18 Dec 2026) for every final model | Research PDF §7.4 | **Adopt**: the final check before shipping |

### 1c. Skipped (with reason)

| Item | Why it is skipped |
|---|---|
| Gradient boosting (HGB) as the production model | Research PDF: +0.014 CSI with CI crossing zero; not explainable in "top reasons"; Round 1 also found no gain. A shadow model can come later |
| Expanding training to 25–31 South-Asia airports for the logistic model | Research PDF Cohort B: it made the core-6 logistic model slightly worse (0.514 → 0.502) |
| Raw PM2.5 / aerosol back in the model | Round 2 found no gain; the Improvements PDF explains why (opposite effects of absorbing and scattering aerosols, fog scavenging) |
| Absorbing vs scattering aerosol split | Post-hackathon; needs a careful source and Round 2 already used quota |
| 950 hPa – 2 m inversion | Pressure-level fields are rejected by Open-Meteo for `_previous_day1` (web track test); cannot be trained honestly yet |
| Ordinal (multi-class) visibility model | Post-hackathon architecture change |
| INSAT-3D fog product, CPCB stations, GHCNh SYNOP corridor as live input | Needs registration, or the data lags by weeks; roadmap |
| SageMaker endpoint | Always-on cost; the model is a few numbers scored in Lambda |

---

## 2. Architecture (AWS, region ap-south-1 Mumbai)

| Layer | AWS service | Job |
|---|---|---|
| Schedules | EventBridge Scheduler (Asia/Kolkata time zone) | 18:00 plan, 22:00 check, 00:00 update, 10:00 scorecard, plus a 10-minute retry for the 00:00 run |
| Compute | AWS Lambda (Python 3.12, standard library + boto3 only) | Forecast runs, scorecard, API, approval workflow steps |
| API | API Gateway HTTP API | Control-room screen and patrol form |
| Auth | Amazon Cognito user pool, JWT authorizer | Only signed-in officers and patrols can submit reports or approve |
| Workflow | AWS Step Functions (`waitForTaskToken`) | Holds every speed and sign change until an officer approves, edits or rejects |
| Data | Amazon DynamoDB (on demand, point-in-time recovery) | Runs, proposals, approvals, audit log, scorecard |
| Archive and models | Amazon S3 (versioned) | Model JSON files, forecast cache, archive of every run's inputs and outputs |
| Text | Amazon Bedrock (Nova Lite) | Hindi and English sign wording, three-chunk format; deterministic fallback |
| Audio | Amazon Polly (Hindi and English voice) | Audio message for the approved sign |
| Alerts | Amazon SNS | Level changes and approved messages to the control room |
| Frontend | S3 + Amazon CloudFront | Control-room screen and patrol form |
| Operations | CloudWatch (dashboard, alarms, logs), AWS X-Ray, AWS Budgets | Monitoring, tracing, cost alert at $20 and $60 |
| Secrets/config | SSM Parameter Store | Seasonal speed caps, thresholds, feature flags |

**Expected cost:** well under $10 for the event and a few dollars a month after it (see `app/README.md`); the
budget alarms protect the $100 credit.

## 3. Build split

| Part | Owner | Folder |
|---|---|---|
| Round 3 tests, feature code shared by training and Lambda, final model JSON, replay data | ML track | `research/experiments/round3/`, `app/src/kohra/features.py`, `app/models/`, `app/frontend/data/replays.json` |
| Lambdas, Step Functions, SAM template, tests, CI and deploy | Backend track | `app/template.yaml`, `app/src/`, `app/statemachine/`, `app/tests/`, `.github/workflows/` |
| Control-room screen and patrol form | Frontend track | `app/frontend/` |

The interface between the parts is fixed in `app/CONTRACT.md`.

---

## 4. Outcome (end of 19 December 2026)

| Item | Result |
|---|---|
| P1 live feed (aviationweather.gov first, IEM fallback, freshness check) | Built and unit-tested with recorded payloads; live latency not yet seen from AWS |
| P2 onset tag | **Not adopted.** Pooled over six airports, early-onset fog persisted past 09:00 more often (59% vs 47%), but at Delhi, the station that matters, it went the other way (39% vs 47%). See `docs/ROUND3-RESULTS.md` §5 |
| P3–P6, P8 safety rules and signs | Built in `app/src/kohra/safety.py` and `signs.py`, mirrored in `app/frontend/js/rules.js`, with shared test cases |
| P7 thresholds 0.28 / 0.60 | Kept |
| P9–P11 badges, freshness alerts, no Meteostat | Built |
| M1–M7 model candidates | **None adopted.** Wind direction (M3) raised the 18:00 Likely CSI by +0.033 [+0.007, +0.062], but the pre-declared 18:00 criterion (Watch) did not move; it is the first candidate for next winter. Low cloud and soil moisture were untestable (empty in the day-ahead archive) |
| M8 block bootstrap, calibration, REV | Built into the Round 3 evaluation |
| M9 live 2026-27 holdout | Done for the airports with forecast data (105 nights, 19 dense fog): the 00:00 update had the best AUC (0.94); the plan missed about half the fog nights |
| Production models | v2-1800, v2-2200, v2-0000 (unchanged coefficients), now trained from the same feature code the Lambda runs |
| Tests | 149 passed; template lint clean; frontend smoke test passed |
