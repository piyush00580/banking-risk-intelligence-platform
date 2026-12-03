import type {
  CreditApplicant, CreditHeldoutSnapshot, CreditModelInfo, CreditPortfolio, CreditScore, DataSource,
  FraudHeldoutSnapshot, FraudModelInfo, FraudScore, FraudTransaction,
  GradeRow, Health, IntentRow, PortfolioSummary, SegmentRow, Snapshot,
} from '../types'

const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

/** Error carrying the HTTP status and the API's safe error code, when one was returned. */
export class ApiError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); this.name = 'ApiError' }
}
type Envelope<T> = { success: boolean; data: T; error?: { code?: string; message?: string } }

async function json<T>(url: string, init: RequestInit = {}, timeoutMs = 8000): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, { ...init, signal: AbortSignal.timeout(timeoutMs), headers: { Accept: 'application/json', ...(init.headers ?? {}) } })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') throw new ApiError('Request timed out')
    throw new ApiError('Unable to connect to the service')
  }
  let body: unknown
  let parsed = true
  try { body = await response.json() } catch { parsed = false }
  if (!response.ok) {
    const detail = parsed ? (body as Envelope<unknown> | null)?.error : undefined
    throw new ApiError(detail?.message ?? `Request failed (${response.status})`, response.status, detail?.code)
  }
  if (!parsed) throw new ApiError('Service returned an invalid response', response.status)
  return body as T
}

async function unwrap<T>(url: string, init?: RequestInit, timeoutMs?: number): Promise<T> {
  const envelope = await json<Envelope<T>>(url, init, timeoutMs)
  if (!envelope || typeof envelope !== 'object' || !envelope.success) {
    throw new ApiError(envelope?.error?.message ?? 'Service returned an unsuccessful response', undefined, envelope?.error?.code)
  }
  return envelope.data
}

export async function getHealth(): Promise<Health> {
  const envelope = await json<{ success: boolean; data: Health; error?: { message: string } }>(`${base}/api/health`)
  if (!envelope.success) throw new Error(envelope.error?.message ?? 'Health check failed')
  return envelope.data
}
export const getSnapshot = () => json<Snapshot>('/data/overview.json')

/* Phase 9.3 credit workspace */
export const getCreditModel = () => unwrap<CreditModelInfo>(`${base}/api/credit-risk/model`)

/** Scores one applicant through the unchanged Phase 8 endpoint; the payload must contain exactly the 11 model fields. */
export const scoreCredit = (applicant: CreditApplicant) => unwrap<CreditScore>(`${base}/api/credit-risk/score`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(applicant),
}, 20000)

export async function getCreditPortfolio(): Promise<CreditPortfolio> {
  const [summary, grades, intents, segments] = await Promise.all([
    unwrap<{ source: DataSource; summary: PortfolioSummary }>(`${base}/api/credit-risk/portfolio/summary`),
    unwrap<{ source: DataSource; rows: GradeRow[] }>(`${base}/api/credit-risk/portfolio/by-grade`),
    unwrap<{ source: DataSource; rows: IntentRow[] }>(`${base}/api/credit-risk/portfolio/by-intent`),
    unwrap<{ source: DataSource; rows: SegmentRow[] }>(`${base}/api/credit-risk/portfolio/segments`),
  ])
  return { source: summary.source, summary: summary.summary, byGrade: grades.rows, byIntent: intents.rows, segments: segments.rows }
}

/** Static aggregate built by dashboard/scripts/build_credit_snapshot.py; absent until generated locally. */
export async function getCreditHeldoutSnapshot(): Promise<CreditHeldoutSnapshot> {
  let snapshot: CreditHeldoutSnapshot
  try {
    snapshot = await json<CreditHeldoutSnapshot>('/data/credit_heldout.json')
  } catch (error) {
    throw new ApiError('The held-out credit snapshot has not been generated', error instanceof ApiError ? error.status : undefined, 'SNAPSHOT_MISSING')
  }
  const valid = snapshot && snapshot.population === 'held_out_test' && Array.isArray(snapshot.tier_distribution)
    && Array.isArray(snapshot.score_bands) && typeof snapshot.applications === 'number' && snapshot.confusion_matrix
  if (!valid) throw new ApiError('The held-out credit snapshot file is not in the expected format', undefined, 'SNAPSHOT_INVALID')
  return snapshot
}

/* Phase 9.4 fraud workspace */
export const getFraudModel = () => unwrap<FraudModelInfo>(`${base}/api/fraud-risk/model`)

/** Scores one transaction through the unchanged Phase 8 endpoint; the payload must contain exactly the 30 raw features. */
export const scoreFraud = (transaction: FraudTransaction) => unwrap<FraudScore>(`${base}/api/fraud-risk/score`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(transaction),
}, 20000)

/** Static aggregate built by dashboard/scripts/build_fraud_snapshot.py from the Phase 9.1 held-out export. */
export async function getFraudHeldoutSnapshot(): Promise<FraudHeldoutSnapshot> {
  let snapshot: FraudHeldoutSnapshot
  try {
    snapshot = await json<FraudHeldoutSnapshot>('/data/fraud_heldout.json')
  } catch (error) {
    throw new ApiError('The held-out fraud snapshot has not been generated', error instanceof ApiError ? error.status : undefined, 'SNAPSHOT_MISSING')
  }
  const valid = snapshot && snapshot.population === 'held_out_test' && typeof snapshot.transactions === 'number'
    && snapshot.confusion_matrix && snapshot.metrics && Array.isArray(snapshot.risk_bands) && snapshot.risk_bands.length === 4
    && Array.isArray(snapshot.score_distribution) && snapshot.curves && Array.isArray(snapshot.curves.roc)
    && snapshot.amount_analysis && Array.isArray(snapshot.amount_analysis.bins) && Array.isArray(snapshot.feature_reference)
  if (!valid) throw new ApiError('The held-out fraud snapshot file is not in the expected format', undefined, 'SNAPSHOT_INVALID')
  return snapshot
}
