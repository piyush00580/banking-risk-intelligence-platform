# Data model: Credit Risk Dashboard

The model is a star schema in import mode. One fact table holds cleaned credit benchmark loans, surrounded by small dimension tables that supply slicers, labels and sort orders. Three disconnected tables hold the saved model metadata and the confusion-matrix layout. The Power Query code is in [`power_query/`](power_query). [`model/semantic_model.json`](model/semantic_model.json) gives the same structure in machine-readable form, and the tests check the M and DAX files against it.

```
                     Loan Grade   Loan Purpose   Home Ownership   Prior Default   Loan Outcome
                          \            |               |               |             /
     Income Band ──┐       \           |               |               |            /       ┌── Model Partition
     Age Band ─────┤        ▼          ▼               ▼               ▼           ▼        │
     Employment ───┼──────────────────────────  Credit Loans  ─────────────────────────────┼── Risk Tier
     Loan Amount ──┤                      (32,411 rows, fact)                               └── Score Band
     LTI Band ─────┤
     Rate Band ────┘
                                   (no relationships)
                   Credit Model Info   Credit Model Metrics   Confusion Matrix Layout   Credit Measures
```

All 14 relationships are many-to-one, filter in a single direction (dimension → fact), and are active. No relationship links to any fraud table: the report contains none.

## Why `credit_scored.csv`, not the PostgreSQL views

Phase 9.1 produced two credit sources. They describe **different populations**:

| | `credit_scored.csv` (used) | PostgreSQL `loans` table / `vw_credit_*` views |
|---|---|---|
| Rows | 32,411 | 32,576, by the loader's cleaning rules (not queried live; see below) |
| Duplicate rows | 165 removed (notebook rule) | Kept. `src/load_credit_data.py` does not drop duplicates. |
| Ages over 100 | 5 removed | 5 removed |
| Model score, tier, partition | Yes | No |
| Credentials needed | No (local file) | Yes |

The report needs model scores, tiers and the train/test partition on every page, and its portfolio figures must reconcile with the model-performance figures. Only the CSV satisfies both. The PostgreSQL views remain valid for SQL users, but their counts will not match this report and should not be placed beside it. Phase 9.1 also recorded that the views were never applied or live-queried, because no database password was configured. That is still true.

## Fact table: `Credit Loans`

**Grain:** one cleaned credit benchmark loan. **Source:** `data/processed/powerbi/credit_scored.csv`, read unchanged.

| Column | Type | Source column | Null rows | Notes |
|---|---|---|---|---|
| Applicant Age | Whole number | `person_age` | 0 | 20–94 after cleaning |
| Annual Income | Decimal | `person_income` | 0 | Source currency units. Median 55,000; max 2,039,784. |
| Home Ownership Code | Text | `person_home_ownership` | 0 | Key to `Home Ownership` |
| Employment Length (Years) | Decimal | `person_emp_length` | **889** | Null stays null |
| Loan Purpose Code | Text | `loan_intent` | 0 | Key to `Loan Purpose` |
| Loan Grade | Text | `loan_grade` | 0 | Key to `Loan Grade` (A–G) |
| Loan Amount | Decimal | `loan_amnt` | 0 | 500–35,000 |
| Interest Rate (%) | Decimal | `loan_int_rate` | **3,094** | Stored as 11.0 for 11%. Null stays null. |
| Loan-to-Income Ratio | Decimal | `loan_percent_income` | 0 | A fraction (0.17 = 17%), rounded to 2 dp in the source |
| Prior Default Code | Text | `cb_person_default_on_file` | 0 | Y / N |
| Credit History (Years) | Whole number | `cb_person_cred_hist_length` | 0 | |
| Loan Status | Whole number | `loan_status` | 0 | **Observed** outcome, 1 = default |
| Predicted Default Probability | Decimal | `predicted_default_probability` | 0 | Model score in [0, 1] |
| Predicted Class | Whole number | `predicted_class` | 0 | 1 when score ≥ 0.45 |
| Risk Tier | Text | `risk_tier` | 0 | Key to `Risk Tier` |
| Model Partition | Text | `model_partition` | 0 | `train_in_sample` (25,928) / `held_out_test` (6,483) |
| Income / Age / Employment / Loan Amount / Loan-to-Income / Interest Rate / Score Band | Text | Derived in M | 0 | Keys to the band dimensions. Missing inputs give the band "Not recorded". |

**Not loaded:** `credit_dataset_row_id`. No visual needs a row key, and leaving it out keeps the model free of record identifiers.

**Hidden in report view:** all key and code columns, plus `Loan Status`, `Predicted Class`, `Risk Tier` and `Model Partition`. Report authors use the dimension columns instead, so labels and sort orders stay consistent. `Annual Income` and `Loan Amount` stay visible because the range slicers use them.

**Band columns are computed in Power Query, not DAX.** The task asked for "no unnecessary calculated columns". Bands are needed as relationship keys, and computing them in M keeps them out of the DAX layer and in one definition ([`01_Report_Band_Definitions.pq`](power_query/01_Report_Band_Definitions.pq)).

**Refresh-time checks** in [`04_Credit_Loans.pq`](power_query/04_Credit_Loans.pq) fail the refresh, rather than loading inconsistent data, when:

- any export column is missing;
- any `predicted_class` disagrees with score ≥ threshold;
- any `risk_tier` disagrees with the tier rule;
- the partition counts differ from `credit_risk_metadata.json`.

## Dimensions

