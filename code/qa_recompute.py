"""NEEDS RAW FILES. This check reads the raw CBK downloads, which are NOT included in this repository (see "Raw files" in README.md).
Expected layout, relative to the repository folder:
  raw/cbk-exports/cbk_weighted_avg_rates_*.csv          CBK commercial banks weighted average rates, CSV exports
  raw/cbk-inflation/Inflation_Rates_-_Central_Bank_of_Kenya*.csv   CBK Inflation Rates, CSV exports
  raw/cbk-credit/1255205438_Depository-Corporation-Survey-CSV.csv  CBK Depository Corporation Survey, CSV
Without them the script stops with a message and exit code 2.

Second-method recomputation of the descriptive headlines. Reads the RAW CBK files with the csv module and uses Decimal
arithmetic (no pandas, no panel file), then compares with outputs/descriptive_checks.csv."""
import csv
import glob
import sys
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

here = Path(__file__).resolve().parents[1]
_NEEDED = [("raw/cbk-exports", "cbk_weighted_avg_rates_*.csv"), ("raw/cbk-inflation", "Inflation_Rates_-_Central_Bank_of_Kenya*.csv"), ("raw/cbk-credit", "1255205438_Depository-Corporation-Survey-CSV.csv")]
if not all(list((here / d).glob(g)) for d, g in _NEEDED):
    print("NEEDS RAW FILES: this check reads the raw CBK downloads, which are not in this repository. See 'Raw files' in README.md.", file=sys.stderr)
    sys.exit(2)
S = here / "data-sample"
q = lambda x: x.quantize(D("0.01"), rounding=ROUND_HALF_UP)
fisher = lambda n, i: ((1 + n / 100) / (1 + i / 100) - 1) * 100
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

lend = {}
for f in glob.glob(str(here / "raw/cbk-exports/cbk_weighted_avg_rates_*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        lend[(int(r["Year"]), r["Month"].strip())] = D(r["Lending"])
L = lambda y, m: lend[(y, MONTHS[m - 1])]
infl = {}
for f in glob.glob(str(here / "raw/cbk-inflation/Inflation_Rates_-_Central_Bank_of_Kenya*.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        infl[(int(r["Year"]), r["Month"].strip())] = D(r["12 Month Inflation"])
I = lambda y, m: infl[(y, MONTHS[m - 1])]
cbr = {}  # month-end CBR from the decision table, parsed as text
dec = sorted((r["meeting_date"], D(r["cbr_after_pct"])) for r in csv.DictReader(open(S / "cbr_decisions.csv")))
def C(y, m):
    key = f"{y}-{m:02d}-31"
    return [v for d, v in dec if d <= key][-1]
# Private-sector credit levels read straight from the RAW CBK Depository Corporation Survey file (row "Private Sector*"),
# column 3 = Dec 1997, then one column per month to Sep 2026.
_raw = list(csv.reader(open(here / "raw/cbk-credit/1255205438_Depository-Corporation-Survey-CSV.csv", encoding="utf-8-sig", errors="replace")))
_row = [r for r in _raw if len(r) > 1 and r[1].strip() == "Private Sector*"]
assert len(_row) == 1, "expected exactly one Private Sector* row"
lv = {}
for i, cell in enumerate(_row[0][3:]):
    if cell.strip():
        y, m = divmod(1997 * 12 + 11 + i, 12)  # Dec 1997 is month index 11 of 1997
        lv[f"{y}-{m + 1:02d}-01"] = D(cell.replace(",", ""))
G = lambda y, m: (lv[f"{y}-{m:02d}-01"] / lv[f"{y - 1}-{m:02d}-01"] - 1) * 100
peak_key = max(lend, key=lambda k: lend[k])
peak = lend[peak_key]
expected = {
    "CBR change Dec 2024 -> Oct 2026 (pp)": C(2026, 10) - C(2024, 12),
    "Lending-rate change Dec 2024 -> Oct 2026 (pp)": L(2026, 10) - L(2024, 12),
    "CBR change Oct 2025 -> Oct 2026 (pp)": C(2026, 10) - C(2025, 10),
    "Lending-rate change Oct 2025 -> Oct 2026 (pp)": L(2026, 10) - L(2025, 10),
    "Real CBR, simple, Nov 2025 (pp)": C(2025, 11) - I(2025, 11),
    "Real CBR, exact, Nov 2025 (pp)": fisher(C(2025, 11), I(2025, 11)),
    "Real lending rate, exact, Nov 2025 (pp)": fisher(L(2025, 11), I(2025, 11)),
    "Real CBR, simple, Oct 2026 (pp)": C(2026, 10) - I(2026, 10),
    "Real CBR, exact, Oct 2026 (pp)": fisher(C(2026, 10), I(2026, 10)),
    "Real lending rate, exact, Oct 2026 (pp)": fisher(L(2026, 10), I(2026, 10)),
    "Change in real CBR, exact, Nov 2025 -> Oct 2026 (pp)": fisher(C(2026, 10), I(2026, 10)) - fisher(C(2025, 11), I(2025, 11)),
    "Change in real lending rate, exact, Nov 2025 -> Oct 2026 (pp)": fisher(L(2026, 10), I(2026, 10)) - fisher(L(2025, 11), I(2025, 11)),
    "Peak-to-latest CBR change, Feb 2024 -> Oct 2026 (pp)": C(2026, 10) - C(2024, 3),
    "Lending-rate peak, Jan 2022 - Oct 2026 (%)": peak,
    "Lending-rate change, peak -> Oct 2026 (pp)": L(2026, 10) - peak,
    "CBR change Jan 2023 -> Feb 2024 (pp)": C(2024, 2) - C(2023, 1),
    "Lending-rate change Jan 2023 -> Nov 2024 (pp)": L(2024, 11) - L(2023, 1),
    "Private-sector credit growth, Jan 2025 (%)": G(2025, 1),
    "Private-sector credit growth, Sep 2026 (%)": G(2026, 9),
    "Inflation, highest month Jan 2022 - Oct 2026 (%)": max(v for k, v in infl.items() if (2022, 1) <= (k[0], MONTHS.index(k[1]) + 1) <= (2026, 10)),
}
rows = {r["measure"]: D(r["value"]) for r in csv.DictReader(open(here / "outputs/descriptive_checks.csv"))}
bad = 0
for k, v in expected.items():
    ok = q(v) == rows[k]
    bad += (not ok)
    print(f"{'OK  ' if ok else 'DIFF'} {k}: second method {q(v)} vs pipeline {rows[k]}")
print(f"lending peak month (second method): {peak_key[1]} {peak_key[0]}")
hikes = sum(max(b - a, 0) for (d0, a), (d1, b) in zip(dec, dec[1:]) if d1 >= "2023-01-01")
cuts = sum(min(b - a, 0) for (d0, a), (d1, b) in zip(dec, dec[1:]) if d1 >= "2023-01-01")
print(f"hikes since Jan 2023 (pp): {hikes}; cuts (pp): {cuts}; net {hikes + cuts}")
print("RESULT:", "PASS" if bad == 0 else f"FAIL ({bad})")
