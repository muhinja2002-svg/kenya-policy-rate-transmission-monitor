"""Draws the charts. Real charts use the real panel and results files; the SYNTHETIC chart validates the estimator."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import transmission as T

here = Path(__file__).resolve().parents[1]
out = here / "outputs"
dec = pd.read_csv(here / "data-sample/cbr_decisions.csv")
panel = pd.read_csv(here / "data-sample/panel_2022_2026.csv", parse_dates=["month"])
R = json.load(open(out / "results_summary.json"))
SRC = "Source: CBK (MPC releases, weighted average rates, Inflation Rates page, Depository Corporation Survey, exchange rate statistics); KNBS CPI. Extracted 8 Dec 2026."
BLUE, ORANGE, GREEN, RED, GREY = "#1f4e79", "#b9770e", "#1e8449", "#b03a2e", "#777777"


SRC_EST = ("Source: author's estimates on CBK and KNBS monthly series (CBK weighted average rates, Inflation Rates, Depository Corporation Survey, "
           "Exchange Rate Statistics, MPC press releases), extracted 8 Dec 2026. Association, not proof of cause.")


def foot(fig, text=SRC):
    fig.text(0.01, 0.01, text, fontsize=6.5, color="#555")


def lab(ax, x, y, text, color, dy=5, ha="center", fs=6.8, dx=0, rot=0):
    """Value label next to a mark; dy > 0 puts it above the point, dy < 0 below. Values come straight from the plotted arrays."""
    ax.annotate(text, (x, y), textcoords="offset points", xytext=(dx, dy), ha=ha, va="bottom" if dy > 0 else "top", fontsize=fs, color=color, rotation=rot)


def axis_note(ax, text):
    ax.text(0.995, 0.02, text, transform=ax.transAxes, ha="right", va="bottom", fontsize=7, style="italic", color="#444")


# 1. CBR path with decisions
fig, ax = plt.subplots(figsize=(9, 4.6))
cbr = T.step_fill_cbr(dec, "2022-01-01", "2026-11-01")
ax.step(cbr.index, cbr.values, where="post", color=BLUE, lw=2)
for _, r in dec[(dec.change_bp != 0) & (pd.to_datetime(dec.meeting_date) >= "2022-01-01")].iterrows():
    ax.annotate(f"{int(r.change_bp):+d}", (pd.to_datetime(r.meeting_date), r.cbr_after_pct), textcoords="offset points",
                xytext=(0, 7 if r.change_bp > 0 else -13), ha="center", fontsize=7, color=RED if r.change_bp > 0 else GREEN)
run_start = 0
for i in range(1, len(cbr) + 1):
    if i == len(cbr) or cbr.values[i] != cbr.values[run_start]:
        mid = cbr.index[run_start] + (cbr.index[i - 1] - cbr.index[run_start]) / 2
        rising = run_start > 0 and cbr.values[run_start] > cbr.values[run_start - 1]
        # rising runs: label under the flat line (the decision label sits above); other runs: label above it (decision label below)
        lab(ax, mid, cbr.values[run_start], f"{cbr.values[run_start]:.2f}%", BLUE, dy=-4 if rising else 4, fs=6.8, rot=90 if i - run_start <= 3 else 0)
        run_start = i
ax.set_title("Kenya Central Bank Rate (CBR), month-end, Jan 2022 - Nov 2026\nLabels: CBR level (blue, %) and MPC decision in basis points (red up, green down)")
ax.set_xlabel("Month"); ax.set_ylabel("CBR (percent per year)"); ax.set_ylim(6.5, 14); ax.grid(alpha=.3)
axis_note(ax, "Vertical axis starts at 6.5%, not at zero")
foot(fig, "Source: Central Bank of Kenya, MPC press releases and reports (decision dates and rates). Read 5-8 Dec 2026.")
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out / "cbr-path-2022-2026.png", dpi=160); plt.close(fig)

# 2. CBR vs lending rate
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.step(panel.month, panel.cbr, where="post", color=BLUE, lw=2, label="CBR (month-end)")
ax.plot(panel.month, panel.lending, color=ORANGE, lw=2, label="Commercial banks weighted average lending rate")
pk = panel.loc[panel.lending.idxmax()]
ax.annotate(f"Lending-rate peak {pk.lending:.2f}%\n{pk.month:%b %Y}", (pk.month, pk.lending), xytext=(-110, 10), textcoords="offset points",
            fontsize=8, arrowprops=dict(arrowstyle="-", color=GREY))
first, last = panel.iloc[0], panel.iloc[-1]; cpk = panel.loc[panel.cbr.idxmax()]
lab(ax, first.month, first.cbr, f"{first.cbr:.2f}%", BLUE, dy=-5, dx=8); lab(ax, first.month, first.lending, f"{first.lending:.2f}%", ORANGE, dy=5, dx=8)
lab(ax, cpk.month, cpk.cbr, f"CBR peak {cpk.cbr:.2f}%", BLUE, dy=6, dx=0)
lab(ax, last.month, last.cbr, f"{last.cbr:.2f}%", BLUE, dy=-5, dx=-8); lab(ax, last.month, last.lending, f"{last.lending:.2f}%", ORANGE, dy=5, dx=-8)
ax.set_ylim(6, 20); ax.grid(alpha=.3); ax.legend(loc="upper left", fontsize=8); axis_note(ax, "Vertical axis starts at 6%, not at zero")
ax.set_title("CBR and bank lending rate, Jan 2022 - Oct 2026")
ax.set_xlabel("Month"); ax.set_ylabel("Percent per year"); foot(fig)
fig.autofmt_xdate(); fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out / "cbr-vs-lending-2022-2026.png", dpi=160); plt.close(fig)

# 3. Real rates and inflation
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.plot(panel.month, T.real_rate_exact(panel.cbr, panel.inflation), color=BLUE, lw=2, label="Real CBR (exact)")
ax.plot(panel.month, T.real_rate_exact(panel.lending, panel.inflation), color=ORANGE, lw=2, label="Real lending rate (exact)")
ax.plot(panel.month, panel.inflation, color=GREY, lw=1.2, ls="--", label="12-month inflation")
ax.axhline(0, color="black", lw=.8); ax.axhspan(2.5, 7.5, color=GREY, alpha=.08, label="Inflation target band 5% +/- 2.5 pp")
ax.set_title("Real policy rate and real lending rate, Jan 2022 - Oct 2026\nReal rate = nominal rate vs 12-month inflation (ex post)")
rc = T.real_rate_exact(panel.cbr, panel.inflation); rl = T.real_rate_exact(panel.lending, panel.inflation)
ipk = panel.loc[panel.inflation.idxmax()]; lpk_i = rl.idxmax(); cpk_i = rc.idxmax(); nov = panel.index[panel.month == "2025-11-01"][0]
lab(ax, panel.month[lpk_i], rl[lpk_i], f"{rl[lpk_i]:.2f}", ORANGE, dy=5); lab(ax, panel.month[cpk_i], rc[cpk_i], f"{rc[cpk_i]:.2f}", BLUE, dy=5)
for s_, c_, dy_ in ((rl, ORANGE, 24), (rc, BLUE, -26)):
    ax.annotate(f"Nov 2025: {s_[nov]:.2f}", (panel.month[nov], s_[nov]), textcoords="offset points", xytext=(0, dy_), ha="center", va="bottom" if dy_ > 0 else "top",
                fontsize=6.8, color=c_, arrowprops=dict(arrowstyle="-", color=c_, lw=.7))
lab(ax, ipk.month, ipk.inflation, f"{ipk.inflation:.2f}", GREY, dy=5)
for v_, c_, dy_ in ((panel.inflation.iloc[-1], GREY, 5), (rl.iloc[-1], ORANGE, -6), (rc.iloc[-1], BLUE, -4)):
    ax.annotate(f"{v_:.2f}", (panel.month.iloc[-1], v_), textcoords="offset points", xytext=(7, dy_), ha="left", va="center", fontsize=6.8, color=c_)
ax.set_xlim(panel.month.iloc[0] - pd.Timedelta(days=25), panel.month.iloc[-1] + pd.Timedelta(days=150)); ax.set_ylim(-1.8, 16.2)
ax.set_xlabel("Month"); ax.set_ylabel("Percent / percentage points"); ax.grid(alpha=.3); ax.legend(fontsize=7.5, loc="upper left", ncol=2); foot(fig)
fig.autofmt_xdate(); fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out / "real-rates-2022-2026.png", dpi=160); plt.close(fig)

# 4. REAL lag weights of the main model
m = R["main"]
ks = list(range(7)); b = [m["lag_coefs"][f"d_cbr_L{k}"] for k in ks]
fig, ax = plt.subplots(figsize=(7.5, 4.2))
ax.bar(ks, b, color=BLUE)
for k, v in zip(ks, b): lab(ax, k, v, f"{v:.2f}", BLUE, dy=3, fs=8)
ax.set_ylim(0, max(b) * 1.12)
ax.set_title(f"Lending-rate change associated with a 1 pp CBR change, by month of lag (Jan 2023 - Sep 2026, n = {m['n']})\n"
             f"Cumulative {m['cum']:.2f} pp (95% CI {m['ci'][0]:.2f} to {m['ci'][1]:.2f}); mean lag {m['mean_lag']:.1f} months", fontsize=9)
ax.set_xlabel("Months after the CBR change"); ax.set_ylabel("Coefficient (pp of lending rate per 1 pp of CBR)"); ax.grid(alpha=.3, axis="y")
foot(fig, "Source: author's estimates on CBK and KNBS series (weighted average rates, Inflation Rates, MPC releases), extracted 8 Dec 2026. Association, not proof of cause.")
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out / "lending-lag-weights-2023-2026.png", dpi=160); plt.close(fig)

# 5. Local projections (later CBR path held fixed)
fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
for ax, (y, lab_) in zip(axes, (("lending", "Lending rate (pp)"), ("credit_growth", "Private-credit growth (pp)"), ("inflation", "12-month inflation (pp)"))):
    t = pd.read_csv(out / f"local_projection_{y}_pathcontrolled.csv"); tf = pd.read_csv(out / f"local_projection_{y}_pathcontrolled_fx.csv")
    ax.fill_between(t.h, t.ci_lo, t.ci_hi, color=BLUE, alpha=.18); ax.plot(t.h, t.beta, color=BLUE, lw=2, label="Later CBR path held fixed")
    ax.plot(tf.h, tf.beta, color=ORANGE, lw=1.8, ls="--", label="+ KES/USD change controlled")
    for h in (3, 6, 12):
        bb, bf = float(t.loc[t.h == h, "beta"].iloc[0]), float(tf.loc[tf.h == h, "beta"].iloc[0])
        nudge = 9 if (y == "lending" and h == 6) else 0   # keeps the blue label clear of the line that falls into this point
        lab(ax, h, bb, f"{bb:.2f}", BLUE, dy=8 if bb >= bf else -8, fs=6.5, dx=nudge); lab(ax, h, bf, f"{bf:.2f}", ORANGE, dy=-8 if bb >= bf else 8, fs=6.5)
    ax.axhline(0, color="black", lw=.8); ax.set_title(lab_, fontsize=9); ax.set_xlabel("Months after the CBR change"); ax.set_xticks(range(0, 13, 2)); ax.grid(alpha=.3)
axes[0].set_ylabel("Change vs month before (per 1 pp CBR)"); axes[0].legend(fontsize=6.5, loc="upper left")
fig.suptitle("Association between a CBR change and later movement, Jan 2023 - Sep 2026 (shaded: 95% band, first line)", fontsize=9)
foot(fig, SRC_EST)
fig.tight_layout(rect=(0, 0.04, 1, 0.94)); fig.savefig(out / "local-projections-2023-2026.png", dpi=160); plt.close(fig)

if (here / "data-sample/SYNTHETIC_panel.csv").exists():
    # 6. SYNTHETIC estimator check
    syn = pd.read_csv(here / "data-sample/SYNTHETIC_panel.csv")
    f = T.fit_distributed_lag(syn, n_lags=6)
    b2, se = f["hac"].params[f["names"]].values, f["hac"].bse[f["names"]].values
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.bar([k - 0.18 for k in range(7)], T.TRUE_BETAS, width=0.36, color="#999", label="True weight (known process)")
    ax.bar([k + 0.18 for k in range(7)], b2, width=0.36, yerr=1.96 * se, color=BLUE, capsize=3, label="Estimate, 95% band")
    ax.set_title("SYNTHETIC DATA - estimator check, not Kenyan results\nLag weights of lending-rate response to a CBR change")
    ax.set_xlabel("Lag (months after the policy-rate change)"); ax.set_ylabel("Coefficient (pp per 1 pp)"); ax.legend(fontsize=8); ax.grid(alpha=.3)
    foot(fig, "Source: SYNTHETIC panel generated by code/transmission.py (seed 7); one draw.")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out / "SYNTHETIC_lag_weights_check.png", dpi=160); plt.close(fig)

print("charts written")
