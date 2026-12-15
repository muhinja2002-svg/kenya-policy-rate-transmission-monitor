"""Second-method check of the MAIN regression: plain numpy least squares and a hand-written Newey-West covariance
(Bartlett weights, 3 lags, n/(n-k) correction), compared with the statsmodels result in outputs/results_summary.json."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

here = Path(__file__).resolve().parents[1]
P = pd.read_csv(here / "data-sample/panel_2022_2026.csv", parse_dates=["month"]).set_index("month")
dy = P["lending"].diff()
dx = P["cbr"].diff()
X = np.column_stack([np.ones(len(P))] + [dx.shift(k).values for k in range(7)])
y = dy.values
idx = (P.index >= "2023-01-01") & (P.index <= "2026-09-01")
X, y = X[idx], y[idx]
assert not np.isnan(X).any() and not np.isnan(y).any()
n, k = X.shape
XtXi = np.linalg.inv(X.T @ X)
b = XtXi @ X.T @ y
u = y - X @ b
S = (X * u[:, None]).T @ (X * u[:, None])
for lag in range(1, 4):
    w = 1 - lag / (3 + 1)
    G = (X[lag:] * u[lag:, None]).T @ (X[:-lag] * u[:-lag, None])
    S += w * (G + G.T)
V = XtXi @ S @ XtXi * n / (n - k)
c = np.array([0] + [1] * 7)
cum, se = float(c @ b), float(np.sqrt(c @ V @ c))
tcrit = stats.t.ppf(0.975, n - k)
ci = (cum - tcrit * se, cum + tcrit * se)
beta = b[1:]
mean_lag = float((np.arange(7) * beta).sum() / beta.sum())
R = json.load(open(here / "outputs/results_summary.json"))["main"]
print(f"n = {n}, k = {k}")
print(f"numpy/hand-written: cumulative {cum:.6f}, 95% CI ({ci[0]:.6f}, {ci[1]:.6f}), mean lag {mean_lag:.6f}")
print(f"statsmodels       : cumulative {R['cum']:.6f}, 95% CI ({R['ci'][0]:.6f}, {R['ci'][1]:.6f}), mean lag {R['mean_lag']:.6f}")
ok = abs(cum - R["cum"]) < 1e-9 and abs(ci[0] - R["ci"][0]) < 1e-6 and abs(ci[1] - R["ci"][1]) < 1e-6 and abs(mean_lag - R["mean_lag"]) < 1e-9 and n == R["n"]
print("RESULT:", "PASS" if ok else "FAIL")
