"""Tests. Any panel built by make_synthetic_panel is SYNTHETIC and used only to validate code.

Tests marked needs_raw (NEEDS RAW FILES, 8 of 23) need the cleaned source tables that are built from the raw CBK exports by scripts
that are not in this repository. conftest.py skips them, with that reason, when those tables are absent. The other 15 run from
data-sample/cbr_decisions.csv alone."""
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import transmission as T

DATA = Path(__file__).resolve().parents[1] / "data-sample"


@pytest.fixture(scope="module")
def decisions():
    return pd.read_csv(DATA / "cbr_decisions.csv")


# ------------------------------------------------------------------ unit tests
def test_real_rate_hand_computed():
    assert T.real_rate_approx(10.0, 5.0) == pytest.approx(5.0)
    assert T.real_rate_exact(10.0, 5.0) == pytest.approx(4.761904762, abs=1e-8)  # 1.10/1.05-1


def test_percent_not_fraction_guard():
    df = pd.DataFrame({"month": ["2025-01-01", "2025-02-01"], "cbr": [0.1075, 0.1075], "lending": [0.16, 0.16]})
    with pytest.raises(T.PanelError):
        T.validate_panel(df)


def test_date_alignment_rules():
    base = pd.DataFrame({"month": ["2025-01-01", "2025-03-01"], "cbr": [10.0, 10.0]})
    with pytest.raises(T.PanelError):
        T.validate_panel(base)  # gap: February missing
    mid = pd.DataFrame({"month": ["2025-01-15"], "cbr": [10.0]})
    with pytest.raises(T.PanelError):
        T.validate_panel(mid)  # not first-of-month


def test_step_fill_known_months(decisions):
    s = T.step_fill_cbr(decisions, "2022-12-01", "2026-11-01")
    # decision on the 29th takes effect in that month-end value
    assert s["2023-03-01"] == 9.50 and s["2023-02-01"] == 8.75
    # decision on the 9th
    assert s["2025-12-01"] == 9.00 and s["2025-11-01"] == 9.25
    # peak and latest, cross-checked against CBK Key Rates panel (8.75, 07 Oct 2026) and Oct 2024 panel (12.00)
    assert s["2024-03-01"] == 13.00 and s["2024-10-01"] == 12.00 and s["2026-11-01"] == 8.75


def test_decision_table_internally_consistent(decisions):
    d = decisions.sort_values("meeting_date").reset_index(drop=True)
    implied = d["cbr_after_pct"].diff().mul(100).round().fillna(d["change_bp"])
    assert (implied == d["change_bp"]).all()
    assert d.loc[d["change_bp"] < 0, "change_bp"].sum() == -(25 + 75 + 75 + 50 + 75 + 25 + 25 + 25 + 25 + 25)
    assert 13.00 - d["cbr_after_pct"].iloc[-1] == pytest.approx(4.25)


def test_event_view_offsets():
    dec = pd.DataFrame({"meeting_date": ["2025-03-20"], "change_bp": [-50], "cbr_after_pct": [9.0]})
    months = pd.date_range("2025-01-01", periods=8, freq="MS")
    df = pd.DataFrame({"month": months.strftime("%Y-%m-%d"), "lending": [15, 15, 15, 14.6, 14.4, 14.2, 14.0, 13.9]})
    ev, _ = T.event_view(dec, df, horizons=(0, 1, 3))
    # base = Feb 2025 = 15.0 ; t0 = Mar = 15.0 (h0), Apr = 14.6 (h+1), Jun = 14.2 (h+3)
    assert ev.loc[0, "h+0"] == pytest.approx(0.0)
    assert ev.loc[0, "h+1"] == pytest.approx(-0.4)
    assert ev.loc[0, "h+3"] == pytest.approx(-0.8)


def test_coverage_refuses_short_panel():
    df = pd.DataFrame({"month": pd.date_range("2025-01-01", periods=13, freq="MS").strftime("%Y-%m-%d"),
                       "cbr": 9.0, "lending": 14.0, "inflation": 5.0, "credit_growth": 8.0})
    assert T.coverage_report(df)["meets_threshold"] is False


