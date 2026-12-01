import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, getCreditHeldoutSnapshot, getCreditModel, getCreditPortfolio, scoreCredit } from '../api/client'
import type { CreditApplicant, CreditScore } from '../types'
import { categoryLabel, formatAmount, formatInteger, formatRatePoints } from '../lib/format'
import ApplicantForm from '../components/credit/ApplicantForm'
import CreditScoreResult from '../components/credit/CreditScoreResult'
import RiskTierLegend from '../components/credit/RiskTierLegend'
import AssessmentHistory, { type Assessment } from '../components/credit/AssessmentHistory'
import ModelPerformancePanel from '../components/credit/ModelPerformancePanel'
import HeldoutTierPanel, { ScoreBandChart } from '../components/credit/HeldoutTierPanel'
import { DefaultRateBars, PortfolioKpis, SegmentMatrix } from '../components/credit/PortfolioCharts'
import DataState from '../components/credit/DataState'
import SourceTag from '../components/credit/SourceTag'

type Load<T> = { status: 'loading' } | { status: 'ready'; data: T } | { status: 'error'; error: ApiError }
const asApiError = (e: unknown) => e instanceof ApiError ? e : new ApiError(e instanceof Error ? e.message : 'Unexpected error')
const SNAPSHOT_COMMAND = 'cd dashboard; python scripts/build_credit_snapshot.py'

function useLoad<T>(loader: () => Promise<T>) {
  const [state, setState] = useState<Load<T>>({ status: 'loading' })
  const reload = useCallback(() => {
    setState({ status: 'loading' })
    loader().then(data => setState({ status: 'ready', data })).catch(e => setState({ status: 'error', error: asApiError(e) }))
  }, [loader])
  useEffect(reload, [reload])
  return [state, reload] as const
}

