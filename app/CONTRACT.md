# Kohra Desk: interfaces between the parts

The ML, backend and frontend parts must follow this file. If something here must change, change this file first.

All times are stored in **UTC ISO-8601** (`2026-12-19T12:30:00Z`). The screen shows IST (UTC + 5:30).
"Night D" means 00:00–10:00 IST on date D. The 18:00 and 22:00 runs for night D happen on date D−1.

---

## 1. Stretches (`app/src/kohra/config.py`, `STRETCHES`)

Yamuna Expressway, Greater Noida (km 0) to Agra (km 165). Coordinates are approximate midpoints; verify with
OpenStreetMap before showing them as exact.

| id | name | name_hi | km | lat, lon | station | fallback |
|---|---|---|---|---|---|---|
| `GN` | Greater Noida | ग्रेटर नोएडा | 0–35 | 28.33, 77.55 | VIDP | – |
| `JW` | Jewar | जेवर | 35–70 | 28.08, 77.65 | VIDP | – |
| `NJ` | Naujheel | नौझील | 70–110 | 27.82, 77.71 | VIDP | VIAG |
| `MT` | Mathura | मथुरा | 110–140 | 27.55, 77.78 | VIAG | VIDP |
| `AG` | Agra | आगरा | 140–165 | 27.30, 77.98 | VIAG | VIDP |

Order matters: the list runs from Greater Noida to Agra, and neighbours in the list are adjacent stretches. A
stretch scored from VIAG carries `extrapolated: true`, because VIAG was never a training airport.

## 2. Normalised observations (output of `kohra.metar`, input to `kohra.features`)

```json
{"station": "VIDP", "time": "2026-12-18T12:30:00Z", "vis_m": 1500.0, "temp_c": 14.0, "dewpt_c": 11.0,
 "wind_kt": 3.0, "wind_dir_deg": 270.0, "pressure_hpa": 1017.0, "wx": "BR HZ", "source": "awc"}
```
- `vis_m`: metres (convert statute miles × 1609.344; "10SM" or more = 10000; CAVOK = 10000).
- Any field may be `null` except `station` and `time`. `source` is `"awc"` (aviationweather.gov) or `"iem"`.
- `wx` is the METAR present-weather string (codes such as BR, FG, HZ, FU, MIFG, BCFG), space separated.

## 3. Forecast input (output of `kohra.openmeteo`, input to `kohra.features`)

One dict per stretch or airport, hourly, local time Asia/Kolkata, covering at least 00:00–09:00 IST of night D:
```json
{"time": ["2026-12-19T00:00", "..."], "temperature_2m": [...], "dew_point_2m": [...],
 "relative_humidity_2m": [...], "cloud_cover": [...], "cloud_cover_low": [...], "model": "best_match"}
```
Extra variables may be present if a final model needs them (for example `visibility` from `ukmo_seamless`).

## 4. Features (`app/src/kohra/features.py`, owned by the ML part)

```python
compute_features(run: str, night: datetime.date, obs: list[dict], forecast: dict | None,
                 station: str) -> dict[str, float | None]
```
- `run` is `"1800"`, `"2200"` or `"0000"`.
- The function itself drops every observation later than the run's issue time (leakage guard) and every
  observation for another station.
- It returns every feature any final model uses. Missing values are `None`; the model's `impute_median` fills
  them, and the run is tagged "report missing".
- It also returns two non-model keys: `_obs_age_min` (age of the latest report used, in minutes) and
  `_dense_before_issue` (true if visibility ≤ 202 m was already seen between 18:00 IST and the issue time).

## 5. Model files (`app/models/model_1800.json`, `model_2200.json`, `model_0000.json`)

Same schema as `research/experiments/round2/model_*.json`, plus `version`, `created`, `metrics` and
`feature_labels`:
```json
{"model": "logistic_regression", "version": "v3-1800", "variant": "...", "issue_time_ist": "18:00 on D-1",
 "target": "...", "features": ["..."], "feature_labels": {"o18_dpd": {"en": "6 pm humidity gap (T−Td)",
 "hi": "शाम 6 बजे नमी का अंतर", "unit": "°C"}}, "impute_median": [...], "mean": [...], "scale": [...],
 "coef_standardised": [...], "intercept": -2.98, "thresholds": {"watch": 0.28, "likely": 0.6},
 "metrics": {"...": "..."}, "created": "2026-12-19"}
```
Scoring (`kohra.model.score`): `x = value or impute_median; z = (x − mean)/scale;
p = 1/(1+exp(−(intercept + Σ coef·z)))`. Top reasons are the three largest `|coef·z|`, each with its sign
("raises risk" or "lowers risk").

## 6. Levels

`CLEAR` (p < 0.28), `WATCH` (p ≥ 0.28), `LIKELY` (p ≥ 0.60). `DEESCALATED` is shown when a later run for the
same night falls below 0.28 after an earlier run was WATCH or LIKELY.

