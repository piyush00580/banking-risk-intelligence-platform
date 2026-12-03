import { useState } from 'react'
import { ApiError, getFraudHeldoutSnapshot, getFraudModel, scoreFraud } from '../api/client'
import type { FraudHeldoutSnapshot, FraudScore, FraudTransaction } from '../types'
import { formatInteger } from '../lib/format'
import { asApiError, useLoad } from '../lib/useLoad'
import DataState from '../components/credit/DataState'
import SourceTag from '../components/credit/SourceTag'
import { ClassBalancePanel, ConfusionPanel, CurvePanels, FraudKpis, ScoreDistributionPanel } from '../components/fraud/FraudPerformance'
import { AmountPanel, ExplainabilityPanel, RiskBandPanel } from '../components/fraud/FraudAnalytics'
import TransactionForm from '../components/fraud/TransactionForm'
import FraudScoreResult from '../components/fraud/FraudScoreResult'

const SNAPSHOT_COMMAND = 'cd dashboard; python scripts/build_fraud_snapshot.py'

function SectionTitle({ title, text, tag }: { title: string; text: string; tag: 'heldout' | 'live' }) {
  return <div className="section-title-row"><div><h2>{title}</h2><p>{text}</p></div>
    <SourceTag kind={tag}>{tag === 'heldout' ? 'HELD-OUT TEST · STATIC SNAPSHOT' : 'LIVE MODEL API'}</SourceTag></div>
}

function SnapshotSections({ snapshot }: { snapshot: FraudHeldoutSnapshot }) {
  return <>
    <SectionTitle title="Fraud overview" text="Benchmark performance of the packaged fraud model on transactions it never saw during training or threshold selection." tag="heldout"/>
    <FraudKpis snapshot={snapshot}/>

    <SectionTitle title="Model performance" text="Evaluation of historical held-out transactions against their observed labels — not live scoring." tag="heldout"/>
    <div className="dashboard-grid"><ConfusionPanel snapshot={snapshot}/><ClassBalancePanel snapshot={snapshot}/></div>
    <CurvePanels snapshot={snapshot}/>
    <div className="band-row"><ScoreDistributionPanel snapshot={snapshot}/></div>

    <SectionTitle title="Risk category distribution" text="The four established score bands applied to the held-out transactions." tag="heldout"/>
    <RiskBandPanel snapshot={snapshot}/>

    <SectionTitle title="Transaction amount analytics" text="How amounts differ between observed fraud and legitimate transactions." tag="heldout"/>
    <AmountPanel snapshot={snapshot}/>

    <SectionTitle title="Model explainability" text="Which inputs drive the model’s output, measured with SHAP on the packaged model." tag="heldout"/>
    {snapshot.explainability ? <ExplainabilityPanel explain={snapshot.explainability}/> :
      <DataState title="Explainability not included in this snapshot" message="The snapshot was built without SHAP values, so no feature contributions are shown." hint={`Rebuild with the packaged model available: ${SNAPSHOT_COMMAND}`}/>}
  </>
}

