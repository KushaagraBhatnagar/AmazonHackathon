"""Live data-access tests for Kohra Desk (run where the hosts are reachable).
Usage: python3 -I run_tests.py OUTDIR
Writes raw responses to OUTDIR and prints a one-line shape summary per test."""
import json, sys, urllib.request, urllib.error, pathlib, csv, io

OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out"); OUT.mkdir(parents=True, exist_ok=True)
LAT, LON, TZ = 28.56, 77.10, "Asia/Kolkata"
EXTRA = ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "visibility", "boundary_layer_height",
         "temperature_925hPa", "temperature_850hPa", "soil_moisture_0_to_1cm", "wind_speed_10m",
         "wind_speed_80m", "cape", "shortwave_radiation", "surface_pressure", "cloud_cover_low"]

def get(url, name):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            body = r.read(); (OUT / name).write_bytes(body); return r.status, body
    except urllib.error.HTTPError as e:
        body = e.read(); (OUT / name).write_bytes(body); return e.code, body
    except Exception as e:
        return None, str(e).encode()

def summarise_om(status, body, label):
    if status != 200:
        print(f"[{label}] HTTP {status}: {body[:300]!r}"); return
    j = json.loads(body); h = j.get("hourly", {})
    for k, v in h.items():
        if k == "time": continue
        nn = [x for x in v if x is not None]
        print(f"[{label}] {k:45s} n={len(v)} non-null={len(nn)} "
              f"min={min(nn) if nn else None} max={max(nn) if nn else None}")

for day in ["2025-12-16", "2025-12-30"]:
    # 1a Previous Runs API: day-ahead (previous_day1) values of each variable
    pr_vars = ",".join(EXTRA + [v + "_previous_day1" for v in EXTRA])
    u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
         f"&hourly={pr_vars}&start_date={day}&end_date={day}&timezone={TZ}")
    summarise_om(*get(u, f"prevruns_{day}.json"), f"prev-runs {day}")
    # 1b Historical Forecast API, per model, to see which model carries which variable
    for model in ["best_match", "ecmwf_ifs025", "gfs_seamless", "icon_seamless"]:
        u = (f"https://historical-forecast-api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
             f"&hourly={','.join(EXTRA)}&models={model}&start_date={day}&end_date={day}&timezone={TZ}")
        summarise_om(*get(u, f"histfc_{model}_{day}.json"), f"hist-fc {model} {day}")
    # 2 Air quality (CAMS global)
    u = (f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={LAT}&longitude={LON}"
         f"&hourly=pm2_5,pm10,aerosol_optical_depth,dust&start_date={day}&end_date={day}&timezone={TZ}")
    summarise_om(*get(u, f"aq_{day}.json"), f"air-quality {day}")

# 3 IEM METAR, Dec 2025, VIDP + VIAG (+ other expressway-adjacent candidates)
st = "".join(f"&station={s}" for s in ["VIDP", "VIAG", "VIDX", "VIND", "VIGR", "VIKA", "VIDD"])
u = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?data=vsby&data=tmpf&data=dwpf&data=sknt&data=wxcodes"
     f"{st}&year1=2025&month1=12&day1=1&year2=2026&month2=1&day2=1&tz=Etc/UTC&format=onlycomma"
     "&latlon=no&missing=M&trace=T&report_type=3&report_type=4")
status, body = get(u, "iem_dec2025.csv")
if status == 200:
    rows = list(csv.DictReader(io.StringIO(body.decode())))
    by = {}
    for r in rows:
        d = by.setdefault(r["station"], [0, 0, 0]); d[0] += 1
        if r["vsby"] not in ("M", ""):
            d[1] += 1
            if float(r["vsby"]) <= 0.125: d[2] += 1   # vsby in statute miles; 200 m ~ 0.124 mi
    print("[IEM] columns:", list(rows[0].keys()) if rows else None)
    for s, (n, nv, dense) in sorted(by.items()):
        print(f"[IEM] {s}: rows={n} with_vsby={nv} obs<=~200m={dense}")
else:
    print(f"[IEM] HTTP {status}: {body[:300]!r}")
