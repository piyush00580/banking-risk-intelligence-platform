import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import CreditIntelligence from './CreditIntelligence'

/* Fixtures mirror the API response shapes. They are test doubles, not dashboard data. */
const model = {
  model_name: 'Credit Risk XGBoost Classifier', model_version: '1.0.0', decision_threshold: 0.45, default_threshold: 0.5,
  threshold_selection: 'Test selection criterion',
  risk_tiers: [
    { name: 'Tier 1 (Prime)', lower_bound: 0, upper_bound: 0.15, rule: 'risk_score < 0.15' },
    { name: 'Tier 2 (Moderate)', lower_bound: 0.15, upper_bound: 0.45, rule: '0.15 <= risk_score < 0.45' },
    { name: 'Tier 3 (High Default Risk)', lower_bound: 0.45, upper_bound: 1, rule: 'risk_score >= 0.45' },
  ],
  input_schema: {
    fields: [], numerical_features: [], categorical_features: [],
    categorical_options: {
      person_home_ownership: ['MORTGAGE', 'OTHER', 'OWN', 'RENT'],
      loan_intent: ['DEBTCONSOLIDATION', 'EDUCATION', 'HOMEIMPROVEMENT', 'MEDICAL', 'PERSONAL', 'VENTURE'],
      loan_grade: ['A', 'B', 'C', 'D', 'E', 'F', 'G'], cb_person_default_on_file: ['N', 'Y'],
    },
  },
  held_out_evaluation: { population: 'held_out_test', label: 'x', test_records: 6483, train_records: 25928, total_records: 32411,
    metrics_at_selected_threshold: { roc_auc: 0.9, pr_auc: 0.8, precision: 0.95, recall: 0.7, f1_score: 0.8, confusion_matrix: { TP: 11, FP: 22, FN: 33, TN: 44 } } },
}
const score = { risk_type: 'credit_default', model_name: 'Credit Risk XGBoost Classifier', model_version: '1.0.0', risk_score: 0.3123, predicted_class: 0,
  risk_category: 'Tier 2 (Moderate)', decision_threshold: 0.45, score_interpretation: 'Estimated probability of loan default from the credit-risk model.', metadata: {} }
const source = { population: 'postgresql_credit_loans', label: 'PostgreSQL credit portfolio', description: '', view: 'v' }
const portfolio: Record<string, unknown> = {
  summary: { source, summary: { total_loans: 1200, total_defaults: 300, non_default_loans: 900, default_rate: 0.25, total_loan_amount: 12000000, average_loan_amount: 10000, average_interest_rate: 11.5 } },
  'by-grade': { source, rows: [{ loan_grade: 'A', total_loans: 700, defaults: 70, default_rate: 0.1, average_loan_amount: 9000, average_interest_rate: 7.3 }, { loan_grade: null, total_loans: 5, defaults: 1, default_rate: 0.2, average_loan_amount: 1000, average_interest_rate: null }] },
  'by-intent': { source, rows: [{ loan_intent: 'MEDICAL', total_loans: 400, defaults: 100, default_rate: 0.25, average_loan_amount: 8000 }] },
  segments: { source, rows: [{ home_ownership: 'RENT', age_segment: 'Under 25', income_segment: 'Under 25k', total_loans: 12, defaults: 6, default_rate: 0.5, average_loan_amount: 5000 }] },
}
const snapshot = {
  source: 's', population: 'held_out_test', model: { name: 'm', version: '1.0.0', decision_threshold: 0.45 }, export_rows: 32411, in_sample_rows_excluded: 25928,
  applications: 6483, observed_defaults: 1418, observed_default_rate: 0.2187, mean_predicted_default_probability: 0.2194,
  tier_distribution: [{ tier: 'Tier 1 (Prime)', lower_bound: 0, upper_bound: 0.15, applications: 4530, observed_defaults: 196, observed_default_rate: 196 / 4530, mean_predicted_default_probability: 0.05 }],
  score_bands: [{ lower_bound: 0, upper_bound: 0.1, applications: 3905, observed_defaults: 10, observed_default_rate: 10 / 3905, mean_predicted_default_probability: 0.03 }],
  confusion_matrix: { TP: 1, FP: 1, FN: 1, TN: 1 },
}

