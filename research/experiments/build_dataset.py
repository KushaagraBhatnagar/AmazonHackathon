"""Build one row per (airport, night) with the label, evening-observed METAR features and forecast features.

Usage:  python3 -I build_dataset.py DATA_DIR
Output: DATA_DIR/nights.csv

Night D = 00:00-10:00 IST on calendar date D. The forecast is issued at 18:00 IST on D-1.
Label   dense = any METAR visibility <= 200 m (0.125 statute mile) in [D 00:00, D 10:00) IST.
Season  D from 15 Nov to 15 Feb; winter W is named by its November year (W=2024 -> Nov 2024 - Feb 2025).
A night is kept only if it has >= 8 visibility reports in the window (half-hourly METAR gives ~20).

Leakage rules (checked in code):
  * evening observations use METARs with IST time <= 18:00 on D-1 only;
  * persistence uses night D-1 (ends 10:00 IST on D-1);
  * forecast features come from Open-Meteo `_previous_day1` (run from the previous day), so a value for
    hour h comes from a run at least ~24 h older than h; for the 18:00-10:00 window the run is older than 18:00 D-1.
IEM times are UTC; IST = UTC + 5:30. Open-Meteo is requested with timezone=Asia/Kolkata (local times).
"""
import sys, json, pathlib
import numpy as np, pandas as pd

DATA = pathlib.Path(sys.argv[1])
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN", "VIAG"]
DENSE_M = 202.0  # 0.125 mi = 201.2 m; Indian METAR 200 m appears as 0.12 mi (193 m)
MIST = ("BR", "HZ", "FG", "FU")


