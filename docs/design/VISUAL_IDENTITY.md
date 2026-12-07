# BRI Ledger: visual identity for the Banking Risk Intelligence Platform

**Status:** adopted for the Phase 9.6 Power BI Credit Risk Dashboard and reused unchanged, apart from two added fraud colour roles, by the Phase 9.7 Power BI Fraud Intelligence Dashboard. Both reports import the same theme file. It is the design foundation for the Phase 9.9 React redesign.
**Token source of truth:** [`design_tokens.json`](design_tokens.json). The Power BI theme ([`../powerbi/credit_risk/theme/BRI_Ledger_theme.json`](../powerbi/credit_risk/theme/BRI_Ledger_theme.json)) uses only colours from that file; a test enforces this.

---

## 1. The idea

BRI Ledger borrows from the **printed research note and the financial terminal**, not from SaaS dashboards. A page reads like an analyst's brief: a masthead, a headline, one sentence on what is being shown, then evidence set on a warm paper ground. Everything is aligned to one grid and each figure states its source.

| Principle | Means in practice |
|---|---|
| **Paper, ink, rules** | Warm ivory ground, deep ink type, hairline rules for structure. No cards-with-shadows, no gradients, no glow. |
| **Editorial hierarchy** | A serif display face for titles and headline numbers; a quiet sans for everything else; small-caps kickers. |
| **Every number has a provenance** | A source line or population label sits with every figure group: "held-out test · 6,483 applicants", "portfolio · observed outcomes". |
| **Colour carries meaning, not decoration** | Neutral by default. Colour appears only where it encodes risk, outcome, population or status. |
| **Density with air** | Tables and small multiples are welcome; whitespace separates groups instead of boxes. |
| **Honest states** | Missing, unverified and in-sample data look different from verified data, and always say so in words. |

### What it deliberately avoids

Purple or blue gradients, glowing or elevated cards, pill-shaped everything, decorative icons, KPI-card walls, donut and gauge charts, dual-axis charts, animated counters, and the fixed left icon sidebar.

## 2. Colour

### 2.1 Surfaces and text

| Token | Hex | Use | Contrast on paper |
|---|---|---|---|
| `surface.paper` | `#F6F2E9` | Page / canvas background | n/a |
| `surface.paperRaised` | `#FBF9F4` | Tooltips, table banding, inputs, popovers | n/a |
| `surface.paperSunken` | `#EFEADF` | Total rows, wells, the area outside the Power BI canvas | n/a |
| `surface.rule` | `#D9D3C5` | Hairline separators, table row lines | n/a |
| `surface.ruleStrong` | `#BDB5A4` | Control outlines, table outline | n/a |
| `surface.gridline` | `#E4DFD3` | Chart value-axis gridlines | n/a |
| `text.ink` | `#1B2433` | Primary text, headline numbers, section rules | 13.96 : 1 |
| `text.inkSecondary` | `#4B5363` | Body copy, axis labels, legends | 6.92 : 1 |
| `text.inkTertiary` | `#62677A` | Kickers, footnotes, source lines | 5.03 : 1 |

All text tokens clear WCAG AA (4.5 : 1) on paper; a test enforces this.

### 2.2 Accents (interface, not data)

| Token | Hex | Use |
|---|---|---|
| `accent.forest` | `#2F6B4F` | "Verified" status, active navigation underline (web) |
| `accent.teal` | `#1E6E6B` | Links, focus rings, interactive affordances |
| `accent.riskRed` | `#A23B32` | Risk headline values (e.g. the default-rate KPI), "Mismatch" status |

Each accent is above 5 : 1 on paper, so it is legible as text.

### 2.3 Data colours

Every categorical set was checked with the dataviz palette validator (OKLCH lightness band, chroma floor, protan/deutan/tritan separation, normal-vision ΔE ≥ 15) against `#F6F2E9`. All sets **pass**. Some members score under 3 : 1 contrast against paper, which the validator reports as a warning. The rule that compensates is that **those colours always carry direct data labels or sit next to a table**.

