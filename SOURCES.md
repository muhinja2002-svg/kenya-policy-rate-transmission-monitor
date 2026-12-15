# Sources for the two small derived files

`data-sample/panel_2022_2026.csv` (58 monthly rows, Jan 2022 to Oct 2026) and `data-sample/cbr_decisions.csv` (28 decision rows) are small derived files. The raw exports they were cleaned from are not included in this repository and are not republished. Extraction date for the CBK tables: 8 December 2026 (CBR decisions read from MPC releases 5 to 8 December 2026).

| Column or file | Publisher and table | URL |
|---|---|---|
| `cbr_decisions.csv` | Central Bank of Kenya (CBK), Monetary Policy Committee press releases, reports and background decks; one URL per row in the `evidence_source` column | https://centralbank.go.ke/communication-category/mpc-press-releases/ |
| `cbr` | Derived from `cbr_decisions.csv`: the rate in effect at month-end | as above |
| `lending` | CBK, Commercial banks weighted average rates | https://centralbank.go.ke/statistics/commercial-banks-weighted-average-rates/ |
| `inflation` | CBK, Inflation Rates (12-month; data from the Kenya National Bureau of Statistics). June 2024 is 4.64, not the 6.22 shown in the CBK table, which swaps two columns; the KNBS June 2024 CPI release gives 4.6% (index 140.23 against 134.01) | https://www.centralbank.go.ke/inflation-rates/ |
| `credit_growth`, `credit_growth_expanded` | Computed here from CBK, Monetary and Finance Statistics, Depository Corporation Survey, row "Private Sector*" (levels not republished; only derived 12-month growth). The Expanded column uses the wider survey series and is a variant only | https://www.centralbank.go.ke/statistics/monetary-finance-statistics/ |
| `kes_usd` | CBK, Exchange Rate Statistics, US dollar, monthly average | https://centralbank.go.ke/statistics/exchange-rate-statistics/ |

Terms: no CBK or KNBS terms-of-use page was found and both sites state All Rights Reserved; the data terms have not been checked. Nothing in these files is a copy of a document; they are derived values with citations.
