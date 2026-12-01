import type { CreditScore, RiskTier } from '../../types'
import type { ApiError } from '../../api/client'
import { formatPercent, formatScore } from '../../lib/format'
import StatusBadge from '../StatusBadge'
import { ScoreScale, tierTone } from './RiskTierLegend'

type Props = { result: CreditScore | null; error: ApiError | null; submitting: boolean; tiers: RiskTier[] }

function errorCopy(error: ApiError) {
  if (error.code === 'VALIDATION_ERROR') return { title: 'The scoring API rejected the applicant', hint: 'Correct the inputs and assess again.' }
  if (error.code === 'MODEL_NOT_READY') return { title: 'Credit model not ready', hint: 'The model artifact or metadata is unavailable to the API. No score was produced.' }
  return { title: 'Assessment failed', hint: 'No score was produced. Check that the Flask API is running.' }
}

/** Displays exactly what the scoring API returned; tier and class are never recomputed client-side. */
export default function CreditScoreResult({ result, error, submitting, tiers }: Props) {
  if (submitting) return <section className="panel score-panel score-pending" aria-live="polite"><span className="panel-kicker">ASSESSMENT</span><div className="score-spinner"/><b>Scoring applicant…</b><p>Running the saved credit pipeline.</p></section>
  if (error) {
    const copy = errorCopy(error)
    return <section className="panel score-panel score-error" role="alert"><span className="panel-kicker">ASSESSMENT</span><span className="score-error-icon">!</span><b>{copy.title}</b><p>{error.message}</p><small>{copy.hint}</small></section>
  }
  if (!result) return <section className="panel score-panel score-idle"><span className="panel-kicker">ASSESSMENT</span><span className="score-idle-icon">◎</span><b>No assessment yet</b><p>Complete the applicant profile and select <i>Assess applicant</i> to get the model’s default-probability estimate.</p></section>

  const likelyDefault = result.predicted_class === 1
  return <section className="panel score-panel" aria-live="polite" aria-labelledby="score-title">
    <div className="panel-heading"><div><span className="panel-kicker">ASSESSMENT RESULT</span><h3 id="score-title">Estimated probability of default</h3></div><StatusBadge tone={tierTone(tiers, result.risk_category)}>{result.risk_category}</StatusBadge></div>
    <div className="score-hero"><strong data-testid="risk-score">{formatPercent(result.risk_score)}</strong><span>raw score {formatScore(result.risk_score)}</span></div>
    {tiers.length > 0 && <ScoreScale tiers={tiers} threshold={result.decision_threshold} score={result.risk_score}/>}
    <div className={`decision-line ${likelyDefault ? 'decision-high' : 'decision-low'}`}>
      <span>{likelyDefault ? '▲' : '▼'}</span>
      <p><b>{likelyDefault ? 'At or above' : 'Below'} the {result.decision_threshold.toFixed(2)} decision threshold</b>{likelyDefault ? 'Model class 1: likely default.' : 'Model class 0: default not predicted.'}</p>
    </div>
    <dl className="score-meta">
      <div><dt>Model</dt><dd>{result.model_name}{result.model_version ? ` · v${result.model_version}` : ''}</dd></div>
      <div><dt>Interpretation</dt><dd>{result.score_interpretation}</dd></div>
    </dl>
    <p className="score-caveat">Model estimate for analytical review. It is not a credit decision and does not include affordability or policy checks.</p>
  </section>
}
