// Query: Credit Model Metrics        (long table; no relationships)
// Held-out test metrics exactly as saved in models/credit_risk_metadata.json, for both stored
// threshold settings. ROC-AUC and PR-AUC come only from here: they are not recomputed in DAX.
// Precision, recall, F1 and the confusion matrix are ALSO recomputed in DAX from the held-out rows
// and checked against these values by the [HO Metrics Check] measure.
let
    Source = Json.Document(File.Contents(CreditModelMetadataFile)),
    Metrics = Source[test_set_metrics],
    Thresholds = Source[decision_thresholds],
    SettingInfo = [
        selected_threshold_0_45 = [Threshold = Thresholds[selected_optimal_threshold], Label = "Selected 0.45 (saved model)", Order = 1],
        default_threshold_0_50 = [Threshold = Thresholds[default_threshold], Label = "Default 0.50 (comparison only)", Order = 2]
    ],
    MetricInfo = {
        {"roc_auc", "ROC-AUC", "ratio", 1},
        {"pr_auc", "PR-AUC", "ratio", 2},
        {"precision", "Precision", "ratio", 3},
        {"recall", "Recall", "ratio", 4},
        {"f1_score", "F1-score", "ratio", 5},
        {"TP", "True positives", "count", 6},
        {"FP", "False positives", "count", 7},
        {"FN", "False negatives", "count", 8},
        {"TN", "True negatives", "count", 9}
    },
    Settings = Record.FieldNames(Metrics),
    Unknown = List.Difference(Settings, Record.FieldNames(SettingInfo)),
    Rows = List.Combine(List.Transform(Settings, (setting) =>
        let
            m = Record.Field(Metrics, setting),
            info = Record.Field(SettingInfo, setting)
        in
            List.Transform(MetricInfo, (mi) => {
                setting, info[Label], info[Threshold], info[Order],
                mi{0}, mi{1}, mi{2}, mi{3},
                if mi{2} = "count" then Record.Field(m[confusion_matrix], mi{0}) else Record.Field(m, mi{0})
            }))),
    Result = #table(
        type table [
            #"Threshold Setting" = text, #"Threshold Label" = text, #"Threshold" = number, #"Threshold Order" = Int64.Type,
            #"Metric Key" = text, #"Metric" = text, #"Value Kind" = text, #"Metric Order" = Int64.Type,
            #"Value" = number
        ],
        Rows),
    Checked =
        if not List.IsEmpty(Unknown) then
            error Error.Record("Unexpected threshold setting", "credit_risk_metadata.json has test_set_metrics entries this report does not describe.", Unknown)
        else
            Result
in
    Checked
