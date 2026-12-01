"""Build the aggregated held-out credit snapshot for the Credit Intelligence workspace.

Reads the existing Phase 9.1 export (data/processed/powerbi/credit_scored.csv) and
keeps only rows with model_partition == "held_out_test". It writes aggregates only
(no row identifiers or applicant attributes) to dashboard/public/data/credit_heldout.json.
The script never re-scores, re-tiers or re-thresholds: it verifies that the exported
predicted_class and risk_tier agree with the saved 0.45 threshold and the established
tier rules, and that the held-out confusion counts match models/credit_risk_metadata.json.
Any failed check aborts without writing output.

Run from dashboard/:  python scripts/build_credit_snapshot.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCORED_CSV = ROOT / "data" / "processed" / "powerbi" / "credit_scored.csv"
EXPORT_METADATA = ROOT / "data" / "processed" / "powerbi" / "credit_dataset_metadata.json"
MODEL_METADATA = ROOT / "models" / "credit_risk_metadata.json"
OUTPUT = ROOT / "dashboard" / "public" / "data" / "credit_heldout.json"

EXPECTED_THRESHOLD = 0.45
TIER_1_UPPER = 0.15
TIERS = ("Tier 1 (Prime)", "Tier 2 (Moderate)", "Tier 3 (High Default Risk)")
PARTITIONS = {"train_in_sample", "held_out_test"}
BAND_WIDTH = 0.1


class SnapshotIntegrityError(RuntimeError):
    """The export does not agree with the saved model's threshold, tiers or metrics."""


def _expected_tier(probability: float, threshold: float) -> str:
    if probability < TIER_1_UPPER:
        return TIERS[0]
    return TIERS[1] if probability < threshold else TIERS[2]


