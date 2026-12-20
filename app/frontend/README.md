# Kohra Desk frontend

Static web app for the control room, the patrol crew and the public scorecard. Plain HTML, CSS and ES modules:
no build step, no external libraries, no CDN. It is served from S3 + CloudFront in production and from any
static file server locally.

## Pages

| Page | Who | What |
|---|---|---|
| `index.html` | Control-room officer (projector, 1920×1080) | Night plan for the 5 stretches (GN→AG): level, probability, level across runs, onset tag, "station extrapolation" and "report missing" badges; corridor diagram (km 0–165); selected stretch with top 3 reasons, draft speed with the stopping-distance reason and a Hindi/English sign preview; pending proposals with Approve / Edit and approve (speeds can only go down) / Reject; recent decisions and audit log |
| `patrol.html` | Patrol crew (phone) | Stretch, visibility (quick buttons 25–200 m or a number), dry/wet road, one-tap "stopped traffic / queue ahead", reporter, note; shows the resulting proposal and its status |
| `scorecard.html` | Everyone | Season totals per run (hits, misses, false alarms, POD/FAR/CSI) and every night, misses included |

Times are stored in UTC and shown in IST. All labels are in English and Hindi (toggle in the header).

## Configuration

`config.example.js` sets `window.KOHRA_CONFIG`; the deploy step writes `config.js` next to it, which is loaded
after the example and overrides it:

```js
window.KOHRA_CONFIG = { apiUrl: "https://xxxx.execute-api.ap-south-1.amazonaws.com", region: "ap-south-1",
                        userPoolClientId: "xxxxxxxx", demo: false };
```

- `apiUrl` empty or `demo: true` → replay mode (below). Otherwise the app is live: it reads `GET /api/plan`,
  `/api/proposals` and `/api/audit` and polls every 60 s (CONTRACT.md section 7).
- Writes (`POST /api/reports`, `POST /api/proposals/{id}/decision`) send `Authorization: Bearer <Cognito ID token>`.
  Sign-in uses the Cognito `InitiateAuth` call with `USER_PASSWORD_AUTH` (the app client must allow that flow)
  and handles the first-login `NEW_PASSWORD_REQUIRED` step. Tokens stay in `sessionStorage`.
- `?demo=1` on any page forces replay mode even when an API is configured.

## Replay (demo) mode

Runs fully offline from `data/replays.json` (CONTRACT.md section 8, written from the real models). If that
file is missing the app uses `data/replays.sample.json`, which has placeholder numbers and shows a SAMPLE
banner. The scorecard likewise prefers `data/scorecard.json` (scorecard shape from CONTRACT.md) over
`data/scorecard.sample.json`.

- Replay selector: 30 Dec 2025 (hit), 4 Jan 2026 (false alarm cleared by the night update), 16 Dec 2025 (missed).
- Run buttons 18:00 / 22:00 / 00:00 and "Step through runs" animate the night (`?stepms=` changes the pace).
- 16 Dec: "Simulate patrol report" creates a 50 m report at Mathura km 127. The proposal is built in the
  browser with the same rules as the server (`js/rules.js`): stopping distance = 0.278·V·2.5 + V²/(254·f),
  f 0.35 dry / 0.25 wet or heavy, rounded down to 5 km/h, seasonal caps cars 60 / heavy 40, below 50 m
  stop/convoy, queue ahead → stopped-traffic warning, neighbours step down by at most 20 km/h. Everything
  simulated is labelled "Simulated", stored only in this browser's localStorage, and can be cleared with
  "Clear simulated reports".
- A report sent from `patrol.html` in replay mode appears on `index.html` open in the same browser.

## Run locally

```bash
cd app/frontend
python3 -m http.server 8080      # then open http://localhost:8080/
```
(ES modules do not load from `file://`; use any static server.)

## Smoke test

```bash
node app/frontend/tests/smoke.mjs [screenshot-dir]
```
Serves this folder, drives Chromium with Playwright through the three replays, the simulated report on
16 Dec (including the refused raise and the officer-name check), approval, a patrol report from a phone-sized
page, the Hindi toggle and the scorecard, and fails on any console error. Missing optional files
(`config.js`, `data/replays.json`, `data/scorecard.json`) are allowed.

## Files

`js/control.js`, `js/patrol.js`, `js/scorecard.js` (pages) · `js/rules.js` (speed rules) · `js/demo.js`
(replay data and local simulation) · `js/api.js`, `js/auth.js`, `js/authui.js` (API and sign-in) ·
`js/i18n.js` (English/Hindi) · `js/corridor.js`, `js/sign.js` (diagram and sign preview) ·
`js/stretches.js`, `js/util.js`, `js/settings.js`.
