// Two Power Query parameters. Create each with Home > Transform data > Manage Parameters > New,
// type Text, "Required" ticked, then paste the current value. Point them at your local clone.
// Nothing here stores credentials: every source is a local file.

// Parameter: FraudExportFolder
// Folder that holds the Phase 9.1 fraud export: fraud_test_scored.csv, fraud_kpi_summary.csv and
// fraud_dataset_metadata.json. No trailing backslash.
"C:\Users\Admin\banking-risk-intelligence-platform\data\processed\powerbi" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]

// Parameter: FraudModelMetadataFile
// Full path to the saved fraud model metadata. Read-only; the report never writes to it.
"C:\Users\Admin\banking-risk-intelligence-platform\models\fraud_detection_metadata.json" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]
