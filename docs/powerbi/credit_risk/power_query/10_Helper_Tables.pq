// Query: Confusion Matrix Layout        (disconnected helper; no relationships)
// Drives the held-out confusion-matrix visual. Values come from the [HO Confusion Count]
// measure, which ignores every report filter.
#table(
    type table [#"Actual Outcome" = text, #"Actual Order" = Int64.Type,
                #"Predicted Outcome" = text, #"Predicted Order" = Int64.Type,
                #"Cell" = text, #"Cell Meaning" = text],
    {{"Default", 1, "Default", 1, "TP", "Defaulted and flagged (true positive)"},
     {"Default", 1, "Non-default", 2, "FN", "Defaulted but not flagged (false negative)"},
     {"Non-default", 2, "Default", 1, "FP", "Repaid but flagged (false positive)"},
     {"Non-default", 2, "Non-default", 2, "TN", "Repaid and not flagged (true negative)"}})

// Query: Credit Measures        (measure home table; hide its only column after loading)
#table(type table [#"(measure table)" = text], {})
