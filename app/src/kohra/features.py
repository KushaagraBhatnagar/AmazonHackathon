"""Live inputs: Open-Meteo forecast + IEM METAR observations -> the 9 model features.

Feature definitions match research/experiments/build_dataset.py:
  * night D = 00:00-10:00 IST; forecast night means use hours 00..09 IST of day D (best_match);
  * evening obs = last METAR in the 1.5 h up to the anchor (18:00 IST on D-1, or now if earlier);
  * 3-h trend = gap(anchor) - gap(anchor - 3 h);
  * persistence = log10 of last night's (D-1, 00-10 IST) lowest visibility, floored at 25 m, needs >= 4 reports.
"""
import csv
import io
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "KohraDesk/1.0 (Winter Hacks 2026)"}


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def target_night(now_ist):
    """Night being planned: tomorrow's 00-10 IST if it's afternoon/evening, else tonight's."""
    d = now_ist.date()
    return d + timedelta(days=1) if now_ist.hour >= 12 else d


# ---------------- Open-Meteo ----------------

def fetch_forecast(points):
    """points: list of (lat, lon). One call for all points (Open-Meteo rate limits are per IP)."""
    q = {
        "latitude": ",".join(f"{p[0]:.3f}" for p in points),
        "longitude": ",".join(f"{p[1]:.3f}" for p in points),
        "hourly": "temperature_2m,dew_point_2m,relative_humidity_2m,cloud_cover",
        "models": "best_match",
        "timezone": "Asia/Kolkata",
        "forecast_days": 3,
    }
    data = json.loads(_get("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)))
    return data if isinstance(data, list) else [data]


def forecast_features(om, night):
    """Night means (00..09 IST on `night`) of T, Td, RH, CC from one Open-Meteo location object."""
    h = om["hourly"]
    prefix = night.isoformat()
    idx = [i for i, t in enumerate(h["time"]) if t.startswith(prefix) and int(t[11:13]) <= 9]
    out = {}
    for key, var in [("prev_bm_T", "temperature_2m"), ("prev_bm_Td", "dew_point_2m"),
                     ("prev_bm_RH", "relative_humidity_2m"), ("prev_bm_CC", "cloud_cover")]:
        vals = [h[var][i] for i in idx if h.get(var) and h[var][i] is not None]
        out[key] = sum(vals) / len(vals) if len(vals) >= 8 else None
    return out


# ---------------- IEM METAR ----------------

def fetch_metars(stations, night):
    start = night - timedelta(days=2)
    end = night + timedelta(days=1)
    q = [("station", s) for s in stations] + [
        ("data", d) for d in ("tmpf", "dwpf", "sknt", "vsby", "wxcodes")] + [
        ("year1", start.year), ("month1", start.month), ("day1", start.day),
        ("year2", end.year), ("month2", end.month), ("day2", end.day),
        ("tz", "Etc/UTC"), ("format", "onlycomma"), ("missing", "M"),
        ("report_type", 3), ("report_type", 4)]
    text = _get("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + urllib.parse.urlencode(q), timeout=15)
    return parse_metars(text)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_metars(text):
    """CSV -> {station: [obs sorted by time]} with times in IST and SI units."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            t = datetime.strptime(row["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).astimezone(IST)
        except (KeyError, ValueError):
            continue
        tf, dwf, vs = _num(row.get("tmpf")), _num(row.get("dwpf")), _num(row.get("vsby"))
        out.setdefault(row["station"], []).append({
            "t": t,
            "temp": (tf - 32) / 1.8 if tf is not None else None,
            "dew": (dwf - 32) / 1.8 if dwf is not None else None,
            "wind": _num(row.get("sknt")),
            "vis_m": vs * 1609.344 if vs is not None else None,
            "wx": row.get("wxcodes") or "",
        })
    for obs in out.values():
        obs.sort(key=lambda o: o["t"])
    return out


def _last(obs, end, span_h=1.5):
    lo = end - timedelta(hours=span_h)
    cand = [o for o in obs if lo < o["t"] <= end]
    return cand[-1] if cand else None


def obs_features(obs, night, now_ist):
    """Evening observation + persistence features for one station."""
    d_minus_1 = datetime(night.year, night.month, night.day, tzinfo=IST) - timedelta(days=1)
    anchor = min(now_ist, d_minus_1 + timedelta(hours=18))
    f = {"o18_dpd": None, "o18_wind": None, "o_dpd_trend3h": None, "o18_vis_km": None, "prev_logvis": None}
    info = {"obs_time": None, "last_night_min_vis_m": None}
    e18 = _last(obs, anchor)
    e15 = _last(obs, anchor - timedelta(hours=3))
    if e18:
        info["obs_time"] = e18["t"].strftime("%d %b %H:%M IST")
        if e18["temp"] is not None and e18["dew"] is not None:
            f["o18_dpd"] = e18["temp"] - e18["dew"]
        f["o18_wind"] = e18["wind"]
        if e18["vis_m"] is not None:
            f["o18_vis_km"] = min(e18["vis_m"], 10000) / 1000
        if e15 and f["o18_dpd"] is not None and e15["temp"] is not None and e15["dew"] is not None:
            f["o_dpd_trend3h"] = f["o18_dpd"] - (e15["temp"] - e15["dew"])
    prev = [o["vis_m"] for o in obs
            if d_minus_1 <= o["t"] < d_minus_1 + timedelta(hours=10) and o["vis_m"] is not None]
    if len(prev) >= 4:
        f["prev_logvis"] = math.log10(max(min(prev), 25))
        info["last_night_min_vis_m"] = round(min(prev))
    return f, info
