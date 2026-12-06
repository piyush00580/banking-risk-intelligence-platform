# Validation: Credit Risk Dashboard

This page separates what has been verified from what still needs checking in Power BI Desktop.

## A. Verified automatically (Phase 9.6)

| Check | How | Result |
|---|---|---|
| The export reproduces byte for byte from the raw data and the saved model, without retraining | `tests/test_powerbi_credit_dashboard.py::ExportReproducibilityTests` re-runs `export_credit_data()` into a temporary folder and compares SHA-256 hashes | Pass |
| Export schema: 17 columns, unique row IDs, nulls only in `person_emp_length` (889) and `loan_int_rate` (3,094) | `build_powerbi_credit_reference.validate_export` | Pass |
| Partition counts: 25,928 training and 6,483 held-out, disjoint and complete; equal to both metadata files | Same | Pass |
| Every `predicted_class` = (score ≥ 0.45) and every `risk_tier` matches the 0.15 / 0.45 rules | Same | Pass |
| Held-out TP 1,031, FP 48, FN 387, TN 5,017; precision 0.9555, recall 0.7271, F1 0.8258 | Recomputed from `held_out_test` rows only and compared with `credit_risk_metadata.json` | Pass |
| ROC-AUC 0.9409 and PR-AUC 0.8955 | Recomputed with scikit-learn from held-out rows (0.94088 and 0.89548) | Pass (match to 4 dp) |
| No leakage into held-out metrics | `held_out_measures()` raises if any non-held-out row is passed. A held-out AUC recomputed from training rows would be 0.958, and would fail the metadata match. | Pass |
| Held-out tiers (4,530 / 874 / 1,079) equal the Phase 9.3 dashboard snapshot | Test cross-check | Pass |
| Missing values are excluded from averages and never zero-filled | Fixture tests; M `ReplaceValue("" → null)` before typing; DAX `AVERAGE` / `COUNT` | Pass (Python), static (M/DAX) |
| Band edges and labels identical in Python and Power Query | Test parses `01_Report_Band_Definitions.pq` | Pass |
| Every score band lies inside exactly one tier | Test | Pass |
| The fact query reads exactly the 17 export columns and renames them to the model's columns | Test parses `04_Credit_Loans.pq` | Pass |
| The column lists in every dimension and helper query match `semantic_model.json` | Test | Pass |
| Every relationship joins existing columns; disconnected tables have none | Test | Pass |
| 61 DAX measures: unique names; every `[measure]` and `'Table'[Column]` reference resolves; no `/` operator (DIVIDE only); portfolio measures never remove filters | Test (static parse) | Pass |
| Held-out isolation (base measures): each of the 7 aggregate base measures explicitly clears all 15 connected tables, which the test derives from `semantic_model.json` relationships, then applies `'Credit Loans'[Model Partition] = "held_out_test"` | Test (static parse) | Pass |
| Held-out isolation (regression): adding a dimension to the model without adding it to every held-out base and axis measure, and to `Page Filter Notice`, fails the build | Test injects a "Branch Region" dimension into a copy of the model | Pass |
| Derived held-out measures reference only isolated measures or disconnected metadata tables | Test | Pass |
| The two axis measures re-apply only Score Band, Risk Tier and Loan Status, and only when that axis is `ISINSCOPE`; no `VALUES` or `KEEPFILTERS` that could capture slicer context | Test | Pass |
| `Page Filter Notice` checks all 15 connected tables, including Score Band, Loan Outcome and Risk Tier | Test | Pass |
| The validation queries simulate the required filters, and each `TREATAS` target column exists in the model | Test | Pass |
| Mutation check: deleting one `REMOVEFILTERS`, adding `VALUES(...)` to an axis measure, or dropping one `ISFILTERED` table is caught | Run by hand while developing the correction | Pass (all three caught) |
| No fraud file, fraud measure or composite score in the M, DAX or model files | Test | Pass |
| The theme's colours all come from `design_tokens.json`; text tokens reach ≥ 4.5 : 1 on paper | Test | Pass |
| The theme validates against Microsoft `reportThemeSchema-2.142.json`, and every visual-style card and property name exists in the schema | One-off check with `jsonschema` and a stricter property-name walk (schema downloaded, not committed) | Pass (0 errors) |
| Data palettes are colour-blind safe on paper | dataviz `validate_palette.js` | Pass (see VISUAL_IDENTITY §2.3) |

## B. Not verified: requires Power BI Desktop

The M and DAX code was written for Power BI but has **not been executed by Power BI**. The static tests confirm consistency, not that the code runs. Expect possible small syntax corrections on first load.

Tick these in order after following the build steps in [README.md](README.md):

### Load

