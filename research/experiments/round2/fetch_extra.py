"""Round 2 downloads (frugal, cached, never re-fetched).

Usage:  python3 -I fetch_extra.py DATA_DIR {prev|aq} STATIONS
  prev = Open-Meteo Previous-Runs API, best_match *_previous_day1, 1 Nov 2024 - 16 Feb 2026 (both test winters, one call)
  aq   = Open-Meteo Air-Quality API (CAMS): pm2_5, pm10, aerosol_optical_depth, dust, same period, one call
Station coordinates come from DATA_DIR/iem_meta/IN__ASOS.geojson (IEM station metadata).
Writes DATA_DIR/openmeteo/prev_<ST>.json and DATA_DIR/openmeteo_aq/aq_<ST>.json.
On HTTP 429 (shared-IP daily limit) it backs off twice (60 s, 120 s), then stops the whole run and says so.
"""
import sys, json, time, pathlib, urllib.request, urllib.error

DATA = pathlib.Path(sys.argv[1]); API = sys.argv[2]; names = sys.argv[3].split(",")
meta = {f["properties"]["sid"]: f["geometry"]["coordinates"] for f in
        json.loads((DATA / "iem_meta" / "IN__ASOS.geojson").read_text())["features"]}
VARS = ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "wind_speed_10m", "cloud_cover", "cloud_cover_low"]
out = DATA / ("openmeteo" if API == "prev" else "openmeteo_aq"); out.mkdir(parents=True, exist_ok=True)
for a in names:
    lon, lat = meta[a if a != "VEBN" else "VEBN"]
    f = out / f"{API}_{a}.json"
    if f.exists():
        print(a, API, "cached"); continue
    if API == "prev":
        hv = ",".join(v + "_previous_day1" for v in VARS)
        u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}&hourly={hv}"
             f"&models=best_match&start_date=2024-11-01&end_date=2026-02-16&timezone=Asia%2FKolkata")
    else:
        u = (f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat:.4f}&longitude={lon:.4f}"
             f"&hourly=pm2_5,pm10,aerosol_optical_depth,dust&start_date=2024-11-01&end_date=2026-02-16&timezone=Asia%2FKolkata")
    blocked = False
    for attempt in range(3):
        try:
            b = urllib.request.urlopen(u, timeout=300).read()
            f.write_bytes(b); print(a, API, "ok", len(b), flush=True); break
        except urllib.error.HTTPError as e:
            print(a, API, "HTTP", e.code, e.read()[:200], flush=True)
            if e.code == 429:
                if attempt < 2:
                    time.sleep(60 * (attempt + 1)); continue
                blocked = True
            break
        except Exception as e:
            print(a, API, "error", e, flush=True); time.sleep(15)
    if blocked:
        print("BLOCKED by daily limit; stopping. Proceed with cached files."); break
    time.sleep(2)
