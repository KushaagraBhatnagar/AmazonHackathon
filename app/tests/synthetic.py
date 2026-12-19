"""Synthetic but realistic feed payloads for end-to-end handler tests (no network)."""
import datetime as dt
import json
import urllib.parse

UTC = dt.timezone.utc


def awc_payload(start: dt.datetime, end: dt.datetime, foggy: bool = True, skip: set[str] = frozenset(),
                stations=("VIDP", "VIAG")) -> bytes:
    """aviationweather.gov JSON: VIDP every 30 min, VIAG hourly; cooling evening with mist turning to fog."""
    recs = []
    t = start
    while t <= end:
        for st in stations:
            if st == "VIAG" and t.minute:
                continue
            stamp = t.strftime("%Y-%m-%dT%H:%M:%SZ")
            if f"{st}@{stamp}" in skip:
                continue
            hour_ist = (t + dt.timedelta(hours=5, minutes=30)).hour
            night = hour_ist >= 18 or hour_ist < 10
            temp = 10 if night else 19
            dewp = 9 if (foggy and night) else 4
            vis_m = (150 if hour_ist < 9 or hour_ist >= 23 else 800) if (foggy and night) else 6000
            visib = round(vis_m / 1609.344, 2) if vis_m < 9999 else "6+"
            wx = ("FG" if vis_m < 1000 else "BR") if foggy and night else "HZ"
            recs.append({"icaoId": st, "obsTime": int(t.timestamp()), "reportTime": stamp.replace("Z", ".000Z"),
                         "temp": temp, "dewp": dewp, "wdir": 0, "wspd": 0 if foggy else 6, "visib": visib,
                         "altim": 1018, "wxString": wx,
                         "rawOb": f"METAR {st} {t:%d%H%M}Z 00000KT {min(vis_m, 9999):04d} {wx} {temp:02d}/{dewp:02d} Q1018"})
        t += dt.timedelta(minutes=30)
    return json.dumps(recs).encode()


def openmeteo_payload(rh: float = 98.0) -> bytes:
    times = []
    day = dt.date(2026, 12, 18)
    for d in range(4):
        for h in range(24):
            times.append(f"{day + dt.timedelta(days=d)}T{h:02d}:00")
    hourly = {"time": times, "temperature_2m": [9.0] * len(times), "dew_point_2m": [8.5] * len(times),
              "relative_humidity_2m": [rh] * len(times), "cloud_cover": [3.0] * len(times),
              "cloud_cover_low": [0.0] * len(times)}
    return json.dumps([{"hourly": hourly} for _ in range(5)]).encode()


class Web:
    """Routes fake HTTP GETs to the right payload and records the URLs."""

    def __init__(self, awc: bytes, om: bytes | None = None, iem: bytes = b"station,valid\n"):
        self.awc, self.om, self.iem, self.calls = awc, om or openmeteo_payload(), iem, []

    def __call__(self, url, timeout=15.0):
        self.calls.append(url)
        host = urllib.parse.urlparse(url).netloc
        return {"aviationweather.gov": self.awc, "api.open-meteo.com": self.om,
                "mesonet.agron.iastate.edu": self.iem}[host]
