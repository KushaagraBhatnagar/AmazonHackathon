"""Round 3 evaluation helpers: model fitting, skill scores, calibration, economic value, bootstraps."""
import numpy as np
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

WATCH, LIKELY = 0.28, 0.60


def make_lr(C=1.0):
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=C, max_iter=5000))


def contingency(y, yhat):
    h = int(((y == 1) & (yhat == 1)).sum()); m = int(((y == 1) & (yhat == 0)).sum())
    f = int(((y == 0) & (yhat == 1)).sum()); c = int(((y == 0) & (yhat == 0)).sum())
    return h, m, f, c


def rev(h, m, f, c, alpha):
    """Relative economic value (Richardson 2000) for a user with cost/loss ratio alpha; expenses per night / L."""
    n = h + m + f + c
    if n == 0:
        return np.nan
    s = (h + m) / n
    e_fc = alpha * (h + f) / n + m / n
    e_cl = min(alpha, s); e_pf = alpha * s
    return (e_cl - e_fc) / (e_cl - e_pf) if e_cl > e_pf else np.nan


def _newton_logit(x, y, offset=False, iters=50):
    """Calibration fits. offset=False: y ~ a + b*x (returns a, b). offset=True: y ~ a + offset(x) (returns a)."""
    a, b = 0.0, 1.0
    for _ in range(iters):
        eta = a + b * x
        p = 1 / (1 + np.exp(-np.clip(eta, -30, 30)))
        w = p * (1 - p) + 1e-12
        if offset:
            step = np.sum(y - p) / np.sum(w); a += step
            if abs(step) < 1e-10:
                break
        else:
            g = np.array([np.sum(y - p), np.sum((y - p) * x)])
            H = np.array([[np.sum(w), np.sum(w * x)], [np.sum(w * x), np.sum(w * x * x)]])
            try:
                st = np.linalg.solve(H, g)
            except np.linalg.LinAlgError:
                return np.nan, np.nan
            a += st[0]; b += st[1]
            if np.max(np.abs(st)) < 1e-10:
                break
    if not (np.isfinite(a) and np.isfinite(b)) or abs(b) > 50 or abs(a) > 50:
        return np.nan, np.nan      # separated / non-converged sample
    return a, b


def metrics(y, p):
    y = np.asarray(y, int); p = np.asarray(p, float)
    r = {"n": len(y), "events": int(y.sum())}
    for lab, t, alpha in (("Watch", WATCH, WATCH), ("Likely", LIKELY, LIKELY)):
        h, m, f, c = contingency(y, (p >= t).astype(int))
        r[f"POD@{lab}"] = h / (h + m) if h + m else np.nan
        r[f"FAR@{lab}"] = f / (h + f) if h + f else np.nan
        r[f"CSI@{lab}"] = h / (h + m + f) if h + m + f else np.nan
        r[f"REV@{lab}"] = rev(h, m, f, c, alpha)
        r[f"hits@{lab}"], r[f"misses@{lab}"], r[f"fa@{lab}"] = h, m, f
    r["Brier"] = float(np.mean((p - y) ** 2))
    r["AUC"] = roc_auc_score(y, p) if 0 < y.sum() < len(y) else np.nan
    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    if 0 < y.sum() < len(y):
        r["cal_intercept"] = _newton_logit(lp, y, offset=True)[0]
        r["cal_slope"] = _newton_logit(lp, y)[1]
    else:
        r["cal_intercept"] = r["cal_slope"] = np.nan
    return r


BOOT_KEYS = ["POD@Watch", "FAR@Watch", "CSI@Watch", "REV@Watch", "POD@Likely", "FAR@Likely", "CSI@Likely",
             "REV@Likely", "Brier", "cal_slope", "cal_intercept"]


def fast_metrics(y, p):
    """metrics() without AUC (faster inside the bootstrap)."""
    r = {}
    for lab, t in (("Watch", WATCH), ("Likely", LIKELY)):
        yh = p >= t
        h = int(np.sum(yh & (y == 1))); m = int(np.sum(~yh & (y == 1))); f = int(np.sum(yh & (y == 0)))
        c = len(y) - h - m - f
        r[f"POD@{lab}"] = h / (h + m) if h + m else np.nan
        r[f"FAR@{lab}"] = f / (h + f) if h + f else np.nan
        r[f"CSI@{lab}"] = h / (h + m + f) if h + m + f else np.nan
        r[f"REV@{lab}"] = rev(h, m, f, c, t)
    r["Brier"] = float(np.mean((p - y) ** 2))
    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    if 0 < y.sum() < len(y):
        r["cal_intercept"] = _newton_logit(lp, y, offset=True, iters=25)[0]
        r["cal_slope"] = _newton_logit(lp, y, iters=25)[1]
    else:
        r["cal_intercept"] = r["cal_slope"] = np.nan
    return r


def date_groups(dates):
    ud = np.array(sorted(set(dates)))
    pos = {u: i for i, u in enumerate(ud)}
    members = [[] for _ in ud]
    for i, d in enumerate(dates):
        members[pos[d]].append(i)
    return ud, [np.array(m) for m in members]


def iid_date_samples(dates, nboot, rng):
    ud, mem = date_groups(dates)
    for _ in range(nboot):
        pick = rng.integers(0, len(ud), len(ud))
        yield np.concatenate([mem[k] for k in pick])


def stationary_samples(dates, nboot, rng, mean_block=5.0):
    """Politis-Romano stationary bootstrap over the time-ordered list of unique dates (circular), geometric block
    lengths with mean `mean_block` days; all airports on a date move together."""
    ud, mem = date_groups(dates)
    n = len(ud); q = 1.0 / mean_block
    for _ in range(nboot):
        out = []; k = rng.integers(0, n)
        for _ in range(n):
            out.append(k)
            k = rng.integers(0, n) if rng.random() < q else (k + 1) % n
        yield np.concatenate([mem[j] for j in out])


def paired_ci(y, p_ref, p_new, dates, nboot, rng, kind="block"):
    gen = stationary_samples(dates, nboot, rng) if kind == "block" else iid_date_samples(dates, nboot, rng)
    deltas = {k: [] for k in BOOT_KEYS}
    for s in gen:
        a = fast_metrics(y[s], p_ref[s]); b = fast_metrics(y[s], p_new[s])
        for k in BOOT_KEYS:
            deltas[k].append(b[k] - a[k])
    return {k: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))) for k, v in deltas.items()}


def abs_ci(y, p, dates, nboot, rng, kind="block"):
    gen = stationary_samples(dates, nboot, rng) if kind == "block" else iid_date_samples(dates, nboot, rng)
    vals = {k: [] for k in BOOT_KEYS}
    for s in gen:
        m = fast_metrics(y[s], p[s])
        for k in BOOT_KEYS:
            vals[k].append(m[k])
    return {k: (float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))) for k, v in vals.items()}


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    ph = k / n; den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den; hw = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (c - hw, c + hw)
