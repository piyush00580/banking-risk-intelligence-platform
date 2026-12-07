# Validation: Fraud Intelligence Dashboard

This page separates what has been verified from what still needs checking in Power BI Desktop. Power BI Desktop was not available in the environment that produced Phase 9.7, so section B is entirely open.

## A. Verified automatically (Phase 9.7)

All checks below ran in Python, through `python src/build_powerbi_fraud_reference.py` and `tests/test_powerbi_fraud_dashboard.py`.

### Python calculations and export consistency

| Check | How | Result |
|---|---|---|
| The export reproduces byte for byte from the raw data and the packaged model, without retraining | `ExportReproducibilityTests` re-runs `export_fraud_data()` into a temporary folder and compares SHA-256 hashes of `fraud_test_scored.csv` and `fraud_kpi_summary.csv` | Pass |
| Schema: exactly the 37 documented columns, including exactly 30 raw features (`Time`, `V1`–`V28`, `Amount`) in the model's raw-feature order | `build_powerbi_fraud_reference.validate_export`, against both metadata files | Pass |
| 56,746 rows and 95 frauds, equal in the export, the export metadata, the model metadata and the KPI summary | Same | Pass |
| `dataset_row_id` unique; no missing or infinite values in any column | Same | Pass |
| `Class` and `predicted_class` binary; probabilities in [0, 1] | Same | Pass |
| Threshold exactly 0.35 in the model metadata, the export metadata, the KPI summary and every row; `predicted_class` = (probability ≥ 0.35) on every row | Same | Pass |
| Every `risk_category` matches the boundaries 0.10 / 0.35 / 0.75 (Low 56,664 · Moderate 9 · High 3 · Very High 70) | Same; the rules are also compared with `src/fraud_inference.py` and the model metadata | Pass |
| Every row is `held_out_test`; metadata confirms the test partition was not used for fitting or threshold selection | Same | Pass |
| KPI reconciliation: total, fraud, legitimate, prevalence, TP 71, FP 2, TN 56,649, FN 24, precision, recall, F1, PR-AUC and ROC-AUC recomputed from the scored rows equal **both** `fraud_kpi_summary.csv` and the metadata's `kpi_metrics` | `reconcile_kpis`, absolute tolerance 1e-9 (the CSV stores 10 significant digits) | Pass (13 KPIs) |
| The reference's metric code agrees with the existing Phase 9.1 `compute_fraud_test_metrics` | Fixture test, to 12 decimal places | Pass |
| Risk-category counts, probability-band counts and amount-band counts equal the Phase 9.4 fraud workspace snapshot | Test against `dashboard/public/data/fraud_heldout.json` | Pass |
| Every probability band lies inside exactly one risk category; band edges belong to the upper band; the band edges equal the Phase 9.4 bins | Tests | Pass |
| Edge cases: empty input, one-class input, zero denominators (blank, never 0), probability boundaries (0.10, 0.35, 0.75, 1.0), missing values rejected (never zero-filled), an empty band (count 0, blank rate) | Fixture tests | Pass |
| Inconsistent exports are rejected: duplicate ID, missing or infinite value, out-of-range probability, non-binary class, wrong predicted class, wrong category, non-held-out row, changed threshold, missing or extra column, metadata or KPI disagreement | Fixture tests (one per case) | Pass |
| The reference output holds aggregates only: no row IDs and no feature values | Test | Pass |

### Static Power Query, model and DAX checks

