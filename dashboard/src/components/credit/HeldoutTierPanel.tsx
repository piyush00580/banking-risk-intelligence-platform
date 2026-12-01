import type { CreditHeldoutSnapshot, RiskTier } from '../../types'
import { formatInteger, formatPercent } from '../../lib/format'
import StatusBadge from '../StatusBadge'
import { tierTone } from './RiskTierLegend'

/** Tier distribution of the 6,483 held-out applications from the generated snapshot (aggregates only). */
export default function HeldoutTierPanel({ snapshot, tiers }: { snapshot: CreditHeldoutSnapshot; tiers: RiskTier[] }) {
  return <section className="panel" aria-labelledby="tier-dist-title">
    <div className="panel-heading"><div><span className="panel-kicker">PHASE 9.1 EXPORT · HELD-OUT TEST</span><h3 id="tier-dist-title">Risk tier distribution</h3></div></div>
    <p className="panel-description">How the {formatInteger(snapshot.applications)} held-out applications fall into each tier, with the observed default rate in each tier.</p>
    <div className="tier-dist">
      <div className="tier-dist-head" aria-hidden="true"><span>Tier</span><span>Share of applications</span><span>Observed</span><span>Mean est.</span></div>
      {snapshot.tier_distribution.map(row => {
        const share = snapshot.applications ? row.applications / snapshot.applications : 0
        const context = `${row.tier}: ${formatInteger(row.applications)} applications (${formatPercent(share, 1)}); ${formatInteger(row.observed_defaults)} observed defaults (${formatPercent(row.observed_default_rate)}); mean estimated probability ${formatPercent(row.mean_predicted_default_probability)}.`
        return <div className="tier-dist-row" key={row.tier} title={context} aria-label={context} tabIndex={0}>
          <StatusBadge tone={tierTone(tiers, row.tier)}>{row.tier.replace(/ \(.*\)$/, '')}</StatusBadge>
          <div className="share-cell"><div className="share-track"><div className="share-bar" style={{ width: `${Math.max(share * 100, 0.5)}%` }}/></div><span>{formatInteger(row.applications)} · {formatPercent(share, 1)}</span></div>
          <b>{formatPercent(row.observed_default_rate, 1)}</b>
          <span className="muted-num">{formatPercent(row.mean_predicted_default_probability, 1)}</span>
        </div>
      })}
    </div>
    <div className="chart-footnote">Observed = share of loans in the tier that defaulted. Mean est. = mean model probability. Tiers are as exported in Phase 9.1 and were checked against the 0.15 / {snapshot.model.decision_threshold.toFixed(2)} rules when the snapshot was built.</div>
  </section>
}

/** Observed default rate vs mean estimated probability by 0.1-wide score band (same 0–100% scale). */
export function ScoreBandChart({ snapshot }: { snapshot: CreditHeldoutSnapshot }) {
  const threshold = snapshot.model.decision_threshold
  return <section className="panel" aria-labelledby="bands-title">
    <div className="panel-heading"><div><span className="panel-kicker">PHASE 9.1 EXPORT · HELD-OUT TEST</span><h3 id="bands-title">Estimated vs observed default rate by score band</h3></div></div>
    <p className="panel-description">Applications grouped by estimated probability. Bars show the observed default rate in each band; markers show the mean estimate.</p>
    <div className="band-chart" role="group" aria-label="Observed default rate and mean estimated probability by score band">
      <div className="band-gridlines" aria-hidden="true"><i/><i/><i/><i/></div>
      {snapshot.score_bands.map(band => {
        const label = `${Math.round(band.lower_bound * 100)}–${Math.round(band.upper_bound * 100)}%`
        const context = `Score band ${label}: ${formatInteger(band.applications)} applications; observed default rate ${formatPercent(band.observed_default_rate)}; mean estimate ${formatPercent(band.mean_predicted_default_probability)}${band.lower_bound < threshold && threshold < band.upper_bound ? `; contains the ${threshold.toFixed(2)} threshold` : ''}.`
        return <div className={`band-col${band.applications ? '' : ' band-empty'}`} key={band.lower_bound} title={context} aria-label={context} tabIndex={0}>
          <div className="band-plot">
            {band.observed_default_rate != null && <div className="band-bar" style={{ height: `${Math.max(band.observed_default_rate * 100, 0.8)}%` }}/>}
            {band.mean_predicted_default_probability != null && <div className="band-mark" style={{ bottom: `${band.mean_predicted_default_probability * 100}%` }}/>}
          </div>
          <span className="band-label">{label}</span>
          <span className="band-n">n={formatInteger(band.applications)}</span>
        </div>
      })}
    </div>
    <div className="legend"><span><i className="legend-orange"/>Observed default rate</span><span><i className="legend-mark"/>Mean estimated probability</span></div>
    <div className="chart-footnote">Bands with few applications (small n) are volatile.{(() => {
      const band = snapshot.score_bands.find(b => b.lower_bound <= threshold && threshold < b.upper_bound)
      return band ? ` The ${threshold.toFixed(2)} threshold falls inside the ${Math.round(band.lower_bound * 100)}–${Math.round(band.upper_bound * 100)}% band.` : ''
    })()}</div>
  </section>
}