type Reply = { status: number; body?: unknown; invalidJson?: boolean }
function mockFetch(overrides: Record<string, Reply | ((init?: RequestInit) => Reply)> = {}) {
  const routes: Record<string, Reply | ((init?: RequestInit) => Reply)> = {
    '/api/credit-risk/model': { status: 200, body: { success: true, data: model } },
    '/api/credit-risk/score': { status: 200, body: { success: true, data: score } },
    '/data/credit_heldout.json': { status: 200, body: snapshot },
    ...Object.fromEntries(Object.entries(portfolio).map(([k, data]) => [`/api/credit-risk/portfolio/${k}`, { status: 200, body: { success: true, data } }])),
    ...overrides,
  }
  const fn = vi.fn((url: string, init?: RequestInit) => {
    const route = routes[url]
    const reply = typeof route === 'function' ? route(init) : route ?? { status: 404, body: { success: false, error: { code: 'NOT_FOUND', message: 'Not found' } } }
    return Promise.resolve({ ok: reply.status < 400, status: reply.status, json: async () => { if (reply.invalidJson) throw new SyntaxError('bad'); return reply.body } })
  })
  vi.stubGlobal('fetch', fn as unknown as typeof fetch)
  return fn
}
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const fill = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } })
async function fillApplicant() {
  await screen.findByRole('button', { name: 'Assess applicant' })
  fill('Age', '38'); fill('Annual income', '110000'); fill('Home ownership', 'OWN'); fill(/Employment length/, '12')
  fill('Loan intent', 'HOMEIMPROVEMENT'); fill('Loan grade', 'A'); fill('Loan amount', '5000'); fill(/Interest rate/, '7.25')
  fill('Prior default on file', 'N'); fill('Credit history length', '10')
}

