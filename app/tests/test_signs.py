"""Sign text: templates, Bedrock output validation and fallback (P6)."""
import json

import pytest

from kohra import config, signs

MT = config.STRETCH_BY_ID["MT"]


class FakeBedrock:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        text = self.payload if isinstance(self.payload, str) else json.dumps(self.payload, ensure_ascii=False)
        return {"output": {"message": {"role": "assistant", "content": [{"text": text}]}}}


GOOD = {"hazard_en": "dense fog", "location_en": "MATHURA KM 110-140", "action_en": "40 KM/H",
        "hazard_hi": "घना कोहरा", "location_hi": "मथुरा किमी 110-140", "action_hi": "40 किमी/घं"}


@pytest.fixture
def bedrock_on(monkeypatch):
    monkeypatch.setenv("BEDROCK_ENABLED", "true")


def test_template_speed_sign():
    s = signs.template_sign(MT, "SPEED", 40)
    assert s["action_en"] == "40 KM/H" and s["location_en"] == "MATHURA KM 110-140"
    assert s["generated_by"] == "template"
    assert signs.validate(s, MT, 40) == []


@pytest.mark.parametrize("mode", ["STOP_CONVOY", "QUEUE_WARNING", "SENSOR_CHECK"])
def test_template_non_speed_has_no_numbers_outside_location(mode):
    s = signs.template_sign(MT, mode, None)
    for key in ("hazard_en", "action_en", "hazard_hi", "action_hi"):
        assert not any(ch.isdigit() for ch in s[key])
    if mode == "QUEUE_WARNING":
        assert s["hazard_en"] == "STOPPED TRAFFIC IN FOG AHEAD" and s["action_en"] == "STOP/CONVOY"


def test_bedrock_used_when_valid(bedrock_on):
    client = FakeBedrock(GOOD)
    s = signs.make_sign(MT, "SPEED", 40, client)
    assert s["generated_by"] == "bedrock" and s["hazard_en"] == "DENSE FOG"
    assert client.calls[0]["modelId"] == "apac.amazon.nova-lite-v1:0"
    assert "Do not write any other number" in client.calls[0]["system"][0]["text"]


@pytest.mark.parametrize("bad", [
    {**GOOD, "action_en": "50 KM/H"},                       # wrong speed
    {**GOOD, "action_en": "40 KM/H NEXT 5 KM"},             # extra number
    {**GOOD, "hazard_en": "FOG 200 M"},                     # number in hazard
    {**GOOD, "location_hi": "मथुरा किमी 110-150"},            # wrong km mark
    {**GOOD, "action_hi": "४० किमी/घं"},                      # Devanagari digits
    {**GOOD, "hazard_en": "EXTREMELY DENSE FOG IN THIS AREA TONIGHT"},  # too long
    {k: v for k, v in GOOD.items() if k != "action_hi"},    # missing chunk
])
def test_hallucinated_numbers_fall_back_to_template(bedrock_on, bad):
    s = signs.make_sign(MT, "SPEED", 40, FakeBedrock(bad))
    assert s == signs.template_sign(MT, "SPEED", 40)


def test_bedrock_error_and_garbage_fall_back(bedrock_on):
    assert signs.make_sign(MT, "SPEED", 40, FakeBedrock(error=RuntimeError("throttled")))["generated_by"] == "template"
    assert signs.make_sign(MT, "SPEED", 40, FakeBedrock("no json here"))["generated_by"] == "template"


def test_json_inside_prose_is_accepted(bedrock_on):
    text = "Here is the sign:\n" + json.dumps(GOOD, ensure_ascii=False) + "\nDone."
    assert signs.make_sign(MT, "SPEED", 40, FakeBedrock(text))["generated_by"] == "bedrock"


def test_bedrock_not_called_when_disabled_or_not_speed(bedrock_on, monkeypatch):
    client = FakeBedrock(GOOD)
    signs.make_sign(MT, "STOP_CONVOY", None, client)
    assert client.calls == []
    monkeypatch.setenv("BEDROCK_ENABLED", "false")
    assert signs.make_sign(MT, "SPEED", 40, client)["generated_by"] == "template" and client.calls == []
