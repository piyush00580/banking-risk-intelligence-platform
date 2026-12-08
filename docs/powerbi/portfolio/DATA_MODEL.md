# Portfolio Intelligence — Data Model (Phase 9.8)

The combined semantic model **composes** the Phase 9.6 credit model and the Phase 9.7 fraud model into one Power BI project. Each domain keeps its own fact table, dimensions, Power Query integrity checks, measures and population rules. The model adds three small tables that are not related to anything.

`model/semantic_model.json` is the machine-readable specification. `src/build_powerbi_portfolio_pbip.py` reads it, together with the unchanged Phase 9.6 and 9.7 sources, and writes the TMDL model in `pbip/BRI_Portfolio_Intelligence.SemanticModel/`.

## Object counts

| | Credit (Phase 9.6) | Fraud (Phase 9.7) | Shared (Phase 9.8) | Model |
|---|---|---|---|---|
| Tables | 19 | 10 | 3 | **32** |
| Measures | 61 | 51 | 8 | **120** |
| Relationships | 14 | 5 | 0 | **19** |
| Parameters and helper expressions (not loaded) | 4 | 4 | 0 | 8 |

Power BI Desktop 2.160.1151.0 reported the same counts after loading the project (`validation/desktop_run/desktop_results.json`).

## Domain isolation

```
 CREDIT (unchanged Phase 9.6)                 FRAUD (unchanged Phase 9.7)
 14 dimensions ──1:*──▶ Credit Loans          5 dimensions ──1:*──▶ Fraud Transactions
 Credit Model Info · Credit Model Metrics     Fraud Model Info · Fraud Benchmark KPIs
 Credit Confusion Matrix Layout               Fraud Confusion Matrix Layout
 Credit Measures (61)                         Fraud Measures (51)

                 ✕  no relationship between the two sides  ✕

 SHARED (Phase 9.8, disconnected):  Risk Domain (2 rows) · Comparison Metric (15 rows) · Portfolio Measures (8)
```

- **No shared fact table.** Loan applications and card transactions are different units with different targets, so no table holds both.
- **No cross-domain relationship.** `semantic_model.json` lists `"cross_domain_relationships": []`. The generator stops with a build error if any relationship joins tables of different domains.
- **No relationship on the shared tables.** `Risk Domain` and `Comparison Metric` are descriptive axes. They filter no fact table.
- **All 19 relationships are inherited** from their own domain model: many-to-one, single direction (the dimension filters the fact table), and active. None is bidirectional; the TMDL contains no `crossFilteringBehavior` line.
- **Run-time proof.** `[Domain Isolation Check]` filters every fraud dimension at once and confirms that the 32,411 credit rows are unchanged, and the reverse. It also confirms that the shared axis tables filter neither fact table, and that each domain's own filter still works (the control). In Power BI Desktop it returned "Verified: no filter path joins the credit and fraud tables (32,411 credit rows and 56,746 fraud rows are unchanged by the other domain's filters)".

## Tables

### Credit domain (19 tables, from Phase 9.6)

| Table | Role | Grain / purpose |
|---|---|---|
| `Credit Loans` | fact | One row per cleaned loan application (32,411): both partitions, with partition key |
| `Loan Grade`, `Loan Purpose`, `Home Ownership`, `Prior Default`, `Loan Outcome`, `Model Partition`, `Risk Tier` | dimension | Categorical attributes; `Model Partition` separates `held_out_test` (6,483) from `train_in_sample` (25,928) |
| `Income Band`, `Age Band`, `Employment Band`, `Loan Amount Band`, `Loan-to-Income Band`, `Interest Rate Band`, `Score Band` | dimension | Band dimensions built by `fnCreditBandDimension` from `Credit Report Band Definitions` |
| `Credit Model Info` | disconnected | Saved threshold 0.45 and partition counts from `models/credit_risk_metadata.json` |
| `Credit Model Metrics` | disconnected | Saved held-out metrics (ROC-AUC 0.9409, PR-AUC 0.8955, four decimals) |
| `Credit Confusion Matrix Layout` | disconnected | 2×2 grid for the confusion-matrix visual (renamed, see below) |
| `Credit Measures` | measures | Home of the 61 Phase 9.6 measures |

### Fraud domain (10 tables, from Phase 9.7)

| Table | Role | Grain / purpose |
|---|---|---|
| `Fraud Transactions` | fact | One row per held-out test transaction (56,746); training and validation rows are not in the export |
| `Actual Outcome`, `Predicted Outcome`, `Risk Category`, `Probability Band`, `Amount Band` | dimension | Outcome, category and band dimensions |
| `Fraud Model Info` | disconnected | Saved threshold 0.35 and partition counts |
| `Fraud Benchmark KPIs` | disconnected | `fraud_kpi_summary.csv` (one row) |
| `Fraud Confusion Matrix Layout` | disconnected | 2×2 grid for the confusion-matrix visual (renamed, see below) |
| `Fraud Measures` | measures | Home of the 51 Phase 9.7 measures |

### Shared (3 tables, new in Phase 9.8)