Onset tag (00:00 run only, only if the ML part validates it): `EARLY_ONSET` when `_dense_before_issue` is true
("likely to persist past 09:00"); `LATE_ONSET_RISK` when the level is WATCH or LIKELY without early fog ("may
lift sooner after sunrise"); otherwise `null`.

## 7. HTTP API (API Gateway HTTP API, prefix `/api`, JSON)

Read routes are public (the screen must work on a projector without logging in). Write routes need a Cognito
JWT (`Authorization: Bearer <id token>`).

| Method and path | Auth | Returns |
|---|---|---|
| `GET /api/health` | – | `{"ok": true, "version": "..."}` |
| `GET /api/stretches` | – | `{"stretches": [ {id, name, name_hi, km_from, km_to, lat, lon, station, fallback} ]}` |
| `GET /api/plan?night=YYYY-MM-DD` | – | Plan for the night (default: the current or next night), see below |
| `GET /api/proposals?status=PENDING` | – | `{"proposals": [Proposal]}` (newest first) |
| `POST /api/reports` | JWT | Body `Report`; returns `{"proposal": Proposal}` with status `PENDING` |
| `POST /api/proposals/{id}/decision` | JWT | Body `Decision`; returns `{"proposal": Proposal}` |
| `GET /api/audit?night=YYYY-MM-DD` | – | `{"events": [ {time, type, actor, stretch_id, detail} ]}` |
| `GET /api/scorecard` | – | Scorecard, see below |

### Plan response
```json
{"night": "2026-12-19", "generated_at": "...", "feed_status": {"source": "awc", "latest_obs_age_min": 12,
 "stale": false},
 "stretches": [{
   "id": "MT", "name": "Mathura", "name_hi": "मथुरा", "station": "VIAG", "extrapolated": true,
   "latest": {"run": "0000", "issued_at": "...", "p": 0.81, "level": "LIKELY", "prev_level": "WATCH",
              "onset_tag": "EARLY_ONSET", "obs_missing": false,
              "top_reasons": [{"feature": "o00_logvis", "label": "Visibility at midnight", "label_hi": "...",
                               "value": 800, "unit": "m", "direction": "raises", "contribution": 1.2}],
              "draft": {"speed_car": 40, "speed_heavy": 35, "visibility_assumed_m": 50,
                        "sign": {"hazard_en": "DENSE FOG", "location_en": "MATHURA KM 110-140",
                                 "action_en": "40 KM/H", "hazard_hi": "घना कोहरा", "location_hi": "...",
                                 "action_hi": "40 किमी/घं"}}},
   "history": [{"run": "1800", "issued_at": "...", "p": 0.45, "level": "WATCH"}]
 }]}
```

### Report (patrol or camera)
```json
{"stretch_id": "MT", "visibility_m": 50, "road": "dry", "queue_ahead": false, "source": "patrol",
 "reporter": "Patrol 7", "note": "optional"}
```
`road` is `dry` or `wet`; `source` is `patrol` or `camera`.

### Proposal
```json
{"proposal_id": "uuid", "created_at": "...", "stretch_id": "MT", "visibility_m": 50, "road": "dry",
 "queue_ahead": false, "source": "patrol", "reporter": "Patrol 7",
 "mode": "SPEED",
 "sensor_fault": false,
 "speed_car": 40, "speed_heavy": 35, "seasonal_cap_car": 60, "seasonal_cap_heavy": 40,
 "reason": {"stop_dist_at_speed_m": 46, "stop_dist_at_cap_m": 82, "visibility_m": 50},
 "step_down": [{"stretch_id": "NJ", "speed_car": 60, "speed_heavy": 40, "text_en": "FOG AHEAD - SLOW DOWN",
                "text_hi": "आगे कोहरा - धीमे चलें"}],
 "sign": {"hazard_en": "...", "location_en": "...", "action_en": "...", "hazard_hi": "...",
          "location_hi": "...", "action_hi": "...", "generated_by": "bedrock|template"},
 "audio_url": null,
 "status": "PENDING", "decided_by": null, "decided_at": null, "decision_note": null}
```
`mode` is one of:
- `SPEED`: a speed proposal;
- `STOP_CONVOY`: visibility below 50 m, follow the stop/convoy rule, no number on the sign;
- `QUEUE_WARNING`: `queue_ahead` is true; the sign reads "STOPPED TRAFFIC IN FOG AHEAD – STOP/CONVOY";
- `SENSOR_CHECK`: a camera reading of exactly 0 m; a patrol must confirm before any change.

`status` is `PENDING`, `APPROVED`, `REJECTED` or `EXPIRED` (after 30 minutes without a decision).

### Decision
```json
{"action": "approve", "officer": "Inspector R. Singh", "note": "optional",
 "edits": {"speed_car": 35, "speed_heavy": 30, "sign": {"action_en": "35 KM/H"}}}
```
`action` is `approve`, `edit_approve` or `reject`. An edit may lower a speed but never raise it above the
proposal; the server checks this.

### Scorecard
```json
{"season": "2026-27", "updated_at": "...",
 "totals": {"1800": {"hits": 0, "misses": 0, "false_alarms": 0, "correct_negatives": 0, "pod": 0, "far": 0,
                     "csi": 0}, "0000": {}},
 "nights": [{"night": "2026-12-17", "station": "VIAG", "observed_min_vis_m": 193, "dense": true,
             "levels": {"1800": "WATCH", "2200": "LIKELY", "0000": "LIKELY"}, "outcome_0000": "HIT"}]}
```

## 8. Replay data (`app/frontend/data/replays.json`, owned by the ML part)

The frontend's demo mode plays real nights without the backend:
```json
{"replays": [{"night": "2025-12-30", "title": "Success", "story_en": "...", "story_hi": "...",
  "observed": {"VIDP": {"min_vis_m": 48}, "VIAG": {"min_vis_m": null}},
  "plan": { "<same shape as the Plan response>" }}]}
```
Nights: 2025-12-30 (hit), 2026-01-04 (false alarm cleared by the night update), 2025-12-16 (Mathura crash, missed;
the demo shows the live patrol override). Any number in a replay must come from the real models and real data.
