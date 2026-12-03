import type { AmountSummary, FraudExplainability, FraudHeldoutSnapshot } from '../../types'
import { formatInteger, formatPercent } from '../../lib/format'
import { FraudBandBadge, FraudBandScale } from './FraudBands'
import { PairedShareBars } from './FraudCharts'

type Props = { snapshot: FraudHeldoutSnapshot }
const money = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const formatMoney = (v: number | null | undefined) => typeof v === 'number' && Number.isFinite(v) ? money.format(v) : '—'

/** Transactions per established score band, with the observed label mix inside each band. */
export function RiskBandPanel({ snapshot: s }: Props) {
  const threshold = s.model.decision_threshold
  return <section className="panel" aria-labelledby="band-dist-title">
    <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · MODEL SCORE BANDS</span><h3 id="band-dist-title">Risk category distribution</h3></div></div>
    <p className="panel-description">How the {formatInteger(s.transactions)} held-out transactions fall into the four established score bands, and how many in each band carry an observed fraud label.</p>
    <FraudBandScale bands={s.risk_bands} threshold={threshold}/>
    <div className="band-table" role="table" aria-label="Risk category distribution">
      <div className="band-table-head" role="row"><span role="columnheader">Band</span><span role="columnheader">Score rule</span><span role="columnheader">Transactions</span><span role="columnheader">Observed fraud</span><span role="columnheader">Mean score</span></div>
      {s.risk_bands.map(b => {
        const context = `${b.label} band (${b.rule}): ${formatInteger(b.transactions)} transactions, ${formatPercent(b.share_of_transactions, 3)} of the test set; ${formatInteger(b.observed_fraud)} carry an observed fraud label (${formatPercent(b.observed_fraud_rate, 1)}); mean model score ${b.mean_score === null ? '—' : b.mean_score.toFixed(4)}.`
        return <div className="band-table-row" role="row" key={b.key} title={context} aria-label={context} tabIndex={0}>
          <span role="cell"><FraudBandBadge band={b.key} bands={s.risk_bands}/></span>
          <code role="cell">{b.rule}</code>
          <span role="cell" className="band-count"><b>{formatInteger(b.transactions)}</b><em>{formatPercent(b.share_of_transactions, b.share_of_transactions < 0.01 ? 3 : 2)}</em></span>
          <span role="cell" className="band-count"><b>{formatInteger(b.observed_fraud)}</b><em>{formatPercent(b.observed_fraud_rate, 1)} of band</em></span>
          <span role="cell" className="muted-num">{b.mean_score === null ? '—' : b.mean_score.toFixed(4)}</span>
        </div>
      })}
    </div>
    <div className="chart-footnote">Bands are groupings of the model score, not confirmed outcomes: a High or Very High band means the model flagged the transaction (score ≥ {threshold.toFixed(2)}), not that fraud occurred. “Observed fraud” is the benchmark’s historical label. Band counts here are small outside Low, so the per-band rates are volatile.</div>
  </section>
}

const STATS: [keyof AmountSummary, string][] = [['count', 'Transactions'], ['zero_amount', 'Zero-amount'], ['mean', 'Mean'], ['median', 'Median'], ['p25', '25th percentile'], ['p75', '75th percentile'], ['p90', '90th percentile'], ['p99', '99th percentile'], ['max', 'Maximum']]

