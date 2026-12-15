"""Builds outputs/kenya-policy-rate-transmission-brief.pdf (two pages) from results_summary.json, descriptive_checks.csv and the charts."""
import json
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

here = Path(__file__).resolve().parents[1]
out = here / "outputs"
R = json.load(open(out / "results_summary.json"))
D = pd.read_csv(out / "descriptive_checks.csv").set_index("measure")["value"]
m, rb = R["main"], R["robustness"]
lp, lpf = R["local_projection_path_controlled"], R["local_projection_pc_fx"]

ss = getSampleStyleSheet()
B = ParagraphStyle("B", parent=ss["BodyText"], fontName="Helvetica", fontSize=8.6, leading=11.2, spaceAfter=3)
H1 = ParagraphStyle("H1", parent=B, fontName="Helvetica-Bold", fontSize=14.5, leading=17, spaceAfter=2, textColor=colors.HexColor("#1f4e79"))
H2 = ParagraphStyle("H2", parent=B, fontName="Helvetica-Bold", fontSize=10, leading=12, spaceBefore=5, spaceAfter=2, textColor=colors.HexColor("#1f4e79"))
SM = ParagraphStyle("SM", parent=B, fontSize=7, leading=8.6, textColor=colors.HexColor("#555555"))
BX = ParagraphStyle("BX", parent=B, backColor=colors.HexColor("#eaf1f8"), borderPadding=5, spaceBefore=4, spaceAfter=6)

def f(x, n=2): return f"{x:.{n}f}"
def ci(c, n=2): return f"{c[0]:.{n}f} to {c[1]:.{n}f}"

story = [
    Paragraph("Kenya's policy rate, bank lending rates, credit and inflation, 2022-2026", H1),
    Paragraph("Economics brief | Rawlings Muhinja | Independent Financial Analysis | Data extracted 8 Dec 2026 (CBR decisions read 5-8 Dec) | Association, not proof of cause", SM),
    Spacer(1, 4),
    Paragraph("<b>Question.</b> How closely, and with what delay, did bank lending rates, credit growth and inflation move with the Central Bank of Kenya's rate decisions in 2023-2026? "
              "(For the Monetary Policy Committee, bank treasuries and public-finance analysts.)", B),
    Paragraph("Answer in 60 seconds", H2),
    Paragraph(f"&bull; <b>The cycle.</b> The Central Bank Rate (CBR) rose 425 bp, from 8.75% (Jan 2023) to 13.00% (Feb 2024), then fell 425 bp back to 8.75% (Feb 2026). "
              f"It has been held at 8.75% at every meeting since (Apr, Jun, Aug, Oct 2026).", B),
    Paragraph(f"&bull; <b>Lending rates moved with the CBR within about a quarter.</b> Each 1 pp change in the CBR went with a <b>{f(m['cum'])} pp</b> change in the banks' weighted average lending rate "
              f"within six months (95% CI {ci(m['ci'])}), on average <b>{f(m['mean_lag'], 1)} months</b> after the decision (an association in the data, not a measured cause). Cuts and hikes look alike: "
              f"{f(rb['asymmetry']['decreases']['effect'])} for cuts, {f(rb['asymmetry']['increases']['effect'])} for hikes (difference not statistically distinguishable, p = {f(rb['asymmetry']['diff']['p'])}).", B),
    Paragraph(f"&bull; <b>Credit growth and inflation moved the other way, with longer delays,</b> but these are the weakest estimates (14 rate changes, one cycle). "
              f"The lending-rate peak (17.22%, Nov 2024) came nine months after the CBR peak and three months after the first cut.", B),
    Paragraph(f"<b>Hero number: {f(m['cum'])} pp of lending-rate change per 1 pp of CBR change, mean delay {f(m['mean_lag'], 1)} months "
              f"(Jan 2023 - Sep 2026, {m['n']} months).</b>", BX),
    Image(str(out / "cbr-vs-lending-2022-2026.png"), width=15.2 * cm, height=15.2 * cm * 4.6 / 9),
    Paragraph("Policy takeaway", H2),
    Paragraph(f"In this sample lending rates moved with the CBR within about a quarter, in both directions. A 25 bp cut is associated with a lending rate about "
              f"{f(0.25 * m['cum'])} pp lower over six months (conditional scenario, not a forecast). "
              f"Most of the recent fall in real borrowing costs is accounted for arithmetically by higher inflation, not by the nominal rates: between Nov 2025 and Oct 2026 the real lending rate fell "
              f"{f(abs(D['Change in real lending rate, exact, Nov 2025 -> Oct 2026 (pp)']))} pp ({f(D['Real lending rate, exact, Nov 2025 (pp)'])}% to {f(D['Real lending rate, exact, Oct 2026 (pp)'])}%) "
              f"while the CBR fell {f(abs(D['CBR change Oct 2025 -> Oct 2026 (pp)']))} pp and inflation rose from 4.46% to 7.32%, close to the 7.5% top of the 5% +/- 2.5 pp target band.", B),
    Spacer(1, 3),
    Image(str(out / "real-rates-2022-2026.png"), width=12.6 * cm, height=12.6 * cm * 4.6 / 9),
    PageBreak(),
    Paragraph("Evidence and limits", H1),
    Paragraph("Results (monthly data, Jan 2023 - Sep 2026; lags from 2022 data)", H2),
]
rows = [["Estimate", "Per 1 pp CBR change", "95% interval", "Note"],
        ["Lending rate, 6 months (main)", f(m["cum"]), ci(m["ci"]), f"mean lag {f(m['mean_lag'], 1)} months, n = {m['n']}"],
        ["  3 lags / 9 lags", f"{f(rb['lags_3']['cum'])} / {f(rb['lags_9']['cum'])}", f"{ci(rb['lags_3']['ci'])} / {ci(rb['lags_9']['ci'])}", "lag length does not drive it"],
        ["  with KES/USD controls", f(rb["with_kes_usd_controls"]["cum"]), ci(rb["with_kes_usd_controls"]["ci"]), "exchange-rate change held fixed"],
        ["  to Feb 2026 only", f(rb["pre_RBCP_to_Feb2026"]["cum"]), ci(rb["pre_RBCP_to_Feb2026"]["ci"]), f"before new credit pricing, n = {rb['pre_RBCP_to_Feb2026']['n']}"],
        ["  long-run (error-correction)", f(rb["ecm"]["long_run_pass_through"]), ci(rb["ecm"]["long_run_ci95"]), "indicative only"]]
