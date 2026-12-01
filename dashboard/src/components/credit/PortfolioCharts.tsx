import { useMemo, useState } from 'react'
import type { PortfolioSummary, SegmentRow } from '../../types'
import { categoryLabel, formatAmount, formatCompact, formatInteger, formatPercent, formatRatePoints } from '../../lib/format'
import MetricCard from '../MetricCard'

/** KPI row from vw_credit_portfolio_summary (observed outcomes only). */
export function PortfolioKpis({ summary }: { summary: PortfolioSummary }) {
  return <div className="metrics-grid">
    <MetricCard label="Loans in database" value={formatInteger(summary.total_loans)} detail={`${formatInteger(summary.non_default_loans)} repaid · ${formatInteger(summary.total_defaults)} defaulted`} icon="◈"/>
    <MetricCard label="Observed default rate" value={formatPercent(summary.default_rate)} detail="Defaults ÷ loans with a known status" icon="↗" accent="copper"/>
    <MetricCard label="Total loan amount" value={formatCompact(summary.total_loan_amount)} detail={`Average ${formatAmount(summary.average_loan_amount)} per loan · source units`} icon="▥" accent="blue"/>
    <MetricCard label="Average interest rate" value={formatRatePoints(summary.average_interest_rate)} detail="Mean of loans with a recorded rate" icon="%" accent="green"/>
  </div>
}

export type RateRow = { key: string; label: string; total: number; defaults: number; rate: number | null; extra?: string }

/** Single-series bars of observed default rate on an absolute 0–100% scale. */
export function DefaultRateBars({ id, kicker, title, description, rows, footnote }: { id: string; kicker: string; title: string; description: string; rows: RateRow[]; footnote: string }) {
  return <section className="panel" aria-labelledby={`${id}-title`}>
    <div className="panel-heading"><div><span className="panel-kicker">{kicker}</span><h3 id={`${id}-title`}>{title}</h3></div></div>
    <p className="panel-description">{description}</p>
    {rows.length === 0 ? <p className="panel-description">The view returned no rows.</p> :
      <div className="rate-chart" role="group" aria-label={title}>
        {rows.map(row => {
          const context = `${row.label}: observed default rate ${formatPercent(row.rate)}; ${formatInteger(row.defaults)} defaults of ${formatInteger(row.total)} loans${row.extra ? `; ${row.extra}` : ''}.`
          return <div className="rate-row" key={row.key} title={context} aria-label={context} tabIndex={0}>
            <span className="rate-label">{row.label}</span>
            <div className="bar-track">{row.rate != null && <div className="bar-default" style={{ width: `${Math.max(row.rate * 100, 1)}%` }}/>}</div>
            <span className="grade-rate">{formatPercent(row.rate, 1)}</span>
            <span className="rate-n">{formatInteger(row.total)}</span>
          </div>
        })}
      </div>}
    <div className="chart-footnote">{footnote}</div>
  </section>
}

const AGE = ['Under 25', '25-34', '35-44', '45-54', '55+', 'Unknown']
const INCOME = ['Under 25k', '25k-<50k', '50k-<100k', '100k+', 'Unknown']
export const LOW_SAMPLE = 30
const order = (list: string[]) => (a: string, b: string) => (list.indexOf(a) + 1 || 99) - (list.indexOf(b) + 1 || 99) || a.localeCompare(b)
const keyOf = (v: string | null) => v ?? '__null__'

/** Age × income matrix for one home-ownership group; every cell is exactly one view row. */
export function SegmentMatrix({ rows }: { rows: SegmentRow[] }) {
  const groups = useMemo(() => [...new Set(rows.map(r => keyOf(r.home_ownership)))].sort((a, b) => (a === '__null__' ? 1 : b === '__null__' ? -1 : a.localeCompare(b))), [rows])
  const [selected, setSelected] = useState<string | null>(null)
  const active = selected && groups.includes(selected) ? selected : groups[0]
  const subset = rows.filter(r => keyOf(r.home_ownership) === active)
  const ages = [...new Set(subset.map(r => r.age_segment ?? 'Unknown'))].sort(order(AGE))
  const incomes = [...new Set(subset.map(r => r.income_segment ?? 'Unknown'))].sort(order(INCOME))
  const cell = (age: string, income: string) => subset.find(r => (r.age_segment ?? 'Unknown') === age && (r.income_segment ?? 'Unknown') === income)
  const totals = subset.reduce((acc, r) => ({ loans: acc.loans + r.total_loans, defaults: acc.defaults + r.defaults }), { loans: 0, defaults: 0 })

  return <section className="panel segment-panel" aria-labelledby="segment-title">
    <div className="panel-heading"><div><span className="panel-kicker">POSTGRESQL · vw_credit_risk_by_customer_segment</span><h3 id="segment-title">Observed default rate by customer segment</h3></div></div>
    <p className="panel-description">Choose a home-ownership group to see default rates by age and annual-income band. Cell shading follows the default rate on a fixed 0–100% scale.</p>
    {groups.length === 0 ? <p className="panel-description">The view returned no rows.</p> : <>
      <div className="segment-tabs" role="tablist" aria-label="Portfolio home-ownership group">
        {groups.map(g => <button key={g} type="button" role="tab" aria-selected={g === active} className={g === active ? 'active' : ''} onClick={() => setSelected(g)}>{categoryLabel(g === '__null__' ? null : g)}</button>)}
      </div>
      <div className="matrix-scroll">
        <table className="segment-matrix">
          <caption className="sr-only">Observed default rate by age band (rows) and income band (columns) for {categoryLabel(active === '__null__' ? null : active)}</caption>
          <thead><tr><th scope="col">Age \ Income</th>{incomes.map(i => <th scope="col" key={i}>{i}</th>)}</tr></thead>
          <tbody>{ages.map(age => <tr key={age}><th scope="row">{age}</th>{incomes.map(income => {
            const row = cell(age, income)
            if (!row) return <td key={income} className="cell-empty" aria-label="No loans">—</td>
            const rate = row.default_rate
            const low = row.total_loans < LOW_SAMPLE
            const alpha = rate == null ? 0 : 0.08 + rate * 0.72
            const context = `${age}, ${income}: ${formatPercent(rate)} observed default rate; ${formatInteger(row.defaults)} defaults of ${formatInteger(row.total_loans)} loans; average loan ${formatAmount(row.average_loan_amount)}${low ? '; low sample' : ''}.`
            return <td key={income} className={`${low ? 'cell-low' : ''}${alpha > 0.45 ? ' cell-dark' : ''}`} style={{ backgroundColor: `rgba(180,117,81,${alpha.toFixed(3)})` }} title={context} aria-label={context} tabIndex={0}>
              <b>{rate == null ? 'n/a' : formatPercent(rate, 1)}</b><small>n={formatInteger(row.total_loans)}{low ? ' ·low' : ''}</small>
            </td>
          })}</tr>)}</tbody>
        </table>
      </div>
      <div className="matrix-legend"><span>0%</span><i/><span>100% default rate</span><span className="matrix-total">{formatInteger(totals.loans)} loans · {formatInteger(totals.defaults)} defaults in this group</span></div>
    </>}
    <div className="chart-footnote">Cells with fewer than {LOW_SAMPLE} loans are marked “low” and are hatched; read them with caution. “—” means the view has no loans for that combination. n/a means no loans with a known status.</div>
  </section>
}