| Role | Tokens | Hex | Validator |
|---|---|---|---|
| Single-series default | `data.primary` | `#2E5C94` | n/a |
| Categorical, fixed order (never cycled) | `data.categorical[0..5]` | `#2E5C94` navy · `#14938D` teal · `#CA9740` ochre · `#864A81` plum · `#6E9B55` moss · `#79B0E8` sky | PASS (worst CVD ΔE 12.9) |
| Observed outcome | `data.outcome` | non-default `#73A9E1` · default `#A04037` | PASS (CVD ΔE 26.1) |
| Risk tier | `data.riskTier` | Tier 1 `#58B483` · Tier 2 `#B26F19` · Tier 3 `#96372F` | PASS, all pairs (CVD ΔE 12.2) |
| Fraud risk category (Phase 9.7) | `data.fraudRiskCategory` | Low `#58B483` · Moderate `#CA9740` · High `#A86018` · Very High `#8C2626` | PASS, all pairs (CVD ΔE 8.2, normal-vision ΔE 15.1). Low and Moderate are under 3 : 1, so category names are always shown. |
| Fraud observed outcome (Phase 9.7) | `data.fraudOutcome` | legitimate `#73A9E1` · fraud `#A04037` | Same validated pair as `data.outcome` (CVD ΔE 26.1) |
| Population | `data.population` | held-out `#2E5C94` · in-sample `#6FB2E9` · portfolio `#4B5363` | PASS (CVD ΔE 27.1) |
| Sequential magnitude | `data.sequentialTeal` | `#60B9B8 → #1D989A → #00767B → #00535D → #003540` | PASS ordinal (monotone L, light end 2.06 : 1) |
| Heat for cells holding risk values | `data.heatRisk` | `#EFE3D6 → #E7C6B9 → #DBA595` | Ink text ≥ 7.3 : 1 on every step |
| Heat for neutral cell values | `data.heatNeutral` | `#F0EEE6 → #D5E7E3 → #A9D2CC` | Ink text ≥ 9.4 : 1 on every step |
| Missing / not recorded | `data.missing` | `#C8C1B1` | Always paired with the words "Not recorded" |

A seventh category never gets a generated colour: fold it into "Other" or switch to small multiples.

### 2.4 Risk colour semantics

Risk colour is a **ladder**: green → ochre → red, with lightness falling as risk rises. It stays readable for colour-blind viewers and in greyscale print.

| Meaning | Colour | Where |
|---|---|---|
| Lower modelled risk (Tier 1) | `#58B483` | Tier labels, tier bars |
| Moderate modelled risk (Tier 2) | `#B26F19` | |
| High modelled risk (Tier 3; at or above the decision threshold) | `#96372F` | |
| Observed default | `#A04037` | Default bars, default-rate charts, the default-rate KPI |
| Observed non-default | `#73A9E1` | The outcome split only |

Rules:

1. Red means **risk, default or fraud**, never "negative change" or "series 4".
2. Tier colours belong to model tiers only. A Tier 3 bar is red because of its tier, not its value. The fraud report (Phase 9.7) has four risk categories, so it uses its own four-step ladder, `data.fraudRiskCategory`, with the same green → ochre → red order and falling lightness. Credit tiers and fraud categories are different scales and never appear in one legend.
3. Rates of default use risk red regardless of how high or low they are. Do not grade them green to red: a 10% default rate is not "good".
4. Never encode risk with colour alone. The tier name, a label or a table column always accompanies it.

### 2.5 Domain colours (platform-wide, Phase 9.9)

When credit and fraud appear on one screen, each domain gets an **edge marker**: a 3px left or top rule, never a fill.

| Domain | Marker |
|---|---|
| Credit | `#2E5C94` |
| Fraud | `#14938D` |

These markers say which model a figure belongs to. Credit and fraud figures are never combined, so no colour for a "combined" value exists.

## 3. Typography

| Role | Power BI | Web (Phase 9.9) | Size (pt / px) | Weight / style |
|---|---|---|---|---|
| Page title | Georgia | Source Serif 4 | 22 / 30 | Regular |
| Headline number (KPI) | Georgia | Source Serif 4, `tabular-nums` | 26 / 36 | Regular |
| Section title | Segoe UI Semibold | IBM Plex Sans | 14 / 19 | 600 |
| Visual title | Segoe UI Semibold | IBM Plex Sans | 11 / 15 | 600 |
| Body / standfirst | Segoe UI | IBM Plex Sans | 10 / 14 | 400 |
| Axis, legend, table text | Segoe UI | IBM Plex Sans | 9 / 12 | 400 |
| Kicker (small caps) | Segoe UI Semibold | IBM Plex Sans, `letter-spacing: .12em`, uppercase | 8 / 11 | 600 |
| Code, field names, file paths | (n/a) | IBM Plex Mono | 9 / 12 | 400 |