- [ ] All queries load without error. `Credit Loans` = **32,411** rows.
- [ ] Column profiling (View → Column quality) on `Credit Loans`: `Interest Rate (%)` has **3,094** empty values and `Employment Length (Years)` has **889**. No other column has empty values, and no error rows appear.
- [ ] `Credit Model Info` has one row with Decision Threshold **0.45**, Train Records 25,928 and Test Records 6,483.
- [ ] `Credit Model Metrics` has 18 rows (9 metrics × 2 thresholds).
- [ ] Every band dimension has its labels plus "Not recorded". `Score Band` has 20 rows, and its Tier of Band switches at 0.15 and 0.45.

### DAX validation queries (`dax/credit_measures.dax`, end of file)

| Query | Must return |
|---|---|
| 1 | Total Loans 32,411 · Total Loan Amount 310,937,900 · Average Loan Amount 9,593.59 · Defaulted 7,089 · Non-defaulted 25,322 · Default Rate 0.21872 · Average Interest Rate 0.11017 · Loans with Interest Rate 29,317 · Average Annual Income 65,897.96 · Median Annual Income 55,000 · Average LTI 0.17026 |
| 2a (grade) | A 10,703 / 9.96% · B 10,384 / 16.32% · C 6,436 / 20.76% · D 3,620 / 59.06% · E 963 / 64.49% · F 241 / 70.54% · G 64 / 98.44% |
| 2b (tier × population) | Held-out 4,530 / 874 / 1,079 loans at 4.33% / 21.85% / 95.55% · Training 18,185 / 3,425 / 4,318 at 3.55% / 23.85% / 97.45% |
| 3 | **Eight scenario rows** (see the table below). The `Portfolio Loans` control column must change from row to row, which proves each simulated filter took effect. Every held-out column must be **identical in all eight rows**: 6,483 · TP 1,031 · FP 48 · FN 387 · TN 5,017 · Precision 0.9555 · Recall 0.7271 · F1 0.8258 · ROC-AUC 0.9409 · PR-AUC 0.8955. Any difference means a filter is leaking into held-out measures. |
| 4 | "Verified: …" and "Tier rules match the saved threshold 0.45" |
| 5a | 20 score bands (2,525 in 0.00-0.05; 681 in 0.95-1.00), with the total row ("Is Total" = TRUE) **exactly 6,483** |
| 5b | The same 20 values and total 6,483 under Grade D + Tier 3 + training-partition filters. Slicer context is not preserved. |
| 5c | Grouped by risk tier with a Grade A filter: 4,530 / 874 / 1,079, total 6,483. The visual's own axis is preserved, while the slicer is not. |

**Query 3 scenarios** (also in `expected_measure_values.json` → `held_out_filter_isolation`):

| Scenario | Simulated filter | Portfolio Loans (control) | Held-out columns |
|---|---|---|---|
| No filters | n/a | 32,411 | 6,483 · 1,031 · 48 · 387 · 5,017 · 0.9555 · 0.7271 · 0.8258 |
| Loan Grade D | `'Loan Grade'[Loan Grade]` = D | 3,620 | identical |
| Rent home ownership | `'Home Ownership'[Home Ownership Code]` = RENT | 16,375 | identical |
| Income band under 25k | `'Income Band'[Income Band]` = Under 25k | 2,225 | identical |
| Tier 3 | `'Risk Tier'[Tier Short Name]` = Tier 3 | 5,397 | identical |
| Training partition | `'Model Partition'[Model Partition Key]` = train_in_sample | 25,928 | identical |
| Score band 0.95-1.00 + Default outcome | `'Score Band'[Score Band]`, `'Loan Outcome'[Loan Status]` = 1 | 3,441 | identical |
| Grade D + Rent + Tier 3 + annual income < 25,000 | Four filters, including a fact-column filter | 179 | identical |

All other breakdowns are in `validation/expected_measure_values.json` under `portfolio_breakdowns`.

### Report behaviour

- [ ] Page 1 ledger strip matches query 1.
- [ ] Select grade **D** on page 1: Loans 3,620, default rate 59.06%. The context line reads "Showing 3,620 of 32,411 … (filtered)". Pages 2 and 3 show the same selection (sync works).
- [ ] With grade D still selected, page 4 is unchanged (precision 95.55%) and shows no slicers.
- [ ] Select income below 25,000 on the income range slicer: the default rate becomes 54.61% across 2,225 loans.
- [ ] Page 2: all eight charts have a 0–100% axis, a dashed selection-average line, and a "Not recorded" bar where relevant.
- [ ] Page 3: tier colours are correct; the score histogram's colour changes exactly at 0.15 and 0.45.
- [ ] Page 4: the confusion matrix reads TP 1,031 · FN 387 · FP 48 · TN 5,017.
- [ ] Drill down (purpose → grade, grade → purpose) works and drills back up.
- [ ] Hovering any bar on pages 1–3 shows the Segment tooltip page with n, exposure and default rate.
- [ ] No visual has a second Y axis, a shadow or a background box. Text uses Georgia and Segoe UI only.
- [ ] Save as `.pbip`; confirm `.pbi/cache.abf` and the CSV are not staged in Git.

Record the outcome, with screenshots of each page, before marking the Power BI report complete.
