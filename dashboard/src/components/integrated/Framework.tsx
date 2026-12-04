import type { ReactNode } from 'react'
import type { CreditHeldoutSnapshot, FraudHeldoutSnapshot } from '../../types'
import { creditTierRules } from '../../lib/integrated'
import { formatInteger, formatPercent } from '../../lib/format'

type Snapshots = { credit: CreditHeldoutSnapshot | null; fraud: FraudHeldoutSnapshot | null }
const pending = 'Snapshot unavailable'

/* ---------- B. Side-by-side domain comparison (attributes, not scores) ---------- */

export function DomainComparison({ credit, fraud }: Snapshots) {
  const rows: [string, ReactNode, ReactNode][] = [
    ['Risk domain', 'Credit default risk', 'Transaction fraud risk'],
    ['Prediction objective', 'Will this loan application default?', 'Does this card transaction resemble fraud?'],
    ['Unit of analysis', 'One loan application (11 applicant and loan fields)', 'One card transaction (Time, V1–V28, Amount)'],
    ['Model', credit ? `${credit.model.name} v${credit.model.version ?? '—'} · XGBoost in a scikit-learn Pipeline` : pending,
      fraud ? `${fraud.model.name} v${fraud.model.version ?? '—'} · ${fraud.model.algorithm ?? 'XGBoost'}` : pending],
    ['Preprocessing', 'ColumnTransformer: imputation + scaling (numeric), imputation + one-hot encoding (categorical)', 'FraudFeatureEngineer: log amount, zero-amount flag, robust-scaled time, two V-feature interactions (35 model features)'],
    ['Evaluation population', credit ? `${formatInteger(credit.applications)} held-out applications (20% stratified test split of ${formatInteger(credit.export_rows)} rows)` : pending,
      fraud ? `${formatInteger(fraud.transactions)} held-out transactions (20% stratified test split of ${formatInteger(fraud.dataset.cleaned_rows)} rows)` : pending],
    ['Observed positive rate', credit ? `${formatPercent(credit.observed_default_rate)} of applications defaulted` : pending,
      fraud ? `${formatPercent(fraud.metrics.fraud_prevalence, 3)} of transactions were fraud` : pending],
    ['Decision threshold', credit ? `${credit.model.decision_threshold.toFixed(2)} — F1-optimal in 5-fold CV on the training partition` : pending,
      fraud ? `${fraud.model.decision_threshold.toFixed(2)} — F1-optimal on the validation partition` : pending],
    ['Risk categories', credit ? creditTierRules(credit).map(t => `${t.name.replace(/ \(.*\)$/, '')}: ${t.rule}`).join(' · ') : pending,
      fraud ? fraud.risk_bands.map(b => `${b.label}: ${b.rule}`).join(' · ') : pending],
    ['Most informative metrics', credit ? `Precision and recall at ${credit.model.decision_threshold.toFixed(2)}; ROC-AUC and PR-AUC for ranking` : 'Precision, recall, ROC-AUC and PR-AUC', fraud ? `PR-AUC and recall — accuracy and ROC-AUC look flattering at ${formatPercent(fraud.metrics.fraud_prevalence, 3)} prevalence` : 'PR-AUC and recall'],
  ]
  return <section className="panel comparison-panel" aria-labelledby="int-compare-title">
    <div className="panel-heading"><div><span className="panel-kicker">TWO INDEPENDENT MODELS</span><h3 id="int-compare-title">How the two risk domains differ</h3></div></div>
    <p className="panel-description">Attributes are compared side by side; scores and metrics are not. The models predict different events on different populations.</p>
    <div className="comparison-scroll">
      <table className="comparison-table">
        <thead><tr><th scope="col"><span className="sr-only">Attribute</span></th><th scope="col" className="col-credit">Credit risk</th><th scope="col" className="col-fraud">Fraud risk</th></tr></thead>
        <tbody>{rows.map(([label, c, f]) => <tr key={label}><th scope="row">{label}</th><td>{c}</td><td>{f}</td></tr>)}</tbody>
      </table>
    </div>
    <div className="chart-footnote">A higher metric in one column does not make that model “better”: the base rates{credit && fraud ? ` (${formatPercent(credit.observed_default_rate, 1)} vs ${formatPercent(fraud.metrics.fraud_prevalence, 3)})` : ''}, populations and costs of error differ, so the numbers are not on a common scale.</div>
  </section>
}

