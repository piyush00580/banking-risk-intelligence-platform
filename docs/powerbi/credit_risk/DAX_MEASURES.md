# DAX measures: Credit Risk Dashboard

[`dax/credit_measures.dax`](dax/credit_measures.dax) is the single source of the measure code. This page explains what each measure means, what its denominator is, and how it responds to filters. All measures live in the hidden-column table `Credit Measures`, grouped into five display folders.

The expected value of each measure on the unfiltered model is in [`validation/expected_measure_values.json`](validation/expected_measure_values.json). The Python script `src/build_powerbi_credit_reference.py` computes those values independently of Power BI.

## Rules applied to every measure

- **One definition per concept.** Shares, tier rates and labels reuse the base measures (`Total Loans`, `Default Rate`, …) rather than repeating the logic.
- **Ratios use `DIVIDE`.** A missing denominator returns blank, never an error and never an invented 0. A segment that has loans but no defaults returns **0%**: the numerator is wrapped in `COALESCE(…, 0)` while the denominator stays a real count.
- **Missing values are skipped, not zeroed.** `AVERAGE` and `COUNT` ignore blanks. The 3,094 missing interest rates and 889 missing employment lengths therefore drop out of averages. `Interest Rate Coverage` and `Interest Rate Coverage Note` show how many were excluded.
- **Population scope is part of the name.**

  | Name pattern | Population | Responds to report filters? |
  |---|---|---|
  | No prefix | Rows in the current filter context (the whole 32,411-row portfolio when unfiltered) | Yes |
  | `HO …` | Always the 6,483 `held_out_test` rows | **No.** The measure explicitly removes filters from `Credit Loans` and from each of the 14 connected dimensions. See [Held-out filter isolation](#held-out-filter-isolation). |
  | `… (Filtered)` | Held-out or in-sample rows that also match the current slicers | Yes, and the name says so |

- **No fraud data and no composite score.** No measure reads fraud data or combines model outputs into a new score. The tests check both.

## Formats

| Kind | Format string | Example |
|---|---|---|
| Counts | `#,0` | 32,411 |
| Amounts and income (source currency units; the dataset names no currency) | `#,0` | 310,937,900 |
| Default rates, precision, recall, F1, AUC | `0.00%` | 21.87% |
| Shares and coverage | `0.0%` | 90.5% |
| Percentage-point gap | `+0.0%;-0.0%;0.0%` | +4.3% |
| Threshold | `0.00` | 0.45 |
| Years | `0.0` | 4.8 |

Amounts use `#,0` in tables and tooltips. On KPI cards, set display units to **Millions**, so the card shows 310.9M. Label the card "Loan exposure (source currency)".

## Portfolio (filter-responsive)

| Measure | Definition | Denominator / notes | Unfiltered value |
|---|---|---|---|
| `Total Loans` | `COUNTROWS('Credit Loans')` | | 32,411 |
| `Total Loan Amount` | `SUM(Loan Amount)` | Loan exposure | 310,937,900 |
| `Average Loan Amount` | `AVERAGE(Loan Amount)` | Per loan | 9,593.59 |
| `Labelled Loans` | `COUNT(Loan Status)` | Loans with an observed outcome. Default-rate denominator. | 32,411 |
| `Defaulted Loans` | Loans with `Loan Status = 1` (`KEEPFILTERS`) | | 7,089 |
| `Non-defaulted Loans` | Loans with `Loan Status = 0` | | 25,322 |
| `Default Rate` | `DIVIDE(COALESCE(Defaulted, 0), Labelled Loans)` | Observed outcomes, not predictions | 21.87% |
| `Defaulted Loan Amount` | Loan amount where `Loan Status = 1` | Used in tooltips | 76,968,675 |
| `Average Interest Rate` | `AVERAGE(Interest Rate (%)) / 100` | Over the 29,317 loans with a recorded rate | 11.02% |
| `Loans with Interest Rate` | `COUNT(Interest Rate (%))` | | 29,317 |
| `Interest Rate Coverage` | Loans with a rate ÷ `Total Loans` | | 90.5% |
| `Average Annual Income` | `AVERAGE(Annual Income)` | Skewed: maximum 2,039,784 | 65,898 |
| `Median Annual Income` | `MEDIAN(Annual Income)` | Preferred central value | 55,000 |
| `Average Loan-to-Income Ratio` | `AVERAGE(Loan-to-Income Ratio)` | Source `loan_percent_income`, not recomputed | 17.0% |
| `Share of Loans` | Loans ÷ loans under `ALLSELECTED()` | Share within the current slicer selection | 100% |
| `Share of Loan Amount` | Amount ÷ amount under `ALLSELECTED()` | | 100% |

## Risk analysis

| Measure | Definition | Notes |
|---|---|---|
| `Selection Default Rate` | `Default Rate` under `ALLSELECTED()` | Reference line on segment charts. Equals the portfolio rate when nothing is sliced. |
| `Default Rate vs Selection` | Segment rate − selection rate | Percentage points. Blank when the segment has no loans. |
| `Average Employment Length` | `AVERAGE(Employment Length (Years))` | Over recorded values only. 4.8 years unfiltered. |

## Segmentation (risk tiers)

The tier rules are the existing ones and are not changed here:

| Tier | Rule |
|---|---|
| Tier 1 (Prime) | score < 0.15 |
| Tier 2 (Moderate) | 0.15 ≤ score < 0.45 |
| Tier 3 (High Default Risk) | score ≥ 0.45 |

| Measure | Definition | Unfiltered value (all 32,411 rows) |
|---|---|---|
| `Tier 1 Loans` / `Tier 2 Loans` / `Tier 3 Loans` | `Total Loans` for one tier | 22,715 / 4,299 / 5,397 |
| `Tier 1 Share` / `Tier 2 Share` / `Tier 3 Share` | Tier loans ÷ `Total Loans` | 70.1% / 13.3% / 16.7% |
| `Tier 1 Default Rate` / `Tier 2 Default Rate` / `Tier 3 Default Rate` | `Default Rate` for one tier | 3.71% / 23.45% / 97.07%. See the warning below. |
| `Tier Mix within Row` | Loans ÷ loans across all tiers in the row (`ALLSELECTED('Risk Tier')`) | For the grade × tier matrix |
| `Average Predicted Default Probability` | `AVERAGE(Predicted Default Probability)` | 21.88%. Mixes in-sample and held-out scores. |
| `Held-out Default Rate (Filtered)` | `Default Rate` on held-out rows in context | Tier 1 / 2 / 3: 4.33% / 21.85% / 95.55% |
| `In-sample Default Rate (Filtered)` | `Default Rate` on training rows in context | Tier 1 / 2 / 3: 3.55% / 23.85% / 97.45% |

> **Read tier default rates by population.** On the 25,928 training rows the model saw the outcomes, so Tier 3's in-sample default rate (97.45%) flatters the model compared with held-out (95.55%). The segmentation page therefore splits tier default rates by `Model Partition`, and the model-assessment figures come only from held-out rows.

## Model performance (held-out; ignores every filter)

| Measure | Definition | Value | Verified against |
|---|---|---|---|
| `HO Applicants` | Held-out row count | 6,483 | metadata `test_records` |
| `HO Observed Defaults` | Held-out rows with `Loan Status = 1` | 1,418 | Phase 9.3 snapshot |
| `HO Observed Default Rate` | ÷ `HO Applicants` | 21.87% | Phase 9.3 snapshot |
| `HO Mean Predicted Default Probability` | Mean held-out score | 21.94% | Phase 9.3 snapshot |
| `HO True Positives` | Actual 1, predicted 1 | 1,031 | metadata |
| `HO False Positives` | Actual 0, predicted 1 | 48 | metadata |
| `HO False Negatives` | Actual 1, predicted 0 | 387 | metadata |
| `HO True Negatives` | Actual 0, predicted 0 | 5,017 | metadata |
| `HO Precision` | TP ÷ (TP + FP) | 95.55% | metadata `precision` 0.9555 |
| `HO Recall` | TP ÷ (TP + FN) | 72.71% | metadata `recall` 0.7271 |
| `HO F1 Score` | 2PR ÷ (P + R) | 82.58% | metadata `f1_score` 0.8258 |
| `HO ROC-AUC` | Read from `Credit Model Metrics` | 94.09% | Recomputed in Python: 0.94088 |
| `HO PR-AUC` | Read from `Credit Model Metrics` (average precision) | 89.55% | Recomputed in Python: 0.89548 |
| `Decision Threshold` | `Credit Model Info[Decision Threshold]` | 0.45 | metadata |
| `Saved Metric Value` | The saved metric for the `Metric` and `Threshold Setting` in context | | Threshold-comparison matrix |
| `Saved Metric Display` | `Saved Metric Value` formatted as a percentage or count | | Threshold-comparison matrix |
| `HO Confusion Count` | TP / FP / FN / TN for the `Confusion Matrix Layout` cell in context | | Confusion matrix |
| `HO Confusion Share of Actual` | Cell ÷ its actual-outcome row total | TP 72.7% of defaults; TN 99.1% of non-defaults | |
| `HO Loans in Score Band` | Held-out loans for the score band, tier and outcome the visual **groups by** (`ISINSCOPE`). Slicers on any connected table are ignored. | 20 bands sum to 6,483 | |
| `HO Default Rate in Score Band` | Held-out defaults ÷ held-out loans, with the same axis rule | | |

ROC-AUC and PR-AUC are read from the saved metadata rather than recomputed in DAX. A DAX trapezoid over thousands of thresholds would be slow, and the reference script has already recomputed both from the held-out rows. Precision, recall, F1 and the confusion matrix are recomputed in DAX and checked against the metadata by `HO Metrics Check`.

## Held-out filter isolation

The model has 15 connected tables: the fact table `Credit Loans` and the 14 dimensions related to it in `semantic_model.json`. Any of them can carry a filter into the fact table:

`Loan Grade`, `Loan Purpose`, `Home Ownership`, `Prior Default`, `Loan Outcome`, `Model Partition`, `Risk Tier`, `Income Band`, `Age Band`, `Employment Band`, `Loan Amount Band`, `Loan-to-Income Band`, `Interest Rate Band`, `Score Band`.

The held-out measures handle those filters in three ways.

| Kind | Measures | Isolation |
|---|---|---|
| **Aggregate base** | `HO Applicants`, `HO Observed Defaults`, `HO Mean Predicted Default Probability`, `HO True Positives`, `HO False Positives`, `HO False Negatives`, `HO True Negatives` | `CALCULATE` with 15 explicit `REMOVEFILTERS(...)` arguments, one per connected table, then `'Credit Loans'[Model Partition] = "held_out_test"` (and the status or class condition). The partition condition is applied **after** the filters are cleared, so it cannot be overridden. |
| **Derived** | `HO Observed Default Rate`, `HO Precision`, `HO Recall`, `HO F1 Score`, `HO Confusion Count`, `HO Confusion Share of Actual`, plus `HO ROC-AUC`, `HO PR-AUC`, `Decision Threshold`, `Saved Metric Value`, `Saved Metric Display` | Combine only isolated base measures, or read the disconnected metadata tables (`Credit Model Metrics`, `Credit Model Info`). They never reference a connected table, so the isolation carries through. |
| **Visual-axis** | `HO Loans in Score Band`, `HO Default Rate in Score Band` | See below |

How the two visual-axis measures work:

1. Before clearing anything, they capture the score band, risk tier and outcome, but only when the visual groups by that column (`ISINSCOPE`). `ISINSCOPE` is true for an axis, legend or matrix row, and false for a slicer, page filter or cross-filter.
2. They clear the same 15 tables.
3. They select `held_out_test`.
4. They re-apply each captured member to the matching fact column with `FILTER(ALL('Credit Loans'[col]), NOT InScope || 'Credit Loans'[col] = AxisValue)`. An axis that is not in scope is not filtered at all.

A Risk Tier slicer therefore does **not** change the score histogram: the 20 bands still sum to 6,483. A chart that groups by tier still splits the held-out rows by tier (4,530 / 874 / 1,079). On the matrix total row nothing is in scope, so the total is 6,483.

`TREATAS` was considered for step 4. A DAX `IF` cannot return a table, so the "re-apply only when in scope" choice is written as the equivalent `FILTER(ALL(...))` condition. `TREATAS` is used in the validation queries to simulate slicers.

`Confusion Matrix Layout` is a disconnected helper table, so its filters are **not** removed. `HO Confusion Count` needs the layout cell in context to choose TP, FP, FN or TN, and each of those counts is an isolated base measure.

**Why explicit removal.** DAX expanded-table semantics mean `REMOVEFILTERS('Credit Loans')` alone is normally expected to clear filters from related dimensions too. The explicit list removes any dependence on that subtlety, makes the intent readable, and is checked by tests. A test derives the connected tables from `semantic_model.json` and fails if any held-out base or axis measure omits one, so adding a new dimension to the model without updating these measures breaks the build.

The page design keeps the model-performance page free of slicers anyway ([REPORT_PAGES.md](REPORT_PAGES.md) §4). The isolation does not depend on that.

## Checks and labels

| Measure | Purpose |
|---|---|
| `HO Metrics Check` | Returns text starting "Verified: …" when the DAX-recomputed TP, FP, FN, TN, precision, recall and F1 equal `credit_risk_metadata.json`, otherwise "MISMATCH: …". Shown on the model page. |
| `Tier Rule Check` | Confirms Tier 3 starts at the saved decision threshold. |
| `Portfolio Rows (All)` | 32,411, ignoring all filters. |
| `Filter Context Label` | Subtitle, e.g. "Showing 6,436 of 32,411 cleaned benchmark loans (filtered)". |
| `Interest Rate Coverage Note` | "29,317 of 32,411 loans have a recorded interest rate; the other 3,094 are excluded from rate averages, not counted as 0%." |
| `Held-out Scope Note` | Population statement for the model page. |
| `Page Filter Notice` | Checks `ISFILTERED` on all 15 connected tables, including `Score Band`, `Loan Outcome` and `Risk Tier`. When any is filtered, it states that held-out metrics and the confusion matrix ignore those filters, and that the held-out score chart keeps only its own axis. |
| `Risk Tier Colour` | Tier hex colour for conditional formatting ("Field value"). |
| `Score Band Colour` | Colours each score-histogram bar by the tier it falls in. |

## Not provided, deliberately

- **Accuracy.** With a 21.87% base rate, accuracy hides the false negatives, so precision, recall, F1 and PR-AUC are used instead.
- **"Expected loss" or a currency-weighted loss figure.** The model predicts default probability only. It has no loss-given-default or exposure-at-default inputs.
- **Any measure using fraud data,** and any combined credit/fraud score.
