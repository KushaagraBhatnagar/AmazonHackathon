"""Round 2 experiments: night updates (22:00, 00:00 IST), neighbour-airport features, CAMS aerosol, regional target,
CSI-optimised thresholds. Same protocol as round 1: leave-one-airport-out, two-way (train 2024-25 -> test 2025-26 and
train 2025-26 -> test 2024-25), pooled; logistic regression (median impute -> standardise -> L2 LR, C=1).

Usage:  python3 -I run_round2.py DATA_DIR [N_BOOT]
Reads DATA_DIR/nights_r2.csv (build_round2.py). Writes DATA_DIR/results/round2/*.csv|json and round2/model_*.json.
Bootstrap: resample test *dates* with replacement (all airports on a date move together), 95% percentile CIs.
"""
import sys, json, pathlib, warnings
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

warnings.filterwarnings("ignore")
DATA = pathlib.Path(sys.argv[1]); NBOOT = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
OUT = DATA / "results" / "round2"; OUT.mkdir(parents=True, exist_ok=True)
HERE = pathlib.Path(__file__).resolve().parent
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]
WATCH, LIKELY = 0.28, 0.60
RNG = np.random.default_rng(42)

d = pd.read_csv(DATA / "nights_r2.csv")
d = d.dropna(subset=["prev_bm_RH"]).reset_index(drop=True)          # forecast available (all 995 round-1 nights)

FC = ["prev_bm_T", "prev_bm_Td", "prev_bm_RH", "prev_bm_CC"]
R18 = FC + ["o18_dpd", "o18_wind", "o_dpd_trend3h", "o18_vis_km", "prev_logvis"]          # round-1 "R compact"
NB = lambda k: [f"nb{k}_frac1k", f"nb{k}_minlogvis", f"nb{k}_mindpd", f"nb{k}_fgbr"]
AQ = ["aq_pm25", "aq_aod", "o18_hz"]
UPD = lambda k: [f"o{k}_logvis", f"o{k}_dpd", f"o{k}_dpd_tr", f"o{k}_wind", f"o{k}_br", f"o{k}_fg", f"o{k}_cool", f"o{k}_minlogvis"]

# pre-declared variants: (name, issue, target, features)
EXPS = [
    ("18:00 R compact (round-1 reference)", "18", "dense00", R18),
    ("18:00 R + neighbours", "18", "dense00", R18 + NB("18")),
    ("18:00 R + aerosol (CAMS PM2.5, AOD, METAR HZ/FU)", "18", "dense00", R18 + AQ),
    ("18:00 R + neighbours + aerosol", "18", "dense00", R18 + NB("18") + AQ),
    ("22:00 update: R + 22:00 METAR", "22", "dense00", R18 + UPD("22")),
    ("22:00 update: R + 22:00 METAR + neighbours", "22", "dense00", R18 + UPD("22") + NB("22")),
    ("18:00 R compact, target 01-10 (reference for 00:00)", "18", "dense01", R18),
    ("00:00 update: R + 00:00 METAR", "00", "dense01", R18 + UPD("00")),
    ("00:00 update: R + 00:00 METAR + neighbours", "00", "dense01", R18 + UPD("00") + NB("00")),
    ("00:00 update: R + 22:00 + 00:00 METAR (night trajectory)", "00", "dense01", R18 + UPD("22") + UPD("00")),
]
REF = {"dense00": EXPS[0][0], "dense01": EXPS[6][0]}


def make_lr():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=1.0, max_iter=3000))


def scores(y, yhat):
    h = int(((y == 1) & (yhat == 1)).sum()); m = int(((y == 1) & (yhat == 0)).sum()); f = int(((y == 0) & (yhat == 1)).sum())
    n = len(y); hr = (h + m) * (h + f) / n if n else np.nan
    return dict(POD=h / (h + m) if h + m else np.nan, FAR=f / (h + f) if h + f else np.nan,
                CSI=h / (h + m + f) if h + m + f else np.nan,
                ETS=(h - hr) / (h + m + f - hr) if (h + m + f - hr) else np.nan)