export default function CreditIntelligence() {
  const [model, reloadModel] = useLoad(getCreditModel)
  const [snapshot] = useLoad(getCreditHeldoutSnapshot)
  const [portfolio, reloadPortfolio] = useLoad(getCreditPortfolio)
  const [result, setResult] = useState<CreditScore | null>(null)
  const [scoreError, setScoreError] = useState<ApiError | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [history, setHistory] = useState<Assessment[]>([])
  const counter = useRef(0)

  const assess = async (applicant: CreditApplicant) => {
    setSubmitting(true); setScoreError(null)
    try {
      const scored = await scoreCredit(applicant)
      setResult(scored)
      setHistory(items => [{ id: ++counter.current, at: new Date(), applicant, result: scored }, ...items].slice(0, 6))
    } catch (e) {
      setResult(null); setScoreError(asApiError(e))
    } finally { setSubmitting(false) }
  }

  const modelInfo = model.status === 'ready' ? model.data : null
  const tiers = modelInfo?.risk_tiers ?? []

  return <div className="content credit-workspace">
    <div className="page-heading">
      <div><div className="eyebrow"><span/> CREDIT RISK</div><h1>Credit Intelligence</h1><p>Score applicants with the production credit model, review its held-out performance and explore observed portfolio outcomes.</p></div>
      <span className="date-button model-chip">{modelInfo ? <><span>◈</span>{modelInfo.model_name} · v{modelInfo.model_version} · threshold {modelInfo.decision_threshold.toFixed(2)}</> : <><span>◈</span>Model metadata {model.status === 'loading' ? 'loading…' : 'unavailable'}</>}</span>
    </div>

    <section className="source-strip" aria-label="Data sources on this page">
      <article><SourceTag kind="live">LIVE MODEL API</SourceTag><b>Applicant scoring</b><p>One applicant at a time through <code>POST /api/credit-risk/score</code>. Returns model estimates, not observed outcomes.</p></article>
      <article><SourceTag kind="heldout">HELD-OUT TEST</SourceTag><b>{snapshot.status === 'ready' ? `${formatInteger(snapshot.data.applications)} applications` : 'Held-out benchmark'}</b><p>The original 20% test split of the {snapshot.status === 'ready' ? formatInteger(snapshot.data.export_rows) : 'cleaned'}-row Phase 9.1 export. Estimates are compared with observed outcomes here; in-sample training rows are excluded.</p></article>
      <article><SourceTag kind="postgres">POSTGRESQL</SourceTag><b>{portfolio.status === 'ready' ? `${formatInteger(portfolio.data.summary.total_loans)} loans` : 'Credit portfolio'}</b><p>Aggregated <code>vw_credit_*</code> views of the loans table. Observed outcomes only: no model scores and no customer records.</p></article>
    </section>

    <div className="section-title-row"><div><h2>Applicant risk assessment</h2><p>Enter an applicant’s details to get the model’s estimated probability of default and risk tier.</p></div><SourceTag kind="live">LIVE MODEL API</SourceTag></div>
    {model.status === 'error' ? <DataState title="Credit model metadata unavailable" message={model.error.message} hint="Scoring is disabled until the API can read models/credit_risk_metadata.json. Start the API with: python -m src.api.app" onRetry={reloadModel}/> :
      <div className="assessment-grid">
        <section className="panel form-panel" aria-labelledby="form-title">
          <div className="panel-heading"><div><span className="panel-kicker">APPLICANT</span><h3 id="form-title">Applicant profile</h3></div></div>
          <p className="panel-description">All 11 model inputs. Category options are the exact values the model was trained on.</p>
          {modelInfo ? <ApplicantForm options={modelInfo.input_schema.categorical_options} submitting={submitting} onSubmit={assess} onReset={() => { setResult(null); setScoreError(null) }}/> : <DataState loading compact title="Loading model schema"/>}
        </section>
        <div className="assessment-side">
          <CreditScoreResult result={result} error={scoreError} submitting={submitting} tiers={tiers}/>
          {modelInfo && <RiskTierLegend tiers={tiers} threshold={modelInfo.decision_threshold}/>}
          <AssessmentHistory items={history} tiers={tiers} onClear={() => setHistory([])}/>
        </div>
      </div>}

    <div className="section-title-row"><div><h2>Model performance</h2><p>How the model performed on applications it was not trained on.</p></div><SourceTag kind="heldout">HELD-OUT TEST</SourceTag></div>
    <div className="dashboard-grid">
      {modelInfo ? <ModelPerformancePanel model={modelInfo}/> : model.status === 'loading' ? <DataState loading title="Loading model metadata"/> : <DataState title="Model metadata unavailable" message={model.status === 'error' ? model.error.message : undefined}/>}
      {snapshot.status === 'ready' ? <HeldoutTierPanel snapshot={snapshot.data} tiers={tiers}/> : snapshot.status === 'loading' ? <DataState loading title="Loading held-out snapshot"/> :
        <DataState title="Held-out tier snapshot not generated" message="The tier distribution is not shown because dashboard/public/data/credit_heldout.json does not exist or is invalid. No values are estimated in its place." hint={`Generate it from the Phase 9.1 export: ${SNAPSHOT_COMMAND}`}/>}
    </div>
    {snapshot.status === 'ready' && <div className="band-row"><ScoreBandChart snapshot={snapshot.data}/></div>}

    <div className="section-title-row"><div><h2>Portfolio analytics</h2><p>Observed outcomes across the credit portfolio stored in PostgreSQL.</p></div><SourceTag kind="postgres">POSTGRESQL · OBSERVED</SourceTag></div>
    {portfolio.status === 'loading' ? <DataState loading title="Querying PostgreSQL credit views"/> :
      portfolio.status === 'error' ? <DataState title="PostgreSQL portfolio unavailable" message={portfolio.error.message} hint="Set PGPASSWORD (and PGHOST/PGPORT/PGDATABASE/PGUSER if not default) before starting the API, then apply sql/powerbi_views.sql. Nothing is shown in place of database values." onRetry={reloadPortfolio}/> : <>
        <PortfolioKpis summary={portfolio.data.summary}/>
        <div className="dashboard-grid">
          <DefaultRateBars id="grade" kicker="POSTGRESQL · vw_credit_risk_by_grade" title="Observed default rate by loan grade" description="Share of loans with a known status that defaulted, by grade. Values on the right are loan counts."
            rows={portfolio.data.byGrade.map(r => ({ key: r.loan_grade ?? '__null__', label: r.loan_grade == null ? 'Not recorded' : `Grade ${r.loan_grade}`, total: r.total_loans, defaults: r.defaults, rate: r.default_rate, extra: `average rate ${formatRatePoints(r.average_interest_rate)}; average loan ${formatAmount(r.average_loan_amount)}` }))}
            footnote="Observed outcomes only. Bars use an absolute 0–100% scale."/>
          <DefaultRateBars id="intent" kicker="POSTGRESQL · vw_credit_risk_by_intent" title="Observed default rate by loan intent" description="Loan purposes ranked by observed default rate. Values on the right are loan counts."
            rows={[...portfolio.data.byIntent].sort((a, b) => (b.default_rate ?? -1) - (a.default_rate ?? -1)).map(r => ({ key: r.loan_intent ?? '__null__', label: categoryLabel(r.loan_intent), total: r.total_loans, defaults: r.defaults, rate: r.default_rate, extra: `average loan ${formatAmount(r.average_loan_amount)}` }))}
            footnote="Observed outcomes only. This view has no interest-rate column."/>
        </div>
        <div className="band-row"><SegmentMatrix rows={portfolio.data.segments}/></div>
      </>}

    <div className="data-notice"><span>ⓘ</span><p><b>Three separate credit populations.</b> Live scores come from the model API for the applicant you enter. Held-out figures cover the 20% test split of the cleaned Phase 9.1 export. Portfolio figures come from the PostgreSQL loans table, which was loaded with different cleaning, so its row count differs. These populations are never joined or blended, and no credit data is combined with fraud data.</p><span className="notice-date">Aggregated views only</span></div>
  </div>
}
