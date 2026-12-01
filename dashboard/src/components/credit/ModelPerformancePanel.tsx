import type { CreditModelInfo } from '../../types'
import { formatInteger, formatPercent } from '../../lib/format'

/** Held-out metrics exactly as recorded in models/credit_risk_metadata.json at the selected threshold. */
export default function ModelPerformancePanel({ model }: { model: CreditModelInfo }) {
  const evaluation = model.held_out_evaluation
  const metrics = evaluation.metrics_at_selected_threshold
  return <section className="panel" aria-labelledby="model-perf-title">
    <div className="panel-heading"><div><span className="panel-kicker">MODEL METADATA · HELD-OUT TEST</span><h3 id="model-perf-title">Classification performance at {model.decision_threshold.toFixed(2)}</h3></div></div>
    <p className="panel-description">{formatInteger(evaluation.test_records)} held-out applications from the original 80/20 stratified split. {model.threshold_selection ?? ''}</p>
    {metrics ? <>
      <div className="metric-strip">
        {([['Precision', metrics.precision], ['Recall', metrics.recall], ['F1 score', metrics.f1_score], ['ROC-AUC', metrics.roc_auc], ['PR-AUC', metrics.pr_auc]] as const)
          .map(([label, value]) => <div key={label}><small>{label}</small><b>{formatPercent(value)}</b></div>)}
      </div>
      <div className="confusion-grid credit-confusion">
        <div className="confusion-cell tp"><small>TRUE POSITIVE</small><strong>{formatInteger(metrics.confusion_matrix.TP)}</strong><span>Default flagged</span></div>
        <div className="confusion-cell fp"><small>FALSE POSITIVE</small><strong>{formatInteger(metrics.confusion_matrix.FP)}</strong><span>Repaid loan flagged</span></div>
        <div className="confusion-cell fn"><small>FALSE NEGATIVE</small><strong>{formatInteger(metrics.confusion_matrix.FN)}</strong><span>Default missed</span></div>
        <div className="confusion-cell tn"><small>TRUE NEGATIVE</small><strong>{formatInteger(metrics.confusion_matrix.TN)}</strong><span>Repaid loan cleared</span></div>
      </div>
    </> : <p className="panel-description">The model metadata has no metrics recorded for the selected threshold.</p>}
    <div className="chart-footnote">Source: model metadata recorded at training time. Default threshold {model.default_threshold ?? '—'}; selected threshold {model.decision_threshold.toFixed(2)} is unchanged.</div>
  </section>
}
