import json, sys, urllib.request, math, pathlib
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
u = "https://mesonet.agron.iastate.edu/geojson/network/IN__ASOS.geojson"
b = urllib.request.urlopen(u, timeout=60).read(); (out/"IN__ASOS.geojson").write_bytes(b)
j = json.loads(b)
print("total stations:", len(j["features"]), "props keys:", list(j["features"][0]["properties"].keys()))
ref = (27.9, 77.75)  # mid-expressway (approx Mathura/Jewar midpoint)
rows = []
for f in j["features"]:
    lon, lat = f["geometry"]["coordinates"][:2]
    d = 111*math.hypot(lat-ref[0], (lon-ref[1])*math.cos(math.radians(ref[0])))
    if d < 450: rows.append((round(d), f["properties"].get("sid") or f["id"], f["properties"].get("sname"), f["properties"].get("archive_begin"), f["properties"].get("archive_end"), f["properties"].get("online")))
for r in sorted(rows): print(r)