| Check | How | Result |
|---|---|---|
| Band edges and labels are identical in Python and Power Query | Test parses `01_Report_Band_Definitions.pq` | Pass |
| The fact query declares exactly the 37 export columns and the 30 raw features, contains every refresh-time guard, never uses `ReplaceValue` or `ReplaceErrorValues`, and loads exactly the model's 8 fact columns | Test parses `04_Fraud_Transactions.pq` | Pass |
| Every dimension, KPI and helper query's columns match `semantic_model.json` | Test | Pass |
| 5 relationships, all fact → dimension, many-to-one, single direction, no overrides; disconnected tables have none; no credit table, source or relationship | Test | Pass |
| 51 DAX measures: unique names (a duplicate is detected); every `[measure]` and `'Table'[Column]` reference resolves; no `/` operator (DIVIDE only); every denominator is the documented one | Test (static parse) | Pass |
| Benchmark isolation (base): the 16 base measures each clear all 6 connected tables (derived from the `semantic_model.json` relationships) **before** applying `Evaluation Partition = "held_out_test"` | Test | Pass |
| Benchmark isolation (completeness): no measure reads `Fraud Transactions` without that isolation; derived measures reference only benchmark measures and disconnected tables; labels never read the fact table | Test | Pass |
| Regression guard: adding a dimension to the model without adding it to every base and axis measure, and to `Page Filter Notice`, fails the build | Test injects a "Merchant Segment" dimension into a copy of the model | Pass |
| Regression guard: an unisolated fact measure, a derived measure leaking slicer context, and a base measure missing one `REMOVEFILTERS` are each detected | Test injects all three | Pass |
| Axis isolation: each of the 11 axis measures re-applies only its declared axes, each guarded by `ISINSCOPE` on the display and key columns; no `VALUES`, `KEEPFILTERS` or `ALLSELECTED` | Test | Pass |
| `Page Filter Notice` checks all 6 connected tables | Test | Pass |
| The validation queries simulate a filter on every dimension and on a fact column; every `TREATAS` target exists; every axis measure appears in query 5 | Test | Pass |
| No accuracy measure, no composite score, no credit field in any measure | Test | Pass |
| Every measure is documented in `DAX_MEASURES.md` | Test | Pass |

### Design and documentation checks

| Check | How | Result |
|---|---|---|
| The report reuses the BRI Ledger theme file (no copy); the fraud risk-category colours in DAX and M equal the design tokens; every hex colour in the DAX, M and page specification is a token | Test | Pass |
| The fraud risk ladder is colour-blind safe on paper and darkens as risk rises | dataviz `validate_palette.js` (all pairs: CVD ΔE 8.2, normal-vision ΔE 15.1) and a contrast-order test | Pass |
| No sentence in the fraud documentation or DAX labels claims live or production monitoring, calibrated loss probabilities, timestamps or customer-level analysis without negating it | Test scans every sentence | Pass |
| Every page's standfirst labels it as held-out benchmark evaluation; no pie, donut, gauge or dual-axis visual is specified | Test | Pass |
| No `.pbix`, `.pbip` or screenshot exists, and no Power BI checklist item below is ticked | Test | Pass |

## B. Not verified: requires Power BI Desktop

| Not verified | Why |
|---|---|
| Power Query execution | The M has not been run by Power BI. The tests confirm consistency, not that the code runs; expect possible small syntax corrections on first load. |
| DAX execution | No measure or validation query has been evaluated by a DAX engine. In particular, the `ISINSCOPE` behaviour in visuals, in field tooltips and in `SUMMARIZECOLUMNS` subtotals is unconfirmed. |
| Visual rendering | No page has been built or rendered. |
| Interactions | No interaction or tooltip has been tested, and the report has no slicers. |
| `.pbip` / `.pbix` creation | No report file exists. |

Tick these in order after following the build steps in [README.md](README.md). Record the outcome, with screenshots of each page, before marking the Power BI report complete.

### Load

- [ ] All queries load without error. `Fraud Transactions` = **56,746** rows with 8 columns.
- [ ] Column profiling (View → Column quality) on `Fraud Transactions`: no empty and no error values in any column.
- [ ] `Fraud Model Info` has one row: Decision Threshold **0.35**, Test Rows 56,746, Test Fraud Rows 95, Train Rows 181,584, Validation Rows 45,396.
- [ ] `Fraud Benchmark KPIs` has one row: TP 71, FP 2, TN 56,649, FN 24.
- [ ] `Probability Band` has 10 rows, and its Risk Category of Band switches at 0.10, 0.35 and 0.75. `Amount Band` has 11 rows, and 2,500+ has a blank Upper Bound.
- [ ] Deliberately break one input in a copy of the export (for example change one `predicted_class`) and confirm the refresh fails with the named error. Then restore the file.

### DAX validation queries (`dax/fraud_measures.dax`, end of file)

