import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import App from '../App'
import IntegratedRisk from './IntegratedRisk'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const group = (applications: number, observed_defaults: number) => ({ applications, observed_defaults, observed_default_rate: observed_defaults / applications, mean_predicted_default_probability: 0.2 })
const creditSnapshot = {
  source: 'fixture', population: 'held_out_test', model: { name: 'Credit Risk XGBoost Classifier', version: '1.0.0', decision_threshold: 0.45 },
  export_rows: 32411, in_sample_rows_excluded: 25928, applications: 6483, observed_defaults: 1418,
  observed_default_rate: 0.2187258985, mean_predicted_default_probability: 0.2194462337,
  tier_distribution: [
    { tier: 'Tier 1 (Prime)', lower_bound: 0, upper_bound: 0.15, ...group(4530, 196) },
    { tier: 'Tier 2 (Moderate)', lower_bound: 0.15, upper_bound: 0.45, ...group(874, 191) },
    { tier: 'Tier 3 (High Default Risk)', lower_bound: 0.45, upper_bound: 1, ...group(1079, 1031) },
  ],
  score_bands: [], confusion_matrix: { TP: 1031, FP: 48, FN: 387, TN: 5017 }, checks: {},
}
const creditModel = { success: true, data: {
  model_name: 'Credit Risk XGBoost Classifier', model_version: '1.0.0', decision_threshold: 0.45, default_threshold: 0.5,
  threshold_selection: 'Empirical F1-score maximization via 5-fold Stratified Cross-Validation on training partition without test contamination',
  risk_tiers: creditSnapshot.tier_distribution.map(t => ({ name: t.tier, lower_bound: t.lower_bound, upper_bound: t.upper_bound, rule: '' })),
  input_schema: { fields: [], numerical_features: [], categorical_features: [], categorical_options: {} },
  held_out_evaluation: { population: 'held_out_test', label: 'x', test_records: 6483, train_records: 25928, total_records: 32411,
    metrics_at_selected_threshold: { roc_auc: 0.9409, pr_auc: 0.8955, precision: 0.9555, recall: 0.7271, f1_score: 0.8258, confusion_matrix: { TP: 1031, FP: 48, FN: 387, TN: 5017 } } },
} }
const bands = [
  { key: 'low', label: 'Low', lower_bound: 0, upper_bound: 0.1, rule: 'score < 0.10', transactions: 56664, observed_fraud: 21 },
  { key: 'moderate', label: 'Moderate', lower_bound: 0.1, upper_bound: 0.35, rule: '0.10 <= score < 0.35', transactions: 9, observed_fraud: 3 },
  { key: 'high', label: 'High', lower_bound: 0.35, upper_bound: 0.75, rule: '0.35 <= score < 0.75', transactions: 3, observed_fraud: 2 },
  { key: 'very_high', label: 'Very High', lower_bound: 0.75, upper_bound: 1, rule: 'score >= 0.75', transactions: 70, observed_fraud: 69 },
].map(b => ({ ...b, share_of_transactions: b.transactions / 56746, observed_legitimate: b.transactions - b.observed_fraud, observed_fraud_rate: b.observed_fraud / b.transactions, mean_score: 0.5 }))
const fraudSnapshot = {
  source: 'fixture', population: 'held_out_test',
  dataset: { name: 'fixture', raw_rows: 284807, cleaned_rows: 283726, duplicate_rows_removed: 1081, train_rows: 181584, validation_rows: 45396, test_rows: 56746, partitioning: 'x', test_partition_used_for_fitting_or_threshold_selection: false },
  model: { name: 'Fraud Detection XGBoost Champion', version: '1.0.0', algorithm: 'XGBoost binary classifier', decision_threshold: 0.35, threshold_selection: 'Selected on the validation partition (F1 sweep); the test partition was not used.' },
  transactions: 56746, fraud_transactions: 95, legitimate_transactions: 56651,
  metrics: { precision: 0.9726027397, recall: 0.7473684211, f1_score: 0.8452380952, pr_auc: 0.8297313133, roc_auc: 0.9724761676, fraud_prevalence: 0.0016741268 },
  confusion_matrix: { TP: 71, FP: 2, FN: 24, TN: 56649 },
  curves: { roc: [], precision_recall: [], roc_plot_resolution: 0.002, operating_point: { threshold: 0.35, fpr: 0, tpr: 0.75, precision: 0.97, recall: 0.75 } },
  risk_bands: bands, score_distribution: [],
  amount_analysis: { unit: 'EUR', by_class: {}, bins: [] }, feature_reference: [], explainability: null, limitations: [], checks: {},
}
const fraudModel = { success: true, data: {
  model_name: 'Fraud Detection XGBoost Champion', model_version: '1.0.0', algorithm: 'XGBoost binary classifier', decision_threshold: 0.35,
  risk_bands: bands.map(({ key, label, lower_bound, upper_bound, rule }) => ({ key, label, lower_bound, upper_bound, rule })), risk_band_note: null,
  input_schema: { fields: [], engineered_features: [], guidance: {} }, dataset: { population: 'x', test_rows: 56746, test_fraud_rows: 95, partitioning: null }, limitations: [],
} }

