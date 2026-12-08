# Portfolio Intelligence — DAX Measures (Phase 9.8)

The combined model has **120 measures**:

| Home table | Count | Source | Documentation |
|---|---|---|---|
| `Credit Measures` | 61 | `docs/powerbi/credit_risk/dax/credit_measures.dax` (Phase 9.6), reused | [`../credit_risk/DAX_MEASURES.md`](../credit_risk/DAX_MEASURES.md) |
| `Fraud Measures` | 51 | `docs/powerbi/fraud/dax/fraud_measures.dax` (Phase 9.7), reused | [`../fraud/DAX_MEASURES.md`](../fraud/DAX_MEASURES.md) |
| `Portfolio Measures` | 8 | [`dax/portfolio_measures.dax`](dax/portfolio_measures.dax), new | this file |

## Reused measures

The 112 domain measures are copied into the model by `src/build_powerbi_portfolio_pbip.py` from the Phase 9.6 and 9.7 files. Their name, expression, format string, display folder and description are unchanged, with one exception: the two measure names that exist in both domains are renamed.

| Phase 9.6 / 9.7 name | In this model |
|---|---|
| `[Decision Threshold]` | `[Credit Decision Threshold]` (credit), `[Fraud Decision Threshold]` (fraud) |
| `[Page Filter Notice]` | `[Credit Page Filter Notice]` (credit), `[Fraud Page Filter Notice]` (fraud) |

References to the renamed measures and to the renamed `Confusion Matrix Layout` tables are updated to match. Column references with the same text, such as `'Credit Model Info'[Decision Threshold]`, are left as they are. `tests/test_powerbi_portfolio_dashboard.py` checks every reused measure body against its source.

**Filter isolation is inherited.**

- **Credit:** the `HO …` measures fix the held-out partition and ignore report filters.
- **Fraud:** the benchmark measures fix the test partition and ignore report filters.
- **Axis measures:** these re-apply only the visual's own grouping, guarded by `ISINSCOPE`.

**Execution history.** Phase 9.6 and 9.7 delivered these measures without ever running them. Phase 9.8 executed all of them for the first time, in Power BI Desktop 2.160.1151.0. The Phase 9.6 and 9.7 validation queries (20 in total) returned the expected values. These include both filter-isolation tables and the `ISINSCOPE` axis checks. See [VALIDATION.md](VALIDATION.md).

## New measures (`Portfolio Measures`)

| Measure | Folder | Format | Returns | Expected value |
|---|---|---|---|---|
| `[Domain Metric Value]` | Cross-Domain | General | For the **one** `Risk Domain` and **one** `Comparison Metric` in context, the figure from that domain's own measure (table below). **BLANK** when no single domain or metric is in context, such as on a total row or with both domains selected. | e.g. credit × precision = 0.95551…; fraud × precision = 0.97260… |
| `[Domain Metric Display]` | Cross-Domain | General (text) | `FORMAT([Domain Metric Value], 'Comparison Metric'[Display Format])`, so one matrix can show counts, percentages and thresholds side by side. BLANK where the value is BLANK. | "6,483", "21.873%", "0.45", "95.55%" |
| `[Metric Definition]` | Cross-Domain | General (text) | The plain-language definition of the metric in context. Used as the matrix tooltip. | — |
| `[Prevalence Context Note]` | Cross-Domain | General (text) | A sentence stating both prevalences and how many times rarer fraud is. This is a descriptive ratio of two separate rates, not a combined figure. | "Defaults are 21.87% of held-out credit applications; frauds are 0.167% of held-out card transactions, about 131 times rarer. …" |
| `[Credit Population Note]` | Executive Overview | General (text) | The credit population statement | "6,483 held-out loan applications · 1,418 observed defaults · threshold 0.45" |
| `[Fraud Population Note]` | Executive Overview | General (text) | The fraud population statement | "56,746 held-out card transactions · 95 observed frauds · threshold 0.35" |
| `[Portfolio Scope Statement]` | Executive Overview | General (text) | States that the two evaluations are separate, with different units, targets and thresholds, and are never added | "Two separate held-out evaluations: 6,483 loan applications and 56,746 card transactions. …" |
| `[Domain Isolation Check]` | Checks | General (text) | "Verified: …" when the four isolation conditions and both controls listed below hold; otherwise "MISMATCH: …" | "Verified: no filter path joins the credit and fraud tables (32,411 credit rows and 56,746 fraud rows are unchanged by the other domain's filters)" |

`[Domain Isolation Check]` reports "Verified" only when all of the following hold:

1. Filtering every fraud dimension leaves the credit row count unchanged.
2. Filtering every credit dimension leaves the fraud row count unchanged.
3. `Risk Domain` filters neither fact table.
4. `Comparison Metric` filters neither fact table.
5. Control: a credit dimension still filters credit rows.
6. Control: a fraud dimension still filters fraud rows.

### `[Domain Metric Value]` mapping

Each cell calls exactly one domain's measure. The credit and fraud branches never reference each other's measures; a test checks this.

| Metric key | Credit measure | Fraud measure | Format |
|---|---|---|---|
| population | `[HO Applicants]` | `[Total Test Transactions]` | #,0 |
| positives | `[HO Observed Defaults]` | `[Actual Fraud Transactions]` | #,0 |
| prevalence | `[HO Observed Default Rate]` | `[Fraud Prevalence]` | 0.000% |
| threshold | `[Credit Decision Threshold]` | `[Fraud Decision Threshold]` | 0.00 |
| flagged | `[HO True Positives] + [HO False Positives]` | `[Predicted Fraud Transactions]` | #,0 |
| tp / fp / fn / tn | `[HO True Positives]` … `[HO True Negatives]` | `[True Positives]` … `[True Negatives]` | #,0 |
| precision / recall / f1 | `[HO Precision]`, `[HO Recall]`, `[HO F1 Score]` | `[Precision]`, `[Recall]`, `[F1 Score]` | 0.00% |
| roc_auc / pr_auc | `[HO ROC-AUC]`, `[HO PR-AUC]` (saved metadata) | `[ROC-AUC]`, `[PR-AUC]` (KPI summary) | 0.00% |
| pr_auc_baseline | `[HO Observed Default Rate]` | `[Fraud Prevalence]` | 0.000% |

`flagged` for credit adds two counts of the **same** credit population (TP + FP). No measure adds a credit figure to a fraud figure.

## What is deliberately absent

- **No composite or blended risk score.** No measure adds, averages or weights credit and fraud figures.
- **No combined population.** No measure sums the two evaluation populations.
- **No difference or ratio of metrics.** No measure computes, say, fraud precision minus credit precision. Those differences reflect different targets and prevalences, not model quality. The only cross-domain ratio is the prevalence comparison in `[Prevalence Context Note]`, which is stated as context.
- **No calibrated-loss measures.** Scores are rankings, so no measure multiplies them by amounts.

## Tooltips

| Visual | Tooltip |
|---|---|
| Cross-domain matrix (page 4) | `[Metric Definition]`: what the metric measures and what it depends on, for example that PR-AUC's no-skill baseline equals prevalence |
| All other visuals | Power BI's default tooltip: the field and value. No custom tooltip pages. |

## Validation queries

The DAX file ends with validation queries P1–P8 (10 `EVALUATE` statements, because P6 has three parts).

- `tools/Invoke-PortfolioDesktopValidation.ps1` runs them with the 20 Phase 9.6 and 9.7 queries, 30 queries in all.
- `src/verify_powerbi_portfolio_desktop_run.py` compares the results with `validation/expected_measure_values.json`.
- The same queries can be pasted into Desktop's DAX query view.