def oof(tr, feats, target):
    p = np.full(len(tr), np.nan)
    for a in tr.airport.unique():
        m = (tr.airport == a).values
        if tr.loc[~m, target].nunique() < 2:
            continue
        p[m] = make_lr().fit(tr.loc[~m, feats], tr.loc[~m, target]).predict_proba(tr.loc[m, feats])[:, 1]
    return p


def csi_threshold(y, p):
    grid = np.round(np.arange(0.05, 0.91, 0.01), 2)
    c = [scores(y, (p >= t).astype(int))["CSI"] for t in grid]
    return float(grid[int(np.nanargmax(c))])


def run(feats, target):
    """two-way LOAO; returns test probabilities and the CSI-optimal threshold chosen on each fold's training OOF."""
    data = d.dropna(subset=[target])
    p = pd.Series(np.nan, index=data.index); thr = pd.Series(np.nan, index=data.index)
    for trw, tew in [(2024, 2025), (2025, 2024)]:
        for a in AIRPORTS:
            tr = data[(data.winter == trw) & (data.airport != a)]; te = data[(data.winter == tew) & (data.airport == a)]
            if te.empty:
                continue
            p[te.index] = make_lr().fit(tr[feats], tr[target]).predict_proba(te[feats])[:, 1]
            po = oof(tr, feats, target); ok = ~np.isnan(po)
            thr[te.index] = csi_threshold(tr[target].values[ok], po[ok])
    return p, thr


def boot(y, dates, fn, nboot=NBOOT):
    ud = np.unique(dates); idx = {u: np.where(dates == u)[0] for u in ud}; out = []
    for _ in range(nboot):
        s = np.concatenate([idx[u] for u in RNG.choice(ud, len(ud), replace=True)])
        out.append(fn(s))
    out = pd.DataFrame(out)
    return {k: (float(np.nanpercentile(out[k], 2.5)), float(np.nanpercentile(out[k], 97.5))) for k in out}


def metrics(y, p, thrs):
    r = {}
    for lab, t in thrs.items():
        yh = (p >= t).astype(int)
        for k, v in scores(y, yh).items():
            r[f"{k}@{lab}"] = v
    r["Brier"] = float(np.mean((p - y) ** 2))
    return r