describe('Credit Intelligence workspace', () => {
  it('pre-fills the loan-to-income suggestion and submits exactly the 11 contract fields', async () => {
    const fetchMock = mockFetch()
    render(<CreditIntelligence/>)
    await fillApplicant()
    expect(screen.getByLabelText(/Loan-to-income ratio/)).toHaveValue(0.05)
    expect(screen.getByText('Suggested')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Assess applicant' }))
    await screen.findByTestId('risk-score')
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/credit-risk/score')!
    expect(call[1]?.method).toBe('POST')
    const body = JSON.parse(String(call[1]?.body))
    expect(Object.keys(body).sort()).toEqual(['cb_person_cred_hist_length', 'cb_person_default_on_file', 'loan_amnt', 'loan_grade', 'loan_int_rate', 'loan_intent', 'loan_percent_income', 'person_age', 'person_emp_length', 'person_home_ownership', 'person_income'])
    expect(body).toMatchObject({ person_age: 38, person_income: 110000, loan_percent_income: 0.05, loan_grade: 'A', cb_person_default_on_file: 'N' })
  })

  it('renders the tier, class and threshold returned by the API without recomputing them', async () => {
    mockFetch({ '/api/credit-risk/score': { status: 200, body: { success: true, data: { ...score, risk_score: 0.05, risk_category: 'Tier 2 (Moderate)' } } } })
    render(<CreditIntelligence/>)
    await fillApplicant()
    fireEvent.click(screen.getByRole('button', { name: 'Assess applicant' }))
    const result = (await screen.findByTestId('risk-score')).closest('section')!
    expect(within(result).getByText('5.00%')).toBeInTheDocument()
    expect(within(result).getByText('Tier 2 (Moderate)')).toBeInTheDocument()
    expect(within(result).getByText(/Below the 0.45 decision threshold/)).toBeInTheDocument()
    expect(screen.getByText('Recent assessments')).toBeInTheDocument()
  })

  it('submits a manually edited ratio and requires manual entry when income is zero', async () => {
    const fetchMock = mockFetch()
    render(<CreditIntelligence/>)
    await fillApplicant()
    fill(/Loan-to-income ratio/, '0.2')
    expect(screen.getByText('Manual')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Use suggestion 0.05' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Assess applicant' }))
    await screen.findByTestId('risk-score')
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/credit-risk/score')!
    expect(JSON.parse(String(call[1]?.body)).loan_percent_income).toBe(0.2)

    fireEvent.click(screen.getByRole('button', { name: 'Reset' }))
    fill('Annual income', '0'); fill('Loan amount', '5000')
    expect(screen.getByLabelText(/Loan-to-income ratio/)).toHaveValue(null)
    expect(screen.getByText(/Manual entry required/)).toBeInTheDocument()
  })

  it('shows API validation (422) and model-not-ready (503) messages', async () => {
    mockFetch({ '/api/credit-risk/score': { status: 422, body: { success: false, error: { code: 'VALIDATION_ERROR', message: "Field 'person_age' must be a finite number or null." } } } })
    render(<CreditIntelligence/>)
    await fillApplicant()
    fireEvent.click(screen.getByRole('button', { name: 'Assess applicant' }))
    expect(await screen.findByText("Field 'person_age' must be a finite number or null.")).toBeInTheDocument()
    expect(screen.getByText('The scoring API rejected the applicant')).toBeInTheDocument()
    cleanup()

    mockFetch({ '/api/credit-risk/score': { status: 503, body: { success: false, error: { code: 'MODEL_NOT_READY', message: 'A required risk model is unavailable.' } } } })
    render(<CreditIntelligence/>)
    await fillApplicant()
    fireEvent.click(screen.getByRole('button', { name: 'Assess applicant' }))
    expect(await screen.findByText('Credit model not ready')).toBeInTheDocument()
    expect(screen.queryByTestId('risk-score')).not.toBeInTheDocument()
  })

  it('blocks submission with field errors before calling the API', async () => {
    const fetchMock = mockFetch()
    render(<CreditIntelligence/>)
    fireEvent.click(await screen.findByRole('button', { name: 'Assess applicant' }))
    expect(screen.getAllByText('Required').length).toBeGreaterThan(0)
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/credit-risk/score')).toBe(false)
  })

  it('renders PostgreSQL aggregates, including null groups, and the held-out snapshot with source labels', async () => {
    mockFetch()
    render(<CreditIntelligence/>)
    expect(await screen.findByText('1,200')).toBeInTheDocument()
    expect(screen.getByText('25.00%')).toBeInTheDocument()
    expect(screen.getByText('Not recorded')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Rent' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByText(/n=12 ·low/)).toBeInTheDocument()
    expect(await screen.findByText('Risk tier distribution')).toBeInTheDocument()
    expect(screen.getByText('6,483 applications')).toBeInTheDocument()
    expect(screen.getByText('Classification performance at 0.45')).toBeInTheDocument()
    expect(screen.getAllByText('LIVE MODEL API').length).toBeGreaterThan(0)
    expect(screen.getAllByText('HELD-OUT TEST').length).toBeGreaterThan(0)
    expect(screen.getByText('POSTGRESQL · OBSERVED')).toBeInTheDocument()
  })

  it('shows unavailable states, not numbers, when PostgreSQL or the snapshot is missing', async () => {
    const down = { status: 503, body: { success: false, error: { code: 'DATABASE_UNAVAILABLE', message: 'The PostgreSQL credit portfolio is unavailable.' } } }
    mockFetch({
      '/api/credit-risk/portfolio/summary': down, '/api/credit-risk/portfolio/by-grade': down,
      '/api/credit-risk/portfolio/by-intent': down, '/api/credit-risk/portfolio/segments': down,
      '/data/credit_heldout.json': { status: 200, invalidJson: true },
    })
    render(<CreditIntelligence/>)
    expect(await screen.findByText('PostgreSQL portfolio unavailable')).toBeInTheDocument()
    expect(screen.getByText('The PostgreSQL credit portfolio is unavailable.')).toBeInTheDocument()
    expect(await screen.findByText('Held-out tier snapshot not generated')).toBeInTheDocument()
    expect(screen.getByText(/build_credit_snapshot\.py/)).toBeInTheDocument()
    expect(screen.queryByText('Risk tier distribution')).not.toBeInTheDocument()
    expect(screen.queryByText('Loans in database')).not.toBeInTheDocument()
  })

  it('disables scoring when model metadata is unavailable', async () => {
    mockFetch({ '/api/credit-risk/model': { status: 503, body: { success: false, error: { code: 'MODEL_NOT_READY', message: 'Credit-risk model metadata is unavailable.' } } } })
    render(<CreditIntelligence/>)
    expect(await screen.findByText('Credit model metadata unavailable')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Assess applicant' })).not.toBeInTheDocument()
  })
})
