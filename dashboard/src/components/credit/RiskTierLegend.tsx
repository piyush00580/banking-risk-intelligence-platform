import type { RiskTier } from '../../types'
import StatusBadge from '../StatusBadge'

const tones = ['good', 'warn', 'bad'] as const
/** Tier tone follows the tier's position in the model's ordered tier list (status colour + text label). */
export const tierTone = (tiers: RiskTier[], name: string) => {
  const index = tiers.findIndex(t => t.name === name)
  return index >= 0 ? tones[Math.min(index, tones.length - 1)] : 'muted'
}
const zoneClass = ['zone-prime', 'zone-moderate', 'zone-high']
const pct = (v: number) => `${Math.min(Math.max(v, 0), 1) * 100}%`

/** 0–1 probability scale with tier zones, the decision threshold and an optional score marker. */
export function ScoreScale({ tiers, threshold, score }: { tiers: RiskTier[]; threshold: number; score?: number }) {
  return <div className="score-scale" aria-hidden="true">
    <div className="scale-track">
      {tiers.map((tier, i) => <span key={tier.name} className={`scale-zone ${zoneClass[i] ?? ''}`} style={{ left: pct(tier.lower_bound), width: `calc(${pct(tier.upper_bound - tier.lower_bound)} - 2px)` }}/>)}
      <span className="scale-threshold" style={{ left: pct(threshold) }}><em>Threshold {threshold.toFixed(2)}</em></span>
      {score !== undefined && <span className="scale-marker" style={{ left: pct(score) }}/>}
    </div>
    <div className="scale-axis"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
  </div>
}

export default function RiskTierLegend({ tiers, threshold }: { tiers: RiskTier[]; threshold: number }) {
  return <section className="panel tier-legend" aria-labelledby="tier-legend-title">
    <div className="panel-heading"><div><span className="panel-kicker">MODEL RULES</span><h3 id="tier-legend-title">Risk tiers &amp; decision threshold</h3></div></div>
    <p className="panel-description">Tiers group the estimated default probability. At or above the {threshold.toFixed(2)} threshold the model classifies the applicant as likely to default.</p>
    <ScoreScale tiers={tiers} threshold={threshold}/>
    <ul className="tier-list">
      {tiers.map(tier => <li key={tier.name}><StatusBadge tone={tierTone(tiers, tier.name)}>{tier.name}</StatusBadge><code>{tier.rule}</code></li>)}
    </ul>
  </section>
}
