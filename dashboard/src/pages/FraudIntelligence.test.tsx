import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import FraudIntelligence from './FraudIntelligence'
import { FRAUD_FIELDS } from '../lib/transaction'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const bands = [
  { key: 'low', label: 'Low', lower_bound: 0, upper_bound: 0.1, rule: 'score < 0.10' },
  { key: 'moderate', label: 'Moderate', lower_bound: 0.1, upper_bound: 0.35, rule: '0.10 <= score < 0.35' },
  { key: 'high', label: 'High', lower_bound: 0.35, upper_bound: 0.75, rule: '0.35 <= score < 0.75' },
  { key: 'very_high', label: 'Very High', lower_bound: 0.75, upper_bound: 1, rule: 'score >= 0.75' },
]
const model = { success: true, data: {
  model_name: 'Fraud Detection XGBoost Champion', model_version: '1.0.0', algorithm: 'XGBoost binary classifier', decision_threshold: 0.35,
  risk_bands: bands, risk_band_note: 'Score bands are not calibrated financial-loss probabilities.',
  input_schema: { fields: [...FRAUD_FIELDS], engineered_features: [], guidance: {} },
  dataset: { population: 'fraud_benchmark', test_rows: 56746, test_fraud_rows: 95, partitioning: 'stratified' }, limitations: [],
} }
const bin = (lo: number, hi: number | null, legitimate: number, fraud: number) => ({ lower_bound: lo, upper_bound: hi, transactions: legitimate + fraud, fraud, legitimate, fraud_share_of_class: fraud / 95, legitimate_share_of_class: legitimate / 56651 })
const amount = { count: 95, zero_amount: 7, mean: 155.43, median: 12.31, p25: 1, p75: 109.6, p90: 580.1, p99: 1381.6, min: 0, max: 1809.68 }
const snapshot = {
  source: 'fixture', population: 'held_out_test',
  dataset: { name: 'fixture', raw_rows: 284807, cleaned_rows: 283726, duplicate_rows_removed: 1081, train_rows: 181584, validation_rows: 45396, test_rows: 56746, partitioning: 'stratified', test_partition_used_for_fitting_or_threshold_selection: false },
  model: { name: 'Fraud Detection XGBoost Champion', version: '1.0.0', algorithm: 'XGBoost', decision_threshold: 0.35, threshold_selection: 'Selected on the validation partition.' },
  transactions: 56746, fraud_transactions: 95, legitimate_transactions: 56651,
  metrics: { precision: 0.9726027397, recall: 0.7473684211, f1_score: 0.8452380952, pr_auc: 0.8297313133, roc_auc: 0.9724761676, fraud_prevalence: 0.0016741268 },
  confusion_matrix: { TP: 71, FP: 2, FN: 24, TN: 56649 },
  curves: { roc: [{ fpr: 0, tpr: 0 }, { fpr: 0.0000353, tpr: 0.747 }, { fpr: 1, tpr: 1 }], precision_recall: [{ recall: 0, precision: 1 }, { recall: 0.747, precision: 0.973 }, { recall: 1, precision: 0.0017 }], roc_plot_resolution: 0.002,
    operating_point: { threshold: 0.35, fpr: 0.0000353, tpr: 0.747, precision: 0.973, recall: 0.747 } },
  risk_bands: [
    { ...bands[0], transactions: 56664, share_of_transactions: 56664 / 56746, observed_fraud: 21, observed_legitimate: 56643, observed_fraud_rate: 21 / 56664, mean_score: 0.0001 },
    { ...bands[1], transactions: 9, share_of_transactions: 9 / 56746, observed_fraud: 3, observed_legitimate: 6, observed_fraud_rate: 3 / 9, mean_score: 0.1995 },
    { ...bands[2], transactions: 3, share_of_transactions: 3 / 56746, observed_fraud: 2, observed_legitimate: 1, observed_fraud_rate: 2 / 3, mean_score: 0.5527 },
    { ...bands[3], transactions: 70, share_of_transactions: 70 / 56746, observed_fraud: 69, observed_legitimate: 1, observed_fraud_rate: 69 / 70, mean_score: 0.9599 },
  ],
  score_distribution: [bin(0, 0.35, 56649, 24), bin(0.35, 1, 2, 71)],
  amount_analysis: { unit: 'EUR', by_class: { fraud: amount, legitimate: { ...amount, count: 56651 }, all: amount }, bins: [bin(0, 100, 50000, 70), bin(100, null, 6651, 25)] },
  feature_reference: FRAUD_FIELDS.map(feature => ({ feature, p01: feature === 'Time' ? 0 : -3, median: 0, p99: feature === 'Time' ? 172000 : 3 })),
  explainability: {
    method: 'XGBoost native TreeSHAP', population: 'held_out_test', transactions: 56746, fraud_transactions: 95, output_scale: 'log-odds', base_value_margin: -6.57, features_total: 35,
    features: [
      { feature: 'V4', rank: 1, engineered: false, mean_abs_shap: 1.0048, mean_shap_fraud: 0.67, mean_shap_legitimate: -0.85, xgboost_importance: 0.03, xgboost_importance_rank: 5 },
      { feature: 'V12_V11_interaction', rank: 2, engineered: true, mean_abs_shap: 0.3013, mean_shap_fraud: 0.51, mean_shap_legitimate: -0.24, xgboost_importance: 0.09, xgboost_importance_rank: 3 },
    ],
    signed_features: ['V4', 'V12_V11_interaction'],
    notebook_reference: { source: 'notebook', method: 'shap.TreeExplainer on 1,000 rows', top_features: ['V4', 'V14', 'V10', 'V12', 'V12_V11_interaction'] },
    checks: { packaged_model_reproduces_export_scores: true, max_abs_score_difference: 5e-11, shap_additivity_max_error: 1e-5, top_5_matches_notebook: true },
  },
  limitations: [], checks: {},
}
const scored = { success: true, data: { risk_type: 'transaction_fraud', model_name: 'Fraud Detection XGBoost Champion', model_version: '1.0.0', risk_score: 0.91234, predicted_class: 1, risk_category: 'very_high', decision_threshold: 0.35, score_interpretation: 'Estimated probability that the transaction is fraudulent.', metadata: {} } }

