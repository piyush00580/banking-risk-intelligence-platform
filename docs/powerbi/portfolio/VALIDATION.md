# Portfolio Intelligence report: validation (Phase 9.8)

This file records what was checked, how it was checked and what still needs a person. Every result below comes from a real run on the development machine; nothing is simulated.

## Summary

| Check | Result |
|---|---|
| Expected values recomputed from the exports (`src/build_powerbi_portfolio_reference.py`) | Credit held-out 6,483 applications; fraud held-out 56,746 transactions. 29 values agree with the Phase 9.6/9.7 reference files, and 22/22 figures agree with the Phase 9.8 brief. |
| Phase 9.6 and 9.7 reference generators rerun | Both rewrite their `expected_measure_values.json` byte-identical (no Git change) |
| PBIP up to date with its generator (`build_powerbi_portfolio_pbip.py --check`) | Passes: 151 files |
| PBIR report files against the published Power BI JSON schemas | 110 files, 0 errors |
| Model composition | 32 tables, 120 measures (61 credit, 51 fraud, 8 portfolio), 19 relationships (14 credit, 5 fraud); none joins credit to fraud, none is bidirectional |
| Power BI Desktop refresh | Succeeded in 101.4 s; every Power Query integrity check ran against the real exports |
| 30 DAX validation queries inside Desktop | 30 run, 0 engine errors |
| Desktop results against expected values (`src/verify_powerbi_portfolio_desktop_run.py`) | **54/54 checks pass** (run recorded 2026-12-08T11:17:25Z) |
| Screenshots of the four rendered pages | Captured and inspected; all four complete (see [Screenshots](#screenshots)) |
| `.pbix` | **Not produced.** See [PBIX](#pbix) for what was attempted and the manual steps. |
| Unit tests | See [Tests](#tests) |

## Independent expected values

`src/build_powerbi_portfolio_reference.py` reads the Phase 9.1 exports with pandas and recomputes every figure the report shows, without using DAX or Power BI. It then reconciles them with four other sources:

1. the export metadata and the model metadata (`models/*_metadata.json`);
2. the fraud KPI summary (`fraud_kpi_summary.csv`);
3. the committed Phase 9.6 and 9.7 `expected_measure_values.json` files, and a fresh run of the Phase 9.6/9.7 reference generators;
4. the figures stated in the Phase 9.8 brief, at the brief's own precision.

The script stops with an error if anything disagrees: for example, a changed threshold, training rows mixed into a held-out population, or a KPI summary that no longer matches its rows. The output, `validation/expected_measure_values.json`, holds aggregates only, never rows.

## Power BI Desktop run

### Environment

| Item | Value |
|---|---|
| Power BI Desktop | 2.160.1151.0 (MSI install) |
| Analysis Services engine | 17.0.97.16 |
| Machine | Windows 11, 5.9 GB RAM (about 0.6–0.9 GB free with Desktop closed), 125% display scaling |
| Client libraries | ADOMD.NET from the Desktop installation; nothing was installed |

### Procedure

`tools/Invoke-PortfolioDesktopValidation.ps1 -Screenshots`:

1. Starts one new Desktop instance on `pbip/BRI_Portfolio_Intelligence.pbip` and finds that instance's local engine.
2. Waits for the model, then checks its counts: 32 tables, 120 measures, 19 relationships.
3. Runs a full TMSL refresh, so every Power Query integrity check runs on the real exports.
4. Runs the 30 queries in `validation/desktop_validation_queries.json` and records the results in `validation/desktop_run/desktop_results.json`.
5. Captures each page:
   1. Selects the page tab through UI Automation, falling back to a click, and confirms the tab is selected.
   2. Brings the window to the front, because a hidden canvas does not repaint.
   3. Clicks the status bar and moves the pointer away from the page tabs, so no tab tooltip covers the footer.
   4. Waits until consecutive captures are identical, which means the visuals have finished drawing.
   5. Crops the image to the page.
   6. Rejects the capture, and retries up to three times, if the tab is no longer selected or the image is identical to the previous page's.
6. Closes the instance it started.

Then `python src/verify_powerbi_portfolio_desktop_run.py` compares the recorded results with the expected values.

### Results (final run, 2026-12-08)

- Model loaded with 32 tables, 120 measures and 19 relationships.
- The refresh succeeded in 101.4 s. Loaded rows: `Credit Loans` 32,411, `Fraud Transactions` 56,746, `Risk Domain` 2, `Comparison Metric` 15.
- 30 queries ran with 0 engine errors, and 54/54 verifier checks passed.

The checks cover the following:
- Credit and fraud figures equal their Phase 9.6/9.7 values.
- No filter path joins the two domains: filtering one domain leaves the other domain's row counts unchanged.
- The cross-domain matrix returns BLANK on totals.
- The text measures match exactly.

Two earlier refreshes on 2026-12-08, on the same model with earlier layouts, took 105 s and 94.9 s and also passed 54/54.

### Screenshots

The four PNG files are in `validation/desktop_run/screenshots/`. Each is a crop of the Power BI window to the report page: 1326 × 741 physical pixels, which is the 1280 × 720 canvas at Desktop's *Fit to page* zoom. Each was taken on its first attempt, with the tab confirmed as selected and the page fully drawn. I inspected every image.

| Page | File | Inspected for |
|---|---|---|
| 1. Executive portfolio overview | `p1_portfolio_overview.png` | Both domain panels, all 18 KPI cards, both verification notes, the isolation note, the full footer |
| 2. Credit risk intelligence | `p2_credit_risk.png` | Both outcome bars labelled (5,065 and 1,418); all three risk tiers with no scrollbar; all 20 score bands (0.00–0.05 to 0.95–1.00) with no scrollbar; the complete 2 × 2 confusion matrix; the full footer |
| 3. Fraud intelligence | `p3_fraud.png` | All four risk categories, including Very High (70 transactions, 69 frauds); the complete confusion matrix with the Legitimate row; the four error cards; the full footer |
| 4. Cross-domain analysis | `p4_cross_domain.png` | Both context rows; all 15 matrix rows down to the PR-AUC no-skill baseline, with no scrollbar; the full isolation note; the full footer |

No page-tab tooltip, no scrollbar, and no visual cut at the bottom or right edge appears in any of the four images.

### Layout defects found in Desktop and corrected

Earlier captures showed defects that a geometry check on the PBIR files cannot detect, because Desktop draws text and table cells slightly larger than the nominal canvas units. Each was fixed in the generator and then confirmed in Desktop:

| Defect | Cause | Fix |
|---|---|---|
| Right and bottom of every page cut off | The capture script was not DPI-aware, so at 125% scaling it read logical window coordinates (1550 × 830) while the window paints physical pixels (1938 × 1038) | The capture thread runs as per-monitor DPI-aware (`SetThreadDpiAwarenessContext`). The window size and the canvas were not changed. |
| Page-tab tooltip over the footer | Keyboard focus stayed on the tab after it was selected, which keeps its tooltip open | Click the status bar and move the pointer away before capturing |
| Credit tiers and fraud categories scrolled; Very High hidden | Tables too short for Desktop's rendered row height | Taller tables; the middle column on page 2 widened to 412 |
| Score bands hidden behind a horizontal scrollbar | Default category width too large for 20 bands | `preferredCategoryWidth` 12 on a 440-wide chart |
| Confusion matrices cut at the second row | Matrices too short | 156–160 tall |
| Page 4 context table and 15-row matrix scrolled; isolation note truncated | Not enough height for Desktop's rendering | Context table 136 and matrix 370 tall; the isolation note gets two lines |
| Kicker overlapping the title | Text box too tall | Kicker reduced to 22 high |

Every visual stays inside the 1280 × 720 canvas, and no two visuals overlap. `PbipProjectTests` checks this on every test run.

### Run history and reliability

Desktop is close to this machine's memory limit. Earlier attempts on 2026-12-07 show the risks:
- the WebView2 renderer crashed (Windows Application log, APPCRASH, 16:04 and 16:50);
- one run left pages spinning for more than 7 minutes;
- one capture showed page 4's frame while page 1's tab reported itself selected.

The capture script now rejects such images. On 2026-12-08, three consecutive runs completed. Only one Desktop instance ever runs, and no Python process runs at the same time.

## PBIX

**No `.pbix` file was produced, and none is included in this repository.**

### What was attempted

In the final Desktop session, while Desktop was responsive, I opened File → Save as → Browse this device through UI Automation. The standard Windows Save As dialog offered *Save as type: Power BI project files (\*.pbip)*.

The automation could not choose the `.pbix` type: the type selector exposes no UI Automation children, and the dialog closed before a click on it landed. Each time the dialog closed, Desktop saved the open project **as a `.pbip` in place** (title bar: "Last saved … (Power BI Project)"). That happened twice, and no `.pbix` was written anywhere.

I then stopped GUI automation rather than keep retrying. I closed Desktop and regenerated `pbip/` with the generator, so the project matches `build_powerbi_portfolio_pbip.py --check` exactly. I also removed the two files the save had added: `.pbi/cache.abf` (imported rows) and `.pbi/editorSettings.json`. The project's `.gitignore` now also ignores `editorSettings.json`.

### Manual steps to create the PBIX

1. Close every other Power BI Desktop window.
2. Open `docs/powerbi/portfolio/pbip/BRI_Portfolio_Intelligence.pbip` and select **Refresh**. Wait for it to finish (about 2 minutes).
3. Choose **File → Save as → Browse this device**.
4. Set **Save as type** to **Power BI file (\*.pbix)**.
5. Save to `data/processed/powerbi/BRI_Portfolio_Intelligence.pbix`. That folder is Git-ignored (`data/processed/`), and `git check-ignore -v` confirms it.
6. Close Desktop **without saving the project again**, then confirm the project is unchanged:
   ```powershell
   python src/build_powerbi_portfolio_pbip.py --check
   ```
7. Reopen the `.pbix` to confirm that it opens and shows the four pages.

A `.pbix` contains the imported row-level benchmark records, so it must never be committed or shared outside the access controls that apply to the exports. Never save it inside `docs/`.

## Tests

Run with the project's virtual environment (`venv\Scripts\python.exe`), one after another, with Power BI Desktop closed:

```powershell
python -m unittest tests.test_powerbi_portfolio_dashboard
python -m unittest tests.test_powerbi_credit_dashboard
python -m unittest tests.test_powerbi_fraud_dashboard
python -m unittest discover -s tests
```

`tests/test_powerbi_portfolio_dashboard.py` covers the following:
- **Reference helpers:** DAX-style rounding and formats.
- **Expected values:** recomputation and rejection of altered inputs.
- **Model composition:** counts; isolation; renames; reused measure bodies equal to their sources; no composite score.
- **Generated project:** in sync with its generator; geometry; field references; locked page filter; theme; no summed population.
- **Design tokens.**
- **Recorded Desktop run:** verifier passes; detects a wrong value; screenshots exist, were captured on the right tab after rendering, and differ from one another.
- **Documentation.**
- **Regressions:** Phase 9.6/9.7 files, models, API and dashboard unchanged.

The tests that need the Git-ignored exports are skipped when the exports are absent.

## Limitations and outstanding manual checks

- **Visual review by a person:** the screenshots were inspected for the defects listed above, but nobody has reviewed the report interactively (tooltips, cross-filtering clicks, resizing).
- **PBIX:** not produced (see above).
- **Other machines:** the four path parameters hold the development machine's paths, inherited from the Phase 9.6/9.7 `00_Parameters.pq`. Update them before the first refresh elsewhere.
- **`fastCombine`** is false in the model specification. It was not needed: every refresh above succeeded with privacy levels respected and no Formula.Firewall error ([DATA_MODEL.md](DATA_MODEL.md), "Refresh behaviour").
- **Scope:** benchmark evaluation only. The datasets are not live monitoring; the scores are not calibrated loss probabilities; there is no composite score and no publication to the Power BI service.
