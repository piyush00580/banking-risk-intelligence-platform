# DAX measures: Fraud Intelligence Dashboard

[`dax/fraud_measures.dax`](dax/fraud_measures.dax) is the single source of the measure code. This page explains what each measure means, what its denominator is, and how it responds to filters. All 51 measures are stored in the hidden-column table `Fraud Measures`, in six display folders.

The expected value of each measure is in [`validation/expected_measure_values.json`](validation/expected_measure_values.json). The Python script `src/build_powerbi_fraud_reference.py` computes those values independently of Power BI, from the scored CSV.

## Rules applied to every measure

- **One population.** Every row of `Fraud Transactions` is a held-out benchmark test transaction, and every measure is a **fixed benchmark figure**. None of them responds to report filters. See [Benchmark filter isolation](#benchmark-filter-isolation).
- **One definition per concept.** Rates, shares and checks reuse the base measures (`True Positives`, `Total Test Transactions`, …) rather than repeating the logic.
- **Ratios use `DIVIDE`.** A zero denominator returns blank, never an error and never an invented 0. Counts add `+ 0`, so an empty band shows a count of 0 and a blank rate; it is never hidden and never shown as 0%.
- **Nothing is zero-filled.** The export has no missing values, and the refresh fails if one appears, so no measure needs to treat a blank as 0.
- **No accuracy.** At 0.167% prevalence, a model that flagged nothing would score 99.83% accuracy. Precision, recall, F1, the false-positive and false-negative rates, specificity and PR-AUC are used instead.
- **No credit data and no composite score.** No measure reads credit data or combines model outputs into a new score. The tests check both.

## Formats

| Kind | Format string | Example |
|---|---|---|
| Counts | `#,0` | 56,746 |
| Precision, recall, F1, AUC, rates within a category or band | `0.00%` | 97.26% |
| Prevalence, average score, category share | `0.000%` | 0.167% |
| False positive rate, specificity | `0.0000%` | 0.0035% |
| Shares of a class or of all frauds | `0.0%` | 72.6% |
| Amounts (source amount units; documented as EUR) | `#,0.00` | 88.81 |
| Threshold | `0.00` | 0.35 |

## Benchmark overview

| Measure | Kind | Definition | Denominator / notes | Value |
|---|---|---|---|---|
| `Total Test Transactions` | Base | Row count of held-out test rows | | 56,746 |
| `Actual Fraud Transactions` | Base | Rows with `Actual Class = 1` | Observed label | 95 |
| `Legitimate Transactions` | Base | Rows with `Actual Class = 0` | | 56,651 |
| `Fraud Prevalence` | Derived | Actual fraud ÷ `Total Test Transactions` | All test transactions | 0.167% |
| `Predicted Fraud Transactions` | Base | Rows with `Predicted Class = 1` (score ≥ 0.35) | | 73 |
| `Predicted Legitimate Transactions` | Base | Rows with `Predicted Class = 0` | | 56,673 |
| `Average Fraud Probability` | Base | `AVERAGE(Fraud Probability)` | A model score, not a calibrated loss probability | 0.137% |
| `Average Transaction Amount` | Base | `AVERAGE(Transaction Amount)` | Skewed by a few large amounts | 88.81 |
| `Median Transaction Amount` | Base | `MEDIAN(Transaction Amount)` | Preferred central value | 21.59 |

## Classification performance

| Measure | Kind | Definition | Denominator | Value |
|---|---|---|---|---|
| `True Positives` | Base | Actual 1, predicted 1 | | 71 |
| `False Positives` | Base | Actual 0, predicted 1 (false alarm) | | 2 |
| `True Negatives` | Base | Actual 0, predicted 0 | | 56,649 |
| `False Negatives` | Base | Actual 1, predicted 0 (missed fraud) | | 24 |
| `Precision` | Derived | TP ÷ (TP + FP) | Flagged transactions | 97.26% |
| `Recall` | Derived | TP ÷ (TP + FN) | Actual frauds | 74.74% |
| `F1 Score` | Derived | 2PR ÷ (P + R) | | 84.52% |
| `False Positive Rate` | Derived | FP ÷ (FP + TN) | Actual legitimate transactions | 0.0035% |
| `False Negative Rate` | Derived | FN ÷ (FN + TP) | Actual frauds (equals 1 − recall) | 25.26% |
| `Specificity` | Derived | TN ÷ (TN + FP) | Actual legitimate transactions | 99.9965% |
| `PR-AUC` | Saved | Read from `Fraud Benchmark KPIs[PR-AUC (Average Precision)]` | Threshold-independent | 82.97% |
| `ROC-AUC` | Saved | Read from `Fraud Benchmark KPIs[ROC-AUC]` | Threshold-independent | 97.25% |
| `Decision Threshold` | Saved | `Fraud Model Info[Decision Threshold]` | | 0.35 |
| `Confusion Count` | Derived | TP / FP / FN / TN for the `Confusion Matrix Layout` cell in context | | Matrix cells |
| `Confusion Share of Actual` | Derived | Cell ÷ its actual-class row total | Actual frauds or actual legitimate | TP 74.7% of frauds; FP 0.0035% of legitimate |

PR-AUC and ROC-AUC are read from the saved KPI summary rather than recomputed in DAX. A DAX trapezoid over 56,746 thresholds would be slow, and the reference script has already recomputed both with scikit-learn from the scored rows and checked them against the saved values. The counts, precision, recall, F1 and prevalence are recomputed in DAX and checked against the same file by `Benchmark KPI Check`.

## Risk segmentation

The risk categories are the existing ones and are not changed here: Low < 0.10 ≤ Moderate < 0.35 ≤ High < 0.75 ≤ Very High.

| Measure | Kind | Definition | Value (Low / Moderate / High / Very High) |
|---|---|---|---|
| `Low Risk Transactions` / `Moderate Risk Transactions` / `High Risk Transactions` / `Very High Risk Transactions` | Base | Rows in one category | 56,664 / 9 / 3 / 70 |
| `Transactions by Risk Category` | Axis | Rows for the category the visual groups by | Same as above; total 56,746 |
| `Actual Fraud by Risk Category` | Axis | Actual frauds in the category | 21 / 3 / 2 / 69 |
| `Share of Transactions by Risk Category` | Derived | Category rows ÷ `Total Test Transactions` | 99.855% / 0.016% / 0.005% / 0.123% |
| `Actual Fraud Rate by Risk Category` | Derived | Category frauds ÷ category rows | 0.04% / 33.33% / 66.67% / 98.57% |
| `Share of Actual Fraud by Risk Category` | Derived | Category frauds ÷ `Actual Fraud Transactions` | 22.1% / 3.2% / 2.1% / 72.6% |
| `Average Fraud Score by Risk Category` | Axis | Mean score of the category's rows | 0.013% / 19.95% / 55.27% / 95.99% |

> **Read the High and Moderate rates by their counts.** High holds 3 transactions and Moderate 9. A 66.67% fraud rate in High is 2 transactions. The category ledger always shows the count beside the rate.

## Score distribution

| Measure | Kind | Definition |
|---|---|---|
| `Transactions by Probability Band` | Axis | Rows in the probability band the visual groups by. The 10 bands sum to 56,746. |
| `Actual Fraud Transactions by Probability Band` | Axis | Actual frauds in the band |
| `Predicted Fraud Transactions by Probability Band` | Axis | Flagged rows in the band. Non-zero only from `0.35-<0.50` upwards. |
| `Actual Fraud Rate by Probability Band` | Derived | Band frauds ÷ band rows. Blank for the empty `0.35-<0.50` band. |
| `Transactions by Actual Outcome` | Axis | Rows for the actual (and predicted) outcome the visual groups by |
| `Share of Actual Class by Probability Band` | Derived | Band rows of a class ÷ all rows of that class. With `Actual Outcome` as the legend, each class's 10 bands sum to 100%. |

Expected band values (transactions / actual fraud / flagged):

| Band | Category | Transactions | Fraud | Flagged | Fraud rate |
|---|---|---|---|---|---|
| 0.000-<0.001 | Low | 55,816 | 12 | 0 | 0.02% |
| 0.001-<0.01 | Low | 766 | 3 | 0 | 0.39% |
| 0.01-<0.05 | Low | 70 | 4 | 0 | 5.71% |
| 0.05-<0.10 | Low | 12 | 2 | 0 | 16.67% |
| 0.10-<0.20 | Moderate | 4 | 1 | 0 | 25.00% |
| 0.20-<0.35 | Moderate | 5 | 2 | 0 | 40.00% |
| 0.35-<0.50 | High | 0 | 0 | 0 | (blank) |
| 0.50-<0.75 | High | 3 | 2 | 3 | 66.67% |
| 0.75-<0.90 | Very High | 5 | 5 | 5 | 100.00% |
| 0.90-1.00 | Very High | 65 | 64 | 65 | 98.46% |

## Amount analysis

| Measure | Kind | Definition | Value |
|---|---|---|---|
| `Transactions by Amount Band` | Axis | Rows in the amount band the visual groups by | 11 bands; total 56,746 |
| `Actual Fraud by Amount Band` | Axis | Actual frauds in the band | Highest counts: 1-<5 (26), Under 1 (18) |
| `Actual Fraud Rate by Amount Band` | Derived | Band frauds ÷ band rows | 0.03% (10-<25) to 0.71% (500-<1,000); 0% for 2,500+ (n = 90) |
| `Average Transaction Amount by Outcome` | Axis | Mean amount for the outcome the visual groups by | Fraud 155.43 · Legitimate 88.70 · Total 88.81 |
| `Median Transaction Amount by Outcome` | Axis | Median amount for the outcome the visual groups by | Fraud 12.31 · Legitimate 21.60 · Total 21.59 |

Fraud transactions have a higher mean but a lower median than legitimate ones: many frauds are very small amounts, and a few are large. The amount bands show both effects. The amounts are an association in benchmark data, not a rule for detecting fraud.

## Benchmark filter isolation

The model has 6 connected tables: the fact table `Fraud Transactions` and the 5 dimensions related to it in `semantic_model.json`. Any of them could carry a filter into the fact table:

`Actual Outcome`, `Predicted Outcome`, `Risk Category`, `Probability Band`, `Amount Band`.

The report has no slicers. The measures are nevertheless written so that a slicer, cross-filter, page filter or report filter added later cannot change a benchmark figure without it being visible. The measures fall into three kinds.

| Kind | Measures | Isolation |
|---|---|---|
| **Base** (16) | `Total Test Transactions`, `Actual Fraud Transactions`, `Legitimate Transactions`, `Predicted Fraud Transactions`, `Predicted Legitimate Transactions`, `Average Fraud Probability`, `Average Transaction Amount`, `Median Transaction Amount`, `True Positives`, `False Positives`, `True Negatives`, `False Negatives`, `Low Risk Transactions`, `Moderate Risk Transactions`, `High Risk Transactions`, `Very High Risk Transactions` | `CALCULATE` with 6 explicit `REMOVEFILTERS(...)` arguments, one per connected table, then `'Fraud Transactions'[Evaluation Partition] = "held_out_test"` and the class or category condition. The partition condition is applied **after** the filters are cleared, so it cannot be overridden. |
| **Derived** | All rates, shares, F1, `Confusion Count`, `Confusion Share of Actual`, plus `PR-AUC`, `ROC-AUC` and `Decision Threshold` | Combine only benchmark measures, or read the disconnected `Fraud Benchmark KPIs` / `Fraud Model Info` tables. They never reference a connected table, so the isolation carries through. |
| **Axis** (11) | `Transactions by Risk Category`, `Actual Fraud by Risk Category`, `Average Fraud Score by Risk Category`, `Transactions by Probability Band`, `Actual Fraud Transactions by Probability Band`, `Predicted Fraud Transactions by Probability Band`, `Transactions by Actual Outcome`, `Transactions by Amount Band`, `Actual Fraud by Amount Band`, `Average Transaction Amount by Outcome`, `Median Transaction Amount by Outcome` | See below |

How the axis measures work:

1. Before clearing anything, each measure captures the members of its **declared axes**, but only when the visual groups by that column (`ISINSCOPE`). It reads both the display column and the key column, so a visual can use either.
   - `ISINSCOPE` is true when the column is an axis, legend, matrix row or matrix column of the visual, including the field tooltips of that visual.
   - It is false for a slicer, a page or report filter, a cross-filter from another visual, a drill-through filter and a report-page tooltip.
2. It clears the same 6 tables.
3. It selects `held_out_test`.
4. It re-applies each captured member to the matching fact column with `FILTER(ALL('Fraud Transactions'[col]), NOT InScope || 'Fraud Transactions'[col] = AxisValue)`. An axis that is not in scope is not filtered at all.

| Axis measures | Declared axes |
|---|---|
| "… by Risk Category" | Risk Category, Actual Outcome, Predicted Outcome |
| "… by Probability Band" | Probability Band, Actual Outcome, Predicted Outcome |
| "… by Amount Band" | Amount Band, Actual Outcome, Predicted Outcome |
| `Transactions by Actual Outcome`, "… by Outcome" | Actual Outcome, Predicted Outcome |

Consequences:

- A Risk Category slicer does **not** change the probability-band chart: its 10 bands still sum to 56,746.
- A chart that groups by risk category still splits the rows 56,664 / 9 / 3 / 70.
- On a total row nothing is in scope, so the total is the whole test partition.
- An axis measure placed on a chart grouped by an undeclared column (for example `Transactions by Probability Band` on an amount-band axis) ignores that grouping and repeats the total in every bar. This is intentional: each measure's name states the grouping it serves.

`TREATAS` was considered for step 4. A DAX `IF` cannot return a table, so the "re-apply only when in scope" choice is written as the equivalent `FILTER(ALL(...))` condition. `TREATAS` is used in the validation queries to simulate slicers. This is the same pattern as the Phase 9.6 credit report.

`Confusion Matrix Layout` is a disconnected helper table, so its context is **not** removed. `Confusion Count` needs the layout cell in context to choose TP, FP, FN or TN, and each of those counts is an isolated base measure.

**Why explicit removal.** Under DAX expanded-table semantics, `REMOVEFILTERS('Fraud Transactions')` alone is normally expected to clear filters arriving from the related dimensions too. The explicit list removes any dependence on that subtlety, makes the intent readable, and is checked by tests:

- the tests derive the connected tables from `semantic_model.json` and fail if any base or axis measure omits one, so adding a dimension without updating the measures breaks the build;
- they fail if any measure reads the fact table without the isolation, or if a derived measure references a connected table or a non-benchmark measure;
- they fail if an axis measure re-applies any column outside its declared axes, or uses `VALUES`, `KEEPFILTERS` or `ALLSELECTED`.

**What has not been verified.** The DAX has not been executed. The `ISINSCOPE` behaviour described above, including inside `SUMMARIZECOLUMNS` subtotals in the validation queries, must be confirmed in Power BI Desktop with validation queries 3, 5 and 6.

## Checks and labels

| Measure | Purpose |
|---|---|
| `Benchmark KPI Check` | Returns text starting "Verified: …" when the DAX-recomputed total, actual fraud, TP, FP, TN, FN, precision, recall, F1 and prevalence equal `fraud_kpi_summary.csv` (ratios within 1e-9), otherwise "MISMATCH: …". |
| `Threshold Check` | Confirms the threshold is 0.35 in the model metadata and in the KPI summary, and that the High category starts at it. |
| `Benchmark Scope Note` | Population statement under every page title: "Held-out benchmark test partition: 56,746 transactions (20% stratified split, random_state 42), threshold 0.35. Benchmark evaluation, not live monitoring. These figures ignore every report filter." |
| `Page Filter Notice` | Checks `ISFILTERED` on all 6 connected tables. When any is filtered, it states that benchmark figures ignore the filters and that each distribution chart keeps only its own axis. |
| `Risk Category Colour` | Category hex colour for conditional formatting (Field value). |
| `Probability Band Colour` | Colours each probability-band bar by the risk category it falls in. |

## Not provided, deliberately

- **Accuracy**, because it hides the false negatives under this class imbalance.
- **Expected loss or a currency-weighted loss figure.** The scores are not calibrated loss probabilities, and the model has no loss inputs.
- **Any measure over `Time` or `V1`–`V28`.** These are not loaded.
- **Any filter-responsive ("selection") measure.** A benchmark evaluation of one fixed partition has no segment that a slicer could meaningfully select without redefining the metric.
- **Any measure using credit-risk data,** and any combined credit/fraud score.
