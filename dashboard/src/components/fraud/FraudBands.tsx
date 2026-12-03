import type { FraudBand } from '../../types'

const FALLBACK: Record<string, string> = { low: 'Low', moderate: 'Moderate', high: 'High', very_high: 'Very High' }
/** Display label for an API band key; unknown keys are shown verbatim rather than guessed. */
export const bandLabel = (key: string, bands: FraudBand[] = []) => bands.find(b => b.key === key)?.label ?? FALLBACK[key] ?? key

/** Ordinal score-band badge: colour is always paired with the band's text label. */
export function FraudBandBadge({ band, bands }: { band: string; bands?: FraudBand[] }) {
  const known = band in FALLBACK
  return <span className={`band-badge band-${known ? band : 'unknown'}`}><i/>{bandLabel(band, bands)}</span>
}

const pct = (v: number) => `${Math.min(Math.max(v, 0), 1) * 100}%`

/** 0–1 model-score scale with the four bands, the decision threshold and an optional score marker. */
export function FraudBandScale({ bands, threshold, score, active }: { bands: FraudBand[]; threshold: number; score?: number; active?: string }) {
  return <div className="score-scale fraud-scale" aria-hidden="true">
    <div className="scale-track">
      {bands.map(b => <span key={b.key} className={`scale-zone fzone-${b.key}${active && active !== b.key ? ' fzone-dim' : ''}`}
        style={{ left: pct(b.lower_bound), width: `calc(${pct(b.upper_bound - b.lower_bound)} - 2px)` }}/>)}
      <span className="scale-threshold" style={{ left: pct(threshold) }}><em>Threshold {threshold.toFixed(2)}</em></span>
      {score !== undefined && <span className="scale-marker" style={{ left: pct(score) }}/>}
    </div>
    <div className="scale-axis"><span>0.00</span><span>0.25</span><span>0.50</span><span>0.75</span><span>1.00</span></div>
  </div>
}

/** The four established bands with their exact rules; the assessed band (if any) is highlighted. */
export function FraudBandList({ bands, active }: { bands: FraudBand[]; active?: string }) {
  return <ul className="fraud-band-list">
    {bands.map(b => <li key={b.key} className={active === b.key ? 'is-active' : undefined} aria-current={active === b.key ? 'true' : undefined}>
      <FraudBandBadge band={b.key} bands={bands}/><code>{b.rule}</code>{active === b.key && <span className="band-here">This transaction</span>}
    </li>)}
  </ul>
}
