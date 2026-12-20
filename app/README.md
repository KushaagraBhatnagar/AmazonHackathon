# Kohra Desk: backend and AWS deployment

Kohra Desk helps the Yamuna Expressway control room plan for dense fog. Three scheduled runs per night score
logistic models on live airport reports and an Open-Meteo forecast for five stretches (Greater Noida to Agra).
At any time a patrol or camera can report visibility; the rules turn it into a safe-speed and sign proposal,
and nothing reaches the road until an officer approves it.

Everything runs serverless and on demand in **ap-south-1 (Mumbai)**. The interfaces between the backend, the
frontend (`frontend/`) and the models (`models/`, `src/kohra/features.py`) are fixed in [`CONTRACT.md`](CONTRACT.md).

## Architecture

```mermaid
flowchart LR
  subgraph Schedules["EventBridge Scheduler (Asia/Kolkata)"]
    S18[18:12 plan] --> RF
    S22[22:12 check] --> RF
    S00[00:12 update] --> RF
    SR[00:27 retry if midnight report missing] --> RF
    S10[10:12 scorecard] --> SC
  end
  AWC[(aviationweather.gov METAR JSON)] -.primary.-> RF
  IEM[(IEM ASOS CSV)] -.fallback.-> RF
  OM[(Open-Meteo forecast)] -.-> RF
  RF[Lambda run_forecast] --> DDB[(DynamoDB single table)]
  RF --> S3D[(S3 data bucket: models, forecast cache, run archive, audio)]
  RF --> SNS[SNS alerts]
  RF --> CW[CloudWatch metrics]
  SC[Lambda scorecard] --> DDB
  Browser[Control-room screen / patrol form] --> CF[CloudFront + S3 web bucket]
  Browser --> API[API Gateway HTTP API]
  Browser --> COG[Cognito user pool]
  API -- JWT authorizer on writes --> AF[Lambda api]
  AF --> DDB
  AF --> BR[Bedrock Nova Lite: sign wording]
  AF --> PO[Polly: spoken sign]
  AF --> SFN[Step Functions approval]
  SFN --> WF[Lambda workflow]
  WF --> DDB
  WF --> SNS
  SSM[SSM parameters: speed caps, flags] -.-> RF & AF
```

### AWS services and why each one is used

| Service | Used for | Why this service |
|---|---|---|
| EventBridge Scheduler | 18:00, 22:00, 00:00 runs, 00:00 retry, 10:00 scorecard | Native `Asia/Kolkata` time zone, built-in retries, no servers |
| AWS Lambda (Python 3.12, arm64) | Forecast runs, scorecard, API, workflow steps | The models are a few numbers; scoring takes milliseconds. Standard library + boto3 only, so no packaging |
| API Gateway HTTP API | Public read routes and protected write routes | Cheapest API option, native JWT authorizer, CORS and throttling (20 req/s, burst 50) |
| Amazon Cognito | Officer and patrol sign-in, groups `officers` and `patrols` | Admin-created users only, short-lived tokens checked by API Gateway |
| AWS Step Functions (standard) | Officer approval with `.waitForTaskToken`, 30-minute timeout → EXPIRED | Durable wait without anything running, full execution history for audit |
| Amazon DynamoDB (on demand, PITR, TTL) | Runs, proposals and task tokens, audit log, scorecard | Pay per request, point-in-time recovery, items expire after two winters |
| Amazon S3 (versioned, encrypted) | Model JSON, forecast cache, archive of every run's inputs and outputs, audio | Versioning makes model rollback a one-line copy; the archive is next winter's training data |
| Amazon Bedrock (Nova Lite, Converse API) | Hindi and English sign wording (three chunks) | Words only; every number is checked against the rules, with deterministic templates as fallback |
| Amazon Polly | Spoken Hindi + English version of a proposal | Bilingual Indian voice (Kajal neural, Aditi standard fallback) |
| Amazon SNS | Level changes and approved signs to the control room; operations alarms and budget alerts | Email now, SMS or chat later without code changes |
| Amazon CloudFront + S3 (OAC) | Control-room screen, patrol form, public scorecard | HTTPS, private bucket, cached close to users |
| CloudWatch (logs, metrics, alarms, dashboard) | Feed age, run success, report-missing counts, Lambda errors | Stale-feed and error alarms go to the operations topic |
| AWS X-Ray | Tracing on every Lambda and the state machine | Shows slow external feeds and Bedrock calls |
| SSM Parameter Store | Seasonal speed caps (cars 60, heavy 40), `bedrock_enabled`, `polly_enabled`, `onset_tag_enabled` | Change caps or switch features off during the night without a redeploy |
| AWS Budgets | Alerts at $20 and $60 actual spend and at 100% of forecast | Protects the $100 credit |

