# Kohra Desk: a fog planner for highway control rooms

Winter Hacks 2026 · Team SoftCorner

Every evening Kohra Desk tells the Yamuna Expressway control room which stretches may get dense fog. It
re-checks the forecast at 22:00 and again at midnight with the latest airport reports. When a patrol or camera
reports fog, it proposes a safe speed, the sign text and the warning for the stretches behind, and **an officer
approves every change before any driver sees it**.

> The forecast prepares. A live signal activates. An officer approves.

![Control room, replay of 30 December 2025](docs/screenshots/control-2025-12-30.png)

## What is in this repository

| Folder | What it is |
|---|---|
| [`app/`](app/README.md) | The application: AWS SAM template, Lambda code, Step Functions approval workflow, tests, deploy scripts |
| [`app/frontend/`](app/frontend/README.md) | Control-room screen, patrol phone form, public scorecard; works offline in replay mode |
| [`app/models/`](app/models/README.md) | The three production models (18:00 plan, 22:00 check, 00:00 update) as small JSON files |
| [`app/CONTRACT.md`](app/CONTRACT.md) | Interfaces between data feeds, features, models, API and screen |
| [`docs/FINAL-BUILD-PLAN.md`](docs/FINAL-BUILD-PLAN.md) | Every improvement considered, and whether it was adopted, tested or skipped, with reasons |
| [`docs/ROUND3-RESULTS.md`](docs/ROUND3-RESULTS.md) | Round 3 accuracy tests and the live 2026-27 holdout |
| [`research/MASTER-PLAN.md`](research/MASTER-PLAN.md) | Rounds 1 and 2: every model version, data source and result |
| `research/` | Research reports, experiment code and result tables |
| `.github/workflows/` | CI (tests and template lint) and deployment to AWS |

## How it works on AWS

| Step | AWS service |
|---|---|
| 18:00 plan, 22:00 check, 00:00 update, 10:00 scorecard | EventBridge Scheduler → Lambda |
| Live airport reports (aviationweather.gov, IEM as fallback) and Open-Meteo forecast | Lambda, cached in S3 |
| Fog score with top reasons | Lambda (logistic regression from a JSON file in S3, no ML runtime) |
| Plans, reports, approvals, audit log, scorecard | DynamoDB |
| Patrol report → safe speed → wait for officer | API Gateway + Cognito → Step Functions (`waitForTaskToken`) |
| Sign wording (Hindi and English, numbers fixed by rules) | Amazon Bedrock (Nova Lite), with a template fallback |
| Audio announcement | Amazon Polly |
| Alerts to the control room | Amazon SNS |
| Screen | S3 + CloudFront |
| Monitoring and cost guard | CloudWatch dashboard and alarms, X-Ray, AWS Budgets |

Details, cost estimate and runbook: [`app/README.md`](app/README.md).

## Accuracy, honestly

Tested on six North-India airports over two winters, each airport scored by a model that never saw it
(995 airport-nights, 201 dense-fog nights):

| Run | Watch CSI | Watch false alarms | Likely CSI | Likely false alarms |
|---|---|---|---|---|
| Original evening model (rebuild) | 0.46 | 48% | – | – |
| 18:00 plan (adds the 6 pm airport report and last night's fog) | 0.52 | 42% | 0.35 | 31% |
| 00:00 update (adds the 22:00 and 00:00 reports) | 0.56 | 37% | 0.54 | 17% |

The Likely figures are scored on the 01:00–10:00 target, so the two Likely rows compare fairly.

On the unseen winter 2026-27 so far, the plan still missed about half of the dense-fog nights. That is why the
live patrol report, not the forecast, is what changes a speed. The full numbers are in
[`docs/ROUND3-RESULTS.md`](docs/ROUND3-RESULTS.md).

## Run it

```bash
cd app
pip install -r requirements-dev.txt
python3 -m pytest -q                       # unit and integration tests (AWS mocked)
python3 -m http.server -d frontend 8080    # open http://localhost:8080/?demo=1 for replay mode
```

Deploy: add the AWS secrets described in [`app/README.md`](app/README.md#deployment), then push. GitHub Actions
runs `app/scripts/deploy.sh`.

## Data and credits

Iowa Environmental Mesonet (airport METAR archive), aviationweather.gov (live METAR), Open-Meteo (CC BY 4.0),
MoRTH *Road Accidents in India 2023*. The safe speed uses the IRC stopping-sight-distance formula.