def main():
    P, TH = {}, {}
    for name, issue, target, feats in EXPS:
        P[name], TH[name] = run(feats, target)
        print("ran", name, flush=True)
    rows, diffs = [], []
    for name, issue, target, feats in EXPS:
        p = P[name]; ok = p.notna(); idx = p.index[ok]
        y = d.loc[idx, target].values.astype(int); pv = p[idx].values; tt = TH[name][idx].values
        dates = d.loc[idx, "night"].values
        thrs = {"Watch": WATCH, "Likely": LIKELY, "CSIopt": tt}
        m = metrics(y, pv, thrs)
        ci = boot(y, dates, lambda s: metrics(y[s], pv[s], {"Watch": WATCH, "Likely": LIKELY, "CSIopt": tt[s]}))
        r = dict(exp=name, issue=issue, target=target, n=len(y), fog=int(y.sum()), AUC=roc_auc_score(y, pv),
                 CSIopt_thr_mean=float(np.mean(tt)), CSIopt_thr_range=f"{tt.min():.2f}-{tt.max():.2f}")
        for k, v in m.items():
            r[k] = v; r[k + "_lo"], r[k + "_hi"] = ci[k]
        # POD on nights where dense fog had NOT yet been observed between 18:00 and the issue time ("new onset")
        if issue in ("22", "00"):
            fa = d.loc[idx, f"o{issue}_fog_already"].values
            new = (y == 1) & (fa != 1)
            r["n_fog_already"] = int(((y == 1) & (fa == 1)).sum())
            r["n_fog_new_onset"] = int(new.sum())
            r["POD@Watch_new_onset"] = float(np.mean(pv[new] >= WATCH))
            r["POD@Likely_new_onset"] = float(np.mean(pv[new] >= LIKELY))
            pref = P[REF[target]][idx].values
            r["ref18_POD@Watch_new_onset"] = float(np.mean(pref[new] >= WATCH))
            r["ref18_POD@Likely_new_onset"] = float(np.mean(pref[new] >= LIKELY))
        rows.append(r)
        ref = REF[target]
        if name != ref:
            pa = P[ref][idx].values; ta = TH[ref][idx].values
            def dfn(s):
                a = metrics(y[s], pa[s], {"Watch": WATCH, "Likely": LIKELY, "CSIopt": ta[s]})
                b = metrics(y[s], pv[s], {"Watch": WATCH, "Likely": LIKELY, "CSIopt": tt[s]})
                return {k: b[k] - a[k] for k in b}
            a0 = metrics(y, pa, {"Watch": WATCH, "Likely": LIKELY, "CSIopt": ta})
            dc = boot(y, dates, dfn)
            dr = dict(exp=name, vs=ref, n=len(y))
            for k in ["CSI@Watch", "FAR@Watch", "POD@Watch", "CSI@Likely", "CSI@CSIopt", "Brier"]:
                dr["d" + k] = m[k] - a0[k]; dr["d" + k + "_lo"], dr["d" + k + "_hi"] = dc[k]
            diffs.append(dr)
    T = pd.DataFrame(rows); T.to_csv(OUT / "headline.csv", index=False)
    D = pd.DataFrame(diffs); D.to_csv(OUT / "paired_vs_reference.csv", index=False)
    with pd.option_context("display.width", 260, "display.max_columns", 60, "display.max_colwidth", 52):
        cols = ["exp", "n", "fog", "POD@Watch", "FAR@Watch", "CSI@Watch", "CSI@Watch_lo", "CSI@Watch_hi", "POD@Likely",
                "FAR@Likely", "CSI@Likely", "POD@CSIopt", "FAR@CSIopt", "CSI@CSIopt", "CSIopt_thr_mean", "Brier", "AUC"]
        print(T[cols].round(3).to_string(index=False))
        print(T[[c for c in ["exp", "n_fog_already", "n_fog_new_onset", "POD@Watch_new_onset", "ref18_POD@Watch_new_onset", "POD@Likely_new_onset", "ref18_POD@Likely_new_onset"] if c in T]].round(3).to_string(index=False))
        print(D.round(3).to_string(index=False))
    pred = d[["airport", "night", "winter", "dense00", "dense01", "o22_fog_already", "o00_fog_already"]].copy()
    for n in P:
        pred[n] = P[n]; pred[n + "|thr"] = TH[n]
    pred.to_csv(OUT / "predictions.csv", index=False)

    # per-airport CSI at Watch
    pa_rows = []
    for name, issue, target, feats in EXPS:
        for a in AIRPORTS:
            m = (pred.airport == a) & pred[name].notna()
            y = pred.loc[m, target].values.astype(int)
            s = scores(y, (pred.loc[m, name].values >= WATCH).astype(int))
            pa_rows.append(dict(exp=name, airport=a, fog=int(y.sum()), **s))
    PA = pd.DataFrame(pa_rows); PA.to_csv(OUT / "per_airport.csv", index=False)
    with pd.option_context("display.width", 260, "display.max_colwidth", 60):
        print(PA[PA.airport == "VIDP"].round(3).to_string(index=False))
    # per test winter (consistency of the two directions), Watch and Likely CSI
    pw = []
    for name, issue, target, feats in EXPS:
        for w in (2024, 2025):
            m = (pred.winter == w) & pred[name].notna(); y = pred.loc[m, target].values.astype(int); p = pred.loc[m, name].values
            pw.append(dict(exp=name, test_winter=f"{w}-{(w + 1) % 100:02d}", fog=int(y.sum()),
                           **{f"{k}@W": v for k, v in scores(y, (p >= WATCH).astype(int)).items() if k != "ETS"},
                           **{f"{k}@L": v for k, v in scores(y, (p >= LIKELY).astype(int)).items() if k != "ETS"},
                           Brier=float(np.mean((p - y) ** 2))))
    PW = pd.DataFrame(pw); PW.to_csv(OUT / "per_winter.csv", index=False)
    with pd.option_context("display.width", 260, "display.max_colwidth", 60):
        print(PW.round(3).to_string(index=False))

    # 5a. regional decision: corridor proxy = dense fog at VIDP or VILK the same night (Agra has no usable archive)
    reg = []
    for name, issue, target, feats in EXPS:
        w = pred.pivot_table(index="night", columns="airport", values=[name, target])
        w = w.dropna(subset=[(name, "VIDP"), (name, "VILK"), (target, "VIDP"), (target, "VILK")])
        y = ((w[(target, "VIDP")] + w[(target, "VILK")]) > 0).astype(int).values
        pmax = np.maximum(w[(name, "VIDP")].values, w[(name, "VILK")].values)
        s = scores(y, (pmax >= WATCH).astype(int)); dates = w.index.values
        ci = boot(y, dates, lambda s_: scores(y[s_], (pmax[s_] >= WATCH).astype(int)))
        # station-level on the same nights for comparison
        ys = np.concatenate([w[(target, "VIDP")].values, w[(target, "VILK")].values]).astype(int)
        ps = np.concatenate([w[(name, "VIDP")].values, w[(name, "VILK")].values])
        st = scores(ys, (ps >= WATCH).astype(int))
        reg.append(dict(exp=name, nights=len(y), regional_fog=int(y.sum()), reg_POD=s["POD"], reg_FAR=s["FAR"], reg_CSI=s["CSI"],
                        reg_CSI_lo=ci["CSI"][0], reg_CSI_hi=ci["CSI"][1], station_POD=st["POD"], station_FAR=st["FAR"], station_CSI=st["CSI"]))
    G = pd.DataFrame(reg); G.to_csv(OUT / "regional.csv", index=False)
    with pd.option_context("display.width", 260, "display.max_columns", 30):
        print(G.round(3).to_string(index=False))

    # export production models: trained on both winters, all 6 airports; thresholds from LOAO OOF over both winters
    export = {"model_1800.json": EXPS[0], "model_2200.json": EXPS[4], "model_0000.json": EXPS[9]}
    for fname, (name, issue, target, feats) in export.items():
        tr = d.dropna(subset=[target])
        mdl = make_lr().fit(tr[feats], tr[target]); po = oof(tr, feats, target); ok = ~np.isnan(po)
        imp, sc, lr = mdl.steps[0][1], mdl.steps[1][1], mdl.steps[2][1]
        js = {"model": "logistic_regression", "variant": name,
              "issue_time_ist": {"18": "18:00 on D-1", "22": "22:00 on D-1", "00": "00:00 on D"}[issue],
              "target": {"dense00": "any METAR vis <= 200 m, 00:00-10:00 IST on D", "dense01": "any METAR vis <= 200 m, 01:00-10:00 IST on D"}[target],
              "trained_on": "winters 2024-25 + 2025-26 (15 Nov-15 Feb), VIDP VILK VIAR VIJP VEPT VEBN",
              "n_train": int(len(tr)), "n_fog": int(tr[target].sum()), "features": feats,
              "impute_median": [round(float(x), 5) for x in imp.statistics_], "mean": [round(float(x), 5) for x in sc.mean_],
              "scale": [round(float(x), 5) for x in sc.scale_], "coef_standardised": [round(float(x), 5) for x in lr.coef_[0]],
              "intercept": round(float(lr.intercept_[0]), 5),
              "thresholds": {"watch": WATCH, "likely": LIKELY, "csi_optimal_oof": csi_threshold(tr[target].values[ok], po[ok])},
              "how_to_score": "x=(value or impute_median); z=(x-mean)/scale; p=1/(1+exp(-(intercept+sum(coef*z))))"}
        (HERE / fname).write_text(json.dumps(js, indent=1)); print("wrote", fname, js["thresholds"])
        print("  coefs:", sorted(zip(feats, js["coef_standardised"]), key=lambda t: -abs(t[1]))[:8])


if __name__ == "__main__":
    main()
