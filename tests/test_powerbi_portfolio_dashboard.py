"""Phase 9.8 tests: the combined Portfolio Intelligence Power BI report.

Checks the independent reference calculations, the composition of the Phase 9.6 credit model and the
Phase 9.7 fraud model into one semantic model (renames, no cross-domain relationship, no composite
score), the generated PBIP project, the recorded Power BI Desktop run (when present), the BRI Ledger
design tokens, the documentation, and that the Phase 9.6 / 9.7 deliverables were not modified.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_powerbi_portfolio_pbip as pbip  # noqa: E402
import build_powerbi_portfolio_reference as ref  # noqa: E402
import verify_powerbi_portfolio_desktop_run as verify  # noqa: E402

PORTFOLIO = ROOT / "docs" / "powerbi" / "portfolio"
EXPECTED_PATH = PORTFOLIO / "validation" / "expected_measure_values.json"
RESULTS_PATH = PORTFOLIO / "validation" / "desktop_run" / "desktop_results.json"
REPORT = PORTFOLIO / "pbip" / "BRI_Portfolio_Intelligence.Report"
SEMANTIC = PORTFOLIO / "pbip" / "BRI_Portfolio_Intelligence.SemanticModel"
TOKENS = json.loads((ROOT / "docs" / "design" / "design_tokens.json").read_text(encoding="utf-8"))
DOCS = ("README.md", "DATA_MODEL.md", "DAX_MEASURES.md", "REPORT_PAGES.md", "VALIDATION.md")
EXPORTS_PRESENT = ref.CREDIT_CSV.is_file() and ref.FRAUD_CSV.is_file()
# Sum of the two held-out populations (6,483 + 56,746). It must never appear as a portfolio size.
SUMMED_POPULATION = re.compile(r"63[,.]?229")


def measure_refs(code: str) -> set[str]:
    code = re.sub(r'"[^"]*"', '""', code)
    return set(re.findall(r"(?<!['\w])\[([^\]]+)\]", code))


MODEL = pbip.load_model()
MEASURES = {m.name: m for m in MODEL.measures}
DOMAIN_MEASURES = {d: {m.name for m in MODEL.measures if m.domain == d} for d in ("credit", "fraud", "shared")}


# ----------------------------------------------------------------------------- reference
class ReferenceHelperTests(unittest.TestCase):
    def test_confusion_and_rates(self):
        c = ref.confusion(pd.Series([1, 1, 0, 0, 1]), pd.Series([1, 0, 1, 0, 1]))
        self.assertEqual(c, {"tp": 2, "fp": 1, "fn": 1, "tn": 1})
        r = ref.rates(c)
        self.assertAlmostEqual(r["precision"], 2 / 3)
        self.assertAlmostEqual(r["recall"], 2 / 3)
        self.assertAlmostEqual(r["f1"], 2 / 3)
        self.assertAlmostEqual(r["false_positive_rate"], 0.5)

    def test_dax_format_matches_power_bi_rounding(self):
        # Values and strings recorded from the Phase 9.8 Desktop run.
        self.assertEqual(ref.dax_format(56746, "#,0"), "56,746")
        self.assertEqual(ref.dax_format(0.2187258985037791, "0.000%"), "21.873%")
        self.assertEqual(ref.dax_format(0.0016741268107003137, "0.000%"), "0.167%")
        self.assertEqual(ref.dax_format(0.9409, "0.00%"), "94.09%")
        self.assertEqual(ref.dax_format(0.45, "0.00"), "0.45")
        self.assertEqual(ref.dax_format(0.125, "0.00"), "0.13")  # half away from zero, as FORMAT does
        with self.assertRaises(ValueError):
            ref.dax_format(1, "0.0")

    def test_brief_reconciliation_uses_the_brief_precision(self):
        credit = {"metrics": {"population": 6483, "positives": 1418, "prevalence": 0.218725, "threshold": 0.45,
                              "precision": 0.955514, "recall": 0.727080, "f1": 0.825791, "roc_auc": 0.9409,
                              "pr_auc": 0.8955}}
        fraud = {"metrics": {"population": 56746, "positives": 95, "prevalence": 0.0016741, "threshold": 0.35,
                             "tp": 71, "fp": 2, "tn": 56649, "fn": 24, "precision": 0.972603, "recall": 0.747368,
                             "f1": 0.845238, "roc_auc": 0.972476, "pr_auc": 0.829731}}
        self.assertTrue(all(r["match"] for r in ref.reconcile_brief(credit, fraud)))
        fraud["metrics"]["fp"] = 3
        bad = [r for r in ref.reconcile_brief(credit, fraud) if not r["match"]]
        self.assertEqual([(r["domain"], r["item"]) for r in bad], [("fraud", "fp")])

    def test_metric_list_matches_power_query_and_dax(self):
        pq = (PORTFOLIO / "power_query" / "02_Comparison_Metric.pq").read_text(encoding="utf-8")
        rows = re.findall(r'\{\s*"([a-z0-9_]+)",\s*"([^"]+)",\s*(\d+),\s*"[^"]*",\s*"([^"]+)"', pq)
        self.assertEqual([(k, int(o), f) for k, _, o, f in rows],
                         [(k, i, f) for i, (k, _, f) in enumerate(ref.METRICS, start=1)])
        body = MEASURES["Domain Metric Value"].body
        credit_part, fraud_part = body.split('"fraud",', 1)
        keys = [k for k, _, _ in ref.METRICS]
        self.assertEqual(re.findall(r'"([a-z0-9_]+)",\s*\[', credit_part), keys)
        self.assertEqual(re.findall(r'"([a-z0-9_]+)",\s*\[', fraud_part), keys)


@unittest.skipUnless(EXPORTS_PRESENT, "Phase 9.1 exports are not present")
class ReferenceBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = ref.load_inputs()
        cls.reference = ref.build_reference(**cls.inputs)

    def test_committed_reference_is_current(self):
        committed = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
        self.assertEqual(committed, json.loads(json.dumps(ref.clean(self.reference))))

    def test_established_benchmark_figures(self):
        c, f = self.reference["credit"]["metrics"], self.reference["fraud"]["metrics"]
        self.assertEqual((c["population"], c["positives"], c["threshold"]), (6483, 1418, 0.45))
        self.assertEqual((c["tp"], c["fp"], c["fn"], c["tn"]), (1031, 48, 387, 5017))
        self.assertEqual((f["population"], f["positives"], f["threshold"]), (56746, 95, 0.35))
        self.assertEqual((f["tp"], f["fp"], f["fn"], f["tn"]), (71, 2, 24, 56649))
        for m in (c, f):
            self.assertEqual(m["tp"] + m["fp"] + m["fn"] + m["tn"], m["population"])
            self.assertEqual(m["tp"] + m["fn"], m["positives"])
            self.assertEqual(m["pr_auc_baseline"], m["prevalence"])

    def test_every_reconciliation_agrees(self):
        rec = self.reference["reconciliation"]
        self.assertTrue(all(r["match"] for r in rec["phase_reference_files"]))
        self.assertTrue(rec["phase_generators"]["credit_generator_agrees"])
        self.assertTrue(rec["phase_generators"]["fraud_generator_agrees"])
        self.assertTrue(all(r["match"] for r in rec["brief_values"]), rec["brief_values"])

    def test_domains_are_separate_and_never_summed(self):
        sep = self.reference["domain_separation"]
        self.assertFalse(sep["combined_population_reported"])
        self.assertFalse(sep["composite_score"])
        self.assertNotEqual(*sep["different_units"])
        text = EXPECTED_PATH.read_text(encoding="utf-8")
        self.assertIsNone(SUMMED_POPULATION.search(text))
        for row in self.reference["cross_domain"]["matrix"]:
            self.assertEqual(set(row) - {"Metric Order", "Metric Key", "Metric", "Display Format"}, {"credit", "fraud"})

    def test_credit_page_uses_only_the_held_out_partition(self):
        page = self.reference["credit"]["page"]
        self.assertEqual(page["Total Loans"], 6483)
        self.assertEqual(sum(g["Total Loans"] for g in page["by_grade"]), 6483)
        self.assertEqual(sum(t["Total Loans"] for t in page["by_risk_tier"]), 6483)
        self.assertEqual(sum(b["HO Loans"] for b in page["score_bands"]), 6483)
        self.assertEqual([t["Total Loans"] for t in page["by_risk_tier"]], [4530, 874, 1079])

    def test_prevalence_ratio_and_text_measures(self):
        cross = self.reference["cross_domain"]
        self.assertAlmostEqual(cross["prevalence_ratio_credit_to_fraud"], 0.2187258985 / 0.0016741268, places=3)
        self.assertIn("about 131 times rarer", cross["texts"]["Prevalence Context Note"])
        self.assertEqual(cross["texts"]["Credit Population Note"],
                         "6,483 held-out loan applications · 1,418 observed defaults · threshold 0.45")

    def test_rejects_a_changed_threshold_or_inconsistent_metadata(self):
        model = copy.deepcopy(self.inputs["credit_model"])
        model["decision_thresholds"]["selected_optimal_threshold"] = 0.5
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(**{**self.inputs, "credit_model": model})
        kpi = dict(self.inputs["fraud_kpi"])
        kpi["test_false_positives"] = kpi["test_false_positives"] + 1
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(**{**self.inputs, "fraud_kpi": kpi})
        phase = copy.deepcopy(self.inputs["fraud_phase"])
        phase["classification_performance"]["Recall"] = 0.9
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(**{**self.inputs, "fraud_phase": phase})

    def test_rejects_held_out_rows_mixed_with_training_rows(self):
        frame = self.inputs["fraud_frame"].copy()
        frame.loc[frame.index[0], "evaluation_partition"] = "train"
        with self.assertRaises(ref.ReferenceIntegrityError):
            ref.build_reference(**{**self.inputs, "fraud_frame": frame})


# ----------------------------------------------------------------------------- semantic model
class ModelCompositionTests(unittest.TestCase):
    def test_object_counts(self):
        self.assertEqual(len(MODEL.tables), 32)
        self.assertEqual(len(MODEL.measures), 120)
        self.assertEqual(len(MODEL.relationships), 19)
        self.assertEqual(len(MODEL.queries), 30)
        self.assertEqual({d: len(v) for d, v in DOMAIN_MEASURES.items()}, {"credit": 61, "fraud": 51, "shared": 8})

    def test_no_relationship_crosses_domains_or_touches_shared_tables(self):
        self.assertEqual(MODEL.spec["relationships"], [])
        self.assertEqual(MODEL.spec["cross_domain_relationships"], [])
        for ft, _, tt, _ in MODEL.relationships:
            self.assertEqual(MODEL.tables[ft].domain, MODEL.tables[tt].domain, (ft, tt))
            self.assertNotEqual(MODEL.tables[ft].domain, "shared")
        tmdl = (SEMANTIC / "definition" / "relationships.tmdl").read_text(encoding="utf-8")
        self.assertNotIn("crossFilteringBehavior", tmdl)  # single direction everywhere (the default)
        self.assertNotIn("Risk Domain", tmdl)
        self.assertNotIn("Comparison Metric", tmdl)

    def test_relationships_are_the_domain_models_own(self):
        for domain, d in MODEL.spec["domains"].items():
            sub = json.loads((PORTFOLIO / d["semantic_model"]).resolve().read_text(encoding="utf-8"))
            mine = sorted((ft, fc, tt, tc) for ft, fc, tt, tc in MODEL.relationships if MODEL.tables[ft].domain == domain)
            rn = d["renames"]["tables"]
            theirs = []
            for r in sub["relationships"]:
                (ft, fc), (tt, tc) = (re.match(r"(.+)\[(.+)\]", r[k]).groups() for k in ("from", "to"))
                theirs.append((rn.get(ft, ft), fc, rn.get(tt, tt), tc))
            self.assertEqual(mine, sorted(theirs))

    def test_only_colliding_names_are_renamed(self):
        for domain, d in MODEL.spec["domains"].items():
            for old, new in d["renames"]["measures"].items():
                self.assertIn(new, MEASURES)
                self.assertEqual(MEASURES[new].domain, domain)
                self.assertNotIn(old, MEASURES)
            for new in d["renames"]["tables"].values():
                self.assertEqual(MODEL.tables[new].domain, domain)
        a, b = (MODEL.spec["domains"][k]["renames"] for k in ("credit", "fraud"))
        for kind in ("queries", "tables", "measures"):
            self.assertEqual(set(a[kind]), set(b[kind]), "a rename is only justified by a name both domains use")

    def test_reused_measures_equal_their_source_after_renaming(self):
        for domain, d in MODEL.spec["domains"].items():
            text = (PORTFOLIO / d["dax"]).resolve().read_text(encoding="utf-8")
            source = pbip.parse_measures(text, d["dax"], domain)
            self.assertEqual(len(source), len(DOMAIN_MEASURES[domain]))
            for m in source:
                new = d["renames"]["measures"].get(m.name, m.name)
                combined = MEASURES[new]
                self.assertEqual(combined.body, pbip.rename_dax(m.body, d["renames"], d["measure_table"]))
                self.assertEqual((combined.folder, combined.format_string), (m.folder, m.format_string))
                if not any(f"[{old}]" in m.body or f"'{old}'" in m.body
                           for old in [*d["renames"]["measures"], *d["renames"]["tables"]]):
                    self.assertEqual(combined.body, m.body, f"[{m.name}] changed without a rename")

    def test_column_references_are_not_renamed(self):
        # 'Credit Model Info'[Decision Threshold] is a column, not the renamed measure.
        self.assertIn("'Credit Model Info'[Decision Threshold]", MEASURES["Credit Decision Threshold"].body)

    def test_domain_measures_never_reference_the_other_domain(self):
        for domain, other in (("credit", "fraud"), ("fraud", "credit")):
            other_tables = {t for t, v in MODEL.tables.items() if v.domain == other}
            for name in DOMAIN_MEASURES[domain]:
                body = MEASURES[name].body
                self.assertFalse(measure_refs(body) & (DOMAIN_MEASURES[other] - DOMAIN_MEASURES[domain]), name)
                self.assertFalse([t for t in other_tables if f"'{t}'" in body], name)

    def test_no_composite_score(self):
        body = MEASURES["Domain Metric Value"].body
        credit_part, fraud_part = body.split('"fraud",', 1)
        self.assertLessEqual(measure_refs(credit_part), DOMAIN_MEASURES["credit"])
        self.assertLessEqual(measure_refs(fraud_part), DOMAIN_MEASURES["fraud"])
        # Measures that read both domains only place the two figures in text, side by side.
        text_only = {"Prevalence Context Note", "Portfolio Scope Statement"}
        for name in DOMAIN_MEASURES["shared"] - {"Domain Metric Value"}:
            refs = measure_refs(MEASURES[name].body)
            if refs & DOMAIN_MEASURES["credit"] and refs & DOMAIN_MEASURES["fraud"]:
                self.assertIn(name, text_only)
        self.assertNotRegex(MEASURES["Portfolio Scope Statement"].body, r"\]\s*\+\s*\[")
        self.assertIn("DIVIDE ( CreditRate, FraudRate )", MEASURES["Prevalence Context Note"].body)
        for name in DOMAIN_MEASURES["shared"]:
            self.assertNotRegex(name.lower(), r"composite|combined|blended|overall score")

    def test_shared_tables_are_disconnected_descriptive_tables(self):
        for name in ("Risk Domain", "Comparison Metric", "Portfolio Measures"):
            self.assertEqual(MODEL.tables[name].domain, "shared")
        pq = (PORTFOLIO / "power_query" / "01_Risk_Domain.pq").read_text(encoding="utf-8")
        self.assertNotRegex(pq, r"\b(6,?483|56,?746|1,?418)\b", "figures come from measures, not typed-in text")
        self.assertNotIn("File.Contents", pq)

    def test_every_measure_has_folder_format_and_description(self):
        for m in MODEL.measures:
            self.assertTrue(m.folder and m.format_string and m.description, m.name)


# ----------------------------------------------------------------------------- PBIP project
class PbipProjectTests(unittest.TestCase):
    def test_project_is_in_sync_with_its_sources(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pbip.main(["--check"])
        self.assertEqual(code, 0, out.getvalue())

    def test_project_files(self):
        root = PORTFOLIO / "pbip"
        self.assertTrue((root / "BRI_Portfolio_Intelligence.pbip").is_file())
        pbir = json.loads((REPORT / "definition.pbir").read_text(encoding="utf-8"))
        self.assertEqual(pbir["datasetReference"]["byPath"]["path"], "../BRI_Portfolio_Intelligence.SemanticModel")
        self.assertFalse(list(root.rglob("*.pbix")), "a PBIX may only come from Power BI Desktop's Save As")
        for path in REPORT.rglob("*.json"):
            json.loads(path.read_text(encoding="utf-8"))

    def test_theme_is_the_phase_9_6_theme_unchanged(self):
        theme = REPORT / "StaticResources" / "RegisteredResources" / "BRI_Ledger_theme.json"
        source = ROOT / "docs" / "powerbi" / "credit_risk" / "theme" / "BRI_Ledger_theme.json"
        self.assertEqual(hashlib.sha256(theme.read_bytes()).hexdigest(), hashlib.sha256(source.read_bytes()).hexdigest())

    def test_four_pages_with_isolated_interactions(self):
        meta = json.loads((REPORT / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["pageOrder"], ["p1_portfolio_overview", "p2_credit_risk", "p3_fraud", "p4_cross_domain"])
        for page_id in meta["pageOrder"]:
            page = json.loads((REPORT / "definition" / "pages" / page_id / "page.json").read_text(encoding="utf-8"))
            for interaction in page.get("visualInteractions", []):
                self.assertEqual(interaction["type"], "NoFilter")

    def test_credit_page_is_locked_to_the_held_out_partition(self):
        page = json.loads((REPORT / "definition" / "pages" / "p2_credit_risk" / "page.json").read_text(encoding="utf-8"))
        filters = page["filterConfig"]["filters"]
        self.assertEqual(len(filters), 1)
        f = filters[0]
        self.assertTrue(f["isLockedInViewMode"])
        self.assertEqual(f["field"]["Column"]["Property"], "Model Partition Key")
        self.assertEqual(f["filter"]["Where"][0]["Condition"]["In"]["Values"], [[{"Literal": {"Value": "'held_out_test'"}}]])
        for other in ("p1_portfolio_overview", "p3_fraud", "p4_cross_domain"):
            page = json.loads((REPORT / "definition" / "pages" / other / "page.json").read_text(encoding="utf-8"))
            self.assertFalse(page.get("filterConfig", {}).get("filters"))

    def test_every_visual_lies_inside_the_canvas_without_overlap(self):
        for path in (REPORT / "definition" / "pages").glob("*/page.json"):
            page = json.loads(path.read_text(encoding="utf-8"))
            boxes = []
            for vpath in (path.parent / "visuals").glob("*/visual.json"):
                pos = json.loads(vpath.read_text(encoding="utf-8"))["position"]
                x, y, w, h = pos["x"], pos["y"], pos["width"], pos["height"]
                self.assertTrue(0 <= x and 0 <= y and x + w <= page["width"] and y + h <= page["height"],
                                f"{vpath.parent.name} on {page['name']} leaves the {page['width']}x{page['height']} canvas")
                boxes.append((vpath.parent.name, x, y, w, h))
            for i, (na, xa, ya, wa, ha) in enumerate(boxes):
                for nb, xb, yb, wb, hb in boxes[i + 1:]:
                    overlap = xa < xb + wb and xb < xa + wa and ya < yb + hb and yb < ya + ha
                    self.assertFalse(overlap, f"{na} overlaps {nb} on {page['name']}")

    def test_every_visual_field_exists_in_the_model(self):
        for path in REPORT.rglob("visual.json"):
            text = path.read_text(encoding="utf-8")
            for entity, prop in re.findall(r'"Entity": "([^"]+)"\s*\}\s*\},\s*"Property": "([^"]+)"', text):
                self.assertIn(entity, MODEL.tables, path)
                cols = MODEL.tables[entity].columns
                self.assertTrue(prop in cols or prop in MEASURES, f"{entity}[{prop}] in {path}")

    def test_report_never_shows_a_summed_population(self):
        for path in list((PORTFOLIO / "pbip").rglob("*")) + list(PORTFOLIO.glob("*.md")):
            if path.is_file() and path.suffix in {".json", ".tmdl", ".md", ".pbir", ".pbism"}:
                self.assertIsNone(SUMMED_POPULATION.search(path.read_text(encoding="utf-8")), path)

    def test_validation_queries_document(self):
        doc = json.loads((PORTFOLIO / "validation" / "desktop_validation_queries.json").read_text(encoding="utf-8"))
        ids = [q["id"] for q in doc["queries"]]
        self.assertEqual(len(ids), 30)
        self.assertEqual(len(set(ids)), 30)
        self.assertEqual(sum(i.startswith("shared_") for i in ids), 10)


class DesignTokenTests(unittest.TestCase):
    def test_generator_colours_come_from_design_tokens(self):
        c = TOKENS["color"]
        expected = {**c["surface"], **c["text"], "primary": c["data"]["primary"], "teal": c["data"]["categorical"][1],
                    **c["data"]["outcome"], **c["data"]["fraudOutcome"], "verified": c["accent"]["forest"]}
        for key, value in pbip.TOKENS.items():
            self.assertEqual(value.upper(), expected[key].upper(), key)

    def test_report_uses_only_token_colours(self):
        c = TOKENS["color"]
        allowed = set()
        stack = [c]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, str) and node.startswith("#"):
                allowed.add(node.upper())
        for path in (REPORT / "definition").rglob("*.json"):
            for colour in re.findall(r"'(#[0-9A-Fa-f]{6})'", path.read_text(encoding="utf-8")):
                self.assertIn(colour.upper(), allowed, f"{colour} in {path}")


# ----------------------------------------------------------------------------- Desktop run
@unittest.skipUnless(RESULTS_PATH.is_file(), "no recorded Power BI Desktop run")
class DesktopRunTests(unittest.TestCase):
    def test_recorded_run_matches_the_reference(self):
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8-sig"))
        checks = verify.verify(results, json.loads(EXPECTED_PATH.read_text(encoding="utf-8")),
                               json.loads(ref.CREDIT_PHASE_REFERENCE.read_text(encoding="utf-8")),
                               json.loads(ref.FRAUD_PHASE_REFERENCE.read_text(encoding="utf-8")))
        failed = [c for c in checks if not c["passed"]]
        self.assertFalse(failed)
        self.assertGreater(len(checks), 40)

    def test_screenshots_listed_in_the_run_exist(self):
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8-sig"))
        for shot in results.get("screenshots", []):
            self.assertTrue((RESULTS_PATH.parent / shot["file"]).is_file(), shot)

    def test_every_page_was_captured_rendered_and_on_the_right_tab(self):
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8-sig"))
        shots = results.get("screenshots", [])
        pages = json.loads((REPORT / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
        self.assertEqual([s["page"] for s in shots], pages)
        for shot in shots:
            self.assertIn(shot["navigated"], ("select", "click"), shot)
            self.assertTrue(shot["rendering_stable"], shot)
            self.assertTrue(shot.get("selected_at_capture"), shot)
            self.assertFalse(shot.get("identical_to_previous_capture"), shot)
            self.assertNotIn("not detected", shot["size"], shot)
        hashes = {hashlib.sha256((RESULTS_PATH.parent / s["file"]).read_bytes()).hexdigest() for s in shots}
        self.assertEqual(len(hashes), len(shots), "two pages produced the same image")

    def test_verifier_detects_a_wrong_value(self):
        results = json.loads(RESULTS_PATH.read_text(encoding="utf-8-sig"))
        for q in results["queries"]:
            if q["id"] == "shared_21":
                q["rows"][0][0] += 1
        checks = verify.verify(results, json.loads(EXPECTED_PATH.read_text(encoding="utf-8")),
                               json.loads(ref.CREDIT_PHASE_REFERENCE.read_text(encoding="utf-8")),
                               json.loads(ref.FRAUD_PHASE_REFERENCE.read_text(encoding="utf-8")))
        self.assertEqual([c["check"] for c in checks if not c["passed"]], ["P1 executive overview"])


# ----------------------------------------------------------------------------- docs and regressions
class DocumentationTests(unittest.TestCase):
    def test_documents_exist_and_state_the_boundaries(self):
        text = ""
        for name in DOCS:
            path = PORTFOLIO / name
            self.assertTrue(path.is_file(), name)
            text += path.read_text(encoding="utf-8").lower()
        for phrase in ("not live monitoring", "calibrated", "composite", "held-out", "power bi desktop",
                       "pbix", "fastcombine"):
            self.assertIn(phrase, text)

    def test_root_docs_mention_phase_9_8(self):
        self.assertIn("Phase 9.8", (ROOT / "README.md").read_text(encoding="utf-8"))
        guide = next(ROOT.rglob("POWER_BI_DATA_GUIDE.md"))
        self.assertIn("portfolio", guide.read_text(encoding="utf-8").lower())


class RegressionTests(unittest.TestCase):
    def test_phase_9_6_and_9_7_deliverables_are_unchanged(self):
        try:
            out = subprocess.run(["git", "status", "--porcelain", "--", "docs/powerbi/credit_risk", "docs/powerbi/fraud",
                                  "src/build_powerbi_credit_reference.py", "src/build_powerbi_fraud_reference.py",
                                  "models", "api", "dashboard"],
                                 cwd=ROOT, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            self.skipTest(f"git unavailable: {exc}")
        if out.returncode != 0:
            self.skipTest("not a git checkout")
        self.assertEqual(out.stdout.strip(), "")

    def test_thresholds_are_the_established_ones(self):
        self.assertEqual(ref.CREDIT_THRESHOLD, 0.45)
        self.assertEqual(ref.FRAUD_THRESHOLD, 0.35)
        self.assertFalse(pbip.FAST_COMBINE)


if __name__ == "__main__":
    unittest.main()