/* ---------- C. Framework and methodology ---------- */

type Step = { title: string; detail: ReactNode; code?: string }
const CREDIT_STEPS: Step[] = [
  { title: 'Applicant input', detail: '11 raw fields; numeric and categorical values may be null for the fitted imputers.', code: 'POST /api/credit-risk/score' },
  { title: 'Preprocessing', detail: 'ColumnTransformer inside the saved Pipeline: SimpleImputer + StandardScaler (7 numeric), SimpleImputer + OneHotEncoder (4 categorical).', code: 'models/credit_risk_xgb.joblib' },
  { title: 'Model', detail: 'XGBClassifier (150 trees, max depth 5) returns the default probability.' },
]
const creditEngine = (s: CreditHeldoutSnapshot | null): Step => ({ title: 'Engine', code: 'score_credit_risk()', detail: s
  ? `Class 1 at ≥ ${s.model.decision_threshold.toFixed(2)}; tiers ${creditTierRules(s).map(t => t.rule).join(' | ')}.`
  : 'Applies the saved threshold and tier rules (snapshot unavailable to display them).' })
const FRAUD_STEPS: Step[] = [
  { title: 'Transaction input', detail: 'Exactly 30 numeric fields; the Class label is rejected; Time and Amount ≥ 0.', code: 'POST /api/fraud-risk/score' },
  { title: 'Feature engineering', detail: 'FraudFeatureEngineer fitted on the training partition adds Amount_log, is_zero_amount, Time_scaled, V14_V4 and V12_V11 interactions (35 features).', code: 'models/fraud_detection_xgb.joblib' },
  { title: 'Model', detail: 'XGBClassifier (150 trees, max depth 7) returns the fraud score.' },
]
const fraudEngine = (s: FraudHeldoutSnapshot | null): Step => ({ title: 'Engine', code: 'score_transaction_fraud()', detail: s
  ? `Class 1 at ≥ ${s.model.decision_threshold.toFixed(2)}; bands ${s.risk_bands.map(b => `${b.label} ${b.rule}`).join(' | ')}.`
  : 'Applies the saved threshold and band rules (snapshot unavailable to display them).' })

function Lane({ domain, label, steps }: { domain: 'credit' | 'fraud'; label: string; steps: Step[] }) {
  return <div className={`flow-lane lane-${domain}`} role="listitem" aria-label={`${label} pathway`}>
    <span className="lane-label">{label}</span>
    <ol className="flow-steps">{steps.map((s, i) => <li key={s.title}><span className="flow-num">{i + 1}</span><b>{s.title}</b><p>{s.detail}</p>{s.code && <code>{s.code}</code>}</li>)}</ol>
  </div>
}

export function Methodology({ credit, fraud }: Snapshots) {
  return <section className="panel" aria-labelledby="int-method-title">
    <div className="panel-heading"><div><span className="panel-kicker">PLATFORM ARCHITECTURE</span><h3 id="int-method-title">Two scoring pathways, one platform</h3></div></div>
    <p className="panel-description">Each request follows exactly one pathway. The pathways share infrastructure (engine module, API, dashboard) but never exchange data or scores.</p>
    <div className="flow" role="list">
      <Lane domain="credit" label="Credit default" steps={[...CREDIT_STEPS, creditEngine(credit)]}/>
      <Lane domain="fraud" label="Transaction fraud" steps={[...FRAUD_STEPS, fraudEngine(fraud)]}/>
    </div>
    <div className="flow-shared" role="list" aria-label="Shared platform layers">
      <div role="listitem"><b>Risk intelligence engine</b><p><code>src/risk_intelligence_engine.py</code> exposes two independent functions with the same response columns; <code>risk_type</code> (<code>credit_default</code> or <code>transaction_fraud</code>) says which model produced a score. Artifacts are loaded once per process.</p></div>
      <div role="listitem"><b>Flask API</b><p><code>src/api</code> validates requests and wraps results in a <code>{'{success, data}'}</code> envelope. Read-only metadata endpoints: <code>/api/health</code>, <code>/api/credit-risk/model</code>, <code>/api/fraud-risk/model</code>.</p></div>
      <div role="listitem"><b>React dashboard</b><p>Scoring forms in the detailed workspaces call the API one record at a time. Held-out analytics are read from static aggregate snapshots built by <code>dashboard/scripts</code>.</p></div>
    </div>
    <p className="not-implemented"><b>Not implemented:</b> a composite or blended risk score, a shared customer key between the datasets, and live bank-wide monitoring.</p>
  </section>
}