# ------------------------------------------------- ground-truth validation (SYNTHETIC)
def test_exact_recovery_without_noise(decisions):
    df = T.make_synthetic_panel(decisions, seed=1, sigma=0.0)
    fit = T.fit_distributed_lag(df, n_lags=6)
    assert fit["cumulative"] == pytest.approx(0.60, abs=1e-8)
    assert fit["hac"].params["d_cbr_L2"] == pytest.approx(0.15, abs=1e-8)
    assert fit["mean_lag_months"] == pytest.approx(sum(k * b for k, b in enumerate(T.TRUE_BETAS)) / 0.60, abs=1e-8)


def test_monte_carlo_bias_and_coverage(decisions):
    est, cover = [], []
    for seed in range(300):
        df = T.make_synthetic_panel(decisions, seed=seed)
        f = T.fit_distributed_lag(df, n_lags=6)
        est.append(f["cumulative"])
        lo, hi = f["cumulative_ci95"]
        cover.append(lo <= 0.60 <= hi)
    bias = float(np.mean(est) - 0.60)
    cov = float(np.mean(cover))
    Path(__file__).resolve().parents[1].joinpath("outputs", "SYNTHETIC_monte_carlo.txt").write_text(
        "SYNTHETIC validation (data generated from a known process; not Kenyan data)\n"
        f"replications: 300; true cumulative pass-through: 0.60\n"
        f"mean estimate: {np.mean(est):.4f}; bias: {bias:+.4f}; sd of estimates: {np.std(est):.4f}\n"
        f"95% HAC interval coverage of the true value: {cov:.3f}\n")
    assert abs(bias) < 0.03
    assert cov > 0.85


def test_diagnostics_run_and_report(decisions):
    df = T.make_synthetic_panel(decisions, seed=3)
    fit = T.fit_distributed_lag(df)
    diag = T.diagnostics(fit, df)
    for k in ("durbin_watson", "breusch_godfrey_lm_p", "breusch_pagan_lm_p", "jarque_bera_p", "max_vif", "adf_p_d_lending"):
        assert k in diag and not math.isnan(diag[k])
    txt = T.format_report(fit, diag, tag="SYNTHETIC - ")
    assert "Cumulative pass-through" in txt


# ================================================================= real-data and new-method tests
try:
    import build_panel  # noqa: E402  (not in this repository: it builds the panel from cleaned tables made from the raw exports)
except ImportError:
    build_panel = None


@pytest.fixture(scope="module")
def panel():
    return build_panel.build()


def test_cbr_2022_path(decisions):
    s = T.step_fill_cbr(decisions, "2022-01-01", "2022-12-01")
    assert s["2022-04-01"] == 7.00 and s["2022-05-01"] == 7.50 and s["2022-09-01"] == 8.25 and s["2022-11-01"] == 8.75


