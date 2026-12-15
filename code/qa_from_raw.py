"""NEEDS RAW FILES. This check reads the raw CBK downloads, which are NOT included in this repository (see "Raw files" in README.md).
Expected layout, relative to the repository folder:
  raw/cbk-exports/cbk_weighted_avg_rates_*.csv                       CBK commercial banks weighted average rates, CSV exports
  raw/cbk-fx/102769479_Monthly-Exchange-rate-period-average.csv      CBK exchange rates, monthly period average, CSV
  raw/cbk-credit/1255205438_Depository-Corporation-Survey-CSV.csv    CBK Depository Corporation Survey, CSV
Without them the script stops with a message and exit code 2.

Second-method check of every pass-through figure on the project page.
Reads the RAW files directly (csv module; no pandas, no panel file, no statsmodels): CBK weighted-average-rates exports,
CBK exchange-rate export, and the CBR decision table (a transcription of the MPC releases, so it is not a raw download).
OLS by numpy; Newey-West covariance written by hand (Bartlett weights, 3 lags, n/(n-k) correction, t critical values).
Compares with outputs/results_summary.json (statsmodels). Prints PASS or FAIL."""
import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

here = Path(__file__).resolve().parents[1]
_NEEDED = [("raw/cbk-exports", "cbk_weighted_avg_rates_*.csv"), ("raw/cbk-fx", "102769479_Monthly-Exchange-rate-period-average.csv"), ("raw/cbk-credit", "1255205438_Depository-Corporation-Survey-CSV.csv")]
if not all(list((here / d).glob(g)) for d, g in _NEEDED):
    print("NEEDS RAW FILES: this check reads the raw CBK downloads, which are not in this repository. See 'Raw files' in README.md.", file=sys.stderr)
    sys.exit(2)
S = here / "data-sample"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
months = [(y, m) for y in range(2022, 2027) for m in range(1, 13)][:58]  # Jan 2022 - Oct 2026
pos = {ym: i for i, ym in enumerate(months)}

