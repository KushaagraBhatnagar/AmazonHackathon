"""Round 3 experiments. Same protocol as Round 2 (logistic regression, leave-one-airport-out, two-way
2024-25 <-> 2025-26, pooled over the 6 training airports), plus a stationary block bootstrap, calibration
intercept/slope, relative economic value, and a live holdout on the unseen winter 2026-27.

Usage:  python3 -I run_round3.py DATA_DIR [N_BOOT]
Reads DATA_DIR/nights_r3.csv (build_round3.py). Writes DATA_DIR/results/round3/*.csv and run_log.txt.

Variants are declared here before running (see README.md for the adoption rule).
"""
import sys, json, pathlib, warnings
import numpy as np, pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evalkit import make_lr, metrics, paired_ci, abs_ci, WATCH, LIKELY  # noqa: E402

warnings.filterwarnings("ignore")
DATA = pathlib.Path(sys.argv[1]); NBOOT = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
OUT = DATA / "results" / "round3"; OUT.mkdir(parents=True, exist_ok=True)
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]
C_GRID = [0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0]

FC = ["prev_bm_T", "prev_bm_Td", "prev_bm_RH", "prev_bm_CC"]
R18 = FC + ["o18_dpd", "o18_wind", "o_dpd_trend3h", "o18_vis_km", "prev_logvis"]
UPD = lambda k: [f"o{k}_logvis", f"o{k}_dpd", f"o{k}_dpd_tr", f"o{k}_wind", f"o{k}_br", f"o{k}_fg", f"o{k}_cool",
                 f"o{k}_minlogvis"]
P = ["o18_p", "o_p_trend3h"]
WD = ["o18_wdir_sin", "o18_wdir_cos"]
SEAS = ["doy_sin", "doy_cos"]
UK = ["ukmo_vis_night_minlog"]
V6 = R18 + UPD("22")
V7 = R18 + UPD("22") + UPD("00")
DELTA = ["d2200_0000_logvis", "d2200_0000_dpd", "d2200_0000_cool"]

# (key, run, target, features, C) ; C = "nested" -> chosen by time-ordered nested CV
EXPS = [
    ("REF18", "1800", "dense00", R18, 1.0),
    ("18+P", "1800", "dense00", R18 + P, 1.0),          # M2 pressure + 3 h trend
    ("18+WD", "1800", "dense00", R18 + WD, 1.0),        # M3 wind direction
    ("18+SEAS", "1800", "dense00", R18 + SEAS, 1.0),    # M5 seasonal harmonics
    ("18+UKMO", "1800", "dense00", R18 + UK, 1.0),      # M7 UKMO visibility
    ("REF22", "2200", "dense00", V6, 1.0),
    ("22+UKMO", "2200", "dense00", V6 + UK, 1.0),       # M7
    ("22+P", "2200", "dense00", V6 + P, 1.0),           # M2
    ("REF00", "0000", "dense01", V7, 1.0),
    ("00 V7 nestedC", "0000", "dense01", V7, "nested"),                                   # M1
    ("00 V7 slim", "0000", "dense01", [f for f in V7 if f not in ("o22_br", "o22_fg")], 1.0),  # M1
    ("00 V7 compact", "0000", "dense01", R18 + UPD("00") + DELTA, 1.0),                    # M1
]
REF = {"1800": "REF18", "2200": "REF22", "0000": "REF00"}
# UKMO visibility could only be downloaded for some airports before the Open-Meteo quota ran out: the UKMO
# variants are trained and tested on the airports whose archive nights have it (coverage >= 75%), and compared
# with the reference refitted on exactly those airports and nights.
UKMO_KEYS = {"18+UKMO": "REF18 (UKMO airports)", "22+UKMO": "REF22 (UKMO airports)"}
RELEVANT = {"1800": "Watch", "2200": "Likely", "0000": "Likely"}

d = pd.read_csv(DATA / "nights_r3.csv")
arch = d[(d.split == "archive") & d.airport.isin(AIRPORTS) & d.prev_bm_RH.notna()].reset_index(drop=True)
hold = d[(d.split == "holdout") & d.prev_bm_RH.notna()].reset_index(drop=True)
log = open(OUT / "run_log.txt", "w")


def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.write(s + "\n")


