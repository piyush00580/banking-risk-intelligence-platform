import type { ReactNode } from 'react'
import type { CreditHeldoutSnapshot, CreditModelInfo, FraudHeldoutSnapshot, RiskTier } from '../../types'
import type { Load } from '../../lib/useLoad'
import { creditTierRules, type RuleCheck } from '../../lib/integrated'
import { formatInteger, formatPercent } from '../../lib/format'
import StatusBadge from '../StatusBadge'
import DataState from '../credit/DataState'
import SourceTag from '../credit/SourceTag'
import { tierTone } from '../credit/RiskTierLegend'
import { FraudBandBadge } from '../fraud/FraudBands'

const CREDIT_SNAPSHOT_HINT = 'Generate it with: cd dashboard; python scripts/build_credit_snapshot.py'
const FRAUD_SNAPSHOT_HINT = 'Generate it with: cd dashboard; python scripts/build_fraud_snapshot.py'

type Kpi = { label: string; value: string; note?: string }
function KpiGroup({ items, source, label }: { items: Kpi[]; source: string; label: string }) {
  return <div className="domain-kpi-group" role="group" aria-label={label}>
    <dl className="domain-kpis">{items.map(k => <div key={k.label}><dt>{k.label}</dt><dd>{k.value}</dd>{k.note && <small>{k.note}</small>}</div>)}</dl>
    <p className="domain-source"><span>Source</span>{source}</p>
  </div>
}

function RuleCheckLine({ check }: { check: RuleCheck }) {
  const tone = check.status === 'verified' ? 'good' : check.status === 'mismatch' ? 'bad' : 'muted'
  const text = check.status === 'verified' ? 'Rules verified' : check.status === 'mismatch' ? 'Rules mismatch' : 'Not cross-checked'
  return <p className={`rule-check rule-${check.status}`} role={check.status === 'mismatch' ? 'alert' : undefined}><StatusBadge tone={tone}>{text}</StatusBadge><span>{check.detail}</span></p>
}

function DomainShell({ domain, kicker, title, objective, children, action }: { domain: 'credit' | 'fraud'; kicker: string; title: string; objective: string; children: ReactNode; action: ReactNode }) {
  return <section className={`panel domain-panel domain-${domain}`} aria-labelledby={`domain-${domain}-title`}>
    <div className="panel-heading"><div><span className="panel-kicker">{kicker}</span><h3 id={`domain-${domain}-title`}>{title}</h3></div>{action}</div>
    <p className="panel-description">{objective}</p>
    {children}
  </section>
}

/* ---------- A. Executive overview ---------- */