type Route = { ok?: boolean; status?: number; body?: unknown; reject?: boolean; pending?: boolean }
type Routes = Partial<Record<'creditSnapshot' | 'fraudSnapshot' | 'creditModel' | 'fraudModel', Route>>
function mockFetch(routes: Routes = {}) {
  const respond = (r: Route) => r.pending ? new Promise(() => {}) : r.reject ? Promise.reject(new TypeError('offline'))
    : Promise.resolve({ ok: r.ok ?? true, status: r.status ?? 200, json: async () => r.body })
  const fetchMock = vi.fn((url: string) =>
    url.includes('credit_heldout.json') ? respond(routes.creditSnapshot ?? { body: creditSnapshot })
    : url.includes('fraud_heldout.json') ? respond(routes.fraudSnapshot ?? { body: fraudSnapshot })
    : url.includes('/api/credit-risk/model') ? respond(routes.creditModel ?? { body: creditModel })
    : url.includes('/api/fraud-risk/model') ? respond(routes.fraudModel ?? { body: fraudModel })
    : new Promise(() => {}))
  vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)
  return fetchMock
}
const panel = (name: RegExp) => screen.getByRole('heading', { name }).closest('section') as HTMLElement

describe('Integrated Risk Intelligence workspace', () => {
  it('renders independent credit and fraud panels with their own KPIs and sources', async () => {
    mockFetch()
    render(<IntegratedRisk onNavigate={() => {}}/>)
    expect(screen.getByRole('heading', { name: 'Integrated Risk Intelligence' })).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('Rules verified')).toHaveLength(2))

    const credit = within(panel(/^Credit risk$/))
    for (const value of ['6,483', '21.87%', '21.94%', '0.45', '95.55%', '72.71%', '82.58%', '94.09%', '89.55%']) expect(credit.getByText(value)).toBeInTheDocument()
    expect(credit.getByText(/credit_heldout.json · held-out test split \(6,483 of 32,411/)).toBeInTheDocument()
    expect(credit.getByText(/models\/credit_risk_metadata.json via GET \/api\/credit-risk\/model · 6,483 held-out applications · threshold 0.45/)).toBeInTheDocument()
    expect(credit.queryByText('56,746')).not.toBeInTheDocument()

    const fraud = within(panel(/^Fraud risk$/))
    for (const value of ['56,746', '0.167%', '0.35', '97.26%', '74.74%', '84.52%', '82.97%', '97.25%']) expect(fraud.getByText(value)).toBeInTheDocument()
    expect(fraud.getByText(/fraud_heldout.json · held-out test split of the ULB\/Worldline benchmark/)).toBeInTheDocument()
    expect(fraud.queryByText('6,483')).not.toBeInTheDocument()
  })

  it('shows each model’s own threshold and categories, verified against metadata', async () => {
    mockFetch()
    render(<IntegratedRisk onNavigate={() => {}}/>)
    const tiers = await screen.findByRole('list', { name: 'Credit risk tiers' })
    expect(within(tiers).getAllByRole('listitem').map(li => li.textContent)).toEqual([
      'Tier 1 (Prime)score < 0.15', 'Tier 2 (Moderate)0.15 <= score < 0.45', 'Tier 3 (High Default Risk)score >= 0.45'])
    const fraudBands = screen.getByRole('list', { name: 'Fraud risk bands' })
    expect(within(fraudBands).getAllByRole('listitem').map(li => li.textContent)).toEqual([
      'Lowscore < 0.10', 'Moderate0.10 <= score < 0.35', 'High0.35 <= score < 0.75', 'Very Highscore >= 0.75'])
    await waitFor(() => expect(screen.getByText(/Threshold 0.45 and 3 tiers match/)).toBeInTheDocument())
    expect(screen.getByText(/Threshold 0.35 and 4 bands match/)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Credit model at threshold 0.45' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Fraud model at threshold 0.35' })).toBeInTheDocument()
  })

  it('keeps distributions separate and never shows a composite score or combined totals', async () => {
    const fetchMock = mockFetch()
    const { container } = render(<IntegratedRisk onNavigate={() => {}}/>)
    await waitFor(() => expect(screen.getAllByText('Rules verified')).toHaveLength(2))
    const creditDist = within(panel(/^Credit risk tiers$/))
    expect(creditDist.getByText(/4,530 applications · 69.9%/)).toBeInTheDocument()
    expect(creditDist.queryByText(/transactions/)).not.toBeInTheDocument()
    const fraudDist = within(panel(/^Fraud risk bands$/))
    expect(fraudDist.getByText(/70 transactions · 0.123%/)).toBeInTheDocument()
    expect(fraudDist.queryByText(/applications/)).not.toBeInTheDocument()

    const text = container.textContent ?? ''
    expect(text).not.toMatch(/63,229|63229/)            // 6,483 + 56,746
    expect(text).not.toMatch(/1,513\b/)                  // 1,418 defaults + 95 frauds
    expect(text).not.toMatch(/(composite|combined|overall|unified|integrated) (risk )?score[:\s]+\d/i)
    expect(screen.getByText('No composite risk score is calculated.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/score'))).toBe(false)
  })

  it('shows loading states while sources are pending', () => {
    mockFetch({ creditSnapshot: { pending: true }, fraudSnapshot: { pending: true }, creditModel: { pending: true }, fraudModel: { pending: true } })
    render(<IntegratedRisk onNavigate={() => {}}/>)
    for (const title of ['Loading credit held-out snapshot', 'Loading fraud held-out snapshot', 'Loading credit model metadata', 'Loading credit tier distribution', 'Loading fraud band distribution']) {
      expect(screen.getByText(title)).toBeInTheDocument()
    }
    expect(screen.queryByText('6,483')).not.toBeInTheDocument()
  })

  it('isolates failures: a missing credit snapshot does not hide fraud figures, and no values are substituted', async () => {
    mockFetch({ creditSnapshot: { ok: false, status: 404 } })
    render(<IntegratedRisk onNavigate={() => {}}/>)
    expect(await screen.findByText('Credit held-out snapshot unavailable')).toBeInTheDocument()
    expect(screen.getByText('Credit tier distribution unavailable')).toBeInTheDocument()
    expect(screen.getAllByText(/build_credit_snapshot.py/).length).toBeGreaterThanOrEqual(3)  // overview, distribution, performance
    expect(screen.queryByText('21.87%')).not.toBeInTheDocument()
    expect(within(panel(/^Fraud risk$/)).getByText('56,746')).toBeInTheDocument()
  })

  it('hides credit model metrics when the metadata API is down and marks rules as not cross-checked', async () => {
    mockFetch({ creditModel: { reject: true }, fraudModel: { reject: true } })
    render(<IntegratedRisk onNavigate={() => {}}/>)
    expect(await screen.findByText('Credit model metrics unavailable')).toBeInTheDocument()
    expect(screen.getByText(/Unable to connect to the service/)).toBeInTheDocument()
    expect(screen.queryByText('95.55%')).not.toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByText('Not cross-checked')).toHaveLength(2))
    expect(within(panel(/^Credit risk$/)).getByText('6,483')).toBeInTheDocument()
  })

  it('flags a snapshot that disagrees with model metadata', async () => {
    mockFetch({ fraudModel: { body: { ...fraudModel, data: { ...fraudModel.data, decision_threshold: 0.4 } } } })
    render(<IntegratedRisk onNavigate={() => {}}/>)
    await waitFor(() => expect(screen.getByText('Rules mismatch')).toBeInTheDocument())
    const alert = screen.getByText(/threshold 0.35 vs 0.4/).closest('[role=alert]')
    expect(alert).not.toBeNull()
    expect(within(panel(/^Fraud risk$/)).getByText('Rules mismatch')).toBeInTheDocument()
    expect(within(panel(/^Credit risk$/)).getByText('Rules verified')).toBeInTheDocument()
  })
})

describe('Integrated workspace navigation', () => {
  it('opens from the main navigation and drills through to each detailed workspace and back', async () => {
    mockFetch()
    render(<App/>)
    fireEvent.click(screen.getByRole('button', { name: /Integrated Risk/ }))
    expect(screen.getByRole('heading', { name: 'Integrated Risk Intelligence' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open Credit Intelligence' }))
    expect(screen.getByRole('heading', { name: 'Credit Intelligence' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Credit Intelligence/ })).toHaveAttribute('aria-current', 'page')

    fireEvent.click(screen.getByRole('button', { name: /Integrated Risk/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Open Fraud Intelligence →' }))
    expect(screen.getByRole('heading', { name: 'Fraud Intelligence' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Fraud Intelligence/ })).toHaveAttribute('aria-current', 'page')

    fireEvent.click(screen.getByRole('button', { name: /Integrated Risk/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Back to Overview' }))
    expect(screen.getByRole('heading', { name: /Overview/ })).toBeInTheDocument()
  })
})
