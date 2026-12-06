# Report pages: Credit Risk Dashboard

This is the build specification for the four report pages and one tooltip page. Positions are in pixels on a **1280 × 720** canvas (Page size: 16:9). The visual language is defined in [`docs/design/VISUAL_IDENTITY.md`](../../design/VISUAL_IDENTITY.md), and the theme [`theme/BRI_Ledger_theme.json`](theme/BRI_Ledger_theme.json) applies most of it automatically.

Measure names refer to [`DAX_MEASURES.md`](DAX_MEASURES.md). "Expected" values are the unfiltered results in [`validation/expected_measure_values.json`](validation/expected_measure_values.json).

## Shared page frame

Every page uses the same frame, so a reader learns the layout once. There is no left sidebar: navigation runs horizontally in the masthead.

```
 32                                                                                         1248
 ┌──────────────────────────────────────────────────────────────────────────────────────────────┐
 │ CREDIT RISK · BENCHMARK PORTFOLIO                      Overview  Risk analysis  Segmentation  Model │  y 20–44  kicker + page navigator
 │ Credit portfolio overview                                                    [Clear filters] │  y 44–80  Georgia 22pt title
 │ What the 32,411-loan benchmark portfolio holds and where defaults concentrate.               │  y 80–98  standfirst, 10pt ink-secondary
 ├══════════════════════════════════════════════════════════════════════════════════════════════┤  y 106    2px ink rule (section rule)
 │ Grade ▾  Purpose ▾  Home ownership ▾  Annual income ⟷  Employment ▾  Loan amount ⟷  Risk tier ▾ │  y 114–158 filter rail (pages 1–3)
 │ Showing 32,411 of 32,411 cleaned benchmark loans (training and held-out partitions; …)       │  y 162–178 [Filter Context Label], 9pt ink-tertiary
 │                                                                                              │
 │                              page body  y 188 – 680                                          │
 │                                                                                              │
 │ Source: credit_scored.csv … · Observed outcomes · Benchmark data, not live monitoring        │  y 690–710 footer, 8pt ink-tertiary
 └──────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Element | Visual | Position (x, y, w, h) | Settings |
|---|---|---|---|
| Kicker | Text box | 32, 20, 520, 20 | "CREDIT RISK · BENCHMARK PORTFOLIO". Segoe UI Semibold 8pt, ink-tertiary, letter-spaced (type it with spaces between capitals if needed). |
| Page navigator | Page navigator | 760, 16, 488, 28 | Horizontal; text only. Default: no fill, ink-secondary 10pt. Selected: ink, Semibold, 2px bottom border in ink. Hide the tooltip page. |
| Title | Text box | 32, 44, 900, 36 | Georgia 22pt, ink |
| Standfirst | Text box | 32, 80, 900, 20 | Segoe UI 10pt, ink-secondary. One sentence on what the page answers. |
| Clear filters | Button (Blank) → Action: Clear all slicers | 1128, 52, 120, 24 | Text "Clear filters" 9pt, ink-secondary, 1px rule-strong outline, 2px radius. Pages 1–3 only. |
| Section rule | Line shape | 32, 106, 1216, 2 | Ink |
| Filter rail | 7 slicers | y 114, h 44 | See *Slicers* below |
| Context line | Card (new) or text-only card | 32, 162, 900, 18 | `[Filter Context Label]`, 9pt ink-tertiary, no category label |
| Footer | Text box | 32, 690, 1216, 20 | 8pt ink-tertiary. Names the source file, the population and "benchmark data, not live monitoring". |

Visual containers have **no background, border or shadow** (set by the theme). Separation comes from whitespace and 1px `rule` lines, not boxes. Visual titles are left-aligned sentences in Segoe UI Semibold 11pt.

## Slicers and filter behaviour (pages 1–3)

| Slicer | Field | Style | x | w |
|---|---|---|---|---|
| Loan grade | `Loan Grade[Loan Grade]` | Tile (buttons A–G), multi-select | 32 | 196 |
| Loan purpose | `Loan Purpose[Loan Purpose]` | Dropdown, multi-select, "Select all" on | 240 | 160 |
| Home ownership | `Home Ownership[Home Ownership]` | Dropdown | 412 | 140 |
| Annual income | `Credit Loans[Annual Income]` | Between (numeric range) | 564 | 196 |
| Employment length | `Employment Band[Employment Band]` | Dropdown | 772 | 140 |
| Loan amount | `Credit Loans[Loan Amount]` | Between (numeric range) | 924 | 172 |
| Risk tier | `Risk Tier[Tier Short Name]` | Dropdown | 1108 | 140 |

- **Sync:** View → Sync slicers. Sync all seven across *Portfolio overview*, *Credit risk analysis* and *Portfolio segmentation*. **Do not add them to Model performance** (neither visible nor synced).
- **Edit interactions:** on pages 1–3, set visual-to-visual interaction to **Filter**, not Highlight. Highlighting a rate measure draws a partial bar that reads as a lower rate.
- **Report-level and page-level filters:** none. Keeping the Filters pane empty means everything that filters the report is visible on the canvas. Hide the Filters pane in the published report.
- **Drill-down:** the purpose chart on page 1 has the hierarchy *Loan Purpose → Loan Grade*, and the grade chart on page 2 has *Loan Grade → Loan Purpose*. Turn drill mode on from the visual header.
- **Tooltips:** every bar and column chart uses the *Segment tooltip* page (§5), so loan count, exposure and default rate are always one hover away. Rates are never shown without their loan count.

---

## Page 1: Credit portfolio overview

**Question:** what does the portfolio hold, how large is it, and where do defaults sit?
**Standfirst:** "Composition and observed default outcomes of the 32,411-loan cleaned benchmark portfolio. Figures respond to the filters above."

### KPI ledger (one strip, not seven cards)

A single **Card (new)** visual at **32, 188, 1216, 76** with seven callouts laid out horizontally, separated by 1px vertical dividers in `rule`. It has no background, no accent bars and no icons. Callout values are Georgia 26pt ink; labels are 9pt ink-secondary above the value.

| # | Label | Measure | Display | Expected (unfiltered) |
|---|---|---|---|---|
| 1 | Loans | `Total Loans` | #,0 | 32,411 |
| 2 | Loan exposure (source currency) | `Total Loan Amount` | Millions, 1 dp | 310.9M |
| 3 | Average loan | `Average Loan Amount` | #,0 | 9,594 |
| 4 | Default rate | `Default Rate` | 0.00%, **risk red** | 21.87% |
| 5 | Defaulted loans | `Defaulted Loans` | #,0 | 7,089 |
| 6 | Non-defaulted loans | `Non-defaulted Loans` | #,0 | 25,322 |
| 7 | Average interest rate | `Average Interest Rate` | 0.00% | 11.02% |

Callout 7 carries a reference label with `Interest Rate Coverage Note`, so the 3,094 missing rates are stated on the page and never silently treated as 0%. If the Card (new) visual is unavailable, use seven classic Cards at w = 164 with 1px line shapes between them.

### Visuals

| ID | Title | Visual | Position | Fields | Formatting | Purpose |
|---|---|---|---|---|---|---|
| 1.1 | Default and non-default loans | 100% stacked bar, single bar | 32, 276, 1216, 48 | Y: none; Legend: `Loan Outcome[Outcome]`; X: `Total Loans` | Non-default `#73A9E1`, Default `#A04037`. Data labels inside: count and %. Legend top-left. 2px gap between segments. | The headline split, read at a glance |
| 1.2 | Loans by grade | Clustered column | 32, 340, 292, 336 | X: `Loan Grade[Loan Grade]`; Y: `Total Loans` | Primary `#2E5C94`. Data labels on. No Y gridlines (labels carry values). | Volume concentration: A and B hold 65% of loans |
| 1.3 | Default rate by grade | Clustered column | 340, 340, 292, 336 | X: `Loan Grade`; Y: `Default Rate` | Risk red `#A04037`. Y axis 0–100% fixed. Constant line: `Selection Default Rate` (1px dashed, ink-tertiary, labelled "Selection average"). | Read beside 1.2 as small multiples on the same grade axis: risk rises steeply from D (59%) to G (98%, n = 64) |
| 1.4 | Portfolio composition by purpose | Clustered bar (horizontal) | 648, 340, 292, 336 | Y: `Loan Purpose[Loan Purpose]` → drill to `Loan Grade`; X: `Share of Loans` | Primary. Sorted by value, descending. Data labels 0.0%. | Composition without a pie chart |
| 1.5 | Loan exposure by income segment | Clustered bar (horizontal) | 956, 340, 292, 336 | Y: `Income Band[Income Band]`; X: `Total Loan Amount` | Teal `#14938D`. Display units: millions. Labels on. Sorted by band order. | Where the money is: the 50k–100k segment holds the largest share |