export default function FraudIntelligence() {
  const [model, reloadModel] = useLoad(getFraudModel)
  const [snapshot, reloadSnapshot] = useLoad(getFraudHeldoutSnapshot)
  const [result, setResult] = useState<FraudScore | null>(null)
  const [scoreError, setScoreError] = useState<ApiError | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const assess = async (transaction: FraudTransaction) => {
    setSubmitting(true); setScoreError(null)
    try { setResult(await scoreFraud(transaction)) } catch (e) { setResult(null); setScoreError(asApiError(e)) } finally { setSubmitting(false) }
  }

  const modelInfo = model.status === 'ready' ? model.data : null
  const snap = snapshot.status === 'ready' ? snapshot.data : null
  const threshold = modelInfo?.decision_threshold ?? snap?.model.decision_threshold

  return <div className="content fraud-workspace">
    <div className="page-heading">
      <div><div className="eyebrow"><span/> TRANSACTION FRAUD</div><h1>Fraud Intelligence</h1><p>Held-out benchmark performance, score bands, amount patterns and explainability for the packaged fraud model — plus single-transaction scoring.</p></div>
      <span className="date-button model-chip"><span>⌁</span>{modelInfo ? `${modelInfo.model_name} · v${modelInfo.model_version} · threshold ${modelInfo.decision_threshold.toFixed(2)}`
        : snap ? `${snap.model.name} · v${snap.model.version} · threshold ${snap.model.decision_threshold.toFixed(2)}` : 'Model details loading…'}</span>
    </div>

    <section className="source-strip" aria-label="Data sources on this page">
      <article><SourceTag kind="heldout">HELD-OUT TEST</SourceTag><b>{snap ? `${formatInteger(snap.transactions)} benchmark transactions` : 'Held-out benchmark'}</b><p>Static aggregate of the Phase 9.1 <code>fraud_test_scored.csv</code> export: the 20% test split of the ULB/Worldline benchmark, with observed labels.</p></article>
      <article><SourceTag kind="live">LIVE MODEL API</SourceTag><b>Single-transaction scoring</b><p>One transaction at a time through <code>POST /api/fraud-risk/score</code>. Returns a model score; there is no observed outcome for these inputs.</p></article>
      <article className="source-absent"><span className="source-tag source-none"><i/>NOT AVAILABLE</span><b>Live fraud monitoring</b><p>No production transaction feed exists. The PostgreSQL <code>transactions</code> and <code>fraud_alerts</code> tables lack the model’s V1–V28 inputs, so nothing here is real-time.</p></article>
    </section>

    {snapshot.status === 'loading' && <DataState loading title="Loading held-out fraud snapshot"/>}
    {snapshot.status === 'error' && <div className="band-row"><DataState title="Held-out fraud snapshot unavailable"
      message={`${snapshot.error.message}. Benchmark KPIs, charts and explainability are hidden; no values are estimated in their place.`}
      hint={`Generate it from the Phase 9.1 export: ${SNAPSHOT_COMMAND}`} onRetry={reloadSnapshot}/></div>}
    {snap && <SnapshotSections snapshot={snap}/>}

    <SectionTitle title="Individual transaction assessment" text="Score one transaction with the packaged model. This is not part of the held-out evaluation above." tag="live"/>
    {model.status === 'error' ? <DataState title="Fraud scoring unavailable" message={model.error.message} hint="Scoring is disabled until the API can read models/fraud_detection_metadata.json. Start the API with: python -m src.api.app" onRetry={reloadModel}/> :
      <div className="assessment-grid">
        <section className="panel form-panel" aria-labelledby="tx-form-title">
          <div className="panel-heading"><div><span className="panel-kicker">TRANSACTION</span><h3 id="tx-form-title">Transaction features</h3></div></div>
          <p className="panel-description">All 30 raw inputs in the model’s order. Feature engineering (log amount, scaled time, interactions) happens inside the API.</p>
          {modelInfo ? <TransactionForm reference={snap?.feature_reference ?? null} submitting={submitting} onSubmit={assess} onReset={() => { setResult(null); setScoreError(null) }}/> : <DataState loading compact title="Loading model schema"/>}
        </section>
        <div className="assessment-side">
          <FraudScoreResult result={result} error={scoreError} submitting={submitting} bands={modelInfo?.risk_bands ?? []}/>
          {modelInfo && !result && <section className="panel" aria-labelledby="fraud-bands-title">
            <div className="panel-heading"><div><span className="panel-kicker">MODEL RULES</span><h3 id="fraud-bands-title">Risk bands &amp; decision threshold</h3></div></div>
            <p className="panel-description">Scores at or above {threshold?.toFixed(2)} are classified as fraud. {modelInfo.risk_band_note ?? ''}</p>
            <ul className="fraud-band-list">{modelInfo.risk_bands.map(b => <li key={b.key}><span className={`band-badge band-${b.key}`}><i/>{b.label}</span><code>{b.rule}</code></li>)}</ul>
          </section>}
        </div>
      </div>}

    <div className="data-notice"><span>ⓘ</span><p><b>Three separate things on this page.</b> (1) Held-out evaluation: historical benchmark transactions with known labels, summarised in a static snapshot. (2) Individual scoring: the live API scores what you enter; no outcome is known and nothing is stored. (3) Live operational monitoring is <b>not</b> implemented. Fraud data is never combined with credit data; the benchmark has no customer identifiers. <code>Time</code> is elapsed seconds, not a timestamp.</p><span className="notice-date">Aggregates only</span></div>
  </div>
}
