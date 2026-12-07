// Query: Fraud Benchmark KPIs        (one row; no relationships)
// The saved held-out KPIs exactly as written by src/export_powerbi_fraud_data.py to
// fraud_kpi_summary.csv. PR-AUC and ROC-AUC come only from here: they are not recomputed in DAX.
// The confusion counts, precision, recall, F1 and prevalence are ALSO recomputed in DAX from the
// scored rows and checked against this row by the [Benchmark KPI Check] measure; the fact query
// additionally fails the refresh if the confusion counts disagree.
let
    Source = Csv.Document(
        File.Contents(FraudExportFolder & "\fraud_kpi_summary.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    ExpectedColumns = {
        "test_total_transactions", "test_actual_fraud_transactions", "test_actual_legitimate_transactions",
        "test_fraud_prevalence", "test_true_positives", "test_false_positives", "test_true_negatives",
        "test_false_negatives", "test_precision", "test_recall", "test_f1_score",
        "test_pr_auc_average_precision", "test_roc_auc", "decision_threshold"},
    SchemaChecked =
        if Table.ColumnNames(Promoted) = ExpectedColumns and Table.RowCount(Promoted) = 1 then Promoted
        else error Error.Record("KPI summary changed", "fraud_kpi_summary.csv must have exactly one row and the 14 documented columns.",
            [columns = Table.ColumnNames(Promoted), rows = Table.RowCount(Promoted)]),
    Typed = Table.TransformColumnTypes(SchemaChecked, {
        {"test_total_transactions", Int64.Type}, {"test_actual_fraud_transactions", Int64.Type},
        {"test_actual_legitimate_transactions", Int64.Type}, {"test_fraud_prevalence", type number},
        {"test_true_positives", Int64.Type}, {"test_false_positives", Int64.Type},
        {"test_true_negatives", Int64.Type}, {"test_false_negatives", Int64.Type},
        {"test_precision", type number}, {"test_recall", type number}, {"test_f1_score", type number},
        {"test_pr_auc_average_precision", type number}, {"test_roc_auc", type number},
        {"decision_threshold", type number}
    }, "en-US"),
    Renamed = Table.RenameColumns(Typed, {
        {"test_total_transactions", "Test Transactions"}, {"test_actual_fraud_transactions", "Actual Fraud"},
        {"test_actual_legitimate_transactions", "Actual Legitimate"}, {"test_fraud_prevalence", "Fraud Prevalence"},
        {"test_true_positives", "True Positives"}, {"test_false_positives", "False Positives"},
        {"test_true_negatives", "True Negatives"}, {"test_false_negatives", "False Negatives"},
        {"test_precision", "Precision"}, {"test_recall", "Recall"}, {"test_f1_score", "F1 Score"},
        {"test_pr_auc_average_precision", "PR-AUC (Average Precision)"}, {"test_roc_auc", "ROC-AUC"},
        {"decision_threshold", "Decision Threshold"}
    }),
    Info = #"Fraud Model Info"{0},
    Kpi = Renamed{0},
    Checked =
        if Kpi[Decision Threshold] <> Info[Decision Threshold] then
            error Error.Record("Threshold mismatch", "fraud_kpi_summary.csv was not produced at the saved 0.35 threshold.", Kpi[Decision Threshold])
        else if Kpi[Test Transactions] <> Info[Test Rows] or Kpi[Actual Fraud] <> Info[Test Fraud Rows] then
            error Error.Record("KPI population mismatch", "fraud_kpi_summary.csv does not describe the held-out test partition in the metadata.",
                [kpi_rows = Kpi[Test Transactions], metadata_rows = Info[Test Rows]])
        else
            Renamed
in
    Checked
