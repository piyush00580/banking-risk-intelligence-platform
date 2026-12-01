import type { CreditApplicant, CreditScore, RiskTier } from '../../types'
import { categoryLabel, formatAmount, formatPercent } from '../../lib/format'
import StatusBadge from '../StatusBadge'
import { tierTone } from './RiskTierLegend'

export type Assessment = { id: number; at: Date; applicant: CreditApplicant; result: CreditScore }

/** In-memory list of this session's API results; cleared on reload and never persisted. */
export default function AssessmentHistory({ items, tiers, onClear }: { items: Assessment[]; tiers: RiskTier[]; onClear: () => void }) {
  if (!items.length) return null
  return <section className="panel history-panel" aria-labelledby="history-title">
    <div className="panel-heading"><div><span className="panel-kicker">THIS SESSION ONLY</span><h3 id="history-title">Recent assessments</h3></div><button type="button" className="link-button" onClick={onClear}>Clear</button></div>
    <ol className="history-list">
      {items.map(item => <li key={item.id}>
        <span className="history-time">{item.at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
        <span className="history-desc">Grade {item.applicant.loan_grade} · {categoryLabel(item.applicant.loan_intent)} · {formatAmount(item.applicant.loan_amnt)}</span>
        <b>{formatPercent(item.result.risk_score)}</b>
        <StatusBadge tone={tierTone(tiers, item.result.risk_category)}>{item.result.risk_category.replace(/ \(.*\)$/, '')}</StatusBadge>
      </li>)}
    </ol>
    <p className="history-note">Held in browser memory only and cleared on reload. Not saved to any database.</p>
  </section>
}
