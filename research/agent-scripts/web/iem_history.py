"""Per-station, per-winter METAR coverage + dense-fog-night counts from IEM.
Dense-fog night = any vsby <= 200 m (0.125 mi) between 00-10 IST (18:30-04:30 UTC)."""
import csv, io, sys, time, urllib.request, pathlib, datetime as dt, collections
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
stations = sys.argv[2].split(",")
y1, y2 = int(sys.argv[3]), int(sys.argv[4])
for s in stations:
    u = ("https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?data=vsby"
         f"&station={s}&year1={y1}&month1=11&day1=1&year2={y2}&month2=12&day2=18&tz=Etc/UTC&format=onlycomma"
         "&latlon=no&missing=M&trace=T&report_type=3&report_type=4")
    try:
        b = urllib.request.urlopen(u, timeout=300).read()
    except Exception as e:
        print(s, "ERR", e); continue
    (out/f"iem_{s}_{y1}_{y2}.csv").write_bytes(b)
    rows = list(csv.DictReader(io.StringIO(b.decode())))
    nights = collections.defaultdict(lambda: [0, 0, False])  # winter -> [nights_with_obs, dense_nights]
    per_night = {}
    for r in rows:
        t = dt.datetime.strptime(r["valid"], "%Y-%m-%d %H:%M") + dt.timedelta(hours=5, minutes=30)
        if t.hour >= 10 or t.month not in (11, 12, 1, 2): continue
        if r["vsby"] in ("M", ""): continue
        key = t.date()
        per_night[key] = per_night.get(key, False) or float(r["vsby"]) <= 0.125
    win = collections.defaultdict(lambda: [0, 0])
    for d, dense in per_night.items():
        w = f"{d.year-1}-{str(d.year)[2:]}" if d.month <= 2 else f"{d.year}-{str(d.year+1)[2:]}"
        win[w][0] += 1; win[w][1] += dense
    print(s, "rows", len(rows), "| winter: nights_with_obs/dense_nights(Nov-Feb, 00-10 IST) ->",
          " ".join(f"{w}:{a}/{b}" for w, (a, b) in sorted(win.items())))
    time.sleep(3)
