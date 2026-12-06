// Query: Credit Loans        (fact table; one row per cleaned credit benchmark loan)
//
// Source: the Phase 9.1 export data/processed/powerbi/credit_scored.csv (32,411 rows: 25,928
// train_in_sample + 6,483 held_out_test). The export is read as-is: no re-scoring, re-tiering or
// threshold change. The generated row identifier is dropped because no visual needs it.
//
// Missing values: the export leaves person_emp_length (889 rows) and loan_int_rate (3,094 rows)
// empty. They are converted to null, so DAX AVERAGE skips them; they are never turned into 0.
//
// Refresh-time integrity checks (the refresh fails instead of loading inconsistent data):
//   * all 17 export columns present;
//   * predicted class = (probability >= saved threshold) on every row;
//   * risk tier = the engine rule (< 0.15 / < threshold / >= threshold) on every row;
//   * partition counts equal the saved model metadata (train and test records).
let
    Source = Csv.Document(
        File.Contents(CreditExportFolder & "\credit_scored.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    ExpectedColumns = {
        "credit_dataset_row_id", "person_age", "person_income", "person_home_ownership",
        "person_emp_length", "loan_intent", "loan_grade", "loan_amnt", "loan_int_rate",
        "loan_percent_income", "cb_person_default_on_file", "cb_person_cred_hist_length",
        "loan_status", "predicted_default_probability", "predicted_class", "risk_tier",
        "model_partition"},
    MissingColumns = List.Difference(ExpectedColumns, Table.ColumnNames(Promoted)),
    SchemaChecked =
        if List.IsEmpty(MissingColumns) then Promoted
        else error Error.Record("Export schema changed", "credit_scored.csv is missing required columns.", MissingColumns),
    WithoutRowId = Table.RemoveColumns(SchemaChecked, {"credit_dataset_row_id"}),
    // Empty strings become null BEFORE typing, so a blank can never become 0.
    BlanksToNull = Table.ReplaceValue(WithoutRowId, "", null, Replacer.ReplaceValue,
        {"person_emp_length", "loan_int_rate"}),
    Typed = Table.TransformColumnTypes(BlanksToNull, {
        {"person_age", Int64.Type}, {"person_income", type number},
        {"person_home_ownership", type text}, {"person_emp_length", type number},
        {"loan_intent", type text}, {"loan_grade", type text}, {"loan_amnt", type number},
        {"loan_int_rate", type number}, {"loan_percent_income", type number},
        {"cb_person_default_on_file", type text}, {"cb_person_cred_hist_length", Int64.Type},
        {"loan_status", Int64.Type}, {"predicted_default_probability", type number},
        {"predicted_class", Int64.Type}, {"risk_tier", type text}, {"model_partition", type text}
    }, "en-US"),
    Renamed = Table.RenameColumns(Typed, {
        {"person_age", "Applicant Age"}, {"person_income", "Annual Income"},
        {"person_home_ownership", "Home Ownership Code"}, {"person_emp_length", "Employment Length (Years)"},
        {"loan_intent", "Loan Purpose Code"}, {"loan_grade", "Loan Grade"}, {"loan_amnt", "Loan Amount"},
        {"loan_int_rate", "Interest Rate (%)"}, {"loan_percent_income", "Loan-to-Income Ratio"},
        {"cb_person_default_on_file", "Prior Default Code"}, {"cb_person_cred_hist_length", "Credit History (Years)"},
        {"loan_status", "Loan Status"}, {"predicted_default_probability", "Predicted Default Probability"},
        {"predicted_class", "Predicted Class"}, {"risk_tier", "Risk Tier"}, {"model_partition", "Model Partition"}
    }),

    // Report bands, all from the single "Report Band Definitions" query.
    Bands = #"Report Band Definitions",
    BandOf = (value as nullable number, def as record) as text =>
        if value = null then "Not recorded"
        else def[Labels]{List.Count(List.Select(def[Edges], (edge) => edge <= value))},
    WithBands = List.Accumulate(Record.FieldNames(Bands), Renamed, (state, name) =>
        let def = Record.Field(Bands, name)
        in Table.AddColumn(state, def[Band], (row) => BandOf(Record.Field(row, def[Column]), def), type text)),

    // Integrity checks against the saved model metadata.
    Info = #"Credit Model Info"{0},
    Threshold = Info[Decision Threshold],
    Tier1Upper = 0.15,   // src/risk_intelligence_engine.py: Tier 1 if score < 0.15
    TierOf = (p as number) as text =>
        if p < Tier1Upper then "Tier 1 (Prime)"
        else if p < Threshold then "Tier 2 (Moderate)"
        else "Tier 3 (High Default Risk)",
    ClassViolations = Table.RowCount(Table.SelectRows(WithBands, each
        [Predicted Class] <> (if [Predicted Default Probability] >= Threshold then 1 else 0))),
    TierViolations = Table.RowCount(Table.SelectRows(WithBands, each
        [Risk Tier] <> TierOf([Predicted Default Probability]))),
    HeldOutRows = Table.RowCount(Table.SelectRows(WithBands, each [Model Partition] = "held_out_test")),
    TrainRows = Table.RowCount(Table.SelectRows(WithBands, each [Model Partition] = "train_in_sample")),
    Checked =
        if ClassViolations > 0 then
            error Error.Record("Predicted class mismatch", "Rows whose predicted_class disagrees with the saved threshold.", ClassViolations)
        else if TierViolations > 0 then
            error Error.Record("Risk tier mismatch", "Rows whose risk_tier disagrees with the established tier rules.", TierViolations)
        else if HeldOutRows <> Info[Test Records] or TrainRows <> Info[Train Records]
            or HeldOutRows + TrainRows <> Table.RowCount(WithBands) then
            error Error.Record("Partition mismatch", "Export partitions do not match credit_risk_metadata.json.",
                [held_out_test = HeldOutRows, train_in_sample = TrainRows, expected_test = Info[Test Records], expected_train = Info[Train Records]])
        else
            WithBands
in
    Checked