| Query | Must return |
|---|---|
| 1 | Total 56,746 · Actual Fraud 95 · Legitimate 56,651 · Prevalence 0.0016741 · Predicted Fraud 73 · Predicted Legitimate 56,673 · Average Fraud Probability 0.0013724 · Average Amount 88.8149 · Median Amount 21.585 |
| 2 | TP 71 · FP 2 · TN 56,649 · FN 24 · Precision 0.9726027 · Recall 0.7473684 · F1 0.8452381 · FPR 0.0000353 · FNR 0.2526316 · Specificity 0.9999647 · PR-AUC 0.8297313 · ROC-AUC 0.9724762 · Threshold 0.35 |
| 3 | **Eight scenario rows** (see the table below). The `Rows under filter` control column must change from row to row, which proves each simulated filter took effect. Every measure column must be **identical in all eight rows**: 56,746 · 95 · Low 56,664 · TP 71 · FP 2 · TN 56,649 · FN 24 · Precision 0.9726 · Recall 0.7474 · F1 0.8452 · Specificity 0.99996 · Average Amount 88.81. Any difference means a filter is leaking into benchmark measures. |
| 4 | "Verified: …" and "Threshold 0.35 matches the model metadata, the KPI summary and the High risk-category boundary" |
| 5a | 10 probability bands: 55,816 · 766 · 70 · 12 · 4 · 5 · 0 · 3 · 5 · 65 transactions; actual fraud 12 · 3 · 4 · 2 · 1 · 2 · 0 · 2 · 5 · 64; flagged 0 in every band below 0.50-<0.75. Total row ("Is Total" = TRUE) **exactly 56,746 / 95**. |
| 5b | The same 10 values and total under Very High + Fraud + amount 2,500+ filters. Slicer context is not preserved. |
| 5c | With an amount-band filter: Low 56,664 · Moderate 9 · High 3 · Very High 70, fraud 21 · 3 · 2 · 69, total 56,746. The visual's own axis is preserved; the filter is not. |
| 5d | For each actual outcome, the 10 band shares sum to 100% (Legitimate 0.000-<0.001 = 98.5%; Fraud 0.90-1.00 = 67.4%). |
| 5e | Actual × predicted: Legitimate/Not flagged 56,649 · Legitimate/Flagged 2 · Fraud/Not flagged 24 · Fraud/Flagged 71, total 56,746. Amounts: Fraud mean 155.43 / median 12.31 · Legitimate 88.70 / 21.60 · total 88.81 / 21.585. |
| 5f | 11 amount bands: 3,418 · 10,116 · 5,989 · 10,240 · 8,078 · 7,531 · 6,803 · 2,670 · 1,266 · 545 · 90, total 56,746 |
| 6 | Confusion matrix under a Predicted = Not flagged filter: TP 71 · FN 24 · FP 2 · TN 56,649 (unchanged) |

**Query 3 scenarios** (also in `expected_measure_values.json` → `filter_isolation`):

| Scenario | Simulated filter | Rows under filter (control) | Measure columns |
|---|---|---|---|
| No filters | n/a | 56,746 | 56,746 · 95 · 56,664 · 71 · 2 · 56,649 · 24 · 0.9726 · 0.7474 · 0.8452 |
| Actual outcome Fraud | `'Actual Outcome'[Actual Class]` = 1 | 95 | identical |
| Predicted outcome Flagged as fraud | `'Predicted Outcome'[Predicted Class]` = 1 | 73 | identical |
| Risk category Very High | `'Risk Category'[Risk Category Key]` = very_high | 70 | identical |
| Probability band 0.000-<0.001 | `'Probability Band'[Probability Band]` | 55,816 | identical |
| Amount band 2,500+ | `'Amount Band'[Amount Band]` | 90 | identical |
| Transaction amount under 1 (fact column) | `'Fraud Transactions'[Transaction Amount] < 1` | 3,418 | identical |
| Fraud + Not flagged + Low + amount band 1-<5 | Four dimension filters | 7 | identical |

### Report behaviour

- [ ] Page 1 ledger strip matches queries 1 and 2.
- [ ] The scope line, status line ("● Verified …") and filter notice show on every page.
- [ ] Add a temporary Risk Category slicer on page 2 and select Very High: every figure on the page is unchanged, `Page Filter Notice` switches to "Report filters are active …", and chart 2.1 still sums to 100% per class. Then delete the slicer.
- [ ] Hover a bar in charts 1.2, 2.1, 2.2 and 3.3: the field tooltip shows that bar's own count, not the total.
- [ ] Chart 1.1 shows the 2 flagged legitimate transactions and the 24 missed frauds with visible labels.
- [ ] Charts 2.1 and 3.3 show the empty 0.35-<0.50 band; chart 2.2 leaves a gap there.
- [ ] Bars coloured by `Risk Category Colour` / `Probability Band Colour` change colour exactly at 0.10, 0.35 and 0.75.
- [ ] The confusion matrix reads TP 71 · FN 24 · FP 2 · TN 56,649.
- [ ] Every visual's interactions are None; no report-page tooltip is assigned.
- [ ] No visual has a second Y axis, a shadow or a background box. Text uses Georgia and Segoe UI only.
- [ ] Save as `.pbip`; confirm `.pbi/cache.abf` and the CSV files are not staged in Git.
