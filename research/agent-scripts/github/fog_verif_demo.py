"""Demo of reusable pieces found on GitHub, on SYNTHETIC data (numbers mean nothing for Kohra Desk).

Pieces exercised:
  * verification scores POD/FAR/CSI/ETS/HSS/SEDI/bias + Brier, BSS, Murphy decomposition
    (pattern from AtaSakik/esenboga-fog-nowcasting src/esenboga/metrics.py, MIT)
  * reliability table (pattern from UserAkku/fogline core/metrics.py, MIT)
  * isotonic calibration bounded [0.001, 0.99] fitted on held-out data
    (pattern from lakshuki63/kohra-alert ml/train.py, MIT) vs Platt (fogline core/model.py, MIT)
  * threshold chosen on training out-of-fold predictions by max CSI or F2, never on test
  * day-block bootstrap CI (esenboga metrics.block_bootstrap, MIT)
  * leave-one-airport-out (LOAO) cross-validation like the Kohra Desk test
  * Petterssen fog stability index (roznet/flyfun-weather analysis/visibility/methods.py, MIT)
  * properscoring.brier_score cross-check (Apache-2.0)

Run:  venv/bin/python -I fog_verif_demo.py
"""
from __future__ import annotations

import numpy as np
import properscoring as ps
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, fbeta_score, roc_auc_score
from sklearn.model_selection import cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

rng = np.random.default_rng(16122025)
AIRPORTS = ["VIDP", "VILK", "VIAR", "VIJP", "VEPT", "VEBN"]


# ----------------------------------------------------------------------------- synthetic data
def fsi(t2m, td2m, t850, w850_kt):
    """Petterssen Fog Stability Index = 2(T2m-T850) + 2(T2m-Td2m) + wind850[kt]; < 31 => fog likely."""
    return 2.0 * (t2m - t850) + 2.0 * (t2m - td2m) + w850_kt


def make_data(n_per=70):
    rows, y, grp, day = [], [], [], []
    for a_i, a in enumerate(AIRPORTS):
        for d in range(n_per):
            t2m = rng.normal(9, 3)                       # forecast min temp
            dpd = np.abs(rng.normal(2.0, 1.6))           # forecast min dew-point depression
            wind = np.abs(rng.normal(5, 3))              # forecast mean wind km/h
            lowcc = np.clip(rng.normal(20, 25), 0, 100)  # forecast low cloud %
            t850 = t2m + rng.normal(4, 3)                # warm 850 = inversion
            w850 = np.abs(rng.normal(12, 6))
            obs_dpd_18 = dpd + rng.normal(2.5, 1.2)      # observed 18:00 METAR spread
            haze_18 = float(rng.random() < 0.4)          # HZ/BR reported at 18:00
            prev_fog = float(rng.random() < 0.27)
            f = fsi(t2m, t2m - dpd, t850, w850)
            # latent truth: radiation-fog physics + airport bias + noise
            z = (-1.2 - 0.9 * dpd - 0.15 * wind - 0.02 * lowcc - 0.06 * (f - 31)
                 - 0.5 * (obs_dpd_18 - 4.5) + 0.8 * haze_18 + 0.9 * prev_fog
                 + [0.3, 0.4, 0.5, -0.8, -0.6, 0.6][a_i] + rng.normal(0, 0.8))
            rows.append([dpd, wind, lowcc, t2m - t850, f, obs_dpd_18, haze_18, prev_fog])
            y.append(int(rng.random() < 1 / (1 + np.exp(-z))))
            grp.append(a_i)
            day.append(d)
    return np.array(rows), np.array(y), np.array(grp), np.array(day)


FEATS_FCST = [0, 1, 2]                 # "current" style: forecast-only surface vars
FEATS_PLUS = [0, 1, 2, 3, 4, 5, 6, 7]  # + stability/FSI + 18:00 observed METAR + persistence


