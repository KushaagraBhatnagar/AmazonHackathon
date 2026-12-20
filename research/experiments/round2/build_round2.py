"""Round 2 night table: issue-time snapshots at 18:00, 22:00 (D-1) and 00:00 (D) IST, neighbour-airport features,
CAMS aerosol at 18:00 IST, and two labels.

Usage:  python3 -I build_round2.py DATA_DIR
Reads DATA_DIR/iem/*.csv, DATA_DIR/nights.csv (round-1 table: forecast + 18:00 features), DATA_DIR/openmeteo_aq/,
DATA_DIR/iem_meta/IN__ASOS.geojson. Writes DATA_DIR/nights_r2.csv.

Times: IEM is UTC; IST = UTC + 5:30 (checked: IEM 12:30Z -> 18:00 IST, 16:30Z -> 22:00 IST, 18:30Z -> 00:00 IST).
Labels (night D, season 15 Nov - 15 Feb, winters 2024-25 and 2025-26):
  dense00 = any METAR vis <= 202 m in [D 00:00, D 10:00) IST, needs >= 8 reports (identical to round 1)
  dense01 = same in [D 01:00, D 10:00) IST, needs >= 7 reports (target for the 00:00 update)
Snapshot at issue time T = last METAR with IST time in (T - 1.5 h, T]. Nothing after T is used:
  18:00 issue -> T = D-1 18:00; 22:00 issue -> T = D-1 22:00 (target 00-10 starts 2 h later);
  00:00 issue -> T = D 00:00 (the 00:00 report itself is used; the 01-10 target starts 1 h later).
Neighbour features at T: other IEM stations within 450 km (great-circle) with a report in (T - 1.5 h, T].
Aerosol: Open-Meteo air-quality (CAMS) hourly value at D-1 18:00 IST.
"""
import sys, json, math, pathlib
import numpy as np, pandas as pd

DATA = pathlib.Path(sys.argv[1])
TARGETS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]
DENSE_M = 202.0
NB_KM = 450.0
geo = {f["properties"]["sid"]: f["geometry"]["coordinates"] for f in
       json.loads((DATA / "iem_meta" / "IN__ASOS.geojson").read_text())["features"]}


def dist(a, b):
    (lo1, la1), (lo2, la2) = geo[a], geo[b]
    p = math.radians
    return 2 * 6371 * math.asin(math.sqrt(math.sin(p(la2 - la1) / 2) ** 2 +
                                          math.cos(p(la1)) * math.cos(p(la2)) * math.sin(p(lo2 - lo1) / 2) ** 2))


