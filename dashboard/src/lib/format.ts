/** Shared display formatters. Missing values render as an em dash, never as zero. */
const dash = '—'
const integer = new Intl.NumberFormat('en-US')
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })
const decimal = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const ok = (v: number | null | undefined): v is number => typeof v === 'number' && Number.isFinite(v)

export const formatInteger = (v: number | null | undefined) => ok(v) ? integer.format(v) : dash
export const formatCompact = (v: number | null | undefined) => ok(v) ? compact.format(v) : dash
export const formatAmount = (v: number | null | undefined) => ok(v) ? decimal.format(v) : dash
/** Fraction (0–1) to percentage text. */
export const formatPercent = (v: number | null | undefined, digits = 2) => ok(v) ? `${(v * 100).toFixed(digits)}%` : dash
/** Value already expressed in percentage points (e.g. interest rate 11.25). */
export const formatRatePoints = (v: number | null | undefined) => ok(v) ? `${v.toFixed(2)}%` : dash
export const formatScore = (v: number | null | undefined) => ok(v) ? v.toFixed(4) : dash

const labels: Record<string, string> = {
  MORTGAGE: 'Mortgage', OTHER: 'Other', OWN: 'Own', RENT: 'Rent',
  DEBTCONSOLIDATION: 'Debt consolidation', EDUCATION: 'Education', HOMEIMPROVEMENT: 'Home improvement',
  MEDICAL: 'Medical', PERSONAL: 'Personal', VENTURE: 'Venture',
}
/** Human label for a source category; null groups are shown explicitly rather than dropped. */
export const categoryLabel = (v: string | null | undefined) => v == null ? 'Not recorded' : labels[v] ?? v
