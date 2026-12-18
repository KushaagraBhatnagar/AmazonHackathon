# Context brief: Kohra Desk (Winter Hacks 2026, Team SoftCorner)

Product: a fog planner for highway control rooms (Yamuna Expressway, Greater Noida -> Agra, 5 stretches).
- Evening plan (6 pm, for 00:00-10:00): day-ahead forecast -> fog score per stretch -> Watch (score >= 0.28) / Likely (>= 0.60), draft speed + sign text + patrol position. Never changes a limit by itself.
- Live response: patrol/camera report of visibility (+ nearby airport readings) -> safe speed via stopping-sight-distance formula
  SSD = 0.278*V*2.5 + V^2/(254*f), f=0.35 dry, 0.25 wet/heavy -> officer approves -> Hindi/English sign.
- AWS: EventBridge, Lambda, API Gateway, Step Functions (human approval), DynamoDB, Bedrock Nova Lite (text only), Amplify, SNS. Budget < $10.

## Current forecast model & test (the thing whose ACCURACY we want to improve)
- "Simple model" (likely logistic regression, "a few dozen numbers") trained on winter 2024-25, tested winter 2025-26.
- Inputs: archived day-ahead forecasts (Open-Meteo Previous Runs API): temperature, dew point, humidity, wind, cloud.
- Truth: airport visibility (METAR via Iowa Environmental Mesonet) at Delhi (VIDP), Lucknow (VILK), Amritsar (VIAR), Jaipur (VIJP), Patna (VEPT), Varanasi (VEBN).
  "Dense fog" = visibility <= 200 m any time 00:00-10:00 local.
- 421 airport-nights, 114 dense-fog.
- Results (leave-one-airport-out): POD 82%, false alarm ratio 46%.
  Persistence ("same as yesterday"): 55% / 45%. Open-Meteo visibility at 200 m-2 km cutoffs: 65-76% / 34-39%.
  At Likely level (>=0.60): 62% caught, 33% false.
- Per airport: Amritsar 84/35, Delhi 86/42, Lucknow 88/48, Varanasi 92/48, Patna 54/63, Jaipur 80/67.
- Calibration by score bin: <0.1: 2%, 0.1-0.3: 22%, 0.3-0.5: 26%, 0.5-0.7: 47%, >=0.7: 73%.
- Hourly: 77% foggy hours caught but 65% alert hours false.
- Known miss: 16 Dec 2025 Mathura crash (sudden fog; scores 0.02-0.27). False alarm: 4 Jan 2026 Delhi.
- Gaps: no visibility station on the expressway (Agra airport has no IEM data); tested per airport, not per stretch; only one training winter.

## Constraints
- Hackathon deadline: Sunday 20 Dec 2026 midnight (today is Fri 18 Dec 2026). ~2 days left.
- Must be cheap (Lambda, no always-on SageMaker). Model must be explainable.
- Free/public data only (Open-Meteo, IEM, OSM, MoRTH, possibly IMD, satellite).

## Goal of this research
How can we raise forecast accuracy (higher POD, lower FAR, better calibration, catch sudden/radiation fog like 16 Dec)
in a way that is doable within ~2 days, plus what to cite and what to test.

## Sandbox data access (verified 18 Dec 2026)
- mesonet.agron.iastate.edu (IEM ASOS/METAR): WORKS.
- historical-forecast-api.open-meteo.com: WORKS.
- previous-runs-api.open-meteo.com: reachable but returned "Daily API request limit exceeded" (shared IP). Retry later; fall back to historical-forecast-api.
- www.ncei.noaa.gov (NOAA ISD global-hourly): reachable (301 redirect, follow with -L).
- Also allowed: *.amazonaws.com (NOAA open data on S3), pypi.
- Other hosts (e.g. air-quality-api.open-meteo.com, ensemble-api.open-meteo.com) are NOT allowed; ask the main session if needed.
- Be gentle with Open-Meteo: batch variables/locations per request, cache responses to disk.
- UPDATE: web agent hit Open-Meteo HTTP 429 (daily limit on shared IP) after ~40 calls. Cached raw data + scripts are in research/agent-scripts/web/ (start with run_tests.py) — reuse before calling again.
- UPDATE: IEM has 12+ winters for VIDP/VILK/VIJP; Agra (VIAG) has winter 2023-24 and current winter data (correction to brief).
