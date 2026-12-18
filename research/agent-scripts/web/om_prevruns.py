"""Previous Runs API: which variables accept _previous_dayN; night-time (00-10 IST) values for test nights."""
import json, sys, urllib.request, urllib.error, pathlib
out = pathlib.Path(sys.argv[1])
SITES = {"Delhi_VIDP": (28.56, 77.10), "Mathura_km127_approx": (27.47, 77.80)}
BASE = ["temperature_2m","dew_point_2m","relative_humidity_2m","visibility","boundary_layer_height",
        "soil_moisture_0_to_1cm","wind_speed_10m","wind_speed_80m","cloud_cover_low","shortwave_radiation","surface_pressure","cape"]
import time
def fetch(u):
    for a in range(4):
        try: return 200, json.loads(urllib.request.urlopen(u, timeout=60).read())
        except urllib.error.HTTPError as e: return e.code, e.read()[:250]
        except Exception as e: err = e; time.sleep(2 + 3*a)
    return None, str(err)
# 1) which variables accept previous_day1 (one var at a time, one day)
ok, bad = [], []
for v in BASE + ["temperature_925hPa","temperature_850hPa","relative_humidity_925hPa"]:
    u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude=28.56&longitude=77.10&hourly={v}_previous_day1"
         "&start_date=2025-12-16&end_date=2025-12-16&timezone=Asia/Kolkata")
    s, j = fetch(u)
    if s == 200:
        vals = j["hourly"][f"{v}_previous_day1"]; nn = sum(x is not None for x in vals)
        ok.append(f"{v}(non-null {nn}/24)")
    else: bad.append(f"{v}(HTTP {s})")
print("ACCEPTS previous_day1:", ", ".join(ok)); print("REJECTED:", ", ".join(bad))
# 2) night-time day-ahead values, two test nights, by model
for model in ["best_match", "ecmwf_ifs025", "gfs_seamless"]:
    for name, (la, lo) in SITES.items():
        for day in ["2025-12-16", "2025-12-30", "2026-01-04"]:
            hv = ",".join(f"{v}_previous_day1" for v in ["temperature_2m","dew_point_2m","relative_humidity_2m","visibility","boundary_layer_height","wind_speed_10m","cloud_cover_low"])
            u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={la}&longitude={lo}&hourly={hv}"
                 f"&models={model}&start_date={day}&end_date={day}&timezone=Asia/Kolkata")
            s, j = fetch(u)
            if s != 200: print(model, name, day, "HTTP", s, j); continue
            (out/f"prev_{model}_{name}_{day}.json").write_text(json.dumps(j))
            h = j["hourly"]; idx = range(0, 11)
            def col(k):
                v = [h[k][i] for i in idx if h[k][i] is not None]; return (min(v), max(v)) if v else None
            print(f"{model:13s} {name:21s} {day} 00-10IST  RHmax={col('relative_humidity_2m_previous_day1')}"
                  f" T-Td min={min((h['temperature_2m_previous_day1'][i]-h['dew_point_2m_previous_day1'][i]) for i in idx) if h['temperature_2m_previous_day1'][0] is not None else None:.1f}"
                  f" vis={col('visibility_previous_day1')} BLH={col('boundary_layer_height_previous_day1')}"
                  f" wind10={col('wind_speed_10m_previous_day1')} lowcloud={col('cloud_cover_low_previous_day1')}")