def build_credit_snapshot(scored_csv: Path, export_metadata: dict[str, Any], model_metadata: dict[str, Any]) -> dict[str, Any]:
    threshold = float(model_metadata["decision_thresholds"]["selected_optimal_threshold"])
    if threshold != EXPECTED_THRESHOLD:
        raise SnapshotIntegrityError(f"Model threshold is {threshold}, expected {EXPECTED_THRESHOLD}.")
    export_threshold = float(export_metadata["model"]["decision_threshold"])
    if export_threshold != threshold:
        raise SnapshotIntegrityError(f"Export threshold {export_threshold} differs from model threshold {threshold}.")

    with Path(scored_csv).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"loan_status", "predicted_default_probability", "predicted_class", "risk_tier", "model_partition"}
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise SnapshotIntegrityError(f"Export is missing columns: {sorted(missing)}")
        rows = list(reader)

    export_rows = len(rows)
    declared_rows = export_metadata.get("export", {}).get("row_count")
    if declared_rows is not None and int(declared_rows) != export_rows:
        raise SnapshotIntegrityError(f"Export has {export_rows} rows but its metadata declares {declared_rows}.")
    partitions = {row["model_partition"] for row in rows}
    if not partitions <= PARTITIONS:
        raise SnapshotIntegrityError(f"Unexpected model_partition values: {sorted(partitions - PARTITIONS)}")

    held_out = [row for row in rows if row["model_partition"] == "held_out_test"]
    if not held_out:
        raise SnapshotIntegrityError("The export contains no held_out_test rows.")
    declared_test = export_metadata.get("partitioning", {}).get("held_out_test_rows")
    if declared_test is not None and int(declared_test) != len(held_out):
        raise SnapshotIntegrityError(f"Found {len(held_out)} held-out rows; export metadata declares {declared_test}.")

    tiers = {tier: {"applications": 0, "observed_defaults": 0, "probability_sum": 0.0} for tier in TIERS}
    band_count = round(1 / BAND_WIDTH)
    bands = [{"applications": 0, "observed_defaults": 0, "probability_sum": 0.0} for _ in range(band_count)]
    confusion = {"TP": 0, "FP": 0, "FN": 0, "TN": 0}
    for row in held_out:
        probability = float(row["predicted_default_probability"])
        observed = int(row["loan_status"])
        predicted = int(row["predicted_class"])
        if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
            raise SnapshotIntegrityError("A held-out probability is outside [0, 1].")
        if observed not in (0, 1) or predicted not in (0, 1):
            raise SnapshotIntegrityError("loan_status and predicted_class must be 0 or 1.")
        if predicted != int(probability >= threshold):
            raise SnapshotIntegrityError("An exported predicted_class disagrees with the 0.45 threshold.")
        if row["risk_tier"] != _expected_tier(probability, threshold):
            raise SnapshotIntegrityError("An exported risk_tier disagrees with the established tier rules.")
        tier = tiers[row["risk_tier"]]
        tier["applications"] += 1
        tier["observed_defaults"] += observed
        tier["probability_sum"] += probability
        band = bands[min(int(probability / BAND_WIDTH), band_count - 1)]
        band["applications"] += 1
        band["observed_defaults"] += observed
        band["probability_sum"] += probability
        key = ("TP" if observed else "FP") if predicted else ("FN" if observed else "TN")
        confusion[key] += 1

    expected = model_metadata["test_set_metrics"]["selected_threshold_0_45"]["confusion_matrix"]
    if {key: int(expected[key]) for key in confusion} != confusion:
        raise SnapshotIntegrityError(f"Held-out confusion {confusion} does not match model metadata {expected}.")

    def summarise(group: dict[str, Any]) -> dict[str, Any]:
        count = group["applications"]
        return {
            "applications": count,
            "observed_defaults": group["observed_defaults"],
            "observed_default_rate": group["observed_defaults"] / count if count else None,
            "mean_predicted_default_probability": group["probability_sum"] / count if count else None,
        }

    tier_bounds = [(0.0, TIER_1_UPPER), (TIER_1_UPPER, threshold), (threshold, 1.0)]
    observed_defaults = sum(int(row["loan_status"]) for row in held_out)
    return {
        "source": "Phase 9.1 credit_scored.csv export (held_out_test rows only)",
        "population": "held_out_test",
        "model": {
            "name": model_metadata["model_name"],
            "version": model_metadata.get("model_version"),
            "decision_threshold": threshold,
        },
        "export_rows": export_rows,
        "in_sample_rows_excluded": export_rows - len(held_out),
        "applications": len(held_out),
        "observed_defaults": observed_defaults,
        "observed_default_rate": observed_defaults / len(held_out),
        "mean_predicted_default_probability": sum(float(r["predicted_default_probability"]) for r in held_out) / len(held_out),
        "tier_distribution": [
            {"tier": tier, "lower_bound": low, "upper_bound": high, **summarise(tiers[tier])}
            for tier, (low, high) in zip(TIERS, tier_bounds)
        ],
        "score_bands": [
            {"lower_bound": round(i * BAND_WIDTH, 2), "upper_bound": round((i + 1) * BAND_WIDTH, 2), **summarise(band)}
            for i, band in enumerate(bands)
        ],
        "confusion_matrix": confusion,
        "checks": {
            "predicted_class_matches_threshold": True,
            "risk_tier_matches_rules": True,
            "confusion_matches_model_metadata": True,
        },
    }


def main() -> int:
    for path in (SCORED_CSV, EXPORT_METADATA, MODEL_METADATA):
        if not path.is_file():
            print(f"Missing input: {path}. Run the Phase 9.1 credit export first.", file=sys.stderr)
            return 1
    try:
        snapshot = build_credit_snapshot(
            SCORED_CSV,
            json.loads(EXPORT_METADATA.read_text(encoding="utf-8")),
            json.loads(MODEL_METADATA.read_text(encoding="utf-8")),
        )
    except SnapshotIntegrityError as exc:
        print(f"Snapshot not written: {exc}", file=sys.stderr)
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)} ({snapshot['applications']:,} held-out rows; "
          f"{snapshot['in_sample_rows_excluded']:,} in-sample rows excluded)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
