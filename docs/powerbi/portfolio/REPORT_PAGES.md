# Portfolio Intelligence — Report Pages (Phase 9.8)

## Report-wide settings

- **Canvas:** 1280 × 720 on every page, scaled with *Fit to page*.
- **Theme:** BRI Ledger, the Phase 9.6 `BRI_Ledger_theme.json`, byte-identical and registered as a custom theme. The page colour is paper `#F6F2E9`; the area outside the page is paper-sunken `#EFEADF`.
- **Text:** ink `#1B2433` / `#4B5363` / `#62677A`. Georgia for titles and figures; Segoe UI for labels and text. Verified checks use forest `#2F6B4F`.
- **Data colours** (from `docs/design/design_tokens.json`):

  | Role | Colours |
  |---|---|
  | Primary | `#2E5C94` |
  | Outcome / class | non-default and legitimate `#73A9E1`; default and fraud `#A04037` |
  | Risk tiers | `#58B483` / `#B26F19` / `#96372F` |
  | Fraud risk categories | `#58B483` / `#CA9740` / `#A86018` / `#8C2626` |

- **No slicers.** Every visual-to-visual interaction is **None**, so clicking a bar or cell never filters another visual. The fixed benchmark measures ignore filters anyway.
- **Page frame:** every page has a kicker, a serif title, a one-line standfirst, a heavy rule and a source footer. Every footer says the data is a benchmark, not live monitoring.
- **Alt text:** every data visual has alt text.

The generator `src/build_powerbi_portfolio_pbip.py` defines every page (positions, fields, formatting) in code. The sections below describe what each page shows and why. Screenshots of all four pages, rendered in Power BI Desktop, are in `validation/desktop_run/screenshots/`; [VALIDATION.md](VALIDATION.md) lists what each was inspected for.

## Page 1 — Executive portfolio overview

**Question:** what does each risk capability achieve on its own held-out benchmark?

| Area | Content |
|---|---|
| Two columns, credit left and fraud right | **Header:** domain name plus `[Credit Population Note]` / `[Fraud Population Note]`.<br>**Row 1:** population, positives, prevalence, threshold.<br>**Row 2:** precision, recall, F1, ROC-AUC, PR-AUC.<br>**Verification line:** `[HO Metrics Check]` / `[Benchmark KPI Check]`.<br>**"What the model does":** a short text, including what a false positive and a false negative cost in that domain. |
| Bottom band | "Reading the two results together": `[Portfolio Scope Statement]`, a paragraph explaining why the figures are not a ranking, and `[Domain Isolation Check]` |

**Design choice:** the columns are separate panels with identical layouts. There is no total, no "portfolio" KPI and no combined score.

## Page 2 — Credit risk intelligence

**Population:** 6,483 held-out applications, enforced by a locked page filter `Model Partition[Model Partition Key] = held_out_test`. All measures are reused from Phase 9.6.

| Visual | Fields | Notes |
|---|---|---|
| Scope note | `[Held-out Scope Note]` | — |
| 9 KPI cards | `[HO Applicants]`, `[HO Observed Defaults]`, `[HO Observed Default Rate]`, `[Credit Decision Threshold]`, `[HO Precision]`, `[HO Recall]`, `[HO F1 Score]`, `[HO ROC-AUC]`, `[HO PR-AUC]` | — |
| Default distribution (bar) | `Loan Outcome[Outcome]` × `[Total Loans]` | Default 1,418 · Non-default 5,065 |
| Observed default rate by loan grade (column) | `Loan Grade[Loan Grade]` × `[Default Rate]` | A 9.75% … G 100% (16 loans); association, not cause |
| Risk segmentation (table) | Risk tier, score rule, `[Total Loans]`, `[Share of Loans]`, `[Default Rate]` | Tier 1 4,530 · Tier 2 874 · Tier 3 1,079 |
| Confusion matrix (matrix) | `Credit Confusion Matrix Layout` × `[HO Confusion Count]`, `[HO Confusion Share of Actual]` | TP 1,031 · FP 48 · FN 387 · TN 5,017 |
| Held-out score distribution (column) | `Score Band[Score Band]` × `[HO Loans in Score Band]`, coloured by `[Score Band Colour]` (risk tier) | 20 bands, total 6,483 |
| Checks and notices | `[HO Metrics Check]`, `[Tier Rule Check]`, `[Credit Page Filter Notice]` | — |
| "Reading the errors" | Text | What a credit false negative or false positive means, and how the 0.45 threshold was chosen |

## Page 3 — Fraud intelligence

**Population:** 56,746 held-out test transactions. All measures are reused from Phase 9.7 and ignore report filters.

| Visual | Fields | Notes |
|---|---|---|
| Scope note | `[Benchmark Scope Note]` | — |
| 10 KPI cards | transactions, observed frauds, fraud rate, flagged, threshold, precision, recall, F1, ROC-AUC, PR-AUC | — |
| Fraud probability distribution by actual class (clustered column) | `Probability Band` × `[Share of Actual Class by Probability Band]`, series `Actual Outcome` (legitimate `#73A9E1`, fraud `#A04037`) | Each class sums to 100% across bands |
| Risk categories (table) | Category, score rule, transactions, frauds, fraud rate | Low 56,664 · Moderate 9 · High 3 · Very High 70 |
| Confusion matrix (matrix) | `Fraud Confusion Matrix Layout` × `[Confusion Count]`, `[Confusion Share of Actual]` | **TP 71 · FP 2 · FN 24 · TN 56,649** |
| Error cards | `[False Positives]`, `[False Negatives]`, `[False Positive Rate]`, `[False Negative Rate]` | — |
| "False positives and false negatives" | Text | A FP blocks or delays a genuine payment. A FN lets a fraud through. With 95 frauds, one case moves recall by about one point. |
| Checks and notices | `[Benchmark KPI Check]`, `[Threshold Check]`, `[Fraud Page Filter Notice]` | — |

## Page 4 — Cross-domain analysis

**Question:** how should the two sets of figures be read side by side, and why are they not comparable as a ranking?

| Visual | Fields | Notes |
|---|---|---|
| Scope statement | `[Portfolio Scope Statement]` | — |
| What each model predicts (table) | `Risk Domain`: Domain, Prediction Target, Unit of Analysis, Positive Class, Evaluation Population, Threshold Selection | Explains the different targets, units, populations and threshold methods before any metric is shown |
| Benchmark figures by domain (matrix) | Rows `Comparison Metric[Metric]` (15, sorted by Metric Order); columns `Risk Domain[Domain]`; value `[Domain Metric Display]`; tooltip `[Metric Definition]` | No row or column totals: `[Domain Metric Value]` is BLANK outside a single domain. Includes each domain's PR-AUC no-skill baseline (= prevalence) next to its PR-AUC. |
| Operational consequences of each error (table) | `Risk Domain`: False Positive Meaning, False Negative Meaning | General meaning only. Neither benchmark records the cost of an individual decision. |
| Prevalence note | `[Prevalence Context Note]` | "about 131 times rarer" |
| "Why the numbers are not a ranking" | Text | Prevalence dependence of precision and PR-AUC; separately chosen thresholds |
| Isolation check | `[Domain Isolation Check]` | — |

## Rules every page follows

- Metrics are never compared without their targets and class balances. Page 4 shows the context table before the metric matrix, and the matrix includes prevalence and the PR-AUC baseline.
- No visual implies one model is better. No colour, sort or label marks a "winner".
- Benchmark data is never described as live monitoring. Model scores are never described as calibrated probabilities of financial loss.