def test_june_2026_meeting_present(decisions):
    r = decisions[decisions.meeting_date == "2026-06-09"].iloc[0]
    assert r.cbr_after_pct == 8.75 and r.change_bp == 0


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_panel_shape_and_units(panel):
    assert len(panel) == 58 and T.validate_panel(panel)
    assert panel[["cbr", "lending", "inflation", "kes_usd"]].notna().all().all()
    assert panel.credit_growth.notna().sum() == 57 and pd.isna(panel.credit_growth.iloc[-1])  # Oct 2026 credit not published


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_june_2024_inflation_override(panel):
    assert panel.loc[panel.month == "2024-06-01", "inflation"].iloc[0] == pytest.approx(4.64)  # CBK table swaps 6.22 and 4.64
    assert abs(140.23 / 134.01 * 100 - 100 - 4.64) < 0.005  # KNBS June 2024 release index levels


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_credit_growth_matches_mpc_deck_and_not_expanded(panel):
    g = panel.set_index("month")
    assert g.loc["2025-01-01", "credit_growth"] == pytest.approx(-2.9, abs=0.1)   # CBK MPC deck: -2.9
    assert g.loc["2026-09-01", "credit_growth"] == pytest.approx(10.6, abs=0.05)  # CBK MPC deck: 10.6
    assert abs(g.loc["2025-01-01", "credit_growth_expanded"] - (-2.9)) > 2          # Expanded series does not match the deck


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_credit_levels_match_annual_report_figures():
    d = pd.read_csv(DATA / "cbk_private_credit_2021_2026.csv").set_index("month")
    for m, v in (("2024-06-01", 3797.5), ("2025-06-01", 3880.9), ("2026-06-01", 4290.6)):  # KSh bn, CBK Annual Report
        assert round(d.loc[m, "level_ksh_m"] / 1000, 1) == v


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_panel_agrees_with_anchor_points(panel):
    v = pd.read_csv(DATA / "verified_points.csv")
    g = panel.set_index("month")
    for r in v.itertuples():
        assert abs(g.loc[r.month, r.series] - r.value_pct) <= 0.06, (r.series, r.month)


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_fx_known_values(panel):
    g = panel.set_index("month").kes_usd
    assert g["2024-01-01"] == 159.69 and g["2025-10-01"] == 129.24


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_main_sample_is_45_months(panel):
    f = T.fit_distributed_lag(panel, "lending", "cbr", 6, 3, est_start="2023-01-01", est_end="2026-09-01")
    assert f["n_obs"] == 45
    assert T.coverage_report(panel, ("cbr", "lending", "inflation", "credit_growth"), start="2023-01-01", end="2026-09-01")["meets_threshold"]


@pytest.mark.needs_raw  # NEEDS RAW FILES
def test_gate_refuses_short_window(panel):
    assert not T.coverage_report(panel, start="2025-01-01", end="2025-10-01")["meets_threshold"]


def _synthetic_dgp(decisions, step):
    cbr = T.step_fill_cbr(decisions, "2023-01-01", "2026-10-01")
    return cbr, step(cbr)


def test_local_projection_recovers_known_effect(decisions):
    cbr = T.step_fill_cbr(decisions, "2023-01-01", "2026-10-01")
    y = 14.0 + 0.5 * (cbr - cbr.iloc[0])          # y moves 0.5 per 1 pp of CBR, immediately
    df = pd.DataFrame({"month": cbr.index.strftime("%Y-%m-%d"), "cbr": cbr.values, "lending": y.values})
    lp = T.local_projection(df, "lending", "cbr", range(0, 6), path_control=True)
    assert np.allclose(lp.beta, 0.5, atol=1e-8)


def test_asymmetric_model_recovers_known_effects(decisions):
    cbr = T.step_fill_cbr(decisions, "2023-01-01", "2026-10-01")
    d = cbr.diff().fillna(0)
    y = 14.0 + np.cumsum(0.8 * d.clip(lower=0) + 0.3 * d.clip(upper=0))
    df = pd.DataFrame({"month": cbr.index.strftime("%Y-%m-%d"), "cbr": cbr.values, "lending": y.values})
    f = T.fit_distributed_lag(df, "lending", "cbr", 3, 3, asym=True)
    assert f["pos"]["effect"] == pytest.approx(0.8, abs=1e-6) and f["neg"]["effect"] == pytest.approx(0.3, abs=1e-6)


def test_ecm_recovers_long_run(decisions):
    rng = np.random.default_rng(5)
    cbr = T.step_fill_cbr(decisions, "2023-01-01", "2026-10-01")
    y = np.empty(len(cbr)); y[0] = 14.0
    for t in range(1, len(cbr)):
        y[t] = y[t - 1] - 0.3 * (y[t - 1] - (5.0 + 1.0 * cbr.iloc[t - 1])) + 0.2 * (cbr.iloc[t] - cbr.iloc[t - 1]) + rng.normal(0, 0.01)
    df = pd.DataFrame({"month": cbr.index.strftime("%Y-%m-%d"), "cbr": cbr.values, "lending": y})
    r = T.ecm_long_run(df, "lending", "cbr")
    assert r["long_run_pass_through"] == pytest.approx(1.0, abs=0.05) and r["speed_of_adjustment"] == pytest.approx(-0.3, abs=0.05)