# ----------------------------------------------------------------------------- scores
def contingency(y, yhat):
    y, yhat = np.asarray(y, bool), np.asarray(yhat, bool)
    return int((yhat & y).sum()), int((yhat & ~y).sum()), int((~yhat & y).sum()), int((~yhat & ~y).sum())


def cat_scores(y, yhat):
    a, b, c, d = contingency(y, yhat)
    n = a + b + c + d
    pod = a / (a + c) if a + c else np.nan
    far = b / (a + b) if a + b else np.nan
    csi = a / (a + b + c) if a + b + c else np.nan
    pofd = b / (b + d) if b + d else np.nan
    a_r = (a + b) * (a + c) / n
    ets = (a - a_r) / (a + b + c - a_r)
    hss = 2 * (a * d - b * c) / ((a + c) * (c + d) + (a + b) * (b + d))
    if 0 < pod < 1 and 0 < pofd < 1:
        lf, lh, l1f, l1h = np.log(pofd), np.log(pod), np.log(1 - pofd), np.log(1 - pod)
        sedi = (lf - lh - l1f + l1h) / (lf + lh + l1f + l1h)
    else:
        sedi = np.nan
    return dict(POD=pod, FAR=far, CSI=csi, ETS=ets, HSS=hss, SEDI=sedi, bias=(a + b) / (a + c))


def brier_decomp(y, p, bins=10):
    k = np.clip((p * bins).astype(int), 0, bins - 1)
    ybar, rel, res = y.mean(), 0.0, 0.0
    for b in range(bins):
        m = k == b
        if m.any():
            rel += m.sum() * (p[m].mean() - y[m].mean()) ** 2
            res += m.sum() * (y[m].mean() - ybar) ** 2
    return rel / len(y), res / len(y), ybar * (1 - ybar)


def reliability(y, p, edges=(0, .1, .3, .5, .7, 1.0001)):
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        if m.any():
            out.append(f"{lo:.1f}-{min(hi,1):.1f}: n={m.sum():3d} pred={p[m].mean():.2f} obs={y[m].mean():.2f}")
    return out


def best_threshold(y, p, how="CSI"):
    grid = np.arange(0.05, 0.9, 0.01)
    if how == "CSI":
        vals = [np.nan_to_num(cat_scores(y, p >= t)["CSI"], nan=-1) for t in grid]
    else:
        vals = [fbeta_score(y, p >= t, beta=2, zero_division=0) for t in grid]
    return float(grid[int(np.argmax(vals))])


def block_bootstrap_csi(y, yhat, blocks, n=1000, seed=0):
    r = np.random.default_rng(seed)
    ub = np.unique(blocks)
    idx_by = [np.flatnonzero(blocks == b) for b in ub]
    s = []
    for _ in range(n):
        idx = np.concatenate([idx_by[k] for k in r.integers(0, len(ub), len(ub))])
        s.append(cat_scores(y[idx], yhat[idx])["CSI"])
    return np.nanquantile(s, [0.025, 0.975])


# ----------------------------------------------------------------------------- LOAO experiment
def make_model(kind):
    if kind == "logreg":
        return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))
    # shallow, monotone boosted trees: + means "more of this -> more fog"
    # feature order FEATS_PLUS: dpd(-), wind(-), lowcc(-), t2m-t850(-), fsi(-), obs_dpd(-), haze(+), prev_fog(+)
    return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, l2_regularization=1.0,
                                          min_samples_leaf=20, monotonic_cst=[-1, -1, -1, -1, -1, -1, 1, 1])


