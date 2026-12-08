# Portfolio Intelligence Power BI Report (Phase 9.8)

A four-page Power BI report that presents the platform's two risk capabilities together:

- **credit default prediction**, from Phase 9.6;
- **card-fraud detection**, from Phase 9.7.

Each is shown on its own held-out benchmark population and **is never combined with the other**. The report is written for risk leadership and model reviewers.

| Page | Question it answers |
|---|---|
| 1. Executive portfolio overview | What does each capability achieve on its own held-out benchmark? |
| 2. Credit risk intelligence | How does the credit model perform on the 6,483 held-out applications (default distribution, grades, tiers, score distribution, confusion matrix)? |
| 3. Fraud intelligence | How does the fraud model perform on the 56,746 held-out transactions (class separation, risk categories, confusion matrix, false positives and negatives)? |
| 4. Cross-domain analysis | How should the two sets of figures be read side by side: targets, units, populations, prevalence, thresholds and the operational meaning of each error? |

> **What exists.**
>
> - A real Power BI project, `pbip/BRI_Portfolio_Intelligence.pbip`, generated from the Phase 9.6 and 9.7 sources.
> - It has been opened, fully refreshed, queried (30 validation queries) and rendered in **Power BI Desktop 2.160.1151.0** on the development machine. All 54 checks on the query results matched the independent reference values.
> - Complete screenshots of all four rendered pages are in `validation/desktop_run/screenshots/`.
> - **No `.pbix` is included.** Automated Save As could not select the `.pbix` type; the manual steps are in [VALIDATION.md → PBIX](VALIDATION.md#pbix).
>
> See [VALIDATION.md](VALIDATION.md) for exactly what was executed and what still needs a person.

## Contents

| Path | What it is |
|---|---|
| [`pbip/`](pbip) | The Power BI project. `BRI_Portfolio_Intelligence.pbip` opens in Power BI Desktop: the TMDL semantic model is in `.SemanticModel/`, the PBIR report in `.Report/`. **Generated, do not edit by hand.** |
| [`model/semantic_model.json`](model/semantic_model.json) | Composition specification: which Phase 9.6 and 9.7 assets are combined, the five collision renames, the three new tables and the rules |
| [`power_query/`](power_query) | M for the two new disconnected tables (`Risk Domain`, `Comparison Metric`) and the `Portfolio Measures` table |
| [`dax/portfolio_measures.dax`](dax/portfolio_measures.dax) | The 8 new measures, plus validation queries P1–P8 |
| [`DATA_MODEL.md`](DATA_MODEL.md) | Architecture, tables, relationships, domain isolation, population rules, refresh behaviour |
| [`DAX_MEASURES.md`](DAX_MEASURES.md) | Reused and new measures, renames, tooltips |
| [`REPORT_PAGES.md`](REPORT_PAGES.md) | Page-by-page content, fields and design rules |
| [`VALIDATION.md`](VALIDATION.md) | Automated checks, the Power BI Desktop run, screenshots, limitations, outstanding manual checks |
| [`validation/expected_measure_values.json`](validation/expected_measure_values.json) | Independent expected values (aggregates only) |
| [`validation/desktop_validation_queries.json`](validation/desktop_validation_queries.json) | The 30 DAX queries the Desktop run executes |
| [`validation/desktop_run/`](validation/desktop_run) | Results recorded from the real Desktop session, plus screenshots |
| [`tools/`](tools) | `Invoke-PortfolioDesktopValidation.ps1` (runs the Desktop validation) and `PbiWindow.ps1` (window capture helpers) |

Generators and checkers, in `src/`:

| Script | Purpose |
|---|---|
| `build_powerbi_portfolio_pbip.py` | Builds `pbip/` and the query list from the specification and the unchanged Phase 9.6/9.7 sources. Use `--check` to confirm the project is up to date. |
| `build_powerbi_portfolio_reference.py` | Recomputes every expected value from the exports and reconciles it with the metadata, the Phase 9.6/9.7 reference files and generators, and the brief |
| `verify_powerbi_portfolio_desktop_run.py` | Compares `desktop_results.json` with the expected values |

## Architecture in one paragraph

The model composes the Phase 9.6 credit model (19 tables, 61 measures, 14 relationships) and the Phase 9.7 fraud model (10 tables, 51 measures, 5 relationships) unchanged. Only the five object names that would collide in one model are renamed with a domain prefix. The model adds three disconnected tables: `Risk Domain`, `Comparison Metric` and `Portfolio Measures` (8 measures). The result is **32 tables, 120 measures and 19 relationships**. No relationship joins a credit table to a fraud table, and none is bidirectional. The cross-domain matrix calls each domain's own measure for each cell and is blank on totals. Details: [DATA_MODEL.md](DATA_MODEL.md).

## Source data and populations

| Domain | Files (Phase 9.1 exports, Git-ignored) | Population shown | Positives | Threshold |
|---|---|---|---|---|
| Credit | `data/processed/powerbi/credit_scored.csv`, `credit_dataset_metadata.json`, `models/credit_risk_metadata.json` | 6,483 held-out loan applications (20% stratified split, `random_state` 42) | 1,418 defaults (21.87%) | 0.45, chosen by 5-fold CV F1 on training data |
| Fraud | `data/processed/powerbi/fraud_test_scored.csv`, `fraud_kpi_summary.csv`, `fraud_dataset_metadata.json`, `models/fraud_detection_metadata.json` | 56,746 held-out card transactions (20% of a stratified 64/16/20 split) | 95 frauds (0.167%) | 0.35, chosen on the separate validation partition |

- The populations differ in unit, target, prevalence and threshold method. **They are never added**, and there is **no composite score**.
- These are **benchmark datasets evaluated once, not live monitoring**.
- Model scores rank risk. They are **not calibrated probabilities of financial loss**.
- Nothing was retrained, re-scored or re-thresholded.

## Open and refresh the report

1. **Exports:** make sure the Phase 9.1 exports exist locally. They are Git-ignored; regenerate them if needed, without retraining:
   ```powershell
   python src/export_powerbi_credit_data.py
   python src/export_powerbi_fraud_data.py
   ```
2. **Open the project:** open `docs/powerbi/portfolio/pbip/BRI_Portfolio_Intelligence.pbip` in Power BI Desktop (one instance only on a low-memory machine).
3. **Path parameters (other machines only):** Transform data → Manage parameters, then point `CreditExportFolder`, `CreditModelMetadataFile`, `FraudExportFolder` and `FraudModelMetadataFile` at your checkout. They currently hold the development machine's paths.
4. **Refresh:** select **Refresh**. The project ships without cached data, so Desktop may first say relationships "need to be refreshed manually"; that is expected. A full refresh took 115–156 s on a 5.9 GB machine.
5. **If the refresh stops** with an integrity error (threshold changed, partition mismatch, KPI mismatch, …), regenerate the export. Do not edit the queries.

To run the same refresh, the 30 validation queries and the screenshots automatically, then check the results:

```powershell
powershell -ExecutionPolicy Bypass -File docs\powerbi\portfolio\tools\Invoke-PortfolioDesktopValidation.ps1 -Screenshots
python src/verify_powerbi_portfolio_desktop_run.py
```

## Rebuild after a source change

The PBIP is generated. After changing a Phase 9.6/9.7 asset or a file in this folder:

```powershell
python src/build_powerbi_portfolio_pbip.py            # rewrites pbip/ and the query list
python src/build_powerbi_portfolio_reference.py       # needs the local exports
python -m unittest tests.test_powerbi_portfolio_dashboard
```

Then repeat the Desktop validation above. Saving edits in Desktop writes to the same `pbip/` files. Either port such edits back into the generator, or stop regenerating.

## PBIP and PBIX

- **PBIP:** the `.pbip` project in `pbip/` is the version-controlled artefact. Its `.gitignore` keeps Desktop's `localSettings.json`, `editorSettings.json` and `cache.abf` (which would hold the imported rows) out of Git.
- **PBIX:** not produced. To create one, save a copy from Desktop to the Git-ignored `data/processed/powerbi/` folder, following the steps in [VALIDATION.md → PBIX](VALIDATION.md#pbix). A `.pbix` embeds the imported row-level benchmark records, so it must never be committed.

## Limitations

- Benchmark evaluation only: no live data, no scheduled refresh, no publication to the Power BI service.
- The credit and fraud figures are not comparable as a ranking (page 4 explains why). The report deliberately offers no "overall" figure.
- Fraud `Time` and `V1`–`V28` are not loaded (inherited from Phase 9.7), so there is no time-series or feature analysis.
- The credit model's in-sample rows are loaded (inherited from Phase 9.6) but never shown: page 2 is locked to the held-out partition.
- The path parameters are machine-specific (step 3 above).
