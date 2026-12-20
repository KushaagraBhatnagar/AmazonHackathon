"""Build app/frontend/data/replays.json (CONTRACT section 8) from the final models and real archived data.

Usage:  python3 -I make_replays.py DATA_DIR
Forecast input : Open-Meteo previous-runs best_match (*_previous_day1) at each stretch midpoint
                 (DATA_DIR/openmeteo_r3/stretch_<ID>.json). If a stretch file is missing (download quota), the
                 station's airport forecast is used and the stretch is marked "forecast_point": "station".
Observations   : the stretch's station from DATA_DIR/iem_r3 (IEM METAR). If the station has no report in the
                 1.5 h before a run, the fallback station is used ("obs_station" says which) — for VIAG stretches
                 that is VIDP. "obs_missing" is true only if neither station had a report.
Speeds         : stopping distance (2.5 s reaction; friction 0.35 cars, 0.25 heavy) at 50 m worst-case
                 visibility, multiples of 5 km/h, capped by the seasonal caps (60 / 40 km/h).
Onset tag      : null (the archive check in onset_tag.py did not validate it for the corridor station VIDP).
"""
import sys, json, pathlib, datetime as dt

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rawdata  # noqa: E402
from kohra.features import compute_features, issue_time_utc, IST  # noqa: E402
from scoring import load_models, score, level, safe_speed  # noqa: E402

DATA = pathlib.Path(sys.argv[1])
OUT = HERE.parents[2] / "app" / "frontend" / "data" / "replays.json"
STRETCHES = [("GN", "Greater Noida", "ग्रेटर नोएडा", 0, 35, "VIDP", None),
             ("JW", "Jewar", "जेवर", 35, 70, "VIDP", None),
             ("NJ", "Naujheel", "नौझील", 70, 110, "VIDP", "VIAG"),
             ("MT", "Mathura", "मथुरा", 110, 140, "VIAG", "VIDP"),
             ("AG", "Agra", "आगरा", 140, 165, "VIAG", "VIDP")]
CAP_CAR, CAP_HEAVY = 60, 40
NIGHTS = [("2025-12-30", "Success"), ("2026-01-04", "False alarm cleared by the night update"),
          ("2025-12-16", "Mathura crash night: missed, patrol override")]
UKMO = {"visibility": "visibility_previous_day1_ukmo_seamless"}
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")

models = load_models()
OBS = {s: rawdata.ObsIndex(rawdata.iem_obs(s, DATA / "iem_r3")) for s in ("VIDP", "VIAG")}
AIRFC = {s: rawdata.openmeteo_forecast(DATA / "openmeteo_r3" / f"prev_{s}.json", extra=UKMO)
         for s in ("VIDP", "VIAG") if (DATA / "openmeteo_r3" / f"prev_{s}.json").exists()}


def stretch_forecast(sid, station):
    f = DATA / "openmeteo_r3" / f"stretch_{sid}.json"
    if f.exists():
        return rawdata.openmeteo_forecast(f, extra=UKMO), "stretch midpoint"
    if station in AIRFC:
        return AIRFC[station], "station"
    return AIRFC.get("VIDP"), "VIDP (station forecast missing)"


def observed_min(station, night):
    d0 = dt.datetime.fromisoformat(night)
    v = [o["vis_m"] for o in OBS[station].near(d0.date())
         if o["vis_m"] is not None and d0 <= dt.datetime.fromisoformat(o["time"][:19]) + IST < d0 + dt.timedelta(hours=10)]
    return (round(min(v)) if v else None), len(v)


def run_stretch(st, night):
    sid, name, name_hi, km0, km1, station, fb = st
    D = dt.date.fromisoformat(night)
    fc, fc_point = stretch_forecast(sid, station)
    hist, prev_lv, ever_alert = [], None, False
    for run in ("1800", "2200", "0000"):
        used = station
        f = compute_features(run, D, OBS[station].near(D), fc, station)
        if (f["_obs_age_min"] is None or f["_obs_age_min"] > 90) and fb:
            f2 = compute_features(run, D, OBS[fb].near(D), fc, fb)
            if f2["_obs_age_min"] is not None and f2["_obs_age_min"] <= 90:
                f, used = f2, fb
        p, reasons = score(models[run], f)
        lv = level(p)
        if lv == "CLEAR" and ever_alert:
            lv = "DEESCALATED"
        ever_alert = ever_alert or lv in ("WATCH", "LIKELY")
        entry = {"run": run, "issued_at": iso(issue_time_utc(run, D)), "p": round(p, 3), "level": lv,
                 "prev_level": prev_lv, "onset_tag": None,
                 "obs_missing": f["_obs_age_min"] is None or f["_obs_age_min"] > 90,
                 "obs_station": used, "obs_age_min": None if f["_obs_age_min"] is None else round(f["_obs_age_min"]),
                 "top_reasons": reasons, "draft": None}
        if lv in ("WATCH", "LIKELY"):
            car, heavy = safe_speed(50, 0.35, CAP_CAR), safe_speed(50, 0.25, CAP_HEAVY)
            entry["draft"] = {"speed_car": car, "speed_heavy": heavy, "visibility_assumed_m": 50,
                              "sign": {"hazard_en": "DENSE FOG", "location_en": f"{name.upper()} KM {km0}-{km1}",
                                       "action_en": f"{car} KM/H", "hazard_hi": "घना कोहरा",
                                       "location_hi": f"{name_hi} किमी {km0}-{km1}", "action_hi": f"{car} किमी/घं",
                                       "generated_by": "template"}}
        hist.append(entry); prev_lv = lv
    latest = hist[-1]
    return {"id": sid, "name": name, "name_hi": name_hi, "km_from": km0, "km_to": km1, "station": station,
            "extrapolated": station == "VIAG", "forecast_point": fc_point, "latest": latest,
            "history": [{k: h[k] for k in ("run", "issued_at", "p", "level")} for h in hist[:-1]]}