def run(X, y, grp, day, feats, kind, calib):
    p_test = np.zeros(len(y))
    yhat = np.zeros(len(y), bool)
    for g in np.unique(grp):
        tr, te = grp != g, grp == g
        Xtr, Xte = X[tr][:, feats], X[te][:, feats]
        base = make_model(kind)
        if kind != "logreg":
            base.set_params(monotonic_cst=[[-1, -1, -1, -1, -1, -1, 1, 1][i] for i in feats])
        # out-of-fold raw probabilities on the training airports -> calibrator + threshold (no test peeking)
        oof = cross_val_predict(base, Xtr, y[tr], cv=5, method="predict_proba")[:, 1]
        base.fit(Xtr, y[tr])
        raw_te = base.predict_proba(Xte)[:, 1]
        if calib == "isotonic":
            iso = IsotonicRegression(y_min=0.001, y_max=0.99, out_of_bounds="clip").fit(oof, y[tr])
            oof_c, te_c = iso.predict(oof), iso.predict(raw_te)
        elif calib == "platt":
            cal = CalibratedClassifierCV(make_model(kind) if kind == "logreg" else base, method="sigmoid", cv=5)
            cal.fit(Xtr, y[tr])
            oof_c = cross_val_predict(cal, Xtr, y[tr], cv=5, method="predict_proba")[:, 1]
            te_c = cal.predict_proba(Xte)[:, 1]
        else:
            oof_c, te_c = oof, raw_te
        thr = best_threshold(y[tr], oof_c, "CSI")
        p_test[te] = te_c
        yhat[te] = te_c >= thr
    return p_test, yhat


def main():
    X, y, grp, day = make_data()
    print(f"synthetic: {len(y)} airport-nights, {y.sum()} fog ({y.mean():.0%})  [target brief: 421 / 114]")
    clim = np.full(len(y), y.mean())
    blocks = grp * 1000 + day
    print(f"\nFSI example: T2m=8, Td=7, T850=12, w850=10kt -> FSI={fsi(8, 7, 12, 10):.1f} (<31 = fog likely)")
    print(f"\n{'config':38s} {'POD':>5s} {'FAR':>5s} {'CSI':>5s} {'ETS':>5s} {'SEDI':>5s} {'Brier':>6s} {'BSS':>6s} {'AUC':>5s} {'PRAUC':>5s}  CSI 95% CI")
    for feats, fname in [(FEATS_FCST, "fcst-only"), (FEATS_PLUS, "fcst+stab+obs18+persist")]:
        for kind in ["logreg", "hgb_mono"]:
            for calib in ["none", "platt", "isotonic"]:
                p, yhat = run(X, y, grp, day, feats, kind, calib)
                s = cat_scores(y, yhat)
                bs = brier_score_loss(y, p)
                assert abs(bs - ps.brier_score(y, p).mean()) < 1e-12
                bss = 1 - bs / brier_score_loss(y, clim)
                lo, hi = block_bootstrap_csi(y, yhat, blocks, n=300)
                print(f"{fname+' '+kind+' '+calib:38s} {s['POD']:.2f}  {s['FAR']:.2f}  {s['CSI']:.2f}  {s['ETS']:.2f}  "
                      f"{s['SEDI']:.2f}  {bs:.3f}  {bss:+.2f}  {roc_auc_score(y, p):.2f}  {average_precision_score(y, p):.2f}  [{lo:.2f},{hi:.2f}]")
                if fname.startswith("fcst+") and kind == "logreg" and calib == "isotonic":
                    keep = (p, yhat)
    p, yhat = keep
    rel, res, unc = brier_decomp(y, p)
    print(f"\nMurphy decomposition (fcst+.. logreg isotonic): REL={rel:.4f} RES={res:.4f} UNC={unc:.4f} -> BS~{rel-res+unc:.4f}")
    print("Reliability (same bins as Kohra Desk brief):")
    for line in reliability(y, p):
        print("  ", line)
    print("\nPer-airport POD/FAR:")
    for g, a in enumerate(AIRPORTS):
        m = grp == g
        s = cat_scores(y[m], yhat[m])
        print(f"  {a}: POD {s['POD']:.2f} FAR {s['FAR']:.2f} (n={m.sum()}, fog={y[m].sum()})")


if __name__ == "__main__":
    main()
