// Query: Comparison Metric        (disconnected reporting metadata; sort "Metric" by "Metric Order")
//
// The row axis of the cross-domain matrix: which benchmark figure each row shows, how to format it,
// and how to read it. The values come from [Domain Metric Value], which calls the domain's own
// Phase 9.6 (credit) or Phase 9.7 (fraud) measure for the Domain in context. There is no row that
// combines the domains and no composite score.
//
// "PR-AUC no-skill baseline" is included because PR-AUC depends on prevalence: a model with no skill
// scores the prevalence itself. The two baselines differ by more than 100x, which is why raw PR-AUC
// values are not a ranking of the two models.
#table(
    type table [
        #"Metric Key" = text,
        #"Metric" = text,
        #"Metric Order" = Int64.Type,
        #"Metric Group" = text,
        #"Display Format" = text,
        #"Definition" = text
    ],
    {
        {"population", "Evaluation population", 1, "Population", "#,0",
         "Held-out rows scored by the model. Credit counts loan applications and fraud counts card transactions, so these are different units and are never added."},
        {"positives", "Positive cases observed", 2, "Population", "#,0",
         "Observed defaults (credit) or observed frauds (fraud) in the held-out population."},
        {"prevalence", "Target prevalence", 3, "Population", "0.000%",
         "Positive cases / evaluation population."},
        {"threshold", "Decision threshold", 4, "Decision rule", "0.00",
         "The model flags a case when its score is at or above this value. Each domain chose its own threshold on its own non-test data."},
        {"flagged", "Flagged by the model", 5, "Decision rule", "#,0",
         "True positives + false positives at the domain's threshold."},
        {"tp", "True positives (caught)", 6, "Confusion matrix", "#,0",
         "Positive cases the model flagged."},
        {"fp", "False positives (false alarms)", 7, "Confusion matrix", "#,0",
         "Negative cases the model flagged."},
        {"fn", "False negatives (missed)", 8, "Confusion matrix", "#,0",
         "Positive cases the model did not flag."},
        {"tn", "True negatives", 9, "Confusion matrix", "#,0",
         "Negative cases the model did not flag."},
        {"precision", "Precision", 10, "Classification at threshold", "0.00%",
         "Of the cases flagged, the share that were truly positive: TP / (TP + FP)."},
        {"recall", "Recall", 11, "Classification at threshold", "0.00%",
         "Of the truly positive cases, the share the model flagged: TP / (TP + FN)."},
        {"f1", "F1-score", 12, "Classification at threshold", "0.00%",
         "Harmonic mean of precision and recall."},
        {"roc_auc", "ROC-AUC", 13, "Ranking (threshold-free)", "0.00%",
         "Probability that a random positive case scores above a random negative case. Barely affected by prevalence."},
        {"pr_auc", "PR-AUC (average precision)", 14, "Ranking (threshold-free)", "0.00%",
         "Area under the precision-recall curve. Depends strongly on prevalence; read it against the baseline below."},
        {"pr_auc_baseline", "PR-AUC no-skill baseline (= prevalence)", 15, "Ranking (threshold-free)", "0.000%",
         "The PR-AUC a model with no skill would score: equal to the target prevalence."}
    })

// Query: Portfolio Measures        (measure home table; hide its only column after loading)
#table(type table [#"(measure table)" = text], {})