- Georgia and Segoe UI ship with Windows, so the Power BI report needs no custom fonts. On the web, Source Serif 4 and the IBM Plex families load from Google Fonts.
- Numbers in tables and KPIs use tabular figures, so columns align.
- Titles are sentences that say what the chart shows ("Default rate by loan grade"), not labels ("Grade chart"). They never state a conclusion the data might stop supporting under a filter.

## 4. Space and grid

- **Unit:** 8px. Scale: 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64.
- **Power BI canvas:** 1280 × 720, 32px outer margin, 16px gutter, 12 columns (column ≈ 86.7px). Four-up rows use 292px columns.
- **Vertical rhythm:** masthead (to y 106) → filter rail (114–158) → context line (162) → body (188–680) → footer (690).
- **Web (Phase 9.9):**
  - maximum content width 1440px;
  - 32px side margins on desktop and 16px on phones, with no horizontal scroll;
  - the same 12-column grid.
- **Radius:** 0 for panels and charts. 2px only on controls (buttons, inputs) and data-mark ends.
- **Shadow:** none, anywhere.

## 5. Layout patterns

| Pattern | Description |
|---|---|
| **Masthead** | Kicker, then serif title, then a one-sentence standfirst, closed by a 2px ink rule. Horizontal navigation sits top-right in the masthead and is text only; the active item gets a 2px underline. |
| **Filter rail** | One horizontal row of compact filters directly under the masthead rule, with a "Clear filters" text button. It is never a sidebar. |
| **Context line** | One 9pt line under the filters stating the population: "Showing 6,436 of 32,411 … (filtered)". |
| **Ledger strip** | Headline numbers sit in one horizontal strip separated by hairline vertical rules: label above, serif number below, an optional reference line under that. It replaces "KPI cards". Use at most seven numbers, and only where each one answers the page's question. |
| **Small multiples** | Several charts of the same measure share one fixed scale, so they can be compared at a glance (e.g. the eight default-rate panels). |
| **Source footer** | Source file, population and "benchmark, not live" on every page. |
| **Status line** | A verification result shown as a status mark, a word and the detail, e.g. "● Verified: confusion matrix … match models/credit_risk_metadata.json". |

## 6. Chart conventions

- **Form follows the job:** bars for comparing categories; columns for ordered bands and histograms; lines only for ordered sequences; matrices for two-way segment comparisons. No pies, donuts, gauges, 3-D or radar charts.
- **One value axis per chart.** Two measures on different scales get two charts placed side by side.
- **Fixed, shared scales** across small multiples. Rates run 0–100% when they are compared across panels.
- **Marks:** bar gap of about 35% of the band; 2px gaps between stacked segments; 2px lines; markers at least 8px.
- **Gridlines:** value axis only, 1px `gridline`. No category gridlines and no chart borders.
- **Labels:** label what a reader must compare (totals, rates). Never put a label on every point of a dense series.
- **Reference lines:** 1px dashed, ink-tertiary, always named (e.g. "Selection average").
- **Legends:** top-left, 9pt, present whenever there are two or more series; omitted for one series, where the title names the measure. Legend text uses ink tokens, never the series colour.
- **Order:** ordinal bands keep their natural order; nominal categories are sorted by value.
- **Tooltips:** always give the count behind a rate (n) and the population.
- **Interaction (web):** hover tooltips on every mark, keyboard-focusable marks, and a "view as table" alternative for every chart.

## 7. Tables

- Header row: ink Semibold 9pt on paper, with a 1px `ruleStrong` line under it.
- Rows: 1px `rule` horizontal lines and no vertical lines. Optional banding with `paperRaised`.
- Numbers are right-aligned with tabular figures. Text is left-aligned.
- The totals row sits on `paperSunken` in Semibold.
- Heat colouring is allowed only from `heatRisk` (risk values) or `heatNeutral` (counts and shares), so ink text stays readable.
- Units go in the column header ("Default rate", "Exposure (source currency)"), not repeated in every cell.

## 8. Data status indicators

Status always appears as a mark, a word and the detail. Colour is never used without the word.