export function CreditDomainPanel({ snapshot, model, check, onOpen }: { snapshot: Load<CreditHeldoutSnapshot>; model: Load<CreditModelInfo>; check: RuleCheck | null; onOpen: () => void }) {
  const metrics = model.status === 'ready' ? model.data.held_out_evaluation.metrics_at_selected_threshold : null
  return <DomainShell domain="credit" kicker="RISK DOMAIN 1 · CREDIT DEFAULT" title="Credit risk" objective="Estimates the probability that a loan application defaults. Unit of analysis: one loan application."
    action={<button type="button" className="ghost-button" onClick={onOpen}>Open Credit Intelligence →</button>}>
    {snapshot.status === 'loading' && <DataState loading compact title="Loading credit held-out snapshot"/>}
    {snapshot.status === 'error' && <DataState compact title="Credit held-out snapshot unavailable" message={`${snapshot.error.message}. Credit KPIs are not shown; nothing is estimated in their place.`} hint={CREDIT_SNAPSHOT_HINT}/>}
    {snapshot.status === 'ready' && <>
      <KpiGroup label="Credit held-out population" source={`credit_heldout.json · held-out test split (${formatInteger(snapshot.data.applications)} of ${formatInteger(snapshot.data.export_rows)} Phase 9.1 export rows)`} items={[
        { label: 'Held-out applications', value: formatInteger(snapshot.data.applications) },
        { label: 'Observed default rate', value: formatPercent(snapshot.data.observed_default_rate), note: `${formatInteger(snapshot.data.observed_defaults)} defaults` },
        { label: 'Mean predicted default risk', value: formatPercent(snapshot.data.mean_predicted_default_probability), note: 'mean model probability' },
        { label: 'Decision threshold', value: snapshot.data.model.decision_threshold.toFixed(2) },
      ]}/>
      <ul className="domain-categories" aria-label="Credit risk tiers">
        {creditTierRules(snapshot.data).map(t => <li key={t.name}><StatusBadge tone={tierTone(asTiers(snapshot.data), t.name)}>{t.name}</StatusBadge><code>{t.rule}</code></li>)}
      </ul>
    </>}
    {model.status === 'loading' && <DataState loading compact title="Loading credit model metadata"/>}
    {model.status === 'error' && <DataState compact title="Credit model metrics unavailable" message={`${model.error.message}. Precision, recall, F1, ROC-AUC and PR-AUC come from the model metadata API and are hidden until it responds.`} hint="Start the API: python -m src.api.app"/>}
    {model.status === 'ready' && (metrics ? <KpiGroup label="Credit classification metrics" source={`models/credit_risk_metadata.json via GET /api/credit-risk/model · ${formatInteger(model.data.held_out_evaluation.test_records)} held-out applications · threshold ${model.data.decision_threshold.toFixed(2)}`} items={[
      { label: 'Precision', value: formatPercent(metrics.precision) }, { label: 'Recall', value: formatPercent(metrics.recall) },
      { label: 'F1-score', value: formatPercent(metrics.f1_score) }, { label: 'ROC-AUC', value: formatPercent(metrics.roc_auc) }, { label: 'PR-AUC', value: formatPercent(metrics.pr_auc) },
    ]}/> : <p className="panel-description">The model metadata records no metrics for the selected threshold.</p>)}
    {check && <RuleCheckLine check={check}/>}
  </DomainShell>
}

export function FraudDomainPanel({ snapshot, check, onOpen }: { snapshot: Load<FraudHeldoutSnapshot>; check: RuleCheck | null; onOpen: () => void }) {
  return <DomainShell domain="fraud" kicker="RISK DOMAIN 2 · TRANSACTION FRAUD" title="Fraud risk" objective="Scores how strongly a card transaction resembles learned fraud patterns. Unit of analysis: one card transaction."
    action={<button type="button" className="ghost-button" onClick={onOpen}>Open Fraud Intelligence →</button>}>
    {snapshot.status === 'loading' && <DataState loading compact title="Loading fraud held-out snapshot"/>}
    {snapshot.status === 'error' && <DataState compact title="Fraud held-out snapshot unavailable" message={`${snapshot.error.message}. Fraud KPIs are not shown; nothing is estimated in their place.`} hint={FRAUD_SNAPSHOT_HINT}/>}
    {snapshot.status === 'ready' && (() => {
      const s = snapshot.data
      return <>
        <KpiGroup label="Fraud held-out population" source={`fraud_heldout.json · held-out test split of the ULB/Worldline benchmark (${formatInteger(s.transactions)} transactions)`} items={[
          { label: 'Held-out transactions', value: formatInteger(s.transactions) },
          { label: 'Fraud prevalence', value: formatPercent(s.metrics.fraud_prevalence, 3), note: `${formatInteger(s.fraud_transactions)} fraud` },
          { label: 'Decision threshold', value: s.model.decision_threshold.toFixed(2) },
        ]}/>
        <KpiGroup label="Fraud detection metrics" source={`fraud_heldout.json · recomputed from the Phase 9.1 export and checked against its KPIs · threshold ${s.model.decision_threshold.toFixed(2)}`} items={[
          { label: 'Precision', value: formatPercent(s.metrics.precision) }, { label: 'Recall', value: formatPercent(s.metrics.recall) },
          { label: 'F1-score', value: formatPercent(s.metrics.f1_score) }, { label: 'PR-AUC', value: formatPercent(s.metrics.pr_auc) }, { label: 'ROC-AUC', value: formatPercent(s.metrics.roc_auc) },
        ]}/>
        <ul className="domain-categories" aria-label="Fraud risk bands">
          {s.risk_bands.map(b => <li key={b.key}><FraudBandBadge band={b.key} bands={s.risk_bands}/><code>{b.rule}</code></li>)}
        </ul>
      </>
    })()}
    {check && <RuleCheckLine check={check}/>}
  </DomainShell>
}

