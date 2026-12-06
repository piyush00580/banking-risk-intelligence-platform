// Five small category dimensions. Create each as a separate blank query with the name shown.
// Every code that occurs in credit_scored.csv has a row (checked by
// src/build_powerbi_credit_reference.py); a new code would surface as a blank row in visuals.

// Query: Loan Grade        (sort "Loan Grade" by "Grade Order")
#table(type table [#"Loan Grade" = text, #"Grade Order" = Int64.Type],
    {{"A", 1}, {"B", 2}, {"C", 3}, {"D", 4}, {"E", 5}, {"F", 6}, {"G", 7}})

// Query: Loan Purpose        (sort "Loan Purpose" by "Purpose Order")
#table(type table [#"Loan Purpose Code" = text, #"Loan Purpose" = text, #"Purpose Order" = Int64.Type],
    {{"DEBTCONSOLIDATION", "Debt consolidation", 1}, {"EDUCATION", "Education", 2},
     {"HOMEIMPROVEMENT", "Home improvement", 3}, {"MEDICAL", "Medical", 4},
     {"PERSONAL", "Personal", 5}, {"VENTURE", "Venture", 6}})

// Query: Home Ownership        (sort "Home Ownership" by "Ownership Order")
#table(type table [#"Home Ownership Code" = text, #"Home Ownership" = text, #"Ownership Order" = Int64.Type],
    {{"RENT", "Rent", 1}, {"MORTGAGE", "Mortgage", 2}, {"OWN", "Own", 3}, {"OTHER", "Other", 4}})

// Query: Prior Default        (sort "Prior Default on File" by "Prior Default Order")
#table(type table [#"Prior Default Code" = text, #"Prior Default on File" = text, #"Prior Default Order" = Int64.Type],
    {{"N", "No prior default", 1}, {"Y", "Prior default on file", 2}})

// Query: Loan Outcome        (observed outcome; sort "Outcome" by "Outcome Order")
#table(type table [#"Loan Status" = Int64.Type, #"Outcome" = text, #"Outcome Order" = Int64.Type],
    {{0, "Non-default", 1}, {1, "Default", 2}})

// Query: Model Partition        (sort "Population" by "Population Order")
#table(type table [#"Model Partition Key" = text, #"Population" = text, #"Population Description" = text, #"Population Order" = Int64.Type],
    {{"held_out_test", "Held-out test", "20% stratified test split (random_state 42); never used to fit the model or choose the threshold", 1},
     {"train_in_sample", "Training (in-sample)", "80% training split; the model saw these rows, so their predictions are optimistic", 2}})