| State | Mark and colour | Word | Use |
|---|---|---|---|
| Verified | ● `accent.forest` | "Verified" | A figure was recomputed and matches its source of truth (e.g. `HO Metrics Check`) |
| Mismatch | ● `accent.riskRed` | "Mismatch" | Sources disagree. Show the detail and how to fix it. |
| Not cross-checked | ○ `inkTertiary` | "Not cross-checked" | The source loaded, but its verifying source is unavailable |
| Unavailable | ○ `inkTertiary` | "Unavailable" | The source did not load. Show the reason, never a placeholder number. |
| Not recorded | ▨ `data.missing` | "Not recorded" | Missing input values, shown as their own band |
| In-sample | `data.population.inSample` series plus the label "Training (in-sample)" | "In-sample" | Predictions on rows the model was trained on |
| Held-out | `data.population.heldOut` series plus the label "Held-out test" | "Held-out" | The model-assessment population |
| Benchmark | Footer text | "Benchmark data, not live monitoring" | Every page |

## 9. Power BI implementation notes

1. Import the theme: View → Themes → Browse for themes → `BRI_Ledger_theme.json`. This sets the paper canvas, ink text, transparent visual containers without borders or shadows, hairline gridlines, table styling, and the categorical order.
2. The theme cannot set:
   - per-visual series colours (tier, outcome, population). Set them per visual from §2.3, or use the `Risk Tier Colour` and `Score Band Colour` measures with Format style → Field value;
   - the masthead text boxes and rules;
   - the page navigator style.

   [`REPORT_PAGES.md`](../powerbi/credit_risk/REPORT_PAGES.md) specifies these.
3. Validation performed: the theme was checked against Microsoft's published report-theme JSON schema (`reportThemeSchema-2.142.json`) with zero errors. A second check confirmed every visual-style card and property name exists in that schema. It has **not** yet been imported into Power BI Desktop, which is not installed in the build environment.

## 10. Phase 9.9: React redesign brief

The current React application (Phases 9.2–9.5) is **not** the design foundation. Phase 9.9 replaces its whole presentation layer with BRI Ledger. It must keep every existing capability:

- the Overview, Credit Intelligence, Fraud Intelligence and Integrated Risk workspaces;
- live scoring forms;
- held-out snapshots;
- rule cross-checks;
- loading, error and unavailable states;
- API contracts, backend behaviour, model logic and data sources, all unchanged.

### Replace, don't recolour

| Today | Phase 9.9 |
|---|---|
| Fixed vertical left sidebar with icon glyphs | **Masthead navigation:** a full-width top masthead holding the platform name (serif), the four workspaces as a horizontal text index, and the API status as a status line. On narrow screens it collapses to a single "Workspaces" disclosure row, not a drawer. |
| Page heading with eyebrow and a "chip" | Kicker, serif headline, standfirst and 2px ink rule (§5) |
| Rounded white panels with borders | Open sections on paper, separated by rules and whitespace. Numbered section headings ("01 Portfolio", "02 Model performance") act as a contents index and in-page anchors. |
| KPI tiles | Ledger strips (§5) |
| Generic chart cards | Small multiples with shared scales, source line under each group, a "view as table" toggle |
| Badges in many colours | Status lines (§8) and the risk ladder (§2.4) only |

### Suggested workspace compositions

- **Overview:**
  - a front page: masthead, then one ledger strip per domain, each with its domain edge marker (§2.5);
  - then "What each model is for" as a two-column editorial table;
  - then API status as a status line.
- **Credit Intelligence:**
  - left, a two-thirds column: the applicant scoring form, laid out as a clean form sheet with grouped fields and rules, not boxed inputs;
  - right, a one-third column: the result shown as a "ruling" card, with tier, probability, threshold and a status line;
  - below: held-out evidence as small multiples, and the PostgreSQL portfolio section labelled with its own population.
- **Fraud Intelligence:**
  - the same composition: a paste or field sheet on the left, the ruling on the right;
  - curves (ROC, PR) as small multiples on one row, each with its own axis title;
  - SHAP explanations as a ranked horizontal bar ledger.
- **Integrated Risk:** two parallel columns (credit, fraud), each with its edge marker, aligned row by row. A comparison table sits between them for attributes only, with the explicit statement "No composite score is calculated."

### Engineering notes for 9.9

- Generate CSS custom properties from `design_tokens.json`. Do not hand-copy hex values into components.
- Derive dark mode from the same ramps, then re-run the palette validator against the dark surface before shipping it. Dark-mode steps are **not** defined yet.
- Keep every existing test passing. Add visual checks at 1440, 900 and 390px: no horizontal overflow, keyboard navigation through the masthead, visible focus rings in `accent.teal`.
- Phase 9.6 changed no React code.
