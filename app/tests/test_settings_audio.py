"""SSM-backed settings and Polly audio."""
import io

import boto3
from moto import mock_aws

from kohra import audio, config, safety


def test_settings_from_ssm(monkeypatch):
    with mock_aws():
        ssm = boto3.client("ssm")
        ssm.put_parameter(Name="/kohra-desk/test/speed_cap_car", Value="50", Type="String")
        ssm.put_parameter(Name="/kohra-desk/test/polly_enabled", Value="true", Type="String")
        monkeypatch.setenv("SETTINGS_PREFIX", "/kohra-desk/test")
        config.clear_cache()
        assert config.speed_caps() == (50, 40)
        assert config.flag("polly_enabled") is True and config.flag("bedrock_enabled") is False
        assert safety.propose("GN", 100, "dry", False, "patrol")["speed_car"] == 50


def test_defaults_without_ssm():
    assert config.speed_caps() == (60, 40)
    assert config.flag("onset_tag_enabled") is False


class FakePolly:
    def __init__(self, fail_neural=False):
        self.calls, self.fail_neural = [], fail_neural

    def synthesize_speech(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_neural and kwargs["Engine"] == "neural":
            raise RuntimeError("voice not available")
        return {"AudioStream": io.BytesIO(b"ID3fake")}


SIGN = {"hazard_en": "DENSE FOG", "location_en": "MATHURA KM 110-140", "action_en": "40 KM/H",
        "hazard_hi": "घना कोहरा", "location_hi": "मथुरा किमी 110-140", "action_hi": "40 किमी/घं"}


def test_spoken_text_expands_abbreviations():
    hindi, english = audio.spoken_text(SIGN, "hi"), audio.spoken_text(SIGN, "en")
    assert hindi.startswith("घना कोहरा.") and "किलोमीटर प्रति घंटा" in hindi and "DENSE" not in hindi
    assert "110 से 140" in hindi
    assert english.startswith("DENSE FOG.") and "40 kilometres per hour" in english and "110 to 140" in english


def test_each_language_is_read_in_its_own_language(aws_env, monkeypatch):
    """English numbers must not be read in Hindi."""
    monkeypatch.setenv("POLLY_ENABLED", "true")
    polly = FakePolly()
    audio.synthesize(polly, aws_env["s3"], "kohra-data-test", "p-3", SIGN)
    assert [(c["LanguageCode"], c["Text"].split(".")[0]) for c in polly.calls] == [
        ("hi-IN", "घना कोहरा"), ("en-IN", "DENSE FOG")]


def test_synthesize_with_fallback_voice(aws_env, monkeypatch):
    monkeypatch.setenv("POLLY_ENABLED", "true")
    polly = FakePolly(fail_neural=True)
    key = audio.synthesize(polly, aws_env["s3"], "kohra-data-test", "p-1", SIGN)
    assert key == "audio/p-1.mp3"
    assert [c["VoiceId"] for c in polly.calls] == ["Kajal", "Aditi", "Aditi"]
    assert aws_env["s3"].get_object(Bucket="kohra-data-test", Key=key)["Body"].read() == b"ID3fake" * 2
    url = audio.presigned_url(aws_env["s3"], "kohra-data-test", key)
    assert "audio/p-1.mp3" in url and "Signature" in url


def test_synthesize_off_by_default(aws_env):
    assert audio.synthesize(FakePolly(), aws_env["s3"], "kohra-data-test", "p-2", SIGN) is None
