# Kohra Desk

Fog planner for the Yamuna Expressway control room (Amazon Winter Hacks 2026).

- **Evening plan (18:00 IST):** scores dense-fog risk for 5 expressway stretches. It uses a 9-feature logistic
  regression trained on airport METARs and day-ahead forecasts. Each stretch gets a Watch or Likely level, its top
  reasons and patrol actions.
- **Live response:** a patrol or camera reports visibility, the app works out a stopping-sight-distance safe speed,
  and drafts an English and Hindi sign. An officer approves it through Step Functions, and only then is it published.
- **Built on AWS:** EventBridge Scheduler, Lambda, API Gateway, DynamoDB, Step Functions, Bedrock (Nova Lite), SNS
  and Amplify.

| Folder | Contents |
|---|---|
| [`app/`](app/README.md) | The deployable AWS app (SAM template, Lambdas, dashboard, tests) and deploy steps |
| [`research/`](research/04-final-plan.md) | Accuracy research, experiments and the trained model |