| Table | Rows | Columns | Purpose |
|---|---|---|---|
| `Risk Domain` | 2 (credit, fraud) | Domain Key*, Domain, Domain Order*, Prediction Target, Unit of Analysis, Positive Class, Evaluation Population, Threshold Selection, False Positive Meaning, False Negative Meaning, Source Files | Descriptive context for each domain. **Text only, with no figures:** every number in the report comes from a measure. `Domain` sorts by `Domain Order`. |
| `Comparison Metric` | 15 | Metric Key*, Metric, Metric Order*, Metric Group, Display Format*, Definition | Rows of the cross-domain matrix, in display order, with each metric's format and definition (tooltip). `Metric` sorts by `Metric Order`. |
| `Portfolio Measures` | — | (measure table)* | Home of the 8 new measures |

\* hidden column.

Both shared tables are created with `#table` in `power_query/01_Risk_Domain.pq` and `02_Comparison_Metric.pq`. They read no file.

**Why they are justified.** The cross-domain page needs one matrix with metrics as rows and domains as columns. A disconnected axis lets `[Domain Metric Value]` call the right domain's own validated measure for each cell. No figure is copied or re-derived, and no relationship is needed.

## Renames (name collisions only)

One Power BI model cannot hold two objects with the same name. Five names exist in both domain models. Only these five are renamed, with a domain prefix:

| Kind | Phase 9.6 / 9.7 name | Credit name | Fraud name |
|---|---|---|---|
| Query (not loaded) | `Report Band Definitions` | `Credit Report Band Definitions` | `Fraud Report Band Definitions` |
| Function (not loaded) | `fnBandDimension` | `fnCreditBandDimension` | `fnFraudBandDimension` |
| Table | `Confusion Matrix Layout` | `Credit Confusion Matrix Layout` | `Fraud Confusion Matrix Layout` |
| Measure | `[Decision Threshold]` | `[Credit Decision Threshold]` | `[Fraud Decision Threshold]` |
| Measure | `[Page Filter Notice]` | `[Credit Page Filter Notice]` | `[Fraud Page Filter Notice]` |

The generator applies the renames to the M code, measure bodies, descriptions and validation queries. It is careful to leave column references alone: `'Credit Model Info'[Decision Threshold]` is a column, not the renamed measure. The Phase 9.6 and 9.7 source files are **not modified**. A test confirms that every reused measure body equals its source after these renames, and is otherwise identical.

## Population rules

| Domain | Rows loaded | Population shown | How it is enforced |
|---|---|---|---|
| Credit | 32,411 (both partitions) | **6,483 held-out applications** | The `HO …` measures (Phase 9.6) fix the `held_out_test` partition and ignore report filters. The Credit page also has a **locked page filter** `Model Partition[Model Partition Key] = held_out_test`, so its filter-responsive measures (`[Total Loans]`, `[Default Rate]`, …) show the held-out population too. |
| Fraud | 56,746 (test partition only) | **56,746 held-out transactions** | The export contains only the test partition; the Phase 9.7 measures re-check it and ignore report filters. |

- The two populations are **never added**. No measure, visual or document gives a combined population.
- The training partitions are never shown on these pages. The credit in-sample rows remain in the model because the Phase 9.6 model loads them, but no page in this report displays them.

## Refresh behaviour

- **Mode:** Import. A full refresh runs every Phase 9.6 and 9.7 Power Query integrity check against the exports. The refresh stops if a check fails, for example "threshold changed", "partition mismatch" or "KPI mismatch". Do not work around such an error: regenerate the Phase 9.1 export instead.
- **Parameters:** `CreditExportFolder`, `CreditModelMetadataFile`, `FraudExportFolder` and `FraudModelMetadataFile`. Their values come unchanged from the Phase 9.6 and 9.7 `00_Parameters.pq` files, which hold the development machine's checkout path (`C:\Users\Admin\banking-risk-intelligence-platform\…`). On another machine, change all four in Transform data → Manage parameters before the first refresh.
- **Privacy levels / `fastCombine`:** **not used.** In Phase 9.8 the full refresh was run in Power BI Desktop 2.160.1151.0 with privacy levels respected (no `fastCombine` model option). It succeeded with no Formula.Firewall error, so the option stays off (`FAST_COMBINE = False` in the generator, `"fastCombine": false` in `semantic_model.json`).
- **Refresh time:** 115–156 s per full refresh on the development machine (5.9 GB RAM), across three recorded runs.
- **First open:** before the first refresh, Desktop may show "One or more relationships have been modified and need to be refreshed manually". This is expected for a project that has no cached data (`cache.abf` is Git-ignored). Select **Refresh**.
- **No scheduled refresh** is configured, and the report is not published. The data is a fixed benchmark export, not a live feed.

## Data limitations

- Both datasets are **public benchmarks**, not this bank's live portfolio. The report is a benchmark evaluation, not live monitoring.
- Model scores are **rankings**. They are not calibrated probabilities of financial loss, and the report never multiplies them by amounts.
- **Different units:** credit counts loan applications; fraud counts card transactions.
- **Different targets:** credit predicts loan default; fraud predicts a fraudulent transaction.
- **Different prevalences:** 21.87% vs 0.167%.
- **Different threshold methods:** credit uses 5-fold CV F1 on training data; fraud uses a separate validation partition.

For these reasons, metrics are placed side by side for context and never ranked or combined.
