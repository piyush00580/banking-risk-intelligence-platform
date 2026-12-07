# Data model: Fraud Intelligence Dashboard

The model is a small star schema in import mode:

- one fact table holds the held-out benchmark test transactions;
- five small dimensions supply labels, sort orders and colours;
- four disconnected tables hold the saved metadata, the saved KPI summary, the confusion-matrix layout and the measures.

The Power Query code is in [`power_query/`](power_query). [`model/semantic_model.json`](model/semantic_model.json) gives the same structure in machine-readable form, and the tests check the M and DAX files against it.

```
        Actual Outcome      Predicted Outcome      Risk Category
                  \                 |                 /
                   ▼                ▼                ▼
                       Fraud Transactions  (56,746 rows, fact)
                   ▲                                 ▲
                  /                                   \
        Probability Band                          Amount Band

                                (no relationships)
   Fraud Model Info   Fraud Benchmark KPIs   Confusion Matrix Layout   Fraud Measures
```

- All 5 relationships are many-to-one, filter in a single direction (dimension → fact), and are active. There is no bi-directional filtering, because every visual reads the fact through measures.
- No relationship links to any credit-risk table, and the fraud and credit semantic models share no data table. The benchmark has no customer key, so a join to credit data would be invented.

## Sources

| File | Read by | Contents |
|---|---|---|
| `data/processed/powerbi/fraud_test_scored.csv` | `Fraud Transactions` | One row per held-out test transaction: generated row ID, the 30 raw features, `Class`, `fraud_probability`, `predicted_class`, `risk_category`, `decision_threshold`, `evaluation_partition` |
| `data/processed/powerbi/fraud_kpi_summary.csv` | `Fraud Benchmark KPIs` | One row: held-out size, prevalence, TP / FP / TN / FN, precision, recall, F1, PR-AUC, ROC-AUC, threshold |
| `data/processed/powerbi/fraud_dataset_metadata.json` | `Fraud Model Info` | Dataset name, cleaning and partition counts, threshold, export columns, saved KPIs |
| `models/fraud_detection_metadata.json` | `Fraud Model Info` | Model name, version, algorithm, threshold, partition counts, creation time |

All four are produced by existing code (Phase 6 packaging and the Phase 9.1 export). This phase reads them and changes none of them.

## Fact table: `Fraud Transactions`

**Grain:** one held-out benchmark test transaction. **Rows:** 56,746 (95 fraud, 56,651 legitimate), all with `evaluation_partition = held_out_test`.

| Column | Type | Source column | Notes |
|---|---|---|---|
| Transaction Amount | Decimal | `Amount` | Original benchmark amount. The export has no currency field; the source benchmark documents it as EUR. 378 transactions have amount 0, which is a recorded value, not a missing one. |
| Actual Class | Whole number | `Class` | **Observed** label, 1 = fraud. Key to `Actual Outcome`. |
| Fraud Probability | Decimal | `fraud_probability` | Model score in [0, 1]. A ranking score; it is not a calibrated probability of loss. |
| Predicted Class | Whole number | `predicted_class` | 1 when score ≥ 0.35. Key to `Predicted Outcome`. |
| Risk Category Key | Text | `risk_category` | `low` / `moderate` / `high` / `very_high`. Key to `Risk Category`. |
| Evaluation Partition | Text | `evaluation_partition` | Always `held_out_test`. Every benchmark measure selects it explicitly. |
| Probability Band | Text | Derived in M | Key to `Probability Band` |
| Amount Band | Text | Derived in M | Key to `Amount Band` |

All fact columns are hidden in report view. Report authors use the dimension columns and the measures, so labels, sort orders and isolation stay consistent.

**Validated, then not loaded:**

| Column | Why it is not loaded |
|---|---|
| `dataset_row_id` | A generated benchmark row key (`fraud_benchmark_test_row_…`), not a transaction or customer ID. The refresh checks it is unique, then drops it, so the model holds no record identifiers. |
| `Time` | Elapsed seconds within a two-day source recording, not a date or time of day. It is not loaded, so no misleading time-series chart can be built from it. |
| `V1`–`V28` | Anonymised PCA components with no documented business meaning. The refresh checks all 30 raw features are present, numeric and complete; no visual uses them. |
| `decision_threshold` | The same 0.35 on every row. The refresh checks it, and the single value is held in `Fraud Model Info`. |

**Bands are computed in Power Query, not DAX.** Both bands are relationship keys, so computing them in M keeps them out of the DAX layer, in one definition ([`01_Report_Band_Definitions.pq`](power_query/01_Report_Band_Definitions.pq)), and out of calculated columns.

### Refresh-time checks

[`04_Fraud_Transactions.pq`](power_query/04_Fraud_Transactions.pq) fails the refresh, rather than loading inconsistent data, when:

| Check | Error raised |
|---|---|
| The columns are not exactly the documented 37, in order (dataset_row_id, the 30 raw features `Time`, `V1`–`V28`, `Amount`, then 6 model columns) | Export schema changed |
| Any cell is empty, non-numeric where a number is expected, or an error. Nothing is replaced with 0. | Missing or non-numeric values |
| `dataset_row_id` values are not unique | Duplicate row IDs |
| `Class` or `predicted_class` is not 0/1; a probability is outside [0, 1]; an amount is negative or infinite | Invalid values |
| Any row's `decision_threshold` is not the saved 0.35, or `predicted_class` ≠ (probability ≥ 0.35) | Predicted class mismatch |
| Any `risk_category` disagrees with the boundaries 0.10 / 0.35 / 0.75 | Risk category mismatch |
| Any row is not `held_out_test`, or the row or fraud count differs from the metadata (56,746 / 95) | Partition mismatch |
| TP / FP / TN / FN recomputed in M differ from `fraud_kpi_summary.csv` | KPI mismatch |