| Table | Key → fact column | Display column (sorted by) | Rows |
|---|---|---|---|
| Loan Grade | Loan Grade | Loan Grade (Grade Order) | A–G |
| Loan Purpose | Loan Purpose Code | Loan Purpose (Purpose Order) | Debt consolidation, Education, Home improvement, Medical, Personal, Venture |
| Home Ownership | Home Ownership Code | Home Ownership (Ownership Order) | Rent, Mortgage, Own, Other |
| Prior Default | Prior Default Code | Prior Default on File | No prior default, Prior default on file |
| Loan Outcome | Loan Status | Outcome (Outcome Order) | Non-default, Default |
| Model Partition | Model Partition Key | Population (Population Order) | Held-out test, Training (in-sample) |
| Risk Tier | Risk Tier | Risk Tier / Tier Short Name (Tier Order) | 3 tiers with Lower Bound, Upper Bound, Score Rule, Tier Colour |
| Income Band | Income Band | Income Band (Band Order) | Under 25k, 25k-<50k, 50k-<100k, 100k+, Not recorded |
| Age Band | Age Band | (Band Order) | Under 25, 25-34, 35-44, 45-54, 55+, Not recorded |
| Employment Band | Employment Band | (Band Order) | Under 1 year, 1-2, 3-5, 6-9, 10+ years, Not recorded |
| Loan Amount Band | Loan Amount Band | (Band Order) | Under 5k, 5k-<10k, 10k-<15k, 15k-<20k, 20k+, Not recorded |
| Loan-to-Income Band | Loan-to-Income Band | (Band Order) | Under 10%, 10%-<20%, 20%-<30%, 30%-<40%, 40%+, Not recorded |
| Interest Rate Band | Interest Rate Band | (Band Order) | Under 8%, 8%-<11%, 11%-<14%, 14%-<17%, 17%+, Not recorded |
| Score Band | Score Band | (Band Order) | 20 bands, 0.00-0.05 … 0.95-1.00, each with its Tier of Band |

Bands are half-open, `[lower, upper)`, so a value on an edge belongs to the higher band. Income and age bands match the Phase 9.1 SQL view `vw_credit_risk_by_customer_segment`, except that the SQL view labels missing values "Unknown" where this model uses "Not recorded". Score bands are 0.05 wide so that 0.15 and 0.45 fall on band edges. Each score band therefore lies inside one tier, and the histogram can be coloured by tier without misrepresenting any bar.

## Disconnected tables

| Table | Source | Content |
|---|---|---|
| Credit Model Info | `models/credit_risk_metadata.json` | One row: model name and version, decision threshold 0.45, default threshold 0.50, selection criterion, train/test/total records, prevalence, created timestamp. **The refresh fails unless the saved threshold is 0.45.** |
| Credit Model Metrics | `models/credit_risk_metadata.json` | Long table of the saved held-out metrics (ROC-AUC, PR-AUC, precision, recall, F1, TP, FP, FN, TN) at both stored settings: selected 0.45 and default 0.50. |
| Confusion Matrix Layout | Literal in M | Four cells (TP, FN, FP, TN) with actual and predicted labels for the matrix visual. |
| Credit Measures | Empty table in M | Home for all measures. Hide its single column. |

## Three populations, kept apart

| Population | Rows | Where it is used | How it is kept separate |
|---|---|---|---|
| Overall portfolio | 32,411 (both partitions) | Pages 1–3: composition, observed default patterns, segmentation | Default rates use **observed** `loan_status`, which is valid on every row. |
| Training / in-sample | 25,928 | Page 3, only as a labelled comparison series | `In-sample Default Rate (Filtered)`; the `Population` legend |
| Held-out test | 6,483 | Page 4 (all model performance) | `HO …` measures remove every filter and select `held_out_test`; no slicers on that page |

Model scores and tiers on training rows are **in-sample**: the model saw those outcomes. They are fine for describing how the model segments the portfolio, but they are never used to assess the model.

## Data limitations and inconsistencies found

1. **Missing interest rates: 3,094 rows (9.5%).** The share missing is similar across grades, at 7.8–11.2%. These rows are excluded from rate averages and shown as an explicit "Not recorded" interest band. Their default rate is 20.72%, close to the portfolio rate.
2. **Missing employment length: 889 rows.** This includes 2 values masked during cleaning because they exceeded the applicant's age. Shown as "Not recorded". These rows have a 31.72% default rate, higher than any recorded band, so missingness here may itself be informative.
3. **`loan_percent_income` vs `loan_amnt / person_income`.** The source ratio is rounded to 2 dp, and 428 rows differ from the recomputed ratio by more than 0.005 (at most 0.09). The report uses the source field unchanged, because it is the model feature and the value the Phase 9.1 SQL view exposes.
4. **Currency is not stated** in the source dataset. Amounts and incomes are shown in "source currency units" without a currency symbol.
5. **Skewed income.** The mean is 65,898 against a median of 55,000, with a maximum of 2,039,784. The report shows the median beside the mean, and uses income bands rather than raw income on charts.
6. **Small segments.** Grade G has 64 loans, home ownership "Other" 106 and age 55+ 154. Their rates are volatile, so tooltips always show the loan count beside a rate.
7. **PostgreSQL population differs** from the CSV: duplicates are kept there (see the comparison table above).
8. **Benchmark data, not a live portfolio.** There are no dates, so no trend or vintage analysis is possible, and nothing here is live monitoring.
