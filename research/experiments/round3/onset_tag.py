"""P2: validate the early-onset / late-onset tag on the METAR archive.

Usage:  python3 -I onset_tag.py DATA_DIR
Reads DATA_DIR/iem/<ST>.csv (full archive, 2012 - Dec 2026). Writes DATA_DIR/results/round3/onset_tag.csv/.json.

Night D, season 15 Nov - 15 Feb, winters 2012-13 to 2025-26 plus 15 Nov - 18 Dec 2026.
A night is used if it has >= 8 visibility reports in [D 00:00, D 10:00) IST (same rule as the labels) and at
least one report in (D-1 18:00, D 00:00].
Onset   = first report with vis <= 202 m after 18:00 IST on D-1 and before 09:00 IST on D.
Early   = onset at or before 00:00 IST (exactly what `_dense_before_issue` sees at the 00:00 run).
Late    = onset after 00:00 and before 09:00 IST.
Persist = at least one report with vis <= 202 m in [09:00, 10:00) IST on D ("still present at or after 09:00").
CIs: Wilson for each proportion; difference CI from a bootstrap over dates (2000 draws, all airports on a date
move together).
"""
import sys, json, pathlib, datetime as dt
import numpy as np
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rawdata  # noqa: E402
from evalkit import wilson  # noqa: E402
from kohra.features import IST  # noqa: E402

DATA = pathlib.Path(sys.argv[1]); OUT = DATA / "results" / "round3"; OUT.mkdir(parents=True, exist_ok=True)
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN", "VIAG"]


def nights():
    for w in range(2012, 2026):
        d = dt.date(w, 11, 15)
        while d <= dt.date(w + 1, 2, 15):
            yield w, d; d += dt.timedelta(days=1)
    d = dt.date(2026, 11, 15)
    while d <= dt.date(2026, 12, 18):
        yield 2026, d; d += dt.timedelta(days=1)


rows = []
for a in AIRPORTS:
    idx = rawdata.ObsIndex(rawdata.iem_obs(a))
    for w, D in nights():
        d0 = dt.datetime(D.year, D.month, D.day)
        rep = []
        for o in idx.near(D):
            t = dt.datetime.fromisoformat(o["time"].replace("Z", "")) + IST
            if d0 - dt.timedelta(hours=6) < t < d0 + dt.timedelta(hours=10) and o["vis_m"] is not None:
                rep.append((t, o["vis_m"]))
        if sum(1 for t, _ in rep if t >= d0) < 8 or not any(t <= d0 for t, _ in rep):
            continue
        dense = [t for t, v in rep if v <= 202.0]
        on = [t for t in dense if t < d0 + dt.timedelta(hours=9)]
        if not on:
            continue
        onset = on[0]
        rows.append(dict(airport=a, night=D.isoformat(), winter=w, early=int(onset <= d0),
                         onset_h=(onset - d0).total_seconds() / 3600,
                         persist=int(any(t >= d0 + dt.timedelta(hours=9) for t in dense)),
                         last_dense_h=(dense[-1] - d0).total_seconds() / 3600))

import csv
with (OUT / "onset_tag.csv").open("w", newline="") as fh:
    wtr = csv.DictWriter(fh, list(rows[0])); wtr.writeheader(); wtr.writerows(rows)
e = np.array([r["early"] for r in rows]); p = np.array([r["persist"] for r in rows])
dates = np.array([r["night"] for r in rows]); airports = np.array([r["airport"] for r in rows])


def summary(mask):
    ee, pp, dd = e[mask], p[mask], dates[mask]
    ke, ne = int(pp[ee == 1].sum()), int((ee == 1).sum()); kl, nl = int(pp[ee == 0].sum()), int((ee == 0).sum())
    rng = np.random.default_rng(1); ud = np.unique(dd); mem = {u: np.where(dd == u)[0] for u in ud}; diffs = []
    for _ in range(2000):
        s = np.concatenate([mem[u] for u in rng.choice(ud, len(ud))])
        a_, b_ = pp[s][ee[s] == 1], pp[s][ee[s] == 0]
        if len(a_) and len(b_):
            diffs.append(a_.mean() - b_.mean())
    return dict(early_n=ne, early_persist=ke, p_early=ke / ne if ne else None, p_early_ci=wilson(ke, ne),
                late_n=nl, late_persist=kl, p_late=kl / nl if nl else None, p_late_ci=wilson(kl, nl),
                diff=(ke / ne - kl / nl) if ne and nl else None,
                diff_ci=(float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))) if diffs else None)


res = {"all_6_training_airports": summary(airports != "VIAG"), "VIAG": summary(airports == "VIAG"),
       "VIDP": summary(airports == "VIDP"),
       "winters_2024_26_6_airports": summary((airports != "VIAG") & np.isin([r["winter"] for r in rows], [2024, 2025]))}
for a in ["VILK", "VIAR", "VIJP", "VEPT", "VEBN"]:
    res[a] = summary(airports == a)
med = {k: float(np.median([r["last_dense_h"] for r in rows if r["early"] == k and r["airport"] != "VIAG"])) for k in (0, 1)}
res["median_last_dense_hour_IST"] = {"early": med[1], "late": med[0]}
res = json.loads(json.dumps(res, default=float))
(OUT / "onset_tag.json").write_text(json.dumps(res, indent=1))
for k, v in res.items():
    print(k, v)