def load_iem(st):
    files = [DATA / "iem" / f"{st}.csv"] + ([DATA / "iem" / "VIBN.csv"] if st == "VEBN" else [])
    df = pd.concat([pd.read_csv(f, na_values=["M", "T"], keep_default_na=False, dtype={"wxcodes": str})
                    for f in files if f.exists()])
    df["ist"] = pd.to_datetime(df["valid"]) + pd.Timedelta(hours=5, minutes=30)
    df = df.drop_duplicates("ist").sort_values("ist").set_index("ist")
    for c in ["tmpf", "dwpf", "relh", "drct", "sknt", "vsby", "skyl1"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["t"] = (df.tmpf - 32) / 1.8
    df["td"] = (df.dwpf - 32) / 1.8
    df["vis_m"] = df.vsby * 1609.344
    df["wx"] = df.wxcodes.fillna("")
    return df


def season_nights(years):
    out = []
    for w in years:
        out += list(pd.date_range(f"{w}-11-15", f"{w + 1}-02-15", freq="D"))
    return out


def last_obs(df, end, span_h):
    """latest METAR with time in (end - span_h, end]"""
    s = df.loc[end - pd.Timedelta(hours=span_h) + pd.Timedelta(seconds=1): end]
    return None if s.empty else s.iloc[-1]


def obs_rows(st, df):
    rows = []
    for D in season_nights(range(2012, 2026)):
        win = df.loc[D: D + pd.Timedelta(hours=10) - pd.Timedelta(seconds=1)]
        v = win.vis_m.dropna()
        if len(v) < 8:
            continue
        prev = df.loc[D - pd.Timedelta(days=1): D - pd.Timedelta(days=1) + pd.Timedelta(hours=10) - pd.Timedelta(seconds=1)]
        pv = prev.vis_m.dropna()
        e18 = last_obs(df, D - pd.Timedelta(hours=6), 1.5)          # 18:00 IST on D-1
        e15 = last_obs(df, D - pd.Timedelta(hours=9), 1.5)          # 15:00 IST on D-1
        r = dict(airport=st, night=D.date().isoformat(), winter=D.year if D.month >= 11 else D.year - 1,
                 n_obs=len(v), min_vis=v.min(), dense=int(v.min() <= DENSE_M))
        r["prev_dense"] = float(pv.min() <= DENSE_M) if len(pv) >= 4 else np.nan
        r["prev_logvis"] = np.log10(max(pv.min(), 25)) if len(pv) >= 4 else np.nan
        if e18 is not None:
            r["o18_vis_km"] = min(e18.vis_m, 10000) / 1000 if pd.notna(e18.vis_m) else np.nan
            r["o18_dpd"] = e18.t - e18.td
            r["o18_t"] = e18.t
            r["o18_td"] = e18.td
            r["o18_wind"] = e18.sknt
            r["o18_mist"] = float(any(m in e18.wx for m in MIST))
            r["o18_fghz"] = float(any(m in e18.wx for m in ("FG", "BR")))
        if e18 is not None and e15 is not None:
            r["o_dpd_trend3h"] = (e18.t - e18.td) - (e15.t - e15.td)
            r["o_cool3h"] = e15.t - e18.t
        rows.append(r)
    return rows


def fc_features(path, tag):
    """Night features per model from an Open-Meteo JSON. tag selects variable suffix."""
    if not path.exists():
        return {}
    j = json.loads(path.read_text())
    h = pd.DataFrame(j["hourly"]); h["time"] = pd.to_datetime(h["time"]); h = h.set_index("time")
    out = {}
    for model in ["best_match", "ecmwf_ifs025", "gfs_seamless"]:
        def col(v):
            for c in (f"{v}{tag}_{model}", f"{v}_{model}"):
                if c in h:
                    return pd.to_numeric(h[c], errors="coerce")
            return None
        T, Td, RH, W, CC = (col(v) for v in ["temperature_2m", "dew_point_2m", "relative_humidity_2m",
                                               "wind_speed_10m", "cloud_cover"])
        if T is None or T.notna().sum() == 0:
            continue
        f = pd.DataFrame({"T": T, "Td": Td, "RH": RH, "W": W, "CC": CC})
        f["dpd"] = f["T"] - f["Td"]
        days = sorted(set(f.index.normalize()))
        for D in days:
            n = f.loc[D: D + pd.Timedelta(hours=9)]                     # 00-09 IST hours (00-10 window)
            ev = f.loc[D - pd.Timedelta(hours=6): D + pd.Timedelta(hours=8)]   # 18 IST D-1 .. 08 IST D
            if len(n) < 10 or n["T"].isna().any() or len(ev) < 15:
                continue
            t18 = f["T"].get(D - pd.Timedelta(hours=6), np.nan)
            out[(model, D.date().isoformat())] = {
                # baseline: night means of the 5 raw inputs
                "T": n["T"].mean(), "Td": n["Td"].mean(), "RH": n["RH"].mean(), "W": n["W"].mean(), "CC": n["CC"].mean(),
                # derived radiation-fog features
                "dpd_min": ev["dpd"].min(), "rh95_h": float((n["RH"] >= 95).sum()), "rh90_h": float((n["RH"] >= 90).sum()),
                "w_night": f["W"].loc[D: D + pd.Timedelta(hours=6)].mean(), "cool": t18 - ev["T"].min(),
                "cc_night": f["CC"].loc[D - pd.Timedelta(hours=3): D + pd.Timedelta(hours=6)].mean(),
                "dpd18": f["dpd"].get(D - pd.Timedelta(hours=6), np.nan),
            }
    return out


def main():
    rows = []
    for st in AIRPORTS:
        df = load_iem(st)
        r = obs_rows(st, df)
        print(st, "nights kept", len(r), "dense", sum(x["dense"] for x in r))
        for api, tag in [("prev", "_previous_day1"), ("hist", "")]:
            fc = fc_features(DATA / "openmeteo" / f"{api}_{st}.json", tag)
            for x in r:
                for model in ["best_match", "ecmwf_ifs025", "gfs_seamless"]:
                    v = fc.get((model, x["night"]))
                    if v:
                        short = {"best_match": "bm", "ecmwf_ifs025": "ec", "gfs_seamless": "gfs"}[model]
                        for k, val in v.items():
                            x[f"{api}_{short}_{k}"] = val
        rows += r
    d = pd.DataFrame(rows)
    d.to_csv(DATA / "nights.csv", index=False)
    print("rows", len(d), "cols", len(d.columns))
    print(d.groupby(["winter"])[["dense"]].agg(["count", "sum"]).T.to_string())


if __name__ == "__main__":
    main()