SageMaker is deliberately not used: an always-on endpoint would cost more per day than the whole stack per
month, and the logistic models score in Lambda in microseconds.

## Data flow

### Scheduled runs (`src/handlers/run_forecast.py`)

Each run starts 12 minutes after the hour (`RunOffsetMinutes`) because reports reach aviationweather.gov about
10 minutes after they are issued. The issue time stays on the hour, and `compute_features` drops every report
after it (leakage guard).

1. **Reports.** aviationweather.gov JSON for VIDP and VIAG (last 36 h). If it fails or a station is late for its
   own reporting interval, the IEM CSV is fetched and merged (the primary wins on duplicates). Delhi reports every
   30 minutes and counts as late after 45; Agra reports hourly and counts as late after 75. Agra routinely skips
   its 00:00 IST report (seen on 17 and 18 December 2026), so a single 45-minute rule would flag it every night.
   The feed status (source, age per station, stale stations) is stored with the run.
2. **Forecast.** One Open-Meteo request for all five stretch points, `best_match`, Asia/Kolkata, cached in S3.
   The 22:00 and 00:00 runs reuse the 18:00 forecast, as in training. If Open-Meteo fails and nothing is cached
   for the night, the run still scores with typical values but marks every stretch `forecast_missing` (badge on
   the screen, `ForecastMissing` alarm); the next run tries the live forecast again. A model file can ask for more inputs with a
   `forecast_requirements` key (`{"hourly": [...], "model_for": {"visibility": "ukmo_seamless"}}`).
3. **Features and score.** `compute_features` per stretch from its station; if that station has no report in
   90 minutes and its fallback does, the fallback is used. Stretches scored from Agra (VIAG) carry
   `extrapolated: true`. The model comes from `s3://<data>/models/model_<run>.json`, with the bundled copy as
   fallback. Reports older than 90 minutes tag the stretch "report missing".
4. **Levels.** CLEAR < 0.28 ≤ WATCH < 0.60 ≤ LIKELY; DEESCALATED when a later run falls below 0.28 after WATCH or
   LIKELY. The onset tag on the 00:00 run is behind `onset_tag_enabled` (off until validated).
5. **Draft.** For WATCH and LIKELY stretches: speeds for the worst case still handled by a number (50 m → cars
   40, heavy 35) and the sign text. Drafts are never sent by themselves.
6. **Store, archive, notify.** One summary item and one item per stretch in DynamoDB; the full inputs and
   outputs in `s3://<data>/runs/<night>/<run>/`. One SNS message only when a level changed against what was last
   announced. CloudWatch metrics: `FeedAgeMinutes`, `RunSuccess`, `ReportMissing`, `LikelyStretches`.
7. **Retry.** At 00:27 the 00:00 run is repeated only if its latest report was older than 35 minutes.

### Live response (`src/kohra/proposals.py`, `src/handlers/workflow.py`)

```
POST /api/reports ──► rules (safety.py) ──► sign (Bedrock, checked; else template) ──► audio (Polly)
      │                                                                                   │
      └──► proposal PENDING in DynamoDB ──► Step Functions: store task token, wait ≤ 30 min
POST /api/proposals/{id}/decision ──► check edit rule ──► APPROVED / REJECTED ──► SendTaskSuccess / Failure
      approved ──► workflow "publish" ──► SNS message to the control room + audit event
      no decision in 30 min ──► workflow "expire" ──► EXPIRED + audit event
```

Rules (identical to `frontend/js/rules.js`): stopping distance = 0.278·V·2.5 + V²/(254·f), f = 0.35 dry car,
0.25 wet road or heavy vehicle; the highest speed rounded down to 5 km/h whose stopping distance fits the
visibility, capped at the seasonal limits. Below 50 m: STOP_CONVOY (no number). Queue ahead: QUEUE_WARNING
("STOPPED TRAFFIC IN FOG AHEAD – STOP/CONVOY", no number). A camera reading of exactly 0 m: SENSOR_CHECK (no
change until a patrol confirms). Neighbouring stretches step down by at most 20 km/h in both directions and show
"FOG AHEAD - SLOW DOWN". An officer's edit may lower a speed but never raise it, and an edited sign must still
contain only the approved speed.

### Scorecard (`src/handlers/scorecard.py`, 10:12 IST)

The scorecard only scores a night whose 00:00–10:00 IST window is over; a manual call during the night scores
the previous night, and a request for a night still in progress is skipped.

Truth per station: dense fog if any report from 00:00 to 10:00 IST had visibility ≤ 202 m (01:00–10:00 for the
00:00 run, matching its model target). A station's forecast for a run is the highest level among its stretches.
Hits, misses, false alarms, correct negatives and POD / FAR / CSI per run are recomputed for the season.

