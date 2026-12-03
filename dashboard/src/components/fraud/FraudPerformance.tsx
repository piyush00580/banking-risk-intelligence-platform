import type { FraudHeldoutSnapshot } from '../../types'
import { formatInteger, formatPercent } from '../../lib/format'
import MetricCard from '../MetricCard'
import { CurveChart, PairedShareBars } from './FraudCharts'

type Props = { snapshot: FraudHeldoutSnapshot }

/** Held-out benchmark KPIs, all taken from the verified snapshot (never from live scoring). */
export function FraudKpis({ snapshot: s }: Props) {
  const cm = s.confusion_matrix
  return <div className="metrics-grid fraud-kpis" aria-label="Held-out test KPIs">
    <MetricCard label="Held-out test transactions" value={formatInteger(s.transactions)} detail="Phase 9.1 export · 20% stratified test split" icon="▦"/>
    <MetricCard label="Fraud prevalence (test set)" value={formatPercent(s.metrics.fraud_prevalence, 3)} detail={`${formatInteger(s.fraud_transactions)} fraud of ${formatInteger(s.transactions)} transactions`} icon="◔" accent="copper"/>
    <MetricCard label="Precision" value={formatPercent(s.metrics.precision)} detail={`${formatInteger(cm.TP)} of ${formatInteger(cm.TP + cm.FP)} flagged were fraud`} icon="◎" accent="green"/>
    <MetricCard label="Recall" value={formatPercent(s.metrics.recall)} detail={`${formatInteger(cm.TP)} of ${formatInteger(cm.TP + cm.FN)} frauds detected`} icon="⌁" accent="green"/>
    <MetricCard label="F1-score" value={formatPercent(s.metrics.f1_score)} detail="Harmonic mean of precision and recall" icon="◇" accent="blue"/>
    <MetricCard label="PR-AUC (average precision)" value={formatPercent(s.metrics.pr_auc)} detail="Threshold-free ranking quality on rare fraud" icon="◢" accent="blue"/>
    <MetricCard label="ROC-AUC" value={formatPercent(s.metrics.roc_auc)} detail="Threshold-free ranking quality" icon="◣" accent="blue"/>
    <MetricCard label="Decision threshold" value={s.model.decision_threshold.toFixed(2)} detail="Selected on validation data; unchanged" icon="┃" accent="copper"/>
  </div>
}

export function ConfusionPanel({ snapshot: s }: Props) {
  const cm = s.confusion_matrix
  const falseAlarmRate = s.legitimate_transactions ? cm.FP / s.legitimate_transactions : null
  return <section className="panel" aria-labelledby="fraud-cm-title">
    <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · THRESHOLD {s.model.decision_threshold.toFixed(2)}</span><h3 id="fraud-cm-title">Confusion matrix</h3></div></div>
    <p className="panel-description">Model class (score ≥ {s.model.decision_threshold.toFixed(2)}) against the benchmark’s observed label for {formatInteger(s.transactions)} transactions.</p>
    <div className="confusion-matrix-labeled">
      <span className="cm-corner"/><span className="cm-col">Predicted fraud</span><span className="cm-col">Predicted legitimate</span>
      <span className="cm-row">Observed fraud</span>
      <div className="confusion-cell tp"><small>TRUE POSITIVE</small><strong>{formatInteger(cm.TP)}</strong><span>Fraud flagged</span></div>
      <div className="confusion-cell fn"><small>FALSE NEGATIVE</small><strong>{formatInteger(cm.FN)}</strong><span>Fraud missed</span></div>
      <span className="cm-row">Observed legitimate</span>
      <div className="confusion-cell fp"><small>FALSE POSITIVE</small><strong>{formatInteger(cm.FP)}</strong><span>Legitimate flagged</span></div>
      <div className="confusion-cell tn"><small>TRUE NEGATIVE</small><strong>{formatInteger(cm.TN)}</strong><span>Legitimate cleared</span></div>
    </div>
    <dl className="fraud-rates">
      <div><dt>Flagged for review</dt><dd>{formatInteger(cm.TP + cm.FP)}</dd></div>
      <div><dt>False-alarm rate</dt><dd>{formatPercent(falseAlarmRate, 4)}</dd></div>
      <div><dt>Missed fraud</dt><dd>{formatInteger(cm.FN)} of {formatInteger(cm.TP + cm.FN)}</dd></div>
    </dl>
    <div className="chart-footnote">{s.model.threshold_selection} Precision, recall and F1 depend on this threshold; PR-AUC and ROC-AUC do not.</div>
  </section>
}