export function AmountPanel({ snapshot: s }: Props) {
  const a = s.amount_analysis
  const label = (lo: number, hi: number | null) => hi === null ? `${formatInteger(lo)}+` : `${formatInteger(lo)}–<${formatInteger(hi)}`
  return <div className="dashboard-grid amount-grid">
    <section className="panel" aria-labelledby="amount-stats-title">
      <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · AMOUNT</span><h3 id="amount-stats-title">Amount summary by observed class</h3></div></div>
      <p className="panel-description">Transaction amounts are heavily right-skewed, so medians and percentiles describe them better than means. Unit: {a.unit}.</p>
      <table className="amount-table">
        <thead><tr><th scope="col">Statistic</th><th scope="col">Legitimate</th><th scope="col">Fraud</th></tr></thead>
        <tbody>{STATS.map(([key, name]) => <tr key={key}><th scope="row">{name}</th>
          {(['legitimate', 'fraud'] as const).map(c => <td key={c}>{key === 'count' || key === 'zero_amount' ? formatInteger(a.by_class[c][key]) : formatMoney(a.by_class[c][key])}</td>)}
        </tr>)}</tbody>
      </table>
      <div className="chart-footnote">Based on {formatInteger(a.by_class.fraud.count)} fraud transactions only; fraud percentiles near the tail rest on very few cases.</div>
    </section>
    <section className="panel" aria-labelledby="amount-dist-title">
      <div className="panel-heading"><div><span className="panel-kicker">HELD-OUT TEST · AMOUNT</span><h3 id="amount-dist-title">Amount distribution (log-spaced ranges)</h3></div></div>
      <p className="panel-description">Share of each class in each amount range. Ranges widen with amount to handle the skew.</p>
      <PairedShareBars caption="Amount distribution of legitimate and fraud transactions" fraudTotal={s.fraud_transactions} legitimateTotal={s.legitimate_transactions}
        rows={a.bins.map(b => ({ key: String(b.lower_bound), label: label(b.lower_bound, b.upper_bound), fraud: b.fraud, legitimate: b.legitimate, fraudShare: b.fraud_share_of_class, legitimateShare: b.legitimate_share_of_class }))}/>
      <div className="chart-footnote">Amount is one of 30 model inputs; this view describes the benchmark, it is not a rule the model applies.</div>
    </section>
  </div>
}

