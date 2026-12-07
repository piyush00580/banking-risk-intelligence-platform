// Query: Fraud Transactions        (fact table; one row per held-out benchmark test transaction)
//
// Source: the Phase 9.1 export data/processed/powerbi/fraud_test_scored.csv (56,746 rows, all in the
// held_out_test partition of the stratified 64/16/20 split, random_state 42). The export is read
// as-is: no re-scoring, re-categorising or threshold change.
//
// Refresh-time integrity checks (the refresh fails instead of loading inconsistent data):
//   * exactly the 37 documented columns, in order, including the 30 raw features Time, V1-V28, Amount;
//   * no missing or non-numeric values in any numeric column (nothing is zero-filled);
//   * dataset_row_id values are unique;
//   * Class and predicted_class are binary; probabilities lie in [0, 1]; amounts are >= 0;
//   * every decision_threshold equals the saved 0.35; predicted_class = (probability >= 0.35);
//   * every risk_category follows the established boundaries (0.10 / 0.35 / 0.75);
//   * every row is held_out_test, and row and fraud counts equal the metadata;
//   * TP / FP / TN / FN recomputed here equal fraud_kpi_summary.csv.
//
// Not loaded after validation: dataset_row_id (a generated benchmark row key, not a transaction or
// customer ID), Time (elapsed seconds in the source recording, not a timestamp), V1-V28 (anonymised
// PCA components without business meaning) and the per-row decision_threshold (held once in
// "Fraud Model Info"). No visual needs them.
let
    Source = Csv.Document(
        File.Contents(FraudExportFolder & "\fraud_test_scored.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    RawFeatures = {
        "Time", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9", "V10", "V11", "V12", "V13", "V14",
        "V15", "V16", "V17", "V18", "V19", "V20", "V21", "V22", "V23", "V24", "V25", "V26", "V27", "V28", "Amount"},
    ExpectedColumns = {
        "dataset_row_id",
        "Time", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "V9", "V10", "V11", "V12", "V13", "V14",
        "V15", "V16", "V17", "V18", "V19", "V20", "V21", "V22", "V23", "V24", "V25", "V26", "V27", "V28", "Amount",
        "Class", "fraud_probability", "predicted_class", "risk_category", "decision_threshold", "evaluation_partition"},
    SchemaChecked =
        if List.Count(RawFeatures) = 30 and Table.ColumnNames(Promoted) = ExpectedColumns then Promoted
        else error Error.Record("Export schema changed", "fraud_test_scored.csv must have exactly the 37 documented columns (dataset_row_id, 30 raw features, 6 model columns).",
            [missing = List.Difference(ExpectedColumns, Table.ColumnNames(Promoted)),
             unexpected = List.Difference(Table.ColumnNames(Promoted), ExpectedColumns)]),

    // Types are culture-invariant. An empty or non-numeric cell becomes null or an error here and is
    // rejected below; it is never replaced with 0.
    NumberColumns = RawFeatures & {"fraud_probability", "decision_threshold"},
    Typed = Table.TransformColumnTypes(SchemaChecked,
        List.Transform(NumberColumns, (c) => {c, type number})
            & {{"dataset_row_id", type text}, {"Class", Int64.Type}, {"predicted_class", Int64.Type},
               {"risk_category", type text}, {"evaluation_partition", type text}},
        "en-US"),
    ErrorRows = Table.RowCount(Table.SelectRowsWithErrors(Typed)),
    ColumnsWithNulls = List.Select(ExpectedColumns, (c) => List.Contains(Table.Column(Typed, c), null)
        or List.Contains(Table.Column(Typed, c), "")),

    // Integrity checks against the saved metadata and KPI summary.
    Info = #"Fraud Model Info"{0},
    Kpi = #"Fraud Benchmark KPIs"{0},
    Threshold = Info[Decision Threshold],
    CategoryOf = (p as number) as text =>
        if p < 0.10 then "low"
        else if p < Threshold then "moderate"
        else if p < 0.75 then "high"
        else "very_high",
    RowCount = Table.RowCount(Typed),
    DistinctIds = List.Count(List.Distinct(Table.Column(Typed, "dataset_row_id"))),
    NonBinary = List.Difference(List.Distinct(Table.Column(Typed, "Class") & Table.Column(Typed, "predicted_class")), {0, 1}),
    OutOfRange = Table.RowCount(Table.SelectRows(Typed, each [fraud_probability] < 0 or [fraud_probability] > 1
        or [Amount] < 0 or [Amount] = Number.PositiveInfinity)),
    ThresholdViolations = Table.RowCount(Table.SelectRows(Typed, each [decision_threshold] <> Threshold)),
    ClassViolations = Table.RowCount(Table.SelectRows(Typed, each
        [predicted_class] <> (if [fraud_probability] >= Threshold then 1 else 0))),
    CategoryViolations = Table.RowCount(Table.SelectRows(Typed, each [risk_category] <> CategoryOf([fraud_probability]))),
    PartitionViolations = Table.RowCount(Table.SelectRows(Typed, each [evaluation_partition] <> "held_out_test")),
    FraudRows = List.Sum(Table.Column(Typed, "Class")),
    CountCell = (actual as number, predicted as number) as number =>
        Table.RowCount(Table.SelectRows(Typed, each [Class] = actual and [predicted_class] = predicted)),
    Confusion = [TP = CountCell(1, 1), FP = CountCell(0, 1), TN = CountCell(0, 0), FN = CountCell(1, 0)],
    Checked =
        if ErrorRows > 0 or not List.IsEmpty(ColumnsWithNulls) then
            error Error.Record("Missing or non-numeric values", "The export must have no missing or non-numeric values; nothing is zero-filled.",
                [error_rows = ErrorRows, columns_with_missing_values = ColumnsWithNulls])
        else if DistinctIds <> RowCount then
            error Error.Record("Duplicate row IDs", "dataset_row_id values must be unique.", RowCount - DistinctIds)
        else if not List.IsEmpty(NonBinary) or OutOfRange > 0 then
            error Error.Record("Invalid values", "Class and predicted_class must be 0/1, probabilities in [0, 1] and amounts >= 0.",
                [non_binary_values = NonBinary, out_of_range_rows = OutOfRange])
        else if ThresholdViolations > 0 or ClassViolations > 0 then
            error Error.Record("Predicted class mismatch", "Rows whose threshold or predicted_class disagree with the saved 0.35 threshold.",
                [threshold_rows = ThresholdViolations, class_rows = ClassViolations])
        else if CategoryViolations > 0 then
            error Error.Record("Risk category mismatch", "Rows whose risk_category disagrees with the established boundaries.", CategoryViolations)
        else if PartitionViolations > 0 or RowCount <> Info[Test Rows] or FraudRows <> Info[Test Fraud Rows] then
            error Error.Record("Partition mismatch", "The export is not exactly the held-out test partition described by the metadata.",
                [non_held_out_rows = PartitionViolations, rows = RowCount, expected_rows = Info[Test Rows],
                 fraud_rows = FraudRows, expected_fraud_rows = Info[Test Fraud Rows]])
        else if Confusion[TP] <> Kpi[True Positives] or Confusion[FP] <> Kpi[False Positives]
            or Confusion[TN] <> Kpi[True Negatives] or Confusion[FN] <> Kpi[False Negatives] then
            error Error.Record("KPI mismatch", "Confusion counts recomputed from fraud_test_scored.csv differ from fraud_kpi_summary.csv.", Confusion)
        else
            Typed,

    // Keep only what the report uses, with readable names.
    Kept = Table.SelectColumns(Checked, {"Amount", "Class", "fraud_probability", "predicted_class", "risk_category", "evaluation_partition"}),
    Renamed = Table.RenameColumns(Kept, {
        {"Amount", "Transaction Amount"}, {"Class", "Actual Class"}, {"fraud_probability", "Fraud Probability"},
        {"predicted_class", "Predicted Class"}, {"risk_category", "Risk Category Key"},
        {"evaluation_partition", "Evaluation Partition"}
    }),

    // Report bands, all from the single "Report Band Definitions" query.
    Bands = #"Report Band Definitions",
    BandOf = (value as number, def as record) as text =>
        def[Labels]{List.Count(List.Select(def[Edges], (edge) => edge <= value))},
    WithBands = List.Accumulate(Record.FieldNames(Bands), Renamed, (state, name) =>
        let def = Record.Field(Bands, name)
        in Table.AddColumn(state, def[Band], (row) => BandOf(Record.Field(row, def[Column]), def), type text))
in
    WithBands
