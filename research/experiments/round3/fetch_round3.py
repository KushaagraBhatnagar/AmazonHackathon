"""Round 3 downloads (frugal, cached to disk, never re-fetched).

Usage:  python3 -I fetch_round3.py DATA_DIR {iem|prev|stretch} [NAMES]
  iem     : IEM ASOS METAR with pressure (alti, mslp) and wind direction, 1 Oct 2024 - 20 Dec 2026, one request per
            station -> DATA_DIR/iem_r3/<ST>.csv (also covers the live 2026-27 holdout winter).
  prev    : Open-Meteo previous-runs API, ONE request per airport with every new variable and model batched:
            best_match T, Td, RH, cloud cover, low cloud, soil moisture 0-1 cm, and ukmo_seamless visibility, all
            *_previous_day1, 1 Nov 2024 - 19 Dec 2026 -> DATA_DIR/openmeteo_r3/prev_<ST>.json
  stretch : same variables for the 5 expressway stretch midpoints (CONTRACT section 1) in ONE request,
            1 Dec 2025 - 31 Jan 2026 -> DATA_DIR/openmeteo_r3/stretch_<ID>.json
On HTTP 429 (shared-IP daily limit) it backs off (60 s up to 240 s, five times), then stops and says so.
"""
import sys, time, pathlib, urllib.request, urllib.error

DATA = pathlib.Path(sys.argv[1]); KIND = sys.argv[2]
AIRPORTS = {"VIDP": (28.5665, 77.1031), "VILK": (26.7606, 80.8893), "VIAR": (31.7096, 74.7973),
            "VIJP": (26.8242, 75.8122), "VEPT": (25.5913, 85.0880), "VEBN": (25.4524, 82.8593),
            "VIAG": (27.1558, 77.9609)}
STRETCHES = {"GN": (28.33, 77.55), "JW": (28.08, 77.65), "NJ": (27.82, 77.71), "MT": (27.55, 77.78),
             "AG": (27.30, 77.98)}
VARS = ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "cloud_cover", "cloud_cover_low",
        "soil_moisture_0_to_1cm", "visibility"]


def get(url, dest):
    for attempt in range(6):
        try:
            b = urllib.request.urlopen(url, timeout=600).read()
            dest.write_bytes(b); print(dest.name, "ok", len(b), flush=True); return True
        except urllib.error.HTTPError as e:
            print(dest.name, "HTTP", e.code, e.read()[:300], flush=True)
            if e.code == 429 and attempt < 5:
                time.sleep(min(60 * (attempt + 1), 240)); continue
            return e.code != 429
        except Exception as e:
            print(dest.name, "error", e, flush=True); time.sleep(20)
    return False


if KIND == "iem":
    out = DATA / "iem_r3"; out.mkdir(parents=True, exist_ok=True)
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(AIRPORTS)
    fields = ["tmpf", "dwpf", "drct", "sknt", "vsby", "alti", "mslp", "wxcodes"]
    for s in names:
        f = out / f"{s}.csv"
        if f.exists() and f.stat().st_size > 100:
            print(s, "cached"); continue
        u = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + "&".join(f"data={x}" for x in fields) +
             f"&station={s}&year1=2024&month1=10&day1=1&year2=2026&month2=12&day2=20&tz=Etc/UTC"
             "&format=onlycomma&latlon=no&missing=M&trace=T&report_type=3&report_type=4")
        get(u, f); time.sleep(5)
elif KIND == "stretch":
    # all 5 midpoints in ONE request (Open-Meteo accepts comma-separated coordinates), then split per stretch
    import json
    out = DATA / "openmeteo_r3"; out.mkdir(parents=True, exist_ok=True)
    ids = [k for k in STRETCHES if not (out / f"stretch_{k}.json").exists()]
    if ids:
        hv = ",".join(v + "_previous_day1" for v in VARS)
        lat = ",".join(str(STRETCHES[k][0]) for k in ids); lon = ",".join(str(STRETCHES[k][1]) for k in ids)
        u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly={hv}"
             f"&models=best_match,ukmo_seamless&start_date=2025-12-01&end_date=2026-01-31&timezone=Asia%2FKolkata")
        tmp = out / "stretch_batch.json"
        if get(u, tmp):
            j = json.loads(tmp.read_text()); j = j if isinstance(j, list) else [j]
            for k, part in zip(ids, j):
                (out / f"stretch_{k}.json").write_text(json.dumps(part)); print("stretch", k, "saved")
            tmp.unlink()
    else:
        print("stretches cached")
elif KIND in ("hold", "ukmo", "stretch1"):
    # lean requests after the daily quota was hit (Open-Meteo weights a call by variables x days):
    #   hold     : best_match T, Td, RH, cloud + ukmo visibility, 14 Nov - 19 Dec 2026 -> hold_<ST>.json
    #   ukmo     : ukmo_seamless visibility only, 1 Nov 2024 - 16 Feb 2026 -> ukmo_<ST>.json
    #   stretch1 : best_match T, Td, RH, cloud + ukmo visibility at one stretch midpoint, 14 Dec 2025 - 5 Jan 2026
    out = DATA / "openmeteo_r3"; out.mkdir(parents=True, exist_ok=True)
    pts = STRETCHES if KIND == "stretch1" else AIRPORTS
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(pts)
    base4 = ["temperature_2m", "dew_point_2m", "relative_humidity_2m", "cloud_cover"]
    for a in names:
        f = out / f"{'stretch' if KIND == 'stretch1' else KIND}_{a}.json"
        if f.exists():
            print(a, "cached"); continue
        lat, lon = pts[a]
        if KIND == "ukmo":
            q = (f"hourly=visibility_previous_day1&models=ukmo_seamless&start_date=2024-11-01&end_date=2026-02-16")
        else:
            st, en = ("2026-11-14", "2026-12-19") if KIND == "hold" else ("2025-12-14", "2026-01-05")
            hv = ",".join(v + "_previous_day1" for v in base4 + ["visibility"])
            q = f"hourly={hv}&models=best_match,ukmo_seamless&start_date={st}&end_date={en}"
        u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&{q}"
             f"&timezone=Asia%2FKolkata")
        if not get(u, f):
            print("BLOCKED or failed; stopping. Proceed with cached files."); break
        time.sleep(3)
else:
    out = DATA / "openmeteo_r3"; out.mkdir(parents=True, exist_ok=True)
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(AIRPORTS)
    start, end = "2024-11-01", "2026-12-19"
    for a in names:
        f = out / f"prev_{a}.json"
        if f.exists():
            print(a, "cached"); continue
        lat, lon = AIRPORTS[a]
        hv = ",".join(v + "_previous_day1" for v in VARS)
        u = (f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&hourly={hv}"
             f"&models=best_match,ukmo_seamless&start_date={start}&end_date={end}&timezone=Asia%2FKolkata")
        if not get(u, f):
            print("BLOCKED or failed; stopping. Proceed with cached files."); break
        time.sleep(3)
