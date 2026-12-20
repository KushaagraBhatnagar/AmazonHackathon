# Kohra Desk – the AWS app

Fog planner for the Yamuna Expressway control room. At 18:00 IST each evening it scores dense-fog risk for
5 stretches using the model in `research/experiments/model_recommended.json`. Officers turn live visibility
reports into bilingual speed signs, and no sign changes without their approval.

## Architecture

```
EventBridge Scheduler (18:00 IST)
        │
        ▼
 EveningPlan Lambda ──► Open-Meteo forecast (best_match, night means)
        │           └─► IEM METAR at VIDP / VIAG (evening obs + last night's fog)
        │           └─► 9-feature logistic regression (pure Python) → Watch / Likely + top reasons
        │           └─► Amazon Bedrock (Nova Lite): English + Hindi brief (wording only, falls back to template)
        ├─► DynamoDB (plans + reports)
        └─► SNS email to the control room

Dashboard (Amplify Hosting) ──► API Gateway (HTTP API) ──► Api Lambda
   patrol/camera visibility report → stopping-sight-distance safe speed → draft EN/HI sign
        └─► Step Functions: wait for officer (task token) → approved? → SNS publish sign update
```

| AWS service | What it does here |
|---|---|
| EventBridge Scheduler | Runs the evening plan at 18:00 Asia/Kolkata |
| Lambda (3 functions) | Plan scoring, dashboard API, approval-token step |
| API Gateway HTTP API | Dashboard backend |
| DynamoDB | Stores plans and visibility reports (on-demand billing) |
| Step Functions | Human-in-the-loop approval (`waitForTaskToken`, 30-minute timeout) |
| Bedrock (Nova Lite) | Writes the control-room brief in English and Hindi from computed facts |
| SNS | Emails the evening plan and approved sign updates |
| Amplify Hosting | Hosts the dashboard |

Expected cost is well under $10 a month: everything is serverless and pay-per-request, with one plan run a day.

## Deploy (about 20 minutes)

Prerequisites: AWS CLI configured (`aws configure`), SAM CLI, Python 3.12. In the Bedrock console → Model access,
enable **Amazon Nova Lite**.

```bash
cd app
sam build
sam deploy --guided
#   Stack name: kohra-desk     Region: us-east-1
#   AlertEmail: your email (confirm the SNS email you receive)
#   BedrockModelId: keep default (us-east-1). For ap-south-1 use apac.amazon.nova-lite-v1:0
#   "ApiFunction has no authentication. Is this okay?" -> y
```

If `sam build` complains about Python 3.12 not being installed, either install it, run `sam build --use-container`
(needs Docker), or change `Runtime: python3.12` in `template.yaml` to your local version (3.11 or 3.13).

Copy the `ApiUrl` output into `frontend/config.js`, then check it:

```bash
curl -X POST "$API/plan/run"     # live plan with real Open-Meteo + METAR data
curl "$API/plan"
curl "$API/speed?visibility_m=60"
```

### Host the dashboard on Amplify

1. Zip the **contents** of `frontend/`, so that `index.html` is at the root of the zip.
2. In the AWS Console, go to **Amplify → Create new app → Deploy without Git**, and drag the zip in.
3. Open the Amplify URL and press **Run plan now**.

## Tests

```bash
pip install pytest moto boto3
python -m pytest app/tests -q
```

The tests cover:
- feature building from real-format Open-Meteo and IEM data
- leakage rules (only evening observations)
- scoring and imputation
- stopping-sight-distance safe speed
- the full API flow (plan → report → approve → 409 on double approval) against mocked AWS

The scorer reproduces the research numbers on `nights.csv`: 995 airport-nights, AUC 0.92, Watch POD 0.86 / FAR 0.44
(in-sample).

## Design rules

- **The model decides the level; the LLM only words it.** Bedrock gets the computed facts and is told never to change
  levels or suggest speeds. If Bedrock fails, the plan still goes out with a template brief.
- **No speed is set automatically.** Speeds come from live visibility reports through the SSD formula, and an officer
  approves or edits them in Step Functions.
- **It is honest about missing data.** Missing inputs are filled with the training medians and listed. If an airport
  has no evening METAR, the stretch falls back to the other airport and the card says so.
- **Stretch scores are extrapolated** from airport-trained data. There is no visibility truth on the expressway itself.
