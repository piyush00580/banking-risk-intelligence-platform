# Fraud Intelligence Power BI Dashboard (Phase 9.7)

A three-page Power BI report evaluating the packaged fraud model on its held-out benchmark test partition:

1. benchmark overview;
2. risk score distribution and segmentation;
3. model performance and evaluation.

It is written for fraud-risk analysts and model reviewers.

> **What exists, and what doesn't.** This folder holds everything needed to build the report in Power BI Desktop:
>
> - Power Query M for every table, with refresh-time integrity checks;
> - DAX for every measure, plus validation queries;
> - the data-model definition and a page-by-page build specification;
> - independently computed expected values to check the result against.
>
> **There is no `.pbix` or `.pbip` file.** Power BI Desktop was not available in the environment that produced this phase. The M and DAX have **not been executed** in Power BI, and no visual, slicer or interaction has been opened or tested there. A report file that was never opened would be unverifiable, so none was generated, and no screenshots exist. Building the report is the manual step below, which takes about 2 hours.

## Contents

| Path | What it is |
|---|---|
| [`power_query/`](power_query) | M code for 2 parameters, 1 band-definition record, 1 helper function and 10 loaded tables, numbered in creation order |
| [`dax/fraud_measures.dax`](dax/fraud_measures.dax) | All 51 measures as a DAX query, plus validation queries 1–6 (query 5 has six parts). Paste into DAX query view. |
| [`model/semantic_model.json`](model/semantic_model.json) | Tables, columns, types, relationships and sort-by columns in machine-readable form |
| [`DATA_MODEL.md`](DATA_MODEL.md) | Star schema, validation rules, what is deliberately not loaded, data limitations |
| [`DAX_MEASURES.md`](DAX_MEASURES.md) | Meaning, denominator, filter behaviour and expected value of every measure |
| [`REPORT_PAGES.md`](REPORT_PAGES.md) | Page-by-page build specification with positions, fields, formatting and interactions |
| [`VALIDATION.md`](VALIDATION.md) | What has been verified automatically, and the checklist for Power BI Desktop |
| [`validation/expected_measure_values.json`](validation/expected_measure_values.json) | Expected value of every measure and breakdown (aggregates only) |
| [`../credit_risk/theme/BRI_Ledger_theme.json`](../credit_risk/theme/BRI_Ledger_theme.json) | The shared BRI Ledger report theme. It is reused as-is, not copied. |
| [`../../design/VISUAL_IDENTITY.md`](../../design/VISUAL_IDENTITY.md) | The BRI Ledger visual identity, including the fraud risk-category ladder added in this phase |

## Purpose and population

The report answers three questions, one per page:

1. **Benchmark overview:** how large is the test partition, how rare is fraud in it, and what did the model flag?
2. **Risk score distribution and segmentation:** how are scores distributed, how do the risk categories divide the transactions, and does the observed fraud rate rise with the score?
3. **Model performance and evaluation:** how many frauds were caught or missed, how many legitimate transactions were wrongly flagged, and what does the 0.35 threshold trade?

There is exactly **one population**: the 56,746-transaction held-out test partition of the ULB/Worldline European cardholder benchmark, from the established stratified 64/16/20 split (`random_state` 42). It contains 95 frauds and 56,651 legitimate transactions. The training (181,584) and validation (45,396) partitions are not in the report: they were used to fit the model and choose the threshold, so scoring them would be in-sample.

The sources are the Phase 9.1 export files `data/processed/powerbi/fraud_test_scored.csv`, `fraud_kpi_summary.csv` and `fraud_dataset_metadata.json`, plus `models/fraud_detection_metadata.json`.

- No credit-risk data is used, and the fraud and credit models share no table or relationship.
- No combined or composite risk score exists anywhere in the report.
- Nothing is retrained, re-scored or re-thresholded.

## Prerequisites

1. Power BI Desktop (current release; DAX query view is required for step 6).
2. The Phase 9.1 fraud export. The export files are Git-ignored, so regenerate them locally if needed:
   ```powershell
   python src/export_powerbi_fraud_data.py          # writes the three export files (no retraining)
   python src/build_powerbi_fraud_reference.py      # verifies the export, refreshes expected values
   ```
   The second command must end with "KPI summary and metadata verified against the scored rows". If it fails, fix the export before building the report.

## Build the report (manual, in Power BI Desktop)

1. **Theme:** blank report → View → Themes → Browse for themes → `docs/powerbi/credit_risk/theme/BRI_Ledger_theme.json`. This is the same file the credit report uses. Then set Canvas settings to 16:9 (1280 × 720).
2. **Parameters:** Transform data → Manage parameters → New. Create `FraudExportFolder` and `FraudModelMetadataFile` (type Text) with your local paths. See `power_query/00_Parameters.pq`.
3. **Queries:** for each file in `power_query/` in numeric order, Home → New source → Blank query → Advanced editor → paste → rename the query exactly as its `// Query:` line says. `09_Dim_Outcomes.pq` and `10_Helper_Tables.pq` each contain two queries; create one blank query per `// Query:` section.
   - Right-click `Report Band Definitions` and `fnBandDimension` → untick **Enable load**.
   - Order matters: `Fraud Model Info` must exist before `Fraud Benchmark KPIs`, `Fraud Transactions`, `Risk Category` and `Probability Band`, because they read the saved threshold and partition counts from it.