const asTiers = (s: CreditHeldoutSnapshot): RiskTier[] => s.tier_distribution.map(t => ({ name: t.tier, lower_bound: t.lower_bound, upper_bound: t.upper_bound, rule: '' }))

/* ---------- D. Risk distribution (two independent charts) ---------- */

type DistRow = { key: string; badge: ReactNode; rule: string; count: number; share: number; outcome: string; context: string }
function Distribution({ id, rows, unit }: { id: string; rows: DistRow[]; unit: string }) {
  return <div className="dist-chart" role="group" aria-labelledby={id}>
    {rows.map(r => <div className="dist-row" key={r.key} title={r.context} aria-label={r.context} tabIndex={0}>
      <span className="dist-badge">{r.badge}<code>{r.rule}</code></span>
      <div className="share-cell"><div className="share-track"><div className="share-bar" style={{ width: `${Math.max(r.share * 100, 0.6)}%` }}/></div>
        <span>{formatInteger(r.count)} {unit} · {formatPercent(r.share, r.share < 0.01 ? 3 : 1)}</span></div>
      <span className="dist-outcome">{r.outcome}</span>
    </div>)}
  </div>
}

export function CreditDistribution({ snapshot }: { snapshot: Load<CreditHeldoutSnapshot> }) {
  if (snapshot.status !== 'ready') return snapshot.status === 'loading' ? <DataState loading title="Loading credit tier distribution"/>
    : <DataState title="Credit tier distribution unavailable" message={snapshot.error.message} hint={CREDIT_SNAPSHOT_HINT}/>
  const s = snapshot.data
  const rules = creditTierRules(s)
  return <section className="panel domain-credit-edge" aria-labelledby="int-credit-dist">
    <div className="panel-heading"><div><span className="panel-kicker">CREDIT · HELD-OUT TEST · {formatInteger(s.applications)} APPLICATIONS</span><h3 id="int-credit-dist">Credit risk tiers</h3></div></div>
    <p className="panel-description">Share of held-out loan applications in each tier, with the observed default rate inside the tier.</p>
    <Distribution id="int-credit-dist" unit="applications" rows={s.tier_distribution.map((t, i) => {
      const share = s.applications ? t.applications / s.applications : 0
      return { key: t.tier, badge: <StatusBadge tone={tierTone(asTiers(s), t.tier)}>{t.tier}</StatusBadge>, rule: rules[i].rule, count: t.applications, share,
        outcome: `${formatPercent(t.observed_default_rate, 1)} defaulted`,
        context: `${t.tier} (${rules[i].rule}): ${formatInteger(t.applications)} of ${formatInteger(s.applications)} held-out applications (${formatPercent(share, 1)}); ${formatInteger(t.observed_defaults)} observed defaults.` }
    })}/>
    <div className="chart-footnote">Tiers group the model’s default probability; they are not outcomes. “Defaulted” is the observed loan status. Source: credit_heldout.json (Phase 9.1 credit export, held-out rows only).</div>
  </section>
}

export function FraudDistribution({ snapshot }: { snapshot: Load<FraudHeldoutSnapshot> }) {
  if (snapshot.status !== 'ready') return snapshot.status === 'loading' ? <DataState loading title="Loading fraud band distribution"/>
    : <DataState title="Fraud band distribution unavailable" message={snapshot.error.message} hint={FRAUD_SNAPSHOT_HINT}/>
  const s = snapshot.data
  return <section className="panel domain-fraud-edge" aria-labelledby="int-fraud-dist">
    <div className="panel-heading"><div><span className="panel-kicker">FRAUD · HELD-OUT TEST · {formatInteger(s.transactions)} TRANSACTIONS</span><h3 id="int-fraud-dist">Fraud risk bands</h3></div></div>
    <p className="panel-description">Share of held-out card transactions in each band, with the observed fraud count inside the band.</p>
    <Distribution id="int-fraud-dist" unit="transactions" rows={s.risk_bands.map(b => ({
      key: b.key, badge: <FraudBandBadge band={b.key} bands={s.risk_bands}/>, rule: b.rule, count: b.transactions, share: b.share_of_transactions,
      outcome: `${formatInteger(b.observed_fraud)} fraud`,
      context: `${b.label} (${b.rule}): ${formatInteger(b.transactions)} of ${formatInteger(s.transactions)} held-out transactions (${formatPercent(b.share_of_transactions, 3)}); ${formatInteger(b.observed_fraud)} carry an observed fraud label.`,
    }))}/>
    <div className="chart-footnote">Bands group the model’s fraud score; they are not confirmed fraud. Fraud scores are not calibrated financial-loss probabilities. Source: fraud_heldout.json (Phase 9.1 fraud export, held-out test split).</div>
  </section>
}