type Route = { ok?: boolean; status?: number; body?: unknown; reject?: boolean; pending?: boolean }
function mockFetch(routes: { model?: Route; snapshot?: Route; score?: Route }) {
  const respond = (r: Route = {}) => r.pending ? new Promise(() => {}) : r.reject ? Promise.reject(new TypeError('offline'))
    : Promise.resolve({ ok: r.ok ?? true, status: r.status ?? 200, json: async () => r.body })
  const fetchMock = vi.fn((url: string, _init?: RequestInit) => url.includes('/api/fraud-risk/model') ? respond(routes.model ?? { body: model })
    : url.includes('fraud_heldout.json') ? respond(routes.snapshot ?? { body: snapshot })
    : url.includes('/api/fraud-risk/score') ? respond(routes.score ?? { body: scored }) : respond({ ok: false, status: 404 }))
  vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)
  return fetchMock
}

const pasteAll = () => {
  fireEvent.click(screen.getByText('Paste a transaction'))
  fireEvent.change(screen.getByLabelText('Pasted transaction values'), { target: { value: FRAUD_FIELDS.map((f, i) => f === 'Time' ? '406' : f === 'Amount' ? '0' : String(i % 3 - 1)).join(',') } })
  fireEvent.click(screen.getByRole('button', { name: 'Fill form' }))
}