const signed = (v: number) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(3)}`

export function ExplainabilityPanel({ explain }: { explain: FraudExplainability }) {
  const max = Math.max(...explain.features.map(f => f.mean_abs_shap), 1e-9)
  const signedRows = explain.features.filter(f => explain.signed_features.includes(f.feature))
  const extent = Math.max(...signedRows.flatMap(f => [Math.abs(f.mean_shap_fraud), Math.abs(f.mean_shap_legitimate)]), 1e-9)
  const half = (v: number) => `${(Math.abs(v) / extent) * 50}%`
  const reference = explain.notebook_reference?.top_features ?? []
  return <>
    <div className="dashboard-grid">
      <section className="panel" aria-labelledby="shap-global-title">
        <div className="panel-heading"><div><span className="panel-kicker">PACKAGED MODEL · HELD-OUT TEST</span><h3 id="shap-global-title">Global feature importance (mean |SHAP|)</h3></div></div>
        <p className="panel-description">Average size of each feature’s contribution to the model output across all {formatInteger(explain.transactions)} held-out transactions. Top {explain.features.length} of {explain.features_total} model features.</p>
        <div className="shap-bars" role="group" aria-label="Mean absolute SHAP value by feature">
          <div className="shap-head" aria-hidden="true"><span>Feature</span><span>Mean |SHAP| (log-odds)</span><span>Gain rank</span></div>
          {explain.features.map(f => {
            const context = `${f.feature}: SHAP rank ${f.rank}, mean absolute contribution ${f.mean_abs_shap.toFixed(3)} log-odds; XGBoost gain-importance rank ${f.xgboost_importance_rank}${f.engineered ? '; engineered feature' : ''}.`
            return <div className="shap-row" key={f.feature} title={context} aria-label={context} tabIndex={0}>
              <span className="shap-name">{f.feature}{f.engineered && <em>engineered</em>}</span>
              <div className="shap-cell"><div className="share-track"><div className="shap-bar" style={{ width: `${(f.mean_abs_shap / max) * 100}%` }}/></div><b>{f.mean_abs_shap.toFixed(3)}</b></div>
              <span className="muted-num">#{f.xgboost_importance_rank}</span>
            </div>
          })}
        </div>
        <div className="chart-footnote">Gain rank = XGBoost’s own split-gain importance, a different measure that can disagree with SHAP. “Engineered” features are created by the Phase 6 pipeline from the raw inputs (e.g. V12_V11_interaction = V12 × V11).</div>
      </section>
      <section className="panel" aria-labelledby="shap-signed-title">
        <div className="panel-heading"><div><span className="panel-kicker">PACKAGED MODEL · HELD-OUT TEST</span><h3 id="shap-signed-title">Average signed contribution by observed class</h3></div></div>
        <p className="panel-description">Mean SHAP value for the top {signedRows.length} features, separately for fraud and legitimate transactions. Right of centre pushes toward fraud; left pushes toward legitimate.</p>
        <div className="diverging" role="group" aria-label="Mean signed SHAP contribution by class">
          <div className="diverging-head" aria-hidden="true"><span/><span>← toward legitimate</span><span>toward fraud →</span></div>
          {signedRows.map(f => {
            const context = `${f.feature}: mean contribution ${signed(f.mean_shap_fraud)} log-odds for fraud transactions and ${signed(f.mean_shap_legitimate)} for legitimate transactions.`
            return <div className="diverging-row" key={f.feature} title={context} aria-label={context} tabIndex={0}>
              <span className="shap-name">{f.feature}</span>
              <div className="diverging-plot">
                {([['fraud', f.mean_shap_fraud], ['legit', f.mean_shap_legitimate]] as const).map(([cls, v]) =>
                  <div className={`diverging-bar dbar-${cls}`} key={cls} style={v >= 0 ? { left: '50%', width: half(v) } : { right: '50%', width: half(v) }}/>)}
                <i className="diverging-zero"/>
              </div>
              <span className="diverging-values"><b>{signed(f.mean_shap_fraud)}</b><em>{signed(f.mean_shap_legitimate)}</em></span>
            </div>
          })}
        </div>
        <div className="legend"><span><i className="legend-fraud"/>Fraud transactions (n={formatInteger(explain.fraud_transactions)})</span><span><i className="legend-legit"/>Legitimate transactions</span></div>
        <div className="chart-footnote">Class averages hide spread: individual transactions can be pushed in the opposite direction. The fraud average rests on {formatInteger(explain.fraud_transactions)} cases.</div>
      </section>
    </div>
    <div className="dashboard-grid">
      <section className="panel interpret-panel" aria-labelledby="shap-read-title">
        <div className="panel-heading"><div><span className="panel-kicker">INTERPRETATION</span><h3 id="shap-read-title">How to read these contributions</h3></div></div>
        <ul className="interpret-list">
          <li><b>Positive</b> SHAP values raise the model’s fraud score relative to its baseline output ({explain.base_value_margin.toFixed(2)} log-odds); <b>negative</b> values lower it.</li>
          <li>Values are on the model margin (<b>log-odds</b>), not percentage points of fraud probability; the same contribution moves the probability by different amounts depending on where the transaction starts.</li>
          <li>SHAP explains how <b>this model</b> uses its inputs. It is not evidence of causation and does not establish a fraud mechanism.</li>
          <li><b>V1–V28</b> are anonymized PCA components published without business definitions, so no real-world meaning is attached to them here.</li>
        </ul>
      </section>
      <section className="panel" aria-labelledby="shap-source-title">
        <div className="panel-heading"><div><span className="panel-kicker">PROVENANCE</span><h3 id="shap-source-title">Method and agreement with Phase 6.6</h3></div></div>
        <dl className="provenance-list">
          <div><dt>This page</dt><dd>{explain.method}, all {formatInteger(explain.transactions)} held-out rows. Contributions sum to the model margin (max error {explain.checks.shap_additivity_max_error.toExponential(1)}); the packaged model reproduces the exported scores (max difference {explain.checks.max_abs_score_difference.toExponential(1)}).</dd></div>
          {explain.notebook_reference && <div><dt>Phase 6.6 notebook</dt><dd>{explain.notebook_reference.method}. Recorded top features: {reference.join(', ')}.</dd></div>}
          <div><dt>Agreement</dt><dd>{explain.checks.top_5_matches_notebook === true ? 'The top five features match the notebook’s recorded ranking exactly.' : explain.checks.top_5_matches_notebook === false ? 'The top five features differ from the notebook’s sampled ranking; see both lists above.' : 'No notebook ranking was available to compare.'}</dd></div>
        </dl>
        <div className="chart-footnote">Per-transaction (local) explanations are not part of the scoring API, so individual assessments below show the score and band only.</div>
      </section>
    </div>
  </>
}
