// Query: Credit Model Info        (one row; no relationships)
// Reads models/credit_risk_metadata.json. Fails the refresh rather than guessing if a field is
// missing or the saved threshold is not the established 0.45.
let
    Source = Json.Document(File.Contents(CreditModelMetadataFile)),
    Thresholds = Source[decision_thresholds],
    Partitioning = Source[dataset_partitioning],
    Selected = Thresholds[selected_optimal_threshold],
    Row = {
        Source[model_name],
        Source[model_version],
        Selected,
        Thresholds[default_threshold],
        Thresholds[selection_criterion],
        Partitioning[total_records],
        Partitioning[train_records],
        Partitioning[test_records],
        Partitioning[test_split_ratio],
        Partitioning[portfolio_default_prevalence],
        DateTimeZone.FromText(Source[created_at_utc], [Culture = "en-US"])
    },
    Result = #table(
        type table [
            #"Model Name" = text,
            #"Model Version" = text,
            #"Decision Threshold" = number,
            #"Default Threshold" = number,
            #"Threshold Selection Criterion" = text,
            #"Total Records" = Int64.Type,
            #"Train Records" = Int64.Type,
            #"Test Records" = Int64.Type,
            #"Test Split Ratio" = number,
            #"Portfolio Default Prevalence" = number,
            #"Model Created (UTC)" = datetimezone
        ],
        {Row}),
    Checked =
        if Selected <> 0.45 then
            error Error.Record("Credit threshold changed", "credit_risk_metadata.json selected_optimal_threshold is not 0.45; the report's tier rules would no longer match the saved model.", Selected)
        else
            Result
in
    Checked