## API

Base URL: the `ApiUrl` stack output. Full shapes in `CONTRACT.md` section 7.

| Route | Auth | Notes |
|---|---|---|
| `GET /api/health` | – | `{"ok": true, "version": "1.0.0"}` |
| `GET /api/stretches` | – | The five stretches |
| `GET /api/plan?night=YYYY-MM-DD` | – | Default: the current or next night |
| `GET /api/proposals[?status=PENDING]` | – | Newest first; without `status`, all recent proposals (up to 50) |
| `POST /api/reports` | `officers` or `patrols` | Returns the PENDING proposal (201) |
| `POST /api/proposals/{id}/decision` | `officers` | `approve`, `edit_approve`, `reject`; 409 if already decided, expired or the workflow is still starting |
| `GET /api/audit?night=YYYY-MM-DD` | – | Every report, proposal, decision, publication, level change and run |
| `GET /api/scorecard[?season=2026-27]` | – | Season totals and nights |

Write routes need `Authorization: Bearer <Cognito ID token>`. Errors are `{"error": "..."}` with 400, 401, 403,
404, 409 or 500.

## Repository layout

```
template.yaml            SAM template (all resources)          samconfig.toml   deploy defaults
Makefile                 Lambda build recipe used by sam build statemachine/     approval.asl.json
src/kohra/               shared package: config, metar, openmeteo, features (ML track), model, safety, signs,
                         audio, store, plan, proposals, util, aws
src/handlers/            run_forecast, scorecard, api, workflow
models/                  model_1800.json, model_2200.json, model_0000.json (bundled fallback; deployed to S3)
scripts/deploy.sh        build + deploy + frontend + models + optional users and demo seed
scripts/seed_demo.py     replay nights and backtest scorecard into DynamoDB
tests/                   pytest suite (moto for AWS, all HTTP mocked)
```

## Local tests

```bash
cd app
pip install -r requirements-dev.txt
python3 -m pytest -q              # unit and end-to-end handler tests, no network needed
cfn-lint template.yaml            # template lint
sam validate --lint && sam build  # needs aws-sam-cli (pip install aws-sam-cli)
```

## Deployment

### 1. One-time AWS setup

- An AWS account with the credits applied, region **ap-south-1**.
- Credentials for GitHub Actions, either:
  - **OIDC (recommended):** create an IAM OIDC provider for `token.actions.githubusercontent.com` and a role that
    trusts your repository; give it permission to deploy this stack (CloudFormation, Lambda, IAM role creation,
    API Gateway, DynamoDB, S3, CloudFront, Cognito, Step Functions, Scheduler, SNS, SSM, CloudWatch, Logs,
    Budgets). Store its ARN as secret `AWS_ROLE_ARN`.
  - **Access keys:** an IAM user's `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` as secrets.
- **Bedrock:** in the Bedrock console (ap-south-1) check that Amazon Nova Lite is available to the account
  (Model access page, if your account still shows one). The default model id `apac.amazon.nova-lite-v1:0` is the
  APAC cross-region inference profile. Without access the signs simply use the templates.

### 2. GitHub secrets (Settings → Secrets and variables → Actions)

| Secret | Required | Purpose |
|---|---|---|
| `AWS_ROLE_ARN` or `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` | yes | Deploy credentials |
| `ALERT_EMAIL` | recommended | Control-room alerts, alarms and budget alerts (confirm the two SNS emails) |
| `DEMO_OFFICER_USER`, `DEMO_OFFICER_PASSWORD` | optional | Creates or resets an officer login |
| `DEMO_PATROL_USER`, `DEMO_PATROL_PASSWORD` | optional | Creates or resets a patrol login |

Repository variable `SEED_DEMO=1` (optional) loads the three replay nights and the backtest scorecard.
Passwords need at least 10 characters with upper case, lower case and a digit.

### 3. Deploy

The **Deploy** workflow runs on every push to `main` or `kohra-desk-final` that touches `app/**`, or by hand
(Actions → Deploy → Run workflow). Without AWS secrets it is skipped with a notice. It runs the tests, then
`scripts/deploy.sh`, which:

1. `sam build` and `sam deploy` (stack `kohra-desk`, ap-south-1);
2. uploads `models/*.json` to `s3://<DataBucket>/models/`;
3. writes `frontend/config.js` (`apiUrl`, `region`, `userPoolClientId`, `demo: false`) and syncs `frontend/` to
   the web bucket, then invalidates CloudFront;
4. creates the demo users if their secrets are set, and seeds the replays if `SEED_DEMO=1`.

