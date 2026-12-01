export type Health = {
  status: string; service_name: string; api_version: string
  model_readiness: {
    ready: boolean
    credit_risk: { artifact_available: boolean; metadata_available: boolean; loaded: boolean }
    transaction_fraud: { artifact_available: boolean; loaded: boolean }
  }
}
export type Snapshot = {
  source: string
  credit: { scope: string; applications: number; observed_defaults: number; observed_default_rate: number; mean_predicted_default_probability: number; by_grade: { grade: string; applications: number; observed_defaults: number; mean_predicted_default_probability: number }[]; in_sample_rows_excluded: number }
  fraud: { scope: string; transactions: number; fraud: number; legitimate: number; true_positives: number; false_positives: number; true_negatives: number; false_negatives: number; precision: number; recall: number; f1: number; pr_auc: number; roc_auc: number; threshold: number }
}

/* Phase 9.3 Credit Risk Intelligence Workspace */
export type CreditCategoricalField = 'person_home_ownership' | 'loan_intent' | 'loan_grade' | 'cb_person_default_on_file'
export type CreditNumericField = 'person_age' | 'person_income' | 'person_emp_length' | 'loan_amnt' | 'loan_int_rate' | 'loan_percent_income' | 'cb_person_cred_hist_length'
export type CreditApplicant = Record<CreditNumericField, number | null> & Record<CreditCategoricalField, string | null>
export type CreditScore = {
  risk_type: string; model_name: string; model_version: string | null; risk_score: number; predicted_class: number
  risk_category: string; decision_threshold: number; score_interpretation: string; metadata: Record<string, unknown>
}
export type RiskTier = { name: string; lower_bound: number; upper_bound: number; rule: string }
export type ConfusionMatrix = { TP: number; FP: number; FN: number; TN: number }
export type CreditModelInfo = {
  model_name: string; model_version: string | null; decision_threshold: number; default_threshold: number | null
  threshold_selection: string | null; risk_tiers: RiskTier[]
  input_schema: { fields: string[]; numerical_features: string[]; categorical_features: string[]; categorical_options: Record<CreditCategoricalField, string[]> }
  held_out_evaluation: {
    population: string; label: string; test_records: number | null; train_records: number | null; total_records: number | null
    metrics_at_selected_threshold: { roc_auc: number; pr_auc: number; precision: number; recall: number; f1_score: number; confusion_matrix: ConfusionMatrix } | null
  }
}
export type DataSource = { population: string; label: string; description: string; view: string }
export type PortfolioSummary = { total_loans: number; total_defaults: number; non_default_loans: number; default_rate: number | null; total_loan_amount: number | null; average_loan_amount: number | null; average_interest_rate: number | null }
export type GradeRow = { loan_grade: string | null; total_loans: number; defaults: number; default_rate: number | null; average_loan_amount: number | null; average_interest_rate: number | null }
export type IntentRow = { loan_intent: string | null; total_loans: number; defaults: number; default_rate: number | null; average_loan_amount: number | null }
export type SegmentRow = { home_ownership: string | null; age_segment: string | null; income_segment: string | null; total_loans: number; defaults: number; default_rate: number | null; average_loan_amount: number | null }
export type CreditPortfolio = { source: DataSource; summary: PortfolioSummary; byGrade: GradeRow[]; byIntent: IntentRow[]; segments: SegmentRow[] }
export type HeldoutGroup = { applications: number; observed_defaults: number; observed_default_rate: number | null; mean_predicted_default_probability: number | null }
export type CreditHeldoutSnapshot = {
  source: string; population: 'held_out_test'; model: { name: string; version: string | null; decision_threshold: number }
  export_rows: number; in_sample_rows_excluded: number; applications: number; observed_defaults: number
  observed_default_rate: number; mean_predicted_default_probability: number
  tier_distribution: (HeldoutGroup & { tier: string; lower_bound: number; upper_bound: number })[]
  score_bands: (HeldoutGroup & { lower_bound: number; upper_bound: number })[]
  confusion_matrix: ConfusionMatrix
}
