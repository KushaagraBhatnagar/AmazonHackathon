"""METAR feeds: parsing of both formats, unit conversion, freshness and fallback (P1, P10)."""
import datetime as dt
import json
import urllib.error

import pytest
from conftest import load_fixture

from kohra import metar

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 18, 18, 45, tzinfo=UTC)


def test_visibility_conversion():
    assert metar.visibility_m(0.12) == pytest.approx(193.1, abs=0.1)
    assert metar.visibility_m("10+") == 10000
    assert metar.visibility_m("6+") == 10000
    assert metar.visibility_m(10) == 10000
    assert metar.visibility_m(None, "METAR VIAG 181700Z 28004KT 3000 HZ NSC 12/09 Q1017") == 3000
    assert metar.visibility_m(None, "METAR VIDP 181700Z 28004KT CAVOK 12/09 Q1017") == 10000
    assert metar.visibility_m(None, None) is None


def test_normalise_awc():
    obs = metar.normalise_awc(json.loads(load_fixture("awc_metar.json")))
    assert len(obs) == 4
    fg = next(o for o in obs if o["station"] == "VIDP" and o["time"] == "2026-12-18T18:30:00Z")
    assert fg == {"station": "VIDP", "time": "2026-12-18T18:30:00Z", "vis_m": pytest.approx(193.1, abs=0.1),
                  "temp_c": 9.0, "dewpt_c": 8.0, "wind_kt": 0.0, "wind_dir_deg": 0.0, "pressure_hpa": 1018.0,
                  "wx": "FG", "source": "awc"}
    vrb = next(o for o in obs if o["station"] == "VIDP" and o["time"] == "2026-12-18T18:00:00Z")
    assert vrb["wind_dir_deg"] is None and vrb["wx"] == "BR"
    agra = [o for o in obs if o["station"] == "VIAG"]
    assert {o["time"] for o in agra} == {"2026-12-18T18:00:00Z", "2026-12-18T17:00:00Z"}
    assert next(o for o in agra if o["time"].endswith("17:00:00Z"))["vis_m"] == 3000  # from rawOb
    assert next(o for o in agra if o["time"].endswith("18:00:00Z"))["wx"] == ""


def test_normalise_iem_matches_awc_units():
    obs = metar.normalise_iem_csv(load_fixture("iem_asos.csv"))
    assert len(obs) == 3
    fg = obs[1]
    assert fg["station"] == "VIDP" and fg["time"] == "2026-12-18T18:30:00Z" and fg["source"] == "iem"
    assert fg["vis_m"] == pytest.approx(193.1, abs=0.1)
    assert fg["temp_c"] == pytest.approx(9.0) and fg["dewpt_c"] == pytest.approx(8.0)
    assert fg["pressure_hpa"] == pytest.approx(1018, abs=0.5)
    assert obs[2]["wx"] == ""


def test_urls():
    assert metar.awc_url(("VIDP", "VIAG"), 36) == (
        "https://aviationweather.gov/api/data/metar?ids=VIDP%2CVIAG&format=json&hours=36")
    url = metar.iem_url(("VIDP", "VIAG"), dt.date(2026, 12, 17), dt.date(2026, 12, 19))
    assert url.startswith("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=VIDP&station=VIAG")
    assert "report_type=3&report_type=4" in url and "day2=19" in url


class FakeWeb:
    def __init__(self, awc=None, iem=None):
        self.awc, self.iem, self.calls = awc, iem, []

    def __call__(self, url):
        self.calls.append(url)
        body = self.awc if "aviationweather" in url else self.iem
        if isinstance(body, Exception):
            raise body
        return body


def test_fresh_primary_skips_fallback():
    web = FakeWeb(awc=load_fixture("awc_metar.json").encode())
    now = dt.datetime(2026, 12, 18, 18, 40, tzinfo=UTC)
    obs, status = metar.fetch_observations(now, fetch=web)
    assert len(web.calls) == 1
    assert status["source"] == "awc" and status["stale"] is False
    assert status["stations"] == {"VIDP": 10, "VIAG": 40}
    assert status["latest_obs_age_min"] == 10   # newest report across stations


def test_stale_primary_merges_fallback():
    # VIAG's latest AWC report is 18:00; at 19:20 it is 80 min old, beyond Agra's 75-minute allowance
    # (hourly station) -> stale -> IEM is fetched and merged.
    web = FakeWeb(awc=load_fixture("awc_metar.json").encode(), iem=load_fixture("iem_asos.csv").encode())
    obs, status = metar.fetch_observations(dt.datetime(2026, 12, 18, 19, 20, tzinfo=UTC), fetch=web)
    assert len(web.calls) == 2 and status["source"] == "awc+iem"
    assert status["stale"] is True
    vidp_1830 = [o for o in obs if o["station"] == "VIDP" and o["time"] == "2026-12-18T18:30:00Z"]
    assert len(vidp_1830) == 1 and vidp_1830[0]["source"] == "awc"   # primary wins on duplicates


def test_primary_failure_uses_fallback():
    web = FakeWeb(awc=urllib.error.URLError("down"), iem=load_fixture("iem_asos.csv").encode())
    obs, status = metar.fetch_observations(NOW, fetch=web)
    assert status["source"] == "iem" and len(obs) == 3
    assert {o["source"] for o in obs} == {"iem"}


def test_both_feeds_down():
    web = FakeWeb(awc=urllib.error.URLError("down"), iem=urllib.error.URLError("down"))
    obs, status = metar.fetch_observations(NOW, fetch=web)
    assert obs == [] and status["stale"] is True and status["source"] == "none"
    assert status["latest_obs_age_min"] is None


def test_future_reports_dropped():
    web = FakeWeb(awc=load_fixture("awc_metar.json").encode(), iem=b"station,valid\n")
    obs, _ = metar.fetch_observations(dt.datetime(2026, 12, 18, 18, 10, tzinfo=UTC), fetch=web)
    assert all(o["time"] <= "2026-12-18T18:10:00Z" for o in obs)


def test_staleness_follows_each_airports_reporting_interval():
    """Delhi reports every 30 min (stale after 45); Agra reports hourly and skips 00:00 IST (stale after 75)."""
    import datetime as dt
    from kohra import metar
    now = dt.datetime(2026, 12, 19, 18, 42, tzinfo=dt.timezone.utc)
    obs = [
        {"station": "VIDP", "time": "2026-12-19T18:30:00Z"},
        {"station": "VIAG", "time": "2026-12-19T17:30:00Z"},  # 72 min old: Agra's 00:00 IST report is missing
    ]
    status = metar.feed_status(obs, now, ["awc"])
    assert status["stale"] is False and status["stale_stations"] == []
    assert status["stations"] == {"VIDP": 12, "VIAG": 72} and status["latest_obs_age_min"] == 12

    late = metar.feed_status(obs, now + dt.timedelta(minutes=40), ["awc"])  # Delhi 52 min, Agra 112 min
    assert late["stale"] is True and set(late["stale_stations"]) == {"VIDP", "VIAG"}