/* ---------- E. Model performance (separate panels, separate populations) ---------- */

function Confusion({ cm, labels }: { cm: { TP: number; FP: number; FN: number; TN: number }; labels: [string, string, string, string] }) {
  return <div className="confusion-grid">
    <div className="confusion-cell tp"><small>TRUE POSITIVE</small><strong>{formatInteger(cm.TP)}</strong><span>{labels[0]}</span></div>
    <div className="confusion-cell fp"><small>FALSE POSITIVE</small><strong>{formatInteger(cm.FP)}</strong><span>{labels[1]}</span></div>
    <div className="confusion-cell fn"><small>FALSE NEGATIVE</small><strong>{formatInteger(cm.FN)}</strong><span>{labels[2]}</span></div>
    <div className="confusion-cell tn"><small>TRUE NEGATIVE</small><strong>{formatInteger(cm.TN)}</strong><span>{labels[3]}</span></div>
  </div>
}

export function CreditPerformance({ snapshot, model }: { snapshot: Load<CreditHeldoutSnapshot>; model: Load<CreditModelInfo> }) {
  if (snapshot.status !== 'ready') return snapshot.status === 'loading' ? <DataState loading title="Loading credit performance"/>
    : <DataState title="Credit performance unavailable" message={snapshot.error.message} hint={CREDIT_SNAPSHOT_HINT}/>
  const s = snapshot.data
  return <section className="panel domain-credit-edge" aria-labelledby="int-credit-perf">
    <div className="panel-heading"><div><span className="panel-kicker">CREDIT DEFAULT CLASSIFICATION · HELD-OUT TEST</span><h3 id="int-credit-perf">Credit model at threshold {s.model.decision_threshold.toFixed(2)}</h3></div><SourceTag kind="heldout">HELD-OUT TEST</SourceTag></div>
    <p className="panel-description">{formatInteger(s.applications)} held-out loan applications; positive class = loan default.</p>
    <Confusion cm={s.confusion_matrix} labels={['Default flagged', 'Repaid loan flagged', 'Default missed', 'Repaid loan cleared']}/>
    {model.status === 'ready' && model.data.threshold_selection && <p className="chart-footnote">Threshold selection: {model.data.threshold_selection}.</p>}
    <div className="chart-footnote">Confusion counts: credit_heldout.json (verified against the model metadata when the snapshot was built).</div>
  </section>
}

export function FraudPerformance({ snapshot }: { snapshot: Load<FraudHeldoutSnapshot> }) {
  if (snapshot.status !== 'ready') return snapshot.status === 'loading' ? <DataState loading title="Loading fraud performance"/>
    : <DataState title="Fraud performance unavailable" message={snapshot.error.message} hint={FRAUD_SNAPSHOT_HINT}/>
  const s = snapshot.data
  return <section className="panel domain-fraud-edge" aria-labelledby="int-fraud-perf">
    <div className="panel-heading"><div><span className="panel-kicker">FRAUD DETECTION · HELD-OUT TEST</span><h3 id="int-fraud-perf">Fraud model at threshold {s.model.decision_threshold.toFixed(2)}</h3></div><SourceTag kind="heldout">HELD-OUT TEST</SourceTag></div>
    <p className="panel-description">{formatInteger(s.transactions)} held-out card transactions; positive class = fraud.</p>
    <Confusion cm={s.confusion_matrix} labels={['Fraud flagged', 'Legitimate flagged', 'Fraud missed', 'Legitimate cleared']}/>
    <p className="chart-footnote">Threshold selection: {s.model.threshold_selection}</p>
    <div className="chart-footnote">Confusion counts: fraud_heldout.json (recomputed from the Phase 9.1 export and checked against its KPIs).</div>
  </section>
}
