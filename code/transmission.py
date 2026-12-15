"""Core functions for the Kenya policy-rate transmission monitor.

Conventions
-----------
* Every rate is in PERCENT (8.75 means 8.75 per cent), never a fraction.
* Panel months are first-of-month dates. The CBR column is the rate IN EFFECT AT
  MONTH END (a decision taken on the 9th changes that month's value).
* Real rate = nominal rate minus year-on-year headline CPI inflation (ex post).
  Both the simple difference and the exact Fisher form are provided.
* Everything here describes association in the data, not causation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson, jarque_bera
from statsmodels.tsa.stattools import adfuller

SERIES = ["cbr", "lending", "inflation", "credit_growth"]


class PanelError(ValueError):
    """Raised when a panel fails a unit, date or continuity check."""


def month_start(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    return pd.Timestamp(year=ts.year, month=ts.month, day=1)


# --------------------------------------------------------------------------- CBR
def step_fill_cbr(decisions: pd.DataFrame, start: str, end: str) -> pd.Series:
    """CBR in effect at each month end between start and end (month-start index)."""
    d = decisions[["meeting_date", "cbr_after_pct"]].copy()
    d["meeting_date"] = pd.to_datetime(d["meeting_date"])
    d = d.sort_values("meeting_date")
    idx = pd.date_range(start, end, freq="MS")
    vals = []
    for m in idx:
        month_end = m + pd.offsets.MonthEnd(0)
        known = d[d["meeting_date"] <= month_end]
        vals.append(float(known["cbr_after_pct"].iloc[-1]) if len(known) else np.nan)
    return pd.Series(vals, index=idx, name="cbr")


# ----------------------------------------------------------------------- real rates
def real_rate_approx(nominal, inflation):
    return nominal - inflation


def real_rate_exact(nominal, inflation):
    return ((1 + nominal / 100.0) / (1 + inflation / 100.0) - 1) * 100.0


# ------------------------------------------------------------------------ checks
def validate_panel(df: pd.DataFrame) -> bool:
    if "month" not in df:
        raise PanelError("panel needs a 'month' column")
    m = pd.to_datetime(df["month"])
    if not (m.dt.day == 1).all():
        raise PanelError("every month must be a first-of-month date")
    if m.duplicated().any():
        raise PanelError("duplicate months")
    if not m.is_monotonic_increasing:
        raise PanelError("months must be sorted ascending")
    if len(pd.date_range(m.min(), m.max(), freq="MS")) != len(m):
        raise PanelError("gaps in the month sequence")
    if "kes_usd" in df and df["kes_usd"].notna().any() and not df["kes_usd"].dropna().between(50, 250).all():
        raise PanelError("kes_usd outside 50..250 KSh per USD")
    for c in SERIES:
        if c not in df:
            continue
        s = pd.to_numeric(df[c], errors="coerce").dropna()
        if not len(s):
            continue
        if c in ("cbr", "lending") and s.max() < 1.0:
            raise PanelError(f"{c} looks like fractions, not percent")
        if s.max() > 60 or s.min() < -30:
            raise PanelError(f"{c} outside the plausible range -30..60 percent")
    return True


def longest_run(mask: pd.Series) -> int:
    best = cur = 0
    for v in mask.astype(bool).tolist():
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def coverage_report(df: pd.DataFrame, required=("cbr", "lending", "inflation"), min_months=36, start=None, end=None) -> dict:
    if start is not None or end is not None:
        df = df.assign(_m=pd.to_datetime(df["month"])).set_index("_m").loc[start:end].reset_index(drop=True)
    complete = df[list(required)].notna().all(axis=1)
    return {
        "months_in_panel": int(len(df)),
        "non_missing_by_series": {c: int(df[c].notna().sum()) for c in SERIES if c in df},
        "complete_months_all_required": int(complete.sum()),
        "longest_consecutive_complete_run": int(longest_run(complete)),
        "required": list(required),
        "min_months": min_months,
        "meets_threshold": bool(longest_run(complete) >= min_months),
    }


# --------------------------------------------------------------- distributed lag
def make_design(df, y="lending", x="cbr", n_lags=6, controls=(), asym=False, est_start=None, est_end=None) -> pd.DataFrame:
    """Design for d(y)_t on d(x)_{t-k}, k = 0..n_lags (optionally split into increases and decreases) plus controls.
    Lags are built from the whole panel; est_start/est_end limit the months of the dependent variable only."""
    cols = [y, x] + [c for c, _ in controls]
    d = df.set_index(pd.to_datetime(df["month"]))[cols].astype(float)
    dd = d[[y, x]].diff()
    parts = {f"d_{y}": dd[y]}
    if asym:
        pos, neg = dd[x].clip(lower=0), dd[x].clip(upper=0)
        for k in range(n_lags + 1):
            parts[f"d_{x}_pos_L{k}"] = pos.shift(k)
        for k in range(n_lags + 1):
            parts[f"d_{x}_neg_L{k}"] = neg.shift(k)
    else:
        for k in range(n_lags + 1):
            parts[f"d_{x}_L{k}"] = dd[x].shift(k)
    for c, nl in controls:
        for k in range(nl + 1):
            parts[f"{c}_L{k}"] = d[c].shift(k)
    D = pd.DataFrame(parts)
    if est_start is not None or est_end is not None:
        D = D.loc[est_start:est_end]
    return D.dropna()


def lagged_design(df, y="lending", x="cbr", n_lags=6) -> pd.DataFrame:  # kept for older callers
    return make_design(df, y, x, n_lags)


def _sum_test(hac, names):
    R = np.array([[1.0 if c in names else 0.0 for c in hac.params.index]])
    tt = hac.t_test(R)
    ci = np.asarray(tt.conf_int()).reshape(-1)
    return {"effect": float(np.asarray(tt.effect).reshape(-1)[0]), "se": float(np.asarray(tt.sd).reshape(-1)[0]),
            "ci95": (float(ci[0]), float(ci[1])), "p": float(np.asarray(tt.pvalue).reshape(-1)[0])}


def _mean_lag(hac, names):
    beta = hac.params[names].values
    return float((np.arange(len(names)) * beta).sum() / beta.sum()) if beta.sum() != 0 else float("nan")


def fit_distributed_lag(df, y="lending", x="cbr", n_lags=6, hac_lags=3, controls=(), asym=False,
                        est_start=None, est_end=None) -> dict:
    """d(y)_t = c + sum_k b_k * d(x)_{t-k} (+ controls) + e_t ; HAC (Newey-West) standard errors with
    small-sample correction and t critical values. The sum of the b_k is the cumulative pass-through."""
    D = make_design(df, y, x, n_lags, controls, asym, est_start, est_end)
    Y, X = D.iloc[:, 0], sm.add_constant(D.iloc[:, 1:])
    ols = sm.OLS(Y, X).fit()
    hac = sm.OLS(Y, X).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags, "use_correction": True}, use_t=True)
    out = {"ols": ols, "hac": hac, "n_obs": int(len(D)), "design": D, "asym": asym}
    if asym:
        pos = [c for c in X.columns if c.startswith(f"d_{x}_pos_")]
        neg = [c for c in X.columns if c.startswith(f"d_{x}_neg_")]
        out["names"] = pos + neg
        out["pos"], out["neg"] = _sum_test(hac, pos), _sum_test(hac, neg)
        out["pos"]["mean_lag"], out["neg"]["mean_lag"] = _mean_lag(hac, pos), _mean_lag(hac, neg)
        R = np.array([[1.0 if c in pos else (-1.0 if c in neg else 0.0) for c in X.columns]])
        tt = hac.t_test(R)
        out["diff_pos_minus_neg"] = {"effect": float(np.asarray(tt.effect).reshape(-1)[0]), "p": float(np.asarray(tt.pvalue).reshape(-1)[0])}
        return out
    names = [c for c in X.columns if c.startswith(f"d_{x}_L")]
    st = _sum_test(hac, names)
    out.update({"names": names, "cumulative": st["effect"], "cumulative_se": st["se"], "cumulative_ci95": st["ci95"],
                "cumulative_p": st["p"], "mean_lag_months": _mean_lag(hac, names)})
    return out


def local_projection(df, y="lending", x="cbr", horizons=range(0, 13), est_start=None, est_end=None, path_control=False, window_pct_controls=()) -> pd.DataFrame:
    """For each horizon h: change in y from month t-1 to t+h on the CBR change in month t (one lag of d(y) as control).
    HAC errors (maxlags = h + 1). Describes association, not cause.
    path_control=False: the response includes later CBR moves that tended to follow (policy moves came in runs).
    path_control=True: holds the CBR change from month t to t+h fixed, so the coefficient isolates the month-t move.
    window_pct_controls: adds the % change of each named series from t-1 to t+h (for example the KES/USD rate)."""
    s = df.set_index(pd.to_datetime(df["month"]))[[y, x] + list(window_pct_controls)].astype(float)
    dx, dy1 = s[x].diff(), s[y].diff().shift(1)
    rows = []
    for h in horizons:
        dep = s[y].shift(-h) - s[y].shift(1)
        D = pd.DataFrame({"dep": dep, "dx": dx, "dy_lag": dy1})
        if path_control and h > 0:
            D["dpath"] = s[x].shift(-h) - s[x]
        for c in window_pct_controls:
            D[f"{c}_pct_chg"] = (s[c].shift(-h) / s[c].shift(1) - 1) * 100
        if est_start is not None or est_end is not None:
            D = D.loc[est_start:est_end]
        D = D.dropna()
        X = sm.add_constant(D.drop(columns="dep"))
        r = sm.OLS(D["dep"], X).fit(cov_type="HAC", cov_kwds={"maxlags": h + 1, "use_correction": True}, use_t=True)
        ci = r.conf_int().loc["dx"]
        rows.append({"h": h, "beta": float(r.params["dx"]), "se": float(r.bse["dx"]), "ci_lo": float(ci[0]),
                     "ci_hi": float(ci[1]), "p": float(r.pvalues["dx"]), "n": int(len(D))})
    return pd.DataFrame(rows)


def ecm_long_run(df, y="lending", x="cbr", short_lags=3, hac_lags=3, est_start=None, est_end=None) -> dict:
    """Error-correction form: d(y)_t = c + a*y_{t-1} + b*x_{t-1} + sum g_k d(x)_{t-k} + e_t.
    Long-run pass-through = -b/a (delta method); speed of adjustment = a. Indicative only: no cointegration test is claimed."""
    s = df.set_index(pd.to_datetime(df["month"]))[[y, x]].astype(float)
    parts = {"dy": s[y].diff(), "y_l1": s[y].shift(1), "x_l1": s[x].shift(1)}
    for k in range(short_lags + 1):
        parts[f"dx_L{k}"] = s[x].diff().shift(k)
    D = pd.DataFrame(parts)
    if est_start is not None or est_end is not None:
        D = D.loc[est_start:est_end]
    D = D.dropna()
    X = sm.add_constant(D.drop(columns="dy"))
    r = sm.OLS(D["dy"], X).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags, "use_correction": True}, use_t=True)
    a, b = float(r.params["y_l1"]), float(r.params["x_l1"])
    V = r.cov_params().loc[["y_l1", "x_l1"], ["y_l1", "x_l1"]].values
    theta = -b / a
    g = np.array([b / a ** 2, -1 / a])
    se = float(np.sqrt(g @ V @ g))
    return {"speed_of_adjustment": a, "long_run_pass_through": theta, "long_run_se": se,
            "long_run_ci95": (theta - 1.96 * se, theta + 1.96 * se), "n_obs": int(len(D)), "result": r}


def diagnostics(fit: dict, df: pd.DataFrame, y="lending", x="cbr") -> dict:
    ols = fit["ols"]
    exog = ols.model.exog
    out = {"n_obs": fit["n_obs"], "residual_df": int(ols.df_resid)}
    out["durbin_watson"] = float(durbin_watson(ols.resid))
    bg = acorr_breusch_godfrey(ols, nlags=4, result_object=False)
    out["breusch_godfrey_lm_p"] = float(bg[1])
    out["breusch_pagan_lm_p"] = float(het_breuschpagan(ols.resid, exog)[1])
    out["jarque_bera_p"] = float(jarque_bera(ols.resid)[1])
    out["max_vif"] = float(max(variance_inflation_factor(exog, i) for i in range(1, exog.shape[1])))
    s = df.set_index(pd.to_datetime(df["month"]))
    for name in (y, x):
        for label, ser in ((name, s[name]), (f"d_{name}", s[name].diff())):
            ser = ser.dropna().astype(float)
            try:
                out[f"adf_p_{label}"] = float(adfuller(ser, regression="c", result_object=False)[1]) if ser.nunique() > 1 else float("nan")
            except Exception:
                out[f"adf_p_{label}"] = float("nan")
    flags = []
    if out["breusch_godfrey_lm_p"] < 0.05:
        flags.append("residual autocorrelation (Breusch-Godfrey p < 0.05): HAC errors used, treat precision with care")
    if out["breusch_pagan_lm_p"] < 0.05:
        flags.append("heteroskedasticity (Breusch-Pagan p < 0.05): HAC errors used")
    if out["jarque_bera_p"] < 0.05:
        flags.append("non-normal residuals (Jarque-Bera p < 0.05): confidence intervals are approximate")
    if out["max_vif"] > 10:
        flags.append("high collinearity between policy-rate lags (VIF > 10): lag-by-lag coefficients are unstable; rely on the cumulative sum")
    out["flags"] = flags
    return out


def format_report(fit: dict, diag: dict, tag: str = "", y="lending", x="cbr") -> str:
    lines = [f"{tag}Distributed-lag regression: d({y}) on d({x}); HAC standard errors; association, not proof of cause.", "",
             str(fit["hac"].summary()), ""]
    if fit.get("asym"):
        for k, lab in (("pos", "increases"), ("neg", "decreases")):
            r = fit[k]
            lines.append(f"Cumulative effect of {lab} in {x}: {r['effect']:.3f} (95% CI {r['ci95'][0]:.3f} to {r['ci95'][1]:.3f}; p = {r['p']:.3f}); mean lag {r['mean_lag']:.2f} months")
        lines.append(f"Increases minus decreases: {fit['diff_pos_minus_neg']['effect']:.3f} (p = {fit['diff_pos_minus_neg']['p']:.3f})")
    else:
        lo, hi = fit["cumulative_ci95"]
        lines += [f"Cumulative pass-through (sum of lag coefficients): {fit['cumulative']:.3f}  (95% CI {lo:.3f} to {hi:.3f}; HAC SE {fit['cumulative_se']:.3f}; p = {fit['cumulative_p']:.3f})",
                  f"Coefficient-weighted mean lag (months): {fit['mean_lag_months']:.2f}"]
    lines += ["", f"Observations: {fit['n_obs']}", "Diagnostics (classical OLS residuals):"]
    for k, v in diag.items():
        if k != "flags":
            lines.append(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")
    lines.append("Flags: " + ("none" if not diag["flags"] else ""))
    lines += [f"  - {f}" for f in diag["flags"]]
    return "\n".join(lines)


# ---------------------------------------------------------------------- rolling
def rolling_slope(df: pd.DataFrame, window=24, min_pairs=18, y="lending", x="cbr") -> pd.Series:
    """Rolling slope of monthly d(y) on monthly d(x); mirrors Excel SLOPE in Calc!L."""
    d = df.set_index(pd.to_datetime(df["month"]))[[y, x]].astype(float).diff()
    out = []
    for i in range(len(d)):
        w = d.iloc[max(0, i - window + 1): i + 1] if i - window + 1 >= 1 else None
        if w is None or len(w) < window:
            out.append(np.nan)
            continue
        w = w.dropna()
        if len(w) < min_pairs or w[x].var(ddof=0) == 0:
            out.append(np.nan)
            continue
        out.append(float(np.polyfit(w[x], w[y], 1)[0]))
    return pd.Series(out, index=d.index, name="roll_slope")


# ------------------------------------------------------------------- event view
def event_view(decisions: pd.DataFrame, df: pd.DataFrame, series="lending", horizons=(0, 1, 3, 6, 12)):
    """Change in `series` at month t0+h versus the month before the decision month."""
    s = df.set_index(pd.to_datetime(df["month"]))[series].astype(float)
    rows = []
    for _, r in decisions.iterrows():
        if r["change_bp"] == 0:
            continue
        t0 = month_start(r["meeting_date"])
        base = s.get(t0 - pd.DateOffset(months=1), np.nan)
        row = {"meeting_date": pd.Timestamp(r["meeting_date"]).date(), "change_bp": int(r["change_bp"]),
               "direction": "cut" if r["change_bp"] < 0 else "hike"}
        for h in horizons:
            v = s.get(t0 + pd.DateOffset(months=h), np.nan)
            row[f"h{h:+d}"] = float(v - base) if pd.notna(v) and pd.notna(base) else np.nan
        rows.append(row)
    ev = pd.DataFrame(rows)
    cols = [c for c in ev.columns if c.startswith("h")]
    summ = ev.groupby("direction")[cols].agg(["mean", "count"]) if len(ev) else pd.DataFrame()
    return ev, summ


# --------------------------------------------------------------------- SYNTHETIC
TRUE_BETAS = (0.05, 0.10, 0.15, 0.15, 0.10, 0.05, 0.0)  # sums to 0.60


def make_synthetic_panel(decisions, seed=7, betas=TRUE_BETAS, sigma=0.08, start="2023-01-01", end="2026-10-01"):
    """SYNTHETIC: lending, inflation, credit generated from a known process.

    The CBR path is the verified decision path (used only for realistic timing of steps).
    """
    rng = np.random.default_rng(seed)
    cbr = step_fill_cbr(decisions, start, end)
    d_cbr = cbr.diff().fillna(0.0).values
    n = len(cbr)
    lend = np.empty(n)
    lend[0] = 14.0
    for t in range(1, n):
        eff = sum(b * d_cbr[t - k] for k, b in enumerate(betas) if t - k >= 0)
        lend[t] = lend[t - 1] + eff + rng.normal(0, sigma)
    infl = np.clip(6.5 + np.cumsum(rng.normal(0, 0.25, n)), 3.0, 11.0)
    credit = 8.0 - 1.0 * (lend - 14.0) + rng.normal(0, 0.5, n)
    kes = 129.0 + np.cumsum(rng.normal(0, 0.4, n))
    return pd.DataFrame({"month": cbr.index.strftime("%Y-%m-%d"), "cbr": cbr.values, "lending": lend,
                         "inflation": infl, "credit_growth": credit, "kes_usd": kes, "synthetic": True})