Alt text example (1.3): "Column chart of observed default rate by loan grade A to G, with the selection average as a dashed line."

---

## Page 2: Credit risk analysis

**Question:** which applicant and loan characteristics are associated with higher observed default rates?
**Standfirst:** "Observed default rate by characteristic. These are associations in historical benchmark data, not causes."

### Layout: eight small multiples

Eight charts in a 4 × 2 grid, each **292 × 236**. Columns start at x = 32, 340, 648 and 956; rows start at y = 188 and y = 440.

Every chart follows the same rules, so the eight can be compared directly:

- the measure is `Default Rate` in risk red `#A04037`;
- the **value axis is fixed at 0–100%** on all eight. Do not use auto scale: matching scales are what make the multiples comparable;
- the constant line is `Selection Default Rate`, 1px dashed, ink-tertiary;
- data labels are 0.0%;
- the tooltip is the *Segment tooltip* page, which shows n, exposure and the rate gap;
- bars keep band order, not value order, so ordinal patterns (income, LTI, rate) stay readable;
- a "Not recorded" band is coloured `missing` `#C8C1B1` through conditional formatting (rule: band = "Not recorded"), so missing data is visible but not mistaken for a real band.

| ID | Title | Category axis | Chart | Unfiltered pattern (for review) |
|---|---|---|---|---|
| 2.1 | Default rate by loan grade | `Loan Grade` (drill → `Loan Purpose`) | Column | 9.96% (A) → 98.44% (G) |
| 2.2 | Default rate by loan purpose | `Loan Purpose` | Bar, sorted by rate | 14.86% (Venture) to 28.68% (Debt consolidation) |
| 2.3 | Default rate by home ownership | `Home Ownership` | Bar | Own 7.49%, Mortgage 12.62%, Rent 31.62%, Other 31.13% (n = 106) |
| 2.4 | Default rate by employment length | `Employment Band` | Column | 27.97% (under 1 yr) → 16.38% (10+ yrs); Not recorded 31.72% |
| 2.5 | Default rate by income band | `Income Band` | Column | 54.61% (under 25k) → 8.95% (100k+) |
| 2.6 | Default rate by loan-to-income ratio | `Loan-to-Income Band` | Column | 11.59% (under 10%) → 73.59% (40%+) |
| 2.7 | Default rate by interest rate | `Interest Rate Band` | Column | 9.37% (under 8%) → 67.90% (17%+); Not recorded 20.72% (n = 3,094) |
| 2.8 | Default rate by loan amount | `Loan Amount Band` | Column | 18–21% up to 15k, then 28.19% (15k–20k) and 33.80% (20k+) |

