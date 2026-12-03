import type { FraudTransaction } from '../types'

/** The exact raw feature order of the scoring API contract: Time, V1–V28, Amount. */
export const PCA_FIELDS = Array.from({ length: 28 }, (_, i) => `V${i + 1}`)
export const FRAUD_FIELDS = ['Time', ...PCA_FIELDS, 'Amount'] as const
export type FraudField = typeof FRAUD_FIELDS[number]
export type TransactionForm = Record<string, string>
export type TransactionErrors = Partial<Record<string, string>>

export const emptyTransactionForm = (): TransactionForm => Object.fromEntries(FRAUD_FIELDS.map(f => [f, '']))

const NUMBER = /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/
/** Strict decimal parsing: rejects blanks, words, "1,5", hex, NaN and Infinity. */
export function parseStrictNumber(text: string): number | null {
  const trimmed = text.trim()
  if (!NUMBER.test(trimmed)) return null
  const value = Number(trimmed)
  return Number.isFinite(value) ? value : null
}

const NON_NEGATIVE = new Set(['Time', 'Amount'])

/** Validates all 30 inputs and returns the exact API payload, or per-field errors. Nothing is scored here. */
export function buildTransaction(form: TransactionForm): { transaction: FraudTransaction | null; errors: TransactionErrors } {
  const errors: TransactionErrors = {}
  const transaction: FraudTransaction = {}
  for (const field of FRAUD_FIELDS) {
    const raw = form[field] ?? ''
    if (raw.trim() === '') { errors[field] = 'Required'; continue }
    const value = parseStrictNumber(raw)
    if (value === null) { errors[field] = 'Enter a finite number'; continue }
    if (NON_NEGATIVE.has(field) && value < 0) { errors[field] = 'Must be 0 or greater'; continue }
    transaction[field] = value
  }
  return Object.keys(errors).length ? { transaction: null, errors } : { transaction, errors }
}

/** Paste-time check that Time and Amount are not negative; V1–V28 may be negative. */
function negativeField(valueOf: (field: FraudField) => number): string | null {
  const fields = (['Time', 'Amount'] as const).filter(f => valueOf(f) < 0)
  return fields.length ? fields.map(f => `${f} must be 0 or greater (pasted value ${valueOf(f)}).`).join(' ') : null
}

/**
 * Parses a pasted transaction: either 30 numbers in API order (comma, tab, semicolon or
 * whitespace separated), or a JSON object with exactly the 30 feature keys. The target
 * column "Class" is never accepted.
 */
export function parsePastedTransaction(text: string): { form: TransactionForm | null; error: string | null } {
  const trimmed = text.trim()
  if (!trimmed) return { form: null, error: 'Paste 30 values or a JSON object first.' }
  if (trimmed.startsWith('{')) {
    let parsed: unknown
    try { parsed = JSON.parse(trimmed) } catch { return { form: null, error: 'The pasted JSON could not be parsed.' } }
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return { form: null, error: 'The pasted JSON must be an object.' }
    const keys = Object.keys(parsed)
    if (keys.includes('Class')) return { form: null, error: 'Remove "Class": the observed label is never sent to the model.' }
    const missing = FRAUD_FIELDS.filter(f => !keys.includes(f))
    const extra = keys.filter(k => !(FRAUD_FIELDS as readonly string[]).includes(k))
    if (missing.length || extra.length) {
      return { form: null, error: [missing.length ? `missing ${missing.join(', ')}` : '', extra.length ? `unexpected ${extra.join(', ')}` : ''].filter(Boolean).join('; ') }
    }
    const record = parsed as Record<string, unknown>
    const bad = FRAUD_FIELDS.filter(f => typeof record[f] !== 'number' || !Number.isFinite(record[f] as number))
    if (bad.length) return { form: null, error: `Non-numeric values for ${bad.join(', ')}.` }
    const negative = negativeField(f => record[f] as number)
    if (negative) return { form: null, error: negative }
    return { form: Object.fromEntries(FRAUD_FIELDS.map(f => [f, String(record[f])])), error: null }
  }
  const tokens = trimmed.split(/[\s,;]+/).filter(Boolean)
  if (tokens.length !== FRAUD_FIELDS.length) {
    return { form: null, error: `Expected ${FRAUD_FIELDS.length} values in the order Time, V1–V28, Amount; found ${tokens.length}.` }
  }
  const invalid = tokens.map((t, i) => parseStrictNumber(t) === null ? FRAUD_FIELDS[i] : null).filter(Boolean)
  if (invalid.length) return { form: null, error: `Non-numeric values for ${invalid.join(', ')}.` }
  const negative = negativeField(f => parseStrictNumber(tokens[FRAUD_FIELDS.indexOf(f)]) as number)
  if (negative) return { form: null, error: negative }
  return { form: Object.fromEntries(FRAUD_FIELDS.map((f, i) => [f, tokens[i]])), error: null }
}

/** True when a valid value lies outside the held-out 1st–99th percentile range (guidance only, never blocks). */
export function outsideReference(text: string, reference?: { p01: number; p99: number }): boolean {
  if (!reference) return false
  const value = parseStrictNumber(text)
  return value !== null && (value < reference.p01 || value > reference.p99)
}
