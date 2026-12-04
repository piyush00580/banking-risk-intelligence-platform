import { describe, expect, it } from 'vitest'
import { bandRule, creditTierRules, verifyCreditRules, verifyFraudRules } from './integrated'
import type { CreditHeldoutSnapshot, CreditModelInfo, FraudHeldoutSnapshot, FraudModelInfo } from '../types'

const tier = (tier: string, lower_bound: number, upper_bound: number) => ({ tier, lower_bound, upper_bound, applications: 1, observed_defaults: 0, observed_default_rate: 0, mean_predicted_default_probability: 0 })
const creditSnapshot = { model: { name: 'c', version: '1', decision_threshold: 0.45 },
  tier_distribution: [tier('Tier 1 (Prime)', 0, 0.15), tier('Tier 2 (Moderate)', 0.15, 0.45), tier('Tier 3 (High Default Risk)', 0.45, 1)] } as unknown as CreditHeldoutSnapshot
const creditModel = { decision_threshold: 0.45, risk_tiers: creditSnapshot.tier_distribution.map(t => ({ name: t.tier, lower_bound: t.lower_bound, upper_bound: t.upper_bound, rule: '' })) } as unknown as CreditModelInfo
const bands = [['low', 'Low', 0, 0.1], ['moderate', 'Moderate', 0.1, 0.35], ['high', 'High', 0.35, 0.75], ['very_high', 'Very High', 0.75, 1]] as const
const fraudSnapshot = { model: { decision_threshold: 0.35 }, risk_bands: bands.map(([key, label, lower_bound, upper_bound]) => ({ key, label, lower_bound, upper_bound })) } as unknown as FraudHeldoutSnapshot
const fraudModel = { decision_threshold: 0.35, risk_bands: fraudSnapshot.risk_bands.map(b => ({ ...b })) } as unknown as FraudModelInfo

describe('integrated workspace rules', () => {
  it('formats half-open band rules from bounds', () => {
    expect(bandRule(0, 0.15, true, false)).toBe('score < 0.15')
    expect(bandRule(0.15, 0.45, false, false)).toBe('0.15 <= score < 0.45')
    expect(bandRule(0.45, 1, false, true)).toBe('score >= 0.45')
    expect(creditTierRules(creditSnapshot).map(t => t.rule)).toEqual(['score < 0.15', '0.15 <= score < 0.45', 'score >= 0.45'])
  })

  it('verifies credit rules against live metadata and reports disagreement', () => {
    expect(verifyCreditRules(creditSnapshot, creditModel).status).toBe('verified')
    expect(verifyCreditRules(creditSnapshot, null).status).toBe('unverified')
    const moved = { ...creditModel, decision_threshold: 0.5 } as CreditModelInfo
    expect(verifyCreditRules(creditSnapshot, moved)).toMatchObject({ status: 'mismatch', detail: expect.stringContaining('threshold 0.45 vs 0.5') })
    const shifted = { ...creditModel, risk_tiers: creditModel.risk_tiers.map((t, i) => i === 0 ? { ...t, upper_bound: 0.2 } : t) } as CreditModelInfo
    expect(verifyCreditRules(creditSnapshot, shifted).status).toBe('mismatch')
  })

  it('verifies fraud bands against live metadata and reports disagreement', () => {
    expect(verifyFraudRules(fraudSnapshot, fraudModel).status).toBe('verified')
    expect(verifyFraudRules(fraudSnapshot, null).status).toBe('unverified')
    expect(verifyFraudRules(fraudSnapshot, { ...fraudModel, decision_threshold: 0.4 } as FraudModelInfo).status).toBe('mismatch')
    expect(verifyFraudRules(fraudSnapshot, { ...fraudModel, risk_bands: fraudModel.risk_bands.slice(0, 3) } as FraudModelInfo).status).toBe('mismatch')
  })
})
