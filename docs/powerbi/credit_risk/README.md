# Credit Risk Power BI Dashboard (Phase 9.6)

A four-page Power BI report on the credit benchmark portfolio: portfolio overview, credit risk analysis, portfolio segmentation, and held-out model performance. It is designed for credit-risk analysts and senior-management review.

> **What exists, and what doesn't.** This folder holds everything needed to build the report in Power BI Desktop:
>
> - Power Query M for every table, and DAX for every measure;
> - the theme, the data-model definition and a page-by-page build specification;
> - independently computed expected values to check the result against.
>
> **There is no `.pbix` or `.pbip` file yet.** Power BI Desktop, Tabular Editor and pbi-tools were not installed in the environment that produced this phase, so no report could be authored or opened. A report file that was never opened would be unverifiable, so none was generated. The visuals, slicers and interactions described here have **not** been tested in Power BI. Building them is the manual step below, which takes about 2–3 hours.

## Contents

| Path | What it is |
|---|---|
| [`power_query/`](power_query) | M code for 2 parameters, 1 band-definition record, 1 helper function and 19 loaded tables, numbered in creation order |
| [`dax/credit_measures.dax`](dax/credit_measures.dax) | All 61 measures as a DAX query, plus validation queries 1–5 (query 5 has three parts). Paste into DAX query view. |
| [`theme/BRI_Ledger_theme.json`](theme/BRI_Ledger_theme.json) | Report theme. Validated against Microsoft's theme schema. |
| [`model/semantic_model.json`](model/semantic_model.json) | Tables, columns, types, relationships and sort-by columns in machine-readable form |
| [`DATA_MODEL.md`](DATA_MODEL.md) | Star schema, the reasons for the data source choice, populations, data limitations |
| [`DAX_MEASURES.md`](DAX_MEASURES.md) | Meaning, denominator, filter behaviour and expected value of every measure |
| [`REPORT_PAGES.md`](REPORT_PAGES.md) | Page-by-page build specification with positions, fields, formatting and interactions |
| [`VALIDATION.md`](VALIDATION.md) | What has been verified automatically, and the checklist for Power BI Desktop |
| [`validation/expected_measure_values.json`](validation/expected_measure_values.json) | Expected value of every measure and breakdown (aggregates only) |
| [`../../design/VISUAL_IDENTITY.md`](../../design/VISUAL_IDENTITY.md) | The BRI Ledger visual identity (also the Phase 9.9 React foundation) |

## Purpose and populations

The report answers four questions, one per page:

1. **Portfolio overview:** what the portfolio holds and where defaults sit.
2. **Credit risk analysis:** which characteristics are associated with higher observed default rates. These are associations, not causes.
3. **Portfolio segmentation:** how the model's tiers divide the portfolio, and whether they separate observed defaults.
4. **Model performance:** how the saved model performs on the held-out test set.

Three populations are kept apart throughout:

| Population | Rows | Used for |
|---|---|---|
| Overall portfolio | 32,411 | Pages 1–3 (observed outcomes) |
| Training, in-sample | 25,928 | Only as a labelled comparison series on page 3 |
| Held-out test | 6,483 | Page 4. Those measures ignore every filter. |

The single data source is the Phase 9.1 export `data/processed/powerbi/credit_scored.csv`, together with `models/credit_risk_metadata.json`. [DATA_MODEL.md](DATA_MODEL.md) explains why this was chosen over the PostgreSQL views. Fraud data is not used anywhere in this report, and no combined score exists.

## Prerequisites

1. Power BI Desktop (current release; DAX query view is required for step 6).
2. The Phase 9.1 credit export. Both inputs are Git-ignored, so regenerate them locally if needed:
   ```powershell
   python src/export_powerbi_credit_data.py          # writes data/processed/powerbi/credit_scored.csv (no retraining)
   python src/build_powerbi_credit_reference.py      # verifies the export, refreshes expected values
   ```
   The second command must print "confusion and metrics verified against model metadata". If it fails, fix the export before building the report.

## Build the report (manual, in Power BI Desktop)

1. **Theme:** blank report → View → Themes → Browse for themes → `theme/BRI_Ledger_theme.json`. Then View → Page view → set Canvas settings to 16:9 (1280 × 720).
2. **Parameters:** Transform data → Manage parameters → New. Create `CreditExportFolder` and `CreditModelMetadataFile` (type Text) with your local paths. See `power_query/00_Parameters.pq`.
3. **Queries:** for each file in `power_query/` in numeric order, Home → New source → Blank query → Advanced editor → paste → rename the query exactly as its `// Query:` line says. `09_Dim_Categories.pq` and `10_Helper_Tables.pq` each contain several queries; create one blank query per `// Query:` section.
   - Right-click `Report Band Definitions` and `fnBandDimension` → untick **Enable load**.
   - Order matters: `Credit Model Info` must exist before `Credit Loans`, `Risk Tier` and `Score Band`, because they read the saved threshold from it.
