// Two small outcome dimensions. Create each as a separate blank query with the name shown.
// They are separate tables (not one role-playing table) because each relates to a different fact
// column; this keeps every relationship active and single-direction.

// Query: Actual Outcome        (observed label; sort "Actual Outcome" by "Actual Order")
#table(type table [#"Actual Class" = Int64.Type, #"Actual Outcome" = text, #"Actual Order" = Int64.Type],
    {{0, "Legitimate", 1}, {1, "Fraud", 2}})

// Query: Predicted Outcome        (model decision at 0.35; sort "Predicted Outcome" by "Predicted Order")
#table(type table [#"Predicted Class" = Int64.Type, #"Predicted Outcome" = text, #"Predicted Order" = Int64.Type],
    {{0, "Not flagged", 1}, {1, "Flagged as fraud", 2}})
