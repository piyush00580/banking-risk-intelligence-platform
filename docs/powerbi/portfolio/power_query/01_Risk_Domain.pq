// Query: Risk Domain        (disconnected reporting metadata; no relationships)
//
// One row per analytical domain. It carries only DESCRIPTIVE context (what each model predicts, for
// which unit, and what each kind of error means operationally), so the cross-domain page can put the
// two domains side by side without ever joining their data. No figure lives here: every number on the
// cross-domain page comes from the domain's own Phase 9.6 / 9.7 measure.
//
// Why a disconnected table is justified: it is the column axis of the cross-domain matrix. It has no
// relationship to 'Credit Loans' or 'Fraud Transactions', so selecting a domain can never filter
// either fact table, and the [Domain Metric Value] measure returns BLANK on any total row, so the two
// domains are never added together.
//
// The consequence statements describe the general operational meaning of each error. They are not
// quantified costs: neither benchmark records loss amounts per decision.
#table(
    type table [
        #"Domain Key" = text,
        #"Domain" = text,
        #"Domain Order" = Int64.Type,
        #"Prediction Target" = text,
        #"Unit of Analysis" = text,
        #"Positive Class" = text,
        #"Evaluation Population" = text,
        #"Threshold Selection" = text,
        #"False Positive Meaning" = text,
        #"False Negative Meaning" = text,
        #"Source Files" = text
    ],
    {
        {"credit", "Credit risk", 1,
         "Will the borrower default on the loan? (observed loan_status = 1)",
         "Loan application",
         "Default",
         "Held-out test partition of the cleaned credit benchmark: 20% stratified split, random_state 42; never used to fit the model or choose the threshold",
         "Maximises F1 in 5-fold stratified cross-validation on the training partition",
         "A borrower who would have repaid is flagged as likely to default. A creditworthy applicant may be declined or priced higher, so the lender loses interest income and goodwill.",
         "A borrower who defaults is not flagged. The loan is approved on normal terms and the lender bears the credit loss.",
         "credit_scored.csv; models/credit_risk_metadata.json"},
        {"fraud", "Fraud detection", 2,
         "Is the card transaction fraudulent? (observed Class = 1)",
         "Card transaction",
         "Fraud",
         "Held-out test partition of the cleaned card-fraud benchmark: 20% of a 64/16/20 stratified split, random_state 42; never used to fit the model or choose the threshold",
         "Chosen on the separate 16% validation partition",
         "A legitimate transaction is flagged as fraud. The customer's payment may be declined or held for review, causing friction and review workload.",
         "A fraudulent transaction is not flagged. The fraud goes through and the bank or customer bears the loss and recovery cost.",
         "fraud_test_scored.csv; fraud_kpi_summary.csv; fraud_dataset_metadata.json; models/fraud_detection_metadata.json"}
    })
