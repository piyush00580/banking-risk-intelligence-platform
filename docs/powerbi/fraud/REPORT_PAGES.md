# Report pages: Fraud Intelligence Dashboard

This is the build specification for the three report pages. Positions are in pixels on a **1280 × 720** canvas (Page size: 16:9).

- The visual language is defined in [`docs/design/VISUAL_IDENTITY.md`](../../design/VISUAL_IDENTITY.md).
- The shared theme [`../credit_risk/theme/BRI_Ledger_theme.json`](../credit_risk/theme/BRI_Ledger_theme.json) applies most of it automatically, so this report looks and reads like the credit report.
- Measure names refer to [`DAX_MEASURES.md`](DAX_MEASURES.md).
- "Expected" values are in [`validation/expected_measure_values.json`](validation/expected_measure_values.json).

This is a benchmark evaluation report. Every page is labelled as held-out benchmark evaluation, and no page presents itself as monitoring of live transactions.

## Shared page frame

Every page uses the same frame, so a reader learns the layout once. Navigation runs horizontally in the masthead; there is no sidebar.

```
 32                                                                                         1248
 ┌──────────────────────────────────────────────────────────────────────────────────────────────┐
 │▌FRAUD RISK · HELD-OUT BENCHMARK                    Overview   Score distribution   Performance │  y 20–44  domain marker, kicker, page navigator
 │ Fraud benchmark overview                                                                     │  y 44–80  Georgia 22pt title
 │ Held-out benchmark evaluation of the packaged fraud model on transactions it never saw.     │  y 80–98  standfirst, 10pt ink-secondary
 ├══════════════════════════════════════════════════════════════════════════════════════════════┤  y 106    2px ink rule
 │ Held-out benchmark test partition: 56,746 transactions (20% stratified split, …)             │  y 114–132 [Benchmark Scope Note]
 │ ● Verified: confusion matrix, precision, recall, F1 and prevalence … match fraud_kpi_summary │  y 136–154 [Benchmark KPI Check]
 │ Benchmark figures are fixed to the 56,746-transaction held-out test partition.               │  y 158–176 [Page Filter Notice]
 │                              page body  y 188 – 680                                          │
 │ Source: fraud_test_scored.csv … · Held-out benchmark · Not live monitoring                   │  y 690–710 footer, 8pt ink-tertiary
 └──────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Element | Visual | Position (x, y, w, h) | Settings |
|---|---|---|---|
| Domain marker | Rectangle shape | 32, 22, 3, 16 | Fill `#14938D` (the fraud domain edge marker, VISUAL_IDENTITY §2.5), no outline. It sits beside the kicker so the report cannot be mistaken for the credit report. |
| Kicker | Text box | 42, 20, 520, 20 | "FRAUD RISK · HELD-OUT BENCHMARK". Segoe UI Semibold 8pt, ink-tertiary `#62677A`, letter-spaced. |
| Page navigator | Page navigator | 760, 16, 488, 28 | Horizontal; text only. Default: no fill, ink-secondary 10pt. Selected: ink, Semibold, 2px bottom border in ink `#1B2433`. |
| Title | Text box | 32, 44, 900, 36 | Georgia 22pt, ink |
| Standfirst | Text box | 32, 80, 900, 20 | Segoe UI 10pt, ink-secondary `#4B5363`. One sentence on what the page answers. |
| Section rule | Line shape | 32, 106, 1216, 2 | Ink |
| Scope line | Card (new), text only | 32, 114, 1216, 18 | `[Benchmark Scope Note]`, 9pt ink-secondary, no category label |
| Status line | Card (new), text only | 32, 136, 1216, 18 | A "●" text box at 32 (forest `#2F6B4F` when the text starts "Verified", risk red `#A23B32` otherwise, by conditional formatting on the measure text), then `[Benchmark KPI Check]` at x 44, 9pt ink |
| Filter notice | Card (new), text only | 32, 158, 1216, 18 | `[Page Filter Notice]`, 9pt ink-tertiary |
| Footer | Text box | 32, 690, 1216, 20 | 8pt ink-tertiary: "Source: Phase 9.1 export fraud_test_scored.csv and fraud_kpi_summary.csv (held-out test partition, stratified 64/16/20, random_state 42). Benchmark evaluation, not live transaction monitoring. Scores are not calibrated loss probabilities." |

Visual containers have **no background, border or shadow** (set by the theme). Separation comes from whitespace and 1px `rule` `#D9D3C5` lines, not boxes. Visual titles are left-aligned sentences in Segoe UI Semibold 11pt that say what the chart shows.