def load_iem(st):
    files = [DATA / "iem" / f"{st}.csv"] + ([DATA / "iem" / "VIBN.csv"] if st == "VEBN" else [])
    df = pd.concat([pd.read_csv(f, na_values=["M", "T"], keep_default_na=False, dtype={"wxcodes": str})
                    for f in files if f.exists()])
    df["ist"] = pd.to_datetime(df["valid"]) + pd.Timedelta(hours=5, minutes=30)
    df = df[df.ist >= "2024-10-01"]
    df = df.drop_duplicates("ist").sort_values("ist").set_index("ist")
    for c in ["tmpf", "dwpf", "sknt", "vsby"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["t"] = (df.tmpf - 32) / 1.8
    df["td"] = (df.dwpf - 32) / 1.8
    df["vis_m"] = df.vsby * 1609.344
    df["wx"] = df.wxcodes.fillna("")
    return df


def snap(df, T):
    s = df.loc[T - pd.Timedelta(hours=1.5) + pd.Timedelta(seconds=1): T]
    s = s[s.vis_m.notna() | s.t.notna()]
    return None if s.empty else s.iloc[-1]


def snapfeat(o, tag):
    if o is None:
        return {}
    v = o.vis_m
    return {f"{tag}_vis_km": min(v, 10000) / 1000 if pd.notna(v) else np.nan,
            f"{tag}_logvis": np.log10(max(min(v, 10000), 25)) if pd.notna(v) else np.nan,
            f"{tag}_dpd": o.t - o.td, f"{tag}_t": o.t, f"{tag}_wind": o.sknt,
            f"{tag}_br": float("BR" in o.wx), f"{tag}_hz": float(("HZ" in o.wx) or ("FU" in o.wx)),
            f"{tag}_fg": float("FG" in o.wx)}


def main():
    stations = sorted({p.stem for p in (DATA / "iem").glob("*.csv")} - {"VIBN"})
    iem = {s: load_iem(s) for s in stations}
    nights = []
    for w in (2024, 2025):
        nights += list(pd.date_range(f"{w}-11-15", f"{w + 1}-02-15", freq="D"))
    # snapshots for every station at every issue time (for neighbour features)
    times = {"o18": lambda D: D - pd.Timedelta(hours=6), "o22": lambda D: D - pd.Timedelta(hours=2), "o00": lambda D: D}
    S = {(s, k, D): snap(iem[s], f(D)) for s in stations for k, f in times.items() for D in nights}
    nb = {a: [s for s in stations if s != a and s in geo and dist(a, s) <= NB_KM] for a in TARGETS}
    print("neighbours within", NB_KM, "km:", {a: [(s, round(dist(a, s))) for s in v] for a, v in nb.items()})
    aq = {}
    for a in TARGETS:
        f = DATA / "openmeteo_aq" / f"aq_{a}.json"
        if f.exists():
            h = pd.DataFrame(json.loads(f.read_text())["hourly"]); h["time"] = pd.to_datetime(h["time"])
            aq[a] = h.set_index("time")
    rows = []
    for a in TARGETS:
        df = iem[a]
        for D in nights:
            win = df.loc[D: D + pd.Timedelta(hours=10) - pd.Timedelta(seconds=1)].vis_m.dropna()
            if len(win) < 8:
                continue
            w1 = df.loc[D + pd.Timedelta(hours=1): D + pd.Timedelta(hours=10) - pd.Timedelta(seconds=1)].vis_m.dropna()
            r = dict(airport=a, night=D.date().isoformat(), winter=D.year if D.month >= 11 else D.year - 1,
                     min_vis=win.min(), dense00=int(win.min() <= DENSE_M),
                     dense01=int(w1.min() <= DENSE_M) if len(w1) >= 7 else np.nan)
            for k in times:
                r.update(snapfeat(S[(a, k, D)], k))
            # changes since 18:00 and fog already present before the issue time
            for k, T in [("o22", D - pd.Timedelta(hours=2)), ("o00", D)]:
                if f"{k}_dpd" in r and "o18_dpd" in r:
                    r[f"{k}_dpd_tr"] = r[f"{k}_dpd"] - r["o18_dpd"]
                    r[f"{k}_cool"] = r["o18_t"] - r[f"{k}_t"]
                ev = df.loc[D - pd.Timedelta(hours=6) + pd.Timedelta(seconds=1): T].vis_m.dropna()
                r[f"{k}_minlogvis"] = np.log10(max(min(ev.min(), 10000), 25)) if len(ev) else np.nan
                r[f"{k}_fog_already"] = float(ev.min() <= DENSE_M) if len(ev) else np.nan
            # neighbours
            for k in times:
                obs = [S[(s, k, D)] for s in nb[a]]
                obs = [o for o in obs if o is not None and pd.notna(o.vis_m)]
                if obs:
                    vis = np.array([o.vis_m for o in obs]); dpd = np.array([o.t - o.td for o in obs])
                    r[f"nb{k[1:]}_n"] = len(obs)
                    r[f"nb{k[1:]}_frac1k"] = float(np.mean(vis <= 1000))
                    r[f"nb{k[1:]}_minlogvis"] = float(np.log10(max(min(vis.min(), 10000), 25)))
                    r[f"nb{k[1:]}_mindpd"] = float(np.nanmin(dpd)) if np.isfinite(dpd).any() else np.nan
                    r[f"nb{k[1:]}_fgbr"] = float(np.mean([("BR" in o.wx) or ("FG" in o.wx) for o in obs]))
            if a in aq:
                t18 = D - pd.Timedelta(hours=6)
                if t18 in aq[a].index:
                    x = aq[a].loc[t18]
                    r.update(aq_pm25=x.pm2_5, aq_pm10=x.pm10, aq_aod=x.aerosol_optical_depth, aq_dust=x.dust)
            rows.append(r)
    d = pd.DataFrame(rows)
    old = pd.read_csv(DATA / "nights.csv")
    keep = ["airport", "night", "dense", "prev_logvis", "o_dpd_trend3h", "o18_dpd", "o18_wind", "o18_vis_km",
            "prev_bm_T", "prev_bm_Td", "prev_bm_RH", "prev_bm_CC", "prev_bm_W"]
    old = old[keep].rename(columns={"o18_dpd": "r1_o18_dpd", "o18_wind": "r1_o18_wind", "o18_vis_km": "r1_o18_vis_km"})
    d = d.merge(old, on=["airport", "night"], how="left")
    chk = d.dropna(subset=["dense"])
    print("label check vs round 1 (should be 0 mismatches):", int((chk.dense != chk.dense00).sum()),
          "| o18 dpd max abs diff:", float((chk.r1_o18_dpd - chk.o18_dpd).abs().max()))
    d.to_csv(DATA / "nights_r2.csv", index=False)
    print("rows", len(d), "cols", len(d.columns))
    print(d.groupby(["airport", "winter"]).agg(n=("dense00", "size"), fog00=("dense00", "sum"), fog01=("dense01", "sum"),
                                               has22=("o22_vis_km", "count"), has00=("o00_vis_km", "count"),
                                               nb18=("nb18_n", "mean"), aq=("aq_pm25", "count")).to_string())
    print("fog nights already foggy at issue: 22:00 ->", int(((d.dense00 == 1) & (d.o22_fog_already == 1)).sum()),
          "of", int(d.dense00.sum()), "; 00:00 (target 01-10) ->", int(((d.dense01 == 1) & (d.o00_fog_already == 1)).sum()),
          "of", int(d.dense01.sum()))


if __name__ == "__main__":
    main()
