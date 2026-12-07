// Query: Fraud Model Info        (one row; no relationships)
// Reads data/processed/powerbi/fraud_dataset_metadata.json (export) and
// models/fraud_detection_metadata.json (saved model). Fails the refresh rather than guessing if
// either threshold is not the established 0.35, if the two files disagree on the held-out test
// partition, or if either says the test partition was used for fitting or threshold selection.
let
    Export = Json.Document(File.Contents(FraudExportFolder & "\fraud_dataset_metadata.json")),
    Model = Json.Document(File.Contents(FraudModelMetadataFile)),
    Partitioning = Export[partitioning],
    Dataset = Model[dataset],
    ExportThreshold = Export[model][decision_threshold],
    ModelThreshold = Model[decision_threshold],
    Row = {
        Export[dataset_name],
        Model[model_name],
        Model[model_version],
        Model[algorithm],
        ModelThreshold,
        Export[cleaned_row_count],
        Partitioning[train_rows],
        Partitioning[validation_rows],
        Partitioning[test_rows],
        Partitioning[test_fraud_rows],
        Partitioning[random_state],
        Dataset[partitioning],
        DateTimeZone.FromText(Model[created_at_utc], [Culture = "en-US"])
    },
    Result = #table(
        type table [
            #"Dataset Name" = text,
            #"Model Name" = text,
            #"Model Version" = text,
            #"Algorithm" = text,
            #"Decision Threshold" = number,
            #"Cleaned Rows" = Int64.Type,
            #"Train Rows" = Int64.Type,
            #"Validation Rows" = Int64.Type,
            #"Test Rows" = Int64.Type,
            #"Test Fraud Rows" = Int64.Type,
            #"Random State" = Int64.Type,
            #"Split Method" = text,
            #"Model Created (UTC)" = datetimezone
        ],
        {Row}),
    Checked =
        if ModelThreshold <> 0.35 or ExportThreshold <> 0.35 then
            error Error.Record("Fraud threshold changed", "The saved fraud threshold is not 0.35; the report's predicted classes and risk categories would no longer match the packaged model.",
                [model = ModelThreshold, export = ExportThreshold])
        else if Partitioning[test_rows] <> Dataset[test_rows] or Partitioning[test_fraud_rows] <> Dataset[test_fraud_rows] then
            error Error.Record("Partition mismatch", "fraud_dataset_metadata.json and fraud_detection_metadata.json disagree on the held-out test partition.",
                [export_test_rows = Partitioning[test_rows], model_test_rows = Dataset[test_rows]])
        else if Partitioning[test_partition_used_for_fit_or_threshold_selection] <> false
            or Dataset[test_partition_used_for_fitting_or_threshold_selection] <> false then
            error Error.Record("Test partition not held out", "Metadata says the test partition was used for fitting or threshold selection.", null)
        else
            Result
in
    Checked