## Slicers, filters and interactions (all pages)

- **Slicers: none.** The report evaluates one fixed partition. A slicer could only select a subset of the test partition, which would redefine every metric on the page. The isolated measures ignore slicers by design, so a slicer would show nothing changing, which is confusing. Do not add one.
- **Report-level and page-level filters: none.** Keep the Filters pane empty and hide it in the published report. If a filter is ever added, `Page Filter Notice` on every page reports it in words.
- **Visual-to-visual interactions: None** on every visual (Format → Edit interactions). Cross-filtering would not change any benchmark figure, and cross-highlighting would draw partial bars that look like a different value.
- **Drill-through: none.** There are no transaction-level details to drill to: the row ID, `Time` and `V1`–`V28` are not loaded.
- **Visual-level filters:** only on the disconnected `Confusion Matrix Layout` table (visual 3.2). Its context is meant to be kept.

### Tooltips

Use **field tooltips** only (add measures to the visual's Tooltips well). Do **not** assign a report-page tooltip.

- A field tooltip is evaluated in the hovered data point's own grouping, so `ISINSCOPE` is true for the axis and the axis measures return that bar's values.
- A report-page tooltip receives the hovered item as a *filter*. The benchmark measures ignore filters by design, so a tooltip page would show whole-partition totals for every bar.

Every rate is shown with its count in the tooltip, because the fraud counts are small.

---

## Page 1: Fraud benchmark overview

**Question:** how large is the held-out test partition, how rare is fraud, and what did the model flag?
**Standfirst:** "Held-out benchmark evaluation of the packaged fraud model on 56,746 test transactions it never saw during training or threshold selection."

### KPI ledger: 32, 188, 1216, 76

A single **Card (new)** visual with seven callouts laid out horizontally and separated by 1px vertical `rule` dividers. It has no background, no accent bars and no icons. Callout values are Georgia 26pt ink; labels are 9pt ink-secondary above the value; reference labels are 8pt ink-tertiary below.

| # | Label | Measure | Display | Reference label | Expected |
|---|---|---|---|---|---|
| 1 | Test transactions | `Total Test Transactions` | #,0 | "held-out partition" | 56,746 |
| 2 | Actual fraud | `Actual Fraud Transactions` | #,0 | "observed label" | 95 |
| 3 | Fraud prevalence | `Fraud Prevalence` | 0.000%, **risk red `#A23B32`** | "about 1 in 597" (static) | 0.167% |
| 4 | Flagged as fraud | `Predicted Fraud Transactions` | #,0 | "score ≥ 0.35" | 73 |
| 5 | Precision | `Precision` | 0.00% | "flags that were fraud" | 97.26% |
| 6 | Recall | `Recall` | 0.00% | "frauds that were flagged" | 74.74% |
| 7 | F1-score | `F1 Score` | 0.00% | "balance of the two" | 84.52% |

If the Card (new) visual is unavailable, use seven classic Cards at w = 164 with 1px line shapes between them.

### Visuals

| ID | Title | Visual | Position | Fields | Formatting | Sorting | Tooltips |
|---|---|---|---|---|---|---|---|
| 1.1 | Actual versus predicted classification | 100% stacked bar | 32, 280, 600, 150 | Y: `Actual Outcome[Actual Outcome]`; Legend: `Predicted Outcome[Predicted Outcome]`; X: `Transactions by Actual Outcome` | Flagged as fraud `#2E5C94`, Not flagged `#79B0E8`. 2px segment gap. Data labels inside: count and percentage of row; force labels on the thin segments (the 2 flagged legitimate transactions). Legend top-left. | Y by Actual Order (Fraud above Legitimate: sort descending by Actual Order) | `Transactions by Actual Outcome` |
| 1.2 | Where the 95 actual frauds were scored | Clustered bar (horizontal) | 648, 280, 600, 150 | Y: `Risk Category[Risk Category]`; X: `Actual Fraud by Risk Category` | Bar colour: fx → Field value `Risk Category Colour`. Data labels: count. X axis from 0. | Category Order (Low at top) | `Share of Actual Fraud by Risk Category`, `Transactions by Risk Category`, `Actual Fraud Rate by Risk Category` |
| 1.3 | Risk category ledger | Matrix | 32, 446, 1216, 234 | Rows: `Risk Category[Risk Category]`, then `Risk Category[Score Rule]` (stepped layout off, so the rule is a second row-header column). Values: `Transactions by Risk Category`, `Share of Transactions by Risk Category`, `Actual Fraud by Risk Category`, `Actual Fraud Rate by Risk Category`, `Share of Actual Fraud by Risk Category`, `Average Fraud Score by Risk Category` | Theme table style. Row header background: fx → Field value `Risk Category Colour` on a narrow first column only (text in that column stays the category name, white `#F6F2E9` on High and Very High, ink on Low and Moderate). Totals row on (paper-sunken). Column headers state units: "Transactions", "Share of transactions", "Actual fraud", "Actual fraud rate", "Share of all frauds", "Mean score". | Category Order | Defaults |

Expected (1.1): Fraud: 71 flagged (74.7%) / 24 not flagged (25.3%). Legitimate: 56,649 not flagged / 2 flagged.
Expected (1.2): Low 21 · Moderate 3 · High 2 · Very High 69.
Expected (1.3): 56,664 / 9 / 3 / 70 transactions; actual fraud rate 0.04% / 33.33% / 66.67% / 98.57%; total 56,746.

Alt text (1.1): "100% stacked bar chart. For actual fraud, the share flagged and not flagged by the model at threshold 0.35; for actual legitimate transactions, the same split."

---

## Page 2: Risk score distribution and segmentation

**Question:** how are the model's scores distributed, how do the risk categories divide the transactions, and does observed fraud rise with the score?
**Standfirst:** "Score distribution of the held-out benchmark test transactions. Probability bands are unequal in width and labelled; 0.35 is the decision threshold."

| ID | Title | Visual | Position | Fields | Formatting | Sorting | Tooltips |
|---|---|---|---|---|---|---|---|
| 2.1 | How each actual class is distributed across probability bands | Clustered column | 32, 188, 600, 228 | X: `Probability Band[Probability Band]`; Legend: `Actual Outcome[Actual Outcome]`; Y: `Share of Actual Class by Probability Band` | Legitimate `#73A9E1`, Fraud `#A04037`. Y axis fixed 0–100%. Data labels on the Fraud series only (0.0%). "Show items with no data" on, so the empty 0.35-<0.50 band stays visible. Subtitle: "Each class sums to 100%. Legitimate transactions sit at the far left; most frauds sit at the far right." | Band Order | `Transactions by Probability Band`, `Actual Fraud Transactions by Probability Band` |
| 2.2 | Observed fraud rate by probability band | Line with markers | 648, 188, 600, 228 | X: `Probability Band[Probability Band]`; Y: `Actual Fraud Rate by Probability Band` | 2px ink line, 8px markers, Y fixed 0–100%. Data labels 0.0% on every marker. The empty band leaves a gap; do not interpolate it. Subtitle: "Higher scores carry higher observed fraud rates. Bands above 0.10 hold few transactions, so this is not a calibration test." | Band Order | `Transactions by Probability Band`, `Actual Fraud Transactions by Probability Band` |
| 2.3 | Probability band ledger | Table | 32, 432, 376, 248 | `Probability Band[Probability Band]`, `Probability Band[Risk Category of Band]`, `Transactions by Probability Band`, `Actual Fraud Transactions by Probability Band`, `Predicted Fraud Transactions by Probability Band`, `Actual Fraud Rate by Probability Band` | Theme table style; numbers right-aligned; headers "Band", "Category", "Transactions", "Fraud", "Flagged", "Fraud rate". Totals on (56,746 / 95 / 73; rate total = prevalence). | Band Order | n/a |
| 2.4a | Transactions by risk category | Clustered bar (horizontal) | 424, 432, 196, 248 | Y: `Risk Category[Risk Category]`; X: `Transactions by Risk Category` | fx → Field value `Risk Category Colour`. Data labels **always on** (#,0) so the very short Moderate, High and Very High bars still read. Linear axis (no log scale). | Category Order | `Share of Transactions by Risk Category` |
| 2.4b | Observed fraud rate by risk category | Clustered bar (horizontal) | 628, 432, 196, 248 | Y: `Risk Category[Risk Category]`; X: `Actual Fraud Rate by Risk Category` | Risk red `#A04037` for every bar (VISUAL_IDENTITY §2.4 rule 3). X fixed 0–100%. Data labels 0.0%. Y labels hidden: it shares 2.4a's category order, so the two read as small multiples. | Category Order | `Transactions by Risk Category`, `Actual Fraud by Risk Category` |
| 2.5a | Observed fraud rate by transaction amount | Clustered column | 840, 432, 408, 124 | X: `Amount Band[Amount Band]`; Y: `Actual Fraud Rate by Amount Band` | Risk red `#A04037`. Y fixed 0–1% with axis title "Fraud rate (0–1% scale)", because rates here are far below the 0–100% charts. Data labels off; values in the tooltip. | Band Order | `Transactions by Amount Band`, `Actual Fraud by Amount Band` |
| 2.5b | Mean and median amount by actual outcome | Clustered bar (horizontal) | 840, 564, 408, 116 | Y: `Actual Outcome[Actual Outcome]`; X: `Average Transaction Amount by Outcome`, `Median Transaction Amount by Outcome` | Mean `#2E5C94`, Median `#14938D` (categorical order). One value axis: both are amounts in the same units. Data labels #,0.00. Legend top-left. | Actual Order | `Transactions by Actual Outcome` |

Expected values are in `expected_measure_values.json` → `score_distribution`, `risk_segmentation` and `amount_analysis`:

- **2.1:** 98.5% of legitimate transactions and 12.6% of frauds fall in 0.000-<0.001; 67.4% of frauds fall in 0.90-1.00.
- **2.2:** 0.02% → 0.39% → 5.71% → 16.67% → 25.00% → 40.00% → (empty) → 66.67% → 100.00% → 98.46%.
- **2.5b:** fraud mean 155.43 and median 12.31; legitimate mean 88.70 and median 21.60.

These figures are for checking the build only. **Do not type them into static text boxes**: the charts already show them, and a typed number would go stale after a refresh.

**Not on this page, deliberately:**

- **No chart over `Time`.** It is elapsed seconds in a two-day recording, not a date, and is not loaded.
- **No chart of `V1`–`V28`.** They are anonymised PCA components without business meaning.
- **No scatter of individual transactions.** The report holds no row-level identifiers.

Add this footnote at 32, 672, 1216, 14 (8pt ink-tertiary): "Amounts are in the benchmark's source units (documented as EUR). Patterns are associations in one benchmark partition, not fraud rules."

---

## Page 3: Model performance and evaluation

**Question:** at the saved threshold, how much fraud does the model catch, how much does it miss, and what does it cost in false alarms?
**Standfirst:** "Held-out benchmark evaluation at the saved 0.35 threshold. Not production monitoring: these are results on one public benchmark partition."

The status line on this page shows `[Benchmark KPI Check]`, plus a second line at y 158 with `[Threshold Check]`. `[Page Filter Notice]` moves to y 172 (h 14).

### KPI ledger: 32, 188, 1216, 76

A Card (new) with seven callouts, styled like page 1:

| Label | Measure | Display | Reference label | Expected |
|---|---|---|---|---|
| Precision | `Precision` | 0.00% | "of flags, share that were fraud" | 97.26% |
| Recall | `Recall` | 0.00% | "of frauds, share flagged" | 74.74% |
| F1-score | `F1 Score` | 0.00% | "harmonic mean" | 84.52% |
| PR-AUC | `PR-AUC` | 0.00% | "ranking quality on the fraud class" | 82.97% |
| ROC-AUC | `ROC-AUC` | 0.00% | "ranking quality overall" | 97.25% |
| False positive rate | `False Positive Rate` | 0.0000% | "legitimate transactions flagged" | 0.0035% |
| Decision threshold | `Decision Threshold` | 0.00 | "chosen on validation data" | 0.35 |

### Visuals

| ID | Title | Visual | Position | Fields | Formatting | Sorting | Tooltips |
|---|---|---|---|---|---|---|---|
| 3.1 | Confusion matrix (held-out, threshold 0.35) | Matrix | 32, 280, 380, 200 | Rows: `Confusion Matrix Layout[Actual Outcome]`; Columns: `Confusion Matrix Layout[Predicted Outcome]`; Values: `Confusion Count`, `Confusion Share of Actual` | Row header "Actual", column header "Predicted". Cell background: rules on `Confusion Share of Actual` from `heatNeutral` (`#F0EEE6` → `#D5E7E3` → `#A9D2CC`), so ink text stays above 9:1. Subtotals off. | Actual Order, Predicted Order | `Confusion Matrix Layout[Cell Meaning]` |
| 3.2 | The two kinds of error | Clustered bar (horizontal) | 428, 280, 400, 200 | Y: `Confusion Matrix Layout[Cell Meaning]`; X: `Confusion Count`; visual-level filter: `Confusion Matrix Layout[Cell]` is FN or FP | Bar colours by rule on `Confusion Matrix Layout[Cell]`: FN (missed fraud) `#A04037`, FP (false alarm) `#2E5C94`. Data labels #,0. | By `Confusion Count`, descending | `Confusion Share of Actual` |
| 3.3 | Caught and missed frauds by probability band | Stacked column | 844, 280, 404, 200 | X: `Probability Band[Probability Band]`; Legend: `Predicted Outcome[Predicted Outcome]`; Y: `Actual Fraud Transactions by Probability Band` | Flagged as fraud `#2E5C94`, Not flagged `#79B0E8`. 2px segment gap. Data labels: segment counts. "Show items with no data" on. Subtitle: "Frauds below 0.35 were missed; from the 0.35-<0.50 band upward they were caught." | Band Order | `Transactions by Probability Band` |
| 3.4 | Why recall matters | Text box | 32, 496, 392, 184 | Static text (below) | Body 10pt ink-secondary; heading Segoe UI Semibold 10pt ink | n/a | n/a |
| 3.5 | Why false positives also matter | Text box | 440, 496, 392, 184 | Static text (below) | Same | n/a | n/a |
| 3.6 | Methodology and limitations | Text box | 848, 496, 400, 184 | Static text (below) | Same | n/a | n/a |

Expected (3.1): TP 71 (74.7% of frauds), FN 24 (25.3%), FP 2 (0.0035% of legitimate), TN 56,649 (99.9965%).
Expected (3.3): flagged frauds appear only from 0.50-<0.75 upward (2 + 5 + 64 = 71); the 24 missed frauds sit at 0.20-<0.35 and below (12 + 3 + 4 + 2 + 1 + 2).

**3.4 text (static; it describes saved, filter-independent results):**
"**Recall: 71 of 95 frauds caught.** At the 0.35 threshold the model flagged 71 of the 95 frauds in the held-out partition (recall 74.74%) and missed 24. A missed fraud is a direct loss to the cardholder or issuer, so recall is usually the first question in fraud detection. The 24 missed frauds all scored below 0.35, and 12 of them scored below 0.001, where they cannot be separated from legitimate payments by moving the threshold."

**3.5 text (static):**
"**False positives: 2 of 56,651 legitimate transactions flagged.** Precision is 97.26%: almost every alert was genuine fraud. False positives still matter operationally. Each one is a declined or held payment, a call to a cardholder and analyst time, and at an issuer's real volume even a 0.0035% rate produces many alerts. In this partition, the 5 transactions scored between 0.20 and 0.35 include 2 frauds, so a lower threshold would trade more alerts for more caught fraud. The threshold must not be re-tuned on this test data."

**3.6 text (static):**
"**Model.** XGBoost classifier (150 trees, max depth 7) on the 30 raw features plus 5 engineered features, fitted on the training partition only. **Threshold.** 0.35, chosen by F1 on the validation partition; the test partition was not used. **Evaluation.** 56,746 held-out test transactions, 95 frauds (0.167%). Accuracy is not shown: a model that flagged nothing would score 99.83%. **Limitations.** One public European benchmark from September 2013, not live monitoring. 95 frauds is a small sample. Scores are not calibrated loss probabilities. No dates, customer or merchant identifiers."

Check every number in 3.4–3.6 against the KPI ledger, matrix 3.1 and chart 3.3 after each refresh. If the export or model metadata ever changes, these three text boxes must be rewritten, and `Benchmark KPI Check` shows MISMATCH if the export and KPI summary disagree.

Alt text (3.3): "Stacked column chart of actual frauds per probability band, split into frauds flagged and not flagged at threshold 0.35."

---

## Accessibility and polish checklist

- [ ] Every visual has alt text describing the chart type, the measure and the population.
- [ ] Tab order (View → Selection → Tab order) follows reading order: masthead, scope and status lines, KPIs, visuals.
- [ ] Colour is never the only signal: categories carry names, outcome bars carry labels, and the status line carries a word ("Verified" or "MISMATCH").
- [ ] No visual uses a second Y axis.
- [ ] No pie, donut or gauge visuals.
- [ ] Band axes have "Show items with no data" on, so the empty 0.35-<0.50 band is visible.
- [ ] Every visual's interactions are set to None, and no report-page tooltip is assigned.
- [ ] Headers and visual headers show only the focus-mode and "more options" icons.
