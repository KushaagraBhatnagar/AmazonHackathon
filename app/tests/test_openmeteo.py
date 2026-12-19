"""Open-Meteo client: one request for all stretches, model requirements, S3 cache and fallbacks."""
import json
import urllib.parse

from kohra import config, openmeteo

TIMES = [f"2026-12-19T{h:02d}:00" for h in range(24)]


def location(offset=0.0, extra=None):
    hourly = {"time": TIMES, "temperature_2m": [10 + offset] * 24, "dew_point_2m": [9.0] * 24,
              "relative_humidity_2m": [95] * 24, "cloud_cover": [5] * 24, "cloud_cover_low": [0] * 24}
    hourly.update(extra or {})
    return {"latitude": 28.3, "longitude": 77.5, "hourly": hourly}


class FakeWeb:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, url):
        self.calls.append(url)
        if self.fail:
            raise OSError("network down")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if q["models"] == ["ukmo_seamless"]:
            return json.dumps([location(extra={"visibility": [150.0] * 24}) for _ in range(5)]).encode()
        return json.dumps([location(i) for i in range(5)]).encode()


def test_single_request_for_all_stretches():
    web = FakeWeb()
    out = openmeteo.fetch_forecast([], web)
    assert len(web.calls) == 1
    q = urllib.parse.parse_qs(urllib.parse.urlparse(web.calls[0]).query)
    assert q["latitude"] == [",".join(f"{s.lat:.2f}" for s in config.STRETCHES)]
    assert q["models"] == ["best_match"] and q["timezone"] == ["Asia/Kolkata"]
    assert q["hourly"][0].split(",") == list(openmeteo.BASE_HOURLY)
    assert list(out) == ["GN", "JW", "NJ", "MT", "AG"]
    assert out["MT"]["temperature_2m"][0] == 13 and out["MT"]["model"] == "best_match"


def test_forecast_requirements_honoured():
    web = FakeWeb()
    req = {"forecast_requirements": {"hourly": ["visibility"], "model_for": {"visibility": "ukmo_seamless"}}}
    out = openmeteo.fetch_forecast([req], web)
    assert len(web.calls) == 2
    assert out["GN"]["visibility"][0] == 150.0
    assert "visibility" not in urllib.parse.parse_qs(urllib.parse.urlparse(web.calls[0]).query)["hourly"][0]


def test_cache_reuse_and_night_runs_use_evening_forecast(aws_env):
    s3, web = aws_env["s3"], FakeWeb()
    fc, src = openmeteo.forecast_for_run(s3, "kohra-data-test", "2026-12-19", "1800", [], web)
    assert src == "live" and len(web.calls) == 1
    fc2, src2 = openmeteo.forecast_for_run(s3, "kohra-data-test", "2026-12-19", "2200", [], web)
    assert src2 == "cache" and fc2 == fc and len(web.calls) == 1


def test_live_failure_uses_any_cached_forecast(aws_env):
    s3 = aws_env["s3"]
    openmeteo.save_cached(s3, "kohra-data-test", "2026-12-19", "1800", {"GN": {"time": []}})
    s3.delete_object(Bucket="kohra-data-test", Key=openmeteo.cache_key("2026-12-19", "1800"))
    openmeteo.save_cached(s3, "kohra-data-test", "2026-12-19", "2200", {"GN": {"time": ["x"]}})
    fc, src = openmeteo.forecast_for_run(s3, "kohra-data-test", "2026-12-19", "1800", [], FakeWeb(fail=True))
    assert src == "stale-cache" and fc == {"GN": {"time": ["x"]}}


def test_no_forecast_at_all(aws_env):
    fc, src = openmeteo.forecast_for_run(aws_env["s3"], "kohra-data-test", "2026-12-20", "1800", [],
                                         FakeWeb(fail=True))
    assert fc is None and src == "none"
