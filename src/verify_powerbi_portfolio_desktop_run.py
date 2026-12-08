"""Compare a recorded Power BI Desktop run of the Phase 9.8 Portfolio report with the independent reference.

Input:  docs/powerbi/portfolio/validation/desktop_run/desktop_results.json
        (written by docs/powerbi/portfolio/tools/Invoke-PortfolioDesktopValidation.ps1 from a real Desktop session)
Expect: docs/powerbi/portfolio/validation/expected_measure_values.json  (src/build_powerbi_portfolio_reference.py)
        docs/powerbi/credit_risk/validation/expected_measure_values.json (Phase 9.6)
        docs/powerbi/fraud/validation/expected_measure_values.json       (Phase 9.7)

This script only reads recorded results; it never claims a Desktop run that did not happen. If no results
file exists it says so and exits 2.

Usage:
    python src/verify_powerbi_portfolio_desktop_run.py [results.json]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
PORTFOLIO = ROOT / "docs" / "powerbi" / "portfolio"
RESULTS = PORTFOLIO / "validation" / "desktop_run" / "desktop_results.json"
EXPECTED = PORTFOLIO / "validation" / "expected_measure_values.json"
CREDIT_PHASE = ROOT / "docs" / "powerbi" / "credit_risk" / "validation" / "expected_measure_values.json"
FRAUD_PHASE = ROOT / "docs" / "powerbi" / "fraud" / "validation" / "expected_measure_values.json"
REL_TOL = 1e-8

EXPECTED_MODEL = {"tables": 32, "measures": 120, "relationships": 19}
EXPECTED_ROWS = {"Credit Loans": 32411, "Fraud Transactions": 56746, "Risk Domain": 2, "Comparison Metric": 15}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def name(column: str) -> str:
    """'Table[Column]' or '[Measure]' -> the text inside the last brackets."""
    found = re.findall(r"\[([^\]]*)\]", column)
    return found[-1] if found else column


def same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= REL_TOL * max(1.0, abs(b))
    return a == b


class Verifier:
    def __init__(self, results: dict[str, Any]):
        self.results = results
        self.queries = {q["id"]: q for q in results.get("queries", [])}
        self.checks: list[dict[str, Any]] = []

    def check(self, label: str, ok: bool, detail: str = "") -> None:
        self.checks.append({"check": label, "passed": bool(ok), "detail": detail})

    def records(self, query_id: str) -> list[dict[str, Any]]:
        q = self.queries.get(query_id)
        if q is None or q.get("status") != "ok":
            self.check(f"{query_id} present and ran", False, "missing or errored")
            return []
        cols = [name(c) for c in q["columns"]]
        return [dict(zip(cols, row)) for row in q["rows"]]

    def compare(self, label: str, actual: dict[str, Any], expected: dict[str, Any]) -> None:
        bad = {k: (actual.get(k), v) for k, v in expected.items() if not same(actual.get(k), v)}
        self.check(label, not bad, "" if not bad else f"actual vs expected: {bad}")


def verify(results: dict[str, Any], expected: dict[str, Any], credit_phase: dict[str, Any],
           fraud_phase: dict[str, Any]) -> list[dict[str, Any]]:
    v = Verifier(results)
    cm, fm = expected["credit"]["metrics"], expected["fraud"]["metrics"]
    page = expected["credit"]["page"]

    # --- execution facts
    v.check("refresh succeeded", results.get("refresh", {}).get("status") == "succeeded",
            str(results.get("refresh")))
    v.compare("model object counts", results.get("model", {}), EXPECTED_MODEL)
    v.compare("table row counts after refresh", results.get("row_counts", {}), EXPECTED_ROWS)
    errored = [q["id"] for q in results.get("queries", []) if q.get("status") != "ok"]
    v.check("every validation query ran without an engine error", not errored and len(v.queries) == 30,
            f"{len(v.queries)} queries; errored: {errored}")

    # --- Phase 9.6 queries, against the Phase 9.6 reference
    rows = v.records("credit_01")
    if rows:
        exp = {k: val for k, val in credit_phase["portfolio_unfiltered"].items() if k in rows[0]}
        v.compare("credit: unfiltered portfolio KPIs = Phase 9.6 reference", rows[0], exp)
    rows = v.records("credit_04")
    ho = {"HO Applicants": cm["population"], "HO TP": cm["tp"], "HO FP": cm["fp"], "HO FN": cm["fn"],
          "HO TN": cm["tn"], "HO Precision": cm["precision"], "HO Recall": cm["recall"], "HO F1": cm["f1"],
          "HO ROC-AUC": cm["roc_auc"], "HO PR-AUC": cm["pr_auc"]}
    for r in rows:
        v.compare(f"credit isolation '{r['Scenario']}': held-out metrics unchanged", r, ho)
    controls = {r["Portfolio Loans (control, must change)"] for r in rows}
    v.check("credit isolation: the control count does change under filters", len(controls) > 1, str(controls))
    for qid in ("credit_07", "credit_08"):
        total = [r for r in v.records(qid) if r.get("Is Total")]
        v.check(f"{qid}: held-out total is {cm['population']:,}",
                len(total) == 1 and total[0]["HO Loans"] == cm["population"], str(total))

    # --- Phase 9.7 queries, against the Phase 9.7 reference
    rows = v.records("fraud_09")
    if rows:
        exp = {k: val for k, val in fraud_phase["benchmark_overview"].items() if k in rows[0]}
        v.compare("fraud: benchmark overview = Phase 9.7 reference", rows[0], exp)
    rows = v.records("fraud_10")
    if rows:
        v.compare("fraud: classification performance", rows[0], {
            "True Positives": fm["tp"], "False Positives": fm["fp"], "True Negatives": fm["tn"],
            "False Negatives": fm["fn"], "Precision": fm["precision"], "Recall": fm["recall"], "F1 Score": fm["f1"],
            "ROC-AUC": fm["roc_auc"], "PR-AUC": fm["pr_auc"], "Decision Threshold": fm["threshold"]})
    rows = v.records("fraud_11")
    for r in rows:
        v.compare(f"fraud isolation '{r['Scenario']}': benchmark metrics unchanged", r, {
            "Total Test Transactions": fm["population"], "Actual Fraud": fm["positives"], "TP": fm["tp"],
            "FP": fm["fp"], "TN": fm["tn"], "FN": fm["fn"], "Precision": fm["precision"], "Recall": fm["recall"],
            "F1": fm["f1"]})
    controls = {r["Rows under filter (control, must change)"] for r in rows}
    v.check("fraud isolation: the control count does change under filters", len(controls) > 1, str(controls))
    total = [r for r in v.records("fraud_13") if r.get("Is Total")]
    v.check(f"fraud_13: probability bands total {fm['population']:,}",
            len(total) == 1 and total[0]["Transactions"] == fm["population"], str(total))
    cells = {(r["Actual Outcome"], r["Predicted Outcome"]): r["Count"] for r in v.records("fraud_20")}
    v.check("fraud confusion matrix under a predicted-outcome filter",
            cells == {("Fraud", "Flagged as fraud"): fm["tp"], ("Legitimate", "Flagged as fraud"): fm["fp"],
                      ("Fraud", "Not flagged"): fm["fn"], ("Legitimate", "Not flagged"): fm["tn"]}, str(cells))

    # --- Phase 9.8 queries, against the Phase 9.8 reference
    rows = v.records("shared_21")
    if rows:
        v.compare("P1 executive overview", rows[0], {
            "Credit Held-out Applicants": cm["population"], "Credit Observed Defaults": cm["positives"],
            "Credit Default Rate": cm["prevalence"], "Credit Threshold": cm["threshold"],
            "Credit Precision": cm["precision"], "Credit Recall": cm["recall"], "Credit F1": cm["f1"],
            "Credit ROC-AUC": cm["roc_auc"], "Credit PR-AUC": cm["pr_auc"],
            "Fraud Test Transactions": fm["population"], "Fraud Cases": fm["positives"],
            "Fraud Prevalence": fm["prevalence"], "Fraud Threshold": fm["threshold"],
            "Fraud Precision": fm["precision"], "Fraud Recall": fm["recall"], "Fraud F1": fm["f1"],
            "Fraud ROC-AUC": fm["roc_auc"], "Fraud PR-AUC": fm["pr_auc"]})
    got = {(r["Metric Key"], r["Domain Key"]): (r["Value"], r["Display"]) for r in v.records("shared_22")}
    want = {(m["Metric Key"], d): (m[d]["value"], m[d]["display"])
            for m in expected["cross_domain"]["matrix"] for d in ("credit", "fraud")}
    bad = {k: (got.get(k), w) for k, w in want.items()
           if k not in got or not same(got[k][0], w[0]) or got[k][1] != w[1]}
    v.check(f"P2 cross-domain matrix: {len(want)} values and display strings", not bad and len(got) == len(want),
            str(bad) if bad else "")
    rows = v.records("shared_23")
    v.check("P3 no cross-domain totals (all BLANK)", rows == [{k: None for k in rows[0]}] if rows else False, str(rows))
    rows = v.records("shared_24")
    if rows:
        base = rows[0]
        credit_cols = ["Credit Total Loans", "Credit HO Applicants", "Credit HO Precision"]
        fraud_cols = ["Fraud Test Transactions", "Fraud Precision"]
        for r in rows[1:]:
            scenario = r["Scenario"]
            if not scenario.startswith("Credit filters"):
                v.compare(f"P4 '{scenario}': credit figures unchanged", r, {c: base[c] for c in credit_cols + ["Credit Rows"]})
            if not scenario.startswith("Fraud filters"):
                v.compare(f"P4 '{scenario}': fraud row count unchanged", r, {"Fraud Rows": base["Fraud Rows"]})
            v.compare(f"P4 '{scenario}': fraud benchmark figures unchanged", r, {c: base[c] for c in fraud_cols})
        v.check("P4 controls: each domain's own filters do change its row count",
                any(r["Credit Rows"] != base["Credit Rows"] for r in rows)
                and any(r["Fraud Rows"] != base["Fraud Rows"] for r in rows))
    rows = v.records("shared_25")
    if rows:
        v.compare("P5 credit page population (held-out page filter)", rows[0], {
            k: page[k] for k in ("Total Loans", "Defaulted Loans", "Non-defaulted Loans", "Default Rate",
                                 "Average Predicted Default Probability")} | {"HO Applicants": cm["population"]})
    got = {r["Loan Grade"]: r for r in v.records("shared_26")}
    for g in page["by_grade"]:
        v.compare(f"P6 credit page grade {g['Loan Grade']}", got.get(g["Loan Grade"], {}), g)
    got = {r["Risk Tier"]: r for r in v.records("shared_27")}
    for t in page["by_risk_tier"]:
        v.compare(f"P6 credit page {t['Risk Tier']}", got.get(t["Risk Tier"], {}), t)
    got = {r["Outcome"]: r["Total Loans"] for r in v.records("shared_28")}
    v.check("P6 credit page outcomes", got == page["by_outcome"], str(got))
    rows = v.records("shared_29")
    if rows:
        r = rows[0]
        ok = (r["Domain Isolation Check"].startswith("Verified") and r["HO Metrics Check"].startswith("Verified")
              and r["Benchmark KPI Check"].startswith("Verified") and r["Tier Rule Check"].startswith("Tier rules match")
              and r["Threshold Check"].startswith("Threshold 0.35 matches"))
        v.check("P7 built-in model checks all report verified", ok, "" if ok else str(r))
    rows = v.records("shared_30")
    if rows:
        v.compare("P8 text measures", rows[0], expected["cross_domain"]["texts"])
    return v.checks


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else RESULTS
    if not path.is_file():
        print(f"No recorded Desktop run at {path}. Run Invoke-PortfolioDesktopValidation.ps1 in Power BI Desktop first.")
        return 2
    checks = verify(load(path), load(EXPECTED), load(CREDIT_PHASE), load(FRAUD_PHASE))
    failed = [c for c in checks if not c["passed"]]
    for c in checks:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['check']}" + (f"  -- {c['detail']}" if not c["passed"] else ""))
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed against the recorded Desktop run "
          f"({load(path).get('recorded_at_utc')})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
