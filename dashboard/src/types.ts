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

/* Phase 9.4 Fraud Intelligence Workspace */
export type FraudBandKey = 'low' | 'moderate' | 'high' | 'very_high'
export type FraudBand = { key: FraudBandKey; label: string; lower_bound: number; upper_bound: number; rule: string }
export type FraudModelInfo = {
  model_name: string; model_version: string | null; algorithm: string | null; decision_threshold: number
  risk_bands: FraudBand[]; risk_band_note: string | null
  input_schema: { fields: string[]; engineered_features: string[]; guidance: Record<string, string> }
  dataset: { population: string; test_rows: number | null; test_fraud_rows: number | null; partitioning: string | null }
  limitations: string[]
}
export type FraudTransaction = Record<string, number>
/** Unchanged Phase 8 scoring response; risk_score is a model score, not a calibrated loss probability. */
export type FraudScore = {
  risk_type: string; model_name: string; model_version: string | null; risk_score: number; predicted_class: number
  risk_category: string; decision_threshold: number; score_interpretation: string; metadata: Record<string, unknown>
}
export type FraudBandRow = FraudBand & {
  transactions: number; share_of_transactions: number; observed_fraud: number; observed_legitimate: number
  observed_fraud_rate: number | null; mean_score: number | null
}
export type ClassBin = {
  lower_bound: number; upper_bound: number | null; transactions: number; fraud: number; legitimate: number
  fraud_share_of_class: number | null; legitimate_share_of_class: number | null
}
export type AmountSummary = {
  count: number; zero_amount: number; mean: number | null; median: number | null; p25: number | null; p75: number | null
  p90: number | null; p99: number | null; min: number | null; max: number | null
}
export type ShapFeature = {
  feature: string; rank: number; engineered: boolean; mean_abs_shap: number; mean_shap_fraud: number
  mean_shap_legitimate: number; xgboost_importance: number; xgboost_importance_rank: number
}
export type FraudExplainability = {
  method: string; population: string; transactions: number; fraud_transactions: number; output_scale: string
  base_value_margin: number; features_total: number; features: ShapFeature[]; signed_features: string[]
  notebook_reference: { source: string; method: string; top_features: string[] } | null
  checks: { packaged_model_reproduces_export_scores: boolean; max_abs_score_difference: number; shap_additivity_max_error: number; top_5_matches_notebook: boolean | null }
}
export type FraudHeldoutSnapshot = {
  source: string; population: 'held_out_test'
  dataset: { name: string | null; raw_rows: number | null; cleaned_rows: number | null; duplicate_rows_removed: number | null; train_rows: number | null; validation_rows: number | null; test_rows: number | null; partitioning: string | null; test_partition_used_for_fitting_or_threshold_selection: boolean | null }
  model: { name: string; version: string | null; algorithm: string | null; decision_threshold: number; threshold_selection: string }
  transactions: number; fraud_transactions: number; legitimate_transactions: number
  metrics: { precision: number; recall: number; f1_score: number; pr_auc: number; roc_auc: number; fraud_prevalence: number }
  confusion_matrix: ConfusionMatrix
  curves: {
    roc: { fpr: number; tpr: number }[]; precision_recall: { recall: number; precision: number }[]; roc_plot_resolution: number
    operating_point: { threshold: number; fpr: number; tpr: number; precision: number; recall: number }
  }
  risk_bands: FraudBandRow[]
  score_distribution: ClassBin[]
  amount_analysis: { unit: string; by_class: { fraud: AmountSummary; legitimate: AmountSummary; all: AmountSummary }; bins: ClassBin[] }
  feature_reference: { feature: string; p01: number; median: number; p99: number }[]
  explainability: FraudExplainability | null
  limitations: string[]
  checks: Record<string, boolean>
}
