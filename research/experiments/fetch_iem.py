"""Download METAR from the Iowa Environmental Mesonet (IEM) ASOS archive, one request per station.

Usage:  python3 -I fetch_iem.py DATA_DIR [STATIONS] [START_YEAR]
Writes DATA_DIR/iem/<STATION>.csv (UTC times). Skips stations already cached.
vsby is in statute miles (IEM converts); 200 m = 0.124 mi.
"""
import sys, time, pathlib, urllib.request

DATA = pathlib.Path(sys.argv[1])
STATIONS = (sys.argv[2] if len(sys.argv) > 2 else "VIDP,VILK,VIAR,VIJP,VEPT,VEBN,VIBN,VIAG").split(",")
Y1 = int(sys.argv[3]) if len(sys.argv) > 3 else 2012
FIELDS = ["tmpf", "dwpf", "relh", "drct", "sknt", "vsby", "skyc1", "skyl1", "skyc2", "skyl2", "wxcodes"]

out = DATA / "iem"; out.mkdir(parents=True, exist_ok=True)
for s in STATIONS:
    f = out / f"{s}.csv"
    if f.exists() and f.stat().st_size > 100:
        print(s, "cached", f.stat().st_size); continue
    u = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?" + "&".join(f"data={x}" for x in FIELDS) +
         f"&station={s}&year1={Y1}&month1=10&day1=1&year2=2026&month2=12&day2=19&tz=Etc/UTC"
         "&format=onlycomma&latlon=no&missing=M&trace=T&report_type=3&report_type=4")
    for attempt in range(3):
        try:
            b = urllib.request.urlopen(u, timeout=600).read(); break
        except Exception as e:
            print(s, "error", e, "retrying"); time.sleep(20 * (attempt + 1))
    else:
        print(s, "FAILED"); continue
    f.write_bytes(b)
    print(s, "rows", b.count(b"\n") - 1, "bytes", len(b))
    time.sleep(5)
