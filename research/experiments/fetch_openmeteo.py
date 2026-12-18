"""Download Open-Meteo forecasts, one request per airport per API (cached to disk; frugal).

Usage:  python3 -I fetch_openmeteo.py DATA_DIR {prev|hist} [AIRPORTS]
  prev = previous-runs-api (true day-ahead: *_previous_day1), winters 2024-25 and 2025-26
  hist = historical-forecast-api (stitched short-lead forecasts), Nov 2022 - Feb 2026
Writes DATA_DIR/openmeteo/<api>_<AIRPORT>.json. Existing files are reused, never re-fetched.
On HTTP 429 (daily limit on a shared IP) it backs off twice, then gives up and says so.
"""
import sys, json, time, pathlib, urllib.request, urllib.error

AIRPORTS = {  # ICAO: (lat, lon) from IEM station metadata
    "VIDP": (28.5665, 77.1031), "VILK": (26.7606, 80.8893), "VIAR": (31.7096, 74.7973),
    "VIJP": (26.8242, 75.8122), "VEPT": (25.5913, 85.0880), "VEBN": (25.4524, 82.8593),
    "VIAG": (27.1558, 77.9609),
}
VARS = ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "wind_speed_10m", "cloud_cover", "cloud_cover_low"]
MODELS = "best_match,ecmwf_ifs025,gfs_seamless"

DATA = pathlib.Path(sys.argv[1]); API = sys.argv[2]
names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(AIRPORTS)
out = DATA / "openmeteo"; out.mkdir(parents=True, exist_ok=True)

for a in names:
    lat, lon = AIRPORTS[a]
    f = out / f"{API}_{a}.json"
    if f.exists():
        print(a, API, "cached"); continue
    if API == "prev":
        hv = ",".join(v + "_previous_day1" for v in VARS)
        u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly={hv}"
             f"&models={MODELS}&start_date=2024-11-01&end_date=2026-02-16&timezone=Asia%2FKolkata")
    else:
        hv = ",".join(VARS + ["temperature_925hPa"])
        u = (f"https://historical-forecast-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly={hv}"
             f"&models={MODELS}&start_date=2022-11-01&end_date=2026-02-16&timezone=Asia%2FKolkata")
    for attempt in range(3):
        try:
            b = urllib.request.urlopen(u, timeout=300).read()
            f.write_bytes(b); print(a, API, "ok", len(b)); break
        except urllib.error.HTTPError as e:
            msg = e.read()[:200]
            print(a, API, "HTTP", e.code, msg)
            if e.code == 429 and attempt < 2:
                time.sleep(60 * (attempt + 1)); continue
            break
        except Exception as e:
            print(a, API, "error", e); time.sleep(15)
    else:
        print(a, API, "GAVE UP")
    time.sleep(3)