lend = {}
for f in glob.glob(str(here / "raw/cbk-exports/cbk_weighted_avg_rates_*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        lend[(int(r["Year"]), MONTHS.index(r["Month"].strip()) + 1)] = float(r["Lending"])
LEND = np.array([lend[ym] for ym in months])

dec = sorted((r["meeting_date"], float(r["cbr_after_pct"])) for r in csv.DictReader(open(S / "cbr_decisions.csv")))
CBR = np.array([[v for d, v in dec if d <= f"{y}-{m:02d}-31"][-1] for y, m in months])

rows = list(csv.reader(open(here / "raw/cbk-fx/102769479_Monthly-Exchange-rate-period-average.csv", encoding="utf-8-sig")))
hdr = rows[1]; ci_usd = hdr.index("United States dollar")
fx = {(int(r[0]), int(r[1])): float(r[ci_usd]) for r in rows[2:] if r and r[0].isdigit() and r[ci_usd]}
FX = np.array([fx[ym] for ym in months])
FXP = np.concatenate([[np.nan], (FX[1:] / FX[:-1] - 1) * 100])

d = lambda a: np.concatenate([[np.nan], np.diff(a)])
shift = lambda a, k: np.concatenate([np.full(k, np.nan), a[:len(a) - k]]) if k else a.copy()
dy, dx = d(LEND), d(CBR)


def ols_hac(y, X, names, start, end, maxlags=3):
    idx = np.array([start <= ym <= end for ym in months])
    ok = idx & ~np.isnan(y) & ~np.isnan(X).any(axis=1)
    y, X = y[ok], X[ok]
    n, k = X.shape
    XtXi = np.linalg.inv(X.T @ X)
    b = XtXi @ X.T @ y
    u = y - X @ b
    Sg = (X * u[:, None]).T @ (X * u[:, None])
    for lag in range(1, maxlags + 1):
        G = (X[lag:] * u[lag:, None]).T @ (X[:-lag] * u[:-lag, None])
        Sg += (1 - lag / (maxlags + 1)) * (G + G.T)
    V = XtXi @ Sg @ XtXi * n / (n - k)
    return dict(b=b, V=V, n=n, k=k, names=names)


def summ(fit, sel):
    c = np.array([1.0 if nm in sel else 0.0 for nm in fit["names"]])
    est, se = float(c @ fit["b"]), float(np.sqrt(c @ fit["V"] @ c))
    t = stats.t.ppf(0.975, fit["n"] - fit["k"])
    return est, (est - t * se, est + t * se), se


def dl(n_lags, start="2023-01", end="2026-09", extra=None, asym=False):
    s, e = tuple(map(int, start.split("-"))), tuple(map(int, end.split("-")))
    cols, names = [np.ones(len(months))], ["const"]
    if asym:
        for tag, part in (("pos", np.clip(dx, 0, None)), ("neg", np.clip(dx, None, 0))):
            for k in range(n_lags + 1):
                cols.append(shift(part, k)); names.append(f"{tag}{k}")
    else:
        for k in range(n_lags + 1):
            cols.append(shift(dx, k)); names.append(f"L{k}")
    if extra is not None:
        for k in range(extra + 1):
            cols.append(shift(FXP, k)); names.append(f"fx{k}")
    return ols_hac(dy, np.column_stack(cols), names, s, e)


def mean_lag(fit, prefix, n_lags):
    b = np.array([fit["b"][fit["names"].index(f"{prefix}{k}")] for k in range(n_lags + 1)])
    return float((np.arange(n_lags + 1) * b).sum() / b.sum())


R = json.load(open(here / "outputs/results_summary.json"))
rob = R["robustness"]
checks, bad = [], 0


def cmp(label, mine, theirs, tol=1e-6):
    global bad
    ok = abs(mine - theirs) <= tol
    bad += (not ok)
    checks.append(ok)
    print(f"{'OK  ' if ok else 'DIFF'} {label}: second method {mine:.6f} vs statsmodels {theirs:.6f}")


specs = {"main": (dl(6), "L", 6, R["main"]), "lags_3": (dl(3), "L", 3, rob["lags_3"]), "lags_9": (dl(9), "L", 9, rob["lags_9"]),
         "with_kes_usd_controls": (dl(6, extra=3), "L", 6, rob["with_kes_usd_controls"]),
         "pre_RBCP_to_Feb2026": (dl(6, end="2026-02"), "L", 6, rob["pre_RBCP_to_Feb2026"])}
for name, (fit, pre, nl, ref) in specs.items():
    est, ci, _ = summ(fit, {f"{pre}{k}" for k in range(nl + 1)})
    cmp(f"{name} cumulative", est, ref["cum"]); cmp(f"{name} CI low", ci[0], ref["ci"][0]); cmp(f"{name} CI high", ci[1], ref["ci"][1])
    cmp(f"{name} mean lag", mean_lag(fit, pre, nl), ref["mean_lag"])
    assert fit["n"] == ref["n"], (name, fit["n"], ref["n"])
    print(f"     n = {fit['n']}")

fa = dl(6, asym=True)
inc, dcr = {f"pos{k}" for k in range(7)}, {f"neg{k}" for k in range(7)}
for label, sel, ref in (("hikes", inc, rob["asymmetry"]["increases"]), ("cuts", dcr, rob["asymmetry"]["decreases"])):
    est, ci, _ = summ(fa, sel)
    cmp(f"{label} cumulative", est, ref["effect"]); cmp(f"{label} CI low", ci[0], ref["ci95"][0]); cmp(f"{label} CI high", ci[1], ref["ci95"][1])
c = np.array([1.0 if nm in inc else (-1.0 if nm in dcr else 0.0) for nm in fa["names"]])
diff, se = float(c @ fa["b"]), float(np.sqrt(c @ fa["V"] @ c))
p = float(2 * stats.t.sf(abs(diff / se), fa["n"] - fa["k"]))
cmp("hike-minus-cut difference", diff, rob["asymmetry"]["diff"]["effect"]); cmp("difference p-value", p, rob["asymmetry"]["diff"]["p"], 1e-6)

# error-correction long run: d(y)_t = c + a*y_{t-1} + b*x_{t-1} + sum_{k=0..3} g_k d(x)_{t-k}
cols = [np.ones(len(months)), shift(LEND, 1), shift(CBR, 1)] + [shift(dx, k) for k in range(4)]
fe = ols_hac(dy, np.column_stack(cols), ["const", "a", "b"] + [f"g{k}" for k in range(4)], (2023, 1), (2026, 9))
a_, b_ = fe["b"][1], fe["b"][2]
Vab = fe["V"][1:3, 1:3]
theta = -b_ / a_
g = np.array([b_ / a_ ** 2, -1 / a_])
se_th = float(np.sqrt(g @ Vab @ g))
e = rob["ecm"]
cmp("ECM long run", float(theta), e["long_run_pass_through"]); cmp("ECM long-run CI low", theta - 1.96 * se_th, e["long_run_ci95"][0])
cmp("ECM long-run CI high", theta + 1.96 * se_th, e["long_run_ci95"][1]); cmp("ECM speed of adjustment", float(a_), e["speed_of_adjustment"])

# main-model lag weights (the seven coefficients behind the 0.79 and the 2.6-month mean lag)
for k in range(7):
    cmp(f"main lag weight {k}", float(specs["main"][0]["b"][specs["main"][0]["names"].index(f"L{k}")]), R["main"]["lag_coefs"][f"d_cbr_L{k}"])

# event view for the lending rate: mean change at t+3, t+6, t+12 after each rate-changing decision since Jan 2023
ev = {"cut": {3: [], 6: [], 12: []}, "hike": {3: [], 6: [], 12: []}}
for dte, cb in dec:
    y, m = int(dte[:4]), int(dte[5:7])
    chg = cb - [v for d2, v in dec if d2 < dte][-1] if [v for d2, v in dec if d2 < dte] else 0
    if dte < "2023-01-01" or chg == 0:
        continue
    base = LEND[pos[(y, m)] - 1]
    for h in (3, 6, 12):
        i = pos[(y, m)] + h
        if i < len(months):
            ev["cut" if chg < 0 else "hike"][h].append(LEND[i] - base)
summ_ev = list(csv.reader(open(here / "outputs/event_view_summary_lending.csv")))
cols = summ_ev[0]
for label in ("cut", "hike"):
    row = next(r for r in summ_ev if r[0] == label)
    for h in (3, 6, 12):
        j = cols.index(f"h+{h}")
        cmp(f"event view {label} t+{h} mean", float(np.mean(ev[label][h])), float(row[j]), 1e-9)
        assert len(ev[label][h]) == int(row[j + 1]), (label, h)

# foreign-currency share of private-sector credit, Jan 2022 - Sep 2026, from the raw survey file
raw = list(csv.reader(open(here / "raw/cbk-credit/1255205438_Depository-Corporation-Survey-CSV.csv", encoding="utf-8-sig", errors="replace")))
num = lambda c: float(c.replace(",", ""))
ps = next(r for r in raw if len(r) > 1 and r[1].strip() == "Private Sector*")[3:]
fc = next(r for r in raw if len(r) > 1 and r[1].strip() == "of which resident foreign currency loans")[3:]
i0 = 289  # Jan 2022 is 289 months after Dec 1997 (column 0)
share = [100 * num(fc[i]) / num(ps[i]) for i in range(i0, len(ps)) if ps[i].strip()]
print(f"foreign-currency loan share of private credit, Jan 2022 - Sep 2026 ({len(share)} months): min {min(share):.1f}%, max {max(share):.1f}%, mean {np.mean(share):.1f}%")

print(f"{sum(checks)} of {len(checks)} comparisons agree to 1e-6")
print("RESULT:", "PASS" if bad == 0 else f"FAIL ({bad})")