def choose_C(tr, feats, target, nblocks=4):
    """Time-ordered (forward-chaining) inner CV: sort training dates, cut into contiguous blocks, fit on earlier
    blocks, score log-loss on the next block; pick the C with the lowest total log-loss."""
    dates = np.array(sorted(tr.night.unique())); cuts = np.array_split(dates, nblocks)
    best, bestC = np.inf, 1.0
    for C in C_GRID:
        ll = 0.0
        for k in range(1, nblocks):
            fit = tr[tr.night.isin(np.concatenate(cuts[:k]))]; val = tr[tr.night.isin(cuts[k])]
            if fit[target].nunique() < 2 or val.empty:
                continue
            p = np.clip(make_lr(C).fit(fit[feats], fit[target]).predict_proba(val[feats])[:, 1], 1e-6, 1 - 1e-6)
            yv = val[target].values
            ll += -np.sum(yv * np.log(p) + (1 - yv) * np.log(1 - p))
        if ll < best:
            best, bestC = ll, C
    return bestC


def run_loao(feats, target, C, airports=None):
    data = arch.dropna(subset=[target])
    if airports is not None:
        data = data[data.airport.isin(airports)]
    p = pd.Series(np.nan, index=data.index); used = []
    for trw, tew in [(2024, 2025), (2025, 2024)]:
        for a in (airports or AIRPORTS):
            tr = data[(data.winter == trw) & (data.airport != a)]; te = data[(data.winter == tew) & (data.airport == a)]
            if te.empty:
                continue
            c = choose_C(tr, feats, target) if C == "nested" else C
            used.append(c)
            p[te.index] = make_lr(c).fit(tr[feats], tr[target]).predict_proba(te[feats])[:, 1]
    return p, used


def fit_full(feats, target, C, airports=None):
    tr = arch.dropna(subset=[target])
    if airports is not None:
        tr = tr[tr.airport.isin(airports)]
    c = choose_C(tr, feats, target) if C == "nested" else C
    return make_lr(c).fit(tr[feats], tr[target]), c