`Fraud Model Info` fails if either metadata file's threshold is not 0.35, if the two files disagree on the test partition, or if either says the test partition was used for fitting or threshold selection. `Fraud Benchmark KPIs` fails if the KPI file's columns or row count change, or if it describes a different population or threshold.

## Dimensions

| Table | Key → fact column | Display column (sorted by) | Rows | Purpose |
|---|---|---|---|---|
| Actual Outcome | Actual Class | Actual Outcome (Actual Order) | Legitimate, Fraud | The observed label: legends and the actual-vs-predicted split |
| Predicted Outcome | Predicted Class | Predicted Outcome (Predicted Order) | Not flagged, Flagged as fraud | The model decision at 0.35 |
| Risk Category | Risk Category Key | Risk Category (Category Order) | Low, Moderate, High, Very High | The established score groupings, with bounds, rule text and colour |
| Probability Band | Probability Band | Probability Band (Band Order) | 10 bands | Score distribution. Each band records the risk category it belongs to. |
| Amount Band | Amount Band | Amount Band (Band Order) | 11 bands | Transaction amount analysis |

Each dimension has a genuine analytical use on a page. No dimension was created for the PCA features, `Time` or the row ID.

**Risk categories** are the existing ones from `src/fraud_inference.py`, unchanged. The High lower bound is read from the saved threshold.

| Category | Rule | Colour token |
|---|---|---|
| Low | probability < 0.10 | `fraudRiskCategory.low` `#58B483` |
| Moderate | 0.10 ≤ probability < 0.35 | `fraudRiskCategory.moderate` `#CA9740` |
| High | 0.35 ≤ probability < 0.75 | `fraudRiskCategory.high` `#A86018` |
| Very High | probability ≥ 0.75 | `fraudRiskCategory.veryHigh` `#8C2626` |

**Probability bands** are deliberately unequal: `0.000-<0.001`, `0.001-<0.01`, `0.01-<0.05`, `0.05-<0.10`, `0.10-<0.20`, `0.20-<0.35`, `0.35-<0.50`, `0.50-<0.75`, `0.75-<0.90`, `0.90-1.00`.

- Scores are extremely concentrated near 0: the median is 0.00002, and 98.4% of transactions score below 0.001. Equal 0.05-wide bands would put 99.8% of rows (56,652) in the first bar and hide everything else.
- The edges include 0.10, 0.35 and 0.75, so every band lies inside exactly one risk category, and the threshold is a band edge.
- They are the bins already used by the Phase 9.4 fraud workspace, so the report and the React workspace agree.
- Because widths differ, the distribution chart shows counts per labelled band, not a density, and says so in its subtitle.

**Amount bands:** `Under 1`, `1-<5`, `5-<10`, `10-<25`, `25-<50`, `50-<100`, `100-<250`, `250-<500`, `500-<1,000`, `1,000-<2,500`, `2,500+` (open-ended). These are also the Phase 9.4 bins.

A value's band is the number of edges at or below it, so each band includes its lower edge and excludes its upper edge: 0.35 is in `0.35-<0.50`, and an amount of 2,500 is in `2,500+`. The Python reference uses the same rule, and a test compares the edges and labels in both.

## Disconnected tables

| Table | Rows | Used for |
|---|---|---|
| Fraud Model Info | 1 | `Decision Threshold`, scope labels, refresh checks |
| Fraud Benchmark KPIs | 1 | `PR-AUC` and `ROC-AUC`, which are read, not recomputed in DAX; `Benchmark KPI Check` compares the DAX-recomputed counts and ratios with this row |
| Confusion Matrix Layout | 4 | Rows and columns of the confusion-matrix visual. Its context is deliberately kept by `Confusion Count`. |
| Fraud Measures | 0 | Home table for the 51 measures |

## Data limitations

- **Small positive class.** 95 frauds in 56,746 transactions. Rates in thin cells rest on very few cases: the High category has 3 transactions, 2 of them fraud, so its "66.7%" is two transactions. Every rate in the report is shown with its count.
- **One benchmark partition only.** The report evaluates the model on its held-out test split. Training and validation rows are not loaded, so there is no in-sample comparison and no risk of mixing populations.
- **No dates.** `Time` is elapsed seconds over a two-day recording and is not loaded. The report has no trend, seasonality or drift analysis, and none can be built from this data.
- **Anonymised features.** `V1`–`V28` are PCA components. The report assigns them no meaning and does not chart them.
- **Amounts.** The export has no currency field; the source benchmark documents amounts as EUR. 378 transactions have an amount of exactly 0. The amount distribution is skewed (median 21.59, maximum 25,691.16), so the report shows medians beside means.
- **No identities.** The benchmark has no customer, card, merchant or transaction identifier, so no customer-level or merchant-level view is possible. The generated row ID is not loaded.
- **Scores are not calibrated loss probabilities.** Risk categories are score groupings. No expected-loss figure is computed.
- **Benchmark, not live.** The data is the September 2013 European cardholder benchmark, not a bank's live transaction stream, and none of the figures is production monitoring.
- **Independent of credit risk.** The fraud benchmark and the credit benchmark describe different people and outcomes. They are never joined, compared as one score, or combined.
