"""Yamuna Expressway stretches (Greater Noida -> Agra, about 165 km).

Coordinates are approximate stretch mid-points, used only to request the forecast.
Each stretch takes its evening observations from the nearest airport with live METARs
(VIDP Delhi for the Noida end, VIAG Agra for the Agra end), with Delhi as fallback.
"""

STRETCHES = [
    {"id": "S1", "name": "Greater Noida – Jewar", "km": "0–35", "lat": 28.30, "lon": 77.53,
     "station": "VIDP", "fallback": "VIAG", "patrol": "km 20"},
    {"id": "S2", "name": "Jewar – Tappal", "km": "35–70", "lat": 28.05, "lon": 77.60,
     "station": "VIDP", "fallback": "VIAG", "patrol": "km 52"},
    {"id": "S3", "name": "Tappal – Mathura", "km": "70–110", "lat": 27.78, "lon": 77.68,
     "station": "VIAG", "fallback": "VIDP", "patrol": "km 90"},
    {"id": "S4", "name": "Mathura interchange", "km": "110–140", "lat": 27.52, "lon": 77.76,
     "station": "VIAG", "fallback": "VIDP", "patrol": "km 125"},
    {"id": "S5", "name": "Mathura – Agra", "km": "140–165", "lat": 27.33, "lon": 77.90,
     "station": "VIAG", "fallback": "VIDP", "patrol": "km 152"},
]

BY_ID = {s["id"]: s for s in STRETCHES}
STATIONS = sorted({s["station"] for s in STRETCHES} | {s["fallback"] for s in STRETCHES})