The "unfiltered pattern" column is only for checking the build against the reference. **Do not put these numbers in static text boxes on the page**: the charts already show them, and a fixed number would go stale as soon as a slicer moves.

Interest rate and grade move together (the lender prices by grade), and so do loan-to-income ratio and income. These panels show overlapping signals, not eight independent effects. Add this footnote to the page: "Characteristics overlap (for example, interest rate is set by grade). Patterns are associations in the benchmark data, not causal effects."

---

## Page 3: Portfolio segmentation

**Question:** how does the model's tiering divide the portfolio, and do the tiers separate observed default rates?
**Standfirst:** "Model risk tiers across the portfolio. Tier rules: Tier 1 score < 0.15 · Tier 2 0.15 – < 0.45 · Tier 3 ≥ 0.45 (saved decision threshold)."

| ID | Title | Visual | Position | Fields | Formatting / notes |
|---|---|---|---|---|---|
| 3.1 | Risk tier ledger | Matrix | 32, 188, 600, 172 | Rows: `Risk Tier[Risk Tier]`. Values: `Total Loans`, `Share of Loans`, `Total Loan Amount`, `Share of Loan Amount`, `Average Predicted Default Probability`, `Default Rate` | Row header carries a 4px tier-colour bar (conditional formatting on row headers: background from `Risk Tier Colour`, applied to a narrow first column; or an icon set). Totals row on. Expected loans: 22,715 / 4,299 / 5,397. Exposure share: 67.6% / 12.6% / 19.8%. |
| 3.2 | Observed default rate by tier: held-out vs training | Clustered bar | 648, 188, 600, 172 | Y: `Risk Tier[Tier Short Name]`; X: `Default Rate`; Legend: `Model Partition[Population]` | Held-out `#2E5C94`, Training `#6FB2E9`. Labels on. Subtitle: "Training rows are in-sample: the model saw these outcomes." Expected held-out: 4.33% / 21.85% / 95.55%; training: 3.55% / 23.85% / 97.45%. |
| 3.3 | Risk score distribution | Clustered column | 32, 376, 600, 300 | X: `Score Band[Score Band]` (sorted by Band Order); Y: `Total Loans` | Columns coloured by tier: Data colours → fx → Field value `Score Band Colour`. Gap 2px. X labels every other band. Subtitle: "Predicted default probability in 0.05 bands; colour = tier. Includes in-sample scores." |
| 3.4 | Tier mix by loan grade | 100% stacked bar | 648, 376, 292, 300 | Y: `Loan Grade`; X: `Total Loans`; Legend: `Risk Tier[Tier Short Name]` | Tier colours `#58B483` / `#B26F19` / `#96372F`. Legend top. Labels only on segments over 10%. Shows how grade and model tier agree and differ: 701 grade-A loans fall in Tier 3, and all 64 grade-G loans do. |
| 3.5 | Default rate by income and home ownership | Matrix | 956, 376, 292, 300 | Rows: `Income Band`; Columns: `Home Ownership`; Values: `Default Rate` | Cell background: gradient from `heatRisk` (#EFE3D6 → #DBA595) on `Default Rate`, so ink text stays above 7:1 contrast. Tooltip adds `Total Loans`. Customer segment analysis. |

Tier 2's training default rate (23.85%) is *higher* than its held-out rate (21.85%), so the in-sample gap is not uniform in direction. That is one more reason the model page uses held-out rows only.

---

## Page 4: Model performance (held-out)

**Question:** how well does the saved model separate defaults on data it never saw?
**Standfirst:** "Held-out test evaluation of the saved credit model. These figures are fixed to the original test population and ignore every filter in this report."

**This page has no slicers and no synced slicers.** Set every visual-to-visual interaction on the page to **None**.

| Element | Visual | Position | Content |
|---|---|---|---|
| Scope banner | Card (new), text | 32, 114, 900, 20 | `Held-out Scope Note`: "Held-out test partition: 6,483 applicants (20% stratified split, random_state 42), threshold 0.45. These figures ignore every report filter." |
| Verification status | Card (new), text | 32, 138, 900, 18 | `HO Metrics Check`, preceded by a status mark (see VISUAL_IDENTITY §7): ● forest-green "Verified" or ● risk-red "Mismatch". Second line: `Tier Rule Check`. |
| Filter notice | Card (new), text | 32, 160, 900, 18 | `Page Filter Notice` |

### KPI ledger: 32, 188, 1216, 76

A single Card (new) with six callouts, styled like page 1:

| Label | Measure | Expected |
|---|---|---|
| Precision | `HO Precision` | 95.55% |
| Recall | `HO Recall` | 72.71% |
| F1-score | `HO F1 Score` | 82.58% |
| ROC-AUC | `HO ROC-AUC` | 94.09% |
| PR-AUC | `HO PR-AUC` | 89.55% |
| Decision threshold | `Decision Threshold` | 0.45 |

Reference labels under each callout give the definition in plain words, e.g. "Of loans flagged as default, share that defaulted".

### Visuals

| ID | Title | Visual | Position | Fields | Notes |
|---|---|---|---|---|---|
| 4.1 | Confusion matrix (held-out, threshold 0.45) | Matrix | 32, 280, 380, 200 | Rows: `Confusion Matrix Layout[Actual Outcome]`; Columns: `[Predicted Outcome]`; Values: `HO Confusion Count`, `HO Confusion Share of Actual` | Row header "Actual", column header "Predicted". Cell background: rules on `HO Confusion Share of Actual` from `heatNeutral`. Expected: TP 1,031 (72.7% of defaults), FN 387, FP 48, TN 5,017 (99.1% of non-defaults). Subtotals off. Tooltip: `Cell Meaning`. |
| 4.2 | Held-out score distribution | Clustered column | 428, 280, 488, 200 | X: `Score Band[Score Band]`; Y: `HO Loans in Score Band` | Colour by `Score Band Colour`. Subtitle: "Bars at 0.45 and above are flagged as default." The 20 bars sum to 6,483. |
| 4.3 | Observed default rate by score band (held-out) | Line with markers | 932, 280, 316, 200 | X: `Score Band`; Y: `HO Default Rate in Score Band` | 2px ink line, 8px markers, Y 0–100%. Shows that higher scores carry higher observed default rates. It is not a formal calibration test. |
| 4.4 | Why 0.45, and what it trades | Matrix | 32, 496, 380, 184 | Rows: `Credit Model Metrics[Metric]`; Columns: `[Threshold Label]`; Values: `Saved Metric Display` | From the saved metadata. Expected: 0.45 gives precision 95.55%, recall 72.71%, TP 1,031, FP 48; 0.50 gives 96.97%, 72.21%, 1,024, 32. |
| 4.5 | Threshold explanation | Text box | 428, 496, 400, 184 | Static text | See text below |
| 4.6 | Methodology and limitations | Text box | 844, 496, 404, 184 | Static text | See text below |

**4.5 text (static; it describes saved, filter-independent metadata):**
"The model outputs a default probability. A loan is flagged as *default* when the probability is **≥ 0.45**. The threshold was chosen to maximise F1 in 5-fold stratified cross-validation on the training partition; the held-out test set was not used to choose it. Compared with the 0.50 default, 0.45 flags 7 more true defaults (1,031 vs 1,024) at the cost of 16 more false alarms (48 vs 32). Precision stays above 95%. The same 0.45 is the boundary of Tier 3."

**4.6 text (static):**
"**Model.** XGBoost classifier (150 trees, max depth 5) inside a scikit-learn pipeline: median/mode imputation, standard scaling of 7 numeric features, one-hot encoding of 4 categorical features. Trained on an 80% stratified split (25,928 loans).
**Evaluation.** 6,483 held-out loans, 21.87% observed default rate.
**Limitations.** Public benchmark data, not a bank's live book. No dates, so no stability over time. Recall of 72.7% means 387 of 1,418 defaults were not flagged. Scores are model estimates, not guarantees. Grade and interest rate already encode lender judgement. Not a fairness or regulatory validation."

Check every number in 4.5 and 4.6 against matrix 4.4 and the KPI ledger after each refresh. If the model metadata ever changes, these two text boxes must be rewritten, and `HO Metrics Check` will show MISMATCH if the export and metadata disagree.

---

## 5. Tooltip page: *Segment tooltip* (hidden)

Page size: Tooltip (320 × 240). Page information → Allow use as tooltip: **On**. Background: `paperRaised` `#FBF9F4`, with a 1px `rule` border drawn as a rectangle shape.

| Row | Content |
|---|---|
| Header | The category on the hovered bar (automatic). Segoe UI Semibold 10pt. |
| Multi-row card | `Total Loans` · `Share of Loans` · `Total Loan Amount` · `Default Rate` · `Default Rate vs Selection` · `Average Interest Rate` · `Interest Rate Coverage` |

Assign it under Format → Tooltips → Type: Report page → Page: *Segment tooltip* on every visual on pages 1–3.

## Accessibility and polish checklist

- [ ] Every visual has alt text describing the chart type, the measure and the population.
- [ ] Tab order (View → Selection → Tab order) follows reading order: masthead, filters, KPIs, visuals.
- [ ] Colour is never the only signal: tiers carry names, the outcome bar is labelled, and status lines carry words ("Verified" or "Mismatch").
- [ ] No visual uses a second Y axis.
- [ ] No pie, donut or gauge visuals.
- [ ] "Show items with no data" is off, except on band axes where an empty band is meaningful.
- [ ] Headers and visual headers show only the focus-mode, drill and "more options" icons.