def main():
    say(f"archive rows {len(arch)} (fog00 {int(arch.dense00.sum())}); holdout rows {len(hold)} "
        f"(6 airports {int(hold.airport.isin(AIRPORTS).sum())}, VIAG {int((hold.airport == 'VIAG').sum())}); "
        f"holdout fog00 {int(hold.dense00.sum())}")
    for c in ["o18_p", "o_p_trend3h", "o18_wdir_sin", "ukmo_vis_night_minlog"]:
        say(f"coverage {c}: archive {arch[c].notna().mean():.3f}  holdout {hold[c].notna().mean():.3f}")
    cov = arch.groupby("airport").ukmo_vis_night_minlog.apply(lambda x: x.notna().mean())
    uk_air = [a for a in AIRPORTS if cov.get(a, 0) >= 0.75]
    say("UKMO archive coverage by airport:", cov.round(2).to_dict(), "-> UKMO variants use", uk_air)
    exps = list(EXPS)
    for k, refname in UKMO_KEYS.items():
        e = next(x for x in EXPS if x[0] == k)
        r = next(x for x in EXPS if x[0] == REF[e[1]])
        exps.insert(exps.index(e), (refname,) + r[1:])
    SUB = {k: uk_air for k in list(UKMO_KEYS) + list(UKMO_KEYS.values())}
    REFOF = lambda key, run: UKMO_KEYS.get(key, REF[run])
    P_, Cs, H_ = {}, {}, {}
    for key, run, target, feats, C in exps:
        P_[key], Cs[key] = run_loao(feats, target, C, SUB.get(key))
        mdl, cfull = fit_full(feats, target, C, SUB.get(key))
        H_[key] = pd.Series(mdl.predict_proba(hold[feats])[:, 1], index=hold.index)
        say("ran", key, "C used:", sorted(set(Cs[key])) if C == "nested" else C, "| full-fit C", cfull)

    rng = np.random.default_rng(20261219)
    head, pair, hrows = [], [], []
    for key, run, target, feats, C in exps:
        p = P_[key]; idx = p.index[p.notna()]
        y = arch.loc[idx, target].values.astype(int); pv = p[idx].values; dates = arch.loc[idx, "night"].values
        m = metrics(y, pv); ci = abs_ci(y, pv, dates, NBOOT, rng, "block")
        r = dict(exp=key, run=run, target=target, n_feat=len(feats), **{k: m[k] for k in m})
        for k, (lo, hi) in ci.items():
            r[k + "_lo"], r[k + "_hi"] = lo, hi
        head.append(r)
        ref = REFOF(key, run)
        # holdout (training airports that have a holdout forecast; VIAG reported separately)
        for grp, msk in (("holdout_train_airports", hold.airport.isin(AIRPORTS)), ("holdout_VIAG", hold.airport == "VIAG")):
            hh = hold[msk].dropna(subset=[target])
            if hh.empty:
                continue
            yh = hh[target].values.astype(int); ph = H_[key][hh.index].values
            mh = metrics(yh, ph); prh = H_[ref][hh.index].values; mr = metrics(yh, prh)
            hrows.append(dict(exp=key, run=run, group=grp, **mh,
                              dBrier_vs_ref=mh["Brier"] - mr["Brier"],
                              dCSI_rel_vs_ref=(mh[f"CSI@{RELEVANT[run]}"] - mr[f"CSI@{RELEVANT[run]}"])
                              if not (np.isnan(mh[f"CSI@{RELEVANT[run]}"]) or np.isnan(mr[f"CSI@{RELEVANT[run]}"])) else np.nan))
        if key == ref or key in UKMO_KEYS.values():
            continue
        pa = P_[ref][idx].values; mref = metrics(y, pa)
        cib = paired_ci(y, pa, pv, dates, NBOOT, rng, "block"); cii = paired_ci(y, pa, pv, dates, NBOOT, rng, "iid")
        dr = dict(exp=key, vs=ref, run=run, n=len(y))
        for k in cib:
            dr["d" + k] = m[k] - mref[k]
            dr["d" + k + "_blo"], dr["d" + k + "_bhi"] = cib[k]
            dr["d" + k + "_ilo"], dr["d" + k + "_ihi"] = cii[k]
        pair.append(dr)

    H = pd.DataFrame(head); H.to_csv(OUT / "headline.csv", index=False)
    D = pd.DataFrame(pair); D.to_csv(OUT / "paired_vs_reference.csv", index=False)
    HO = pd.DataFrame(hrows); HO.to_csv(OUT / "holdout_2026_27.csv", index=False)
    pred = arch[["airport", "night", "winter", "dense00", "dense01"]].copy()
    for k in P_:
        pred[k] = P_[k]
    pred.to_csv(OUT / "predictions_archive.csv", index=False)
    hp = hold[["airport", "night", "dense00", "dense01", "min_vis"]].copy()
    for k in H_:
        hp[k] = H_[k]
    hp.to_csv(OUT / "predictions_holdout.csv", index=False)

    with pd.option_context("display.width", 250, "display.max_columns", 40):
        say(H[["exp", "n", "events", "POD@Watch", "FAR@Watch", "CSI@Watch", "CSI@Watch_lo", "CSI@Watch_hi",
               "POD@Likely", "FAR@Likely", "CSI@Likely", "Brier", "AUC", "cal_intercept", "cal_slope",
               "REV@Watch", "REV@Likely"]].round(3).to_string(index=False))
        cols = ["exp"]
        for k in ["CSI@Watch", "CSI@Likely", "POD@Watch", "POD@Likely", "Brier", "cal_slope"]:
            cols += ["d" + k, "d" + k + "_blo", "d" + k + "_bhi"]
        say(D[cols].round(3).to_string(index=False))
        say(D[["exp", "dCSI@Watch_ilo", "dCSI@Watch_ihi", "dCSI@Likely_ilo", "dCSI@Likely_ihi", "dBrier_ilo",
               "dBrier_ihi"]].round(3).to_string(index=False))
        say(HO[["exp", "group", "n", "events", "hits@Watch", "misses@Watch", "fa@Watch", "hits@Likely", "fa@Likely",
                "CSI@Watch", "CSI@Likely", "Brier", "AUC", "dBrier_vs_ref", "dCSI_rel_vs_ref"]].round(3).to_string(index=False))

    # adoption rule (declared in README before running)
    dec = []
    for _, r in D.iterrows():
        rel = RELEVANT[r.run]
        gain = (r[f"dCSI@{rel}_blo"] > 0) or (r["dBrier_bhi"] < 0)
        podloss = (r["dPOD@Watch_bhi"] < 0) or (r["dPOD@Likely_bhi"] < 0)
        ho = HO[(HO.exp == r.exp) & (HO.group == "holdout_train_airports")]
        ho_ok = bool(len(ho)) and (ho.dBrier_vs_ref.iloc[0] <= 0.002) and \
            (np.isnan(ho.dCSI_rel_vs_ref.iloc[0]) or ho.dCSI_rel_vs_ref.iloc[0] >= -0.02)
        dec.append(dict(exp=r.exp, run=r.run, archive_gain_significant=bool(gain), significant_pod_loss=bool(podloss),
                        holdout_not_worse=bool(ho_ok), adopt=bool(gain and not podloss and ho_ok)))
    DEC = pd.DataFrame(dec); DEC.to_csv(OUT / "decisions.csv", index=False)
    say(DEC.to_string(index=False))
    json.dump({k: [float(c) if c != "nested" else c for c in v] for k, v in Cs.items()},
              open(OUT / "C_used.json", "w"))


if __name__ == "__main__":
    main()