/* ---------- G. Provenance and limitations ---------- */

export function Provenance({ credit, fraud }: Snapshots) {
  return <section className="panel provenance-panel" aria-labelledby="int-prov-title">
    <div className="panel-heading"><div><span className="panel-kicker">DATA PROVENANCE</span><h3 id="int-prov-title">Sources and limitations</h3></div></div>
    <div className="prov-grid">
      <div className="prov-col prov-credit"><b>Credit data</b><p>Cleaned credit-risk benchmark dataset (<code>data/raw/credit_risk_dataset.csv</code>). Held-out evaluation uses {credit ? `${formatInteger(credit.applications)} test rows of the ${formatInteger(credit.export_rows)}-row cleaned Phase 9.1 export (${formatInteger(credit.in_sample_rows_excluded)} training rows excluded)` : 'the held-out rows of the Phase 9.1 credit export'}. The PostgreSQL loans table used in Credit Intelligence is a third, separately cleaned population and is not used here.</p></div>
      <div className="prov-col prov-fraud"><b>Fraud data</b><p>ULB/Worldline European cardholder benchmark{fraud ? ` (${formatInteger(fraud.dataset.raw_rows)} raw rows, ${formatInteger(fraud.dataset.duplicate_rows_removed)} duplicates removed)` : ''}. Held-out evaluation uses {fraud ? `${formatInteger(fraud.transactions)} test transactions` : 'the held-out test split'}. V1–V28 are anonymized PCA components; Time is elapsed seconds.</p></div>
    </div>
    <ul className="prov-list">
      <li>The credit and fraud datasets are independent: different sources and sizes, with no shared customer or account key, so they are never joined.</li>
      <li>Credit metrics describe loan-default classification; fraud metrics describe transaction-fraud detection. Their sample sizes and base rates differ.</li>
      <li>Risk scores and categories are model outputs, not guaranteed outcomes. Fraud scores are not calibrated financial-loss probabilities.</li>
      <li><b>No composite risk score is calculated.</b> Credit and fraud scores, counts and rates are never added, averaged or weighted together.</li>
      <li>The platform does not implement live operational bank-wide risk monitoring. Held-out figures are historical benchmark evaluations; API scoring covers one record at a time and stores nothing.</li>
    </ul>
  </section>
}

/* ---------- F. Drill-through ---------- */

export function DrillThrough({ onNavigate }: { onNavigate: (page: string) => void }) {
  const cards: [string, string, string, string][] = [
    ['credit', 'Credit Intelligence', 'Score an applicant, review held-out tiers and score bands, and explore the PostgreSQL credit portfolio.', 'Open Credit Intelligence'],
    ['fraud', 'Fraud Intelligence', 'Score a transaction, explore ROC and precision–recall curves, amount patterns and SHAP explainability.', 'Open Fraud Intelligence'],
    ['overview', 'Overview', 'API health and the platform’s headline benchmark snapshot.', 'Back to Overview'],
  ]
  return <nav className="drill-grid" aria-label="Detailed workspaces">
    {cards.map(([id, title, text, action]) => <article key={id} className={`drill-card drill-${id}`}>
      <b>{title}</b><p>{text}</p>
      <button type="button" className="primary-button" onClick={() => onNavigate(id)}>{action}</button>
    </article>)}
  </nav>
}
