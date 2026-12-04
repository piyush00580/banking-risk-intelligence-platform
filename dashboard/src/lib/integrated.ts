import type { CreditHeldoutSnapshot, CreditModelInfo, FraudHeldoutSnapshot, FraudModelInfo } from '../types'

/**
 * Helpers for the Integrated Risk Intelligence workspace.
 *
 * The credit and fraud domains are kept strictly separate: nothing here adds, averages,
 * weights or otherwise combines credit and fraud scores, counts or rates.
 */

export type RuleCheck =
  | { status: 'verified'; detail: string }
  | { status: 'mismatch'; detail: string }
  | { status: 'unverified'; detail: string }

const close = (a: number, b: number) => Math.abs(a - b) < 1e-9
const fixed = (v: number) => v.toFixed(2)

/** Score rule for a half-open band [lower, upper), with the top band closed at 1. */
export function bandRule(lower: number, upper: number, isFirst: boolean, isLast: boolean) {
  if (isFirst) return `score < ${fixed(upper)}`
  if (isLast) return `score >= ${fixed(lower)}`
  return `${fixed(lower)} <= score < ${fixed(upper)}`
}

/** Snapshot credit tiers as display rules (bounds come from the verified snapshot, not from this code). */
export const creditTierRules = (snapshot: CreditHeldoutSnapshot) => snapshot.tier_distribution.map((t, i, all) => ({
  name: t.tier, rule: bandRule(t.lower_bound, t.upper_bound, i === 0, i === all.length - 1),
}))

/** Confirms the snapshot's credit threshold and tier bounds equal the live model metadata. */
export function verifyCreditRules(snapshot: CreditHeldoutSnapshot, model: CreditModelInfo | null): RuleCheck {
  if (!model) return { status: 'unverified', detail: 'Model metadata API unavailable; showing the snapshot’s rules without a live cross-check.' }
  const problems: string[] = []
  if (!close(snapshot.model.decision_threshold, model.decision_threshold)) problems.push(`threshold ${snapshot.model.decision_threshold} vs ${model.decision_threshold}`)
  const tiers = snapshot.tier_distribution
  if (tiers.length !== model.risk_tiers.length) problems.push(`${tiers.length} snapshot tiers vs ${model.risk_tiers.length} in metadata`)
  else tiers.forEach((t, i) => {
    const m = model.risk_tiers[i]
    if (t.tier !== m.name || !close(t.lower_bound, m.lower_bound) || !close(t.upper_bound, m.upper_bound)) problems.push(`${t.tier} bounds differ from ${m.name}`)
  })
  return problems.length
    ? { status: 'mismatch', detail: `Snapshot and model metadata disagree: ${problems.join('; ')}. Regenerate the credit snapshot.` }
    : { status: 'verified', detail: `Threshold ${fixed(model.decision_threshold)} and ${tiers.length} tiers match models/credit_risk_metadata.json via GET /api/credit-risk/model.` }
}

/** Confirms the snapshot's fraud threshold and band bounds equal the live model metadata. */
export function verifyFraudRules(snapshot: FraudHeldoutSnapshot, model: FraudModelInfo | null): RuleCheck {
  if (!model) return { status: 'unverified', detail: 'Model metadata API unavailable; showing the snapshot’s rules without a live cross-check.' }
  const problems: string[] = []
  if (!close(snapshot.model.decision_threshold, model.decision_threshold)) problems.push(`threshold ${snapshot.model.decision_threshold} vs ${model.decision_threshold}`)
  if (snapshot.risk_bands.length !== model.risk_bands.length) problems.push(`${snapshot.risk_bands.length} snapshot bands vs ${model.risk_bands.length} in metadata`)
  else snapshot.risk_bands.forEach((b, i) => {
    const m = model.risk_bands[i]
    if (b.key !== m.key || !close(b.lower_bound, m.lower_bound) || !close(b.upper_bound, m.upper_bound)) problems.push(`${b.label} bounds differ from ${m.label}`)
  })
  return problems.length
    ? { status: 'mismatch', detail: `Snapshot and model metadata disagree: ${problems.join('; ')}. Regenerate the fraud snapshot.` }
    : { status: 'verified', detail: `Threshold ${fixed(model.decision_threshold)} and ${snapshot.risk_bands.length} bands match models/fraud_detection_metadata.json via GET /api/fraud-risk/model.` }
}