describe('Fraud Intelligence workspace', () => {
  it('renders held-out KPIs with labelled sources and threshold', async () => {
    mockFetch({})
    render(<FraudIntelligence/>)
    expect(screen.getByRole('heading', { name: 'Fraud Intelligence' })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('Held-out test transactions')).toBeInTheDocument())
    const kpis = screen.getByLabelText('Held-out test KPIs')
    for (const value of ['56,746', '0.167%', '97.26%', '74.74%', '84.52%', '82.97%', '97.25%', '0.35']) expect(within(kpis).getByText(value)).toBeInTheDocument()
    expect(within(kpis).getByText('Fraud prevalence (test set)')).toBeInTheDocument()
    expect(screen.getAllByText('HELD-OUT TEST · STATIC SNAPSHOT').length).toBeGreaterThan(3)
    expect(screen.getByText('Live fraud monitoring')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /ROC curve · AUC 97.25%/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Precision–recall · AP 82.97%/ })).toBeInTheDocument()
  })

  it('shows the four risk bands with counts and an outcome caveat', async () => {
    mockFetch({})
    render(<FraudIntelligence/>)
    const table = await screen.findByRole('table', { name: 'Risk category distribution' })
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows.map(r => within(r).getAllByRole('cell')[0].textContent)).toEqual(['Low', 'Moderate', 'High', 'Very High'])
    expect(within(rows[0]).getByText('56,664')).toBeInTheDocument()
    expect(within(rows[3]).getByText('70')).toBeInTheDocument()
    expect(rows[3]).toHaveAttribute('title', expect.stringContaining('69 carry an observed fraud label'))
    expect(screen.getByText(/Bands are groupings of the model score, not confirmed outcomes/)).toBeInTheDocument()
  })

  it('renders explainability with log-odds caveats and notebook agreement', async () => {
    mockFetch({})
    render(<FraudIntelligence/>)
    expect(await screen.findByRole('heading', { name: 'Global feature importance (mean |SHAP|)' })).toBeInTheDocument()
    expect(screen.getAllByText('V12_V11_interaction').length).toBeGreaterThan(0)
    expect(screen.getByText(/not percentage points of fraud probability/)).toBeInTheDocument()
    expect(screen.getByText(/not evidence of causation/)).toBeInTheDocument()
    expect(screen.getByText(/match the notebook’s recorded ranking exactly/)).toBeInTheDocument()
  })

  it('shows loading, then an explicit unavailable state when the snapshot is missing', async () => {
    mockFetch({ snapshot: { pending: true } })
    render(<FraudIntelligence/>)
    expect(screen.getByText('Loading held-out fraud snapshot')).toBeInTheDocument()
    cleanup()
    mockFetch({ snapshot: { ok: false, status: 404 } })
    render(<FraudIntelligence/>)
    expect(await screen.findByText('Held-out fraud snapshot unavailable')).toBeInTheDocument()
    expect(screen.getByText(/python scripts\/build_fraud_snapshot.py/)).toBeInTheDocument()
    expect(screen.queryByText('97.26%')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Held-out test KPIs')).not.toBeInTheDocument()
  })

  it('rejects a malformed snapshot rather than rendering partial numbers', async () => {
    mockFetch({ snapshot: { body: { population: 'held_out_test', transactions: 56746 } } })
    render(<FraudIntelligence/>)
    expect(await screen.findByText(/not in the expected format/)).toBeInTheDocument()
    expect(screen.queryByText('56,746 benchmark transactions')).not.toBeInTheDocument()
  })

  it('disables scoring when the model API is unavailable but keeps benchmark analytics', async () => {
    mockFetch({ model: { reject: true } })
    render(<FraudIntelligence/>)
    expect(await screen.findByText('Fraud scoring unavailable')).toBeInTheDocument()
    expect(screen.getByText('Unable to connect to the service')).toBeInTheDocument()
    expect(await screen.findByLabelText('Held-out test KPIs')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Assess transaction' })).not.toBeInTheDocument()
  })

  it('validates the transaction before calling the API', async () => {
    const fetchMock = mockFetch({})
    render(<FraudIntelligence/>)
    fireEvent.click(await screen.findByRole('button', { name: 'Assess transaction' }))
    expect(screen.getByText('30 fields need attention before scoring.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Amount'), { target: { value: '-5' } })
    fireEvent.change(screen.getByLabelText('V3'), { target: { value: 'abc' } })
    fireEvent.click(screen.getByRole('button', { name: 'Assess transaction' }))
    expect(screen.getByText('Must be 0 or greater')).toBeInTheDocument()
    expect(screen.getByText('Enter a finite number')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/score'))).toBe(false)
  })

  it('scores a valid transaction and renders the API result without recomputing it', async () => {
    const fetchMock = mockFetch({})
    render(<FraudIntelligence/>)
    await screen.findByRole('button', { name: 'Assess transaction' })
    pasteAll()
    fireEvent.click(screen.getByRole('button', { name: 'Assess transaction' }))
    await waitFor(() => expect(screen.getByTestId('fraud-score')).toHaveTextContent('0.9123'))
    const call = fetchMock.mock.calls.find(([url]) => String(url).includes('/api/fraud-risk/score'))!
    const body = JSON.parse((call[1] as RequestInit).body as string)
    expect(Object.keys(body)).toEqual([...FRAUD_FIELDS])
    expect(body.Time).toBe(406); expect(body).not.toHaveProperty('Class')
    const result = screen.getByRole('heading', { name: 'Fraud risk score' }).closest('section')!
    expect(within(result).getAllByText('Very High').length).toBeGreaterThan(0)
    expect(within(result).getByText('At or above the 0.35 decision threshold')).toBeInTheDocument()
    expect(within(result).getByText('This transaction')).toBeInTheDocument()
    expect(within(result).getByText(/not proof of fraud/)).toBeInTheDocument()
  })

  it('shows the API validation error when scoring is rejected', async () => {
    mockFetch({ score: { ok: false, status: 422, body: { success: false, error: { code: 'VALIDATION_ERROR', message: "Field 'Amount' must be non-negative." } } } })
    render(<FraudIntelligence/>)
    await screen.findByRole('button', { name: 'Assess transaction' })
    pasteAll()
    fireEvent.click(screen.getByRole('button', { name: 'Assess transaction' }))
    expect(await screen.findByText('The scoring API rejected the transaction')).toBeInTheDocument()
    expect(screen.getByText("Field 'Amount' must be non-negative.")).toBeInTheDocument()
  })
})
