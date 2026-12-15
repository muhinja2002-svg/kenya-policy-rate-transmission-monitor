"""Runs the policy-rate transmission analysis on a monthly panel. Refuses to estimate if the estimation window is shorter than 36 complete months.
Association in the data, not proof of cause."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import transmission as T

here = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--panel", default=str(here / "data-sample/panel_2022_2026.csv"))
ap.add_argument("--decisions", default=str(here / "data-sample/cbr_decisions.csv"))
ap.add_argument("--out", default=str(here / "outputs"))
ap.add_argument("--tag", default="", help="output prefix, e.g. SYNTHETIC_")
ap.add_argument("--est-start", default="2023-01-01")
ap.add_argument("--est-end", default="2026-09-01")
a = ap.parse_args()

out = Path(a.out); out.mkdir(exist_ok=True, parents=True)
panel = pd.read_csv(a.panel); dec = pd.read_csv(a.decisions)
T.validate_panel(panel)
req = ("cbr", "lending", "inflation", "credit_growth")
cov = T.coverage_report(panel, required=req, start=a.est_start, end=a.est_end)
(out / f"{a.tag}coverage_report.json").write_text(json.dumps(cov, indent=2))
print(json.dumps(cov, indent=2))
if not cov["meets_threshold"]:
    print("\nACCEPTANCE NOT MET: fewer than 36 consecutive complete months in the estimation window. No regression was run.")
    raise SystemExit(2)

EST = dict(est_start=a.est_start, est_end=a.est_end)
panel["fx_pct"] = panel["kes_usd"].pct_change() * 100
label = "SYNTHETIC - " if a.tag.startswith("SYNTHETIC") else ""
R, txt = {}, []


def block(title, body):
    txt.append("=" * 100 + f"\n{title}\n" + "=" * 100 + f"\n{body}\n")


# 1. main specification
main = T.fit_distributed_lag(panel, "lending", "cbr", 6, 3, **EST)
win = panel[(pd.to_datetime(panel.month) >= a.est_start) & (pd.to_datetime(panel.month) <= a.est_end)]
diag = T.diagnostics(main, win)
block("MAIN: d(lending) on d(CBR), lags 0-6", T.format_report(main, diag, tag=label))
R["main"] = {"cum": main["cumulative"], "ci": main["cumulative_ci95"], "p": main["cumulative_p"], "mean_lag": main["mean_lag_months"],
             "n": main["n_obs"], "flags": diag["flags"], "dw": diag["durbin_watson"], "bg_p": diag["breusch_godfrey_lm_p"],
             "bp_p": diag["breusch_pagan_lm_p"], "jb_p": diag["jarque_bera_p"], "max_vif": diag["max_vif"]}
R["main"]["lag_coefs"] = {k: float(main["hac"].params[k]) for k in main["names"]}

# 2. robustness
rob = {}
for k in (3, 9):
    f = T.fit_distributed_lag(panel, "lending", "cbr", k, 3, **EST)
    rob[f"lags_{k}"] = {"cum": f["cumulative"], "ci": f["cumulative_ci95"], "mean_lag": f["mean_lag_months"], "n": f["n_obs"]}
f = T.fit_distributed_lag(panel, "lending", "cbr", 6, 3, controls=[("fx_pct", 3)], **EST)
rob["with_kes_usd_controls"] = {"cum": f["cumulative"], "ci": f["cumulative_ci95"], "mean_lag": f["mean_lag_months"], "n": f["n_obs"]}
block("ROBUSTNESS: + KES/USD monthly % change, lags 0-3", T.format_report(f, T.diagnostics(f, win)))
f = T.fit_distributed_lag(panel, "lending", "cbr", 6, 3, est_start=a.est_start, est_end="2026-02-01")
rob["pre_RBCP_to_Feb2026"] = {"cum": f["cumulative"], "ci": f["cumulative_ci95"], "mean_lag": f["mean_lag_months"], "n": f["n_obs"]}
fa = T.fit_distributed_lag(panel, "lending", "cbr", 6, 3, asym=True, **EST)
block("ROBUSTNESS: increases and decreases separately", T.format_report(fa, T.diagnostics(fa, win)))
rob["asymmetry"] = {"increases": fa["pos"], "decreases": fa["neg"], "diff": fa["diff_pos_minus_neg"], "n": fa["n_obs"]}
ecm = T.ecm_long_run(panel, "lending", "cbr", 3, 3, **EST)
rob["ecm"] = {k: v for k, v in ecm.items() if k != "result"}
block("ROBUSTNESS: error-correction form (indicative)", str(ecm["result"].summary()) + f"\nlong-run pass-through {ecm['long_run_pass_through']:.3f} (95% CI {ecm['long_run_ci95'][0]:.3f} to {ecm['long_run_ci95'][1]:.3f}); speed of adjustment {ecm['speed_of_adjustment']:.3f}")
R["robustness"] = rob

# 3. outcomes: credit growth and inflation (distributed lag, lags 0-6) and local projections
outc = {}
for y in ("credit_growth", "inflation"):
    f = T.fit_distributed_lag(panel, y, "cbr", 6, 3, **EST)
    d = T.diagnostics(f, win, y=y)
    block(f"OUTCOME: d({y}) on d(CBR), lags 0-6", T.format_report(f, d, y=y))
    outc[y] = {"cum": f["cumulative"], "ci": f["cumulative_ci95"], "p": f["cumulative_p"], "mean_lag": f["mean_lag_months"], "n": f["n_obs"], "flags": d["flags"]}
R["outcomes_dl"] = outc
lp, lpc, lpf = {}, {}, {}
for y in ("lending", "credit_growth", "credit_growth_expanded", "inflation"):
    if y not in panel or panel[y].notna().sum() < 30:
        continue
    t = T.local_projection(panel, y, "cbr", range(0, 13), **EST)
    t.to_csv(out / f"{a.tag}local_projection_{y}.csv", index=False)
    lp[y] = {int(r.h): {"beta": r.beta, "ci": (r.ci_lo, r.ci_hi), "p": r.p, "n": int(r.n)} for r in t.itertuples() if r.h in (0, 3, 6, 9, 12)}
    tc = T.local_projection(panel, y, "cbr", range(0, 13), path_control=True, **EST)
    tc.to_csv(out / f"{a.tag}local_projection_{y}_pathcontrolled.csv", index=False)
    lpc[y] = {int(r.h): {"beta": r.beta, "ci": (r.ci_lo, r.ci_hi), "p": r.p, "n": int(r.n)} for r in tc.itertuples() if r.h in (0, 3, 6, 9, 12)}
    block(f"LOCAL PROJECTION, later CBR path held fixed: {y}", tc.round(3).to_string(index=False))
    tf = T.local_projection(panel, y, "cbr", range(0, 13), path_control=True, window_pct_controls=("kes_usd",), **EST)
    tf.to_csv(out / f"{a.tag}local_projection_{y}_pathcontrolled_fx.csv", index=False)
    lpf[y] = {int(r.h): {"beta": r.beta, "ci": (r.ci_lo, r.ci_hi), "p": r.p, "n": int(r.n)} for r in tf.itertuples() if r.h in (0, 3, 6, 9, 12)}
    block(f"LOCAL PROJECTION, later CBR path held fixed and KES/USD change controlled: {y}", tf.round(3).to_string(index=False))
    block(f"LOCAL PROJECTION: change in {y} from t-1 to t+h on CBR change in month t", t.round(3).to_string(index=False))
R["local_projection"] = lp
R["local_projection_path_controlled"] = lpc
R["local_projection_pc_fx"] = lpf

# 4. event view and rolling slope
d23 = dec[pd.to_datetime(dec["meeting_date"]) >= "2023-01-01"]
for y in ("lending", "credit_growth", "inflation"):
    ev, summ = T.event_view(d23, panel, series=y)
    ev.to_csv(out / f"{a.tag}event_view_{y}.csv", index=False)
    summ.to_csv(out / f"{a.tag}event_view_summary_{y}.csv")
T.rolling_slope(panel).to_csv(out / f"{a.tag}rolling_slope.csv")

(out / f"{a.tag}regression_diagnostics.txt").write_text("\n".join(txt))
(out / f"{a.tag}results_summary.json").write_text(json.dumps(R, indent=2, default=float))
m = R["main"]
print(f"\nMAIN cumulative pass-through {m['cum']:.3f} (95% CI {m['ci'][0]:.3f} to {m['ci'][1]:.3f}), mean lag {m['mean_lag']:.2f} months, n = {m['n']}")
print("flags:", m["flags"] or "none")