4. **Close & Apply.** `Credit Loans` should load 32,411 rows. If the refresh fails with "Predicted class mismatch", "Risk tier mismatch", "Partition mismatch" or "Credit threshold changed", the export and model metadata disagree. Do not work around the error: regenerate the export.
5. **Model view:** create the 14 relationships listed in `model/semantic_model.json` (all many-to-one, single direction, dimension → fact).
   - Set the *Sort by column* pairs listed there.
   - Hide the `Credit Loans` key and code columns, and the `(measure table)` column.
   - Mark `Credit Measures` as the home table for measures.
6. **Measures:** open DAX query view, paste all of `dax/credit_measures.dax`, and select **Update model with changes** to add the 61 measures. Then set each measure's format string and display folder from the `///` line above it (also listed in `DAX_MEASURES.md`).
7. **Validate before designing:** run the validation `EVALUATE` queries (1–4 and 5a–5c) in the same file and compare them with `validation/expected_measure_values.json`. [VALIDATION.md](VALIDATION.md) has the checklist. Query 3 must return identical held-out figures in all eight filter scenarios while its portfolio control column changes, the query 5 totals must be exactly 6,483, and query 4 must start with "Verified".
8. **Pages:** build pages 1–4 and the tooltip page from [REPORT_PAGES.md](REPORT_PAGES.md). Sync slicers across pages 1–3 only. On pages 1–3, set interactions to Filter; on page 4, set them to None.
9. **Save as a Power BI project:** File → Save as → *Power BI project (.pbip)* into `docs/powerbi/credit_risk/report/`. The PBIP format writes text definitions (TMDL and report JSON) that can be reviewed in Git. Its generated `.gitignore` keeps the data cache (`.pbi/cache.abf`) and local settings out of the repository; confirm it does before committing. Never commit the CSV data.

## Refresh

1. Regenerate the export if the source or model artifact changed: `python src/export_powerbi_credit_data.py`.
2. Recompute and check the expected values: `python src/build_powerbi_credit_reference.py`.
3. Power BI Desktop → Home → **Refresh**. The refresh-time checks in `Credit Loans` and `Credit Model Info` stop the refresh if the threshold, tiers, predicted classes or partition counts no longer agree with the saved model.
4. Re-run the validation queries. On page 4, confirm `HO Metrics Check` reads "Verified", and re-read the two static text boxes (4.5 and 4.6) against the threshold-comparison matrix.

Moving the folder only requires changing the two parameters. The report holds no credentials.

## Filter behaviour (summary)

- Pages 1–3: seven synced slicers (grade, purpose, home ownership, annual income range, employment length, loan amount range, risk tier) filter every visual on those pages. A context line states how many of the 32,411 loans are shown.
- Page 4 has no slicers, but the isolation does not depend on that.
  - **Base measures:** every held-out aggregate base measure explicitly applies `REMOVEFILTERS` to `Credit Loans` and to each of its 14 connected dimensions, then selects the `held_out_test` rows.
  - **Derived measures:** precision, recall, F1 and the confusion matrix are built only from those base measures.
  - **Score-distribution measures:** they clear the same tables and keep only the score band, tier or outcome that their own chart groups by (`ISINSCOPE`).
  - A portfolio filter therefore cannot silently redefine the held-out metrics. `Page Filter Notice` checks all 15 connected tables and says so on the page.
  - [DAX_MEASURES.md](DAX_MEASURES.md#held-out-filter-isolation) has the details. This has been checked by static tests only: the DAX has not been executed in Power BI.

## Interpreting model performance

- **Precision 95.55%:** of the 1,079 held-out loans flagged as default (score ≥ 0.45), 1,031 did default.
- **Recall 72.71%:** of the 1,418 held-out loans that defaulted, 1,031 were flagged, so 387 were missed. In credit risk, missed defaults are usually the costlier error.
- **F1 82.58%** balances the two, and was the criterion used to choose 0.45 in cross-validation on the training data.
- **ROC-AUC 94.09%:** the model ranks a random defaulter above a random non-defaulter 94% of the time.
- **PR-AUC 89.55%:** ranking quality focused on the default class. It is more informative than ROC-AUC at a 21.87% base rate.
- These are benchmark results on a held-out split of public data. They are not live performance, not evidence about any other population, and not a fairness or regulatory validation.

## Limitations

See [DATA_MODEL.md § Data limitations](DATA_MODEL.md#data-limitations-and-inconsistencies-found):

- missing interest rates (3,094) and employment lengths (889);
- a rounded loan-to-income field;
- no stated currency;
- skewed income;
- small segments;
- the PostgreSQL population differs from this one;
- no dates.

In addition, the report itself is unbuilt and untested in Power BI (see the note at the top).
