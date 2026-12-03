import type { FraudBand, FraudScore } from '../../types'
import type { ApiError } from '../../api/client'
import { formatScore } from '../../lib/format'
import { FraudBandBadge, FraudBandList, FraudBandScale, bandLabel } from './FraudBands'

type Props = { result: FraudScore | null; error: ApiError | null; submitting: boolean; bands: FraudBand[] }

function errorCopy(error: ApiError) {
  if (error.code === 'VALIDATION_ERROR') return { title: 'The scoring API rejected the transaction', hint: 'Correct the inputs and assess again.' }
  if (error.code === 'MODEL_NOT_READY') return { title: 'Fraud model not ready', hint: 'The packaged fraud artifact is unavailable to the API. No score was produced.' }
  return { title: 'Assessment failed', hint: 'No score was produced. Check that the Flask API is running.' }
}

const BAND_MEANING: Record<string, string> = {
  low: 'The score is in the lowest band: the model sees little resemblance to the fraud patterns it learned.',
  moderate: 'The score is elevated but below the decision threshold, so the model does not classify it as fraud.',
  high: 'The score is at or above the decision threshold, so the model classifies it as likely fraud.',
  very_high: 'The score is in the highest band and above the decision threshold; the model classifies it as likely fraud.',
}

/** Shows exactly what POST /api/fraud-risk/score returned; nothing is recomputed in the browser. */
export default function FraudScoreResult({ result, error, submitting, bands }: Props) {
  if (submitting) return <section className="panel score-panel score-pending" aria-live="polite"><span className="panel-kicker">ASSESSMENT</span><div className="score-spinner"/><b>Scoring transaction…</b><p>Running the packaged fraud pipeline.</p></section>
  if (error) {
    const copy = errorCopy(error)
    return <section className="panel score-panel score-error" role="alert"><span className="panel-kicker">ASSESSMENT</span><span className="score-error-icon">!</span><b>{copy.title}</b><p>{error.message}</p><small>{copy.hint}</small></section>
  }
  if (!result) return <section className="panel score-panel score-idle"><span className="panel-kicker">ASSESSMENT</span><span className="score-idle-icon">◎</span><b>No assessment yet</b><p>Enter all 30 transaction features and select <i>Assess transaction</i> to get the model’s fraud risk score.</p></section>

  const flagged = result.predicted_class === 1
  return <section className="panel score-panel" aria-live="polite" aria-labelledby="fraud-score-title">
    <div className="panel-heading"><div><span className="panel-kicker">ASSESSMENT RESULT · LIVE MODEL API</span><h3 id="fraud-score-title">Fraud risk score</h3></div><FraudBandBadge band={result.risk_category} bands={bands}/></div>
    <div className="score-hero"><strong data-testid="fraud-score">{result.risk_score > 0 && result.risk_score < 0.0001 ? result.risk_score.toExponential(2) : formatScore(result.risk_score)}</strong><span>model score on a 0–1 scale</span></div>
    {bands.length > 0 && <FraudBandScale bands={bands} threshold={result.decision_threshold} score={result.risk_score} active={result.risk_category}/>}
    <div className={`decision-line ${flagged ? 'decision-high' : 'decision-low'}`}>
      <span>{flagged ? '▲' : '▼'}</span>
      <p><b>{flagged ? 'At or above' : 'Below'} the {result.decision_threshold.toFixed(2)} decision threshold</b>{flagged ? 'Predicted class 1: flagged as likely fraud for review.' : 'Predicted class 0: not flagged.'}</p>
    </div>
    <p className="score-explain">{BAND_MEANING[result.risk_category] ?? `Risk category reported by the API: ${bandLabel(result.risk_category, bands)}.`}</p>
    {bands.length > 0 && <FraudBandList bands={bands} active={result.risk_category}/>}
    <dl className="score-meta">
      <div><dt>Model</dt><dd>{result.model_name}{result.model_version ? ` · v${result.model_version}` : ''}</dd></div>
      <div><dt>API description</dt><dd>{result.score_interpretation}</dd></div>
    </dl>
    <p className="score-caveat">A model score is not proof of fraud and not a calibrated estimate of financial loss. Treat a flag as a prompt for review; this assessment is not stored and is not live monitoring.</p>
  </section>
}