for y, lab in (("lending", "Lending rate"), ("credit_growth", "Credit growth"), ("inflation", "Inflation")):
    for h in ("3", "6", "12"):
        c = lpf[y][h]
        rows.append([f"{lab}, +{h} months", f(c["beta"]), ci(c["ci"]), "later CBR path and KES/USD change held fixed"])
t = Table(rows, colWidths=[4.6 * cm, 3.0 * cm, 3.6 * cm, 6.0 * cm])
t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 7.4), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.4),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe9f3")), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#bbbbbb")),
                       ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
story += [t, Spacer(1, 4), Image(str(out / "local-projections-2023-2026.png"), width=17.2 * cm, height=17.2 * cm * 3.8 / 11),
          Paragraph("Units: lending-rate and inflation rows are percentage points; credit-growth rows are percentage points of year-on-year growth. "
                    "Each line is the change in the outcome from the month before the CBR change to the month shown, per 1 pp.", SM),
          Paragraph("What to keep in mind", H2),
          Paragraph("&bull; <b>Credit series.</b> \"IMF PROGRAMME BANKING SURVEY - AT CURRENT EXCHANGE RATE\", section C Depository Corporation Survey, Domestic Credit, \"Private Sector*\" (KSh million), published to Sep 2026. "
                    "About 24% of it (21.5% to 27.2% over the sample) is resident foreign-currency loans, so a weaker or stronger shilling changes measured growth; holding the exchange-rate change fixed cuts the 12-month credit-growth estimate by almost half (-8.2 to -4.6 pp). "
                    "The wider Expanded survey series gives a similar sign (-6.8 pp at 12 months with the later CBR path fixed) but does not reproduce the MPC deck figures, so it is a variant only.", B),
          Paragraph("&bull; <b>Structural changes overlap the sample:</b> corridor narrowed from +/-75 bp to +/-50 bp (Feb 2026); revised Risk-Based Credit Pricing Model announced Aug 2025 and fully implemented Mar 2026 (CBK Annual Report 2025/26). "
                    "The result to Feb 2026 is close to the full-sample result.", B),
          Paragraph("&bull; <b>Not causal.</b> The MPC reacts to inflation and credit, and rate moves came in runs, so these are associations. Credit growth and inflation estimates rest on one hiking and one cutting cycle and 14 decisions; "
                    "the inflation estimate in particular mixes policy with mean reversion after the 2022 energy and food shock. The residuals are not normal and the sample is short, so treat the 95% intervals as approximate.", B),
          Paragraph("&bull; <b>Data.</b> Lending rate, inflation (June 2024 corrected to 4.64 from a swapped CBK table value, as the KNBS release shows 4.6%), credit and exchange rate: CBK and KNBS public tables, extracted 8 Dec 2026. "
                    "CBR decisions: CBK MPC releases. Inflation and the lending rate end Oct 2026; credit ends Sep 2026. The CBK MPC held the CBR at 8.75% on 9 Dec 2026 (CBK press release of that date); that decision is after the estimation sample and no result was recomputed.", B),
          Paragraph("Sources: Central Bank of Kenya (MPC press releases and background decks; commercial banks weighted average rates; Inflation Rates; Depository Corporation Survey; Exchange Rate Statistics; Annual Report 2025/26); "
                    "Kenya National Bureau of Statistics (CPI, Economic Survey 2026). Full sources, method, checks and limitations: the verification page, How this was verified.", SM)]
doc = SimpleDocTemplate(str(out / "kenya-policy-rate-transmission-brief.pdf"), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                        topMargin=1.4 * cm, bottomMargin=1.3 * cm, title="Kenya policy-rate transmission brief", author="Rawlings Muhinja")
doc.build(story)
from pypdf import PdfReader
print("pages:", len(PdfReader(str(out / "kenya-policy-rate-transmission-brief.pdf")).pages))
