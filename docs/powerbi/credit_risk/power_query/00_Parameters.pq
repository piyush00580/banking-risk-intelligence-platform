// Two Power Query parameters. Create each with Home > Transform data > Manage Parameters > New,
// type Text, "Required" ticked, then paste the current value. Point them at your local clone.
// Nothing here stores credentials: both sources are local files.

// Parameter: CreditExportFolder
// Folder that holds the Phase 9.1 export (credit_scored.csv). No trailing backslash.
"C:\Users\Admin\banking-risk-intelligence-platform\data\processed\powerbi" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]

// Parameter: CreditModelMetadataFile
// Full path to the saved model metadata. Read-only; the report never writes to it.
"C:\Users\Admin\banking-risk-intelligence-platform\models\credit_risk_metadata.json" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]