The same script works from a laptop with AWS credentials: `cd app && ALERT_EMAIL=you@example.com ./scripts/deploy.sh`.

### 4. Officer and patrol users

Self sign-up is off. Besides the optional secrets above:

```bash
POOL=$(aws cloudformation describe-stacks --stack-name kohra-desk --query "Stacks[0].Outputs[?OutputKey=='UserPoolId'].OutputValue" --output text)
aws cognito-idp admin-create-user --user-pool-id "$POOL" --username rsingh \
  --user-attributes Name=name,Value="Inspector R. Singh" Name=email,Value=rsingh@example.com
aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL" --username rsingh --group-name officers
```

The user signs in with the temporary password and sets a new one (the screen handles that step).

## Cost estimate

Assumptions: 5 scheduled invocations a day; two screens open 12 hours a day polling three read routes every
60 s (about 130 000 API requests a month); 20 patrol reports a night during the event; Lambda 256 MB arm64 at
about 100–300 ms; Bedrock about 400 input and 150 output tokens per sign; Polly about 150 characters per
proposal. Figures are order-of-magnitude estimates from public on-demand pricing and exclude free-tier
allowances; check them in the AWS Pricing Calculator for your account.

| Item | Event (2 days) | Per month |
|---|---|---|
| Lambda (all functions) | < $0.05 | < $0.50 |
| API Gateway HTTP API | < $0.05 | about $0.15 |
| DynamoDB on demand + PITR | < $0.05 | < $0.50 |
| Step Functions standard (≈4 transitions per proposal) | < $0.01 | < $0.10 |
| Bedrock Nova Lite (sign wording) | < $0.01 | < $0.10 |
| Polly (spoken signs) | < $0.05 | < $0.50 |
| S3, CloudFront, SNS email, X-Ray, SSM standard parameters | < $0.10 | < $1 |
| CloudWatch: 1 dashboard, 3 alarms, ~8 custom metrics, logs | < $0.50 | about $3–6 |
| Cognito (a handful of users), Budgets (one budget) | $0 | $0 |
| **Total** | **well under $2** | **about $5–10** |

CloudWatch custom metrics and the dashboard are the largest line; delete the dashboard or set
`SchedulesState=DISABLED` outside the fog season to cut the monthly cost to cents. The budget alerts at $20 and
$60 fire long before the $100 credit is at risk.

## Operations runbook

| Situation | What you see | What to do |
|---|---|---|
| Primary feed lagging | Plan shows `feed_status.source = "awc+iem"`; no action needed if `stale` is false | The IEM fallback filled the gap |
| Both feeds stale | `stale-feed` alarm email; plan shows stale; stretches tagged "report missing" | Check aviationweather.gov and IEM. When reports return, rerun: `aws lambda invoke --function-name kohra-desk-run-forecast-prod --payload '{"run":"0000"}' --cli-binary-format raw-in-base64-out out.json` |
| Forecast missing | `forecast-missing` alarm email; stretches show "Forecast missing" | Open-Meteo failed (often its per-IP daily limit). The next run fetches again; to refresh now, rerun the forecast function (same command as above) once api.open-meteo.com answers |
| Midnight report missing | 00:00 summary has `midnight_report_missing: true` | The 00:27 retry reruns automatically; if still missing, rerun by hand later (same command) |
| A run failed | `run-errors` alarm | Read `/aws/lambda/kohra-desk-run-forecast-prod`; the scheduler already retried twice; rerun by hand |
| Bedrock unavailable | Signs show `generated_by: "template"` | Nothing; templates are always safe. To stop calling Bedrock: `aws ssm put-parameter --name /kohra-desk/prod/bedrock_enabled --value false --overwrite` |
| Change the seasonal cap | – | `aws ssm put-parameter --name /kohra-desk/prod/speed_cap_car --value 50 --overwrite` (takes effect in new Lambda containers within minutes; also update `frontend/js/rules.js` so replay mode matches) |
| Roll back a model | Wrong probabilities after a model upload | `aws s3api list-object-versions --bucket <DataBucket> --prefix models/model_0000.json`, then `aws s3api copy-object --bucket <DataBucket> --key models/model_0000.json --copy-source "<DataBucket>/models/model_0000.json?versionId=<old id>"`. New containers load it; to force it immediately, update any function setting or redeploy |
| Proposal stuck | Decision returns 409 "still starting" for more than a minute | Check the execution in the Step Functions console (`kohra-desk-approval-prod`); the proposal expires after 30 minutes and a new report can be sent |
| Restore data | Accidental deletes | DynamoDB point-in-time recovery (35 days) and S3 versioning on the data bucket |
| Out of season | – | Redeploy with `--parameter-overrides SchedulesState=DISABLED` |
