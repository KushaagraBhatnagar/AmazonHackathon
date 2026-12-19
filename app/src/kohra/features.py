"""Feature computation shared by training (research/experiments/round3) and the live Lambda runs.

Pure standard library: no numpy or pandas, so it runs in AWS Lambda as is.

    compute_features(run, night, obs, forecast, station) -> dict[str, float | None]

* ``run``: "1800", "2200" or "0000". The 18:00 and 22:00 runs for night D are issued on D-1 (IST); the
  00:00 run is issued at 00:00 IST on D.
* ``night``: ``datetime.date`` D. Night D means 00:00-10:00 IST on date D.
* ``obs``: normalised observations (CONTRACT section 2): ``{"station", "time" (UTC ISO-8601), "vis_m",
  "temp_c", "dewpt_c", "wind_kt", "wind_dir_deg", "pressure_hpa", "wx", "source"}``.
* ``forecast``: Open-Meteo hourly dict in Asia/Kolkata local time (CONTRACT section 3), or None.
* ``station``: ICAO id whose observations are used (others are dropped).

Leakage guard: every observation later than the run's issue time, and every observation for another station,
is dropped before anything else is computed.

The definitions reproduce research/experiments/build_dataset.py (round 1: prev_bm_*, prev_logvis,
o_dpd_trend3h) and research/experiments/round2/build_round2.py (snapshots o18_*, o22_*, o00_*):
* Snapshot at time T = the last report with IST time in (T - 1.5 h, T] that has a visibility or a temperature.
  (Round 1 used the last report in the window without that check; it is used for o_dpd_trend3h only.)
* ``logvis`` = log10 of visibility in metres, capped at 10 km and floored at 25 m.
* ``prev_logvis`` = log10(max(lowest visibility in [D-1 00:00, D-1 10:00) IST, 25 m)), needs >= 4 reports.
* ``prev_bm_*`` = mean of the hourly forecast over 00:00-09:00 IST on D (10 hours); None if any hourly
  temperature in that window is missing.
* ``oXX_minlogvis`` / ``oXX_fog_already`` use all reports in (18:00 D-1, T].

Times: IST = UTC + 5:30 (no daylight saving).
"""
import datetime as _dt
import math

IST = _dt.timedelta(hours=5, minutes=30)
DENSE_M = 202.0
SNAP_SPAN = _dt.timedelta(hours=1.5)
RUNS = ("1800", "2200", "0000")

# Every feature this module can produce (the final models use a subset; see app/models/*.json).
FORECAST_FEATURES = ["prev_bm_T", "prev_bm_Td", "prev_bm_RH", "prev_bm_CC", "prev_bm_CCL"]
SEASON_FEATURES = ["doy_sin", "doy_cos"]
_SNAP_KEYS = ["vis_km", "logvis", "dpd", "t", "wind", "br", "hz", "fg"]


def issue_time_ist(run, night):
    """Naive IST datetime of the run's issue time for night D."""
    d0 = _dt.datetime(night.year, night.month, night.day)
    if run == "1800":
        return d0 - _dt.timedelta(hours=6)
    if run == "2200":
        return d0 - _dt.timedelta(hours=2)
    if run == "0000":
        return d0
    raise ValueError(f"unknown run {run!r}")


def issue_time_utc(run, night):
    """Aware UTC datetime of the run's issue time."""
    return (issue_time_ist(run, night) - IST).replace(tzinfo=_dt.timezone.utc)


def _parse_utc(s):
    if isinstance(s, _dt.datetime):
        t = s
    else:
        t = _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if t.tzinfo is not None:
        t = t.astimezone(_dt.timezone.utc).replace(tzinfo=None)
    return t


def _num(x):
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _logvis(v):
    return math.log10(max(min(v, 10000.0), 25.0))


def _sub(a, b):
    return None if a is None or b is None else a - b


