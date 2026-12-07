// Query: Confusion Matrix Layout        (disconnected helper; no relationships)
// Drives the confusion-matrix visual. Values come from the [Confusion Count] measure, whose counts
// ignore every report filter.
#table(
    type table [#"Actual Outcome" = text, #"Actual Order" = Int64.Type,
                #"Predicted Outcome" = text, #"Predicted Order" = Int64.Type,
                #"Cell" = text, #"Cell Meaning" = text],
    {{"Fraud", 1, "Flagged as fraud", 1, "TP", "Fraud and flagged (true positive)"},
     {"Fraud", 1, "Not flagged", 2, "FN", "Fraud but not flagged (false negative: missed fraud)"},
     {"Legitimate", 2, "Flagged as fraud", 1, "FP", "Legitimate but flagged (false positive: false alarm)"},
     {"Legitimate", 2, "Not flagged", 2, "TN", "Legitimate and not flagged (true negative)"}})

// Query: Fraud Measures        (measure home table; hide its only column after loading)
#table(type table [#"(measure table)" = text], {})
