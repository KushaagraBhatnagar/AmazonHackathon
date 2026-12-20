"""Amazon Bedrock (Nova Lite) writes the control-room brief in English and Hindi.

The model only words the plan: levels, probabilities and actions are computed before this call
and passed in. If Bedrock is unavailable, a template brief is used so the plan never fails.
"""
import json
import os

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")

SYSTEM = ("You write the evening fog brief for the Yamuna Expressway control room. "
          "Use ONLY the facts in the JSON. Never change a level, probability, time or action, and never "
          "suggest a speed limit (speeds come only from live visibility reports approved by an officer). "
          "Write 3-5 short lines in English, then the same in simple Hindi (Devanagari). No markdown headings.")


def template_brief(plan):
    lines = [f"Fog plan for the night of {plan['night']} (00:00–10:00)."]
    for s in plan["stretches"]:
        if s["level"] != "CLEAR":
            lines.append(f"{s['name']}: {s['level']} ({round(s['probability'] * 100)}%) – {s['actions'][0]}.")
    if len(lines) == 1:
        lines.append("No stretch above Watch level. Normal operations.")
    return "\n".join(lines)


def brief(plan):
    facts = {"night": plan["night"], "stretches": [
        {k: s[k] for k in ("name", "level", "probability", "actions")} | {"why": [r["text"] for r in s["reasons"]]}
        for s in plan["stretches"]]}
    try:
        import boto3
        from botocore.config import Config
        client = boto3.client("bedrock-runtime", config=Config(read_timeout=12, retries={"max_attempts": 1}))
        resp = client.converse(
            modelId=MODEL_ID,
            system=[{"text": SYSTEM}],
            messages=[{"role": "user", "content": [{"text": json.dumps(facts, ensure_ascii=False)}]}],
            inferenceConfig={"maxTokens": 400, "temperature": 0.2},
        )
        text = resp["output"]["message"]["content"][0]["text"].strip()
        return {"text": text, "source": f"Amazon Bedrock ({MODEL_ID})"}
    except Exception as e:  # noqa: BLE001 - any Bedrock failure falls back to the template
        return {"text": template_brief(plan), "source": f"template (Bedrock unavailable: {type(e).__name__})"}
