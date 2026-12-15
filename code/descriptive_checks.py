"""Descriptive arithmetic on the real panel (no regression). Writes outputs/descriptive_checks.csv."""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

import transmission as T

here = Path(__file__).resolve().parents[1]
P = pd.read_csv(here / "data-sample/panel_2022_2026.csv").set_index("month")
rows = []
r2 = lambda x: float(Decimal(str(round(float(x), 6))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))  # half-up, as in qa_recompute.py
add = lambda name, val, inputs="": rows.append((name, r2(val), inputs))
g = lambda col, m: float(P.loc[m, col])

add("CBR change Dec 2024 -> Oct 2026 (pp)", g("cbr", "2026-10-01") - g("cbr", "2024-12-01"), "11.25 -> 8.75")
add("Lending-rate change Dec 2024 -> Oct 2026 (pp)", g("lending", "2026-10-01") - g("lending", "2024-12-01"), "16.89 -> 14.37")
add("CBR change Oct 2025 -> Oct 2026 (pp)", g("cbr", "2026-10-01") - g("cbr", "2025-10-01"), "9.25 -> 8.75")
add("Lending-rate change Oct 2025 -> Oct 2026 (pp)", g("lending", "2026-10-01") - g("lending", "2025-10-01"), "15.00 -> 14.37")
for lab, m in (("Nov 2025", "2025-11-01"), ("Oct 2026", "2026-10-01")):
    n_c, n_l, i = g("cbr", m), g("lending", m), g("inflation", m)
    add(f"Real CBR, simple, {lab} (pp)", T.real_rate_approx(n_c, i), f"{n_c} - {i}")
    add(f"Real CBR, exact, {lab} (pp)", T.real_rate_exact(n_c, i), "Fisher form")
    add(f"Real lending rate, exact, {lab} (pp)", T.real_rate_exact(n_l, i), f"{n_l} vs {i}")
rc = lambda m: T.real_rate_exact(g("cbr", m), g("inflation", m))
rl = lambda m: T.real_rate_exact(g("lending", m), g("inflation", m))
add("Change in real CBR, exact, Nov 2025 -> Oct 2026 (pp)", rc("2026-10-01") - rc("2025-11-01"))
add("Change in real lending rate, exact, Nov 2025 -> Oct 2026 (pp)", rl("2026-10-01") - rl("2025-11-01"))
add("Peak-to-latest CBR change, Feb 2024 -> Oct 2026 (pp)", g("cbr", "2026-10-01") - g("cbr", "2024-03-01"), "13.00 -> 8.75")
pk = P["lending"].idxmax()
add("Lending-rate peak, Jan 2022 - Oct 2026 (%)", P["lending"].max(), f"month {pk[:7]}")
add("Lending-rate change, peak -> Oct 2026 (pp)", g("lending", "2026-10-01") - P["lending"].max(), f"{pk[:7]} -> 2026-10")
add("CBR change Jan 2023 -> Feb 2024 (pp)", g("cbr", "2024-02-01") - g("cbr", "2023-01-01"), "8.75 -> 13.00")
add("Lending-rate change Jan 2023 -> Nov 2024 (pp)", g("lending", "2024-11-01") - g("lending", "2023-01-01"), "12.77 -> 17.22")
cg = P["credit_growth"].dropna()
add("Private-sector credit growth, Jan 2025 (%)", g("credit_growth", "2025-01-01"), "from levels")
add("Private-sector credit growth, Sep 2026 (%)", g("credit_growth", "2026-09-01"), "from levels")
add("Private-sector credit growth, lowest month (%)", cg.min(), f"month {cg.idxmin()[:7]}")
add("Inflation, highest month Jan 2022 - Oct 2026 (%)", P["inflation"].max(), f"month {P['inflation'].idxmax()[:7]}")
add("Inflation, lowest month Jan 2022 - Oct 2026 (%)", P["inflation"].min(), f"month {P['inflation'].idxmin()[:7]}")
out = pd.DataFrame(rows, columns=["measure", "value", "inputs"])
out.to_csv(here / "outputs/descriptive_checks.csv", index=False)
print(out.to_string(index=False))
