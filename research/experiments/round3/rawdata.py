"""Readers for the cached raw files (IEM METAR CSV, Open-Meteo JSON) that turn them into the shapes
app/src/kohra/features.py expects (CONTRACT sections 2 and 3). Standard library only.

Used by the parity test (app/tests/test_features.py) and by the round 3 scripts.
"""
import csv
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "data"
APP_SRC = HERE.parents[2] / "app" / "src"
if str(APP_SRC) not in sys.path:
    sys.path.insert(0, str(APP_SRC))

from kohra.features import obs_from_iem_row  # noqa: E402


def iem_obs(station, iem_dir=None, alias=None):
    """All reports for a station from DATA/iem/<station>.csv (plus VIBN for VEBN, as in rounds 1-2),
    as normalised observations. ``alias`` renames the station field (VIBN -> VEBN)."""
    iem_dir = pathlib.Path(iem_dir) if iem_dir else DATA / "iem"
    files = [iem_dir / f"{station}.csv"] + ([iem_dir / "VIBN.csv"] if station == "VEBN" else [])
    out = []
    for f in files:
        if not f.exists():
            continue
        with f.open(newline="") as fh:
            for row in csv.DictReader(fh):
                o = obs_from_iem_row(row)
                o["station"] = station
                out.append(o)
    return out


def openmeteo_forecast(path, suffix="_previous_day1", model="best_match", extra=None):
    """Open-Meteo JSON (cached) -> forecast dict with plain variable names (CONTRACT section 3).

    ``extra``: optional {plain_name: column_name} for additional variables (e.g. visibility from another model)."""
    j = json.loads(pathlib.Path(path).read_text())
    h = j["hourly"]
    out = {"time": h["time"], "model": model}
    for v in ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "cloud_cover", "cloud_cover_low",
              "wind_speed_10m", "soil_moisture_0_to_1cm"]:
        for c in (f"{v}{suffix}_{model}", f"{v}{suffix}", f"{v}_{model}", v):
            if c in h:
                out[v] = h[c]
                break
    for k, c in (extra or {}).items():
        if c in h:
            out[k] = h[c]
    return out


def read_csv_rows(path):
    with pathlib.Path(path).open(newline="") as fh:
        return list(csv.DictReader(fh))


class ObsIndex:
    """Fast lookup of the reports near a night (sorted by UTC time string). The window is generous
    (D-2 00:00 UTC to D 06:00 UTC); compute_features applies the exact windows and the leakage guard."""

    def __init__(self, obs):
        import bisect
        self._bisect = bisect
        self.obs = sorted(obs, key=lambda o: o["time"])   # stable: first report per time stays first
        self.keys = [o["time"] for o in self.obs]

    def near(self, night):
        import datetime as dt
        lo = (night - dt.timedelta(days=2)).isoformat()
        hi = night.isoformat() + "T06:00"
        i, j = self._bisect.bisect_left(self.keys, lo), self._bisect.bisect_right(self.keys, hi)
        return self.obs[i:j]


def merge_forecasts(parts):
    """Union of several forecast dicts on the time axis; for each variable a later part overrides an earlier one
    where it has a value."""
    parts = [p for p in parts if p]
    if not parts:
        return None
    times = sorted({t for p in parts for t in p["time"]})
    pos = {t: i for i, t in enumerate(times)}
    out = {"time": times, "model": parts[0].get("model", "best_match")}
    for p in parts:
        for k, col in p.items():
            if k in ("time", "model"):
                continue
            dst = out.setdefault(k, [None] * len(times))
            for t, v in zip(p["time"], col):
                if v is not None:
                    dst[pos[t]] = v
    return out


def airport_forecast(data_dir, station):
    """All cached day-ahead forecasts for an airport, merged: round-1/2 best_match, round-3 full file, round-3
    holdout file, round-3 UKMO-only file. Returns (forecast, list of sources)."""
    d = pathlib.Path(data_dir)
    UK = {"visibility": "visibility_previous_day1_ukmo_seamless"}
    srcs, parts = [], []
    for f, extra in ((d / "openmeteo" / f"prev_{station}.json", None),
                     (d / "openmeteo_r3" / f"prev_{station}.json", UK),
                     (d / "openmeteo_r3" / f"hold_{station}.json", UK)):
        if f.exists():
            parts.append(openmeteo_forecast(f, extra=extra)); srcs.append(f.name)
    fu = d / "openmeteo_r3" / f"ukmo_{station}.json"
    if fu.exists():
        h = json.loads(fu.read_text())["hourly"]
        col = h.get("visibility_previous_day1_ukmo_seamless") or h.get("visibility_previous_day1")
        parts.append({"time": h["time"], "visibility": col}); srcs.append(fu.name)
    return merge_forecasts(parts), srcs
