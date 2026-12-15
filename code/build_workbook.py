"""Builds the Excel model with live formulas from a panel CSV.
Inputs sheet holds data (blue); Calc and Events are formulas; charts draw the complete-data window found at build time."""
import argparse
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

import transmission as T

F = lambda **k: Font(name="Arial", size=10, **k)
BLUE, BLACK, BOLD, GREY = F(color="0000FF"), F(), F(bold=True), PatternFill("solid", fgColor="EDEDED")
YELLOW = PatternFill("solid", fgColor="FFFF00")
HEAD = PatternFill("solid", fgColor="1F4E79")


def hdr(ws, row, labels):
    for i, t in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=t)
        c.font = Font(name="Arial", size=10, bold=True, color="FFFFFF"); c.fill = HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center")


def build(panel_csv, decisions_csv, out_xlsx, synthetic):
    panel = pd.read_csv(panel_csv); dec = pd.read_csv(decisions_csv)
    T.validate_panel(panel)
    n = len(panel); last = n + 1
    pre = "SYNTHETIC - " if synthetic else ""
    wb = Workbook()

    # ---- README
    ws = wb.active; ws.title = "README"
    status = ("SYNTHETIC DATA: lending, inflation, credit and exchange-rate columns are simulated from a known process. "
              "Purpose: prove the formulas match Python. Not Kenyan results.") if synthetic else \
             "REAL DATA, Jan 2022 to Oct 2026 (private-sector credit growth to Sep 2026; not yet published for Oct 2026). Sources on this sheet; extraction date 8 Dec 2026."
    lines = [("Kenya policy-rate transmission monitor - Excel model", BOLD), (status, F(bold=True, color="C00000")), ("", BLACK),
             ("Definitions", BOLD),
             ("CBR = Central Bank Rate in effect at month end (percent per year). Lending = commercial banks weighted average lending rate (percent).", BLACK),
             ("Inflation = year-on-year headline CPI inflation (percent). Real rate = nominal rate minus inflation (simple) and the exact Fisher form ((1+i)/(1+pi)-1).", BLACK),
             ("Pass-through ratio (12m) = change in lending rate over 12 months divided by change in CBR over 12 months; blank when the CBR change is below the threshold on Assumptions.", BLACK),
             ("Rolling slope (24m) = SLOPE of monthly change in lending rate on monthly change in CBR over the last 24 months. It describes association; it does not show cause.", BLACK),
             ("", BLACK), ("Sheets", BOLD),
             ("Inputs: data you paste (blue text). Calc: formulas. Events: change in lending rate after each CBR change. Assumptions: thresholds. Charts: three charts. Scenario (real workbook only): lending-rate change associated with a CBR change, from the estimated lag weights.", BLACK),
             ("Colour legend: blue text = hard-coded input; black = formula; yellow fill = input still to be filled from source.", BLACK), ("", BLACK),
             ("Sources (CBK exports extracted 8 Dec 2026; MPC releases read 5-8 Dec 2026)", BOLD),
             ("CBK MPC press releases and reports: https://www.centralbank.go.ke/ (see data-sample/cbr_decisions.csv for the URL behind each decision).", BLACK),
             ("CBK commercial banks weighted average rates (lending rate): https://centralbank.go.ke/statistics/commercial-banks-weighted-average-rates/", BLACK),
             ("Inflation (12-month): CBK Inflation Rates page, data from the Kenya National Bureau of Statistics (KNBS). June 2024 is 4.64, not the CBK table value 6.22 (CBK swaps two columns for that month; KNBS June 2024 release gives 4.6).", BLACK),
             ("Credit: CBK Depository Corporation Survey, IMF PROGRAMME BANKING SURVEY - AT CURRENT EXCHANGE RATE, C. Depository Corporation Survey, Domestic Credit, Private Sector* (KSh millions); growth = year-on-year change in the level.", BLACK),
             ("Exchange rate: CBK Exchange Rate Statistics, monthly period average, US dollar (KSh per USD).", BLACK), ("", BLACK),
             ("Refresh: paste new months into Inputs columns A-E (first of month, percent units), copy Calc formulas down, re-run code/build_workbook.py to redraw charts over the new window.", BLACK),
             ("Chart note: charts cover the longest run of complete months found when the file was built.", BLACK)]
    for i, (t, f) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=t); c.font = f; c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120

    # ---- Assumptions
    wa = wb.create_sheet("Assumptions")
    hdr(wa, 1, ["Parameter", "Value", "Why"])
    rows = [("Minimum 12-month CBR change for a pass-through ratio (pp)", 0.25, "Avoids dividing by a near-zero policy move."),
            ("Minimum complete monthly pairs in a rolling window", 18, "A slope on fewer pairs is not reported."),
            ("Rolling window (months, fixed in formulas)", 24, "Changing it needs the builder to be re-run.")]
    for i, r in enumerate(rows, 2):
        wa.cell(row=i, column=1, value=r[0]).font = BLACK
        c = wa.cell(row=i, column=2, value=r[1]); c.font = BLUE
        wa.cell(row=i, column=3, value=r[2]).font = BLACK
    for col, w in zip("ABC", (60, 10, 60)): wa.column_dimensions[col].width = w

    # ---- Inputs
    wi = wb.create_sheet("Inputs")
    hdr(wi, 1, ["Month", "CBR (%)", "Lending rate (%)", "Inflation y/y (%)", "Private-sector credit growth y/y (%)", "KES per USD (monthly average)", "Note"])
    for r, row in enumerate(panel.itertuples(index=False), 2):
        c = wi.cell(row=r, column=1, value=pd.Timestamp(row.month).to_pydatetime()); c.number_format = "mmm-yy"; c.font = BLUE
        for j, col in enumerate(("cbr", "lending", "inflation", "credit_growth", "kes_usd"), 2):
            v = getattr(row, col)
            c = wi.cell(row=r, column=j)
            if pd.notna(v): c.value = float(v)
            c.font = BLUE; c.number_format = "0.00"
        note = "SYNTHETIC" if synthetic else ("credit growth not yet published" if pd.isna(row.credit_growth) else None)
        wi.cell(row=r, column=7, value=note).font = BLACK
    for col, w in zip("ABCDEFG", (10, 10, 16, 16, 22, 18, 28)): wi.column_dimensions[col].width = w
    wi.freeze_panes = "B2"
    # source line (publisher, table, extraction date); column I so that pasting new months into A:G never overwrites it
    if not synthetic:
        wi["I1"] = ("Source: Central Bank of Kenya (CBK): MPC press releases (CBR); Commercial Banks Weighted Average Rates (lending rate); "
                    "Inflation Rates, data from the Kenya National Bureau of Statistics (inflation); Depository Corporation Survey, Private Sector (credit growth, computed from levels); "
                    "Exchange Rate Statistics (KES per USD). Extracted 8 December 2026.")
        wi["I1"].font = F(italic=True, color="555555")

    # ---- Calc
    wc = wb.create_sheet("Calc")
    hdr(wc, 1, ["Month", "Real CBR (simple, pp)", "Real CBR (exact, pp)", "Real lending (simple, pp)", "Real lending (exact, pp)",
                "Spread: lending - CBR (pp)", "CBR change 1m (pp)", "Lending change 1m (pp)", "CBR change 12m (pp)",
                "Lending change 12m (pp)", "Pass-through ratio 12m", "Rolling 24m slope", "KES/USD change 1m (%)"])
    for r in range(2, last + 1):
        I = lambda col: f"Inputs!{col}{r}"
        wc.cell(row=r, column=1, value=f"=Inputs!A{r}").number_format = "mmm-yy"
        wc.cell(row=r, column=2, value=f'=IF(OR({I("B")}="",{I("D")}=""),"",{I("B")}-{I("D")})')
        wc.cell(row=r, column=3, value=f'=IF(OR({I("B")}="",{I("D")}=""),"",((1+{I("B")}/100)/(1+{I("D")}/100)-1)*100)')
        wc.cell(row=r, column=4, value=f'=IF(OR({I("C")}="",{I("D")}=""),"",{I("C")}-{I("D")})')
        wc.cell(row=r, column=5, value=f'=IF(OR({I("C")}="",{I("D")}=""),"",((1+{I("C")}/100)/(1+{I("D")}/100)-1)*100)')
        wc.cell(row=r, column=6, value=f'=IF(OR({I("B")}="",{I("C")}=""),"",{I("C")}-{I("B")})')
        if r >= 3:
            wc.cell(row=r, column=7, value=f'=IF(OR(Inputs!B{r}="",Inputs!B{r-1}=""),"",Inputs!B{r}-Inputs!B{r-1})')
            wc.cell(row=r, column=8, value=f'=IF(OR(Inputs!C{r}="",Inputs!C{r-1}=""),"",Inputs!C{r}-Inputs!C{r-1})')
            wc.cell(row=r, column=13, value=f'=IF(OR(Inputs!F{r}="",Inputs!F{r-1}=""),"",(Inputs!F{r}/Inputs!F{r-1}-1)*100)')
        else:
            for col in (7, 8, 13): wc.cell(row=r, column=col).fill = GREY
        if r >= 14:
            wc.cell(row=r, column=9, value=f'=IF(OR(Inputs!B{r}="",Inputs!B{r-12}=""),"",Inputs!B{r}-Inputs!B{r-12})')
            wc.cell(row=r, column=10, value=f'=IF(OR(Inputs!C{r}="",Inputs!C{r-12}=""),"",Inputs!C{r}-Inputs!C{r-12})')
            wc.cell(row=r, column=11, value=f'=IF(OR(I{r}="",J{r}=""),"",IF(ABS(I{r})<Assumptions!$B$2,"",J{r}/I{r}))')
        else:
            for col in (9, 10, 11): wc.cell(row=r, column=col).fill = GREY
        if r >= 26:
            g, h = f"G{r-23}:G{r}", f"H{r-23}:H{r}"
            wc.cell(row=r, column=12, value=f'=IF(SUMPRODUCT(--ISNUMBER({g}),--ISNUMBER({h}))<Assumptions!$B$3,"",IFERROR(SLOPE({h},{g}),""))')
        else:
            wc.cell(row=r, column=12).fill = GREY
        for col in range(2, 14):
            wc.cell(row=r, column=col).number_format = "0.00"; wc.cell(row=r, column=col).font = BLACK
        wc.cell(row=r, column=1).font = BLACK
    wc.column_dimensions["A"].width = 10
    for col in range(2, 14): wc.column_dimensions[L(col)].width = 15
    wc.row_dimensions[1].height = 42; wc.freeze_panes = "B2"
    wc.cell(row=last + 2, column=1, value="Grey cells: not enough history for that column (needs 1, 12 or 24 months of past data).").font = BLACK

    # ---- Events
    we = wb.create_sheet("Events")
    hdr(we, 1, ["Decision date", "CBR after (%)", "Change (bp)", "Direction", "Month key", "Lending before (t-1)",
                "Lending t+0", "Lending t+3", "Lending t+6", "Lending t+12",
                "Change t+0 (pp)", "Change t+3 (pp)", "Change t+6 (pp)", "Change t+12 (pp)"])
    ev = dec[(dec.change_bp != 0) & (pd.to_datetime(dec.meeting_date) >= "2023-01-01")].reset_index(drop=True)
    rngA, rngC = f"Inputs!$A$2:$A${last}", f"Inputs!$C$2:$C${last}"
    look = lambda key: (f'IFERROR(IF(INDEX({rngC},MATCH({key},{rngA},0))="","",INDEX({rngC},MATCH({key},{rngA},0))),"")')
    for i, r_ in ev.iterrows():
        r = i + 2
        c = we.cell(row=r, column=1, value=pd.Timestamp(r_.meeting_date).to_pydatetime()); c.number_format = "dd-mmm-yy"; c.font = BLUE
        we.cell(row=r, column=2, value=float(r_.cbr_after_pct)).font = BLUE
        we.cell(row=r, column=3, value=int(r_.change_bp)).font = BLUE
        we.cell(row=r, column=4, value=f'=IF(C{r}<0,"cut","hike")')
        we.cell(row=r, column=5, value=f"=DATE(YEAR(A{r}),MONTH(A{r}),1)").number_format = "mmm-yy"
        we.cell(row=r, column=6, value="=" + look(f"EDATE($E{r},-1)"))
        for col, h in zip((7, 8, 9, 10), (0, 3, 6, 12)):
            we.cell(row=r, column=col, value="=" + look(f"EDATE($E{r},{h})"))
        for col, src in zip((11, 12, 13, 14), "GHIJ"):
            we.cell(row=r, column=col, value=f'=IF(OR($F{r}="",{src}{r}=""),"",{src}{r}-$F{r})')
        for col in range(6, 15): we.cell(row=r, column=col).number_format = "0.00"
    e_last = len(ev) + 1
    s = e_last + 2
    we.cell(row=s, column=1, value="Average change, cuts").font = BOLD
    we.cell(row=s + 1, column=1, value="Cuts with data (count)").font = BOLD
    we.cell(row=s + 2, column=1, value="Average change, hikes").font = BOLD
    we.cell(row=s + 3, column=1, value="Hikes with data (count)").font = BOLD
    for col in range(11, 15):
        cl = L(col); rng = f"{cl}$2:{cl}${e_last}"; dr = f"$D$2:$D${e_last}"
        we.cell(row=s, column=col, value=f'=IFERROR(AVERAGEIFS({rng},{dr},"cut"),"")').number_format = "0.00"
        we.cell(row=s + 1, column=col, value=f'=SUMPRODUCT(--({dr}="cut"),--ISNUMBER({rng}))')
        we.cell(row=s + 2, column=col, value=f'=IFERROR(AVERAGEIFS({rng},{dr},"hike"),"")').number_format = "0.00"
        we.cell(row=s + 3, column=col, value=f'=SUMPRODUCT(--({dr}="hike"),--ISNUMBER({rng}))')
    for col in range(1, 15): we.column_dimensions[L(col)].width = 13
    we.row_dimensions[1].height = 32
    we.cell(row=s + 5, column=1, value="Change = lending rate at month t+h minus lending rate in the month before the decision month. Averages need the data to exist; counts show how many events each average uses.").font = BLACK

    # ---- Charts
    wch = wb.create_sheet("Charts")
    wch["A1"] = pre + "Charts - source: CBK and KNBS via the Inputs sheet; extracted 8 Dec 2026"; wch["A1"].font = BOLD
    ch1 = LineChart(); ch1.title = pre + "CBR, bank lending rate and inflation (percent, monthly)"
    ch1.y_axis.title = "Percent per year"; ch1.x_axis.title = "Month"; ch1.height, ch1.width = 9, 22
    ch1.add_data(Reference(wi, min_col=2, max_col=4, min_row=1, max_row=last), titles_from_data=True)
    ch1.set_categories(Reference(wi, min_col=1, min_row=2, max_row=last)); ch1.x_axis.number_format = "mmm-yy"
    ch1.roundedCorners = False; ch1.x_axis.delete = False; ch1.y_axis.delete = False
    ch1.legend.overlay = False; ch1.title.overlay = False; ch1.x_axis.title.overlay = False; ch1.y_axis.title.overlay = False
    ch1.legend.position = "b"; ch1.display_blanks = "gap"
    wch.add_chart(ch1, "A3")
    complete = panel[["cbr", "lending", "inflation"]].notna().all(axis=1)
    best, cur, end_i = 0, 0, -1
    for i, v in enumerate(complete.tolist()):
        cur = cur + 1 if v else 0
        if cur > best: best, end_i = cur, i
    if best >= 12:
        r0, r1 = end_i - best + 2, end_i + 2
        ch2 = LineChart(); ch2.title = pre + "Real CBR and real lending rate (exact, pp)"
        ch2.y_axis.title = "Percentage points"; ch2.x_axis.title = "Month"; ch2.height, ch2.width = 9, 22
        for col in (3, 5):
            ch2.add_data(Reference(wc, min_col=col, min_row=r0, max_row=r1), titles_from_data=False)
        from openpyxl.chart.series import SeriesLabel
        ch2.series[0].tx = SeriesLabel(v="Real CBR (exact)"); ch2.series[1].tx = SeriesLabel(v="Real lending rate (exact)")
        ch2.set_categories(Reference(wc, min_col=1, min_row=r0, max_row=r1)); ch2.x_axis.number_format = "mmm-yy"
        ch2.roundedCorners = False; ch2.x_axis.delete = False; ch2.y_axis.delete = False
        ch2.legend.overlay = False; ch2.title.overlay = False; ch2.x_axis.title.overlay = False; ch2.y_axis.title.overlay = False
        ch2.legend.position = "b"
        wch.add_chart(ch2, "A23")
    else:
        wch["A23"] = (f"Real-rate chart not drawn: the longest run of months with CBR, lending rate and inflation all present is {best} "
                      "(needs 12). Fill Inputs and re-run build_workbook.py.")
        wch["A23"].font = F(bold=True, color="C00000")
    rj = Path(__file__).resolve().parents[1] / "outputs/results_summary.json"
    if not synthetic and rj.exists():
        import json
        M = json.load(open(rj))["main"]
        wsn = wb.create_sheet("Scenario")
        wsn["A1"] = "Conditional scenario from the estimated association (not a forecast; assumes nothing else changes)"; wsn["A1"].font = BOLD
        wsn["A2"] = "CBR change (basis points; negative = cut)"; wsn["B2"] = -25; wsn["B2"].font = BLUE
        wsn["A3"] = "Lag weights and interval come from code/run_analysis.py, main model (Jan 2023 - Sep 2026, lags 0-6). Paste new values if the model is re-run."; wsn["A3"].font = BLACK
        hdr(wsn, 4, ["Months after the CBR change", "Lag weight (pp lending per 1 pp CBR)", "Lending-rate change that month (pp)", "Cumulative lending-rate change (pp)"])
        for k in range(7):
            r = 5 + k
            wsn.cell(row=r, column=1, value=k).font = BLACK
            c = wsn.cell(row=r, column=2, value=float(M["lag_coefs"][f"d_cbr_L{k}"])); c.font = BLUE; c.number_format = "0.0000"
            wsn.cell(row=r, column=3, value=f"=B{r}*($B$2/100)").number_format = "0.000"
            wsn.cell(row=r, column=4, value=f"=SUM($C$5:C{r})").number_format = "0.000"
        wsn["A13"] = "Total (cumulative pass-through)"; wsn["A13"].font = BOLD
        wsn["B13"] = "=SUM(B5:B11)"; wsn["B13"].number_format = "0.000"
        wsn["C13"] = "=SUM(C5:C11)"; wsn["C13"].number_format = "0.000"
        wsn["A14"] = "95% interval for the cumulative pass-through (input)"; wsn["B14"] = float(M["ci"][0]); wsn["C14"] = float(M["ci"][1])
        for cc in ("B14", "C14"): wsn[cc].font = BLUE; wsn[cc].number_format = "0.000"
        wsn["A15"] = "95% interval for the total lending-rate change (pp)"
        wsn["B15"] = "=B14*($B$2/100)"; wsn["C15"] = "=C14*($B$2/100)"
        for cc in ("B15", "C15"): wsn[cc].number_format = "0.000"
        wsn["A17"] = "Source: author's estimates on CBK/KNBS data; association in the data, not proof of cause. The 95% intervals are approximate (45 months; residuals not normal)."; wsn["A17"].font = BLACK
        for col, w in zip("ABCD", (60, 28, 28, 28)): wsn.column_dimensions[col].width = w
        wsn.row_dimensions[4].height = 32
    ch3 = LineChart(); ch3.title = pre + "Private-sector credit growth, year-on-year (percent)"
    ch3.y_axis.title = "Percent"; ch3.x_axis.title = "Month"; ch3.height, ch3.width = 9, 22
    ch3.add_data(Reference(wi, min_col=5, min_row=1, max_row=last), titles_from_data=True)
    ch3.set_categories(Reference(wi, min_col=1, min_row=2, max_row=last)); ch3.x_axis.number_format = "mmm-yy"
    ch3.roundedCorners = False; ch3.x_axis.delete = False; ch3.y_axis.delete = False
    ch3.legend.overlay = False; ch3.title.overlay = False; ch3.x_axis.title.overlay = False; ch3.y_axis.title.overlay = False
    ch3.legend.position = "b"; ch3.display_blanks = "gap"
    wch.add_chart(ch3, "A43")
    wb.save(out_xlsx)
    return best


if __name__ == "__main__":
    here = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=str(here / "data-sample/panel_2022_2026.csv"))
    ap.add_argument("--decisions", default=str(here / "data-sample/cbr_decisions.csv"))
    ap.add_argument("--out", default=str(here / "outputs/kenya-policy-rate-monitor.xlsx"))
    ap.add_argument("--synthetic", action="store_true")
    a = ap.parse_args()
    print("longest complete run:", build(a.panel, a.decisions, a.out, a.synthetic), "->", a.out)