4. **Close & Apply.** `Fraud Transactions` should load 56,746 rows. The refresh stops on purpose if the export disagrees with its metadata or KPI summary, for example with "Fraud threshold changed", "Export schema changed", "Predicted class mismatch", "Risk category mismatch", "Partition mismatch" or "KPI mismatch". Do not work around the error: regenerate the export.
5. **Model view:** create the 5 relationships listed in `model/semantic_model.json` (all many-to-one, single direction, dimension → fact).
   - Set the *Sort by column* pairs listed there.
   - Hide every `Fraud Transactions` column and the `(measure table)` column.
   - Mark `Fraud Measures` as the home table for measures.
6. **Measures:** open DAX query view, paste all of `dax/fraud_measures.dax`, and select **Update model with changes** to add the 51 measures. Then set each measure's format string and display folder from the `///` line above it (also listed in `DAX_MEASURES.md`).
7. **Validate before designing:** run the validation `EVALUATE` queries (1–6) in the same file and compare them with `validation/expected_measure_values.json`. [VALIDATION.md](VALIDATION.md) has the checklist.
   - Query 3 must return identical benchmark figures in all eight filter scenarios while its control column changes.
   - Every query 5 total row must be exactly 56,746.
   - Query 4 must start with "Verified" and "Threshold 0.35 matches".
8. **Pages:** build pages 1–3 from [REPORT_PAGES.md](REPORT_PAGES.md). The report has no slicers; set every visual-to-visual interaction to None.
9. **Save as a Power BI project:** File → Save as → *Power BI project (.pbip)* into `docs/powerbi/fraud/report/`. Confirm the generated `.gitignore` keeps `.pbi/cache.abf` and local settings out of Git. Never commit the CSV data: it holds row-level benchmark records.

## Refresh

1. Regenerate the export if the source or model artifact changed: `python src/export_powerbi_fraud_data.py`.
2. Recompute and check the expected values: `python src/build_powerbi_fraud_reference.py`.
3. Power BI Desktop → Home → **Refresh**. The checks in `Fraud Model Info`, `Fraud Benchmark KPIs` and `Fraud Transactions` stop the refresh if the threshold, schema, predicted classes, risk categories, partition counts or KPI summary no longer agree.
4. Re-run the validation queries. Confirm `Benchmark KPI Check` reads "Verified", and re-read the static text boxes on page 3 against the KPI ledger.

Moving the folder only requires changing the two parameters. The report holds no credentials.

## Filter behaviour (summary)

Every figure in this report is a fixed benchmark figure. The report has no slicers, and the measures are written so that adding one later cannot silently change what a figure means.

- **Base measures:** each count, average and median explicitly applies `REMOVEFILTERS` to `Fraud Transactions` and to each of its 5 connected dimensions, then selects the `held_out_test` rows.
- **Derived measures:** precision, recall, F1, rates, shares and the confusion matrix are built only from those base measures or from the disconnected metadata tables.
- **Axis measures:** the "… by Risk Category", "… by Probability Band", "… by Amount Band" and "… by Outcome" measures clear the same tables and keep only the category, band or outcome that their own chart groups by (`ISINSCOPE`). A slicer, page filter or cross-filter never reaches them.
- **Notice:** `Page Filter Notice` checks all 6 connected tables and says on the page when any filter is active.
- **Tooltips:** use field tooltips, not report-page tooltips. A tooltip page receives the hovered item as a filter, which these measures ignore by design. [REPORT_PAGES.md](REPORT_PAGES.md#tooltips) explains why.

[DAX_MEASURES.md](DAX_MEASURES.md#benchmark-filter-isolation) has the details. This has been checked by static tests only: the DAX has not been executed in Power BI.

## Interpreting model performance

- **Fraud prevalence 0.167%:** about 1 transaction in 597 is fraud. Accuracy is not reported, because a model that flagged nothing would already score 99.83%.
- **Precision 97.26%:** of the 73 flagged transactions, 71 were fraud. Only 2 legitimate transactions were wrongly flagged.
- **Recall 74.74%:** of the 95 frauds, 71 were flagged, so **24 were missed**. Missed fraud is direct loss, which is why recall matters.
- **False positive rate 0.0035%:** 2 of 56,651 legitimate transactions were flagged. False positives matter operationally: each one is a declined or held card payment and an investigation for an analyst. At this benchmark's volume the cost is small, but it scales with real volume.
- **F1 84.52%** balances precision and recall. The 0.35 threshold was chosen on the validation partition; the test partition played no part in choosing it.
- **PR-AUC 82.97%** is the most informative ranking measure under this imbalance. **ROC-AUC 97.25%** looks higher because the huge number of true negatives flatters it.
- These are benchmark results on a held-out split of public data. They are not production monitoring, not evidence about any other card portfolio, and the scores are not calibrated loss probabilities.

## Limitations

See [DATA_MODEL.md § Data limitations](DATA_MODEL.md#data-limitations):

- 95 frauds is a small number, so rates in thin categories rest on very few transactions;
- `Time` is elapsed seconds, not a date, so there is no trend or seasonality analysis;
- `V1`–`V28` are anonymised PCA components with no business meaning;
- the amount has no currency field in the export;
- the dataset has no customer, card or merchant identifier;
- the benchmark is one European data set from 2013, not a live portfolio.

In addition, the report itself is unbuilt and untested in Power BI (see the note at the top).