def _prepare(obs, station, issue_ist):
    """Leakage guard + normalisation. Returns reports sorted by IST time (first report kept per time)."""
    out, seen = [], set()
    for o in obs or []:
        if not o or o.get("station") != station or o.get("time") is None:
            continue
        t = _parse_utc(o["time"]) + IST
        if t > issue_ist:                      # leakage guard: nothing after the issue time
            continue
        if t in seen:
            continue
        seen.add(t)
        out.append({"t_ist": t, "vis": _num(o.get("vis_m")), "temp": _num(o.get("temp_c")),
                    "td": _num(o.get("dewpt_c")), "wind": _num(o.get("wind_kt")),
                    "dir": _num(o.get("wind_dir_deg")), "p": _num(o.get("pressure_hpa")),
                    "wx": o.get("wx") or ""})
    out.sort(key=lambda r: r["t_ist"])
    return out


def _in(reps, start_excl, end_incl):
    return [r for r in reps if start_excl < r["t_ist"] <= end_incl]


def _snapshot(reps, T):
    """Round 2 rule: last report in (T-1.5 h, T] with a visibility or a temperature."""
    s = [r for r in _in(reps, T - SNAP_SPAN, T) if r["vis"] is not None or r["temp"] is not None]
    return s[-1] if s else None


def _last_any(reps, T):
    """Round 1 rule: last report in (T-1.5 h, T], whatever it contains."""
    s = _in(reps, T - SNAP_SPAN, T)
    return s[-1] if s else None


def _snapfeat(r, tag):
    if r is None:
        return {f"{tag}_{k}": None for k in _SNAP_KEYS}
    v, wx = r["vis"], r["wx"]
    return {f"{tag}_vis_km": min(v, 10000.0) / 1000.0 if v is not None else None,
            f"{tag}_logvis": _logvis(v) if v is not None else None,
            f"{tag}_dpd": _sub(r["temp"], r["td"]), f"{tag}_t": r["temp"], f"{tag}_wind": r["wind"],
            f"{tag}_br": float("BR" in wx), f"{tag}_hz": float(("HZ" in wx) or ("FU" in wx)),
            f"{tag}_fg": float("FG" in wx)}


def _wind_vec(r):
    """sin/cos of the wind direction the wind blows from; calm or variable -> (0, 0)."""
    if r is None:
        return None, None
    if r["wind"] is not None and r["wind"] == 0:
        return 0.0, 0.0
    if r["dir"] is None:
        return None, None
    a = math.radians(r["dir"])
    return math.sin(a), math.cos(a)


def _forecast_features(forecast, night):
    out = {k: None for k in FORECAST_FEATURES}
    out["ukmo_vis18_logvis"] = None
    out["ukmo_vis_night_minlog"] = None
    if not forecast or not forecast.get("time"):
        return out
    want = [f"{night.isoformat()}T{h:02d}:00" for h in range(10)]
    idx = {str(t)[:16]: i for i, t in enumerate(forecast["time"])}
    if not all(w in idx for w in want):
        return out
    ii = [idx[w] for w in want]

    def col(name):
        c = forecast.get(name)
        if c is None:
            return None
        return [_num(c[i]) if i < len(c) else None for i in ii]

    def mean(vals):
        if vals is None:
            return None
        v = [x for x in vals if x is not None]
        return sum(v) / len(v) if v else None

    T = col("temperature_2m")
    if T is None or any(x is None for x in T):
        return out
    out["prev_bm_T"] = mean(T)
    out["prev_bm_Td"] = mean(col("dew_point_2m"))
    out["prev_bm_RH"] = mean(col("relative_humidity_2m"))
    out["prev_bm_CC"] = mean(col("cloud_cover"))
    out["prev_bm_CCL"] = mean(col("cloud_cover_low"))
    # optional direct-visibility forecast (UKMO), metres: night minimum 00-09 IST
    vis = col("visibility")
    if vis is not None:
        v = [x for x in vis if x is not None]
        out["ukmo_vis_night_minlog"] = _logvis(min(v)) if v else None
    return out


