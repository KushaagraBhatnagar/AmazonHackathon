"""Round 3 night table, built with the production feature code (app/src/kohra/features.py), so training and the
live Lambda use exactly the same definitions.

Usage:  python3 -I build_round3.py DATA_DIR
Reads   DATA_DIR/iem_r3/<ST>.csv (METAR with pressure and wind direction, Oct 2024 - Dec 2026),
        every cached day-ahead forecast for the airport, merged (rawdata.airport_forecast): DATA_DIR/openmeteo/
        prev_<ST>.json (rounds 1-2), DATA_DIR/openmeteo_r3/prev_|hold_|ukmo_<ST>.json (round 3),
        DATA_DIR/nights_r2.csv (consistency check only).
Writes  DATA_DIR/nights_r3.csv : one row per airport-night, archive winters 2024-25 and 2025-26 (15 Nov - 15 Feb)
        and the live holdout winter 2026-27 (15 Nov - 19 Dec 2026), airports VIDP VILK VIAR VIJP VEPT VEBN + VIAG.
Labels (unchanged from rounds 1-2): dense00 = any METAR vis <= 202 m in [D 00:00, D 10:00) IST with >= 8 reports;
dense01 = same in [D 01:00, D 10:00) IST with >= 7 reports.
"""
import sys, csv, math, pathlib, datetime as dt

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rawdata  # noqa: E402  (adds app/src to sys.path)
from kohra.features import compute_features, IST  # noqa: E402

DATA = pathlib.Path(sys.argv[1])
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN", "VIAG"]
DENSE_M = 202.0
UKMO = {"visibility": "visibility_previous_day1_ukmo_seamless"}


def nights():
    out = []
    for w in (2024, 2025):
        d = dt.date(w, 11, 15)
        while d <= dt.date(w + 1, 2, 15):
            out.append((w, d)); d += dt.timedelta(days=1)
    d = dt.date(2026, 11, 15)
    while d <= dt.date(2026, 12, 19):
        out.append((2026, d)); d += dt.timedelta(days=1)
    return out


def vis_in(obs, start_ist, end_ist):
    v = []
    for o in obs:
        t = dt.datetime.fromisoformat(o["time"].replace("Z", "")) + IST
        if start_ist <= t < end_ist and o["vis_m"] is not None:
            v.append((t, o["vis_m"]))
    return v


def main():
    rows = []
    for a in AIRPORTS:
        idx = rawdata.ObsIndex(rawdata.iem_obs(a, DATA / "iem_r3"))
        fc, srcs = rawdata.airport_forecast(DATA, a)
        n_kept = 0
        for w, D in nights():
            near = idx.near(D)
            d0 = dt.datetime(D.year, D.month, D.day)
            win = vis_in(near, d0, d0 + dt.timedelta(hours=10))
            if len(win) < 8:
                continue
            w1 = [v for t, v in win if t >= d0 + dt.timedelta(hours=1)]
            r = dict(airport=a, night=D.isoformat(), winter=w, split="holdout" if w == 2026 else "archive",
                     min_vis=min(v for _, v in win), dense00=int(min(v for _, v in win) <= DENSE_M),
                     dense01=(int(min(w1) <= DENSE_M) if len(w1) >= 7 else ""))
            dense_t = [t for t, v in win if v <= DENSE_M]
            r["first_dense_h"] = round((dense_t[0] - d0).total_seconds() / 3600, 2) if dense_t else ""
            r["persist09"] = int(any(t >= d0 + dt.timedelta(hours=9) for t in dense_t))
            f = compute_features("0000", D, near, fc, a)
            f22 = compute_features("2200", D, near, fc, a)
            f["dense_before_2200"] = float(f22["_dense_before_issue"])
            f["dense_before_0000"] = float(f["_dense_before_issue"])
            for k, v in f.items():
                if k.startswith("_"):
                    continue
                r[k] = "" if v is None else v
            rows.append(r); n_kept += 1
        print(a, "nights", n_kept, "forecast files", srcs, flush=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (DATA / "nights_r3.csv").open("w", newline="") as fh:
        wtr = csv.DictWriter(fh, keys); wtr.writeheader(); wtr.writerows(rows)
    print("rows", len(rows))

    # consistency with the round 2 table (archive, 6 airports)
    old = {(r["airport"], r["night"]): r for r in rawdata.read_csv_rows(DATA / "nights_r2.csv")}
    feats = ["prev_bm_T", "prev_bm_RH", "o18_dpd", "o18_wind", "o_dpd_trend3h", "o18_vis_km", "prev_logvis",
             "o22_logvis", "o00_logvis", "o00_minlogvis", "dense00", "dense01"]
    mism = {k: 0 for k in feats}; both = 0; missing_new = 0
    new = {(r["airport"], r["night"]): r for r in rows if r["split"] == "archive"}
    for key, o in old.items():
        n = new.get(key)
        if n is None:
            missing_new += 1; continue
        both += 1
        for k in feats:
            a_, b_ = o[k], n[k]
            if a_ in ("", "nan") and b_ == "":
                continue
            if a_ in ("", "nan") or b_ == "" or abs(float(a_) - float(b_)) > 1e-6:
                mism[k] += 1
    print("round 2 rows", len(old), "| matched", both, "| missing in round 3", missing_new,
          "| extra in round 3", len(set(new) - set(old)))
    print("mismatches vs round 2 per feature:", mism)


if __name__ == "__main__":
    main()
