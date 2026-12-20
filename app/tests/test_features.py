"""Tests for kohra.features: leakage guard, unit conversions, and parity with the Round 2 training table."""
import datetime as dt
import math
import pathlib
import random
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app" / "src"))

from kohra.features import compute_features, issue_time_utc, obs_from_iem_row  # noqa: E402

NIGHT = dt.date(2026, 1, 4)


def ob(time, vis=5000.0, t=12.0, td=10.0, wind=2.0, station="VIDP", wx="", p=1016.0, drct=270.0):
    return {"station": station, "time": time, "vis_m": vis, "temp_c": t, "dewpt_c": td, "wind_kt": wind,
            "wind_dir_deg": drct, "pressure_hpa": p, "wx": wx, "source": "awc"}


def forecast_for(night, T=10.0):
    times, start = [], dt.datetime(night.year, night.month, night.day) - dt.timedelta(days=1)
    for h in range(48):
        times.append((start + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M"))
    n = len(times)
    return {"time": times, "temperature_2m": [T] * n, "dew_point_2m": [8.0] * n,
            "relative_humidity_2m": [90.0] * n, "cloud_cover": [20.0] * n, "cloud_cover_low": [5.0] * n,
            "model": "best_match"}


def test_issue_times():
    assert issue_time_utc("1800", NIGHT).isoformat() == "2026-01-03T12:30:00+00:00"
    assert issue_time_utc("2200", NIGHT).isoformat() == "2026-01-03T16:30:00+00:00"
    assert issue_time_utc("0000", NIGHT).isoformat() == "2026-01-03T18:30:00+00:00"


def test_leakage_guard_drops_future_and_other_stations():
    base = [ob("2026-01-03T12:00:00Z", vis=3000), ob("2026-01-03T12:30:00Z", vis=2500)]
    future = [ob("2026-01-03T13:00:00Z", vis=50, wx="FG"), ob("2026-01-04T01:00:00Z", vis=50, wx="FG")]
    other = [ob("2026-01-03T12:30:00Z", vis=50, wx="FG", station="VIAG")]
    a = compute_features("1800", NIGHT, base, forecast_for(NIGHT), "VIDP")
    b = compute_features("1800", NIGHT, base + future + other, forecast_for(NIGHT), "VIDP")
    assert a == b
    assert b["o18_vis_km"] == pytest.approx(2.5)
    assert b["_dense_before_issue"] is False
    assert b["_obs_age_min"] == pytest.approx(0.0)


def test_later_run_sees_night_reports_but_not_after_issue():
    obs = [ob("2026-01-03T12:30:00Z", vis=2500), ob("2026-01-03T16:30:00Z", vis=150, wx="FG"),
           ob("2026-01-03T18:00:00Z", vis=100, wx="FG"), ob("2026-01-03T19:00:00Z", vis=30, wx="FG")]
    f22 = compute_features("2200", NIGHT, obs, None, "VIDP")
    assert f22["o22_fg"] == 1.0 and f22["_dense_before_issue"] is True
    assert "o00_logvis" not in f22
    f00 = compute_features("0000", NIGHT, obs, None, "VIDP")
    assert f00["o00_logvis"] == pytest.approx(2.0)          # 100 m, the 19:00Z report is after issue
    assert f00["o00_minlogvis"] == pytest.approx(2.0)
    assert f00["_obs_age_min"] == pytest.approx(30.0)
    assert f00["d2200_0000_logvis"] == pytest.approx(2.0 - math.log10(150))


def test_snapshot_window_is_90_minutes():
    old = [ob("2026-01-03T10:59:00Z", vis=800)]           # 16:29 IST, more than 1.5 h before 18:00
    f = compute_features("1800", NIGHT, old, None, "VIDP")
    assert f["o18_vis_km"] is None and f["o18_dpd"] is None
    assert f["_obs_age_min"] == pytest.approx(91.0)


def test_caps_floors_and_flags():
    obs = [ob("2026-01-03T12:30:00Z", vis=20000, wx="HZ"), ob("2026-01-03T09:30:00Z", t=15, td=9)]
    f = compute_features("1800", NIGHT, obs, None, "VIDP")
    assert f["o18_vis_km"] == 10.0 and f["o18_logvis"] == pytest.approx(4.0)
    assert f["o18_hz"] == 1.0 and f["o18_br"] == 0.0
    assert f["o_dpd_trend3h"] == pytest.approx(2.0 - 6.0)
    obs = [ob("2026-01-03T12:30:00Z", vis=0.0, wx="FG")]
    f = compute_features("1800", NIGHT, obs, None, "VIDP")
    assert f["o18_logvis"] == pytest.approx(math.log10(25))


def test_prev_logvis_needs_four_reports_in_previous_night():
    # night D-1 = 00:00-10:00 IST on 3 Jan = 2 Jan 18:30Z - 3 Jan 04:30Z
    obs = [ob(f"2026-01-02T{h:02d}:30:00Z", vis=v) for h, v in [(19, 400), (21, 10), (23, 900)]]
    assert compute_features("1800", NIGHT, obs, None, "VIDP")["prev_logvis"] is None
    obs.append(ob("2026-01-03T04:00:00Z", vis=1200))
    assert compute_features("1800", NIGHT, obs, None, "VIDP")["prev_logvis"] == pytest.approx(math.log10(25))
    obs.append(ob("2026-01-03T04:30:00Z", vis=1))           # 10:00 IST: outside the window
    assert compute_features("1800", NIGHT, obs, None, "VIDP")["prev_logvis"] == pytest.approx(math.log10(25))


def test_forecast_means_and_missing():
    fc = forecast_for(NIGHT)
    i = fc["time"].index("2026-01-04T03:00")
    fc["temperature_2m"][i] = 20.0
    f = compute_features("1800", NIGHT, [], fc, "VIDP")
    assert f["prev_bm_T"] == pytest.approx(11.0) and f["prev_bm_RH"] == pytest.approx(90.0)
    fc["temperature_2m"][i] = None
    f = compute_features("1800", NIGHT, [], fc, "VIDP")
    assert f["prev_bm_T"] is None and f["prev_bm_RH"] is None
    assert compute_features("1800", NIGHT, [], None, "VIDP")["prev_bm_CC"] is None


def test_unit_conversions_from_iem_row():
    row = {"station": "VIDP", "valid": "2026-01-03 12:30", "tmpf": "50.00", "dwpf": "M", "sknt": "3.00",
           "drct": "270.00", "vsby": "0.12", "alti": "30.00", "wxcodes": "FG"}
    o = obs_from_iem_row(row)
    assert o["time"] == "2026-01-03T12:30:00Z"
    assert o["temp_c"] == pytest.approx(10.0) and o["dewpt_c"] is None
    assert o["vis_m"] == pytest.approx(193.12128)
    assert o["pressure_hpa"] == pytest.approx(1015.917)


def test_wind_direction_and_season():
    f = compute_features("1800", NIGHT, [ob("2026-01-03T12:30:00Z", drct=90.0)], None, "VIDP")
    assert f["o18_wdir_sin"] == pytest.approx(1.0) and f["o18_wdir_cos"] == pytest.approx(0.0, abs=1e-12)
    f = compute_features("1800", NIGHT, [ob("2026-01-03T12:30:00Z", wind=0.0, drct=None)], None, "VIDP")
    assert (f["o18_wdir_sin"], f["o18_wdir_cos"]) == (0.0, 0.0)
    assert f["doy_sin"] == pytest.approx(math.sin(2 * math.pi * 4 / 365))


# ---------------------------------------------------------------- parity with the Round 2 table
DATA = ROOT / "research" / "experiments" / "data"
PARITY = ["prev_bm_T", "prev_bm_Td", "prev_bm_RH", "prev_bm_CC", "o18_dpd", "o18_wind", "o_dpd_trend3h",
          "o18_vis_km", "prev_logvis", "o22_logvis", "o22_dpd", "o22_dpd_tr", "o22_wind", "o22_br", "o22_fg",
          "o22_cool", "o22_minlogvis", "o00_logvis", "o00_dpd", "o00_dpd_tr", "o00_wind", "o00_br", "o00_fg",
          "o00_cool", "o00_minlogvis", "o22_fog_already", "o00_fog_already", "o18_logvis", "o18_hz"]
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]


@pytest.mark.skipif(not (DATA / "nights_r2.csv").exists() or not (DATA / "iem" / "VIDP.csv").exists()
                    or not (DATA / "openmeteo" / "prev_VIDP.json").exists(),
                    reason="raw cached archive (gitignored) not present")
def test_parity_with_round2_table():
    sys.path.insert(0, str(ROOT / "research" / "experiments" / "round3"))
    import rawdata
    rows = rawdata.read_csv_rows(DATA / "nights_r2.csv")
    rows = [r for r in rows if r["prev_bm_RH"] not in ("", None)]
    random.Random(7).shuffle(rows)
    per = {a: [r for r in rows if r["airport"] == a][:15] for a in AIRPORTS}
    sample = [r for a in AIRPORTS for r in per[a]]
    assert len(sample) >= 50
    obs = {a: rawdata.ObsIndex(rawdata.iem_obs(a)) for a in AIRPORTS}
    fc = {a: rawdata.openmeteo_forecast(DATA / "openmeteo" / f"prev_{a}.json") for a in AIRPORTS}
    checked = 0
    for r in sample:
        night = dt.date.fromisoformat(r["night"])
        near = obs[r["airport"]].near(night)
        f = compute_features("0000", night, near, fc[r["airport"]], r["airport"])
        for k in PARITY:
            want = None if r[k] == "" else float(r[k])
            got = f.get(k)
            if want is None:
                assert got is None, (r["airport"], r["night"], k, got)
            else:
                assert got is not None and abs(got - want) <= 1e-6 * max(1.0, abs(want)), \
                    (r["airport"], r["night"], k, got, want)
            checked += 1
        # 18:00 features must not depend on the run (no leakage from later reports)
        f18 = compute_features("1800", night, near, fc[r["airport"]], r["airport"])
        for k in PARITY[:9]:
            assert f18[k] == f[k]
    assert checked >= 50 * len(PARITY)