def compute_features(run, night, obs, forecast, station):
    if run not in RUNS:
        raise ValueError(f"unknown run {run!r}")
    if isinstance(night, _dt.datetime):
        night = night.date()
    issue = issue_time_ist(run, night)
    reps = _prepare(obs, station, issue)
    d0 = _dt.datetime(night.year, night.month, night.day)
    t18, t15, t22 = d0 - _dt.timedelta(hours=6), d0 - _dt.timedelta(hours=9), d0 - _dt.timedelta(hours=2)
    f = {}

    # forecast (Open-Meteo best_match, issued the day before)
    f.update(_forecast_features(forecast, night))
    # season
    doy = night.timetuple().tm_yday
    f["doy_sin"] = math.sin(2 * math.pi * doy / 365.0)
    f["doy_cos"] = math.cos(2 * math.pi * doy / 365.0)

    # persistence: lowest visibility of night D-1 (00:00-10:00 IST on D-1)
    pv = [r["vis"] for r in reps
          if d0 - _dt.timedelta(days=1) <= r["t_ist"] < d0 - _dt.timedelta(hours=14) and r["vis"] is not None]
    f["prev_logvis"] = math.log10(max(min(pv), 25.0)) if len(pv) >= 4 else None

    # 18:00 snapshot and 3-hour trends (round 1 rule for the trends)
    s18 = _snapshot(reps, t18)
    f.update(_snapfeat(s18, "o18"))
    e18, e15 = _last_any(reps, t18), _last_any(reps, t15)
    f["o_dpd_trend3h"] = (_sub(_sub(e18["temp"], e18["td"]), _sub(e15["temp"], e15["td"]))
                          if e18 is not None and e15 is not None else None)
    f["o18_p"] = s18["p"] if s18 is not None else None
    f["o_p_trend3h"] = (_sub(e18["p"], e15["p"]) if e18 is not None and e15 is not None else None)
    f["o18_wdir_sin"], f["o18_wdir_cos"] = _wind_vec(s18)

    # night updates
    for tag, T, run_ok in (("o22", t22, run in ("2200", "0000")), ("o00", d0, run == "0000")):
        if not run_ok:
            continue
        s = _snapshot(reps, T)
        f.update(_snapfeat(s, tag))
        f[f"{tag}_dpd_tr"] = _sub(f[f"{tag}_dpd"], f["o18_dpd"]) if s is not None and s18 is not None else None
        f[f"{tag}_cool"] = _sub(f["o18_t"], f[f"{tag}_t"]) if s is not None and s18 is not None else None
        ev = [r["vis"] for r in _in(reps, t18, T) if r["vis"] is not None]
        f[f"{tag}_minlogvis"] = _logvis(min(ev)) if ev else None
        f[f"{tag}_fog_already"] = float(min(ev) <= DENSE_M) if ev else None
        f[f"{tag}_p"] = s["p"] if s is not None else None

    # 22 -> 00 changes (used by the "compact" 00:00 variant)
    if run == "0000":
        f["d2200_0000_logvis"] = _sub(f["o00_logvis"], f["o22_logvis"])
        f["d2200_0000_dpd"] = _sub(f["o00_dpd"], f["o22_dpd"])
        f["d2200_0000_cool"] = _sub(f["o22_t"], f["o00_t"])

    # non-model keys
    last = reps[-1] if reps else None
    f["_obs_age_min"] = (issue - last["t_ist"]).total_seconds() / 60.0 if last is not None else None
    early = [r["vis"] for r in _in(reps, t18, issue) if r["vis"] is not None]
    f["_dense_before_issue"] = bool(early) and min(early) <= DENSE_M
    return f


def obs_from_iem_row(row):
    """Convert one IEM ASOS CSV row (dict of strings) to a normalised observation (CONTRACT section 2)."""
    def g(k):
        v = row.get(k)
        if v in (None, "", "M", "T"):
            return None
        try:
            return float(v)
        except ValueError:
            return None
    tf, df_, vs, al = g("tmpf"), g("dwpf"), g("vsby"), g("alti")
    return {"station": row["station"], "time": row["valid"].replace(" ", "T") + ":00Z",
            "vis_m": vs * 1609.344 if vs is not None else None,
            "temp_c": (tf - 32) / 1.8 if tf is not None else None,
            "dewpt_c": (df_ - 32) / 1.8 if df_ is not None else None,
            "wind_kt": g("sknt"), "wind_dir_deg": g("drct"),
            "pressure_hpa": al * 33.8639 if al is not None else None,
            "wx": row.get("wxcodes") if row.get("wxcodes") not in (None, "M") else "", "source": "iem"}