def story(night, plan, obs):
    s = {x["id"]: x for x in plan["stretches"]}
    gn, mt = s["GN"], s["MT"]
    def runs(x):
        return ", ".join(f"{h['run'][:2]}:{h['run'][2:]} {h['level']} ({h['p']:.2f})" for h in x["history"] + [x["latest"]])
    vd, va = obs["VIDP"]["min_vis_m"], obs["VIAG"]["min_vis_m"]
    vd_t = f"{vd} m" if vd is not None else "no reports"
    va_t = f"{va} m" if va is not None else "no reports"
    if night == "2025-12-30":
        en = (f"Delhi-side stretches: {runs(gn)}. Delhi airport then reported a lowest visibility of {vd_t} "
              f"between midnight and 10 am (Agra: {va_t}). The plan was in place hours before the fog.")
        hi = (f"दिल्ली की ओर के खंड: {runs(gn)}। फिर दिल्ली हवाई अड्डे पर रात 12 से सुबह 10 बजे तक न्यूनतम दृश्यता "
              f"{vd_t.replace('no reports', 'कोई रिपोर्ट नहीं')} दर्ज हुई (आगरा: {va_t.replace('no reports', 'कोई रिपोर्ट नहीं')})। "
              f"योजना कोहरे से घंटों पहले तैयार थी।")
    elif night == "2026-01-04":
        en = (f"Delhi-side stretches: {runs(gn)}. The evening plan raised a watch; the night updates with the 10 pm "
              f"and midnight reports lowered it. Delhi's lowest visibility was {vd_t}, so no dense fog came: the "
              f"update cleared a false alarm before any sign was changed.")
        hi = (f"दिल्ली की ओर के खंड: {runs(gn)}। शाम की योजना ने चेतावनी दी; रात 10 और 12 बजे की रिपोर्ट से अपडेट ने उसे "
              f"घटा दिया। दिल्ली की न्यूनतम दृश्यता {vd_t.replace('no reports', 'कोई रिपोर्ट नहीं')} रही, घना कोहरा नहीं आया: "
              f"अपडेट ने किसी बोर्ड बदलाव से पहले झूठा अलार्म हटा दिया।")
    else:
        en = (f"Mathura stretch (no Agra reports that night, so it was scored from Delhi reports; extrapolated): "
              f"{runs(mt)}. The model gave no alert. Delhi airport's lowest visibility was {vd_t} and Agra airport "
              f"had {va_t}, so the airport reports never showed the local dense fog in which the Mathura crash "
              f"happened. This is a miss that no station-based model could see. The demo then shows a simulated "
              f"patrol report of 50 m visibility on the Mathura stretch, which creates a speed proposal for the "
              f"officer to approve: the patrol override exists for nights like this.")
        hi = (f"मथुरा खंड (उस रात आगरा की कोई रिपोर्ट नहीं थी, इसलिए दिल्ली की रिपोर्ट से अनुमानित): {runs(mt)}। मॉडल ने "
              f"कोई चेतावनी नहीं दी। दिल्ली हवाई अड्डे की न्यूनतम दृश्यता {vd_t.replace('no reports', 'कोई रिपोर्ट नहीं')} थी और "
              f"आगरा हवाई अड्डे पर {va_t.replace('no reports', 'कोई रिपोर्ट नहीं')}, इसलिए हवाई अड्डों की रिपोर्ट में वह स्थानीय "
              f"घना कोहरा कभी नहीं दिखा जिसमें मथुरा हादसा हुआ। यह ऐसी चूक है जिसे कोई स्टेशन-आधारित मॉडल नहीं देख सकता। "
              f"डेमो फिर मथुरा खंड पर 50 मीटर दृश्यता की एक नकली (सिम्युलेटेड) गश्ती रिपोर्ट दिखाता है, जिससे अधिकारी की "
              f"मंज़ूरी के लिए गति प्रस्ताव बनता है: ऐसी रातों के लिए ही गश्ती ओवरराइड है।")
    return en, hi


replays = []
for night, title in NIGHTS:
    stretches = [run_stretch(st, night) for st in STRETCHES]
    D = dt.date.fromisoformat(night)
    obs = {}
    for s in ("VIDP", "VIAG"):
        mv, n = observed_min(s, night)
        obs[s] = {"min_vis_m": mv, "n_reports_00_10": n, "dense": None if mv is None else mv <= 202}
    age = stretches[0]["latest"]["obs_age_min"]
    plan = {"night": night, "generated_at": iso(issue_time_utc("0000", D)),
            "feed_status": {"source": "iem", "latest_obs_age_min": age, "stale": age is None or age > 45},
            "stretches": stretches}
    en, hi = story(night, plan, obs)
    replays.append({"night": night, "title": title, "story_en": en, "story_hi": hi, "observed": obs, "plan": plan})
    print(night, {s["id"]: [h["level"] for h in s["history"]] + [s["latest"]["level"]] for s in stretches}, obs)

doc = {"_note": "Real replays: final models in app/models/, Open-Meteo previous-runs best_match forecasts issued the "
                "day before, IEM METAR observations. Generated by research/experiments/round3/make_replays.py. "
                "The 16 Dec patrol report in the demo is simulated.",
       "models": {r: m["version"] for r, m in models.items()}, "replays": replays}
OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote", OUT)