export function ClassBalancePanel({ snapshot: s }: Props) {
  const fraudShare = s.transactions ? s.fraud_transactions / s.transactions : 0
  const rows = [
    { key: 'legit', label: 'Legitimate', count: s.legitimate_transactions, share: 1 - fraudShare, cls: 'pbar-legit' },
    { key: 'fraud', label: 'Fraud', count: s.fraud_transactions, share: fraudShare, cls: 'pbar-fraud' },
  ]
  return <section className="panel" aria-labelledby="fraud-balance-title">
    <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · OBSERVED LABELS</span><h3 id="fraud-balance-title">Fraud vs legitimate transactions</h3></div></div>
    <p className="panel-description">Observed class labels in the held-out test split. The extreme imbalance is why accuracy is not reported.</p>
    <div className="class-strip" role="img" aria-label={`${formatInteger(s.legitimate_transactions)} legitimate and ${formatInteger(s.fraud_transactions)} fraud transactions (${formatPercent(fraudShare, 3)} fraud).`}>
      <span className="pbar-legit" style={{ flexGrow: 1 - fraudShare }}/><span className="pbar-fraud" style={{ flexGrow: 0, flexBasis: '6px' }}/>
    </div>
    <div className="class-rows">
      {rows.map(r => <div key={r.key}><i className={r.cls}/><b>{r.label}</b><span>{formatInteger(r.count)}</span><em>{formatPercent(r.share, r.key === 'fraud' ? 3 : 2)}</em></div>)}
    </div>
    <div className="dataset-lineage">
      <div><small>Raw benchmark rows</small><b>{formatInteger(s.dataset.raw_rows)}</b></div>
      <div><small>Duplicates removed</small><b>{formatInteger(s.dataset.duplicate_rows_removed)}</b></div>
      <div><small>Train / validation / test</small><b>{formatInteger(s.dataset.train_rows)} / {formatInteger(s.dataset.validation_rows)} / {formatInteger(s.dataset.test_rows)}</b></div>
    </div>
    <div className="chart-footnote">The fraud strip segment is drawn at a minimum visible width; at true scale it would be {formatPercent(fraudShare, 3)} of the bar. The test split was not used for fitting or threshold selection.</div>
  </section>
}

export function CurvePanels({ snapshot: s }: Props) {
  const op = s.curves.operating_point
  const pct = (v: number, d = 1) => `${(v * 100).toFixed(d)}%`
  return <div className="dashboard-grid">
    <section className="panel" aria-labelledby="roc-title">
      <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · RECOMPUTED FROM EXPORT</span><h3 id="roc-title">ROC curve · AUC {formatPercent(s.metrics.roc_auc)}</h3></div></div>
      <p className="panel-description">True-positive rate against false-positive rate across every possible threshold.</p>
      <CurveChart id="roc" xLabel="False-positive rate" yLabel="True-positive rate"
        points={s.curves.roc.map(p => ({ x: p.fpr, y: p.tpr }))}
        operating={{ x: op.fpr, y: op.tpr, label: `Threshold ${op.threshold.toFixed(2)}` }}
        baseline={{ kind: 'diagonal' }}
        zoomOptions={[{ label: 'Full range', xMax: 1 }, { label: 'FPR 0–1%', xMax: 0.01 }]}
        describe={p => `FPR ${pct(p.x, 3)} · TPR ${pct(p.y)}`}
        summary={`ROC curve with area ${formatPercent(s.metrics.roc_auc)}. At the ${op.threshold.toFixed(2)} threshold the false-positive rate is ${pct(op.fpr, 4)} and the true-positive rate ${pct(op.tpr)}.`}/>
      <div className="chart-footnote">Plotted path simplified to {s.curves.roc_plot_resolution} resolution on either axis; the AUC is computed on the full curve. Use the zoom to see the low false-positive region that matters operationally.</div>
    </section>
    <section className="panel" aria-labelledby="pr-title">
      <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · RECOMPUTED FROM EXPORT</span><h3 id="pr-title">Precision–recall · AP {formatPercent(s.metrics.pr_auc)}</h3></div></div>
      <p className="panel-description">Precision at each recall level; more informative than ROC when fraud is this rare.</p>
      <CurveChart id="pr" xLabel="Recall" yLabel="Precision"
        points={s.curves.precision_recall.map(p => ({ x: p.recall, y: p.precision }))}
        operating={{ x: op.recall, y: op.precision, label: `Threshold ${op.threshold.toFixed(2)}` }}
        baseline={{ kind: 'horizontal', y: s.metrics.fraud_prevalence, label: `Prevalence ${formatPercent(s.metrics.fraud_prevalence, 3)}` }}
        describe={p => `Recall ${pct(p.x)} · Precision ${pct(p.y)}`}
        summary={`Precision-recall curve with average precision ${formatPercent(s.metrics.pr_auc)}. At the ${op.threshold.toFixed(2)} threshold precision is ${pct(op.precision)} and recall ${pct(op.recall)}.`}/>
      <div className="chart-footnote">One point per recall step (each additional detected fraud) — exactly the points average precision sums over.</div>
    </section>
  </div>
}

const scoreLabel = (lo: number, hi: number | null) => `${lo.toFixed(lo < 0.01 && lo > 0 ? 3 : 2)}–${hi === null ? '' : hi.toFixed(hi < 0.01 ? 3 : 2)}`

export function ScoreDistributionPanel({ snapshot: s }: Props) {
  const threshold = s.model.decision_threshold
  return <section className="panel" aria-labelledby="score-dist-title">
    <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · MODEL SCORES</span><h3 id="score-dist-title">Risk score distribution by observed class</h3></div></div>
    <p className="panel-description">Share of each class falling in each score range. Ranges are finer near zero because most scores are extremely small.</p>
    <PairedShareBars caption="Score distribution of legitimate and fraud transactions" fraudTotal={s.fraud_transactions} legitimateTotal={s.legitimate_transactions}
      rows={s.score_distribution.map(b => ({
        key: String(b.lower_bound), label: scoreLabel(b.lower_bound, b.upper_bound), fraud: b.fraud, legitimate: b.legitimate,
        fraudShare: b.fraud_share_of_class, legitimateShare: b.legitimate_share_of_class,
        note: b.lower_bound === threshold ? `scores from ${threshold.toFixed(2)} upward are classified as fraud` : undefined,
      }))}/>
    <div className="chart-footnote">Ranges at or above {threshold.toFixed(2)} are classified as fraud. Each class is shown as a share of its own total so the {formatInteger(s.fraud_transactions)} fraud cases remain visible next to {formatInteger(s.legitimate_transactions)} legitimate ones. Scores are model outputs, not calibrated probabilities of loss.</div>
  </section>
}
